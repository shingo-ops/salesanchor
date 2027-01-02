from __future__ import annotations

"""
注文管理API（CRUD）。

テナントスキーマの orders テーブルに対する操作を提供する。

変更履歴:
  2026-04-17: Phase 2拡張（配送情報、invoice_id、ステータス拡張）
  2026-04-27: Phase 1-B-2 Step 5d — 旧 customer_id 系統撤去
    （resolver / customer 経路廃止、company_id + contact_id を唯一の正に）
  2026-05-11: ADR-021 Phase 1 / Sprint 1 — 受注一覧 MVP
    - GET /orders に search / sort_by / sort_order を追加し、
      companies / contacts への LEFT JOIN で会社名・担当者名を返す
    - GET /orders/group-counts を新設（OrderStatus 全値の件数 + 合計）
    DB スキーマは据え置き、JOIN クエリのみ拡張。multi-tenant は
    既存の require_permission + get_current_tenant + tenant スキーマ
    分離で担保（このモジュールは tenant スキーマ内 SQL のみ叩く）。
  2026-05-13: ADR-021 J1 fix — OrderStatus が 6 値化されたため、
    `?status=` の whitelist 検証を追加（旧 `confirmed` 等の許可外値は 400）。
"""

import re

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import dependencies as auth_dependencies
from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_permission,
    reset_tenant_context,
    tenant_table_ref,
)
from app.cache import invalidate_dashboard_cache
from app.database import get_db
from app.models import User
from app.schemas.order import (
    OrderAllocationsResponse,
    OrderAllocationsUpdate,
    OrderCreate,
    OrderGroupCountsResponse,
    OrderItemCreate,
    OrderItemResponse,
    OrderListResponse,
    OrderPaidStatusUpdate,
    OrderPurchaseConfirmRequest,
    OrderResponse,
    OrderShipRequest,
    OrderStatus,
    OrderTroubleRequest,
    OrderUpdate,
)
from app.schemas.order_return import (
    OrderReturnsCreate,
    OrderReturnsPreviewResponse,
    OrderReturnsResponse,
)
from app.services import item_sources, order_flow, order_returns, paypal_invoice_flow
from app.services.audit import record_audit_log
from app.services.order_sales import can_view_cost

router = APIRouter()

# ADR-072 Phase 1: ローカル helper を削除し、`tenant_table_ref` を import 使用。


# ADR-021 Sprint 1: ソート許可カラムのホワイトリスト。
# 値はそのまま ORDER BY 句に埋め込まれるため、拡張時は SQL injection 対策
# として必ずこの enum 越しに通すこと（クエリパラメータの直挿入禁止）。
_SORTABLE_COLUMNS = {"created_at", "updated_at", "total_amount", "status"}

# ADR-021 J1 fix (2026-05-13): `?status=` パラメータの許可値ホワイトリスト。
# OrderStatus enum と完全一致。旧 `confirmed` を含む許可外値は 400 で reject する。
_ALLOWED_STATUS_VALUES = frozenset(s.value for s in OrderStatus)


def _validate_status_filter(status_filter: str | None) -> None:
    """`?status=` の値を OrderStatus 6 値のホワイトリストで検証する。

    None または空文字は「指定なし」として素通し。許可外なら 400。
    フロントから誤った値（旧 `confirmed` 含む）が来た場合に
    silently 0 件返すのを避け、エラーを明示する。
    """
    if status_filter is None or status_filter == "":
        return
    if status_filter not in _ALLOWED_STATUS_VALUES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "指定された status は許可されていません。"
                f"許可値: {sorted(_ALLOWED_STATUS_VALUES)}"
            ),
        )

# 検索キーワードのサニタイズ用パターン。
# psycopg のパラメータ化バインディングで SQL injection は防げるが、
# ILIKE の特殊文字（% と _）は意図しない 0/全件マッチを生むのでエスケープする。
# また NUL バイト等の制御文字は弾く（PostgreSQL がエラーを返す前段で除去）。
_LIKE_ESCAPE_RE = re.compile(r"([\\%_])")


