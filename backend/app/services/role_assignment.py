"""名簿（スタッフ画面）からの「1人に1つのロールを付ける」処理の一本化（ADR-1008 P4a）。

ロールの正本は user_roles。staff.role_id は読まない・書かない。
この関数は commit しない（呼び出し側のトランザクションで commit し、その後に
invalidate_user_permissions を呼ぶ）。
"""
from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_user_system_keys
from app.auth.system_roles import (
    OWNER_ADMIN_ONLY_KEYS,
    ROLE_PAGE_HIDDEN_KEYS,
    SUPER_ADMIN_ONLY_KEYS,
    is_tenant_admin,
)
from app.models import User
from app.routers.roles import (
    _hidden_role_params,
    _is_super_admin,
    _max_priority_for_user,
    _role_system_key,
    _visible_role_sql,
    _visible_text,
)
from app.services.audit import record_audit_log


async def ensure_target_below_me(
    db: AsyncSession, granter: User, target_user_id: int, my_max: int
) -> None:
    """対象の人の今の最大 priority が自分の最大 priority 以上なら 403。

    super admin は、相手が自分自身でなければ比べない。自分自身の役割は super admin でも変えられない
    （役割を1つも持たない場合も、対象の最大 priority が自分と同じ -1 になるので 403）。
    """
    if _is_super_admin(granter) and target_user_id != granter.id:
        return
    target_max = await _max_priority_for_user(db, target_user_id)
    if target_max >= my_max:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="自分と同格以上のスタッフのロールは変更できません",
        )


async def ensure_roles_grantable(db: AsyncSession, granter: User, rows) -> int:
    """rows（id・priority・system_key を持つ行の並び）を granter が付けてよいかの検査。granter の最大 priority を返す。

    - super admin は何も比べない
    - それ以外は行ごとに次の順で見る
      - super admin だけが付けられるロール（SUPER_ADMIN_ONLY_KEYS） → 403 role_super_admin_only
      - owner/admin だけが付けられるロール（OWNER_ADMIN_ONLY_KEYS）を owner/admin でない人が付けようとした → 403 role_not_assignable
      - 付与するロールの priority が granter の最大 priority 以上 → 403
    """
    my_max = await _max_priority_for_user(db, granter.id)
    if _is_super_admin(granter):
        return my_max
    my_system_keys = await get_user_system_keys(db, granter.id)
    for row in rows:
        if row.system_key in SUPER_ADMIN_ONLY_KEYS:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="role_super_admin_only",
            )
        if row.system_key in OWNER_ADMIN_ONLY_KEYS and not is_tenant_admin(my_system_keys):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="role_not_assignable",
            )
        if row.priority >= my_max:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"自分の最大priority以上のロール（id={row.id}）は付与できません",
            )
    return my_max


async def check_assignable_role(
    db: AsyncSession,
    tenant_id: int,
    granter: User,
    role_id: int,
) -> int:
    """granter が role_id を付与してよいかの検査（assign_single_role の前半と同じ）。granter の最大 priority を返す。

    - role_id が同テナントに存在し、隠すロールでない（super admin 以外）こと → 違えば 400
    - 付けてよいかの決まりは ensure_roles_grantable
    """
    hidden_params = _hidden_role_params(granter)
    found = await db.execute(
        _visible_text(
            "SELECT id, priority, system_key FROM roles WHERE id = :rid AND tenant_id = :tid "
            f"AND {_visible_role_sql()}"
        ),
        {"rid": role_id, "tid": tenant_id, **hidden_params},
    )
    role = found.first()
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="指定の role_id はこのテナントに存在しません",
        )
    return await ensure_roles_grantable(db, granter, [role])


async def check_invitable_role(
    db: AsyncSession,
    tenant_id: int,
    granter: User,
    role_id: int,
) -> int:
    """招待リンクで role_id を使ってよいかの検査。granter の最大 priority を返す。

    check_assignable_role に加え、ロール画面に出さないロール（ROLE_PAGE_HIDDEN_KEYS）は
    super admin でも 403 role_not_invitable。
    """
    my_max = await check_assignable_role(db, tenant_id, granter, role_id)
    if await _role_system_key(db, role_id) in ROLE_PAGE_HIDDEN_KEYS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="role_not_invitable",
        )
    return my_max


async def assign_single_role(
    db: AsyncSession,
    tenant_id: int,
    current_user: User,
    target_user_id: int,
    role_id: int,
) -> None:
    """target_user_id の「見えるロール」をすべて外し、role_id の1つだけにする。

    - role_id が同テナントに存在し、隠すロールでない（super admin 以外）こと → 違えば 400
    - 付けてよいかの決まりは ensure_roles_grantable（オーナーとシステム管理者は super admin だけ）
    - 対象の人の順位の決まりは ensure_target_below_me
    - 隠すロール（super admin 向け）は super admin 以外の操作では外さない
    """
    hidden_params = _hidden_role_params(current_user)
    my_max = await check_assignable_role(db, tenant_id, current_user, role_id)
    await ensure_target_below_me(db, current_user, target_user_id, my_max)

    await db.execute(
        _visible_text(
            "DELETE FROM user_roles WHERE user_id = :uid AND role_id IN ("
            f"SELECT id FROM roles WHERE {_visible_role_sql()})"
        ),
        {"uid": target_user_id, **hidden_params},
    )
    await db.execute(
        text(
            "INSERT INTO user_roles (user_id, role_id, assigned_by) "
            "VALUES (:uid, :rid, :by)"
        ),
        {"uid": target_user_id, "rid": role_id, "by": current_user.id},
    )
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="assign_roles", table_name="user_roles", record_id=target_user_id,
        new_data={"role_ids": [role_id]},
    )
