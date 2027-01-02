"""注文の状態と在庫を動かす唯一の部品（invoice-order-link 便2-API・ADR-1098・D29）。

この部品は commit も rollback もしない。呼ぶ側が commit し、そのあと会社を付け直す（ADR-072）。
表は会社の部屋を search_path が指している前提で読み書きする。

- `orders.status`・`orders.paid_at`・`order_shipping_details.shipped_at`・`order_item_allocations`
  を書き換えるのは、この部品だけ。
- 行の鍵は 請求書 → 注文 → 自社在庫（番号の小さい順にまとめて1文）→ 割り当て の順に取る。
  鍵を取った後の値で計算する。割り当てを入れる前に自社在庫の鍵を取る（外部キーの弱い鍵と行き違わないため）。
- 記録（監査）には、注文の番号・前後の状態・件数だけを書く（仕入元名・払い・備考・理由の本文は書かない）。
  記録の関数は呼ぶ側が `audit=` で渡す（受け口ごとに差し替えられる今の形に合わせる）。
"""
from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import tenant_table_ref
from app.services import compensation_roles, item_sources, order_costs
from app.services.audit import record_audit_log
from app.services.customer_conversion import promote_lead_if_customer
from app.services.inventory_reservation import release_reservation, reserve_available, reserve_qty, ship_qty
from app.services.inventory_sources import SOURCE_KIND_OWN
from app.services.invoice_totals import line_amount_jpy
from app.services.payment_dates import PAID_AT_SQL

AWAITING_PAYMENT = "awaiting_payment"
SOURCING = "sourcing"
AWAITING_SHIPPING = "awaiting_shipping"
COMPLETED = "completed"
TROUBLE = "trouble"
CANCELLED = "cancelled"

Audit = Callable[..., Awaitable[None]]

# 発送していない注文だけがキャンセルできる（4-2）
_CANCELLABLE = (AWAITING_PAYMENT, SOURCING, AWAITING_SHIPPING, TROUBLE)

_ALLOCATION_COPY = (
    "source_kind, supplier_id, own_inventory_id, source_name, quantity, unit_cost, "
    "feed_row_id, feed_posted_at, unit, bundle_size, sort_order"
)


class OrderFlowError(Exception):
    """注文の流れで断る時の例外。受け口が HTTPException に替える。"""

    def __init__(self, code: str, http_status: int = 409, detail: Any = None):
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.detail = code if detail is None else detail

    def as_http(self) -> HTTPException:
        return HTTPException(status_code=self.http_status, detail=self.detail)


def _in_clause(prefix: str, values: list[int]) -> tuple[str, dict[str, int]]:
    """IN (...) の文と値。SQLite の試験でも同じ文が動くように ANY は使わない。"""
    params = {f"{prefix}{n}": v for n, v in enumerate(values)}
    return ", ".join(f":{k}" for k in params), params


def _stock_short(product_name: str, required: int, available: int) -> OrderFlowError:
    return OrderFlowError(
        "order_stock_short",
        detail={
            "code": "order_stock_short", "product_name": product_name,
            "required": required, "available": available,
        },
    )


async def _lock_own_rows(db: AsyncSession, tenant_id: int, own_ids: list[int]) -> dict[int, dict]:
    """使う自社在庫の行を、番号の小さい順にまとめて1文で鍵を取る。"""
    ids = sorted(set(own_ids))
    if not ids:
        return {}
    clause, params = _in_clause("o", ids)
    rows = (await db.execute(
        text(
            "SELECT id, physical_qty, reserved_qty FROM own_inventory "
            f"WHERE tenant_id = :tid AND id IN ({clause}) ORDER BY id FOR UPDATE"
        ),
        {"tid": tenant_id, **params},
    )).mappings().all()
    return {int(r["id"]): dict(r) for r in rows}


async def _order_allocations(db: AsyncSession, order_id: int, *, lock: bool = False) -> list[dict]:
    """注文の割り当て全部（番号順）。"""
    rows = (await db.execute(
        text(
            "SELECT id, order_item_id, source_kind, own_inventory_id, quantity, unit_cost, reserved_qty, "
            "shipped_qty, confirmed_at FROM order_item_allocations "
            "WHERE order_item_id IN (SELECT id FROM order_items WHERE order_id = :oid) ORDER BY id"
            + (" FOR UPDATE" if lock else "")
        ),
        {"oid": order_id},
    )).mappings().all()
    return [dict(r) for r in rows]


def _own_ids(allocations: list[dict]) -> list[int]:
    return [int(a["own_inventory_id"]) for a in allocations if a["source_kind"] == SOURCE_KIND_OWN]


async def _lock_order_stock(db: AsyncSession, tenant_id: int, order_id: int) -> list[dict]:
    """注文が使う自社在庫 → 割り当て の順に鍵を取り、鍵を取った後の割り当てを返す。"""
    await _lock_own_rows(db, tenant_id, _own_ids(await _order_allocations(db, order_id)))
    return await _order_allocations(db, order_id, lock=True)


async def _set_reserved(db: AsyncSession, allocation_id: int, reserved: int) -> None:
    await db.execute(
        text("UPDATE order_item_allocations SET reserved_qty = :r, updated_at = NOW() WHERE id = :id"),
        {"r": reserved, "id": allocation_id},
    )


