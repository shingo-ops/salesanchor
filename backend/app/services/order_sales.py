"""注文1件の売上・仕入れ・粗利の決まりを置く唯一の場所（invoice-order-link 便2-API の C・D52・D65）。

集計はすべて、この部品が返す「注文1件につき1行」を元にする。表は読むだけで、書かない。

- 数える注文: キャンセルでなく、会社の符号が `PAYPAL-TEST` でない（`counted_order_condition`）。
- 売上: 発送を記録した注文だけが持つ。請求書の円 `invoices.amount_jpy`。
- 売上に数える日: `orders.shipped_at` の日本時間の日付（`sale_date`）。
- 仕入れ: 割り当ての小計の合計。割り当ての無い商品行・払いが空の行が1つでもあれば空。
- 粗利: 商品の請求の円（D34。合計で1回だけ円未満切り捨て）− 仕入れ。送料と手数料は引かない。
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import dependencies as auth_dependencies
from app.auth.dependencies import tenant_table_ref
from app.services import order_flow
from app.services.invoice_totals import floor_minor
from app.services.time import JST

AWAITING_PAYMENT = "awaiting_payment"
ADVANCE_RECEIVED = "advance_received"
ACCOUNTS_RECEIVABLE = "accounts_receivable"
SOLD = "sold"

TEST_COMPANY_CODE = "PAYPAL-TEST"
VIEW_COST_PERMISSION = "orders.view_cost"


def counted_order_condition(alias: str = "o", companies_table: str = "companies") -> str:
    """数える注文の条件（SQL の WHERE の部品）。会社が空の注文は数える。"""
    return (
        f"(COALESCE({alias}.status, '') <> 'cancelled' AND NOT EXISTS ("
        f"SELECT 1 FROM {companies_table} test_co WHERE test_co.id = {alias}.company_id "
        f"AND test_co.company_code = '{TEST_COMPANY_CODE}'))"
    )


def sales_state(*, has_invoice: bool, paid: bool, shipped: bool) -> str | None:
    """お金の状態。入金済みか・発送済みかの2つから計算する。請求書の無い注文は空。"""
    if not has_invoice:
        return None
    if paid:
        return SOLD if shipped else ADVANCE_RECEIVED
    return ACCOUNTS_RECEIVABLE if shipped else AWAITING_PAYMENT


def as_datetime(value: Any) -> datetime | None:
    """DB の時刻を時差つきの datetime にする（文字列・時差なしは UTC とみなす）。"""
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def sale_date(shipped_at: Any) -> date | None:
    """売上に数える日。発送を記録した時刻を日本時間の日付で見る（この関数だけが決める）。"""
    at = as_datetime(shipped_at)
    return None if at is None else at.astimezone(JST).date()


def _decimal(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def billed_goods_jpy(goods: Any, currency: str | None, exchange_rate_jpy: Any) -> Decimal | None:
    """商品の請求の円。数量×単価の合計×発行時の為替を、合計で1回だけ円未満切り捨て（D34）。"""
    if goods is None:
        return None
    rate = Decimal("1") if (currency or "JPY") == "JPY" else _decimal(exchange_rate_jpy)
    if rate is None:
        return None
    return floor_minor(Decimal(str(goods)) * rate, "JPY")


def profit_rate(gross: Decimal | None, billed: Decimal | None) -> Decimal | None:
    if gross is None or billed is None or billed == 0:
        return None
    return (gross / billed).quantize(Decimal("0.000001"))


@dataclass(frozen=True)
class OrderSale:
    order_id: int
    order_number: str
    company_id: int | None
    company_name: str | None
    contact_display_name: str | None
    currency: str | None
    status: str | None
    created_at: Any
    shipped_at: Any
    invoice_id: int | None
    from_invoice: bool
    paid_at: datetime | None
    invoice_amount_jpy: Decimal | None
    billed_goods_jpy: Decimal | None
    revenue: Decimal | None
    cost: Decimal | None
    gross: Decimal | None
    sales_state: str | None

    @property
    def shipped(self) -> bool:
        return self.shipped_at is not None

    @property
    def sale_date(self) -> date | None:
        return sale_date(self.shipped_at)


def order_sales_query(table: Callable[[str], str] = lambda name: name, *, join: str = "", where: str = "") -> str:
    """数える注文1件につき1行を返す SQL。注文は `o`、会社は `co` の別名。

    商品行と割り当ては先に注文ごとにまとめてから結ぶ（行が増えて二重に足さないため）。
    """
    extra = f" AND {where}" if where else ""
    return f"""
        SELECT
            o.id AS order_id, o.order_number, o.company_id, o.currency, o.status, o.created_at,
            o.shipped_at, o.invoice_id, o.reservation_timing,
            co.name AS company_name, ct.display_name AS contact_display_name,
            inv.id AS invoice_row_id, inv.status AS invoice_status, inv.paid_at AS invoice_paid_at,
            inv.currency AS invoice_currency, inv.exchange_rate_jpy, inv.amount_jpy,
            items.goods, items.item_count,
            alloc.cost, alloc.allocated_items, alloc.unknown_costs
        FROM {table('orders')} o
        LEFT JOIN {table('companies')} co ON co.id = o.company_id
        LEFT JOIN {table('contacts')} ct ON ct.id = o.contact_id
        LEFT JOIN {table('invoices')} inv ON inv.id = o.invoice_id
        LEFT JOIN (
            SELECT order_id, COUNT(*) AS item_count, SUM(quantity * unit_price) AS goods
            FROM {table('order_items')}
            GROUP BY order_id
        ) items ON items.order_id = o.id
        LEFT JOIN (
            SELECT it.order_id, COUNT(DISTINCT it.id) AS allocated_items, SUM(a.subtotal) AS cost,
                   SUM(CASE WHEN a.subtotal IS NULL THEN 1 ELSE 0 END) AS unknown_costs
            FROM {table('order_item_allocations')} a
            JOIN {table('order_items')} it ON it.id = a.order_item_id
            GROUP BY it.order_id
        ) alloc ON alloc.order_id = o.id
        {join}
        WHERE {counted_order_condition('o', table('companies'))}{extra}
        ORDER BY o.created_at DESC, o.id DESC
    """


def order_totals_query() -> str:
    """数える注文の全部の 件数・支払い待ちの数・発送済みの売上 を1行で返す SQL（ホームの集計）。

    order_sales_query の行を元にする。売上は、発送を記録した注文の請求書の円だけを足す。
    """
    return f"""
        SELECT
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE s.status = '{AWAITING_PAYMENT}') AS pending_count,
            COALESCE(SUM(CASE WHEN s.shipped_at IS NOT NULL THEN s.amount_jpy END), 0) AS total_amount
        FROM ({order_sales_query()}) s
    """


def build_order_sale(row: Any) -> OrderSale:
    has_invoice = row["invoice_row_id"] is not None
    paid_at = as_datetime(row["invoice_paid_at"]) if row["invoice_status"] == "paid" else None
    shipped = row["shipped_at"] is not None
    amount_jpy = _decimal(row["amount_jpy"]) if has_invoice else None
    billed = (
        billed_goods_jpy(row["goods"], row["invoice_currency"], row["exchange_rate_jpy"]) if has_invoice else None
    )
    complete = (
        row["cost"] is not None
        and not row["unknown_costs"]
        and row["allocated_items"] == row["item_count"]
    )
    cost = _decimal(row["cost"]) if complete else None
    gross = billed - cost if shipped and billed is not None and cost is not None else None
    return OrderSale(
        order_id=row["order_id"],
        order_number=row["order_number"],
        company_id=row["company_id"],
        company_name=row["company_name"],
        contact_display_name=row["contact_display_name"],
        currency=row["currency"],
        status=row["status"],
        created_at=row["created_at"],
        shipped_at=row["shipped_at"],
        invoice_id=row["invoice_id"],
        from_invoice=order_flow.is_invoice_order(row),
        paid_at=paid_at,
        invoice_amount_jpy=amount_jpy,
        billed_goods_jpy=billed,
        revenue=amount_jpy if shipped else None,
        cost=cost,
        gross=gross,
        sales_state=sales_state(has_invoice=has_invoice, paid=paid_at is not None, shipped=shipped),
    )


async def load_order_sales(
    db: AsyncSession,
    *,
    tenant_id: int | None = None,
    order_id: int | None = None,
    shipped_from: datetime | None = None,
    shipped_to: datetime | None = None,
    join: str = "",
    where: str = "",
    params: dict | None = None,
) -> list[OrderSale]:
    """数える注文の行を読む。shipped_from は含み、shipped_to は含まない（どちらも時差つきの時刻）。

    tenant_id を渡すと表の名前に会社の部屋を付ける。渡さない時は search_path の部屋を読む。
    """
    def table(name: str) -> str:
        return name if tenant_id is None else tenant_table_ref(db, tenant_id, name)

    conditions = [where] if where else []
    binds = dict(params or {})
    if order_id is not None:
        conditions.append("o.id = :sales_order_id")
        binds["sales_order_id"] = order_id
    if shipped_from is not None:
        conditions.append("o.shipped_at >= :shipped_from")
        binds["shipped_from"] = shipped_from
    if shipped_to is not None:
        conditions.append("o.shipped_at < :shipped_to")
        binds["shipped_to"] = shipped_to
    result = await db.execute(
        text(order_sales_query(table, join=join, where=" AND ".join(conditions))), binds,
    )
    return [build_order_sale(row) for row in result.mappings().all()]


def shipped_between(rows: Iterable[OrderSale], start: datetime, end: datetime) -> list[OrderSale]:
    """発送を記録した時刻が [start, end) の行。start・end は時差つきの時刻。"""
    return [row for row in rows if row.shipped and start <= as_datetime(row.shipped_at) < end]


@dataclass(frozen=True)
class SalesTotals:
    """発送済みの行の合計。仕入れと粗利は、粗利が出た注文の分だけを足す。"""

    revenue: Decimal
    cost: Decimal
    gross: Decimal
    billed: Decimal  # 粗利に入れた注文の商品の請求の円（粗利率の分母）
    uncosted_orders: int

    @property
    def rate(self) -> Decimal | None:
        return profit_rate(self.gross, self.billed)


def total_sales(rows: Iterable[OrderSale]) -> SalesTotals:
    revenue = cost = gross = billed = Decimal(0)
    uncosted = 0
    for row in rows:
        if not row.shipped:
            continue
        revenue += row.revenue or Decimal(0)
        if row.gross is not None:
            cost += row.cost
            gross += row.gross
            billed += row.billed_goods_jpy
        if row.cost is None:
            uncosted += 1
    return SalesTotals(revenue=revenue, cost=cost, gross=gross, billed=billed, uncosted_orders=uncosted)


def payment_dates_by_company(rows: Iterable[OrderSale]) -> dict[int, list[datetime]]:
    """会社ごとの入金の時刻。新しいお客様の人数は、この最初の時刻がある期間で数える（D65）。"""
    dates: dict[int, list[datetime]] = {}
    for row in rows:
        if row.company_id is not None and row.paid_at is not None:
            dates.setdefault(row.company_id, []).append(row.paid_at)
    return dates


async def can_view_cost(db: AsyncSession, tenant_id: int, user_id: int) -> bool:
    """払いと利益を見てよいか。受け口の側で呼ぶ。"""
    perms = await auth_dependencies.load_user_permissions(db, tenant_id, user_id)
    return VIEW_COST_PERMISSION in perms
