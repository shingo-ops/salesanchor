"""注文の費用（決済手数料・仕入れ送料・発送送料）の読み書きと、円への直し方。

設計 docs/handoff/compensation-page/design.md §4-1・§4-5。粗利の式そのものは order_sales.py だけに置く。
この部品は commit も rollback もしない。order_sales と order_flow を import しない（循環を避けるため）。
表は、呼ぶ側が渡した名前（`table`）で読み書きする。渡さない時は search_path の部屋。
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.invoice_totals import floor_minor

Table = Callable[[str], str]


def _plain(name: str) -> str:
    return name


def to_yen(amount: Any, currency: str | None, invoice: Mapping[str, Any] | None) -> Decimal | None:
    """外貨の額を円に直して円未満を切り捨てる。直せなければ None。

    JPY はそのまま。請求書と同じ通貨は発行時の為替。USD は invoices.exchange_rate_usd。
    invoice は currency・exchange_rate_jpy・exchange_rate_usd を持つ行。
    """
    if amount is None or not currency:
        return None
    rate: Any = None
    if currency == "JPY":
        rate = 1
    elif invoice is not None and currency == invoice.get("currency"):
        rate = invoice.get("exchange_rate_jpy")
    if rate is None and currency == "USD" and invoice is not None:
        rate = invoice.get("exchange_rate_usd")
    if rate is None:
        return None
    return floor_minor(Decimal(str(amount)) * Decimal(str(rate)), "JPY")


def shipping_fee_yen(
    shipping: Mapping[str, Any] | None, invoice: Mapping[str, Any] | None,
) -> tuple[Decimal | None, bool]:
    """(発送送料の円, 確定送料を使ったか)。円に直せる確定送料、次に見込み送料（円）。"""
    if shipping is None:
        return None, False
    confirmed = to_yen(shipping.get("confirmed_shipping_fee"), shipping.get("confirmed_currency"), invoice)
    if confirmed is not None:
        return confirmed, True
    return to_yen(shipping.get("est_shipping_fee"), "JPY", invoice), False


async def load_cost_source(db: AsyncSession, order_id: int, table: Table = _plain) -> dict | None:
    """注文と請求書の、費用の入力に要る列。注文が無ければ None。"""
    row = (await db.execute(
        text(
            "SELECT o.id AS order_id, o.invoice_id, inv.currency AS currency, inv.exchange_rate_jpy, "
            "inv.exchange_rate_usd, inv.status AS invoice_status, inv.payment_fee "
            f"FROM {table('orders')} o LEFT JOIN {table('invoices')} inv ON inv.id = o.invoice_id "
            "WHERE o.id = :id"
        ),
        {"id": order_id},
    )).mappings().first()
    return None if row is None else {**row, "currency": row["currency"] or "JPY"}


async def load_shipping_row(db: AsyncSession, order_id: int, table: Table = _plain) -> dict | None:
    row = (await db.execute(
        text(f"SELECT * FROM {table('order_shipping_details')} WHERE order_id = :oid"), {"oid": order_id},
    )).mappings().first()
    return None if row is None else dict(row)


async def load_purchase_shipping(db: AsyncSession, order_id: int, table: Table = _plain) -> Any:
    return (await db.execute(
        text(f"SELECT purchase_shipping FROM {table('order_purchase_details')} WHERE order_id = :oid"),
        {"oid": order_id},
    )).scalar_one_or_none()


async def save_purchase_shipping(
    db: AsyncSession, tenant_id: int, order_id: int, value: int, table: Table = _plain,
) -> None:
    """仕入れ送料（円）を書く。行が無ければ作る。"""
    await db.execute(
        text(
            f"INSERT INTO {table('order_purchase_details')} (order_id, tenant_id, purchase_shipping) "
            "VALUES (:oid, :tid, :value) ON CONFLICT (order_id) DO UPDATE "
            "SET purchase_shipping = EXCLUDED.purchase_shipping, updated_at = CURRENT_TIMESTAMP"
        ),
        {"oid": order_id, "tid": tenant_id, "value": value},
    )


async def save_est_shipping_fee(
    db: AsyncSession, tenant_id: int, order_id: int, value: int, table: Table = _plain,
) -> None:
    """見込み送料（円）を書く。行が無ければ作る。"""
    await db.execute(
        text(
            f"INSERT INTO {table('order_shipping_details')} (order_id, tenant_id, est_shipping_fee) "
            "VALUES (:oid, :tid, :value) ON CONFLICT (order_id) DO UPDATE "
            "SET est_shipping_fee = EXCLUDED.est_shipping_fee, updated_at = CURRENT_TIMESTAMP"
        ),
        {"oid": order_id, "tid": tenant_id, "value": value},
    )
