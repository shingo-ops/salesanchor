"""実関数 load_user_permissions を PostgreSQL で流す試験（owner / admin は権限マスタから計算する）。

使い捨て DB を自分で作り、全社1か所の表（public.roles・public.user_roles・public.role_permissions）で確かめる（ADR-1104）。
アプリの接続は salesanchor_app（RLS が効く）。管理の接続は RLS_ADMIN_DATABASE_URL、アプリの接続は RLS_TEST_DATABASE_URL。
conftest.py の自動モック bypass_permissions は、この試験だけ同名のフィクスチャで上書きして無効にする。
実関数は import 時に束縛しておく（自動モックは module 属性を差し替えるため）。

準備の順序:
共有 public 表 → 実際の 070 と 20260604_050000（public.tenant_settings の構造）→ 会社1の行 → 試験用の権限キー →
tenant_settings に試験用テナントの行が無いことを確かめる → 試験用テナント → 全社共通ロールと標準の値 →
試験用テナントにもシステム管理者を使わせる → アプリの役に public の読み取りを許す → 新しい権限キー。
会社1の行は、システム管理者を使える会社の行が標準の値の元で1件できるように、先に入れる。
標準の値は、その時にある権限キーだけを付ける。そのため試験用の権限キーは前に、新しい権限キーは後に入れる。
"""
from __future__ import annotations

import os
import uuid
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit, urlunsplit

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.dependencies import load_user_permissions as real_load_user_permissions
from app.auth.dependencies import set_tenant_context
from app.auth.system_roles import ROLE_KEY_ADMIN, ROLE_KEY_MANAGER, ROLE_KEY_OWNER, SYSTEM_MANAGE_KEY
from app.services import role_store
from tests.rls_bootstrap import (
    _apply_migration_on_conn,
    _bootstrap_public_shared,
    _ensure_public_users,
    bootstrap_shared_roles,
    bootstrap_tenant_schema,
    public_bootstrap_lock,
)

ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL")
APP_PG_URL = os.getenv("RLS_TEST_DATABASE_URL")

_TENANT_ID = 994
_NEW_KEY = "zz.new_key.test"
# この試験が検証する権限キー。DB に無ければ、標準の値より前に試験の準備で入れる（試験のデータは試験が持つ）
_OWN_KEYS = ("goals.view", "goals.edit", SYSTEM_MANAGE_KEY, "dashboard.view", "customers.view")
_USERS = {"owner": 9801, "admin": 9802, "cs": 9803, "admin_plus": 9804, "owner_cs": 9805}


@pytest.fixture(autouse=True)
def bypass_permissions():
    """conftest.py の同名フィクスチャを上書きし、この試験では実関数を使う。"""
    yield


def _with_db(url: str, name: str) -> str:
    return urlunsplit(urlsplit(url)._replace(path="/" + name))


async def _add_permission(conn, key: str) -> None:
    resource, action = key.split(".", 1)
    await conn.execute(
        text(
            "INSERT INTO public.permissions (key, resource, action, description, category) "
            "VALUES (:k, :r, :a, 'test', 'test') ON CONFLICT (key) DO NOTHING"
        ),
        {"k": key, "r": resource, "a": action},
    )


