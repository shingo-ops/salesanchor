"""全社1か所の表（public.roles ほか）を読み書きする SQL の置き場（ADR-1104）。

- 表の守り（RLS）に頼らず、SQL にも会社の番号の条件を必ず書く。表の名前には必ず public. を付ける。
- routers を読み込まない（循環を避ける）。commit と権限の控えの消去は呼ぶ側がする。
- 権限の決まり方: 会社だけのロール、または自社用に変えた印のある共通ロールは自社の行、
  印の無い共通ロールは標準の行（tenant_id が空）。
"""
from __future__ import annotations

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

# 呼ぶ側の SQL に埋め込む条件で使う会社の番号の引数は :tid


def usable_role_sql(alias: str = "r") -> str:
    """この会社で使えるロール（共通か自社。使える会社が限られていれば自社が入っている）。引数は :tid。"""
    return (
        f"(({alias}.tenant_id IS NULL OR {alias}.tenant_id = :tid) "
        "AND (NOT EXISTS (SELECT 1 FROM public.role_allowed_tenants a "
        f"WHERE a.role_id = {alias}.id) "
        "OR EXISTS (SELECT 1 FROM public.role_allowed_tenants a "
        f"WHERE a.role_id = {alias}.id AND a.tenant_id = :tid)))"
    )


def grantable_role_sql(alias: str = "r") -> str:
    """一覧に出し、人に付けられるロール（使えるロールのうち使っているもの）。引数は :tid。"""
    return f"({usable_role_sql(alias)} AND {alias}.is_active)"


def _row_tenant_sql(role_alias: str, tenant_expr: str) -> str:
    """role_permissions のどの行を使うか（会社の番号、または標準を表す NULL）。"""
    return (
        f"(CASE WHEN {role_alias}.tenant_id IS NOT NULL "
        "OR EXISTS (SELECT 1 FROM public.role_permission_customizations c "
        f"WHERE c.tenant_id = {tenant_expr} AND c.role_id = {role_alias}.id) "
        f"THEN {tenant_expr} END)"
    )


def effective_permission_join_sql(role_alias: str = "r", tenant_expr: str = "ur.tenant_id") -> str:
    """ロール r の今の権限の行 rp に付ける条件（JOIN の ON に書く）。"""
    return (
        f"rp.role_id = {role_alias}.id AND rp.tenant_id IS NOT DISTINCT FROM "
        f"{_row_tenant_sql(role_alias, tenant_expr)}"
    )


def _own_or_shared_join_sql(role_alias: str, assign_alias: str) -> str:
    """割当（user_roles・role_discord_links）に、その会社の見えるロールをつなぐ条件。"""
    return (
        f"{role_alias}.id = {assign_alias}.role_id "
        f"AND ({role_alias}.tenant_id IS NULL OR {role_alias}.tenant_id = {assign_alias}.tenant_id)"
    )


# ─────────────────────────── 人の権限・順位 ───────────────────────────

_USER_PERMISSION_KEYS_SQL = (
    "SELECT DISTINCT p.key FROM public.user_roles ur "
    f"JOIN public.roles r ON {_own_or_shared_join_sql('r', 'ur')} "
    f"JOIN public.role_permissions rp ON {effective_permission_join_sql()} "
    "JOIN public.permissions p ON p.id = rp.permission_id "
    "WHERE ur.tenant_id = :tid AND ur.user_id = :uid"
)


async def user_permission_keys(db: AsyncSession, tenant_id: int, user_id: int) -> set[str]:
    """人が持つ全ロールの今の権限の鍵の和集合（保存された分だけ。計算で足す分は含まない）。"""
    result = await db.execute(text(_USER_PERMISSION_KEYS_SQL), {"tid": tenant_id, "uid": user_id})
    return {row[0] for row in result.fetchall()}


async def user_system_keys(db: AsyncSession, tenant_id: int, user_id: int) -> set[str]:
    """人が持つロールの system_key の組。"""
    result = await db.execute(
        text(
            "SELECT DISTINCT r.system_key FROM public.user_roles ur "
            f"JOIN public.roles r ON {_own_or_shared_join_sql('r', 'ur')} "
            "WHERE ur.tenant_id = :tid AND ur.user_id = :uid AND r.system_key IS NOT NULL"
        ),
        {"tid": tenant_id, "uid": user_id},
    )
    return {row[0] for row in result.fetchall()}


