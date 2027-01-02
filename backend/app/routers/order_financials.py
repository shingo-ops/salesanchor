from __future__ import annotations

"""
受注ごとの売上情報 API（order_financials）。

ADR-021 Phase 2 / Sprint 2: 売上計算 MVP
  - POST   /orders/{order_id}/financial — 新規作成（既存があれば 409）
  - GET    /orders/{order_id}/financial — 取得（不存在 404）
  - PATCH  /orders/{order_id}/financial — 部分更新（自動 updated_at）
  - DELETE /orders/{order_id}/financial — 削除（CASCADE 任せでも済むが明示削除用）
  - GET    /financials/monthly?year=&month=&staff_id= — 月次集計
    （staff_id は Phase 5 で活きる stub。受け取って全件集計する）

権限・テナント:
  - GET 系は require_permission("orders.view")。orders.view_cost が無い人には、仕入れ・費用・粗利の値を空で返す
  - write 系（POST / PATCH / DELETE）は require_permission("orders.update") と
    require_permission("orders.view_cost") の両方
  - Depends(get_current_tenant) で tenant スキーマを切替（既存 orders と同じ経路）

導出列 (cost_total / gross_profit / gross_profit_rate /
operating_profit_with_tax_refund) は Python 側で計算し、レスポンスに同梱する。
詳細は schemas.order_financial.compute_derived を参照。

変更履歴:
  2026-05-11: 初版（ADR-021 Phase 2 / Sprint 2）
"""

from decimal import Decimal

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
from app.schemas.order_financial import (
    MonthlySummaryResponse,
    OrderFinancialCreate,
    OrderFinancialResponse,
    OrderFinancialUpdate,
    SalesListResponse,
    SalesOrderItem,
    compute_derived,
)
from app.services import order_costs, order_flow
from app.services.audit import record_audit_log
from app.services.order_sales import (
    ACCOUNTS_RECEIVABLE,
    ADVANCE_RECEIVED,
    AWAITING_PAYMENT,
    can_view_cost,
    load_order_sales,
    load_sale_adjustments,
    profit_rate,
    sale_date,
    total_sales,
)
from app.services.time import _jst_month_range_utc

router = APIRouter()

# ADR-072 Phase 1: ローカル helper を削除し、`tenant_table_ref` を import 使用。


# DB 列のうち入出力対象のホワイトリスト。動的 UPDATE の組み立ては必ずこの集合
# 越しに通すこと（外部キー以外の任意フィールド書き換えを防ぐ）。
_NUMERIC_INPUT_COLUMNS: tuple[str, ...] = (
    "revenue_amount",
    "purchase_cost",
    "purchase_shipping",
    "paypal_fee",
    "wise_fee",
    "exchange_fee",
    "outsource_fee",
    "packing_fee",
    "ad_cost",
    "return_fee",
    "refund_amount",
    "commission_base_amount",
    "tax_refund",
)
_UPDATABLE_COLUMNS: frozenset[str] = frozenset(_NUMERIC_INPUT_COLUMNS + ("notes",))

# orders.view_cost が無い人には空で返す列（仕入れ・手数料・粗利と、そこから逆算できる列）
_HIDDEN_WITHOUT_VIEW_COST: tuple[str, ...] = (
    "purchase_cost", "purchase_shipping", "paypal_fee", "wise_fee", "exchange_fee",
    "outsource_fee", "packing_fee", "ad_cost", "return_fee", "refund_amount",
    "commission_base_amount", "tax_refund",
    "cost_total", "gross_profit", "gross_profit_rate", "operating_profit_with_tax_refund", "missing_costs",
)

# 請求書のある注文では、ほかの正本があるので手で書けない列（設計 §4-5）
_REFUSED_WITH_INVOICE: frozenset[str] = frozenset(
    {"purchase_shipping", "paypal_fee", "commission_base_amount", "tax_refund"}
)

_SELECT_COLS = """
    id, order_id, tenant_id,
    revenue_amount, purchase_cost, purchase_shipping,
    paypal_fee, wise_fee, exchange_fee,
    outsource_fee, packing_fee, ad_cost,
    return_fee, refund_amount,
    commission_base_amount, tax_refund,
    notes, created_at, updated_at
"""


async def _ensure_order_exists(db: AsyncSession, order_id: int, tenant_id: int) -> None:
    """受注の存在を確認する (Issue #565: schema prefix 明示)。"""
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