def _sanitize_search(keyword: str | None) -> str | None:
    """search キーワードを ILIKE 用にサニタイズする。

    - 前後空白除去
    - 空文字 / None は None を返す（条件未指定として扱う）
    - 制御文字（\\x00 等）は除去
    - LIKE のメタ文字 (%, _, \\) はエスケープ
    """
    if not keyword:
        return None
    cleaned = keyword.strip()
    if not cleaned:
        return None
    # 制御文字除去（NUL や ESC など）
    cleaned = "".join(ch for ch in cleaned if ch.isprintable() or ch == " ")
    if not cleaned:
        return None
    # LIKE メタ文字エスケープ
    return _LIKE_ESCAPE_RE.sub(r"\\\1", cleaned)

_SELECT_COLS = """
    id, company_id, contact_id, invoice_id, order_number,
    total_amount, currency, status,
    shipping_carrier, shipping_fee, tracking_number,
    shipped_at, delivered_at, shipping_country,
    paid_at, notes, reservation_timing, trouble_reason, created_at, updated_at
"""

# 状態・入金日・商品・金額・番号は変えられない（D29）。値は請求書と order_flow が決める
_UPDATABLE_COLUMNS = {"shipping_carrier", "tracking_number", "shipping_country", "notes"}


async def _order_response(db: AsyncSession, tenant_id: int, row) -> OrderResponse:
    """注文1件の返事。請求書の番号を足す。"""
    number = None
    if row["invoice_id"] is not None:
        invoices_t = tenant_table_ref(db, tenant_id, "invoices")
        number = (await db.execute(
            text(f"SELECT invoice_number FROM {invoices_t} WHERE id = :id"), {"id": row["invoice_id"]},
        )).scalar_one_or_none()
    return OrderResponse(**row, invoice_number=number)


def _build_orders_filters(
    status_filter: str | None,
    company_id: int | None,
    contact_id: int | None,
    search: str | None,
) -> tuple[list[str], dict]:
    """list_orders / orders_group_counts で共通の WHERE 条件を組み立てる。

    返り値: (conditions, params)
    """
    conditions: list[str] = []
    params: dict = {}
    if status_filter:
        conditions.append("o.status = :status")
        params["status"] = status_filter
    if company_id:
        conditions.append("o.company_id = :company_id")
        params["company_id"] = company_id
    if contact_id:
        conditions.append("o.contact_id = :contact_id")
        params["contact_id"] = contact_id
    sanitized = _sanitize_search(search)
    if sanitized is not None:
        # OR 部分一致: order_number / company.name / contact.display_name
        # ILIKE はテストの SQLite では LIKE に rewrite される（conftest の hook 参照）
        conditions.append(
            "(o.order_number ILIKE :search "
            "OR c.name ILIKE :search "
            "OR ct.display_name ILIKE :search)"
        )
        params["search"] = f"%{sanitized}%"
    return conditions, params


async def _get_order_items(db: AsyncSession, tenant_id: int, order_id: int) -> list[dict]:
    order_items_t = tenant_table_ref(db, tenant_id, "order_items")
    result = await db.execute(
        text(
            f"""
            SELECT
                id, order_id, product_id, product_name, name_en, condition, unit, sku,
                quantity, unit_price, subtotal, weight, hs_code, usd_unit_value,
                exchange_rate_usd, sort_order, bundle_size, invoice_item_id
            FROM {order_items_t}
            WHERE order_id = :order_id
            ORDER BY sort_order, id
            """
        ),
        {"order_id": order_id},
    )
    return [dict(row) for row in result.mappings().all()]


@router.get("/orders", response_model=list[OrderListResponse],
            dependencies=[Depends(require_permission("orders.view"))])
