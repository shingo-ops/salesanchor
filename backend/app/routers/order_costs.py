"""注文の費用を後から直す受け口（設計 compensation-page §4-5）。

- GET   /orders/{order_id}/costs — 今の値と、入力待ちの費用の名前（orders.view と orders.view_cost）
- PATCH /orders/{order_id}/costs — 送った欄だけを直す（orders.update と orders.view_cost）

書き先は invoices.payment_fee・order_purchase_details.purchase_shipping・order_shipping_details.est_shipping_fee。
"""
from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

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
from app.schemas.order_costs import OrderCostsResponse, OrderCostsUpdate
from app.services import order_costs
from app.services.audit import record_audit_log
from app.services.order_sales import load_order_sales

router = APIRouter()


def _tables(db: AsyncSession, tenant_id: int):
    return lambda name: tenant_table_ref(db, tenant_id, name)


async def _load_source(db: AsyncSession, tenant_id: int, order_id: int) -> dict:
    source = await order_costs.load_cost_source(db, order_id, _tables(db, tenant_id))
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:order")
    return source


async def _read(db: AsyncSession, tenant_id: int, order_id: int) -> OrderCostsResponse:
    source = await _load_source(db, tenant_id, order_id)
    table = _tables(db, tenant_id)
    has_invoice = source["invoice_id"] is not None
    shipping_fee, confirmed = order_costs.shipping_fee_yen(
        await order_costs.load_shipping_row(db, order_id, table), source,
    )
    sales = await load_order_sales(db, tenant_id=tenant_id, order_id=order_id)
    return OrderCostsResponse(
        order_id=order_id,
        payment_fee=source["payment_fee"],
        payment_fee_currency=source["currency"] if has_invoice else None,
        purchase_shipping=await order_costs.load_purchase_shipping(db, order_id, table),
        shipping_fee=shipping_fee,
        shipping_fee_confirmed=confirmed,
        missing_costs=list(sales[0].missing_costs) if sales else [],
    )


def _plain(values: dict) -> dict:
    """監査記録に入れる形（金額は文字列）。"""
    return {key: str(value) if isinstance(value, Decimal) else value for key, value in values.items()}


@router.get(
    "/orders/{order_id}/costs",
    response_model=OrderCostsResponse,
    dependencies=[
        Depends(require_permission("orders.view")),
        Depends(require_permission("orders.view_cost")),
    ],
)
async def get_order_costs(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
):
    return await _read(db, tenant_id, order_id)


@router.patch(
    "/orders/{order_id}/costs",
    response_model=OrderCostsResponse,
    dependencies=[
        Depends(require_permission("orders.update")),
        Depends(require_permission("orders.view_cost")),
    ],
)
async def update_order_costs(
    order_id: int,
    data: OrderCostsUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    sent = data.model_dump(exclude_unset=True)
    # 同時の直しや支払いの確定で監査の「直す前」が古くならないよう、読む前に鍵を取る。
    # 請求書、注文の順で鍵を取る（キャンセル・入金と同じ順。逆だと待ち合いになる）
    orders = _tables(db, tenant_id)("orders")
    found = (await db.execute(text(f"SELECT invoice_id FROM {orders} WHERE id = :id"), {"id": order_id})).first()
    if found is not None and found[0] is not None:
        await db.execute(
            text(f"SELECT id FROM {_tables(db, tenant_id)('invoices')} WHERE id = :id FOR UPDATE"), {"id": found[0]},
        )
    await db.execute(text(f"SELECT id FROM {orders} WHERE id = :id FOR UPDATE"), {"id": order_id})
    source = await _load_source(db, tenant_id, order_id)
    if source["invoice_id"] is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order_costs_need_invoice")
    if not sent:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="no_fields_to_update")

    table = _tables(db, tenant_id)
    shipping_fee, confirmed = order_costs.shipping_fee_yen(
        await order_costs.load_shipping_row(db, order_id, table), source,
    )
    if "shipping_fee" in sent and confirmed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order_shipping_fee_confirmed")
    if "payment_fee" in sent and source["invoice_status"] != "paid":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order_payment_not_recorded")

    before: dict = {}
    if "payment_fee" in sent:
        before["payment_fee"] = source["payment_fee"]
        await db.execute(
            text(
                f"UPDATE {table('invoices')} SET payment_fee = :fee, updated_at = CURRENT_TIMESTAMP "
                "WHERE id = :id"
            ),
            {"fee": sent["payment_fee"], "id": source["invoice_id"]},
        )
    if "purchase_shipping" in sent:
        before["purchase_shipping"] = await order_costs.load_purchase_shipping(db, order_id, table)
        await order_costs.save_purchase_shipping(db, tenant_id, order_id, sent["purchase_shipping"], table)
    if "shipping_fee" in sent:
        before["shipping_fee"] = shipping_fee
        await order_costs.save_est_shipping_fee(db, tenant_id, order_id, sent["shipping_fee"], table)

    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="update_costs", table_name="orders", record_id=order_id,
        old_data=_plain(before), new_data=_plain(sent),
    )
    response = await _read(db, tenant_id, order_id)
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072
    await invalidate_dashboard_cache(tenant_id)
    return response