async def _fetch_financial_row(db: AsyncSession, order_id: int, tenant_id: int) -> dict | None:
    order_financials_t = tenant_table_ref(db, tenant_id, "order_financials")
    res = await db.execute(
        text(f"SELECT {_SELECT_COLS} FROM {order_financials_t} WHERE order_id = :order_id"),
        {"order_id": order_id},
    )
    row = res.mappings().first()
    return dict(row) if row else None


async def _build_response(
    db: AsyncSession, tenant_id: int, user_id: int, row: dict
) -> OrderFinancialResponse:
    """DB row から導出列を計算してレスポンスを組み立てる（commit より前に呼ぶ）。

    請求書のある注文の売上・仕入れ・粗利は order_sales の値。発送前は3つとも空。
    """
    enriched = dict(row)
    enriched.update(compute_derived(enriched))

    order_id = row["order_id"]
    orders_t = tenant_table_ref(db, tenant_id, "orders")
    order = (await db.execute(
        text(f"SELECT invoice_id, reservation_timing FROM {orders_t} WHERE id = :id"),
        {"id": order_id},
    )).mappings().one()
    rows = await load_order_sales(db, tenant_id=tenant_id, order_id=order_id)
    sale = rows[0] if rows else None

    if order["invoice_id"] is not None:
        shipped = sale is not None and sale.shipped
        revenue = sale.revenue if shipped else None
        gross = sale.gross if shipped else None
        purchase_cost = sale.purchase_cost if shipped else None
        cost_total = sale.total_cost if shipped else None
        tax_refund = None if gross is None else sale.tax_refund
        if gross is not None:  # 返品で外した分（全部の日）
            adjustments = await load_sale_adjustments(db, tenant_id=tenant_id, order_id=order_id)
            restocked = sum((a.restocked_cost for a in adjustments), Decimal(0))
            purchase_cost -= restocked
            cost_total -= restocked
            gross += restocked
            if tax_refund is not None:
                tax_refund -= sum((a.tax_refund_decrease for a in adjustments), Decimal(0))
        enriched.update(
            revenue_amount=revenue,
            purchase_cost=purchase_cost,
            cost_total=cost_total,
            gross_profit=gross,
            gross_profit_rate=profit_rate(gross, sale.billed_jpy if sale else None),
            operating_profit_with_tax_refund=(
                None if gross is None or tax_refund is None else gross + tax_refund
            ),
        )
    enriched["missing_costs"] = list(sale.missing_costs) if sale and sale.shipped else []
    enriched["has_invoice"] = order["invoice_id"] is not None
    enriched["sales_state"] = sale.sales_state if sale else None
    enriched["amounts_from_invoice"] = order_flow.is_invoice_order(order)

    if not await can_view_cost(db, tenant_id, user_id):
        enriched.update({name: None for name in _HIDDEN_WITHOUT_VIEW_COST})
    return OrderFinancialResponse(**enriched)