async def user_max_priority(db: AsyncSession, tenant_id: int, user_id: int) -> int:
    """人が持つロールの最大の順位。ロールが無ければ -1。"""
    result = await db.execute(
        text(
            "SELECT COALESCE(MAX(r.priority), -1) FROM public.user_roles ur "
            f"JOIN public.roles r ON {_own_or_shared_join_sql('r', 'ur')} "
            "WHERE ur.tenant_id = :tid AND ur.user_id = :uid"
        ),
        {"tid": tenant_id, "uid": user_id},
    )
    row = result.first()
    return int(row[0]) if row and row[0] is not None else -1


async def user_ids_with_system_key(db: AsyncSession, tenant_id: int, system_key: str) -> set[int]:
    """その system_key のロールを持つ人の番号。"""
    result = await db.execute(
        text(
            "SELECT DISTINCT ur.user_id FROM public.user_roles ur "
            f"JOIN public.roles r ON {_own_or_shared_join_sql('r', 'ur')} "
            "WHERE ur.tenant_id = :tid AND r.system_key = :key"
        ),
        {"tid": tenant_id, "key": system_key},
    )
    return {int(row[0]) for row in result.fetchall()}


# ─────────────────────────── ロール ───────────────────────────

ROLE_COLUMNS = (
    "r.id, r.tenant_id, r.name, r.color, r.priority, r.is_system, r.description, "
    "r.system_key, r.created_at, r.updated_at"
)

# 一覧に足す2つの欄（共通ロールか・この会社が自社用に変えているか）。引数は :tid
ROLE_FLAG_COLUMNS = (
    "(r.tenant_id IS NULL) AS is_shared, "
    "EXISTS (SELECT 1 FROM public.role_permission_customizations c "
    "WHERE c.tenant_id = :tid AND c.role_id = r.id) AS is_customized"
)


async def get_role(db: AsyncSession, tenant_id: int, role_id: int) -> dict | None:
    """使えるロールを1件取る（他社のロール・使えない会社のロールは None）。"""
    result = await db.execute(
        text(f"SELECT {ROLE_COLUMNS} FROM public.roles r WHERE r.id = :id AND {usable_role_sql('r')}"),
        {"id": role_id, "tid": tenant_id},
    )
    row = result.mappings().first()
    return dict(row) if row else None


async def shared_role_name_exists(db: AsyncSession, name: str) -> bool:
    """全社共通のロールに同じ名前があるか。"""
    result = await db.execute(
        text("SELECT 1 FROM public.roles WHERE tenant_id IS NULL AND name = :name"), {"name": name}
    )
    return result.first() is not None


async def shared_role_id_by_code(db: AsyncSession, code: str) -> int | None:
    """記号（owner・cs など）から共通ロールの番号を引く。"""
    result = await db.execute(
        text("SELECT id FROM public.roles WHERE tenant_id IS NULL AND code = :code"), {"code": code}
    )
    row = result.first()
    return int(row[0]) if row else None


async def role_names(db: AsyncSession, tenant_id: int) -> dict[int, str]:
    """共通と自社のロールの番号 → 名前。"""
    result = await db.execute(
        text("SELECT id, name FROM public.roles WHERE tenant_id IS NULL OR tenant_id = :tid"),
        {"tid": tenant_id},
    )
    return {int(row[0]): row[1] for row in result.fetchall()}


async def find_grantable_roles(
    db: AsyncSession,
    tenant_id: int,
    role_ids: list[int],
    *,
    show_hidden: bool,
    hidden_keys: list[str],
) -> list:
    """role_ids のうち付けられるロールの行（id・priority・system_key）。"""
    result = await db.execute(
        text(
            "SELECT r.id, r.priority, r.system_key FROM public.roles r "
            f"WHERE r.id IN :ids AND {grantable_role_sql('r')} "
            "AND (:show_hidden OR r.system_key IS NULL OR r.system_key NOT IN :hidden_keys)"
        ).bindparams(bindparam("ids", expanding=True), bindparam("hidden_keys", expanding=True)),
        {"ids": role_ids, "tid": tenant_id, "show_hidden": show_hidden, "hidden_keys": hidden_keys},
    )
    return list(result.fetchall())


# ─────────────────────────── 人とロールの割当 ───────────────────────────