async def _release_all(db: AsyncSession, tenant_id: int, allocations: list[dict]) -> int:
    """取り置きを全部戻す。戻す数は reserved_qty から決める。"""
    released = 0
    for a in allocations:
        if a["reserved_qty"] > 0:
            await release_reservation(db, int(a["own_inventory_id"]), a["reserved_qty"], tenant_id)
            await _set_reserved(db, a["id"], 0)
            released += a["reserved_qty"]
    return released


async def _lock_order(db: AsyncSession, order_id: int) -> dict:
    row = (await db.execute(
        text(
            "SELECT id, order_number, status, invoice_id, reservation_timing, paid_at, shipped_at, tracking_number "
            "FROM orders WHERE id = :id FOR UPDATE"
        ),
        {"id": order_id},
    )).mappings().first()
    if row is None:
        raise OrderFlowError("not_found:order", 404)
    return dict(row)


async def _change_status(
    db: AsyncSession, order_id: int, current: str, new: str, *, set_sql: str = "", params: dict | None = None,
) -> None:
    """今の状態を条件にして状態を変える。0件なら order_status_changed。"""
    changed = (await db.execute(
        text(
            f"UPDATE orders SET status = :new_status{set_sql}, updated_at = NOW() "
            "WHERE id = :id AND status = :current_status RETURNING id"
        ),
        {**(params or {}), "new_status": new, "id": order_id, "current_status": current},
    )).first()
    if changed is None:
        raise OrderFlowError("order_status_changed")


async def _audit(
    audit: Audit, db: AsyncSession, tenant_id: int, actor_user_id: int | None, action: str, order: dict,
    *, before: str | None, after: str, **counts: int,
) -> None:
    # 裏から届く入金（PayPal）には操作した人がいないので、記録は残さない（audit_logs.user_id は必須）
    if actor_user_id is None:
        return
    await audit(
        db=db, tenant_id=tenant_id, user_id=actor_user_id, action=action,
        table_name="orders", record_id=order["id"],
        old_data=None if before is None else {"status": before},
        new_data={"order_number": order["order_number"], "status": after, **counts},
    )


def is_invoice_order(order: dict) -> bool:
    """請求書から作った注文か（`reservation_timing` を書くのはこの部品だけ。invoice_id では見分けない）。"""
    return order["reservation_timing"] is not None


async def load_invoice_order_flag(db: AsyncSession, order_id: int) -> bool | None:
    """注文が請求書から作った物か。注文が無ければ None。"""
    row = (await db.execute(
        text("SELECT reservation_timing FROM orders WHERE id = :id"), {"id": order_id},
    )).mappings().first()
    return None if row is None else is_invoice_order(dict(row))


async def refuse_blanking_order_cost(
    db: AsyncSession, tenant_id: int, order_id: int, column: str,
    fetch_row: Callable[[], Awaitable[dict | None]],
) -> dict | None:
    """費用の欄を空に戻す直しと、行の削除の前に呼ぶ。請求書から作った注文で、今の値が入っていれば409。

    仕入れの確定とすれ違わないよう、注文の行の鍵を取ってから今の行を読む。返すのは鍵を取った後に読んだ行
    （監査の直す前の値に使う）。請求書の無い注文は鍵を取らず None。
    """
    if not await load_invoice_order_flag(db, order_id):
        return None
    orders_t = tenant_table_ref(db, tenant_id, "orders")
    await db.execute(text(f"SELECT id FROM {orders_t} WHERE id = :id FOR UPDATE"), {"id": order_id})
    row = await fetch_row()
    if row is not None and row[column] is not None:
        raise HTTPException(status_code=409, detail="order_cost_cannot_be_blank")
    return row


async def load_reservation_timing(db: AsyncSession, tenant_id: int) -> str:
    """会社の取り置きのタイミング。行が無い会社は on_issue。"""
    value = (await db.execute(
        text("SELECT reservation_timing FROM public.tenant_settings WHERE tenant_id = :tid"),
        {"tid": tenant_id},
    )).scalar_one_or_none()
    return value or "on_issue"


# ---------------------------------------------------------------------------
# 発行で注文を作る（D1・D2・D3・D32・D33・D34、設計 3-3）
# ---------------------------------------------------------------------------

# 発送先の行の列と、その長さ（超える分は切る。長い値で発行が止まらないようにする）
_SHIP_COLUMNS = (
    ("recipient_name", "recipient_name", 255), ("phone", "phone", 50), ("email", "email", 255),
    ("tax_number", "tax_id", 100), ("tax_id", "tax_id", 100),
    ("address1", "address_line_1", 255), ("address2", "address_line_2", 255), ("address3", "address_line_3", 255),
    ("city", "city", 100), ("state_code", "state", 20), ("zip_code", "postal_code", 50),
    ("country_code", "country", 10),
)


async def _insert_shipping_row(db: AsyncSession, tenant_id: int, order_id: int, snapshot: Any) -> None:
    """請求書の宛先の控えから発送先の行を1つ作る。控えが空なら宛先が空の行。"""
    if isinstance(snapshot, str):
        snapshot = json.loads(snapshot)
    snapshot = snapshot or {}
    values = {}
    for column, key, size in _SHIP_COLUMNS:
        value = snapshot.get(key)
        # 古い控えは住所1〜3が無く address だけのことがある
        if column == "address1" and value is None and "address_line_1" not in snapshot:
            value = snapshot.get("address")
        values[column] = None if value in (None, "") else str(value)[:size]
    columns = ", ".join(values)
    binds = ", ".join(f":{c}" for c in values)
    await db.execute(
        text(
            f"INSERT INTO order_shipping_details (order_id, tenant_id, {columns}) "
            f"VALUES (:order_id, :tenant_id, {binds})"
        ),
        {"order_id": order_id, "tenant_id": tenant_id, **values},
    )