async def _refuse_values_from_invoice(db: AsyncSession, order_id: int, sent: set[str]) -> None:
    """請求書から作った注文では、売上と仕入れの金額を手で書けない（設計 §3-4）。

    請求書のある注文では、仕入れ送料・手数料・報酬の基準額・還付も手で書けない（正本がほかにある）。
    """
    if sent & {"revenue_amount", "purchase_cost"} and await order_flow.load_invoice_order_flag(db, order_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order_value_from_invoice")
    if sent & _REFUSED_WITH_INVOICE:
        source = await order_costs.load_cost_source(db, order_id)
        if source is not None and source["invoice_id"] is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order_value_from_invoice")


@router.post(
    "/orders/{order_id}/financial",
    response_model=OrderFinancialResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(require_permission("orders.update")),
        Depends(require_permission("orders.view_cost")),
    ],
)
async def create_order_financial(
    order_id: int,
    data: OrderFinancialCreate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """受注に売上情報を新規登録する。既存があれば 409。"""
    await _ensure_order_exists(db, order_id, tenant_id)
    await _refuse_values_from_invoice(db, order_id, data.model_fields_set)

    existing = await _fetch_financial_row(db, order_id, tenant_id)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="この受注の売上情報は既に登録されています",
        )

    payload = data.model_dump()
    params = {
        "tenant_id": tenant_id,
        "order_id": order_id,
        **{k: payload[k] for k in _NUMERIC_INPUT_COLUMNS},
        "notes": payload.get("notes"),
    }

    order_financials_t = tenant_table_ref(db, tenant_id, "order_financials")
    insert_sql = text(f"""
        INSERT INTO {order_financials_t} (
            tenant_id, order_id,
            revenue_amount, purchase_cost, purchase_shipping,
            paypal_fee, wise_fee, exchange_fee,
            outsource_fee, packing_fee, ad_cost,
            return_fee, refund_amount,
            commission_base_amount, tax_refund,
            notes
        ) VALUES (
            :tenant_id, :order_id,
            :revenue_amount, :purchase_cost, :purchase_shipping,
            :paypal_fee, :wise_fee, :exchange_fee,
            :outsource_fee, :packing_fee, :ad_cost,
            :return_fee, :refund_amount,
            :commission_base_amount, :tax_refund,
            :notes
        )
        RETURNING {_SELECT_COLS}
    """)
    result = await db.execute(insert_sql, params)
    row = result.mappings().first()

    await record_audit_log(
        db=db,
        tenant_id=tenant_id,
        user_id=current_user.id,
        action="create",
        table_name="order_financials",
        record_id=row["id"],
        new_data=data.model_dump(mode="json"),
    )
    response = await _build_response(db, tenant_id, current_user.id, dict(row))
    await db.commit()

    return response


@router.get(
    "/orders/{order_id}/financial",
    response_model=OrderFinancialResponse,
    dependencies=[Depends(require_permission("orders.view"))],
)
async def get_order_financial(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """受注の売上情報を取得する。"""
    row = await _fetch_financial_row(db, order_id, tenant_id)
    if not row:
        # 受注の有無は問わず 404（情報量を最小化）。
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:order_financial",
        )
    return await _build_response(db, tenant_id, current_user.id, row)


