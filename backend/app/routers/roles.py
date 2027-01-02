from __future__ import annotations

"""
ロール・権限管理API（Discord式カスタムロール）。

主なルール:
  - 1ユーザー＝複数ロール、権限は和集合
  - priority（優先順位）で管理権限を階層化: 自分の最大priorityより低いロールのみ管理可能
  - is_system=True のロール（オーナー/メンバー）は編集/削除不可
  - 権限割り当ての変更後はテナント内の全ユーザー権限キャッシュをパージ

変更履歴:
  2026-04-16: 初版作成（Phase 1）
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import bindparam, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    get_user_system_keys,
    load_user_permissions,
    require_permission,
    reset_tenant_context,
)
from app.auth.system_roles import (
    ALL_ROLE_KEYS,
    ROLE_EDITOR_KEYS,
    ROLE_PAGE_HIDDEN_KEYS,
    SUPER_ADMIN_ONLY_KEYS,
    TENANT_HIDDEN_SYSTEM_KEYS,
    is_tenant_admin,
    is_tenant_owner,
)
from app.cache import invalidate_tenant_permissions, invalidate_user_permissions
from app.database import get_db
from app.models import User
from app.schemas.role import (
    PermissionResponse,
    RoleCreate,
    RolePermissionAssign,
    RoleResponse,
    RoleUpdate,
    UserRoleAssign,
    UserRoleResponse,
)
from app.services import discord_own_staff_sync as own_staff_sync
from app.services import role_store
from app.services.audit import record_audit_log

router = APIRouter()

_UPDATABLE_COLUMNS = {"name", "color", "priority", "description"}


def _is_super_admin(user: User) -> bool:
    return bool(getattr(user, "is_super_admin", False))


def _visible_role_sql(column: str = "system_key") -> str:
    """super admin 以外には見せないロール（system_key で見分ける）を除く SQL 条件。

    使う側は _hidden_role_params() の値を渡し、_visible_text() で text を作る。
    """
    return f"(:show_hidden OR {column} IS NULL OR {column} NOT IN :hidden_keys)"


def _hidden_role_params(user: User) -> dict:
    return {
        "show_hidden": _is_super_admin(user),
        "hidden_keys": sorted(TENANT_HIDDEN_SYSTEM_KEYS),
    }


def _visible_text(sql: str):
    return text(sql).bindparams(bindparam("hidden_keys", expanding=True))


def _keys_not_grantable(requested: set[str], current: set[str], mine: set[str]) -> set[str]:
    """新しく足す権限のうち、自分が持たないもの。外す・残すは確かめない（ADR-147 追補 2026-11-09）。"""
    return (requested - current) - mine


async def _get_role(db: AsyncSession, tenant_id: int, role_id: int, current_user: User) -> dict | None:
    """使えるロールを1件取る。super admin 以外には隠すロールを「無い」ものとして扱う。"""
    role = await role_store.get_role(db, tenant_id, role_id)
    if not role:
        return None
    is_hidden = role.pop("system_key") in TENANT_HIDDEN_SYSTEM_KEYS
    if is_hidden and not _is_super_admin(current_user):
        return None
    return role


async def _role_system_key(db: AsyncSession, tenant_id: int, role_id: int) -> str | None:
    """使えるロールの system_key を1件取る（無ければ None）。"""
    role = await role_store.get_role(db, tenant_id, role_id)
    return role["system_key"] if role else None


async def _max_priority_for_user(db: AsyncSession, tenant_id: int, user_id: int) -> int:
    """
    該当ユーザーが保持しているロールの最大 priority を返す。
    ロール未割当ユーザーは -1（何も管理できない）。users.role は見ない（正本は user_roles）。
    """
    return await role_store.user_max_priority(db, tenant_id, user_id)


def _reject_shared_role(role: dict) -> None:
    """全社共通のロール（会社の番号が空）の名前・色・順位・説明は変えられない・消せない。"""
    if role["tenant_id"] is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="shared_role_not_editable")


def _reject_ungrantable(requested: set[str], current: set[str], mine: set[str]) -> None:
    """新しく足す権限に自分が持たないものがあれば 403。"""
    not_granted = _keys_not_grantable(requested, current, mine)
    if not_granted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"自分が持たない権限は付与できません: {sorted(not_granted)}",
        )


async def _role_for_permission_edit(
    db: AsyncSession, tenant_id: int, role_id: int, current_user: User
) -> dict:
    """権限を直せるロールを返す。直せなければ断る（権限の保存と標準に戻すで同じ決まり）。"""
    role = await _get_role(db, tenant_id, role_id, current_user)
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:role")
    # ロール画面の編集の決まり（ADR-147 追補 2026-11-09）。priority の比べ方ではなく system_key で決める
    my_system_keys = await get_user_system_keys(db, tenant_id, current_user.id)
    if not (my_system_keys & ROLE_EDITOR_KEYS):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="role_permissions_edit_forbidden")
    if await _role_system_key(db, tenant_id, role_id) in ROLE_PAGE_HIDDEN_KEYS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="role_permissions_not_editable_here",
        )
    return role


def _same_name_conflict() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="同じ名前のロールが既に存在します",
    )


# =========================================================================
# パーミッションマスター
# =========================================================================

@router.get("/permissions", response_model=list[PermissionResponse])
async def list_permissions(
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """全パーミッションマスタを取得する（認証済みユーザー全員がアクセス可能）"""
    result = await db.execute(
        text("SELECT id, key, resource, action, description, category FROM public.permissions ORDER BY category, key")
    )
    rows = result.mappings().all()
    return [PermissionResponse(**row) for row in rows]


# =========================================================================
# 自分の権限取得（フロントUIのゲーティング用）
# =========================================================================

@router.get("/me/permissions")
async def get_my_permissions(
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """現在のユーザーの有効権限キー集合を返す（フロントUIのメニュー制御に使用）

    spec.md v1.1 F2 (Sprint 2):
      is_super_admin フラグも返す（フロント側で /super-admin/masters への
      導線を出すかどうかの判定に使用）。
    """
    keys = await load_user_permissions(db, tenant_id, current_user.id)
    system_keys = await get_user_system_keys(db, tenant_id, current_user.id)

    # テナント単位フィーチャーフラグ: enabled=true の feature_key を配列で返す
    features_result = await db.execute(
        text(
            "SELECT feature_key FROM public.tenant_features "
            "WHERE tenant_id = :tid AND enabled = true "
            "ORDER BY feature_key"
        ),
        {"tid": tenant_id},
    )
    enabled_features = [row[0] for row in features_result.fetchall()]

    return {
        "permissions": sorted(keys),
        "user_id": current_user.id,
        # owner / admin のシステムロールを持つか（user_roles が正本。users.role は使わない）
        "is_tenant_admin": is_tenant_admin(system_keys),
        # オーナー（system_key=owner）だけか。ログインの許可待ちの鈴を出すかに使う（ADR-1063）
        "is_tenant_owner": is_tenant_owner(system_keys),
        "is_super_admin": bool(getattr(current_user, "is_super_admin", False)),
        # Sprint 9 / F9 v1.2: 中央 admin が自テナントの Phase 状態を取得するために必要
        "tenant_id": tenant_id,
        # テナント単位フィーチャーフラグ（フロント FeatureGate で使用）
        "enabled_features": enabled_features,
    }


# =========================================================================
# ロール管理
# =========================================================================

@router.get(
    "/roles",
    response_model=list[RoleResponse],
    dependencies=[Depends(require_permission("roles.view"))],
)
async def list_roles(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=50, ge=1, le=200),
    scope: Literal["role_page"] | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """ロール一覧を取得する（priority降順）。scope=role_page はロール画面用で、画面に出さないロールを super admin でも除く"""
    offset = (page - 1) * per_page
    if scope == "role_page":
        result = await db.execute(
            text(f"""
                SELECT {role_store.ROLE_COLUMNS}, {role_store.ROLE_FLAG_COLUMNS}
                FROM public.roles r
                WHERE {role_store.grantable_role_sql('r')}
                  AND (r.system_key IS NULL OR r.system_key NOT IN :page_hidden_keys)
                ORDER BY r.priority DESC, r.name
                LIMIT :limit OFFSET :offset
            """).bindparams(bindparam("page_hidden_keys", expanding=True)),
            {
                "tid": tenant_id, "limit": per_page, "offset": offset,
                "page_hidden_keys": sorted(ROLE_PAGE_HIDDEN_KEYS),
            },
        )
        return [RoleResponse(**row) for row in result.mappings().all()]
    # この一覧は役割を選ぶためのものなので、super admin 以外には付けられないロールも出さない
    list_hidden_keys = sorted(TENANT_HIDDEN_SYSTEM_KEYS | SUPER_ADMIN_ONLY_KEYS)
    result = await db.execute(
        _visible_text(f"""
            SELECT {role_store.ROLE_COLUMNS}, {role_store.ROLE_FLAG_COLUMNS}
            FROM public.roles r
            WHERE {role_store.grantable_role_sql('r')} AND {_visible_role_sql('r.system_key')}
            ORDER BY r.priority DESC, r.name
            LIMIT :limit OFFSET :offset
        """),
        {
            "tid": tenant_id, "limit": per_page, "offset": offset,
            **_hidden_role_params(current_user), "hidden_keys": list_hidden_keys,
        },
    )
    rows = result.mappings().all()
    return [RoleResponse(**row) for row in rows]


@router.post(
    "/roles",
    response_model=RoleResponse,
    status_code=201,
    dependencies=[Depends(require_permission("roles.create"))],
)
async def create_role(
    data: RoleCreate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """ロールを作成する。自分より高い priority のロールは作成不可。"""
    my_max = await _max_priority_for_user(db, tenant_id, current_user.id)
    if data.priority >= my_max:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="自分の最大priority以上のロールは作成できません",
        )
    if await role_store.shared_role_name_exists(db, data.name):
        raise _same_name_conflict()

    try:
        result = await db.execute(
            text("""
                INSERT INTO public.roles (tenant_id, name, color, priority, is_system, description)
                VALUES (:tenant_id, :name, :color, :priority, FALSE, :description)
                RETURNING id, tenant_id, name, color, priority, is_system, description,
                          created_at, updated_at
            """),
            {
                "tenant_id": tenant_id,
                "name": data.name,
                "color": data.color,
                "priority": data.priority,
                "description": data.description,
            },
        )
        row = result.mappings().first()
    except IntegrityError:
        await db.rollback()
        raise _same_name_conflict()

    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="create", table_name="roles", record_id=row["id"],
        new_data=data.model_dump(exclude_none=True),
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2

    # INSERT RETURNING で取得した row をそのまま返す (commit 後の SELECT を避ける)
    return RoleResponse(**dict(row))


@router.patch(
    "/roles/{role_id}",
    response_model=RoleResponse,
    dependencies=[Depends(require_permission("roles.update"))],
)
async def update_role(
    role_id: int,
    data: RoleUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """ロール情報を更新する（部分更新）。システムロール・全社共通のロールは不可、priority制限あり。"""
    old = await _get_role(db, tenant_id, role_id, current_user)
    if not old:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:role")
    if old["is_system"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="システムロールは編集できません")
    if await _role_system_key(db, tenant_id, role_id) in ROLE_PAGE_HIDDEN_KEYS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="role_not_editable_here")
    _reject_shared_role(old)

    my_max = await _max_priority_for_user(db, tenant_id, current_user.id)
    if old["priority"] >= my_max:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="自分と同等以上のpriorityを持つロールは編集できません",
        )

    update_data = data.model_dump(exclude_unset=True)
    update_data = {k: v for k, v in update_data.items() if k in _UPDATABLE_COLUMNS}
    if not update_data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="no_fields_to_update")

    if "priority" in update_data and update_data["priority"] >= my_max:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="priorityを自分の最大priority以上に設定できません",
        )

    if "name" in update_data and await role_store.shared_role_name_exists(db, update_data["name"]):
        raise _same_name_conflict()

    set_clauses = ", ".join(f"{k} = :{k}" for k in update_data)
    update_data["id"] = role_id

    try:
        result = await db.execute(
            text(f"""
                UPDATE public.roles SET {set_clauses}, updated_at = NOW()
                WHERE id = :id AND tenant_id = :tid
                RETURNING id, tenant_id, name, color, priority, is_system, description,
                          created_at, updated_at
            """),
            {**update_data, "tid": tenant_id},
        )
        row = result.mappings().first()
    except IntegrityError:
        await db.rollback()
        raise _same_name_conflict()

    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="update", table_name="roles", record_id=role_id,
        old_data=old, new_data=update_data,
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2

    # ロール所持者全員の権限キャッシュをパージ
    await invalidate_tenant_permissions(tenant_id)

    # UPDATE RETURNING で取得した row をそのまま返す
    return RoleResponse(**dict(row))


@router.delete(
    "/roles/{role_id}",
    status_code=204,
    dependencies=[Depends(require_permission("roles.delete"))],
)
async def delete_role(
    role_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """ロールを削除する（システムロール・全社共通のロールは不可、priority制限あり）"""
    old = await _get_role(db, tenant_id, role_id, current_user)
    if not old:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:role")
    if old["is_system"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="システムロールは削除できません")
    if await _role_system_key(db, tenant_id, role_id) is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="role_not_deletable")
    _reject_shared_role(old)

    my_max = await _max_priority_for_user(db, tenant_id, current_user.id)
    if old["priority"] >= my_max:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="自分と同等以上のpriorityを持つロールは削除できません",
        )

    # 第2段 2a-2: つないでいた Discord のロールの番号を「消した番号の表」へ移す（点検がその番号のロールを登録した人から外す・設計 S2-3 D2-3）
    await role_store.retire_discord_link(db, tenant_id, role_id)
    await db.execute(
        text("DELETE FROM public.roles WHERE id = :id AND tenant_id = :tid"),
        {"id": role_id, "tid": tenant_id},
    )
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="delete", table_name="roles", record_id=role_id,
        old_data=old,
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2

    await invalidate_tenant_permissions(tenant_id)
    own_staff_sync.schedule_own_staff_sync(tenant_id)  # 第2段 2b


# =========================================================================
# ロール権限の割り当て
# =========================================================================

@router.get(
    "/roles/{role_id}/permissions",
    response_model=list[PermissionResponse],
    dependencies=[Depends(require_permission("roles.view"))],
)
async def get_role_permissions(
    role_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """ロールに割り当てられている権限一覧を取得する"""
    role = await _get_role(db, tenant_id, role_id, current_user)
    if not role or await _role_system_key(db, tenant_id, role_id) in ROLE_PAGE_HIDDEN_KEYS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:role")

    rows = await role_store.role_permission_rows(db, tenant_id, role_id)
    return [PermissionResponse(**row) for row in rows]


@router.put(
    "/roles/{role_id}/permissions",
    dependencies=[Depends(require_permission("roles.update"))],
)
async def set_role_permissions(
    role_id: int,
    data: RolePermissionAssign,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """ロールに割り当てる権限を一括更新する（既存の割り当てを置き換える）"""
    await _role_for_permission_edit(db, tenant_id, role_id, current_user)

    # 権限IDの妥当性確認 + 権限キー取得（エスカレーションチェック用）
    if data.permission_ids:
        check_result = await db.execute(
            text("SELECT id, key FROM public.permissions WHERE id = ANY(:ids)"),
            {"ids": data.permission_ids},
        )
        rows = check_result.fetchall()
        found_ids = {row.id for row in rows}
        missing = set(data.permission_ids) - found_ids
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"存在しない権限ID: {sorted(missing)}",
            )

        # エスカレーション防止: 自分が持たない権限は他ロールに付与できない
        # 確かめるのは新しく足す分だけ（今あるものを残す・外すのは自由。画面は一覧を全部送るため）
        # （オーナーは全権限所持のため影響なし。下位priorityのユーザーだけに効く）
        requested_keys = {row.key for row in rows}
        if requested_keys & ALL_ROLE_KEYS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="role_page_keys_not_savable",
            )
        my_perms = await load_user_permissions(db, tenant_id, current_user.id)
        current_keys = set((await role_store.role_permission_ids_and_keys(db, tenant_id, role_id)).values())
        _reject_ungrantable(requested_keys, current_keys, my_perms)

    # 自社の分だけを置き換える。共通ロールは初めての時に自社化する。今と差が無ければ何も書かない
    await role_store.replace_role_permissions(db, tenant_id, role_id, data.permission_ids, current_user.id)

    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="set_permissions", table_name="role_permissions", record_id=role_id,
        new_data={"permission_ids": data.permission_ids},
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2

    # ロール所持者全員の権限キャッシュをパージ
    await invalidate_tenant_permissions(tenant_id)

    return {"role_id": role_id, "permission_count": len(data.permission_ids)}


@router.post(
    "/roles/{role_id}/permissions/reset",
    dependencies=[Depends(require_permission("roles.update"))],
)
async def reset_role_permissions(
    role_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """自社用に変えた共通ロールの権限を、全社共通の標準に戻す"""
    role = await _role_for_permission_edit(db, tenant_id, role_id, current_user)
    if role["tenant_id"] is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="role_has_no_standard")

    current = await role_store.role_permission_ids_and_keys(db, tenant_id, role_id)
    if not await role_store.is_customized(db, tenant_id, role_id):
        return {"role_id": role_id, "permission_count": len(current)}

    standard = await role_store.standard_permission_ids_and_keys(db, role_id)
    my_perms = await load_user_permissions(db, tenant_id, current_user.id)
    # ALL_ROLE_KEYS は画面で付ける物ではないため、増える分の比べ方から外す
    _reject_ungrantable(set(standard.values()) - ALL_ROLE_KEYS, set(current.values()), my_perms)

    await role_store.reset_to_standard(db, tenant_id, role_id)
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="reset_permissions", table_name="role_permissions", record_id=role_id,
        old_data={"permission_ids": sorted(current)},
        new_data={"permission_ids": sorted(standard)},
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2

    await invalidate_tenant_permissions(tenant_id)

    return {"role_id": role_id, "permission_count": len(standard)}


# =========================================================================
# ユーザー×ロールの割り当て
# =========================================================================

@router.get(
    "/users/{user_id}/roles",
    response_model=list[UserRoleResponse],
    dependencies=[Depends(require_permission("roles.view"))],
)
async def get_user_roles(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """指定ユーザーに付与されているロール一覧を取得する"""
    # 対象ユーザーが同テナントに属するか確認（IDOR対策）
    user_check = await db.execute(
        text("SELECT id FROM public.users WHERE id = :uid AND tenant_id = :tid"),
        {"uid": user_id, "tid": tenant_id},
    )
    if not user_check.first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:user")

    result = await db.execute(
        _visible_text(f"""
            SELECT ur.role_id, r.name AS role_name, r.color, r.priority, ur.assigned_at
            FROM public.user_roles ur
            JOIN public.roles r ON r.id = ur.role_id AND (r.tenant_id IS NULL OR r.tenant_id = ur.tenant_id)
            WHERE ur.tenant_id = :tid AND ur.user_id = :uid AND {_visible_role_sql("r.system_key")}
            ORDER BY r.priority DESC
        """),
        {"tid": tenant_id, "uid": user_id, **_hidden_role_params(current_user)},
    )
    rows = result.mappings().all()
    return [UserRoleResponse(**row) for row in rows]


@router.put(
    "/users/{user_id}/roles",
    dependencies=[Depends(require_permission("roles.assign"))],
)
async def set_user_roles(
    user_id: int,
    data: UserRoleAssign,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """ユーザーに付与するロールを一括更新する（自分の最大priorityより高いロールは付与不可）"""
    # 対象ユーザーが同テナントに属するか確認
    user_check = await db.execute(
        text("SELECT id FROM public.users WHERE id = :uid AND tenant_id = :tid"),
        {"uid": user_id, "tid": tenant_id},
    )
    if not user_check.first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="指定されたユーザーが存在しません")

    # 指定ロールの妥当性確認＋priority制限
    hidden_params = _hidden_role_params(current_user)
    # 隠すロールは super admin 以外には「存在しない」扱い（下の missing で 400）
    role_rows = await role_store.find_grantable_roles(db, tenant_id, data.role_ids, **hidden_params)
    found_ids = {row.id for row in role_rows}
    missing = set(data.role_ids) - found_ids
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"存在しないロールID: {sorted(missing)}",
        )
    # 循環 import を避けるため関数内で import（role_assignment は本モジュールを import する）
    from app.services.role_assignment import ensure_roles_grantable, ensure_target_below_me
    my_max = await ensure_roles_grantable(db, tenant_id, current_user, role_rows)
    await ensure_target_below_me(db, tenant_id, current_user, user_id, my_max)

    # 既存割り当てを消してから挿入。super admin 以外の操作では、既に持つ隠すロールは外さない
    await role_store.remove_visible_user_roles(db, tenant_id, user_id, **hidden_params)
    for rid in data.role_ids:
        await role_store.add_user_role(db, tenant_id, user_id, rid, current_user.id)

    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="assign_roles", table_name="user_roles", record_id=user_id,
        new_data={"role_ids": data.role_ids},
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2

    # 対象ユーザーの権限キャッシュをパージ
    await invalidate_user_permissions(tenant_id, user_id)
    own_staff_sync.schedule_own_staff_sync(tenant_id)  # 第2段 2b

    return {"user_id": user_id, "role_count": len(data.role_ids)}
