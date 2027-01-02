from __future__ import annotations

"""
受注ごとの仕入情報 API（order_purchase_details）。

ADR-021 Phase 4 / Sprint 4: 仕入情報 MVP
  - POST   /orders/{order_id}/purchase — 新規作成（既存があれば 409）
  - GET    /orders/{order_id}/purchase — 取得（不存在 404）
  - PATCH  /orders/{order_id}/purchase — 部分更新（自動 updated_at）
  - DELETE /orders/{order_id}/purchase — 削除（CASCADE 任せでも済むが明示削除用）
  - PATCH  /orders/{order_id}/purchase/status — 確定ショートカット
  - GET    /purchase/by-supplier?supplier_name=...&page=&per_page= — 仕入元別の取引履歴

権限・テナント:
  - require_permission("orders.view") for GET 系
  - require_permission("orders.update") for write 系
  - Depends(get_current_tenant) で tenant スキーマを切替（既存 orders と同じ経路）

設計:
  既存 purchase_orders テーブル（migration 007）とは別系統。本ルータが扱うのは
  受注 1 件 = 仕入情報 1 件の OrderFlow Manager 互換テーブル（migration 049）。
  仕入元マスタとの連携・ADR-014 在庫管理連携は本 Sprint スコープ外。

変更履歴:
  2026-05-11: 初版（ADR-021 Phase 4 / Sprint 4）
"""

import re

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_permission,
    tenant_table_ref,
)
from app.database import get_db
from app.models import User
from app.schemas.order_purchase_detail import (
    INPUT_FIELDS,
    OrderPurchaseDetailCreate,
    OrderPurchaseDetailResponse,
    OrderPurchaseDetailStatusUpdate,
    OrderPurchaseDetailUpdate,
    PurchaseBySupplierItem,
    PurchaseBySupplierResponse,
    compute_derived,
)
from app.services import order_flow
from app.services.audit import record_audit_log
from app.services.item_sources import load_supplier_name_settings
from app.services.order_sales import VIEW_COST_PERMISSION, can_view_cost

router = APIRouter()

# ADR-072 Phase 1: ローカル helper を削除し、`tenant_table_ref` を import 使用。


# DB 列のうち入出力対象のホワイトリスト。動的 INSERT / UPDATE の組み立ては必ず
# この集合を経由すること（外部キー以外の任意フィールド書き換えを防ぐ）。
_UPDATABLE_COLUMNS: frozenset[str] = frozenset(INPUT_FIELDS)

_SELECT_COLS = """
    id, order_id, tenant_id,
    purchase_staff, purchase_date, transaction_no,
    supplier_name, supplier_url,
    purchase_amount, purchase_quantity,
    purchase_total, purchase_shipping,
    carrier_name, waybill_no,
    purchase_note, purchase_status,
    created_at, updated_at
"""


# 仕入元検索キーワードのサニタイズ用パターン（orders.py と同じ方針）。
# psycopg のパラメータ化バインディングで SQL injection は防げるが、
# ILIKE のメタ文字（% と _）は意図しない 0/全件マッチを生むのでエスケープする。
_LIKE_ESCAPE_RE = re.compile(r"([\\%_])")


def _sanitize_search(keyword: str | None) -> str | None:
    """supplier_name 検索キーワードを ILIKE 用にサニタイズする。"""
    if not keyword:
        return None
    cleaned = keyword.strip()
    if not cleaned:
        return None
    cleaned = "".join(ch for ch in cleaned if ch.isprintable() or ch == " ")
    if not cleaned:
        return None
    return _LIKE_ESCAPE_RE.sub(r"\\\1", cleaned)


# 仕入元別履歴のソート許可カラム（SQL injection 対策のホワイトリスト）。
_SUPPLIER_SORTABLE_COLUMNS = {
    "created_at",
    "updated_at",
    "purchase_date",
    "purchase_total",
    "supplier_name",
}


