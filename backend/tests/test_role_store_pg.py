"""ロールの読み書き（role_store と、それを使う所）を実 PostgreSQL で確かめる（ADR-1104・card-2-switch §3-7）。

使い捨て DB を自分で作り、本物の移行と標準の値の元を流し、アプリの役割 salesanchor_app（NOBYPASSRLS）でつなぐ。
会社は、システム管理者を使える 1・4、ふつうの 970・971、後から作る 972。テストデータはすべて架空。
"""
from __future__ import annotations

import os
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit, urlunsplit

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.dependencies import load_user_permissions as real_load_user_permissions
from app.auth.dependencies import get_user_system_keys, set_tenant_context
from app.auth.system_roles import ROLE_KEY_ADMIN, ROLE_KEY_OWNER
from app.services import role_store

ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL")
APP_PG_URL = os.getenv("RLS_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.skipif(
        not ADMIN_PG_URL or not APP_PG_URL,
        reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / RLS_TEST_DATABASE_URL 未設定)。",
    ),
    pytest.mark.asyncio,
]

_A = 970  # ふつうの会社
_B = 971  # 自社化する会社
_NEW = 972  # 後から作る会社
_USER_A = 9700
_USER_B = 9710
_OPERATOR = 101
_VISIBILITY = ("inventory.visibility.full", "inventory.visibility.staff", "inventory.visibility.viewer")
_KEYS = ("dashboard.view", "customers.view", "leads.delete", "staff.create", "staff.view", "system.manage", *_VISIBILITY)


@pytest.fixture(autouse=True)
def bypass_permissions():
    """conftest.py の同名フィクスチャを上書きし、この試験では実関数を使う。"""
    yield


def _with_db(url: str, name: str) -> str:
    return urlunsplit(urlsplit(url)._replace(path="/" + name))


@asynccontextmanager
async def _fresh():
    """使い捨て DB を作り、会社 1・4・970・971 と全社共通ロールを用意して (admin_engine, session) を返す。"""
    from tests.rls_bootstrap import bootstrap_shared_roles, bootstrap_tenant_schema

    control = create_async_engine(ADMIN_PG_URL, isolation_level="AUTOCOMMIT")
    name = "role_store_" + uuid.uuid4().hex[:12]
    async with control.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin_engine = create_async_engine(_with_db(ADMIN_PG_URL, name), echo=False)
    app_engine = create_async_engine(_with_db(APP_PG_URL, name), echo=False)
    sessions = async_sessionmaker(app_engine, class_=AsyncSession, expire_on_commit=False)
    try:
        await bootstrap_tenant_schema(admin_engine, _A)
        await bootstrap_tenant_schema(admin_engine, _B)
        async with admin_engine.begin() as conn:
            for tenant in (1, 4):
                await conn.execute(
                    text(
                        "INSERT INTO public.tenants (id, tenant_code, tenant_name, company_name) "
                        "VALUES (:t, :c, :c, :c) ON CONFLICT (id) DO NOTHING"
                    ),
                    {"t": tenant, "c": f"tenant_{tenant:03d}"},
                )
            for key in _KEYS:
                resource, action = key.split(".", 1)
                await conn.execute(
                    text(
                        "INSERT INTO public.permissions (key, resource, action, description, category) "
                        "VALUES (:k, :r, :a, 'fake', 'fake') ON CONFLICT (key) DO NOTHING"
                    ),
                    {"k": key, "r": resource, "a": action},
                )
            for uid, tid in ((_USER_A, _A), (_USER_B, _B)):
                await conn.execute(
                    text(
                        "INSERT INTO public.users (id, tenant_id, username, email, full_name, is_active) "
                        "VALUES (:u, :t, :n, :e, :n, TRUE)"
                    ),
                    {"u": uid, "t": tid, "n": f"u{uid}", "e": f"u{uid}@example.com"},
                )
        await bootstrap_shared_roles(admin_engine)
        async with admin_engine.begin() as conn:
            await conn.execute(text("GRANT SELECT ON ALL TABLES IN SCHEMA public TO salesanchor_app"))
        yield admin_engine, sessions
    finally:
        await app_engine.dispose()
        await admin_engine.dispose()
        async with control.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await control.dispose()


@asynccontextmanager
async def _as(sessions, tenant_id: int):
    """会社の番号を付けたアプリの接続。抜ける時に commit する。"""
    async with sessions() as db:
        await set_tenant_context(db, tenant_id)
        yield db
        await db.commit()


async def _shared(db, code: str) -> int:
    role_id = await role_store.shared_role_id_by_code(db, code)
    assert role_id is not None, code
    return role_id