async def create_order_from_invoice(
    db: AsyncSession, tenant_id: int, invoice_id: int, *, actor_user_id: int | None, reserve: bool = True,
    audit: Audit = record_audit_log,
) -> int:
    """請求書1件から注文1件を作り、注文の番号（id）を返す。reserve=False は取り置かない（D27）。"""
    invoice = (await db.execute(
        text(
            "SELECT id, invoice_number, company_id, contact_id, currency, total_amount, shipping_fee, "
            "ship_to_snapshot, status, paid_at, exchange_rate_usd FROM invoices WHERE id = :id FOR UPDATE"
        ),
        {"id": invoice_id},
    )).mappings().first()
    if invoice is None:
        raise OrderFlowError("not_found:invoice", 404)
    if (await db.execute(text("SELECT id FROM orders WHERE invoice_id = :iid"), {"iid": invoice_id})).first():
        raise OrderFlowError("order_already_exists")

    items = [dict(r) for r in (await db.execute(
        text(
            "SELECT id, product_id, product_name, name_en, condition, unit, bundle_size, weight, hs_code, "
            "quantity, unit_price, subtotal, sort_order FROM invoice_items "
            "WHERE invoice_id = :iid ORDER BY sort_order, id"
        ),
        {"iid": invoice_id},
    )).mappings().all()]
    own_sources = [dict(r) for r in (await db.execute(
        text(
            "SELECT s.id, s.invoice_item_id, s.own_inventory_id, s.quantity FROM invoice_item_sources s "
            "JOIN invoice_items i ON i.id = s.invoice_item_id "
            "WHERE i.invoice_id = :iid AND s.source_kind = :own ORDER BY i.sort_order, i.id, s.sort_order, s.id"
        ),
        {"iid": invoice_id, "own": SOURCE_KIND_OWN},
    )).mappings().all()]

    timing = await load_reservation_timing(db, tenant_id)
    paid = invoice["status"] == "paid"
    status = SOURCING if paid else AWAITING_PAYMENT
    order_number = f"ORD-{invoice['invoice_number']}"
    order_id = (await db.execute(
        text(
            "INSERT INTO orders (tenant_id, company_id, contact_id, invoice_id, order_number, total_amount, "
            "currency, status, shipping_fee, paid_at, reservation_timing) "
            "VALUES (:tid, :company_id, :contact_id, :iid, :num, :total, :currency, :status, :fee, :paid_at, "
            ":timing) RETURNING id"
        ),
        {
            "tid": tenant_id, "company_id": invoice["company_id"], "contact_id": invoice["contact_id"],
            "iid": invoice_id, "num": order_number, "total": invoice["total_amount"],
            "currency": invoice["currency"], "status": status, "fee": invoice["shipping_fee"],
            "paid_at": invoice["paid_at"] if paid else None, "timing": timing,
        },
    )).scalar_one()

    stock = await _lock_own_rows(db, tenant_id, [int(s["own_inventory_id"]) for s in own_sources])
    reserving = reserve and timing == "on_issue"
    if reserving:
        names = {i["id"]: i["product_name"] for i in items}
        needed: dict[int, int] = {}
        for source in own_sources:
            own_id = int(source["own_inventory_id"])
            needed[own_id] = needed.get(own_id, 0) + source["quantity"]
            row = stock.get(own_id)
            available = 0 if row is None else row["physical_qty"] - row["reserved_qty"]
            if needed[own_id] > available:
                raise _stock_short(names[source["invoice_item_id"]], needed[own_id], max(0, available))

    for item in items:
        order_item_id = (await db.execute(
            text(
                "INSERT INTO order_items (tenant_id, order_id, invoice_item_id, product_id, product_name, "
                "name_en, condition, unit, bundle_size, weight, hs_code, quantity, unit_price, subtotal, "
                "sort_order, exchange_rate_usd) VALUES (:tid, :oid, :iiid, :product_id, :product_name, "
                ":name_en, :condition, :unit, :bundle_size, :weight, :hs_code, :quantity, :unit_price, "
                ":subtotal, :sort_order, :rate_usd) RETURNING id"
            ),
            {
                **{k: item[k] for k in (
                    "product_id", "product_name", "name_en", "condition", "unit", "bundle_size", "weight",
                    "hs_code", "quantity", "unit_price", "subtotal", "sort_order",
                )},
                "tid": tenant_id, "oid": order_id, "iiid": item["id"], "rate_usd": invoice["exchange_rate_usd"],
            },
        )).scalar_one_or_none()
        if order_item_id is None:
            continue
        await db.execute(
            text(
                f"INSERT INTO order_item_allocations (order_item_id, {_ALLOCATION_COPY}) "
                f"SELECT :order_item_id, {_ALLOCATION_COPY} FROM invoice_item_sources "
                "WHERE invoice_item_id = :iiid ORDER BY sort_order, id"
            ),
            {"order_item_id": order_item_id, "iiid": item["id"]},
        )

    inserted = (await db.execute(
        text("SELECT COUNT(*) FROM order_items WHERE order_id = :oid"), {"oid": order_id},
    )).scalar_one()
    if inserted != len(items):
        raise OrderFlowError("order_item_count_mismatch")

    await _insert_shipping_row(db, tenant_id, order_id, invoice["ship_to_snapshot"])

    if reserving:
        for a in await _order_allocations(db, order_id, lock=True):
            if a["source_kind"] == SOURCE_KIND_OWN:
                await reserve_qty(db, int(a["own_inventory_id"]), a["quantity"], tenant_id)
                await _set_reserved(db, a["id"], a["quantity"])

    await compensation_roles.record_role(db, tenant_id, order_id, "order", actor_user_id)
    await _audit(
        audit, db, tenant_id, actor_user_id, "create", {"id": order_id, "order_number": order_number},
        before=None, after=status, items=len(items),
    )
    return order_id