async def _ensure_order_exists(db: AsyncSession, order_id: int, tenant_id: int) -> None:
    """受注の存在を確認する (Issue #766: schema prefix 明示)。"""
    orders_t = tenant_table_ref(db, tenant_id, "orders")
    res = await db.execute(
        text(f"SELECT id FROM {orders_t} WHERE id = :id"),
        {"id": order_id},
    )
    if not res.first():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:order",
        )


# 請求書から作った注文では、請求書と割り当てから決まるので受け取らない項目
_FROM_ALLOCATION_FIELDS = frozenset({"supplier_name", "purchase_amount", "purchase_total", "purchase_quantity"})


async def _refuse_values_from_invoice(db: AsyncSession, order_id: int, sent: set[str]) -> None:
    """請求書から作った注文では、割り当てから決まる項目と、確定の状態を受け取らない。
    確定の道は /purchase/confirm の1つだけ（D6・D30）。"""
    if not sent & (_FROM_ALLOCATION_FIELDS | {"purchase_status"}):
        return
    if not await order_flow.load_invoice_order_flag(db, order_id):
        return
    detail = "order_use_purchase_confirm" if "purchase_status" in sent else "order_value_from_invoice"
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


async def _fetch_purchase_row(db: AsyncSession, order_id: int, tenant_id: int) -> dict | None:
    order_purchase_details_t = tenant_table_ref(db, tenant_id, "order_purchase_details")
    res = await db.execute(
        text(f"SELECT {_SELECT_COLS} FROM {order_purchase_details_t} WHERE order_id = :order_id"),
        {"order_id": order_id},
    )
    row = res.mappings().first()
    return dict(row) if row else None


# 払いの項目。orders.view_cost が無い人は書けず、返事でも空になる
_PAYMENT_FIELDS: tuple[str, ...] = ("purchase_amount", "purchase_total", "purchase_shipping")
_HIDDEN_WITHOUT_VIEW_COST: tuple[str, ...] = _PAYMENT_FIELDS + ("total_with_shipping",)


def _build_response(row: dict, visible: bool) -> OrderPurchaseDetailResponse:
    """DB row から導出フィールドを計算してレスポンスを組み立てる。

    visible は払いを見てよいか（can_view_cost を commit より前に呼んだ値）。
    """
    enriched = dict(row)
    enriched.update(compute_derived(enriched))
    if not visible:
        enriched.update({name: None for name in _HIDDEN_WITHOUT_VIEW_COST})
    return OrderPurchaseDetailResponse(**enriched)


# 送られた中身で権限が要るかが決まる所で呼ぶ。403 の文は require_permission のものをそのまま使う
_require_view_cost = require_permission(VIEW_COST_PERMISSION)


@router.post(
    "/orders/{order_id}/purchase",
    response_model=OrderPurchaseDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("orders.update"))],
)
async def create_order_purchase(
    order_id: int,
    data: OrderPurchaseDetailCreate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """受注に仕入情報を新規登録する。既存があれば 409。"""
    await _ensure_order_exists(db, order_id, tenant_id)
    if data.model_fields_set & set(_PAYMENT_FIELDS):
        await _require_view_cost(current_user, tenant_id, db)
    visible = await can_view_cost(db, tenant_id, current_user.id)
    await _refuse_values_from_invoice(db, order_id, data.model_fields_set)

    existing = await _fetch_purchase_row(db, order_id, tenant_id)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="この受注の仕入情報は既に登録されています",
        )

    payload = data.model_dump(mode="python")
    # ホワイトリスト経由で列を制限。明示指定された列のみ INSERT し、
    # それ以外は DB の DEFAULT NULL / 0 / "" に任せる。
    insert_cols = ["tenant_id", "order_id"]
    insert_vals = [":tenant_id", ":order_id"]
    params: dict = {"tenant_id": tenant_id, "order_id": order_id}
    for col in INPUT_FIELDS:
        if col in payload:
            value = payload[col]
            # purchase_status の None は DB DEFAULT '' に丸める（NOT NULL 制約のため）
            if col == "purchase_status" and value is None:
                continue
            insert_cols.append(col)
            insert_vals.append(f":{col}")
            params[col] = value

    order_purchase_details_t = tenant_table_ref(db, tenant_id, "order_purchase_details")
    insert_sql = text(f"""
        INSERT INTO {order_purchase_details_t} ({', '.join(insert_cols)})
        VALUES ({', '.join(insert_vals)})
        RETURNING {_SELECT_COLS}
    """)
    result = await db.execute(insert_sql, params)
    row = result.mappings().first()

    await record_audit_log(
        db=db,
        tenant_id=tenant_id,
        user_id=current_user.id,
        action="create",
        table_name="order_purchase_details",
        record_id=row["id"],
        new_data=data.model_dump(mode="json", exclude_none=True),
    )
    await db.commit()

    return _build_response(dict(row), visible)