async def remove_visible_user_roles(
    db: AsyncSession,
    tenant_id: int,
    user_id: int,
    *,
    show_hidden: bool,
    hidden_keys: list[str],
) -> None:
    """自社の割当のうち、操作する人に見えるロールを外す（見えないロールは残す）。"""
    await db.execute(
        text(
            "DELETE FROM public.user_roles WHERE tenant_id = :tid AND user_id = :uid AND role_id IN ("
            "SELECT r.id FROM public.roles r WHERE (r.tenant_id IS NULL OR r.tenant_id = :tid) "
            "AND (:show_hidden OR r.system_key IS NULL OR r.system_key NOT IN :hidden_keys))"
        ).bindparams(bindparam("hidden_keys", expanding=True)),
        {"tid": tenant_id, "uid": user_id, "show_hidden": show_hidden, "hidden_keys": hidden_keys},
    )


async def add_user_role(
    db: AsyncSession,
    tenant_id: int,
    user_id: int,
    role_id: int,
    assigned_by: int | None,
    *,
    skip_existing: bool = False,
) -> None:
    """自社の割当を1件足す。skip_existing なら、同じ割当があれば何もしない。"""
    conflict = " ON CONFLICT (tenant_id, user_id, role_id) DO NOTHING" if skip_existing else ""
    await db.execute(
        text(
            "INSERT INTO public.user_roles (tenant_id, user_id, role_id, assigned_by) "
            f"VALUES (:tid, :uid, :rid, :by){conflict}"
        ),
        {"tid": tenant_id, "uid": user_id, "rid": role_id, "by": assigned_by},
    )


# ─────────────────────────── ロールの権限 ───────────────────────────

def _role_permissions_sql(columns: str, order_by: str = "") -> str:
    return (
        f"SELECT {columns} FROM public.roles r "
        f"JOIN public.role_permissions rp ON {effective_permission_join_sql('r', ':tid')} "
        "JOIN public.permissions p ON p.id = rp.permission_id "
        f"WHERE r.id = :rid AND {usable_role_sql('r')}{order_by}"
    )


async def role_permission_rows(db: AsyncSession, tenant_id: int, role_id: int) -> list[dict]:
    """1つのロールの今の権限（権限の一覧の列。分類・鍵の順）。"""
    result = await db.execute(
        text(
            _role_permissions_sql(
                "p.id, p.key, p.resource, p.action, p.description, p.category",
                " ORDER BY p.category, p.key",
            )
        ),
        {"tid": tenant_id, "rid": role_id},
    )
    return [dict(row) for row in result.mappings().all()]


async def role_permission_ids_and_keys(db: AsyncSession, tenant_id: int, role_id: int) -> dict[int, str]:
    """1つのロールの今の権限の 番号 → 鍵。"""
    result = await db.execute(
        text(_role_permissions_sql("p.id, p.key")), {"tid": tenant_id, "rid": role_id}
    )
    return {int(row[0]): row[1] for row in result.fetchall()}


async def _is_company_role(db: AsyncSession, tenant_id: int, role_id: int) -> bool:
    result = await db.execute(
        text("SELECT 1 FROM public.roles WHERE id = :rid AND tenant_id = :tid"),
        {"rid": role_id, "tid": tenant_id},
    )
    return result.first() is not None


async def ensure_customized(
    db: AsyncSession, tenant_id: int, role_id: int, updated_by: int | None
) -> None:
    """共通ロールを初めて自社化する: 印を足せた時だけ、標準の行を自社の行へ写す。

    会社だけのロールでは何もしない。
    """
    if await _is_company_role(db, tenant_id, role_id):
        return
    marked = await db.execute(
        text(
            "INSERT INTO public.role_permission_customizations (tenant_id, role_id, updated_by) "
            "VALUES (:tid, :rid, :by) ON CONFLICT DO NOTHING"
        ),
        {"tid": tenant_id, "rid": role_id, "by": updated_by},
    )
    if not marked.rowcount:
        return
    await db.execute(
        text(
            "INSERT INTO public.role_permissions (role_id, tenant_id, permission_id) "
            "SELECT role_id, CAST(:tid AS INTEGER), permission_id FROM public.role_permissions "
            "WHERE role_id = :rid AND tenant_id IS NULL"
        ),
        {"tid": tenant_id, "rid": role_id},
    )


