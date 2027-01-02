"""注文の担当の記録（order_commissions の（注文・役）の1行）と、報酬の計算が読むまとめ読み（設計 §4-3）。

この部品は commit も rollback もしない。書き込みは order_flow が search_path の部屋で呼ぶ。
order_sales と order_flow を import しない（循環を避けるため）。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import compensation_rules as rules

Table = Callable[[str], str]
_CHUNK = 5000


def _plain(name: str) -> str:
    return name


def as_datetime(value: Any) -> datetime | None:
    """DB の時刻を時差つきにする（文字列・時差なしは UTC とみなす）。"""
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class Assignment:
    user_id: int | None
    is_employee: bool
    trouble_resolved_at: datetime | None


# ---------------------------------------------------------------------------
# まとめ読み
# ---------------------------------------------------------------------------


async def load_versions(db: AsyncSession, table: Table = _plain) -> list[rules.SettingVersion]:
    result = await db.execute(text(
        f"SELECT id, effective_from, rates, include_tax_refund FROM {table('tenant_commission_setting_versions')}"
    ))
    return [
        rules.SettingVersion(
            id=r["id"], effective_from=as_datetime(r["effective_from"]), rules=rules.parse_rates(r["rates"]),
            include_tax_refund=bool(r["include_tax_refund"]),
        )
        for r in result.mappings().all()
    ]


async def load_assignments(
    db: AsyncSession, order_ids: list[int], table: Table = _plain,
) -> dict[int, dict[str, Assignment]]:
    """注文ごと・役ごとの担当。注文の数だけ問い合わせを増やさない。旧い役 `sales` は読まない。"""
    if not order_ids:
        return {}
    statement = text(
        "SELECT oc.order_id, oc.role, oc.staff_id, s.is_employee, o.trouble_resolved_at "
        f"FROM {table('order_commissions')} oc "
        f"JOIN {table('orders')} o ON o.id = oc.order_id "
        f"LEFT JOIN {table('staff')} s ON s.user_id = oc.staff_id "
        "WHERE oc.order_id IN :ids AND oc.role <> 'sales'"
    ).bindparams(bindparam("ids", expanding=True))
    found: dict[int, dict[str, Assignment]] = {}
    for start in range(0, len(order_ids), _CHUNK):
        result = await db.execute(statement, {"ids": order_ids[start:start + _CHUNK]})
        for r in result.mappings().all():
            found.setdefault(r["order_id"], {})[r["role"]] = Assignment(
                user_id=r["staff_id"], is_employee=bool(r["is_employee"]),
                trouble_resolved_at=as_datetime(r["trouble_resolved_at"]),
            )
    return found


# ---------------------------------------------------------------------------
# 自動の記録（order_flow が呼ぶ）。人が入っている行は上書きしない
# ---------------------------------------------------------------------------


async def is_roster_member(db: AsyncSession, user_id: int | None) -> bool:
    """この会社の名簿に居る人か。"""
    if user_id is None:
        return False
    return (await db.execute(
        text("SELECT 1 FROM staff WHERE user_id = :uid"), {"uid": user_id},
    )).first() is not None


def _upsert(where: str) -> str:
    return (
        "INSERT INTO order_commissions (order_id, tenant_id, role, staff_id, assigned_at) "
        "VALUES (:oid, :tid, :role, :uid, CASE WHEN :has_user = 1 THEN CURRENT_TIMESTAMP END) "
        "ON CONFLICT (order_id, role) DO UPDATE SET staff_id = excluded.staff_id, assigned_by = NULL, "
        f"assigned_at = excluded.assigned_at, updated_at = CURRENT_TIMESTAMP WHERE {where}"
    )


async def _write(db: AsyncSession, tenant_id: int, order_id: int, role: str, user_id: int | None, where: str) -> None:
    await db.execute(
        text(_upsert(where)),
        {"oid": order_id, "tid": tenant_id, "role": role, "uid": user_id, "has_user": 0 if user_id is None else 1},
    )


async def record_role(db: AsyncSession, tenant_id: int, order_id: int, role: str, user_id: int | None) -> None:
    """操作した人を役に書く。操作した人が分からない・名簿に居ない時は行を作らない。"""
    if await is_roster_member(db, user_id):
        await _write(db, tenant_id, order_id, role, user_id, "order_commissions.staff_id IS NULL")


async def record_trouble(db: AsyncSession, tenant_id: int, order_id: int, user_id: int | None) -> None:
    """トラブルは解決のたびに最後の人へ替える。人が直した行（assigned_by あり）と支払い済みの明細にある行は替えない。"""
    if await is_roster_member(db, user_id):
        await _write(
            db, tenant_id, order_id, rules.TROUBLE, user_id,
            "order_commissions.assigned_by IS NULL AND NOT EXISTS (SELECT 1 FROM commission_payout_lines l "
            "WHERE l.order_id = order_commissions.order_id AND l.role = order_commissions.role)",
        )


async def clear_purchase(db: AsyncSession, order_id: int) -> None:
    """仕入れの確定を取り消した時に、担当を空に戻す。"""
    await db.execute(
        text(
            "UPDATE order_commissions SET staff_id = NULL, assigned_by = NULL, assigned_at = NULL, "
            "updated_at = CURRENT_TIMESTAMP WHERE order_id = :oid AND role = 'purchase'"
        ),
        {"oid": order_id},
    )


async def record_shipping(db: AsyncSession, tenant_id: int, order_id: int, actor_user_id: int | None) -> None:
    """発送の担当と、同じ取引で営業の2行を書く。営業が決まらない時は、人が空の行を作る。"""
    await record_role(db, tenant_id, order_id, rules.SHIP, actor_user_id)
    row = (await db.execute(
        text(
            "SELECT (SELECT u.id FROM public.users u WHERE u.id = l.acquired_by_user_id) AS acquired, "
            "(SELECT u.id FROM public.users u WHERE u.id = COALESCE(c.sales_rep_id, l.assigned_to)) AS current_rep "
            "FROM orders o LEFT JOIN companies c ON c.id = o.company_id "
            "LEFT JOIN leads l ON l.id = c.lead_id WHERE o.id = :oid"
        ),
        {"oid": order_id},
    )).mappings().first()
    people = {
        rules.SALES_ACQUIRED: None if row is None else row["acquired"],
        rules.SALES_CURRENT: None if row is None else row["current_rep"],
    }
    for role, user_id in people.items():
        await _write(db, tenant_id, order_id, role, user_id, "order_commissions.staff_id IS NULL")