@router.patch(
    "/orders/{order_id}/financial",
    response_model=OrderFinancialResponse,
    dependencies=[
        Depends(require_permission("orders.update")),
        Depends(require_permission("orders.view_cost")),
    ],
)
async def update_order_financial(
    order_id: int,
    data: OrderFinancialUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """受注の売上情報を部分更新する（自動 updated_at）。"""
    old_row = await _fetch_financial_row(db, order_id, tenant_id)
    if not old_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:order_financial",
        )
    await _refuse_values_from_invoice(db, order_id, data.model_fields_set)

    update_data = data.model_dump(exclude_unset=True)
    # ホワイトリスト経由でのみ列を許可（FK / id / tenant_id / *_at は変更不可）
    update_data = {k: v for k, v in update_data.items() if k in _UPDATABLE_COLUMNS}
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="no_fields_to_update",
        )

    set_clauses = ", ".join(f"{k} = :{k}" for k in update_data)
    params = dict(update_data)
    params["order_id"] = order_id

    order_financials_t = tenant_table_ref(db, tenant_id, "order_financials")
    update_sql = text(f"""
        UPDATE {order_financials_t}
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
        table_name="order_financials",
        record_id=old_row["id"],
        old_data=old_row,
        new_data=update_data,
    )
    response = await _build_response(db, tenant_id, current_user.id, dict(new_row))
    await db.commit()

    return response


@router.delete(
    "/orders/{order_id}/financial",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(require_permission("orders.update")),
        Depends(require_permission("orders.view_cost")),
    ],
)
async def delete_order_financial(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """受注の売上情報を削除する（受注本体は残る）。"""
    old_row = await _fetch_financial_row(db, order_id, tenant_id)
    if not old_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:order_financial",
        )

    order_financials_t = tenant_table_ref(db, tenant_id, "order_financials")
    await db.execute(
        text(f"DELETE FROM {order_financials_t} WHERE order_id = :order_id"),
        {"order_id": order_id},
    )

    await record_audit_log(
        db=db,
        tenant_id=tenant_id,
        user_id=current_user.id,
        action="delete",
        table_name="order_financials",
        record_id=old_row["id"],
        old_data=old_row,
    )
    await db.commit()


@router.get(
    "/financials/monthly",
    response_model=MonthlySummaryResponse,
    dependencies=[Depends(require_permission("orders.view"))],
)
async def get_monthly_summary(
    year: int = Query(..., ge=2000, le=2999, description="集計対象年"),
    month: int = Query(..., ge=1, le=12, description="集計対象月（1-12）"),
    staff_id: int | None = Query(
        default=None,
        ge=1,
        description="担当者ID。Phase 5 で活きる stub（本 Sprint は受け取って全件集計）",
    ),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """月次集計（売上合計 / 仕入原価合計 / 粗利合計 / 件数 / 利益率）を返す。

    発送を記録した日（日本時間）がその月の注文だけを足す（D65）。staff_id は Phase 5 で受注 →
    担当者紐付けが入った時点で条件を足すため、今は受け取るだけ。
    """
    start, end = _jst_month_range_utc(year, month)
    rows = await load_order_sales(db, tenant_id=tenant_id, shipped_from=start, shipped_to=end)
    # 返品の調整は検品した（取り消した）月に数える。ほかの月に発送した注文の分も入る
    adjustments = await load_sale_adjustments(
        db, tenant_id=tenant_id, happened_from=sale_date(start), happened_to=sale_date(end),
    )
    totals = total_sales(rows, adjustments)
    visible = await can_view_cost(db, tenant_id, current_user.id)

    return MonthlySummaryResponse(
        year=year,
        month=month,
        count=len(rows),
        revenue_total=totals.revenue,
        cost_total=totals.cost if visible else None,
        gross_profit_total=totals.gross if visible else None,
        gross_profit_rate=totals.rate if visible else None,
        uncosted_orders=totals.uncosted_orders if visible else None,
        staff_id=staff_id,
    )


@router.get(
    "/financials/orders",
    response_model=SalesListResponse,
    dependencies=[Depends(require_permission("orders.view"))],
)
async def list_sales_orders(
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """売上管理一覧（区切り4）。

    数える注文を1件1行で返す。発送前の行は売上・仕入れ・粗利・率が空。
    合計は発送を記録した行だけを足し、残高3つは期間で絞らず状態ごとに足す。
    """
    rows = await load_order_sales(db, tenant_id=tenant_id)
    visible = await can_view_cost(db, tenant_id, current_user.id)

    adjustments = await load_sale_adjustments(db, tenant_id=tenant_id)
    restocked: dict[int, Decimal] = {}
    for a in adjustments:
        restocked[a.order_id] = restocked.get(a.order_id, Decimal(0)) + a.restocked_cost

    items: list[SalesOrderItem] = []
    balances = {AWAITING_PAYMENT: Decimal(0), ADVANCE_RECEIVED: Decimal(0), ACCOUNTS_RECEIVABLE: Decimal(0)}
    for row in rows:
        if row.sales_state in balances:
            balances[row.sales_state] += row.invoice_amount_jpy or Decimal(0)
        show_cost = visible and row.shipped
        back = restocked.get(row.order_id, Decimal(0))
        gross = None if row.gross is None else row.gross + back
        items.append(
            SalesOrderItem(
                order_id=row.order_id,
                order_number=row.order_number,
                company_name=row.company_name,
                contact_display_name=row.contact_display_name,
                currency=row.currency,
                created_at=row.created_at,
                revenue_amount=row.revenue,
                cost_total=None if not show_cost or row.total_cost is None else row.total_cost - back,
                gross_profit=gross if show_cost else None,
                gross_profit_rate=profit_rate(gross, row.billed_jpy) if show_cost else None,
                missing_costs=(list(row.missing_costs) if row.shipped else []) if visible else None,
                paid_at=row.paid_at,
                shipped_at=row.shipped_at,
                sales_state=row.sales_state,
                invoice_amount_jpy=row.invoice_amount_jpy,
                amounts_from_invoice=row.from_invoice,
            )
        )

    totals = total_sales(rows, adjustments)
    return SalesListResponse(
        items=items,
        count=len(items),
        revenue_total=totals.revenue,
        cost_total=totals.cost if visible else None,
        gross_profit_total=totals.gross if visible else None,
        gross_profit_rate=totals.rate if visible else None,
        uncosted_orders=totals.uncosted_orders if visible else None,
        awaiting_payment_total=balances[AWAITING_PAYMENT],
        advance_received_total=balances[ADVANCE_RECEIVED],
        accounts_receivable_total=balances[ACCOUNTS_RECEIVABLE],
    )