@router.get(
    "/orders/{order_id}/purchase",
    response_model=OrderPurchaseDetailResponse,
    dependencies=[Depends(require_permission("orders.view"))],
)
async def get_order_purchase(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """受注の仕入情報を取得する。"""
    row = await _fetch_purchase_row(db, order_id, tenant_id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:order_purchase",
        )
    return _build_response(row, await can_view_cost(db, tenant_id, current_user.id))


@router.patch(
    "/orders/{order_id}/purchase",
    response_model=OrderPurchaseDetailResponse,
    dependencies=[Depends(require_permission("orders.update"))],
)
async def update_order_purchase(
    order_id: int,
    data: OrderPurchaseDetailUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """受注の仕入情報を部分更新する（自動 updated_at）。"""
    old_row = await _fetch_purchase_row(db, order_id, tenant_id)
    if not old_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:order_purchase",
        )

    if data.model_fields_set & set(_PAYMENT_FIELDS):
        await _require_view_cost(current_user, tenant_id, db)
    visible = await can_view_cost(db, tenant_id, current_user.id)
    await _refuse_values_from_invoice(db, order_id, data.model_fields_set)
    update_data = data.model_dump(exclude_unset=True, mode="python")
    # ホワイトリスト経由でのみ列を許可（FK / id / tenant_id / *_at は変更不可）
    update_data = {k: v for k, v in update_data.items() if k in _UPDATABLE_COLUMNS}
    # purchase_status は NOT NULL 制約があるため、None を渡された場合は変更しない。
    if "purchase_status" in update_data and update_data["purchase_status"] is None:
        update_data.pop("purchase_status")
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="no_fields_to_update",
        )
    if "purchase_shipping" in update_data and update_data["purchase_shipping"] is None:
        old_row = await order_flow.refuse_blanking_order_cost(
            db, tenant_id, order_id, "purchase_shipping",
            lambda: _fetch_purchase_row(db, order_id, tenant_id),
        ) or old_row

    set_clauses = ", ".join(f"{k} = :{k}" for k in update_data)
    params = dict(update_data)
    params["order_id"] = order_id

    order_purchase_details_t = tenant_table_ref(db, tenant_id, "order_purchase_details")
    update_sql = text(f"""
        UPDATE {order_purchase_details_t}
        SET {set_clauses}, updated_at = NOW()
        WHERE order_id = :order_id
        RETURNING {_SELECT_COLS}
    """)
    result = await db.execute(update_sql, params)
    new_row = result.mappings().first()

    await record_audit_log(
        db=db,
        tenant_id=tenant_id,
        user_id=current_user.id,
        action="update",
        table_name="order_purchase_details",
        record_id=old_row["id"],
        old_data=old_row,
        new_data=update_data,
    )
    await db.commit()

    return _build_response(dict(new_row), visible)


@router.delete(
    "/orders/{order_id}/purchase",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(require_permission("orders.update")),
        Depends(require_permission("orders.view_cost")),
    ],
)
async def delete_order_purchase(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """受注の仕入情報を削除する（受注本体は残る）。"""
    old_row = await _fetch_purchase_row(db, order_id, tenant_id)
    if not old_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:order_purchase",
        )
    old_row = await order_flow.refuse_blanking_order_cost(
        db, tenant_id, order_id, "purchase_shipping",
        lambda: _fetch_purchase_row(db, order_id, tenant_id),
    ) or old_row

    order_purchase_details_t = tenant_table_ref(db, tenant_id, "order_purchase_details")
    await db.execute(
        text(f"DELETE FROM {order_purchase_details_t} WHERE order_id = :order_id"),
        {"order_id": order_id},
    )

    await record_audit_log(
        db=db,
        tenant_id=tenant_id,
        user_id=current_user.id,
        action="delete",
        table_name="order_purchase_details",
        record_id=old_row["id"],
        old_data=old_row,
    )
    await db.commit()


