"""月ごとの報酬の集計・支払いの固定・担当の直し（設計 compensation-page §4-3）。

- 報酬は保存せず、読むたびに計算する。支払い済みの人の月だけは、固定した明細を読む。
- 月は日本時間。トラブルの行は、発送と解決の遅い方の月。発送前のキャンセルはキャンセルの月。
- この部品は commit も rollback もしない。表は会社の部屋の名前を付けて読み書きする。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import tenant_table_ref
from app.services import compensation_rules as rules
from app.services import order_sales
from app.services.compensation_roles import Assignment, as_datetime, load_assignments, load_versions
from app.services.time import JST, _jst_month_range_utc

PAID = "paid"
UNPAID = "unpaid"
NONE = "none"

NOT_CLOSED = "compensation_month_not_closed"
COSTS_MISSING = "compensation_costs_missing"
SALES_UNASSIGNED = "compensation_sales_unassigned"
NOTHING_TO_PAY = "compensation_nothing_to_pay"

# 足りない費用の名前（order_sales の3つのほか）
MISSING_TAX_RATE = "tax_rate"
MISSING_PURCHASE_COST = "purchase_cost"
MISSING_EXCHANGE_RATE = "exchange_rate"

_SHIPPED_IN_MONTH = (
    "((o.shipped_at >= :mstart AND o.shipped_at < :mend) OR "
    "(o.shipped_at < :mstart AND o.trouble_resolved_at >= :mstart AND o.trouble_resolved_at < :mend))"
)
_CANCELLED_IN_MONTH = "(o.shipped_at IS NULL AND o.cancelled_at >= :mstart AND o.cancelled_at < :mend)"


class CompensationError(Exception):
    """断る時の例外。受け口が HTTPException に替える。"""

    def __init__(self, code: str, http_status: int = 409):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


@dataclass(frozen=True)
class Month:
    period: date  # 月の1日
    start: datetime
    end: datetime

    @property
    def label(self) -> str:
        return self.period.strftime("%Y-%m")

    def closed(self, now: datetime) -> bool:
        return self.end <= now

    def contains(self, at: datetime) -> bool:
        return self.start <= at < self.end


def month_of(year: int, month: int) -> Month:
    start, end = _jst_month_range_utc(year, month)
    return Month(date(year, month, 1), start, end)


def month_containing(at: datetime) -> Month:
    local = at.astimezone(JST)
    return month_of(local.year, local.month)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Line:
    order_id: int
    order_number: str
    company_name: str | None
    user_id: int
    role: str
    shipped_at: datetime | None
    basis: str
    basis_amount: Decimal | None
    rate: Decimal
    fixed_amount: Decimal
    amount: Decimal


@dataclass
class Pending:
    order_id: int
    order_number: str
    company_name: str | None
    missing: list[str]
    user_ids: set[int] = field(default_factory=set)


@dataclass
class Unassigned:
    order_id: int
    order_number: str
    company_name: str | None
    roles: list[str]


@dataclass
class MonthData:
    lines: list[Line] = field(default_factory=list)
    pending: list[Pending] = field(default_factory=list)
    unassigned: list[Unassigned] = field(default_factory=list)


Table = Callable[[str], str]


def _tables(db: AsyncSession, tenant_id: int) -> Table:
    return lambda name: tenant_table_ref(db, tenant_id, name)


async def _paid_roles(db: AsyncSession, table: Table, order_ids: list[int]) -> set[tuple[int, str]]:
    """支払い済みの明細にある（注文, 役）。ほかの月では数えない。"""
    if not order_ids:
        return set()
    statement = text(
        f"SELECT order_id, role FROM {table('commission_payout_lines')} WHERE order_id IN :ids"
    ).bindparams(bindparam("ids", expanding=True))
    result = await db.execute(statement, {"ids": order_ids})
    return {(r["order_id"], r["role"]) for r in result.mappings().all()}


async def _cancelled_orders(db: AsyncSession, table: Table, month: Month) -> list[dict]:
    """発送前にキャンセルした、請求書のある注文（試しの入金の会社は除く）。"""
    result = await db.execute(
        text(
            "SELECT o.id AS order_id, o.order_number, co.name AS company_name, o.cancelled_at, "
            "COALESCE(al.total, 0) AS allocations, COALESCE(al.confirmed, 0) AS confirmed "
            f"FROM {table('orders')} o LEFT JOIN {table('companies')} co ON co.id = o.company_id "
            "LEFT JOIN (SELECT it.order_id, COUNT(*) AS total, COUNT(a.confirmed_at) AS confirmed "
            f"FROM {table('order_item_allocations')} a JOIN {table('order_items')} it ON it.id = a.order_item_id "
            "GROUP BY it.order_id) al ON al.order_id = o.id "
            f"WHERE {_CANCELLED_IN_MONTH} AND o.invoice_id IS NOT NULL "
            f"AND {order_sales.not_test_company_condition('o', table('companies'))} ORDER BY o.id"
        ),
        {"mstart": month.start, "mend": month.end},
    )
    return [dict(r) for r in result.mappings().all()]


def _missing_names(sale: order_sales.OrderSale) -> list[str]:
    missing = list(sale.missing_costs)
    if sale.tax_rate_missing:
        missing.append(MISSING_TAX_RATE)
    if not missing and sale.gross is None:
        missing.append(MISSING_EXCHANGE_RATE if sale.billed_jpy is None else MISSING_PURCHASE_COST)
    return missing


def _add_shipped(
    data: MonthData, month: Month, sale: order_sales.OrderSale, version: rules.SettingVersion,
    assigned: dict[str, Assignment], paid: set[tuple[int, str]],
) -> None:
    shipped_at = as_datetime(sale.shipped_at)
    roles = []
    if month.contains(shipped_at):
        roles = [role for role in rules.ROLES if role != rules.TROUBLE]
    trouble = assigned.get(rules.TROUBLE)
    if trouble is not None and trouble.trouble_resolved_at is not None \
            and month.contains(max(shipped_at, trouble.trouble_resolved_at)):
        roles.append(rules.TROUBLE)

    missing = _missing_names(sale)
    pending: Pending | None = None
    unassigned: list[str] = []
    for role in roles:
        if (sale.order_id, role) in paid:
            continue
        rule = version.rules[role]
        person = assigned.get(role)
        if person is None or person.user_id is None:
            if role in rules.SALES_ROLES and not rule.is_zero:
                unassigned.append(role)
            continue
        if missing:
            if pending is None:
                pending = Pending(sale.order_id, sale.order_number, sale.company_name, missing)
                data.pending.append(pending)
            pending.user_ids.add(person.user_id)
            continue
        base = rules.basis_amount(
            rule.basis, sale.billed_jpy, sale.gross, sale.tax_refund, version.include_tax_refund,
        )
        amount = Decimal(0) if person.is_employee else rules.line_amount(rule, base)
        data.lines.append(Line(
            order_id=sale.order_id, order_number=sale.order_number, company_name=sale.company_name,
            user_id=person.user_id, role=role, shipped_at=shipped_at, basis=rule.basis, basis_amount=base,
            rate=rule.rate, fixed_amount=rule.fixed, amount=amount,
        ))
    if unassigned:
        data.unassigned.append(Unassigned(sale.order_id, sale.order_number, sale.company_name, unassigned))


def _add_cancelled(
    data: MonthData, order: dict, version: rules.SettingVersion,
    assigned: dict[str, Assignment], paid: set[tuple[int, str]],
) -> None:
    """発送前のキャンセル: 仕入れ（全部確定済み）とトラブルの固定の分だけ。"""
    confirmed = order["allocations"] > 0 and order["allocations"] == order["confirmed"]
    for role in (rules.PURCHASE, rules.TROUBLE):
        person = assigned.get(role)
        if person is None or person.user_id is None or (order["order_id"], role) in paid:
            continue
        if role == rules.PURCHASE and not confirmed:
            continue
        rule = version.rules[role]
        data.lines.append(Line(
            order_id=order["order_id"], order_number=order["order_number"], company_name=order["company_name"],
            user_id=person.user_id, role=role, shipped_at=None, basis=rule.basis, basis_amount=None,
            rate=Decimal(0), fixed_amount=rule.fixed, amount=Decimal(0) if person.is_employee else rule.fixed,
        ))


async def compute_month(db: AsyncSession, tenant_id: int, month: Month) -> MonthData:
    """月の報酬の行・入力待ちの注文・営業が未定の注文を計算する。"""
    table = _tables(db, tenant_id)
    data = MonthData()
    versions = await load_versions(db, table)
    if not versions:
        return data
    sales = [
        sale for sale in await order_sales.load_order_sales(
            db, tenant_id=tenant_id, where=_SHIPPED_IN_MONTH,
            params={"mstart": month.start, "mend": month.end},
        )
        if sale.invoice_id is not None and sale.shipped
    ]
    cancelled = await _cancelled_orders(db, table, month)
    ids = [sale.order_id for sale in sales] + [order["order_id"] for order in cancelled]
    assignments = await load_assignments(db, ids, table)
    paid = await _paid_roles(db, table, ids)
    for sale in sorted(sales, key=lambda s: (as_datetime(s.shipped_at), s.order_id)):
        version = rules.pick_version(versions, as_datetime(sale.shipped_at))
        if version is not None:
            _add_shipped(data, month, sale, version, assignments.get(sale.order_id, {}), paid)
    for order in cancelled:
        version = rules.pick_version(versions, as_datetime(order["cancelled_at"]))
        if version is not None:
            _add_cancelled(data, order, version, assignments.get(order["order_id"], {}), paid)
    return data


def blocked_reasons(user_id: int, data: MonthData, month: Month, now: datetime, amount: Decimal) -> list[str]:
    """支払い済みにできない理由（並びは 409 で断る順）。"""
    reasons = []
    if not month.closed(now):
        reasons.append(NOT_CLOSED)
    if any(user_id in pending.user_ids for pending in data.pending):
        reasons.append(COSTS_MISSING)
    if data.unassigned:
        reasons.append(SALES_UNASSIGNED)
    if amount == 0:
        reasons.append(NOTHING_TO_PAY)
    return reasons


# ---------------------------------------------------------------------------
# 支払い
# ---------------------------------------------------------------------------


async def load_payouts(db: AsyncSession, tenant_id: int, period: date) -> dict[int, dict]:
    result = await db.execute(
        text(
            "SELECT id, user_id, total_amount, paid_at, paid_by "
            f"FROM {tenant_table_ref(db, tenant_id, 'commission_payouts')} WHERE period_month = :period"
        ),
        {"period": period},
    )
    return {r["user_id"]: dict(r) for r in result.mappings().all()}


async def load_payout_lines(db: AsyncSession, tenant_id: int, payout_id: int) -> list[dict]:
    """固定した明細（金額は明細の表だけから。注文番号・会社名・発送日は表示のために注文から読む）。"""
    table = _tables(db, tenant_id)
    result = await db.execute(
        text(
            "SELECT l.order_id, o.order_number, co.name AS company_name, o.shipped_at, l.role, l.basis, "
            "l.basis_amount, l.rate, l.fixed_amount, l.amount "
            f"FROM {table('commission_payout_lines')} l JOIN {table('orders')} o ON o.id = l.order_id "
            f"LEFT JOIN {table('companies')} co ON co.id = o.company_id "
            "WHERE l.payout_id = :pid ORDER BY o.shipped_at, l.order_id, l.id"
        ),
        {"pid": payout_id},
    )
    return [dict(r) for r in result.mappings().all()]


async def _lock_month_orders(db: AsyncSession, tenant_id: int, month: Month) -> None:
    """その月の対象の注文の行に、id 順で鍵を掛ける。"""
    await db.execute(
        text(
            f"SELECT o.id FROM {tenant_table_ref(db, tenant_id, 'orders')} o "
            f"WHERE {_SHIPPED_IN_MONTH} OR {_CANCELLED_IN_MONTH} ORDER BY o.id FOR UPDATE"
        ),
        {"mstart": month.start, "mend": month.end},
    )


async def mark_paid(
    db: AsyncSession, tenant_id: int, user_id: int, month: Month, actor_user_id: int,
) -> tuple[dict, list[Line] | None]:
    """支払い済みにする。(支払いの行, 書いた明細) を返す。もう支払い済みなら明細は None（何も書かない）。"""
    await _lock_month_orders(db, tenant_id, month)
    existing = (await load_payouts(db, tenant_id, month.period)).get(user_id)
    if existing is not None:
        return existing, None
    if not month.closed(now_utc()):
        raise CompensationError(NOT_CLOSED)
    data = await compute_month(db, tenant_id, month)
    lines = [line for line in data.lines if line.user_id == user_id]
    total = sum((line.amount for line in lines), Decimal(0))
    reasons = blocked_reasons(user_id, data, month, now_utc(), total)
    if reasons:
        raise CompensationError(reasons[0])

    table = _tables(db, tenant_id)
    payout_id = (await db.execute(
        text(
            f"INSERT INTO {table('commission_payouts')} "
            "(tenant_id, user_id, period_month, total_amount, paid_by) "
            "VALUES (:tid, :uid, :period, :total, :by) ON CONFLICT (user_id, period_month) DO NOTHING RETURNING id"
        ),
        {"tid": tenant_id, "uid": user_id, "period": month.period, "total": total, "by": actor_user_id},
    )).scalar_one_or_none()
    if payout_id is None:
        return (await load_payouts(db, tenant_id, month.period))[user_id], None
    await db.execute(
        text(
            f"INSERT INTO {table('commission_payout_lines')} "
            "(tenant_id, payout_id, order_id, role, basis, basis_amount, rate, fixed_amount, amount) VALUES "
            "(:tid, :pid, :order_id, :role, :basis, :basis_amount, :rate, :fixed_amount, :amount)"
        ),
        [
            {
                "tid": tenant_id, "pid": payout_id, "order_id": line.order_id, "role": line.role,
                "basis": line.basis, "basis_amount": line.basis_amount, "rate": line.rate,
                "fixed_amount": line.fixed_amount, "amount": line.amount,
            }
            for line in lines
        ],
    )
    return (await load_payouts(db, tenant_id, month.period))[user_id], lines


async def unmark_paid(
    db: AsyncSession, tenant_id: int, user_id: int, month: Month,
) -> tuple[dict, list[dict]] | None:
    """未払いに戻す（支払いの行を消す）。消した (支払いの行, 明細) を返す。もう未払いなら None。"""
    table = _tables(db, tenant_id)
    found = (await db.execute(
        text(
            "SELECT id, user_id, total_amount, paid_at, paid_by "
            f"FROM {table('commission_payouts')} WHERE user_id = :uid AND period_month = :period FOR UPDATE"
        ),
        {"uid": user_id, "period": month.period},
    )).mappings().first()
    if found is None:
        return None
    lines = await load_payout_lines(db, tenant_id, found["id"])
    await db.execute(
        text(f"DELETE FROM {table('commission_payout_lines')} WHERE payout_id = :pid"), {"pid": found["id"]},
    )
    await db.execute(text(f"DELETE FROM {table('commission_payouts')} WHERE id = :pid"), {"pid": found["id"]})
    return dict(found), lines


# ---------------------------------------------------------------------------
# 担当の直し
# ---------------------------------------------------------------------------


async def assign_role(
    db: AsyncSession, tenant_id: int, order_id: int, role: str, user_id: int, actor_user_id: int,
) -> tuple[dict, dict]:
    """担当を直す。(前の値, 後の値) を返す。"""
    table = _tables(db, tenant_id)
    order = (await db.execute(
        text(
            "SELECT id, company_id, shipped_at, cancelled_at, trouble_resolved_at "
            f"FROM {table('orders')} WHERE id = :id FOR UPDATE"
        ),
        {"id": order_id},
    )).mappings().first()
    if order is None:
        raise CompensationError("not_found:order", 404)
    paid = (await db.execute(
        text(f"SELECT 1 FROM {table('commission_payout_lines')} WHERE order_id = :id LIMIT 1"), {"id": order_id},
    )).first()
    if paid is not None:
        raise CompensationError("compensation_order_paid")
    member = (await db.execute(
        text(f"SELECT 1 FROM {table('staff')} WHERE user_id = :uid"), {"uid": user_id},
    )).first()
    if member is None:
        raise CompensationError("compensation_user_not_found", 422)

    # この役の行が数えられる月が、選んだ人の支払い済みの月なら断る
    shipped_at = as_datetime(order["shipped_at"])
    counted_at = shipped_at
    if role == rules.TROUBLE and shipped_at is not None:
        resolved = as_datetime(order["trouble_resolved_at"])
        counted_at = None if resolved is None else max(shipped_at, resolved)
    elif shipped_at is None and role in (rules.PURCHASE, rules.TROUBLE):
        counted_at = as_datetime(order["cancelled_at"])
    if counted_at is not None and user_id in await load_payouts(db, tenant_id, month_containing(counted_at).period):
        raise CompensationError("compensation_month_paid")

    old = (await db.execute(
        text(
            f"SELECT staff_id, assigned_by, assigned_at FROM {table('order_commissions')} "
            "WHERE order_id = :oid AND role = :role"
        ),
        {"oid": order_id, "role": role},
    )).mappings().first()
    await db.execute(
        text(
            f"INSERT INTO {table('order_commissions')} (order_id, tenant_id, role, staff_id, assigned_by, assigned_at) "
            "VALUES (:oid, :tid, :role, :uid, :by, CURRENT_TIMESTAMP) "
            "ON CONFLICT (order_id, role) DO UPDATE SET staff_id = excluded.staff_id, "
            "assigned_by = excluded.assigned_by, assigned_at = excluded.assigned_at, updated_at = CURRENT_TIMESTAMP"
        ),
        {"oid": order_id, "tid": tenant_id, "role": role, "uid": user_id, "by": actor_user_id},
    )
    before = _json_values(dict(old)) if old is not None else {"staff_id": None}
    after: dict[str, Any] = {"order_id": order_id, "role": role, "staff_id": user_id}

    # 獲得はリードの獲得者が空の時だけ、今の担当は会社の担当が空の時だけ、そこにも書く
    if role == rules.SALES_ACQUIRED and order["company_id"] is not None:
        written = (await db.execute(
            text(
                f"UPDATE {table('leads')} SET acquired_by_user_id = :uid "
                f"WHERE id = (SELECT lead_id FROM {table('companies')} WHERE id = :cid) "
                "AND acquired_by_user_id IS NULL RETURNING id"
            ),
            {"uid": user_id, "cid": order["company_id"]},
        )).first()
        if written is not None:
            after["lead_acquired_by_user_id"] = {"lead_id": written[0], "before": None, "after": user_id}
    if role == rules.SALES_CURRENT and order["company_id"] is not None:
        written = (await db.execute(
            text(
                f"UPDATE {table('companies')} SET sales_rep_id = :uid "
                "WHERE id = :cid AND sales_rep_id IS NULL RETURNING id"
            ),
            {"uid": user_id, "cid": order["company_id"]},
        )).first()
        if written is not None:
            after["company_sales_rep_id"] = {"company_id": written[0], "before": None, "after": user_id}
    return before, after


def _json_values(values: dict) -> dict:
    """監査記録に入れる形（金額と時刻は文字列）。"""
    return {
        key: str(value) if isinstance(value, (Decimal, datetime, date)) else value
        for key, value in values.items()
    }


def audit_payout(payout: dict, lines: list) -> dict:
    """支払いの監査記録（前後の額・支払日・明細）。"""
    rows = [line if isinstance(line, dict) else line.__dict__ for line in lines]
    keys = ("order_id", "role", "basis", "basis_amount", "rate", "fixed_amount", "amount")
    return {
        **_json_values({k: payout[k] for k in ("user_id", "total_amount", "paid_at", "paid_by")}),
        "lines": [_json_values({k: row[k] for k in keys}) for row in rows],
    }