async def _prepare(admin_engine) -> None:
    async with public_bootstrap_lock(admin_engine):
        async with admin_engine.begin() as conn:
            await _bootstrap_public_shared(conn)
            await _ensure_public_users(conn)
            # 実際の 070 と 20260604_050000（public.tenant_settings の構造。本番 DDL をテストにコピーしない）
            await _apply_migration_on_conn(conn, "070_add_spreadsheet_phase.sql")
            await _apply_migration_on_conn(conn, "20260604_050000_add_tenant_policy_columns.sql")
            await conn.execute(
                text(
                    "INSERT INTO public.tenants (id, tenant_code, tenant_name, company_name) "
                    "VALUES (1, 'tenant_001', 'tenant_001', 'tenant_001') ON CONFLICT (id) DO NOTHING"
                )
            )
            for key in _OWN_KEYS:
                await _add_permission(conn, key)
    # 順序の検証: 試験用テナントを作る前に、tenant_settings にその行が無い
    async with admin_engine.connect() as conn:
        leftover = await conn.execute(
            text("SELECT count(*) FROM public.tenant_settings WHERE tenant_id = :t"), {"t": _TENANT_ID}
        )
        assert leftover.scalar_one() == 0
    # 試験用テナントを作る（create_tenant_schema が tenant_settings に phase 'B' の行を入れる）
    await bootstrap_tenant_schema(admin_engine, _TENANT_ID)
    await bootstrap_shared_roles(admin_engine)
    # 試験用テナントにもシステム管理者を使わせる（書けるのは運営の印がある時だけ）
    async with admin_engine.begin() as conn:
        await conn.execute(text("SELECT set_config('app.is_operator', 'true', true)"))
        admin_role_id = await conn.scalar(
            text("SELECT id FROM public.roles WHERE tenant_id IS NULL AND code = 'admin'")
        )
        allowed = await conn.execute(
            text("SELECT tenant_id FROM public.role_allowed_tenants WHERE role_id = :r"), {"r": admin_role_id}
        )
        assert [r[0] for r in allowed.all()] == [1]
        await conn.execute(
            text("INSERT INTO public.role_allowed_tenants (role_id, tenant_id) VALUES (:r, :t)"),
            {"r": admin_role_id, "t": _TENANT_ID},
        )
    async with admin_engine.begin() as conn:
        await conn.execute(text("GRANT SELECT ON ALL TABLES IN SCHEMA public TO salesanchor_app"))
    # 新しい権限キーは標準の値より後に入れる（role_permissions に行が無い）
    async with admin_engine.begin() as conn:
        await _add_permission(conn, _NEW_KEY)


@asynccontextmanager
async def _fresh():
    """使い捨て DB を作って準備し、(admin_engine, session) を返す。最後に DB を片付ける。"""
    control = create_async_engine(ADMIN_PG_URL, isolation_level="AUTOCOMMIT")
    name = "perm_resolution_" + uuid.uuid4().hex[:12]
    async with control.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin_engine = create_async_engine(_with_db(ADMIN_PG_URL, name), echo=False)
    app_engine = create_async_engine(_with_db(APP_PG_URL, name), echo=False)
    sessions = async_sessionmaker(app_engine, class_=AsyncSession, expire_on_commit=False)
    try:
        await _prepare(admin_engine)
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


async def _assign(db, user_id: int, role_id: int) -> None:
    await role_store.add_user_role(db, _TENANT_ID, user_id, role_id, None)


async def _call(session, user_id: int) -> set[str]:
    with patch("app.auth.dependencies.get_cached_user_permissions", AsyncMock(return_value=None)), patch(
        "app.auth.dependencies.cache_user_permissions", AsyncMock()
    ):
        return await real_load_user_permissions(session, _TENANT_ID, user_id)