@router.patch(
    "/orders/{order_id}/purchase/status",
    response_model=OrderPurchaseDetailResponse,
    dependencies=[Depends(require_permission("orders.update"))],
)
async def update_order_purchase_status(
    order_id: int,
    data: OrderPurchaseDetailStatusUpdate | None = None,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """確定ショートカット。

    body 省略時は `purchase_status='confirmed'` に切り替える（最頻ユースケース）。
    body で `status: ""` を渡された場合は確認中に戻す（取り消し用途）。
    """
    # 請求書から作った注文の確定は /purchase/confirm だけ。詳細の行が無くても404にしない（D30）
    if await order_flow.load_invoice_order_flag(db, order_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order_use_purchase_confirm")

    old_row = await _fetch_purchase_row(db, order_id, tenant_id)
    if not old_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:order_purchase",
        )

    new_status: str = "confirmed"
    if data is not None and data.status is not None:
        new_status = data.status

    order_purchase_details_t = tenant_table_ref(db, tenant_id, "order_purchase_details")
    update_sql = text(f"""
        UPDATE {order_purchase_details_t}
        SET purchase_status = :status, updated_at = NOW()
        WHERE order_id = :order_id
        RETURNING {_SELECT_COLS}
    """)
    result = await db.execute(
        update_sql, {"status": new_status, "order_id": order_id}
    )
    new_row = result.mappings().first()

    await record_audit_log(
        db=db,
        tenant_id=tenant_id,
        user_id=current_user.id,
        action="update",
        table_name="order_purchase_details",
        record_id=old_row["id"],
        old_data={"purchase_status": old_row.get("purchase_status")},
        new_data={"purchase_status": new_status},
    )
    visible = await can_view_cost(db, tenant_id, current_user.id)
    await db.commit()

    return _build_response(dict(new_row), visible)


def _supplier_history_source(db: AsyncSession, tenant_id: int) -> str:
    """仕入元ごとの履歴の出どころ。請求書から作った注文は割り当て（注文と仕入元名ごとに1行）、
    それ以外の注文は仕入情報の行。1つの注文が両方から出ないようにする。"""
    details = tenant_table_ref(db, tenant_id, "order_purchase_details")
    orders = tenant_table_ref(db, tenant_id, "orders")
    items = tenant_table_ref(db, tenant_id, "order_items")
    allocations = tenant_table_ref(db, tenant_id, "order_item_allocations")
    return f"""
        SELECT
            d.id, d.order_id, o.order_number, d.purchase_date, d.transaction_no, d.supplier_name, d.supplier_url,
            d.purchase_amount, d.purchase_quantity, d.purchase_total, d.purchase_shipping, d.purchase_status,
            d.created_at, d.updated_at
        FROM {details} d
        LEFT JOIN {orders} o ON o.id = d.order_id
        WHERE o.reservation_timing IS NULL
        UNION ALL
        SELECT
            MIN(a.id), o.id, o.order_number, d.purchase_date, d.transaction_no, a.source_name, NULL,
            CASE WHEN COUNT(a.unit_cost) = COUNT(*) AND MIN(a.unit_cost) = MAX(a.unit_cost)
                 THEN MIN(a.unit_cost) END,
            SUM(a.quantity),
            CASE WHEN COUNT(a.unit_cost) = COUNT(*) THEN SUM(a.subtotal) END,
            d.purchase_shipping,
            CASE WHEN COUNT(a.confirmed_at) = COUNT(*) THEN 'confirmed' ELSE '' END,
            MIN(a.created_at), MAX(a.updated_at)
        FROM {allocations} a
        JOIN {items} i ON i.id = a.order_item_id
        JOIN {orders} o ON o.id = i.order_id
        LEFT JOIN {details} d ON d.order_id = o.id
        WHERE o.reservation_timing IS NOT NULL
        GROUP BY o.id, o.order_number, a.source_name, d.purchase_date, d.transaction_no, d.purchase_shipping
    """


@router.get(
    "/purchase/by-supplier",
    response_model=PurchaseBySupplierResponse,
    dependencies=[Depends(require_permission("orders.view"))],
)
async def list_purchase_by_supplier(
    supplier_name: str | None = Query(
        default=None,
        description="仕入元名の partial match キーワード（テナント内）",
    ),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    sort_by: str = Query(
        default="created_at",
        description="ソート対象。created_at / updated_at / purchase_date / purchase_total / supplier_name",
    ),
    sort_order: str = Query(
        default="desc",
        description="asc / desc",
    ),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """仕入元別の取引履歴を一覧取得する（テナント単位 / partial match / ページング）。

    ADR-021 第 2 節 AC-002 の最小実装。orders テーブルに LEFT JOIN して
    order_number を返し、画面側の「仕入元 → 過去の受注」遷移に使う。
    """
    if sort_by not in _SUPPLIER_SORTABLE_COLUMNS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"sort_by は {sorted(_SUPPLIER_SORTABLE_COLUMNS)} のいずれかを指定してください",
        )
    sort_order_lc = (sort_order or "desc").lower()
    if sort_order_lc not in ("asc", "desc"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="sort_order は asc / desc を指定してください",
        )
    sort_dir = "DESC" if sort_order_lc == "desc" else "ASC"

    sanitized = _sanitize_search(supplier_name)

    # D40: 受注管理で仕入元名を出さない会社は、名前を返さず、名前での検索と並べ替えも断る
    show_names = (await load_supplier_name_settings(db, tenant_id))[1]
    if not show_names and (sanitized or sort_by == "supplier_name"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="supplier_names_hidden",
        )

    # 並び順から払いの大小が分かるので、払いを見られない人には払いでの並べ替えを断る
    if sort_by == "purchase_total":
        await _require_view_cost(current_user, tenant_id, db)
    visible = await can_view_cost(db, tenant_id, current_user.id)

    where_sql = ""
    params: dict = {}
    if sanitized:
        where_sql = "WHERE p.supplier_name ILIKE :supplier_search ESCAPE '\\'"
        params["supplier_search"] = f"%{sanitized}%"

    source_sql = _supplier_history_source(db, tenant_id)
    count_sql = text(f"""
        SELECT COUNT(*) AS total
        FROM ({source_sql}) p
        {where_sql}
    """)
    cnt_res = await db.execute(count_sql, params)
    total_row = cnt_res.mappings().first()
    total = int(total_row["total"]) if total_row and total_row["total"] is not None else 0

    offset = (page - 1) * per_page
    list_params = dict(params)
    list_params["limit"] = per_page
    list_params["offset"] = offset

    list_sql = text(f"""
        SELECT
            p.id, p.order_id, p.order_number,
            p.purchase_date, p.transaction_no,
            p.supplier_name, p.supplier_url,
            p.purchase_amount, p.purchase_quantity,
            p.purchase_total, p.purchase_shipping,
            p.purchase_status,
            p.created_at, p.updated_at
        FROM ({source_sql}) p
        {where_sql}
        ORDER BY p.{sort_by} {sort_dir}, p.id DESC
        LIMIT :limit OFFSET :offset
    """)
    res = await db.execute(list_sql, list_params)
    rows = [dict(r) for r in res.mappings().all()]
    if not show_names:
        rows = [{**r, "supplier_name": None, "supplier_url": None} for r in rows]
    if not visible:
        rows = [{**r, **{name: None for name in _PAYMENT_FIELDS}} for r in rows]

    items = [PurchaseBySupplierItem(**r) for r in rows]
    return PurchaseBySupplierResponse(
        items=items,
        total=total,
        page=page,
        per_page=per_page,
        supplier_name=supplier_name,
    )