# ---------------------------------------------------------------------------
# 入金（D28・D41、4-3 の「入金」）
# ---------------------------------------------------------------------------


async def _reserve_as_possible(db: AsyncSession, tenant_id: int, order_id: int) -> None:
    """支払い受取の設定: 取れる分だけ取り置く。足りなくても断らない（D4）。"""
    for a in await _lock_order_stock(db, tenant_id, order_id):
        if a["source_kind"] != SOURCE_KIND_OWN:
            continue
        got = await reserve_available(db, int(a["own_inventory_id"]), a["quantity"] - a["reserved_qty"], tenant_id)
        if got:
            await _set_reserved(db, a["id"], a["reserved_qty"] + got)


async def mark_invoice_paid(
    db: AsyncSession, tenant_id: int, invoice_id: int, *, actor_user_id: int | None, via: str, paid_at: Any,
    payment_fee: Any = None, payment_method: str | None = None, payment_fee_currency: str | None = None,
    audit: Audit = record_audit_log,
) -> bool:
    """請求書を入金済みにし、注文を仕入れ中へ進める。請求書が発行済み・期限切れでなければ False。

    payment_fee は請求書の通貨。payment_method は PayPal の入口だけが渡し、その手数料の通貨が
    請求書と違う時は手数料を空にする（入金は止めない）。手の入金は手段の列を変えない。
    """
    extra = ""
    params: dict[str, Any] = {"id": invoice_id, "paid_at": paid_at}
    if payment_method is not None:
        if payment_fee is not None and payment_fee_currency:
            currency = (await db.execute(
                text("SELECT currency FROM invoices WHERE id = :id"), {"id": invoice_id},
            )).scalar_one_or_none()
            if payment_fee_currency.upper() != (currency or "JPY").upper():
                payment_fee = None
        extra = ", payment_fee = :fee, payment_method = :payment_method"
        params.update(fee=payment_fee, payment_method=payment_method)
    elif payment_fee is not None:
        extra = ", payment_fee = :fee"
        params["fee"] = payment_fee
    invoice = (await db.execute(
        text(
            f"UPDATE invoices SET status = 'paid', paid_at = {PAID_AT_SQL}{extra}, updated_at = NOW() "
            "WHERE id = :id AND status IN ('issued', 'overdue') RETURNING company_id, paid_at"
        ),
        params,
    )).mappings().first()
    if invoice is None:
        return False

    # 注文の無い請求書（この便の前に発行したもの）は、請求書だけを入金済みにする
    found = (await db.execute(
        text("SELECT id FROM orders WHERE invoice_id = :iid"), {"iid": invoice_id},
    )).first()
    if found is not None:
        order = await _lock_order(db, found[0])
        if order["status"] == AWAITING_PAYMENT:
            await _change_status(
                db, order["id"], AWAITING_PAYMENT, SOURCING,
                set_sql=", paid_at = :paid_at", params={"paid_at": invoice["paid_at"]},
            )
            if order["reservation_timing"] == "on_payment":
                await _reserve_as_possible(db, tenant_id, order["id"])
            await _audit(audit, db, tenant_id, actor_user_id, "paid", order, before=AWAITING_PAYMENT, after=SOURCING)

    by_company = via in ("invoice_pay", "invoice_paypal_check")
    await promote_lead_if_customer(
        db, tenant_id, None,
        company_id=invoice["company_id"] if by_company else None,
        invoice_id=None if by_company else invoice_id,
        actor_user_id=actor_user_id, via=via,
    )
    return True


# ---------------------------------------------------------------------------
# 取り消しとキャンセル（D14・D15・D16・D41・D45）
# ---------------------------------------------------------------------------


async def cancel_order(
    db: AsyncSession, tenant_id: int, order_id: int, *, actor_user_id: int | None, audit: Audit = record_audit_log,
) -> None:
    """発送していない注文だけをキャンセルにし、取り置きを全部戻す。"""
    order = await _lock_order(db, order_id)
    shipped = order["shipped_at"] is not None or (await db.execute(
        text("SELECT 1 FROM order_shipping_details WHERE order_id = :oid AND shipped_at IS NOT NULL"),
        {"oid": order_id},
    )).first() is not None
    if order["status"] not in _CANCELLABLE or shipped:
        raise OrderFlowError("order_status_not_allowed")
    released = await _release_all(db, tenant_id, await _lock_order_stock(db, tenant_id, order_id))
    await _change_status(db, order_id, order["status"], CANCELLED, set_sql=", cancelled_at = NOW()")
    await _audit(
        audit, db, tenant_id, actor_user_id, "cancel", order, before=order["status"], after=CANCELLED, released=released,
    )


