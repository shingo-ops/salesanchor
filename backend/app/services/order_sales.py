"""注文1件の売上・仕入れ・粗利の決まりを置く唯一の場所（invoice-order-link 便2-API の C・D52・D65）。

集計はすべて、この部品が返す「注文1件につき1行」を元にする。表は読むだけで、書かない。

- 数える注文: キャンセルでなく、会社の符号が `PAYPAL-TEST` でない（`counted_order_condition`）。
- 売上: 発送を記録した注文だけが持つ。請求書の円 `invoices.amount_jpy`。
- 売上に数える日: `orders.shipped_at` の日本時間の日付（`sale_date`）。
- 請求の円: floor((請求の合計 − 消費税 − 関税) × 発行時の為替)。
- 仕入れ代金: 割り当ての小計の合計。割り当ての無い商品行・払いが空の行が1つでもあれば空。
  税抜きの印がある仕入先の分は、合計してから消費税を足して1回切り捨てる。
- 粗利: 請求の円 − 仕入れ代金 − 仕入れ送料 − 決済手数料 − 発送送料 − その他の費用 − 作業の報酬
  （設計 docs/handoff/compensation-page/design.md §4-1）。仕入れ送料・決済手数料・発送送料が空なら
  「入力待ち」として粗利を出さない。
- 作業の報酬: 発送・仕入れ・トラブルの「固定の分」と「基準が売上の率の分」（§4-3）。
- 還付（§4-4）: 粗利に入れず `tax_refund` に別に持つ。
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import dependencies as auth_dependencies
from app.auth.dependencies import tenant_table_ref
from app.services import compensation_roles, order_costs, order_flow
from app.services import compensation_rules as rules
from app.services import tax_refund as refunds
from app.services.invoice_totals import floor_minor
from app.services.time import JST

AWAITING_PAYMENT = "awaiting_payment"
ADVANCE_RECEIVED = "advance_received"
ACCOUNTS_RECEIVABLE = "accounts_receivable"
SOLD = "sold"

TEST_COMPANY_CODE = "PAYPAL-TEST"
VIEW_COST_PERMISSION = "orders.view_cost"

# 入力待ちの費用の名前（この順で返す）
MISSING_PURCHASE_SHIPPING = "purchase_shipping"
MISSING_PAYMENT_FEE = "payment_fee"
MISSING_SHIPPING_FEE = "shipping_fee"

# その他の費用（order_financials の列。空は0円）
_OTHER_COST_COLUMNS = (
    "wise_fee", "exchange_fee", "outsource_fee", "packing_fee", "ad_cost", "refund_amount", "return_fee",
)
# IN (...) に一度に渡す注文の数
_CHUNK = 5000


def counted_order_condition(alias: str = "o", companies_table: str = "companies") -> str:
    """数える注文の条件（SQL の WHERE の部品）。会社が空の注文は数える。"""
    return (
        f"(COALESCE({alias}.status, '') <> 'cancelled' AND "
        f"{not_test_company_condition(alias, companies_table)})"
    )


def not_test_company_condition(alias: str = "o", companies_table: str = "companies") -> str:
    """試しの入金の会社（`PAYPAL-TEST`）の注文を除く条件。"""
    return (
        f"NOT EXISTS (SELECT 1 FROM {companies_table} test_co WHERE test_co.id = {alias}.company_id "
        f"AND test_co.company_code = '{TEST_COMPANY_CODE}')"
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


def as_date(value: Any) -> date:
    """DB の日付を date にする（SQLite の試験では文字列）。"""
    return date.fromisoformat(value[:10]) if isinstance(value, str) else value


def _decimal(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def billed_jpy(total: Any, tax: Any, duty: Any, currency: str | None, exchange_rate_jpy: Any) -> Decimal | None:
    """請求の円。(合計 − 消費税 − 関税) × 発行時の為替を、1回だけ円未満切り捨て。円の請求書は為替を掛けない。"""
    if total is None:
        return None
    rate = Decimal("1") if (currency or "JPY") == "JPY" else _decimal(exchange_rate_jpy)
    if rate is None:
        return None
    net = Decimal(str(total)) - (_decimal(tax) or Decimal(0)) - (_decimal(duty) or Decimal(0))
    return floor_minor(net * rate, "JPY")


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
    billed_jpy: Decimal | None
    revenue: Decimal | None
    purchase_cost: Decimal | None
    total_cost: Decimal | None
    gross: Decimal | None
    missing_costs: tuple[str, ...]
    sales_state: str | None
    tax_refund: Decimal | None = None  # 請求書のある注文の還付の見込み（会社が受けない時は0）
    tax_rate_missing: bool = False  # 税率の行が無くて還付を出せない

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
            o.id AS order_id, o.tenant_id, o.order_number, o.company_id, o.currency, o.status, o.created_at,
            o.shipped_at, o.invoice_id, o.reservation_timing,
            co.name AS company_name, ct.display_name AS contact_display_name,
            inv.id AS invoice_row_id, inv.status AS invoice_status, inv.paid_at AS invoice_paid_at,
            inv.currency AS invoice_currency, inv.exchange_rate_jpy, inv.amount_jpy,
            inv.exchange_rate_usd, inv.total_amount AS invoice_total, inv.tax_amount, inv.duty_amount,
            inv.payment_fee,
            items.item_count,
            alloc.cost, alloc.allocated_items, alloc.unknown_costs, alloc.supplier_allocations, alloc.confirmed_at
        FROM {table('orders')} o
        LEFT JOIN {table('companies')} co ON co.id = o.company_id
        LEFT JOIN {table('contacts')} ct ON ct.id = o.contact_id
        LEFT JOIN {table('invoices')} inv ON inv.id = o.invoice_id
        LEFT JOIN (
            SELECT order_id, COUNT(*) AS item_count
            FROM {table('order_items')}
            GROUP BY order_id
        ) items ON items.order_id = o.id
        LEFT JOIN (
            SELECT it.order_id, COUNT(DISTINCT it.id) AS allocated_items, SUM(a.subtotal) AS cost,
                   SUM(CASE WHEN a.subtotal IS NULL THEN 1 ELSE 0 END) AS unknown_costs,
                   COUNT(a.supplier_id) AS supplier_allocations, MAX(a.confirmed_at) AS confirmed_at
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


@dataclass(frozen=True)
class _Costs:
    """請求書のある注文1件の、注文の行とは別の表から読んだ費用。"""

    purchase_shipping: Any = None
    shipping: dict | None = None
    others: dict | None = None
    excluded_subtotal: Any = None  # 税抜きの印がある仕入先の小計の合計
    tax_rate_percent: Decimal | None = None
    deductions: tuple[rules.Rule, ...] = ()  # 粗利から引く役の設定（担当がいる役の分だけ）
    receives_refund: bool = True
    refund: Decimal | None = None  # 割り当てから出した還付。税率が無ければ None
    parts: tuple[dict, ...] = ()  # 注文の割り当て（返品の調整が外す前と後を比べる元）
    basis: TaxBasis | None = None


def _complete_allocations(row: Any) -> bool:
    return row["cost"] is not None and not row["unknown_costs"] and row["allocated_items"] == row["item_count"]


def _purchase_cost(row: Any, costs: _Costs) -> Decimal | None:
    """仕入れ代金。税抜きの仕入先の分は、合計してから ×(100+税率)/100 を1回切り捨てる。"""
    if not _complete_allocations(row):
        return None
    total = _decimal(row["cost"])
    excluded = _decimal(costs.excluded_subtotal)
    if excluded is None:
        return total
    if costs.tax_rate_percent is None:
        return None
    return total - excluded + floor_minor(excluded * (100 + costs.tax_rate_percent) / 100, "JPY")


def work_commission_yen(deductions: Iterable[rules.Rule], billed: Decimal | None) -> Decimal:
    """作業の報酬（発送・仕入れ・トラブル）のうち粗利から引く分。計算は compensation_rules の1か所。"""
    return sum((rules.deductible(rule, billed) for rule in deductions), Decimal(0))


def _other_costs(others: dict | None) -> Decimal:
    return sum(
        (floor_minor(Decimal(str((others or {}).get(name) or 0)), "JPY") for name in _OTHER_COST_COLUMNS),
        Decimal(0),
    )


def build_order_sale(row: Any, costs: _Costs | None = None) -> OrderSale:
    costs = costs or _Costs()
    has_invoice = row["invoice_row_id"] is not None
    paid_at = as_datetime(row["invoice_paid_at"]) if row["invoice_status"] == "paid" else None
    shipped = row["shipped_at"] is not None
    amount_jpy = _decimal(row["amount_jpy"]) if has_invoice else None
    purchase_cost = _purchase_cost(row, costs)
    billed = total_cost = gross = None
    missing: tuple[str, ...] = ()
    refund = None
    rate_missing = False
    if has_invoice:
        if not costs.receives_refund:
            refund = Decimal(0)
        elif _complete_allocations(row):
            refund = costs.refund
            rate_missing = refund is None and (row["confirmed_at"] or row["shipped_at"]) is not None
        billed = billed_jpy(
            row["invoice_total"], row["tax_amount"], row["duty_amount"], row["invoice_currency"],
            row["exchange_rate_jpy"],
        )
        invoice = {
            "currency": row["invoice_currency"] or "JPY", "exchange_rate_jpy": row["exchange_rate_jpy"],
            "exchange_rate_usd": row["exchange_rate_usd"],
        }
        amounts = (
            (MISSING_PURCHASE_SHIPPING, order_costs.to_yen(costs.purchase_shipping, "JPY", invoice)),
            (MISSING_PAYMENT_FEE, order_costs.to_yen(row["payment_fee"], invoice["currency"], invoice)),
            (MISSING_SHIPPING_FEE, order_costs.shipping_fee_yen(costs.shipping, invoice)[0]),
        )
        missing = tuple(name for name, value in amounts if value is None)
        if not missing and purchase_cost is not None:
            total_cost = (
                purchase_cost + sum((value for _, value in amounts), Decimal(0))
                + _other_costs(costs.others) + work_commission_yen(costs.deductions, billed)
            )
        if shipped and billed is not None and total_cost is not None:
            gross = billed - total_cost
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
        billed_jpy=billed,
        revenue=amount_jpy if shipped else None,
        purchase_cost=purchase_cost,
        total_cost=total_cost,
        gross=gross,
        missing_costs=missing,
        sales_state=sales_state(has_invoice=has_invoice, paid=paid_at is not None, shipped=shipped),
        tax_refund=refund,
        tax_rate_missing=rate_missing,
    )


async def _rows_for_orders(db: AsyncSession, sql: str, order_ids: list[int]) -> list[dict]:
    """`:ids` を持つ文を、注文の番号をまとめて流す（注文ごとの問い合わせにしない）。"""
    statement = text(sql).bindparams(bindparam("ids", expanding=True))
    found: list[dict] = []
    for start in range(0, len(order_ids), _CHUNK):
        result = await db.execute(statement, {"ids": order_ids[start:start + _CHUNK]})
        found.extend(dict(r) for r in result.mappings().all())
    return found


def _tax_rate_on(rates: list[tuple[date, Decimal]], day: date | None) -> Decimal | None:
    """day に有効な税率（rates は有効になる日の新しい順）。"""
    if day is None:
        return None
    return next((rate for effective_from, rate in rates if effective_from <= day), None)


@dataclass(frozen=True)
class TaxBasis:
    """消費税の計算の元: 仕入先の印・税抜きの仕入先の小計・税率・税率を見る日。"""

    marks: dict[int, tuple[bool, bool]]  # 仕入先 → (値段が税抜き, 一部だけ戻る)
    excluded: dict[int, Decimal]  # 注文 → 税抜きの仕入先の小計の合計
    rates: list[tuple[date, Decimal]]
    days: dict[int, date | None]  # 注文 → 税率と割合を見る日

    def excludes_tax(self, supplier_id: int | None) -> bool:
        return self.marks.get(supplier_id, (False, False))[0]

    def rate_of(self, order_id: int) -> Decimal | None:
        return _tax_rate_on(self.rates, self.days.get(order_id))


def tax_day(confirmed_at: Any, shipped_at: Any) -> date | None:
    """税率と割合を見る日は、仕入れを確定した日。無ければ発送の日（どちらも日本の日付）。"""
    return sale_date(confirmed_at or shipped_at)


async def load_tax_basis(
    db: AsyncSession, table: Callable[[str], str], days: dict[int, date | None],
    allocations: dict[int, list[dict]], *, receives: bool,
) -> TaxBasis:
    """仕入先の印と税率を読む。allocations は注文ごとの割り当て（supplier_id・subtotal）。"""
    # 仕入先の印（税抜き・一部だけ戻る）は、1回でまとめて読む
    marks: dict[int, tuple[bool, bool]] = {}
    if allocations:
        result = await db.execute(text(
            f"SELECT supplier_id, price_excludes_tax, partial_refund FROM {table('tenant_supplier_tax_settings')}"
        ))
        marks = {r["supplier_id"]: (bool(r["price_excludes_tax"]), bool(r["partial_refund"]))
                 for r in result.mappings().all()}
    excluded: dict[int, Decimal] = {}
    for oid, parts in allocations.items():
        for part in parts:
            if part["subtotal"] is not None and marks.get(part["supplier_id"], (False, False))[0]:
                excluded[oid] = excluded.get(oid, Decimal(0)) + Decimal(str(part["subtotal"]))
    rates: list[tuple[date, Decimal]] = []
    if excluded or (receives and allocations):
        result = await db.execute(
            text("SELECT effective_from, rate_percent FROM public.tax_rates ORDER BY effective_from DESC")
        )
        rates = [(as_date(r["effective_from"]), Decimal(str(r["rate_percent"]))) for r in result.mappings().all()]
    return TaxBasis(marks=marks, excluded=excluded, rates=rates, days=days)


async def _load_costs(db: AsyncSession, table: Callable[[str], str], rows: list) -> dict[int, _Costs]:
    """請求書のある注文の費用を、表ごとにまとめて読む。"""
    ids = [row["order_id"] for row in rows if row["invoice_row_id"] is not None]
    if not ids:
        return {}
    purchase = {r["order_id"]: r["purchase_shipping"] for r in await _rows_for_orders(
        db, f"SELECT order_id, purchase_shipping FROM {table('order_purchase_details')} WHERE order_id IN :ids", ids,
    )}
    shipping = {r["order_id"]: r for r in await _rows_for_orders(
        db, f"SELECT * FROM {table('order_shipping_details')} WHERE order_id IN :ids", ids,
    )}
    others = {r["order_id"]: r for r in await _rows_for_orders(
        db,
        f"SELECT order_id, {', '.join(_OTHER_COST_COLUMNS)} FROM {table('order_financials')} WHERE order_id IN :ids",
        ids,
    )}

    allocations: dict[int, list[dict]] = {}
    for r in await _rows_for_orders(
        db,
        "SELECT it.order_id, a.supplier_id, a.subtotal, a.id AS allocation_id, a.quantity, "
        "it.id AS order_item_id, it.bundle_size "
        f"FROM {table('order_item_allocations')} a "
        f"JOIN {table('order_items')} it ON it.id = a.order_item_id WHERE it.order_id IN :ids",
        ids,
    ):
        allocations.setdefault(r["order_id"], []).append(r)
    receives = await load_receives_tax_refund(db, rows[0]["tenant_id"])
    basis = await load_tax_basis(
        db, table, {row["order_id"]: tax_day(row["confirmed_at"], row["shipped_at"]) for row in rows},
        allocations, receives=receives,
    )
    refund_by_order: dict[int, Decimal] = {}
    if receives:
        for oid, parts in allocations.items():
            rate = basis.rate_of(oid)
            if rate is None or any(p["subtotal"] is None for p in parts):
                continue
            refund_by_order[oid] = refunds.order_tax_refund(
                (
                    refunds.RefundPart(Decimal(str(p["subtotal"])), *basis.marks.get(p["supplier_id"], (False, False)))
                    for p in parts
                ),
                rate_percent=rate, day=basis.days[oid],
            )
    deductions = await _load_deductions(db, table, rows)
    return {
        order_id: _Costs(
            purchase_shipping=purchase.get(order_id),
            shipping=shipping.get(order_id),
            others=others.get(order_id),
            excluded_subtotal=basis.excluded.get(order_id),
            tax_rate_percent=basis.rate_of(order_id) if order_id in basis.excluded else None,
            deductions=deductions.get(order_id, ()),
            receives_refund=receives,
            refund=refund_by_order.get(order_id),
            parts=tuple(allocations.get(order_id, ())),
            basis=basis,
        )
        for order_id in ids
    }


async def load_receives_tax_refund(db: AsyncSession, tenant_id: int) -> bool:
    """会社が消費税の還付を受けるか（public.tenant_settings）。行が無い会社は列の初期値（受ける）。"""
    value = (await db.execute(
        text("SELECT receives_tax_refund FROM public.tenant_settings WHERE tenant_id = :tid"), {"tid": tenant_id},
    )).scalar_one_or_none()
    return True if value is None else bool(value)


async def _load_deductions(
    db: AsyncSession, table: Callable[[str], str], rows: list,
) -> dict[int, tuple[rules.Rule, ...]]:
    """発送済みの注文ごとの、粗利から引く役の設定。発送の時に有効な版が無い注文と、担当が空の役・
    is_employee の人の役は入れない。トラブルは解決の時刻がある時だけ（報酬に数える行と同じ）。"""
    shipped = {row["order_id"]: as_datetime(row["shipped_at"]) for row in rows
               if row["invoice_row_id"] is not None and row["shipped_at"] is not None}
    if not shipped:
        return {}
    versions = await compensation_roles.load_versions(db, table)
    if not versions:
        return {}
    assignments = await compensation_roles.load_assignments(db, list(shipped), table)
    found: dict[int, tuple[rules.Rule, ...]] = {}
    for order_id, roles in assignments.items():
        version = rules.pick_version(versions, shipped[order_id])
        if version is None:
            continue
        found[order_id] = tuple(
            version.rules[role] for role in rules.DEDUCTED_ROLES
            if (a := roles.get(role)) is not None and a.user_id is not None and not a.is_employee
            and (role != rules.TROUBLE or a.trouble_resolved_at is not None)
        )
    return found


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
    rows = result.mappings().all()
    costs = await _load_costs(db, table, rows)
    return [build_order_sale(row, costs.get(row["order_id"])) for row in rows]


def shipped_between(rows: Iterable[OrderSale], start: datetime, end: datetime) -> list[OrderSale]:
    """発送を記録した時刻が [start, end) の行。start・end は時差つきの時刻。"""
    return [row for row in rows if row.shipped and start <= as_datetime(row.shipped_at) < end]


@dataclass(frozen=True)
class SalesTotals:
    """発送済みの行の合計。費用と粗利は、粗利が出た注文の分だけを足す。uncosted_orders は粗利が出ない数。"""

    revenue: Decimal
    cost: Decimal
    gross: Decimal
    billed: Decimal  # 粗利に入れた注文の請求の円（粗利率の分母）
    uncosted_orders: int

    @property
    def rate(self) -> Decimal | None:
        return profit_rate(self.gross, self.billed)


@dataclass(frozen=True)
class SaleAdjustment:
    """返品の検品（と取り消し）で、その日に動いた分。

    restocked_cost は注文から外す仕入れ代金（取り消した日は負）。tax_refund_decrease は還付の見込みの減り。
    作業の報酬は戻しても変わらないので含めない。
    """

    order_id: int
    happened_on: date  # 日本時間の日付
    restocked_cost: Decimal
    tax_refund_decrease: Decimal
    order_item_ids: tuple[int, ...]


def _removed_amounts(row: Any, costs: _Costs, pieces: dict[int, int]) -> tuple[Decimal, Decimal]:
    """割り当てごとの戻した個数（累計）から、(外れる仕入れ代金, 還付の減り) を出す。

    外す小計は割り当てごとに 小計 × 戻した個数 ÷ 全体の個数 を1回切り捨てる。仕入れ代金と還付は、
    外す前と外した後を同じ式で1回ずつ計算して差を取る。
    """
    left: list[tuple[int | None, Decimal]] = []
    removed_total = removed_excluded = Decimal(0)
    for part in costs.parts:
        subtotal = Decimal(str(part["subtotal"]))
        total_pieces = part["quantity"] * (part["bundle_size"] or 1)
        removed = floor_minor(subtotal * pieces.get(part["allocation_id"], 0) / total_pieces, "JPY")
        removed_total += removed
        if costs.basis.excludes_tax(part["supplier_id"]):
            removed_excluded += removed
        left.append((part["supplier_id"], subtotal - removed))
    excluded = _decimal(costs.excluded_subtotal)
    after = replace(costs, excluded_subtotal=None if excluded is None else excluded - removed_excluded)
    cost_decrease = _purchase_cost(row, costs) - _purchase_cost(
        {**row, "cost": _decimal(row["cost"]) - removed_total}, after,
    )

    rate = costs.basis.rate_of(row["order_id"])
    if not costs.receives_refund or rate is None:
        return cost_decrease, Decimal(0)

    def refund(parts: Iterable[tuple[int | None, Decimal]]) -> Decimal:
        return refunds.order_tax_refund(
            (refunds.RefundPart(amount, *costs.basis.marks.get(supplier, (False, False))) for supplier, amount in parts),
            rate_percent=rate, day=costs.basis.days[row["order_id"]],
        )

    before = [(p["supplier_id"], Decimal(str(p["subtotal"]))) for p in costs.parts]
    return cost_decrease, refund(before) - refund(left)


def _order_adjustments(row: Any, costs: _Costs, records: list[dict]) -> list[SaleAdjustment]:
    """注文1件の検品の記録から、起きた日ごとの調整を出す。1日分 = その日までの累計 − 前の日までの累計。"""
    bundles = {p["allocation_id"]: p["bundle_size"] for p in costs.parts}
    items = {p["allocation_id"]: p["order_item_id"] for p in costs.parts}
    moves: dict[date, dict[int, int]] = {}
    for r in records:
        pieces = r["quantity"] if r["is_loose"] else r["quantity"] * (bundles[r["allocation_id"]] or 1)
        events = [(sale_date(r["inspected_at"]), pieces)]
        if r["voided_at"] is not None:
            events.append((sale_date(r["voided_at"]), -pieces))
        for day, change in events:
            on_day = moves.setdefault(day, {})
            on_day[r["allocation_id"]] = on_day.get(r["allocation_id"], 0) + change

    found: list[SaleAdjustment] = []
    total: dict[int, int] = {}
    previous = (Decimal(0), Decimal(0))
    for day in sorted(moves):
        for allocation_id, change in moves[day].items():
            total[allocation_id] = total.get(allocation_id, 0) + change
        current = _removed_amounts(row, costs, total)
        cost, refund = current[0] - previous[0], current[1] - previous[1]
        previous = current
        if cost or refund:
            found.append(SaleAdjustment(
                order_id=row["order_id"], happened_on=day, restocked_cost=cost, tax_refund_decrease=refund,
                order_item_ids=tuple(sorted({items[a] for a, change in moves[day].items() if change})),
            ))
    return found


async def load_sale_adjustments(
    db: AsyncSession,
    *,
    tenant_id: int | None = None,
    order_id: int | None = None,
    join: str = "",
    where: str = "",
    params: dict | None = None,
    happened_from: date | None = None,
    happened_to: date | None = None,
) -> list[SaleAdjustment]:
    """返品の検品で動いた仕入れ代金を、注文ごと・起きた日ごとに返す（設計 order-returns D8・D9）。

    絞り込みは load_order_sales と同じ。happened_from は含み、happened_to は含まない（日本時間の日付）。
    発送した日では絞らない。「戻さない」は入れない。粗利が空の注文は返さない。
    load_order_sales が返す発送した月の値は変えない。作業の報酬は戻しても変わらないので含めない。
    """
    def table(name: str) -> str:
        return name if tenant_id is None else tenant_table_ref(db, tenant_id, name)

    one = "" if order_id is None else " AND it.order_id = :sales_order_id"
    result = await db.execute(
        text(
            "SELECT it.order_id, r.allocation_id, r.quantity, r.is_loose, r.inspected_at, r.voided_at "
            f"FROM {table('order_item_returns')} r "
            f"JOIN {table('order_item_allocations')} a ON a.id = r.allocation_id "
            f"JOIN {table('order_items')} it ON it.id = a.order_item_id "
            f"WHERE r.disposition <> 'discard'{one} ORDER BY r.id"
        ),
        {} if order_id is None else {"sales_order_id": order_id},
    )
    records: dict[int, list[dict]] = {}
    for r in result.mappings().all():
        records.setdefault(r["order_id"], []).append(r)
    if not records:
        return []

    conditions = ([where] if where else []) + ["o.id IN :returned_ids"]
    statement = text(order_sales_query(table, join=join, where=" AND ".join(conditions))).bindparams(
        bindparam("returned_ids", expanding=True),
    )
    result = await db.execute(statement, {**(params or {}), "returned_ids": sorted(records)})
    rows = result.mappings().all()
    costs = await _load_costs(db, table, rows)
    found: list[SaleAdjustment] = []
    for row in rows:
        order_cost = costs.get(row["order_id"])
        if order_cost is None or build_order_sale(row, order_cost).gross is None:
            continue
        found.extend(
            a for a in _order_adjustments(row, order_cost, records[row["order_id"]])
            if (happened_from is None or a.happened_on >= happened_from)
            and (happened_to is None or a.happened_on < happened_to)
        )
    return found


def total_sales(rows: Iterable[OrderSale], adjustments: Iterable[SaleAdjustment] = ()) -> SalesTotals:
    """発送済みの行の合計。adjustments（返品の調整）の仕入れ代金は費用から引き、粗利に足す。

    売上と請求の円は変えないので、粗利率は調整後の粗利で出る。
    """
    revenue = cost = gross = billed = Decimal(0)
    uncosted = 0
    for adjustment in adjustments:
        cost -= adjustment.restocked_cost
        gross += adjustment.restocked_cost
    for row in rows:
        if not row.shipped:
            continue
        revenue += row.revenue or Decimal(0)
        if row.gross is not None:
            cost += row.total_cost
            gross += row.gross
            billed += row.billed_jpy
        else:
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