async def _add_role_permissions(
    db: AsyncSession, tenant_id: int, role_id: int, permission_ids: list[int]
) -> None:
    for permission_id in permission_ids:
        await db.execute(
            text(
                "INSERT INTO public.role_permissions (role_id, tenant_id, permission_id) "
                "VALUES (:rid, :tid, :pid)"
            ),
            {"rid": role_id, "tid": tenant_id, "pid": permission_id},
        )


async def replace_role_permissions(
    db: AsyncSession,
    tenant_id: int,
    role_id: int,
    permission_ids: list[int],
    updated_by: int | None,
) -> bool:
    """ロールの自社の権限を置き換える。今と差が0なら何も書かず False。"""
    current = await role_permission_ids_and_keys(db, tenant_id, role_id)
    if set(current) == set(permission_ids):
        return False
    await ensure_customized(db, tenant_id, role_id, updated_by)
    await db.execute(
        text("DELETE FROM public.role_permissions WHERE role_id = :rid AND tenant_id = :tid"),
        {"rid": role_id, "tid": tenant_id},
    )
    await _add_role_permissions(db, tenant_id, role_id, permission_ids)
    return True


async def replace_role_permissions_within(
    db: AsyncSession,
    tenant_id: int,
    role_id: int,
    scope_ids: list[int],
    permission_ids: list[int],
    updated_by: int | None,
) -> bool:
    """scope_ids の権限だけを permission_ids に置き換える（ほかの権限は残す）。差が0なら何も書かず False。"""
    current = await role_permission_ids_and_keys(db, tenant_id, role_id)
    if set(current) & set(scope_ids) == set(permission_ids):
        return False
    await ensure_customized(db, tenant_id, role_id, updated_by)
    await db.execute(
        text(
            "DELETE FROM public.role_permissions "
            "WHERE role_id = :rid AND tenant_id = :tid AND permission_id IN :scope"
        ).bindparams(bindparam("scope", expanding=True)),
        {"rid": role_id, "tid": tenant_id, "scope": scope_ids},
    )
    await _add_role_permissions(db, tenant_id, role_id, permission_ids)
    return True


async def reset_to_standard(db: AsyncSession, tenant_id: int, role_id: int) -> None:
    """自社の行と印を消して標準に戻す。会社だけのロールには標準が無いので断る（ValueError）。"""
    if await _is_company_role(db, tenant_id, role_id):
        raise ValueError("company_role_has_no_standard")
    await db.execute(
        text("DELETE FROM public.role_permissions WHERE role_id = :rid AND tenant_id = :tid"),
        {"rid": role_id, "tid": tenant_id},
    )
    await db.execute(
        text("DELETE FROM public.role_permission_customizations WHERE role_id = :rid AND tenant_id = :tid"),
        {"rid": role_id, "tid": tenant_id},
    )


async def is_customized(db: AsyncSession, tenant_id: int, role_id: int) -> bool:
    """この会社がこのロールの権限を自社で決めている印があるか。"""
    result = await db.execute(
        text(
            "SELECT 1 FROM public.role_permission_customizations "
            "WHERE tenant_id = :tid AND role_id = :rid"
        ),
        {"tid": tenant_id, "rid": role_id},
    )
    return result.first() is not None


async def standard_permission_ids_and_keys(db: AsyncSession, role_id: int) -> dict[int, str]:
    """共通ロールの標準の権限の 番号 → 鍵。"""
    result = await db.execute(
        text(
            "SELECT p.id, p.key FROM public.role_permissions rp "
            "JOIN public.permissions p ON p.id = rp.permission_id "
            "WHERE rp.role_id = :rid AND rp.tenant_id IS NULL"
        ),
        {"rid": role_id},
    )
    return {int(row[0]): row[1] for row in result.fetchall()}


# ─────────────────────────── 全社共通の標準（運営が直す） ───────────────────────────

async def list_standard_roles(db: AsyncSession, hidden_keys: list[str]) -> list[dict]:
    """標準を直せるロール（共通・使っている・画面に出すもの）を順位の高い順に。permission_ids は標準の番号。"""
    result = await db.execute(
        text(
            "SELECT r.id, r.name, r.color, r.priority, r.description, r.system_key, rp.permission_id "
            "FROM public.roles r "
            "LEFT JOIN public.role_permissions rp ON rp.role_id = r.id AND rp.tenant_id IS NULL "
            "WHERE r.tenant_id IS NULL AND r.is_active "
            "AND (r.system_key IS NULL OR r.system_key NOT IN :hidden_keys) "
            "ORDER BY r.priority DESC, r.name, r.id, rp.permission_id"
        ).bindparams(bindparam("hidden_keys", expanding=True)),
        {"hidden_keys": hidden_keys},
    )
    roles: dict[int, dict] = {}
    for row in result.mappings().all():
        role = roles.get(row["id"])
        if role is None:
            role = {k: row[k] for k in ("id", "name", "color", "priority", "description", "system_key")}
            role["permission_ids"] = []
            roles[row["id"]] = role
        if row["permission_id"] is not None:
            role["permission_ids"].append(int(row["permission_id"]))
    return list(roles.values())