async def list_orders(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    company_id: int | None = Query(default=None),
    contact_id: int | None = Query(default=None),
    search: str | None = Query(
        default=None,
        max_length=200,
        description="order_number / company.name / contact.display_name の OR 部分一致",
    ),
    sort_by: str = Query(
        default="updated_at",
        description="ソート対象カラム（updated_at / created_at / total_amount / status）",
    ),
    sort_order: str = Query(
        default="desc",
        description="ソート方向（asc / desc, 大文字小文字不問）",
    ),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """注文一覧を取得する。

    ADR-021 Sprint 1:
      - search: order_number / company.name / contact.display_name の OR 部分一致
      - sort_by + sort_order: 並び順切替（デフォルト updated_at desc）
      - LEFT JOIN で会社名・担当者名を同梱
    マルチテナント分離は既存通りテナントスキーマ + RLS で担保。
    """
    if sort_by not in _SORTABLE_COLUMNS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"sort_by は {sorted(_SORTABLE_COLUMNS)} のいずれかを指定してください",
        )
    sort_order_lc = (sort_order or "desc").lower()
    if sort_order_lc not in ("asc", "desc"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="sort_order は asc / desc を指定してください",
        )
    sort_dir = "DESC" if sort_order_lc == "desc" else "ASC"

    # ADR-021 J1 fix: status の whitelist 検証（旧 `confirmed` は 400）
    _validate_status_filter(status_filter)

    offset = (page - 1) * per_page
    conditions, params = _build_orders_filters(
        status_filter, company_id, contact_id, search,
    )
    params["limit"] = per_page
    params["offset"] = offset

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    # ORDER BY のカラム名はホワイトリスト経由のみ。f-string で埋めても安全。
    # NULL の安定ソートのため total_amount のみ NULLS LAST 相当の挙動を
    # 既存挙動（PostgreSQL のデフォルト）に委ねる。
    orders_t = tenant_table_ref(db, tenant_id, "orders")
    companies_t = tenant_table_ref(db, tenant_id, "companies")
    contacts_t = tenant_table_ref(db, tenant_id, "contacts")
    # 区切り4: 一覧「発送先」列用に発送情報（city / country_code）を LEFT JOIN。
    # 受注 1 件 = 発送情報 1 件（order_id UNIQUE）のため JOIN で行数は増えない。
    shipping_t = tenant_table_ref(db, tenant_id, "order_shipping_details")
    invoices_t = tenant_table_ref(db, tenant_id, "invoices")
    result = await db.execute(
        text(f"""
            SELECT
                o.id, o.company_id, o.contact_id, o.invoice_id,
                o.order_number, o.total_amount, o.currency, o.status,
                o.shipping_carrier, o.shipping_fee, o.tracking_number,
                o.shipped_at, o.delivered_at, o.shipping_country,
                o.paid_at, o.notes, o.created_at, o.updated_at,
                o.reservation_timing, o.trouble_reason, inv.invoice_number,
                c.name AS company_name,
                ct.display_name AS contact_display_name,
                sd.city AS shipping_city,
                sd.country_code AS shipping_country_code
            FROM {orders_t} o
            LEFT JOIN {companies_t} c ON c.id = o.company_id
            LEFT JOIN {contacts_t} ct ON ct.id = o.contact_id
            LEFT JOIN {shipping_t} sd ON sd.order_id = o.id
            LEFT JOIN {invoices_t} inv ON inv.id = o.invoice_id
            {where_clause}
            ORDER BY o.{sort_by} {sort_dir}, o.id DESC
            LIMIT :limit OFFSET :offset
        """),
        params,
    )
    rows = result.mappings().all()
    return [OrderListResponse(**row) for row in rows]