async def cancel_order_of_voided_invoice(
    db: AsyncSession, tenant_id: int, invoice_id: int, *, actor_user_id: int | None,
    audit: Audit = record_audit_log,
) -> None:
    """請求書を取り消す時に、同じ取引で注文もキャンセルにする（D14）。呼ぶ側は請求書の行の鍵を持つこと。"""
    found = (await db.execute(
        text("SELECT id FROM orders WHERE invoice_id = :iid"), {"iid": invoice_id},
    )).first()
    if found is None:
        return
    if (await _lock_order(db, found[0]))["status"] == CANCELLED:
        return
    await cancel_order(db, tenant_id, found[0], actor_user_id=actor_user_id, audit=audit)


async def lock_for_cancel(db: AsyncSession, order_id: int) -> tuple[dict | None, dict]:
    """キャンセルの前に 請求書 → 注文 の順で鍵を取り、(請求書, 注文) を返す。"""
    found = (await db.execute(text("SELECT invoice_id FROM orders WHERE id = :id"), {"id": order_id})).first()
    if found is None:
        raise OrderFlowError("not_found:order", 404)
    invoice = None
    if found[0] is not None:
        row = (await db.execute(
            text("SELECT id, invoice_number, status FROM invoices WHERE id = :id FOR UPDATE"), {"id": found[0]},
        )).mappings().first()
        invoice = None if row is None else dict(row)
    return invoice, await _lock_order(db, order_id)


async def void_invoice_row(db: AsyncSession, invoice_id: int, invoice_number: str, reason: str) -> None:
    """請求書を取り消し済みにする（番号に [VOID] を付ける決まりは今のまま）。呼ぶ側は行の鍵を持つこと。

    ここは DB を書くだけ。PayPal の請求番号がある時の PayPal 側の取り下げは、呼ぶ側（請求書の取り消し・
    注文のキャンセル）が、行の鍵を持たない状態で paypal_invoice_flow.withdraw_before_void を呼んで済ませる。
    """
    await db.execute(
        text(
            "UPDATE invoices SET status = 'voided', invoice_number = :vnum, voided_at = NOW(), "
            "void_reason = :reason, updated_at = NOW() WHERE id = :id"
        ),
        {"id": invoice_id, "vnum": f"[VOID]{invoice_number}", "reason": reason},
    )


# ---------------------------------------------------------------------------
# 仕入れ中（D4〜D6・D9・D10・D12・D13・D33・D53・D54、4-3）
# ---------------------------------------------------------------------------

# 仕入れを直せる状態。発送待ちは確定済みなので、先に確定を取り消す
_EDITABLE = (AWAITING_PAYMENT, SOURCING)
# 取り置くタイミングの設定（none は取り置かない）
_RESERVING_TIMINGS = ("on_issue", "on_payment", "on_purchase")

_ITEM_COLUMNS = (
    "id, product_id, product_name, condition, unit, bundle_size, quantity, unit_price"
)
_ALLOCATION_VIEW = (
    "id, order_item_id, source_kind, supplier_id, own_inventory_id, source_name, quantity, unit_cost, subtotal, "
    "unit, bundle_size, feed_row_id, feed_posted_at, reserved_qty, shipped_qty, confirmed_at, sort_order"
)


async def _available(db: AsyncSession, tenant_id: int, own_id: int) -> int:
    row = (await db.execute(
        text("SELECT physical_qty, reserved_qty FROM own_inventory WHERE id = :id AND tenant_id = :tid"),
        {"id": own_id, "tid": tenant_id},
    )).first()
    return 0 if row is None else row[0] - row[1]


async def _reserve_all(db: AsyncSession, tenant_id: int, own_id: int, qty: int, product_name: str) -> None:
    """全部取れなければ断る。"""
    available = await _available(db, tenant_id, own_id)
    if qty > available:
        raise _stock_short(product_name, qty, max(0, available))
    await reserve_qty(db, own_id, qty, tenant_id)