async def active_tenant_ids(db: AsyncSession) -> list[int]:
    """使っている会社の番号だけ。"""
    result = await db.execute(text("SELECT id FROM public.tenants WHERE is_active = TRUE ORDER BY id"))
    return [int(row[0]) for row in result.fetchall()]


async def _customized_role_ids_by_tenant(
    db: AsyncSession, caller_tenant_id: int, tenant_ids: list[int]
) -> dict[int, set[int]]:
    """会社ごとの、自社用に変えているロールの番号。

    印は表の守りで他社の分が見えないため、会社ごとに会社の番号を付けて読み、
    終わったら（失敗した時も）呼び出した人の会社へ戻す。
    """
    from app.auth.dependencies import set_tenant_context  # dependencies がこの部品を読み込むため

    marked: dict[int, set[int]] = {}
    try:
        for tenant_id in tenant_ids:
            await set_tenant_context(db, tenant_id)
            result = await db.execute(
                text("SELECT role_id FROM public.role_permission_customizations WHERE tenant_id = :tid"),
                {"tid": tenant_id},
            )
            marked[tenant_id] = {int(row[0]) for row in result.fetchall()}
    except Exception:
        await db.rollback()
        raise
    finally:
        await set_tenant_context(db, caller_tenant_id)
    return marked


async def standard_tenant_counts(
    db: AsyncSession, caller_tenant_id: int, role_ids: list[int]
) -> dict[int, tuple[int, int]]:
    """ロールごとの (標準が効く会社の数, 自社用に変えている会社の数)。

    どちらも、使っていてそのロールを使える会社の中だけで数える（使える決まりは usable_role_sql と同じ）。
    """
    tenant_ids = await active_tenant_ids(db)
    allowed_rows = await db.execute(text("SELECT role_id, tenant_id FROM public.role_allowed_tenants"))
    allowed: dict[int, set[int]] = {}
    for row in allowed_rows.fetchall():
        allowed.setdefault(int(row[0]), set()).add(int(row[1]))
    marked = await _customized_role_ids_by_tenant(db, caller_tenant_id, tenant_ids)

    counts: dict[int, tuple[int, int]] = {}
    for role_id in role_ids:
        usable = [t for t in tenant_ids if role_id not in allowed or t in allowed[role_id]]
        customized = sum(1 for t in usable if role_id in marked[t])
        counts[role_id] = (len(usable) - customized, customized)
    return counts


async def replace_standard_permissions(db: AsyncSession, role_id: int, permission_ids: list[int]) -> bool:
    """共通ロールの標準を置き換える。足す分と外す分だけを書く。差が無ければ何も書かず False。

    呼ぶ側が運営の印を付けた接続で使う。会社の行（tenant_id が空でない行）には触れない。
    """
    # 2人が同時に保存しても混ざらないよう、ロールの行を先に押さえる
    await db.execute(
        text("SELECT id FROM public.roles WHERE id = :rid AND tenant_id IS NULL FOR UPDATE"),
        {"rid": role_id},
    )
    current = set(await standard_permission_ids_and_keys(db, role_id))
    wanted = set(permission_ids)
    if current == wanted:
        return False
    removed = sorted(current - wanted)
    if removed:
        await db.execute(
            text(
                "DELETE FROM public.role_permissions "
                "WHERE role_id = :rid AND tenant_id IS NULL AND permission_id IN :removed"
            ).bindparams(bindparam("removed", expanding=True)),
            {"rid": role_id, "removed": removed},
        )
    for permission_id in sorted(wanted - current):
        await db.execute(
            text(
                "INSERT INTO public.role_permissions (role_id, tenant_id, permission_id) "
                "VALUES (:rid, NULL, :pid)"
            ),
            {"rid": role_id, "pid": permission_id},
        )
    return True