async def _permission_ids(db, *keys: str) -> list[int]:
    ids = []
    for key in keys:
        ids.append(
            (await db.execute(text("SELECT id FROM public.permissions WHERE key = :k"), {"k": key})).scalar_one()
        )
    return ids


async def _add_standard(sessions, role_code: str, key: str) -> None:
    """運営の印を付けて、標準の権限を1件足す。"""
    async with sessions() as db:
        await db.execute(text("SELECT set_config('app.is_operator', 'true', true)"))
        await db.execute(
            text(
                "INSERT INTO public.role_permissions (role_id, tenant_id, permission_id) "
                "SELECT r.id, NULL, p.id FROM public.roles r, public.permissions p "
                "WHERE r.tenant_id IS NULL AND r.code = :c AND p.key = :k"
            ),
            {"c": role_code, "k": key},
        )
        await db.commit()


async def _keys(sessions, tenant_id: int, user_id: int) -> set[str]:
    async with _as(sessions, tenant_id) as db:
        return await role_store.user_permission_keys(db, tenant_id, user_id)


async def _role_keys(sessions, tenant_id: int, role_id: int) -> set[str]:
    async with _as(sessions, tenant_id) as db:
        return set((await role_store.role_permission_ids_and_keys(db, tenant_id, role_id)).values())


async def _own_rows(sessions, tenant_id: int, role_id: int) -> tuple[int, int]:
    """(自社化の印の数, 自社の権限の行の数)。"""
    async with _as(sessions, tenant_id) as db:
        marks = (
            await db.execute(
                text(
                    "SELECT count(*) FROM public.role_permission_customizations "
                    "WHERE tenant_id = :t AND role_id = :r"
                ),
                {"t": tenant_id, "r": role_id},
            )
        ).scalar_one()
        rows = (
            await db.execute(
                text("SELECT count(*) FROM public.role_permissions WHERE tenant_id = :t AND role_id = :r"),
                {"t": tenant_id, "r": role_id},
            )
        ).scalar_one()
        return marks, rows


async def _assign_sales(sessions) -> int:
    async with _as(sessions, _A) as db:
        sales = await _shared(db, "sales")
        await role_store.add_user_role(db, _A, _USER_A, sales, None)
    async with _as(sessions, _B) as db:
        await role_store.add_user_role(db, _B, _USER_B, sales, None)
    return sales


async def test_standard_change_reaches_only_unmarked_companies():
    async with _fresh() as (_admin, sessions):
        sales = await _assign_sales(sessions)
        async with _as(sessions, _B) as db:
            assert await role_store.replace_role_permissions(
                db, _B, sales, await _permission_ids(db, "dashboard.view"), _USER_B
            )
        await _add_standard(sessions, "sales", "leads.delete")
        assert "leads.delete" in await _keys(sessions, _A, _USER_A)
        assert await _keys(sessions, _B, _USER_B) == {"dashboard.view"}


async def test_company_change_stays_and_can_return_to_standard():
    async with _fresh() as (_admin, sessions):
        sales = await _assign_sales(sessions)
        standard = await _role_keys(sessions, _A, sales)
        async with _as(sessions, _B) as db:
            await role_store.replace_role_permissions(
                db, _B, sales, await _permission_ids(db, "dashboard.view"), _USER_B
            )
        assert (await _own_rows(sessions, _B, sales)) == (1, 1)
        assert await _role_keys(sessions, _A, sales) == standard
        async with _as(sessions, _B) as db:
            await role_store.replace_role_permissions(db, _B, sales, [], _USER_B)
        assert await _role_keys(sessions, _B, sales) == set()
        assert await _keys(sessions, _B, _USER_B) == set()
        async with _as(sessions, _B) as db:
            await role_store.reset_to_standard(db, _B, sales)
        assert await _role_keys(sessions, _B, sales) == standard
        assert (await _own_rows(sessions, _B, sales)) == (0, 0)


async def test_saving_the_same_content_writes_nothing():
    async with _fresh() as (_admin, sessions):
        async with _as(sessions, _B) as db:
            sales = await _shared(db, "sales")
            current = list(await role_store.role_permission_ids_and_keys(db, _B, sales))
            assert current
            assert await role_store.replace_role_permissions(db, _B, sales, current, _USER_B) is False
        assert (await _own_rows(sessions, _B, sales)) == (0, 0)


async def test_changing_one_visibility_key_keeps_other_permissions():
    async with _fresh() as (_admin, sessions):
        async with _as(sessions, _B) as db:
            sales = await _shared(db, "sales")
            standard = set((await role_store.role_permission_ids_and_keys(db, _B, sales)).values())
            scope = await _permission_ids(db, *_VISIBILITY)
            full = await _permission_ids(db, "inventory.visibility.full")
            assert await role_store.replace_role_permissions_within(db, _B, sales, scope, full, _USER_B)
        after = await _role_keys(sessions, _B, sales)
        assert after == (standard - set(_VISIBILITY)) | {"inventory.visibility.full"}
        assert standard - set(_VISIBILITY) <= after