async def replace_allocations(
    db: AsyncSession, tenant_id: int, order_id: int, order_item_id: int, inputs: list,
    *, actor_user_id: int | None, audit: Audit = record_audit_log,
) -> None:
    """商品行の割り当てを全部入れ替え、取り置きを 4-3 の表のとおりに増減する。inputs は AllocationInput。"""
    order = await _lock_order(db, order_id)
    if not is_invoice_order(order):
        raise OrderFlowError("order_status_not_allowed")
    if order["status"] == AWAITING_SHIPPING:
        raise OrderFlowError("order_allocation_confirmed")
    if order["status"] not in _EDITABLE:
        raise OrderFlowError("order_status_not_allowed")
    item = (await db.execute(
        text(f"SELECT {_ITEM_COLUMNS} FROM order_items WHERE id = :id AND order_id = :oid"),
        {"id": order_item_id, "oid": order_id},
    )).mappings().first()
    if item is None:
        raise OrderFlowError("not_found:order_item", 404)

    select = f"SELECT {_ALLOCATION_VIEW} FROM order_item_allocations WHERE order_item_id = :iid ORDER BY sort_order, id"
    before = (await db.execute(text(select), {"iid": order_item_id})).mappings().all()
    own_ids = {int(a["own_inventory_id"]) for a in before if a["own_inventory_id"] is not None}
    await _lock_own_rows(db, tenant_id, sorted(own_ids | item_sources.own_ids_of(inputs)))
    stored = [dict(r) for r in (await db.execute(text(select + " FOR UPDATE"), {"iid": order_item_id})).mappings().all()]
    if any(a["confirmed_at"] is not None for a in stored):
        raise OrderFlowError("order_allocation_confirmed")

    sources = [s.as_source() for s in inputs]
    stock = await item_sources.Stock.load(db, tenant_id, inputs=sources, stored=stored)
    resolved = item_sources.resolve_allocations(
        item_sources.Item(
            item["product_id"], item["condition"], item["unit"], item["bundle_size"],
            item["quantity"], item["unit_price"],
        ),
        inputs, stock, stored=stored,
    )

    stored_by_id = {a["id"]: a for a in stored}
    kept_ids = {r["id"] for r in resolved if "id" in r}
    # 戻すのを先に行う（同じ要求の中で、空いた分を別の行が取れるように）
    for a in stored:
        if a["id"] not in kept_ids:
            if a["reserved_qty"] > 0:
                await release_reservation(db, int(a["own_inventory_id"]), a["reserved_qty"], tenant_id)
            await db.execute(text("DELETE FROM order_item_allocations WHERE id = :id"), {"id": a["id"]})

    grows: list[tuple[int, int, int, int]] = []  # (割り当て, 自社在庫, 今の取り置き, 増えた数)
    for index, values in enumerate(resolved):
        old = stored_by_id.get(values.get("id"))
        if old is None:
            allocation_id = (await db.execute(
                text(
                    f"INSERT INTO order_item_allocations (order_item_id, {_ALLOCATION_COPY}) VALUES "
                    "(:order_item_id, :source_kind, :supplier_id, :own_inventory_id, :source_name, :quantity, "
                    ":unit_cost, :feed_row_id, :feed_posted_at, :unit, :bundle_size, :sort_order) RETURNING id"
                ),
                {**values, "order_item_id": order_item_id, "sort_order": index},
            )).scalar_one()
            reserved, increase = 0, values["quantity"]
        else:
            allocation_id = old["id"]
            # 戻す数は、減った数ではなく、取り置いている数 a から決める: max(0, a − 新しい数)
            release = max(0, old["reserved_qty"] - values["quantity"])
            if release:
                await release_reservation(db, int(old["own_inventory_id"]), release, tenant_id)
            reserved = old["reserved_qty"] - release
            increase = max(0, values["quantity"] - old["quantity"])
            await db.execute(
                text(
                    "UPDATE order_item_allocations SET quantity = :q, unit_cost = :cost, reserved_qty = :r, "
                    "sort_order = :s, updated_at = NOW() WHERE id = :id"
                ),
                {"q": values["quantity"], "cost": values["unit_cost"], "r": reserved, "s": index, "id": allocation_id},
            )
        if values["source_kind"] == SOURCE_KIND_OWN and increase:
            grows.append((allocation_id, int(values["own_inventory_id"]), reserved, increase))

    for allocation_id, own_id, reserved, increase in grows:
        got = 0
        if order["reservation_timing"] == "on_issue":
            await _reserve_all(db, tenant_id, own_id, increase, item["product_name"])
            got = increase
        elif order["reservation_timing"] == "on_payment" and order["paid_at"] is not None:
            got = await reserve_available(db, own_id, increase, tenant_id)
        if got:
            await _set_reserved(db, allocation_id, reserved + got)

    await _audit(
        audit, db, tenant_id, actor_user_id, "allocations", order, before=order["status"], after=order["status"],
        order_item_id=order_item_id, allocations=len(resolved),
    )


async def confirm_purchase(
    db: AsyncSession, tenant_id: int, order_id: int, *, purchase_shipping: int, actor_user_id: int | None,
    audit: Audit = record_audit_log,
) -> list[dict]:
    """仕入れを確定して発送待ちにする（D6）。返すのは、取り置かない設定で残りが足りない商品の注意。

    purchase_shipping（仕入れ送料・円）も同じ取引で書く。
    """
    order = await _lock_order(db, order_id)
    if not is_invoice_order(order) or order["status"] != SOURCING:
        raise OrderFlowError("order_status_not_allowed")
    allocations = await _lock_order_stock(db, tenant_id, order_id)
    items = (await db.execute(
        text("SELECT id, product_name, quantity FROM order_items WHERE order_id = :oid ORDER BY sort_order, id"),
        {"oid": order_id},
    )).mappings().all()
    totals: dict[int, int] = {}
    for a in allocations:
        totals[a["order_item_id"]] = totals.get(a["order_item_id"], 0) + a["quantity"]
    if not allocations or any(totals.get(i["id"], 0) != i["quantity"] for i in items):
        raise OrderFlowError("order_allocation_qty_mismatch")
    if any(a["unit_cost"] is None for a in allocations):
        raise OrderFlowError("order_allocation_cost_missing")

    names = {i["id"]: i["product_name"] for i in items}
    short: dict[str, int] = {}
    left: dict[int, int] = {}
    for a in allocations:
        if a["source_kind"] != SOURCE_KIND_OWN:
            continue
        own_id, need = int(a["own_inventory_id"]), a["quantity"] - a["reserved_qty"]
        name = names[a["order_item_id"]]
        if order["reservation_timing"] in _RESERVING_TIMINGS:
            if need > 0:
                await _reserve_all(db, tenant_id, own_id, need, name)
                await _set_reserved(db, a["id"], a["quantity"])
        else:
            if own_id not in left:
                left[own_id] = max(0, await _available(db, tenant_id, own_id))
            used = min(need, left[own_id])
            left[own_id] -= used
            if need > used:
                short[name] = short.get(name, 0) + need - used

    clause, params = _in_clause("a", [a["id"] for a in allocations])
    await db.execute(
        text(
            "UPDATE order_item_allocations SET confirmed_at = NOW(), confirmed_by = :user, updated_at = NOW() "
            f"WHERE id IN ({clause})"
        ),
        {"user": actor_user_id, **params},
    )
    await order_costs.save_purchase_shipping(db, tenant_id, order_id, purchase_shipping)
    await compensation_roles.record_role(db, tenant_id, order_id, "purchase", actor_user_id)
    await _change_status(db, order_id, SOURCING, AWAITING_SHIPPING)
    await _audit(
        audit, db, tenant_id, actor_user_id, "purchase_confirm", order, before=SOURCING, after=AWAITING_SHIPPING,
        allocations=len(allocations),
    )
    return [{"product_name": name, "short_qty": qty} for name, qty in short.items()]


