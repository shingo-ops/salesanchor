"""請求書に載せる振込先（銀行・Wise）の口（ADR-1061 便2-2c3。design.md §3-4f・invoice-create-portfolio §3-8）。

- GET /admin/invoice-payment-methods?region=: 今の版（直された・消された行は除く）を sort_order, id の順に返す。
- POST: 一覧の行と詳細の行を1つの取引で足す。
- PUT /{method_id}: いつも新しい版を足し、古い行に superseded_by_id を入れる（id が変わる）。
- DELETE /{method_id}: deleted_at を入れる（行は残す）。
- 0行のときは 404（無い）か 409（もう今の版でない）。DB の見張り（SQLSTATE P0001）の断りも 409 にまとめる。
- 権限は会社情報の口と同じ（tenant.profile.view で読む・tenant.profile.edit で書く）。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_permission,
    reset_tenant_context,
    tenant_table_ref,
)
from app.database import get_db
from app.models import User
from app.schemas.invoice_payment_methods import (
    PaymentMethodBody,
    PaymentMethodResponse,
    PaymentRegion,
)
from app.services.audit import record_audit_log
from app.services.invoice_payment_method_rules import (
    BANK_FIELDS,
    WISE_FIELDS,
    audit_payment_values,
    check_payment_payload,
    normalize_payment_payload,
)

router = APIRouter()

_AUDIT_TABLE = "tenant_invoice_payment_methods"
_GUARD_SQLSTATE = "P0001"
_STALE = "payment_method_stale"
_NOT_FOUND = "not_found:payment_method"
_DETAIL_TABLE = {"bank": "tenant_invoice_payment_bank", "wise": "tenant_invoice_payment_wise"}
_DETAIL_FIELDS = {"bank": BANK_FIELDS, "wise": WISE_FIELDS}


def _is_guard_refusal(exc: BaseException) -> bool:
    """DB の見張り（RAISE EXCEPTION の既定 SQLSTATE P0001）の断りか。sqlstate と pgcode の両方・元の誤りも見る。"""
    orig = getattr(exc, "orig", None)
    for err in (orig, getattr(orig, "__cause__", None)):
        if err is None:
            continue
        code = getattr(err, "sqlstate", None) or getattr(err, "pgcode", None)
        if code is not None:
            return code == _GUARD_SQLSTATE
    return False


def _row_from_mapping(m: Any) -> dict[str, Any]:
    method_type = m["method_type"]
    detail = {key: m[f"d_{key}"] for key in _DETAIL_FIELDS[method_type]}
    return {
        "id": m["id"], "region": m["region"], "method_type": method_type,
        "display_name": m["display_name"], "sort_order": m["sort_order"],
        "is_active": m["is_active"], "updated_at": m["updated_at"],
        "bank": detail if method_type == "bank" else None,
        "wise": detail if method_type == "wise" else None,
    }


async def _read_current(
    db: AsyncSession, tenant_id: int, *, region: str | None = None, method_id: int | None = None,
) -> list[dict[str, Any]]:
    """今の版で詳細のある行を sort_order, id の順に読む。"""
    methods = tenant_table_ref(db, tenant_id, _AUDIT_TABLE)
    rows: list[dict[str, Any]] = []
    for method_type in ("bank", "wise"):
        detail = tenant_table_ref(db, tenant_id, _DETAIL_TABLE[method_type])
        cols = ", ".join(f"d.{key} AS d_{key}" for key in _DETAIL_FIELDS[method_type])
        sql = (
            f"SELECT m.id, m.region, m.method_type, m.display_name, m.sort_order, m.is_active, m.updated_at, {cols} "
            f"FROM {methods} m JOIN {detail} d ON d.payment_method_id = m.id "
            "WHERE m.method_type = :method_type AND m.superseded_by_id IS NULL AND m.deleted_at IS NULL"
        )
        params: dict[str, Any] = {"method_type": method_type}
        if region is not None:
            sql += " AND m.region = :region"
            params["region"] = region
        if method_id is not None:
            sql += " AND m.id = :method_id"
            params["method_id"] = method_id
        result = await db.execute(text(sql), params)
        rows.extend(_row_from_mapping(m) for m in result.mappings().all())
    rows.sort(key=lambda r: (r["sort_order"], r["id"]))
    return rows


async def _raise_stale_or_missing(db: AsyncSession, tenant_id: int, method_id: int) -> None:
    """UPDATE が0行のときの判定（D8）。戻すと会社の文脈が消えるので、戻した直後に設定し直してから読む。"""
    await db.rollback()
    await reset_tenant_context(db, tenant_id)
    methods = tenant_table_ref(db, tenant_id, _AUDIT_TABLE)
    found = (await db.execute(text(f"SELECT id FROM {methods} WHERE id = :id"), {"id": method_id})).first()
    if found is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    raise HTTPException(status_code=409, detail=_STALE)


async def _guard_refused(db: AsyncSession, tenant_id: int) -> HTTPException:
    await db.rollback()
    await reset_tenant_context(db, tenant_id)
    return HTTPException(status_code=409, detail=_STALE)


async def _insert_version(
    db: AsyncSession, tenant_id: int, user_id: int, values: dict[str, Any],
) -> int:
    """一覧の行と詳細の行を足し、新しい id を返す。"""
    methods = tenant_table_ref(db, tenant_id, _AUDIT_TABLE)
    method_type = values["method_type"]
    new_id = (await db.execute(
        text(
            f"INSERT INTO {methods} (tenant_id, region, method_type, display_name, sort_order, is_active, "
            "updated_by_user_id) VALUES (:tenant_id, :region, :method_type, :display_name, :sort_order, "
            ":is_active, :user_id) RETURNING id"
        ),
        {
            "tenant_id": tenant_id, "region": values["region"], "method_type": method_type,
            "display_name": values["display_name"], "sort_order": values["sort_order"],
            "is_active": values["is_active"], "user_id": user_id,
        },
    )).scalar_one()
    detail = tenant_table_ref(db, tenant_id, _DETAIL_TABLE[method_type])
    fields = _DETAIL_FIELDS[method_type]
    params = {key: values[method_type][key] for key in fields}
    params.update({"payment_method_id": new_id, "tenant_id": tenant_id, "method_type": method_type})
    await db.execute(
        text(
            f"INSERT INTO {detail} (payment_method_id, tenant_id, method_type, {', '.join(fields)}) "
            f"VALUES (:payment_method_id, :tenant_id, :method_type, {', '.join(':' + k for k in fields)})"
        ),
        params,
    )
    return new_id


def _validated(body: PaymentMethodBody) -> dict[str, Any]:
    values = normalize_payment_payload(body.model_dump())
    errors = check_payment_payload(values)
    if errors:
        raise HTTPException(status_code=422, detail={"fields": errors})
    return values


@router.get(
    "/admin/invoice-payment-methods",
    response_model=list[PaymentMethodResponse],
    dependencies=[Depends(require_permission("tenant.profile.view"))],
)
async def list_payment_methods(
    region: PaymentRegion | None = None,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
):
    """今の版の振込先を返す（使わないにした行も含む）。"""
    return await _read_current(db, tenant_id, region=region)


@router.post(
    "/admin/invoice-payment-methods",
    response_model=PaymentMethodResponse,
    status_code=201,
    dependencies=[Depends(require_permission("tenant.profile.edit"))],
)
async def create_payment_method(
    data: PaymentMethodBody,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    values = _validated(data)
    try:
        new_id = await _insert_version(db, tenant_id, current_user.id, values)
        after = (await _read_current(db, tenant_id, method_id=new_id))[0]
        await record_audit_log(
            db=db, tenant_id=tenant_id, user_id=current_user.id, action="create",
            table_name=_AUDIT_TABLE, record_id=new_id, old_data=None,
            new_data=audit_payment_values(after),
        )
        await db.commit()
    except DBAPIError as exc:
        if not _is_guard_refusal(exc):
            raise
        raise await _guard_refused(db, tenant_id) from exc
    await reset_tenant_context(db, tenant_id)
    return (await _read_current(db, tenant_id, method_id=new_id))[0]


@router.put(
    "/admin/invoice-payment-methods/{method_id}",
    response_model=PaymentMethodResponse,
    dependencies=[Depends(require_permission("tenant.profile.edit"))],
)
async def update_payment_method(
    method_id: int,
    data: PaymentMethodBody,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """いつも新しい版を足す。種類と地域は変えられない。"""
    methods = tenant_table_ref(db, tenant_id, _AUDIT_TABLE)
    old = (await db.execute(
        text(
            f"SELECT id, region, method_type, superseded_by_id, deleted_at FROM {methods} WHERE id = :id"
        ),
        {"id": method_id},
    )).mappings().first()
    if old is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    if old["superseded_by_id"] is not None or old["deleted_at"] is not None:
        raise HTTPException(status_code=409, detail=_STALE)
    if data.method_type != old["method_type"]:
        raise HTTPException(status_code=422, detail="payment_method.type_immutable")
    if data.region != old["region"]:
        raise HTTPException(status_code=422, detail="payment_method.region_immutable")
    values = _validated(data)

    before_rows = await _read_current(db, tenant_id, method_id=method_id)
    if not before_rows:
        raise HTTPException(status_code=409, detail=_STALE)
    before = before_rows[0]
    try:
        new_id = await _insert_version(db, tenant_id, current_user.id, values)
        result = await db.execute(
            text(
                f"UPDATE {methods} SET superseded_by_id = :new, updated_at = NOW(), "
                "updated_by_user_id = :uid WHERE id = :old AND superseded_by_id IS NULL AND deleted_at IS NULL"
            ),
            {"new": new_id, "uid": current_user.id, "old": method_id},
        )
        if result.rowcount != 1:
            await _raise_stale_or_missing(db, tenant_id, method_id)
        after = (await _read_current(db, tenant_id, method_id=new_id))[0]
        await record_audit_log(
            db=db, tenant_id=tenant_id, user_id=current_user.id, action="update",
            table_name=_AUDIT_TABLE, record_id=new_id,
            old_data=audit_payment_values(before), new_data=audit_payment_values(after),
        )
        await db.commit()
    except DBAPIError as exc:
        if not _is_guard_refusal(exc):
            raise
        raise await _guard_refused(db, tenant_id) from exc
    await reset_tenant_context(db, tenant_id)
    return (await _read_current(db, tenant_id, method_id=new_id))[0]


@router.delete(
    "/admin/invoice-payment-methods/{method_id}",
    status_code=204,
    dependencies=[Depends(require_permission("tenant.profile.edit"))],
)
async def delete_payment_method(
    method_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """deleted_at を入れる（行は残す。発行済みの請求書は変わらない）。"""
    methods = tenant_table_ref(db, tenant_id, _AUDIT_TABLE)
    before_rows = await _read_current(db, tenant_id, method_id=method_id)
    if not before_rows:
        await _raise_stale_or_missing(db, tenant_id, method_id)
    before = before_rows[0]
    try:
        result = await db.execute(
            text(
                f"UPDATE {methods} SET deleted_at = NOW(), updated_at = NOW(), updated_by_user_id = :uid "
                "WHERE id = :id AND superseded_by_id IS NULL AND deleted_at IS NULL"
            ),
            {"uid": current_user.id, "id": method_id},
        )
        if result.rowcount != 1:
            await _raise_stale_or_missing(db, tenant_id, method_id)
        await record_audit_log(
            db=db, tenant_id=tenant_id, user_id=current_user.id, action="delete",
            table_name=_AUDIT_TABLE, record_id=method_id,
            old_data=audit_payment_values(before), new_data=None,
        )
        await db.commit()
    except DBAPIError as exc:
        if not _is_guard_refusal(exc):
            raise
        raise await _guard_refused(db, tenant_id) from exc
    await reset_tenant_context(db, tenant_id)
    return Response(status_code=204)