async def test_new_company_sees_shared_roles_without_copying():
    from app.routers.roles import list_roles
    from tests.rls_bootstrap import bootstrap_tenant_schema

    async with _fresh() as (admin_engine, sessions):
        async def total() -> int:
            async with admin_engine.connect() as conn:
                return (await conn.execute(text("SELECT count(*) FROM public.roles"))).scalar_one()

        before = await total()
        assert before == 7
        await bootstrap_tenant_schema(admin_engine, _NEW)
        assert await total() == before

        async def listed(tenant_id: int, is_super_admin: bool) -> set[str]:
            async with _as(sessions, tenant_id) as db:
                rows = await list_roles(
                    page=1, per_page=50, scope=None, db=db, tenant_id=tenant_id,
                    current_user=SimpleNamespace(is_super_admin=is_super_admin),
                )
            return {r.name for r in rows}

        new_company = await listed(_NEW, True)
        assert len(new_company) == 6 and "システム管理者" not in new_company
        assert "システム管理者" in await listed(1, True)
        assert "システム管理者" not in await listed(1, False)


async def test_other_company_rows_are_invisible_and_rejected():
    async with _fresh() as (_admin, sessions):
        async with _as(sessions, _B) as db:
            other_role = (
                await db.execute(
                    text("INSERT INTO public.roles (tenant_id, name, priority) VALUES (:t, 'B only', 5) RETURNING id"),
                    {"t": _B},
                )
            ).scalar_one()
            await role_store.add_user_role(db, _B, _USER_B, other_role, None)
            await role_store.replace_role_permissions(
                db, _B, other_role, await _permission_ids(db, "dashboard.view"), _USER_B
            )
        async with _as(sessions, _A) as db:
            for table in ("roles", "role_permissions", "user_roles"):
                count = (
                    await db.execute(text(f"SELECT count(*) FROM public.{table} WHERE tenant_id = :t"), {"t": _B})
                ).scalar_one()
                assert count == 0, table
            assert await role_store.get_role(db, _A, other_role) is None
            assert await role_store.find_grantable_roles(
                db, _A, [other_role], show_hidden=True, hidden_keys=[ROLE_KEY_ADMIN]
            ) == []
            with pytest.raises(DBAPIError):
                await role_store.add_user_role(db, _A, _USER_A, other_role, None)
            await db.rollback()


async def test_reads_used_by_the_app_return_the_right_people():
    from app.services.user_notices import _owner_user_ids

    async with _fresh() as (admin_engine, sessions):
        async with _as(sessions, _A) as db:
            owner = await _shared(db, "owner")
            await role_store.add_user_role(db, _A, _USER_A, owner, None)
            assert await role_store.add_discord_link(db, _A, owner, "4001") == 1
            assert await role_store.add_discord_link(db, _A, owner, "4009") == 0  # 自社の行があれば変えない
            manager = await _shared(db, "manager")
            await role_store.add_discord_link(db, _A, manager, "4002")
            await role_store.replace_role_permissions(
                db, _A, manager, await _permission_ids(db, "staff.create"), _USER_A
            )
            sales = await _shared(db, "sales")
            await role_store.add_discord_link(db, _A, sales, "4003")
        async with _as(sessions, _A) as db:
            with patch("app.auth.dependencies.get_cached_user_permissions", AsyncMock(return_value=None)), patch(
                "app.auth.dependencies.cache_user_permissions", AsyncMock()
            ):
                keys = await real_load_user_permissions(db, _A, _USER_A)
            all_keys = {r[0] for r in (await db.execute(text("SELECT key FROM public.permissions"))).all()}
            assert keys == all_keys
            assert await get_user_system_keys(db, _A, _USER_A) == {ROLE_KEY_OWNER}
            assert await _owner_user_ids(db, _A) == [_USER_A]
            admin_roles = {
                r[0]
                for r in (
                    await db.execute(
                        text(role_store.ADMIN_DISCORD_ROLES_SQL),
                        {"tid": _A, "k_owner": ROLE_KEY_OWNER, "k_admin": ROLE_KEY_ADMIN},
                    )
                ).all()
            }
            assert admin_roles == {"4001", "4002"}
        async with admin_engine.connect() as conn:
            for table in ("roles", "role_permissions", "user_roles"):
                count = (await conn.execute(text(f"SELECT count(*) FROM tenant_970.{table}"))).scalar_one()
                assert count == 0, table