async def unconfirm_purchase(
    db: AsyncSession, tenant_id: int, order_id: int, *, actor_user_id: int | None, audit: Audit = record_audit_log,
) -> None:
    """発送前の確定を取り消す。取り置きを戻すのは、仕入れ確定の時に取る設定の会社だけ。"""
    order = await _lock_order(db, order_id)
    if not is_invoice_order(order) or order["status"] != AWAITING_SHIPPING:
        raise OrderFlowError("order_status_not_allowed")
    allocations = await _lock_order_stock(db, tenant_id, order_id)
    released = 0
    if order["reservation_timing"] == "on_purchase":
        released = await _release_all(db, tenant_id, allocations)
    await db.execute(
        text(
            "UPDATE order_item_allocations SET confirmed_at = NULL, confirmed_by = NULL, updated_at = NOW() "
            "WHERE order_item_id IN (SELECT id FROM order_items WHERE order_id = :oid)"
        ),
        {"oid": order_id},
    )
    await compensation_roles.clear_purchase(db, order_id)
    await _change_status(db, order_id, AWAITING_SHIPPING, SOURCING)
    await _audit(
        audit, db, tenant_id, actor_user_id, "purchase_unconfirm", order, before=AWAITING_SHIPPING, after=SOURCING,
        released=released,
    )


# ---------------------------------------------------------------------------
# 発送とトラブル（D16・D18・D31、4-2）
# ---------------------------------------------------------------------------

# トラブルにできる状態（4-2）
_TROUBLE_FROM = (SOURCING, AWAITING_SHIPPING, COMPLETED)


async def ship_order(
    db: AsyncSession, tenant_id: int, order_id: int, *, tracking_number: str | None, actor_user_id: int | None,
    shipping_fee: int | None = None, audit: Audit = record_audit_log,
) -> None:
    """発送を記録して完了にする。自社の割り当ての分だけ在庫を減らす。`shipped_at` を書くのはここだけ。

    発送送料（円）は、円に直せる確定送料が無い時は必須で、見込み送料に書く。
    """
    order = await _lock_order(db, order_id)
    if order["status"] != AWAITING_SHIPPING or order["paid_at"] is None:
        raise OrderFlowError("order_status_not_allowed")
    allocations = await _lock_order_stock(db, tenant_id, order_id)
    if not allocations or any(a["confirmed_at"] is None for a in allocations):
        raise OrderFlowError("order_status_not_allowed")

    if tracking_number:
        await db.execute(
            text(
                "UPDATE order_shipping_details SET tracking_number = :t, updated_at = NOW() WHERE order_id = :oid"
            ),
            {"t": tracking_number, "oid": order_id},
        )
    found = (await db.execute(
        text("SELECT tracking_number FROM order_shipping_details WHERE order_id = :oid"), {"oid": order_id},
    )).first()
    if found is None or not (found[0] or "").strip():
        raise OrderFlowError("order_tracking_missing")

    _, confirmed = order_costs.shipping_fee_yen(
        await order_costs.load_shipping_row(db, order_id), await order_costs.load_cost_source(db, order_id),
    )
    if not confirmed:
        if shipping_fee is None:
            raise OrderFlowError("order_shipping_fee_required", 422)
        await order_costs.save_est_shipping_fee(db, tenant_id, order_id, shipping_fee)

    for a in allocations:
        if a["source_kind"] != SOURCE_KIND_OWN:
            continue
        try:
            await ship_qty(db, int(a["own_inventory_id"]), a["quantity"], tenant_id, reserved=a["reserved_qty"])
        except ValueError as exc:
            raise OrderFlowError("order_ship_stock_short") from exc
        await db.execute(
            text(
                "UPDATE order_item_allocations SET reserved_qty = 0, shipped_qty = :q, updated_at = NOW() "
                "WHERE id = :id"
            ),
            {"q": a["quantity"], "id": a["id"]},
        )

    await db.execute(
        text("UPDATE order_shipping_details SET shipped_at = NOW(), updated_at = NOW() WHERE order_id = :oid"),
        {"oid": order_id},
    )
    await _change_status(db, order_id, AWAITING_SHIPPING, COMPLETED, set_sql=", shipped_at = NOW()")
    await compensation_roles.record_shipping(db, tenant_id, order_id, actor_user_id)
    await _audit(
        audit, db, tenant_id, actor_user_id, "ship", order, before=AWAITING_SHIPPING, after=COMPLETED,
        allocations=len(allocations),
    )