@router.get(
    "/orders/group-counts",
    response_model=OrderGroupCountsResponse,
    dependencies=[Depends(require_permission("orders.view"))],
)
async def get_orders_group_counts(
    status_filter: str | None = Query(default=None, alias="status"),
    company_id: int | None = Query(default=None),
    contact_id: int | None = Query(default=None),
    search: str | None = Query(
        default=None,
        max_length=200,
        description="一覧と同じ search 条件下での集計",
    ),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """ステータスごとの受注件数 + 合計を返す（ADR-021 Sprint 1）。

    OrderFlow `calculateGroupCounts_` 相当。`?search=` 等の他パラメータも
    一覧と同じ条件で適用するため、画面上の件数バッジが検索結果と連動する。
    OrderStatus enum 全値を 0 埋めで返すため、フロントは undefined を
    気にせずバッジを並べられる。
    """
    # ADR-021 J1 fix: status の whitelist 検証（旧 `confirmed` は 400）
    _validate_status_filter(status_filter)

    conditions, params = _build_orders_filters(
        status_filter, company_id, contact_id, search,
    )
    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    # JOIN は search のときだけ必要だが、status_filter 単独でも JOIN しておく方が
    # 一覧と同じプランで集計できるので常に LEFT JOIN（テナント内の小規模テーブル想定）。
    orders_t = tenant_table_ref(db, tenant_id, "orders")
    companies_t = tenant_table_ref(db, tenant_id, "companies")
    contacts_t = tenant_table_ref(db, tenant_id, "contacts")
    result = await db.execute(
        text(f"""
            SELECT o.status AS status, COUNT(*) AS cnt
            FROM {orders_t} o
            LEFT JOIN {companies_t} c ON c.id = o.company_id
            LEFT JOIN {contacts_t} ct ON ct.id = o.contact_id
            {where_clause}
            GROUP BY o.status
        """),
        params,
    )
    rows = result.mappings().all()

    # OrderStatus enum 全値で 0 埋め
    counts: dict[str, int] = {s.value: 0 for s in OrderStatus}
    total = 0
    for row in rows:
        key = row["status"]
        cnt = int(row["cnt"]) if row["cnt"] is not None else 0
        # 想定外の status 値（migration 未対応の異常値等）も拾うが、
        # OrderStatus に無い値は別キーとして残す（落とすと total と差が出るため）。
        counts[key] = counts.get(key, 0) + cnt
        total += cnt

    return OrderGroupCountsResponse(counts=counts, total=total)


@router.get("/orders/{order_id}", response_model=OrderResponse,
            dependencies=[Depends(require_permission("orders.view"))])
async def get_order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """注文詳細を取得する"""
    orders_t = tenant_table_ref(db, tenant_id, "orders")
    result = await db.execute(
        text(f"SELECT {_SELECT_COLS} FROM {orders_t} WHERE id = :id"),
        {"id": order_id},
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:order")
    return await _order_response(db, tenant_id, row)


@router.get(
    "/orders/{order_id}/items",
    response_model=list[OrderItemResponse],
    dependencies=[Depends(require_permission("orders.view"))],
)
async def list_order_items(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),  # noqa: ARG001
):
    orders_t = tenant_table_ref(db, tenant_id, "orders")
    exists = await db.execute(
        text(f"SELECT id FROM {orders_t} WHERE id = :id"),
        {"id": order_id},
    )
    if exists.first() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:order")
    return [OrderItemResponse(**item) for item in await _get_order_items(db, tenant_id, order_id)]


@router.post(
    "/orders/{order_id}/items",
    response_model=list[OrderItemResponse],
    status_code=201,
    dependencies=[Depends(require_permission("orders.update"))],
)
async def create_order_items(
    order_id: int,
    items: list[OrderItemCreate],
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),  # noqa: ARG001
):
    """閉じた受け口（D17）。注文の商品は請求書の発行で自動で入る。"""
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order_value_from_invoice")


@router.post("/orders", response_model=OrderResponse, status_code=201,
             dependencies=[Depends(require_permission("orders.create"))])
async def create_order(
    data: OrderCreate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """閉じた受け口（D17）。注文は請求書の発行で自動でできる。"""
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order_create_by_invoice")


@router.patch("/orders/{order_id}", response_model=OrderResponse,
              dependencies=[Depends(require_permission("orders.update"))])
async def update_order(
    order_id: int,
    data: OrderUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """注文情報を更新する（部分更新）"""
    orders_t = tenant_table_ref(db, tenant_id, "orders")
    old_result = await db.execute(
        text(f"SELECT {_SELECT_COLS} FROM {orders_t} WHERE id = :id"),
        {"id": order_id},
    )
    old_row = old_result.mappings().first()
    if not old_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:order")

    update_data = data.model_dump(exclude_unset=True)
    update_data = {k: v for k, v in update_data.items() if k in _UPDATABLE_COLUMNS}
    if not update_data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="no_fields_to_update")

    set_clauses = ", ".join(f"{k} = :{k}" for k in update_data)
    update_data["id"] = order_id

    result = await db.execute(
        text(f"""
            UPDATE {orders_t} SET {set_clauses}, updated_at = NOW()
            WHERE id = :id
            RETURNING {_SELECT_COLS}
        """),
        update_data,
    )
    row = result.mappings().first()

    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="update", table_name="orders", record_id=order_id,
        # トラブルの理由の本文は記録に残さない
        old_data={k: v for k, v in old_row.items() if k != "trouble_reason"}, new_data=update_data,
    )
    response = await _order_response(db, tenant_id, row)
    await db.commit()
    await invalidate_dashboard_cache(tenant_id)

    return response