@pytest.mark.skipif(
    not ADMIN_PG_URL or not APP_PG_URL,
    reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / RLS_TEST_DATABASE_URL 未設定)。",
)
@pytest.mark.asyncio
async def test_real_load_user_permissions_computes_owner_and_admin_and_fresh_tenant_state():
    async with _fresh() as (admin_engine, sessions):
        async with admin_engine.connect() as conn:
            all_keys = {r[0] for r in (await conn.execute(text("SELECT key FROM public.permissions"))).all()}
        assert SYSTEM_MANAGE_KEY in all_keys and _NEW_KEY in all_keys

        async with _as(sessions, _TENANT_ID) as session:
            owner_id = await _shared(session, "owner")
            admin_id = await _shared(session, "admin")
            cs_id = await _shared(session, "cs")
            await _assign(session, _USERS["owner"], owner_id)
            await _assign(session, _USERS["admin"], admin_id)
            await _assign(session, _USERS["cs"], cs_id)
            await _assign(session, _USERS["admin_plus"], admin_id)
            await _assign(session, _USERS["owner_cs"], owner_id)
            await _assign(session, _USERS["owner_cs"], cs_id)
            # 5b: admin に加え、system.manage を明示的に付与した会社だけのロールを持つユーザー
            extra = await session.execute(
                text(
                    "INSERT INTO public.roles (tenant_id, code, name, priority, is_system) "
                    "VALUES (:t, NULL, 'extra-sysmanage', 10, FALSE) RETURNING id"
                ),
                {"t": _TENANT_ID},
            )
            extra_id = extra.scalar_one()
            manage_id = (
                await session.execute(
                    text("SELECT id FROM public.permissions WHERE key = :k"), {"k": SYSTEM_MANAGE_KEY}
                )
            ).scalar_one()
            await session.execute(
                text(
                    "INSERT INTO public.role_permissions (role_id, tenant_id, permission_id) "
                    "VALUES (:r, :t, :p)"
                ),
                {"r": extra_id, "t": _TENANT_ID, "p": manage_id},
            )
            await _assign(session, _USERS["admin_plus"], extra_id)

        # 新しい鍵は role_permissions の行が無い状態で owner / admin に届く（標準の分も会社の分も数える）
        async with admin_engine.connect() as conn:
            new_key_rows = await conn.execute(
                text(
                    "SELECT count(*) FROM public.role_permissions rp "
                    "JOIN public.permissions p ON p.id = rp.permission_id WHERE p.key = :k"
                ),
                {"k": _NEW_KEY},
            )
            assert new_key_rows.scalar_one() == 0

        async with _as(sessions, _TENANT_ID) as session:
            owner_keys = await _call(session, _USERS["owner"])
            admin_keys = await _call(session, _USERS["admin"])
            cs_keys = await _call(session, _USERS["cs"])
            admin_plus_keys = await _call(session, _USERS["admin_plus"])
            owner_cs_keys = await _call(session, _USERS["owner_cs"])

            assert owner_keys == all_keys
            assert admin_keys == all_keys - {SYSTEM_MANAGE_KEY}
            assert _NEW_KEY in owner_keys and _NEW_KEY in admin_keys and _NEW_KEY not in cs_keys
            stored_cs = {
                r[0]
                for r in (
                    await session.execute(
                        text(
                            "SELECT p.key FROM public.role_permissions rp "
                            "JOIN public.permissions p ON p.id = rp.permission_id "
                            "WHERE rp.role_id = :r AND rp.tenant_id IS NULL"
                        ),
                        {"r": cs_id},
                    )
                ).all()
            }
            assert stored_cs
            assert cs_keys == stored_cs
            assert SYSTEM_MANAGE_KEY in admin_plus_keys  # 5b: 和集合
            assert admin_plus_keys == all_keys
            assert owner_cs_keys == all_keys

            # 共通ロールの状態: system_key / is_system / goals 付与
            roles = {
                r[0]: (r[1], r[2])
                for r in (
                    await session.execute(
                        text("SELECT name, system_key, is_system FROM public.roles WHERE tenant_id IS NULL")
                    )
                ).all()
            }
            assert roles["オーナー"] == (ROLE_KEY_OWNER, True)
            assert roles["システム管理者"] == (ROLE_KEY_ADMIN, True)
            assert roles["マネージャー"] == (ROLE_KEY_MANAGER, False)
            assert all(roles[n][0] is None for n in ("営業", "CS", "仕入れ", "発送"))
            goals = {
                (r[0], r[1])
                for r in (
                    await session.execute(
                        text(
                            "SELECT r.name, p.key FROM public.role_permissions rp "
                            "JOIN public.roles r ON r.id = rp.role_id "
                            "JOIN public.permissions p ON p.id = rp.permission_id "
                            "WHERE rp.tenant_id IS NULL AND r.tenant_id IS NULL "
                            "AND p.key IN ('goals.view', 'goals.edit')"
                        )
                    )
                ).all()
            }
            for name in ("マネージャー", "営業", "CS", "仕入れ", "発送"):
                assert (name, "goals.view") in goals
            assert ("マネージャー", "goals.edit") in goals

        # 新テナントの状態: phase 'B'
        async with admin_engine.connect() as conn:
            phase = await conn.execute(
                text("SELECT spreadsheet_phase FROM public.tenant_settings WHERE tenant_id = :t"),
                {"t": _TENANT_ID},
            )
            assert phase.scalar_one() == "B"
