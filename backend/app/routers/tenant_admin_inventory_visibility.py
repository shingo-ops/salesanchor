"""
テナント admin 用 inventory.visibility.* 権限マトリクス管理ルーター。

spec.md v1.1 F2 (Sprint 2) / AC2.8 / AC7.9:
  - require_permission("tenant.inventory_visibility.edit") で保護
  - 自テナント内のロールに対し inventory.visibility.{full,staff,viewer} を ON/OFF
  - search_path 切替により他テナントの role_permissions には書込不可

API:
  GET    /api/v1/admin/inventory-visibility/matrix
         自テナントのロール × visibility 権限マトリクスを返す
  PUT    /api/v1/admin/inventory-visibility/roles/{role_id}
         指定ロールの visibility キー集合を上書き
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_permission,
    reset_tenant_context,
)
from app.cache import invalidate_tenant_permissions
from app.database import get_db
from app.models import User
from app.schemas.central_masters import (
    RoleVisibilityAssign,
    RoleVisibilityMatrixResponse,
    RoleVisibilityPermission,
)
from app.services import role_store
from app.services.audit import record_audit_log

router = APIRouter()

_VISIBILITY_KEYS = (
    "inventory.visibility.full",
    "inventory.visibility.staff",
    "inventory.visibility.viewer",
)


@router.get(
    "/admin/inventory-visibility/matrix",
    response_model=RoleVisibilityMatrixResponse,
    dependencies=[Depends(require_permission("tenant.inventory_visibility.edit"))],
)
async def get_matrix(
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
):
    """自テナントのロール × inventory.visibility.* 権限マトリクスを返す。

    AC2.8 前提: マスク表示の挙動は F7 (Sprint 7) で実装されるが、本 API は
    その権限切替 UI のためのデータソース。
    """
    # 自社で付けられるロール（共通と自社）と、そのロールの今の権限を見る
    result = await db.execute(
        text(f"""
            SELECT
                r.id AS role_id,
                r.name AS role_name,
                p.key AS permission_key,
                CASE WHEN rp.role_id IS NULL THEN FALSE ELSE TRUE END AS is_granted
            FROM public.roles r
            CROSS JOIN public.permissions p
            LEFT JOIN public.role_permissions rp
                   ON {role_store.effective_permission_join_sql('r', ':tid')} AND rp.permission_id = p.id
            WHERE p.key = ANY(:keys) AND {role_store.grantable_role_sql('r')}
            ORDER BY r.priority DESC, r.name, p.key
        """),
        {"keys": list(_VISIBILITY_KEYS), "tid": tenant_id},
    )
    rows = [
        RoleVisibilityPermission(
            role_id=row["role_id"],
            role_name=row["role_name"],
            permission_key=row["permission_key"],
            is_granted=bool(row["is_granted"]),
        )
        for row in result.mappings().all()
    ]
    return RoleVisibilityMatrixResponse(
        visibility_keys=list(_VISIBILITY_KEYS),
        rows=rows,
    )


@router.put(
    "/admin/inventory-visibility/roles/{role_id}",
    dependencies=[Depends(require_permission("tenant.inventory_visibility.edit"))],
)
async def set_role_visibility(
    role_id: int,
    data: RoleVisibilityAssign,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """
    指定ロールに割り当てる visibility_keys を上書きする（差分計算）。

    テナント分離:
      書くのは自社の行だけ（共通ロールは初めての時に自社化してから直す）。
      role_id が他テナントのロール・この会社で使えないロールの場合は 404。
    """
    if data.role_id != role_id:
        raise HTTPException(
            status_code=400,
            detail="URL の role_id と body の role_id が一致しません",
        )
    # role が自テナントに存在するかチェック（テナント分離保証、IDOR 防止）
    role = await role_store.get_role(db, tenant_id, role_id)
    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定ロールが自テナント内に見つかりません",
        )

    # Sprint 2 Reviewer Minor F2 (PR #510) fix:
    #   is_system=TRUE のロール（owner / system / member 等）の visibility 編集を禁止。
    #   テナント admin が誤って owner ロールから inventory.visibility.full を外すと、
    #   オーナー自身が在庫マスクされた状態になる事故を防ぐ。
    #   既存の roles.update / roles.delete (backend/app/routers/roles.py) と同じ
    #   ガード方針で揃える。
    if role["is_system"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="システムロールの visibility は編集できません",
        )

    # 受け取った keys が有効な visibility キーかチェック
    invalid_keys = set(data.visibility_keys) - set(_VISIBILITY_KEYS)
    if invalid_keys:
        raise HTTPException(
            status_code=400,
            detail=f"無効な visibility キー: {sorted(invalid_keys)}",
        )

    # visibility 系 permission の id を取得
    perms = await db.execute(
        text("SELECT id, key FROM public.permissions WHERE key = ANY(:keys)"),
        {"keys": list(_VISIBILITY_KEYS)},
    )
    key_to_id = {row["key"]: row["id"] for row in perms.mappings().all()}
    target_ids = [key_to_id[k] for k in data.visibility_keys if k in key_to_id]

    # 変更前の visibility キーを取得
    current = await role_store.role_permission_ids_and_keys(db, tenant_id, role_id)
    old_keys = sorted(key for key in current.values() if key in _VISIBILITY_KEYS)

    # visibility の3つの鍵だけを自社の行で置き換える（ほかの権限は残る。差が無ければ何も書かない）
    await role_store.replace_role_permissions_within(
        db, tenant_id, role_id, list(key_to_id.values()), target_ids, current_user.id
    )

    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="update", table_name="role_permissions",
        record_id=role_id,
        old_data={"visibility_keys": old_keys},
        new_data={"visibility_keys": list(data.visibility_keys)},
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5
    # ロール所持者全員の権限キャッシュをパージ
    await invalidate_tenant_permissions(tenant_id)
    return {
        "role_id": role_id,
        "applied_keys": list(data.visibility_keys),
    }
