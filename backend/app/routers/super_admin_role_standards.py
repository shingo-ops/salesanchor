"""ADR-1104: 全社共通のロールの標準の権限を、運営が直す受け口。

全部 require_super_admin。書く時の順は super_admin_translation_terms の _write と同じ
（運営の印を付けて書く → 印を外す → 自分の会社へ戻す → 監査記録 → commit。失敗したら rollback）。
返事に会社の番号や名前は入れない（数だけ）。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    require_super_admin,
    reset_operator_context,
    reset_tenant_context,
)
from app.auth.system_roles import ALL_ROLE_KEYS, ROLE_PAGE_HIDDEN_KEYS
from app.cache import invalidate_all_permissions
from app.database import get_db
from app.models import User
from app.routers.super_admin_translation_terms import operator_context
from app.schemas.role import RoleStandardPermissionAssign, RoleStandardResponse
from app.services import role_store
from app.services.audit import record_audit_log

router = APIRouter(prefix="/super-admin/role-standards", tags=["super-admin"])


async def _standard_roles(db: AsyncSession) -> list[dict]:
    return await role_store.list_standard_roles(db, sorted(ROLE_PAGE_HIDDEN_KEYS))


async def _with_counts(db: AsyncSession, own_tenant_id: int, roles: list[dict]) -> list[RoleStandardResponse]:
    counts = await role_store.standard_tenant_counts(db, own_tenant_id, [r["id"] for r in roles])
    return [
        RoleStandardResponse(
            **role,
            effective_tenant_count=counts[role["id"]][0],
            customized_tenant_count=counts[role["id"]][1],
        )
        for role in roles
    ]


def _find(roles: list[dict], role_id: int) -> dict:
    for role in roles:
        if role["id"] == role_id:
            return role
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:role")


async def _check_permission_ids(db: AsyncSession, permission_ids: list[int]) -> None:
    if not permission_ids:
        return
    result = await db.execute(
        text("SELECT id, key FROM public.permissions WHERE id IN :ids").bindparams(
            bindparam("ids", expanding=True)
        ),
        {"ids": permission_ids},
    )
    rows = result.fetchall()
    if set(permission_ids) - {row[0] for row in rows}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="role_standard.unknown_permission")
    if {row[1] for row in rows} & ALL_ROLE_KEYS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="role_page_keys_not_savable"
        )


@router.get("", response_model=list[RoleStandardResponse])
async def list_role_standards(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """標準を直せるロールと、効く会社の数・自社用に変えている会社の数を返す（順位の高い順）。"""
    own_tenant_id = int(current_user.tenant_id)
    return await _with_counts(db, own_tenant_id, await _standard_roles(db))


@router.put("/{role_id}/permissions", response_model=RoleStandardResponse)
async def set_role_standard_permissions(
    role_id: int,
    data: RoleStandardPermissionAssign,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """全社共通の標準の権限を置き換える。会社が自社用に変えた分は変えない。"""
    user_id, own_tenant_id = current_user.id, int(current_user.tenant_id)
    permission_ids = sorted(set(data.permission_ids))

    async with operator_context(db):
        _find(await _standard_roles(db), role_id)
        await _check_permission_ids(db, permission_ids)
        before = sorted(await role_store.standard_permission_ids_and_keys(db, role_id))
        changed = await role_store.replace_standard_permissions(db, role_id, permission_ids)
        # 監査の記録は運営者の会社の表に書くので、運営の文脈を外して会社の番号を張る
        await reset_operator_context(db)
        await reset_tenant_context(db, own_tenant_id)
        if changed:
            await record_audit_log(
                db=db, tenant_id=own_tenant_id, user_id=user_id,
                action="update_role_standard", table_name="role_permissions", record_id=role_id,
                old_data={"permission_ids": before},
                new_data={"permission_ids": permission_ids},
            )
        await db.commit()

    await reset_tenant_context(db, own_tenant_id)  # ADR-072 Phase 2
    if changed:
        await invalidate_all_permissions()

    role = _find(await _standard_roles(db), role_id)
    return (await _with_counts(db, own_tenant_id, [role]))[0]