async def mark_trouble(
    db: AsyncSession, tenant_id: int, order_id: int, *, reason: str, actor_user_id: int | None,
    audit: Audit = record_audit_log,
) -> None:
    """トラブルにする。理由は注文の行に残す（記録には本文を書かない）。在庫は動かさない。"""
    order = await _lock_order(db, order_id)
    if order["status"] not in _TROUBLE_FROM:
        raise OrderFlowError("order_status_not_allowed")
    await _change_status(
        db, order_id, order["status"], TROUBLE, set_sql=", trouble_reason = :reason", params={"reason": reason},
    )
    await _audit(audit, db, tenant_id, actor_user_id, "trouble", order, before=order["status"], after=TROUBLE)


async def resolve_trouble(
    db: AsyncSession, tenant_id: int, order_id: int, *, actor_user_id: int | None, audit: Audit = record_audit_log,
) -> None:
    """トラブルから、事実の時刻で決まる状態へ戻す。理由は消さない。"""
    order = await _lock_order(db, order_id)
    if order["status"] != TROUBLE:
        raise OrderFlowError("order_status_not_allowed")
    allocations = await _order_allocations(db, order_id)
    shipped = order["shipped_at"] is not None or (await db.execute(
        text("SELECT 1 FROM order_shipping_details WHERE order_id = :oid AND shipped_at IS NOT NULL"),
        {"oid": order_id},
    )).first() is not None
    if shipped:
        target = COMPLETED
    elif allocations and all(a["confirmed_at"] is not None for a in allocations):
        target = AWAITING_SHIPPING
    else:
        target = SOURCING
    await _change_status(db, order_id, TROUBLE, target, set_sql=", trouble_resolved_at = NOW()")
    await compensation_roles.record_trouble(db, tenant_id, order_id, actor_user_id)
    await _audit(audit, db, tenant_id, actor_user_id, "trouble_resolve", order, before=TROUBLE, after=target)


async def load_allocation_view(db: AsyncSession, tenant_id: int, order_id: int) -> dict:
    """商品行ごとの請求・仕入元・払い・見込み利益（保存しない。毎回計算する）。"""
    order = (await db.execute(
        text("SELECT id, status, invoice_id, currency, reservation_timing FROM orders WHERE id = :id"),
        {"id": order_id},
    )).mappings().first()
    if order is None:
        raise OrderFlowError("not_found:order", 404)
    currency, rate = order["currency"] or "JPY", None
    if order["invoice_id"] is not None:
        invoice = (await db.execute(
            text("SELECT currency, exchange_rate_jpy FROM invoices WHERE id = :id"), {"id": order["invoice_id"]},
        )).mappings().first()
        if invoice is not None:
            currency, rate = invoice["currency"], invoice["exchange_rate_jpy"]

    items = (await db.execute(
        text(f"SELECT {_ITEM_COLUMNS} FROM order_items WHERE order_id = :oid ORDER BY sort_order, id"),
        {"oid": order_id},
    )).mappings().all()
    rows = [dict(r) for r in (await db.execute(
        text(
            f"SELECT {_ALLOCATION_VIEW} FROM order_item_allocations "
            "WHERE order_item_id IN (SELECT id FROM order_items WHERE order_id = :oid) ORDER BY sort_order, id"
        ),
        {"oid": order_id},
    )).mappings().all()]
    # 不足を出すのは、取り置く設定で、まだ出していない注文だけ
    short_applies = order["reservation_timing"] in _RESERVING_TIMINGS and order["status"] not in (COMPLETED, CANCELLED)
    show_names = (await item_sources.load_supplier_name_settings(db, tenant_id))[1]

    result = []
    for item in items:
        allocations = []
        for a in (r for r in rows if r["order_item_id"] == item["id"]):
            short = 0
            if short_applies and a["source_kind"] == SOURCE_KIND_OWN and a["shipped_qty"] == 0:
                available = max(0, await _available(db, tenant_id, int(a["own_inventory_id"])))
                short = max(0, a["quantity"] - a["reserved_qty"] - available)
            row = {**a, "short_qty": short}
            if a["feed_row_id"] is not None:
                row["feed_row_id"] = str(a["feed_row_id"])
            if not show_names:
                row.update(source_name=None, supplier_id=None, own_inventory_id=None, feed_row_id=None)
            allocations.append(row)
        billed = line_amount_jpy(item["quantity"], item["unit_price"], currency, rate)
        subtotals = [a["subtotal"] for a in allocations]
        cost = None if not subtotals or any(v is None for v in subtotals) else sum(subtotals)
        result.append({
            "order_item_id": item["id"],
            **{k: item[k] for k in (
                "product_id", "product_name", "condition", "unit", "bundle_size", "quantity", "unit_price",
            )},
            "currency": currency, "exchange_rate": rate, "billed_jpy": billed, "allocations": allocations,
            "cost_jpy": cost, "profit_jpy": None if billed is None or cost is None else billed - cost,
            "allocated_qty": sum(a["quantity"] for a in allocations),
        })
    return {
        "order_id": order_id, "status": order["status"], "items": result,
        "purchase_shipping": await order_costs.load_purchase_shipping(db, order_id),
    }