@router.patch("/orders/{order_id}/paid", response_model=OrderResponse,
              dependencies=[Depends(require_permission("orders.update"))])
async def set_order_paid(
    order_id: int,
    data: OrderPaidStatusUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """閉じた受け口（D28）。入金は請求書の側で記録する。"""
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order_pay_by_invoice")


@router.delete("/orders/{order_id}", status_code=204,
               dependencies=[Depends(require_permission("orders.delete"))])
async def delete_order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """閉じた受け口（D17）。注文は消さずにキャンセルする。"""
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order_delete_use_cancel")


async def _allocation_view(
    db: AsyncSession, tenant_id: int, order_id: int, user_id: int, warnings: list[dict] | None = None,
):
    try:
        view = await order_flow.load_allocation_view(db, tenant_id, order_id)
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    if not await can_view_cost(db, tenant_id, user_id):
        _hide_costs(view)
    return OrderAllocationsResponse(**view, warnings=warnings or [])


def _hide_costs(view: dict) -> None:
    """orders.view_cost が無い人には、払い・小計・見込み利益を空で返す（仕入元名と数は返す）。"""
    view["purchase_shipping"] = None
    for item in view["items"]:
        item.update(cost_jpy=None, profit_jpy=None)
        for allocation in item["allocations"]:
            allocation.update(unit_cost=None, subtotal=None)


async def _commit_stock_change(db: AsyncSession, tenant_id: int) -> None:
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072
    await invalidate_dashboard_cache(tenant_id)


@router.get("/orders/{order_id}/allocations", response_model=OrderAllocationsResponse,
            dependencies=[Depends(require_permission("orders.view"))])
async def get_order_allocations(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """仕入れ中の画面の読み取り（商品行ごとの仕入元・払い・見込み利益）。"""
    return await _allocation_view(db, tenant_id, order_id, current_user.id)


@router.put("/orders/{order_id}/items/{order_item_id}/allocations", response_model=OrderAllocationsResponse,
            dependencies=[Depends(require_permission("orders.confirm_purchase"))])
async def replace_order_allocations(
    order_id: int,
    order_item_id: int,
    data: OrderAllocationsUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """商品行の仕入元の割り当てを全部入れ替える（D5・D54）。"""
    try:
        await order_flow.replace_allocations(
            db, tenant_id, order_id, order_item_id, data.allocations,
            actor_user_id=current_user.id, audit=record_audit_log,
        )
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    await _commit_stock_change(db, tenant_id)
    return await _allocation_view(db, tenant_id, order_id, current_user.id)


@router.post("/orders/{order_id}/purchase/confirm", response_model=OrderAllocationsResponse,
             dependencies=[Depends(require_permission("orders.confirm_purchase"))])
async def confirm_order_purchase(
    order_id: int,
    data: OrderPurchaseConfirmRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """仕入れを確定して発送待ちにする（D6）。"""
    try:
        warnings = await order_flow.confirm_purchase(
            db, tenant_id, order_id, purchase_shipping=data.purchase_shipping,
            actor_user_id=current_user.id, audit=record_audit_log,
        )
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    await _commit_stock_change(db, tenant_id)
    return await _allocation_view(db, tenant_id, order_id, current_user.id, warnings)


@router.post("/orders/{order_id}/purchase/unconfirm", response_model=OrderAllocationsResponse,
             dependencies=[Depends(require_permission("orders.confirm_purchase"))])
async def unconfirm_order_purchase(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """発送前の仕入れの確定を取り消す。"""
    try:
        await order_flow.unconfirm_purchase(
            db, tenant_id, order_id, actor_user_id=current_user.id, audit=record_audit_log,
        )
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    await _commit_stock_change(db, tenant_id)
    return await _allocation_view(db, tenant_id, order_id, current_user.id)


async def _commit_and_read_order(db: AsyncSession, tenant_id: int, order_id: int) -> OrderResponse:
    row = (await db.execute(
        text(f"SELECT {_SELECT_COLS} FROM {tenant_table_ref(db, tenant_id, 'orders')} WHERE id = :id"),
        {"id": order_id},
    )).mappings().one()
    response = await _order_response(db, tenant_id, row)
    await _commit_stock_change(db, tenant_id)
    return response


@router.post("/orders/{order_id}/ship", response_model=OrderResponse,
             dependencies=[Depends(require_permission("orders.update"))])
async def ship_order(
    order_id: int,
    data: OrderShipRequest | None = Body(default=None),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """発送を記録して完了にする（D18・D31）。"""
    try:
        await order_flow.ship_order(
            db, tenant_id, order_id, tracking_number=data.tracking_number if data else None,
            shipping_fee=data.shipping_fee if data else None,
            actor_user_id=current_user.id, audit=record_audit_log,
        )
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    return await _commit_and_read_order(db, tenant_id, order_id)


@router.post("/orders/{order_id}/trouble", response_model=OrderResponse,
             dependencies=[Depends(require_permission("orders.update"))])
async def mark_order_trouble(
    order_id: int,
    data: OrderTroubleRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """トラブルにする（理由が要る。在庫は動かさない）。"""
    try:
        await order_flow.mark_trouble(
            db, tenant_id, order_id, reason=data.reason, actor_user_id=current_user.id, audit=record_audit_log,
        )
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    return await _commit_and_read_order(db, tenant_id, order_id)


@router.post("/orders/{order_id}/trouble/resolve", response_model=OrderResponse,
             dependencies=[Depends(require_permission("orders.update"))])
async def resolve_order_trouble(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """トラブルから元の状態へ戻す。"""
    try:
        await order_flow.resolve_trouble(
            db, tenant_id, order_id, actor_user_id=current_user.id, audit=record_audit_log,
        )
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    return await _commit_and_read_order(db, tenant_id, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderResponse,
             dependencies=[Depends(require_permission("orders.update"))])
async def cancel_order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """注文をキャンセルにして取り置きを戻す（D14〜D16・D45）。

    支払い待ちの注文は請求書も取り消すため、invoices.void も要る（require_permission に2つ渡すと
    どちらか1つで通るので、状態を読んだ後に確かめる）。入金済みの請求書はそのまま残す（返金は別の記録）。
    """
    user_id = current_user.id

    async def _lock() -> dict | None:
        """請求書 → 注文 の順で鍵を取り、一緒に取り消す請求書を返す（無ければ None）。権限もここで見る。"""
        invoice, order = await order_flow.lock_for_cancel(db, order_id)
        if order["status"] != order_flow.AWAITING_PAYMENT or invoice is None or invoice["status"] == "voided":
            return None
        permissions = await auth_dependencies.load_user_permissions(db, tenant_id, user_id)
        if "invoices.void" not in permissions:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="権限がありません: invoices.void")
        return invoice

    try:
        void_target = await _lock()
        if void_target is not None:
            # 通信の間は鍵を持たない。PayPal の側を済ませてから、鍵を取り直す（D42）
            await db.commit()
            await reset_tenant_context(db, tenant_id)  # ADR-072
            paypal_number = await paypal_invoice_flow.withdraw_before_void(
                db, tenant_id, void_target["id"], actor_user_id=user_id, audit=record_audit_log
            )
            void_target = await _lock()
            if void_target is None:
                # PayPal と話している間に入金などで状態が変わった。支払い待ちのつもりのキャンセルは通さない
                raise order_flow.OrderFlowError("order_status_changed")
            current = (await db.execute(
                text("SELECT paypal_order_id FROM invoices WHERE id = :id"), {"id": void_target["id"]},
            )).scalar_one_or_none()
            if (current or None) != paypal_number:
                raise order_flow.OrderFlowError("paypal_invoice_changed")
        await order_flow.cancel_order(db, tenant_id, order_id, actor_user_id=user_id, audit=record_audit_log)
        if void_target is not None:
            await order_flow.void_invoice_row(db, void_target["id"], void_target["invoice_number"], "注文のキャンセル")
            await record_audit_log(
                db=db, tenant_id=tenant_id, user_id=user_id, action="void",
                table_name="invoices", record_id=void_target["id"], new_data={"status": "voided"},
            )
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    row = (await db.execute(
        text(f"SELECT {_SELECT_COLS} FROM {tenant_table_ref(db, tenant_id, 'orders')} WHERE id = :id"),
        {"id": order_id},
    )).mappings().one()
    response = await _order_response(db, tenant_id, row)
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072
    await invalidate_dashboard_cache(tenant_id)
    return response


# ---------------------------------------------------------------------------
# 返品の検品（order-returns 便4a）
# ---------------------------------------------------------------------------


def _hide_return_values(rows: list[dict], *, costs: bool, names: bool) -> None:
    """orders.view_cost が無い人には払いと単価を、仕入元名を出さない設定の会社では名前と番号を空にする。"""
    hidden = (() if costs else ("unit_cost", "current_unit_price", "new_unit_price")) + (
        () if names else ("supplier_id", "supplier_name")
    )
    for row in rows:
        row.update({key: None for key in hidden if key in row})


async def _returns_response(db: AsyncSession, tenant_id: int, order_id: int, visible: bool) -> OrderReturnsResponse:
    """visible は払いを見てよいか（can_view_cost を commit より前に呼んだ値）。"""
    try:
        view = await order_returns.load_view(db, tenant_id, order_id)
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    names = (await item_sources.load_supplier_name_settings(db, tenant_id))[1]
    _hide_return_values(view["allocations"], costs=visible, names=names)
    return OrderReturnsResponse(**view)


@router.get("/orders/{order_id}/returns", response_model=OrderReturnsResponse,
            dependencies=[Depends(require_permission("orders.view"))])
async def get_order_returns(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """返品の検品の窓の読み取り（割り当てごとの数と、今ある検品の記録）。"""
    visible = await can_view_cost(db, tenant_id, current_user.id)
    return await _returns_response(db, tenant_id, order_id, visible)


@router.post("/orders/{order_id}/returns/preview", response_model=OrderReturnsPreviewResponse,
             dependencies=[Depends(require_permission("orders.update"))])
async def preview_order_returns(
    order_id: int,
    data: OrderReturnsCreate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """保存した時の戻し先と単価の試し見（何も書かない）。"""
    visible = await can_view_cost(db, tenant_id, current_user.id)
    try:
        lines = await order_returns.preview(db, tenant_id, order_id, data)
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    _hide_return_values(lines, costs=visible, names=True)  # 試し見の返事に仕入元名は無い
    return OrderReturnsPreviewResponse(lines=lines)


@router.post("/orders/{order_id}/returns", response_model=OrderReturnsResponse,
             dependencies=[Depends(require_permission("orders.update"))])
async def create_order_returns(
    order_id: int,
    data: OrderReturnsCreate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """検品の結果を保存し、戻す分だけ自社在庫を増やす。"""
    visible = await can_view_cost(db, tenant_id, current_user.id)
    try:
        await order_returns.create_returns(
            db, tenant_id, order_id, data, actor_user_id=current_user.id, audit=record_audit_log,
        )
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    await _commit_stock_change(db, tenant_id)
    return await _returns_response(db, tenant_id, order_id, visible)


@router.post("/orders/{order_id}/returns/{return_id}/void", response_model=OrderReturnsResponse,
             dependencies=[Depends(require_permission("orders.update"))])
async def void_order_return(
    order_id: int,
    return_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """検品を取り消し、戻した分を自社在庫から引く。"""
    visible = await can_view_cost(db, tenant_id, current_user.id)
    try:
        await order_returns.void_return(
            db, tenant_id, order_id, return_id, actor_user_id=current_user.id, audit=record_audit_log,
        )
    except order_flow.OrderFlowError as exc:
        raise exc.as_http() from exc
    await _commit_stock_change(db, tenant_id)
    return await _returns_response(db, tenant_id, order_id, visible)