# ─────────────────────────── Discord のつなぎ ───────────────────────────

async def roles_with_discord_link(
    db: AsyncSession,
    tenant_id: int,
    *,
    show_hidden: bool,
    hidden_keys: list[str],
) -> list[dict]:
    """使えるロール（id・name・color・自社がつないだ discord_role_id）の一覧。"""
    result = await db.execute(
        text(
            "SELECT r.id, r.name, r.color, l.discord_role_id FROM public.roles r "
            "LEFT JOIN public.role_discord_links l ON l.role_id = r.id AND l.tenant_id = :tid "
            f"WHERE {usable_role_sql('r')} "
            "AND (:show_hidden OR r.system_key IS NULL OR r.system_key NOT IN :hidden_keys) "
            "ORDER BY r.id"
        ).bindparams(bindparam("hidden_keys", expanding=True)),
        {"tid": tenant_id, "show_hidden": show_hidden, "hidden_keys": hidden_keys},
    )
    return [dict(row) for row in result.mappings().all()]


async def add_discord_link(db: AsyncSession, tenant_id: int, role_id: int, discord_role_id: str) -> int:
    """自社のつなぎを足す。自社の行が既にあれば変えない。書いた数を返す。"""
    result = await db.execute(
        text(
            "INSERT INTO public.role_discord_links (tenant_id, role_id, discord_role_id) "
            "SELECT CAST(:tid AS INTEGER), r.id, CAST(:did AS TEXT) FROM public.roles r "
            f"WHERE r.id = :rid AND {usable_role_sql('r')} "
            "ON CONFLICT DO NOTHING"
        ),
        {"tid": tenant_id, "rid": role_id, "did": discord_role_id},
    )
    return int(result.rowcount or 0)


async def retire_discord_link(db: AsyncSession, tenant_id: int, role_id: int) -> None:
    """ロールを消す前に、つないでいた番号を「消した番号の表」へ移してからつなぎを消す。

    discord_retired_roles は会社の区画の表（search_path で自社を指す）。
    """
    params = {"tid": tenant_id, "rid": role_id}
    await db.execute(
        text(
            "INSERT INTO discord_retired_roles (discord_role_id) "
            "SELECT discord_role_id FROM public.role_discord_links "
            "WHERE tenant_id = :tid AND role_id = :rid ON CONFLICT (discord_role_id) DO NOTHING"
        ),
        params,
    )
    await db.execute(
        text("DELETE FROM public.role_discord_links WHERE tenant_id = :tid AND role_id = :rid"), params
    )


async def user_discord_links(db: AsyncSession, tenant_id: int) -> list[tuple[int, str]]:
    """(人の番号, その人のロールにつないだ Discord のロールの番号) の並び。"""
    result = await db.execute(
        text(
            "SELECT ur.user_id, l.discord_role_id FROM public.user_roles ur "
            "JOIN public.role_discord_links l ON l.role_id = ur.role_id AND l.tenant_id = ur.tenant_id "
            "WHERE ur.tenant_id = :tid"
        ),
        {"tid": tenant_id},
    )
    return [(int(row[0]), str(row[1])) for row in result.fetchall()]


async def linked_discord_role_ids(db: AsyncSession, tenant_id: int) -> set[str]:
    """この会社がロールにつないでいる Discord のロールの番号。"""
    result = await db.execute(
        text("SELECT discord_role_id FROM public.role_discord_links WHERE tenant_id = :tid"),
        {"tid": tenant_id},
    )
    return {str(row[0]) for row in result.fetchall()}


# 管理者の Discord のロール＝自社のつなぎのうち、オーナー・システム管理者か、今の権限に staff.create があるロール。
# owner / admin は権限の行に頼らず権限マスタから計算されるので system_key でも拾う。
ADMIN_DISCORD_ROLES_SQL = (
    "SELECT DISTINCT l.discord_role_id FROM public.role_discord_links l "
    f"JOIN public.roles r ON {_own_or_shared_join_sql('r', 'l')} "
    "WHERE l.tenant_id = :tid AND l.discord_role_id <> '' "
    "AND (r.system_key IN (:k_owner, :k_admin) OR EXISTS ("
    "SELECT 1 FROM public.role_permissions rp JOIN public.permissions p ON p.id = rp.permission_id "
    f"WHERE {effective_permission_join_sql('r', 'l.tenant_id')} AND p.key = 'staff.create'))"
)
