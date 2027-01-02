"""報酬の受け口（設計 docs/handoff/compensation-page/design.md §4-3・§4-4）。

- GET  /compensation/monthly?month=           — 1人1行・入力待ち・営業が未定の注文
- GET  /compensation/monthly/{user_id}?month= — 注文ごとの明細
- PUT  /compensation/monthly/{user_id}/payout — 支払い済み／未払いに戻す
- GET・POST /compensation/settings            — 設定と履歴。保存は版を足すだけで、直す・消す受け口は無い
- PUT  /compensation/suppliers/{supplier_id}  — 仕入先の消費税の印
- PUT  /compensation/tax-refund               — 会社が還付を受けるか（オーナーだけ）
- PUT  /compensation/orders/{order_id}/roles/{role} — 担当の直し

権限の鍵は compensation.manage。無い人は月の一覧と明細の自分の分だけを読める。
最初の保存より前に発送した注文は、報酬の対象にならない。
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import dependencies as auth_dependencies
from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_permission,
    require_tenant_owner,
    reset_tenant_context,
    tenant_table_ref,
)
from app.auth.system_roles import is_tenant_owner
from app.cache import invalidate_dashboard_cache
from app.database import get_db
from app.models import User
from app.routers.roles import _hidden_role_params, _visible_role_sql, _visible_text
from app.schemas.compensation import (
    CompensationDetailResponse,
    CompensationLine,
    CompensationMonthlyResponse,
    CompensationPayoutUpdate,
    CompensationPendingOrder,
    CompensationRole,
    CompensationRoleResponse,
    CompensationRoleUpdate,
    CompensationRow,
    CompensationRuleValue,
    CompensationSettingsCreate,
    CompensationSettingsResponse,
    CompensationSettingsVersion,
    CompensationSupplier,
    CompensationSupplierUpdate,
    CompensationTaxRefundResponse,
    CompensationTaxRefundUpdate,
    CompensationUnassignedOrder,
)
from app.services import compensation, order_sales
from app.services import compensation_rules as rules
from app.services.audit import record_audit_log
from app.services.compensation_roles import load_versions

router = APIRouter(prefix="/compensation")

MANAGE = "compensation.manage"
_MONTH_PATTERN = r"^2\d{3}-(0[1-9]|1[0-2])$"


def _month(value: str) -> compensation.Month:
    return compensation.month_of(int(value[:4]), int(value[5:7]))


async def _permissions(db: AsyncSession, tenant_id: int, user_id: int) -> set[str]:
    return await auth_dependencies.load_user_permissions(db, tenant_id, user_id)


async def _commit(db: AsyncSession, tenant_id: int, *, gross_changed: bool) -> None:
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072
    if gross_changed:
        await invalidate_dashboard_cache(tenant_id)


async def _roster(db: AsyncSession, current_user: User) -> dict[int, dict]:
    """名簿（user_id ごと）。ロールは routers/staff.py の名簿と同じ選び方。"""
    result = await db.execute(
        _visible_text(f"""
            SELECT s.user_id, s.surname_jp, s.given_name_jp, s.status, rr.name AS role_name
            FROM staff s
            LEFT JOIN roles rr ON rr.id = (
                SELECT r.id FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                WHERE ur.user_id = s.user_id AND {_visible_role_sql("r.system_key")}
                ORDER BY r.priority DESC, r.id LIMIT 1
            )
        """),
        _hidden_role_params(current_user),
    )
    return {
        r["user_id"]: {
            "name": f"{r['surname_jp'] or ''} {r['given_name_jp'] or ''}".strip(),
            "role_name": r["role_name"], "active": r["status"] == "active",
        }
        for r in result.mappings().all()
    }


def _known(user_id: int, roster: dict, data: compensation.MonthData) -> bool:
    """名簿か、その月の計算の明細・入力待ちに居る人か。"""
    return user_id in roster or any(line.user_id == user_id for line in data.lines) \
        or any(user_id in p.user_ids for p in data.pending)


def _row(
    user_id: int, month: compensation.Month, data: compensation.MonthData, payout: dict | None, roster: dict,
) -> CompensationRow:
    person = roster.get(user_id) or {}
    paid_by = None
    if payout is not None:
        amount, pay_status, reasons = payout["total_amount"], compensation.PAID, []
        paid_by = (roster.get(payout["paid_by"]) or {}).get("name")
    else:
        amount = sum((line.amount for line in data.lines if line.user_id == user_id), 0)
        pay_status = compensation.UNPAID if amount else compensation.NONE
        reasons = compensation.blocked_reasons(user_id, data, month, compensation.now_utc(), amount)
    return CompensationRow(
        user_id=user_id, name=person.get("name") or "", role_name=person.get("role_name"), amount=amount,
        status=pay_status, paid_at=None if payout is None else payout["paid_at"], paid_by_name=paid_by,
        blocked_reasons=reasons,
    )


def _pending(data: compensation.MonthData, user_ids: set[int]) -> list[CompensationPendingOrder]:
    return [
        CompensationPendingOrder(
            order_id=p.order_id, order_number=p.order_number, company_name=p.company_name, missing_costs=p.missing,
        )
        for p in data.pending if p.user_ids & user_ids
    ]


@router.get("/monthly", response_model=CompensationMonthlyResponse)
async def get_monthly(
    month: str = Query(..., pattern=_MONTH_PATTERN),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """月の報酬。鍵の無い人には自分の行と、自分が担当の入力待ちだけを返す。"""
    target = _month(month)
    calculated_at = compensation.now_utc()
    manage = MANAGE in await _permissions(db, tenant_id, current_user.id)
    data = await compensation.compute_month(db, tenant_id, target)
    payouts = await compensation.load_payouts(db, tenant_id, target.period)
    roster = await _roster(db, current_user)

    users = {uid for uid, person in roster.items() if person["active"]} | set(payouts)
    users |= {line.user_id for line in data.lines}
    for pending in data.pending:
        users |= pending.user_ids
    if not manage:
        users &= {current_user.id}
    rows = sorted(
        (_row(uid, target, data, payouts.get(uid), roster) for uid in users), key=lambda r: (r.name, r.user_id),
    )
    return CompensationMonthlyResponse(
        month=target.label,
        calculated_at=calculated_at,
        month_closed=target.closed(calculated_at),
        rows=rows,
        pending_orders=_pending(data, users - set(payouts)),
        unassigned_orders=[
            CompensationUnassignedOrder(
                order_id=u.order_id, order_number=u.order_number, company_name=u.company_name, roles=u.roles,
            )
            for u in data.unassigned
        ] if manage else [],
    )


@router.get("/monthly/{user_id}", response_model=CompensationDetailResponse)
async def get_monthly_detail(
    user_id: int,
    month: str = Query(..., pattern=_MONTH_PATTERN),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """1人の月の明細。支払い済みの月は固定した明細を返す。"""
    permissions = await _permissions(db, tenant_id, current_user.id)
    manage = MANAGE in permissions
    if not manage and user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="compensation_own_only")
    target = _month(month)
    calculated_at = compensation.now_utc()
    roster = await _roster(db, current_user)
    payout = (await compensation.load_payouts(db, tenant_id, target.period)).get(user_id)
    data = compensation.MonthData()
    if payout is None:
        data = await compensation.compute_month(db, tenant_id, target)
        if not _known(user_id, roster, data):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:user")
        raw = [line.__dict__ for line in data.lines if line.user_id == user_id]
    else:
        raw = await compensation.load_payout_lines(db, tenant_id, payout["id"])

    locked: set[int] = set()
    if raw and payout is None:
        result = await db.execute(text(
            f"SELECT DISTINCT order_id FROM {tenant_table_ref(db, tenant_id, 'commission_payout_lines')}"
        ))
        locked = {r[0] for r in result.fetchall()}
    show_basis = manage or order_sales.VIEW_COST_PERMISSION in permissions
    lines = [
        CompensationLine(
            order_id=line["order_id"], order_number=line["order_number"], company_name=line["company_name"],
            role=line["role"], shipped_date=order_sales.sale_date(line["shipped_at"]), basis=line["basis"],
            basis_amount=line["basis_amount"] if show_basis else None,
            rate=line["rate"], fixed_amount=line["fixed_amount"], amount=line["amount"],
            editable=manage and payout is None and line["order_id"] not in locked,
        )
        for line in raw
    ]
    return CompensationDetailResponse(
        month=target.label,
        calculated_at=calculated_at,
        month_closed=target.closed(calculated_at),
        row=_row(user_id, target, data, payout, roster),
        lines=lines,
        pending_orders=_pending(data, {user_id}),
    )


@router.put(
    "/monthly/{user_id}/payout",
    response_model=CompensationRow,
    dependencies=[Depends(require_permission(MANAGE))],
)
async def put_payout(
    user_id: int,
    data: CompensationPayoutUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """支払い済みにする（paid=true）／未払いに戻す（false）。同じ指示が2回来たら今の状態を返す。"""
    target = _month(data.month)
    roster = await _roster(db, current_user)
    if user_id not in roster and user_id not in await compensation.load_payouts(db, tenant_id, target.period):
        # 名簿から消した人でも、その月の明細か入力待ちに居れば先へ進める。月の計算はこの時だけ流す
        if not _known(user_id, roster, await compensation.compute_month(db, tenant_id, target)):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:user")
    try:
        if data.paid:
            payout, lines = await compensation.mark_paid(db, tenant_id, user_id, target, current_user.id)
            if lines is not None:
                await record_audit_log(
                    db=db, tenant_id=tenant_id, user_id=current_user.id, action="pay",
                    table_name="commission_payouts", record_id=payout["id"],
                    old_data={"paid": False}, new_data=compensation.audit_payout(payout, lines),
                )
        else:
            payout = None
            removed = await compensation.unmark_paid(db, tenant_id, user_id, target)
            if removed is not None:
                await record_audit_log(
                    db=db, tenant_id=tenant_id, user_id=current_user.id, action="unpay",
                    table_name="commission_payouts", record_id=removed[0]["id"],
                    old_data=compensation.audit_payout(*removed), new_data={"paid": False},
                )
    except compensation.CompensationError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.code) from exc
    month_data = compensation.MonthData() if payout is not None else await compensation.compute_month(
        db, tenant_id, target,
    )
    response = _row(user_id, target, month_data, payout, roster)
    await _commit(db, tenant_id, gross_changed=False)
    return response


def _rule_values(values: dict) -> dict[str, CompensationRuleValue]:
    return {
        role: CompensationRuleValue(fixed=int(rule.fixed), basis=rule.basis, rate=rule.rate)
        for role, rule in values.items()
    }


async def _settings(db: AsyncSession, tenant_id: int, current_user: User) -> CompensationSettingsResponse:
    table = tenant_table_ref(db, tenant_id, "tenant_commission_setting_versions")
    result = await db.execute(text(
        f"SELECT id, created_by FROM {table} ORDER BY effective_from DESC, id DESC"
    ))
    created_by = {r["id"]: r["created_by"] for r in result.mappings().all()}
    versions = await load_versions(db, lambda name: tenant_table_ref(db, tenant_id, name))
    current = rules.pick_version(versions, compensation.now_utc())
    roster = await _roster(db, current_user)
    suppliers = (await db.execute(
        text(
            "SELECT s.id, s.name, t.price_excludes_tax, t.partial_refund FROM public.suppliers s "
            f"LEFT JOIN {tenant_table_ref(db, tenant_id, 'tenant_supplier_tax_settings')} t ON t.supplier_id = s.id "
            "WHERE (s.tenant_id IS NULL OR s.tenant_id = :tid) AND (s.is_active OR t.id IS NOT NULL) "
            "ORDER BY s.name, s.id"
        ),
        {"tid": tenant_id},
    )).mappings().all()
    return CompensationSettingsResponse(
        saved=current is not None,
        effective_from=None if current is None else current.effective_from,
        rates=_rule_values(rules.parse_rates(rules.DEFAULT_RATES) if current is None else current.rules),
        include_tax_refund=True if current is None else current.include_tax_refund,
        history=[
            CompensationSettingsVersion(
                id=v.id, effective_from=v.effective_from, rates=_rule_values(v.rules),
                include_tax_refund=v.include_tax_refund, created_by=created_by.get(v.id),
                created_by_name=(roster.get(created_by.get(v.id)) or {}).get("name"),
            )
            for v in sorted(versions, key=lambda v: (v.effective_from, v.id), reverse=True)
        ],
        suppliers=[
            CompensationSupplier(
                supplier_id=s["id"], name=s["name"], price_excludes_tax=bool(s["price_excludes_tax"]),
                partial_refund=bool(s["partial_refund"]),
            )
            for s in suppliers
        ],
        receives_tax_refund=await order_sales.load_receives_tax_refund(db, tenant_id),
        is_owner=is_tenant_owner(await auth_dependencies.get_user_system_keys(db, current_user.id)),
    )


@router.get(
    "/settings",
    response_model=CompensationSettingsResponse,
    dependencies=[Depends(require_permission(MANAGE))],
)
async def get_settings(
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """今の設定（保存が1件も無ければ初めの値と saved=false）・履歴・仕入先の印・切り替え。"""
    return await _settings(db, tenant_id, current_user)


@router.post(
    "/settings",
    response_model=CompensationSettingsResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission(MANAGE))],
)
async def create_settings(
    data: CompensationSettingsCreate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """設定の版を足す。使い始めはサーバーの今の時刻。最初の保存より前の発送は報酬の対象外になる。"""
    before = await _settings(db, tenant_id, current_user)
    rates = data.rates.model_dump(mode="json")
    version_id = (await db.execute(
        text(
            f"INSERT INTO {tenant_table_ref(db, tenant_id, 'tenant_commission_setting_versions')} "
            "(tenant_id, rates, include_tax_refund, created_by) "
            "VALUES (:tid, CAST(:rates AS jsonb), :include, :by) RETURNING id"
        ),
        {"tid": tenant_id, "rates": json.dumps(rates), "include": data.include_tax_refund, "by": current_user.id},
    )).scalar_one()
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id, action="create",
        table_name="tenant_commission_setting_versions", record_id=version_id,
        old_data={
            "saved": before.saved, "include_tax_refund": before.include_tax_refund,
            "rates": {role: value.model_dump(mode="json") for role, value in before.rates.items()},
        },
        new_data={"include_tax_refund": data.include_tax_refund, "rates": rates},
    )
    response = await _settings(db, tenant_id, current_user)
    await _commit(db, tenant_id, gross_changed=True)
    return response


@router.put(
    "/suppliers/{supplier_id}",
    response_model=CompensationSupplier,
    dependencies=[Depends(require_permission(MANAGE))],
)
async def put_supplier(
    supplier_id: int,
    data: CompensationSupplierUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """仕入先の消費税の印を保存する。この会社から見えない仕入先は 404。"""
    supplier = (await db.execute(
        text("SELECT id, name FROM public.suppliers WHERE id = :id AND (tenant_id IS NULL OR tenant_id = :tid)"),
        {"id": supplier_id, "tid": tenant_id},
    )).mappings().first()
    if supplier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:supplier")
    table = tenant_table_ref(db, tenant_id, "tenant_supplier_tax_settings")
    old = (await db.execute(
        text(f"SELECT price_excludes_tax, partial_refund FROM {table} WHERE supplier_id = :sid FOR UPDATE"),
        {"sid": supplier_id},
    )).mappings().first()
    values = data.model_dump()
    record_id = (await db.execute(
        text(
            f"INSERT INTO {table} (tenant_id, supplier_id, price_excludes_tax, partial_refund, updated_by) "
            "VALUES (:tid, :sid, :price_excludes_tax, :partial_refund, :by) "
            "ON CONFLICT (supplier_id) DO UPDATE SET price_excludes_tax = excluded.price_excludes_tax, "
            "partial_refund = excluded.partial_refund, updated_by = excluded.updated_by, "
            "updated_at = CURRENT_TIMESTAMP RETURNING id"
        ),
        {"tid": tenant_id, "sid": supplier_id, "by": current_user.id, **values},
    )).scalar_one()
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id, action="update",
        table_name="tenant_supplier_tax_settings", record_id=record_id,
        old_data={"supplier_id": supplier_id, **(dict(old) if old else
                  {"price_excludes_tax": False, "partial_refund": False})},
        new_data={"supplier_id": supplier_id, **values},
    )
    await _commit(db, tenant_id, gross_changed=True)
    return CompensationSupplier(supplier_id=supplier_id, name=supplier["name"], **values)


@router.put("/tax-refund", response_model=CompensationTaxRefundResponse)
async def put_tax_refund(
    data: CompensationTaxRefundUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(require_tenant_owner),
):
    """会社が消費税の還付を受けるかを保存する（オーナーだけ）。"""
    before = await order_sales.load_receives_tax_refund(db, tenant_id)
    await db.execute(
        text(
            "INSERT INTO public.tenant_settings (tenant_id, receives_tax_refund) VALUES (:tid, :value) "
            "ON CONFLICT (tenant_id) DO UPDATE SET receives_tax_refund = excluded.receives_tax_refund"
        ),
        {"tid": tenant_id, "value": data.receives_tax_refund},
    )
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id, action="update",
        table_name="tenant_settings", record_id=tenant_id,
        old_data={"receives_tax_refund": before}, new_data={"receives_tax_refund": data.receives_tax_refund},
    )
    await _commit(db, tenant_id, gross_changed=True)
    return CompensationTaxRefundResponse(receives_tax_refund=data.receives_tax_refund)


@router.put(
    "/orders/{order_id}/roles/{role}",
    response_model=CompensationRoleResponse,
    dependencies=[Depends(require_permission(MANAGE))],
)
async def put_order_role(
    order_id: int,
    role: CompensationRole,
    data: CompensationRoleUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """担当を直す。支払い済みの明細にある注文・支払い済みの月の人へは直せない。"""
    try:
        before, after = await compensation.assign_role(
            db, tenant_id, order_id, role, data.user_id, current_user.id,
        )
    except compensation.CompensationError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.code) from exc
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id, action="assign_role",
        table_name="order_commissions", record_id=order_id, old_data=before, new_data=after,
    )
    await _commit(db, tenant_id, gross_changed=True)
    return CompensationRoleResponse(order_id=order_id, role=role, user_id=data.user_id)
