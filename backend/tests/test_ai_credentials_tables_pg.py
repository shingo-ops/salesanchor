"""会社ごとの AI の鍵の表と、使用の記録の billed_to の列（docs/handoff/ai-tenant-accounts/design.md §3-1・§3-2）。実 PostgreSQL が必要。

表と移行だけで確かめる（アプリのコードより先に本番へ出るため）。専用の使い捨て DB を作り、本物の migration を流す。
アプリの接続は、RLS が効く役 salesanchor_app にする。暗号文の代わりの値は作り物。

見るもの: 2社と RLS（A1）・アプリの役が他社に書けないこと・CHECK・migration を2回流せること・
billed_to を書かないコードの INSERT が移行後も通り、値が platform になること。
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")

pytestmark = [
    pytest.mark.skipif(not ADMIN_PG_URL, reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / TEST_PG_URL 未設定)。"),
    pytest.mark.asyncio,
]

_MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"
_BEFORE_BOOTSTRAP = (
    "20261017_130000_create_ai_reader_role.sql",
    "20261024_100100_create_ai_reader_cloud_role.sql",
    "20261024_100000_create_ai_cloud_meta.sql",
)
_NEW_MIGRATIONS = (
    "20261225_100000_create_tenant_ai_credentials.sql",
    "20261225_100100_add_llm_usage_billed_to.sql",
)
_AFTER_BOOTSTRAP = (
    "20260921_110000_pipeline_tables_public.sql",
    "20260930_150000_create_llm_usage_events.sql",
    "20261103_120000_create_ai_job_assignments.sql",
    "20261111_120000_add_codex_secretary_choices.sql",
    "20261117_100100_add_llm_usage_tts_characters.sql",
    "20261223_100000_create_ai_job_tenant_assignments.sql",
    *_NEW_MIGRATIONS,
)
_APP_ROLE = "salesanchor_app"

_INSERT_CREDENTIAL = (
    "INSERT INTO public.tenant_ai_credentials (tenant_id, provider, api_key_encrypted, verified_at)"
    " VALUES (:t, 'gemini', :k, now())"
)


def _url(dbname: str, *, driver: str = "postgresql+asyncpg") -> str:
    parts = urlsplit(ADMIN_PG_URL.replace("postgresql+asyncpg://", "postgresql://"))
    return urlunsplit(parts._replace(scheme=driver, path="/" + dbname))


class _Env:
    def __init__(self, app_factory, admin_factory, dbname):
        self.factory = app_factory
        self.admin = admin_factory
        self.dbname = dbname
        self.sessions: list[AsyncSession] = []

    async def session(self, tenant_id: int | None = 1) -> AsyncSession:
        from app.auth.dependencies import set_tenant_context

        s = self.factory()
        self.sessions.append(s)
        if tenant_id is None:
            await s.execute(text("SET app.tenant_id = ''"))
            await s.execute(text("SET app.is_operator = ''"))
        else:
            await set_tenant_context(s, tenant_id)
        return s

    async def run(self, sql: str, params: dict | None = None) -> list:
        """管理者（RLS を通らない）で流す。"""
        async with self.admin() as s:
            result = await s.execute(text(sql), params or {})
            rows = result.fetchall() if result.returns_rows else []
            await s.commit()
        return [tuple(r) for r in rows]


@pytest.fixture()
async def env(monkeypatch):
    import psycopg2

    from tests.rls_bootstrap import bootstrap_tenant_schema
    from tests.role_catalog_lock import role_catalog_lock

    name = f"ai_credentials_tables_{uuid.uuid4().hex[:12]}"
    control = psycopg2.connect(ADMIN_PG_URL.replace("postgresql+asyncpg://", "postgresql://"))
    control.autocommit = True
    with role_catalog_lock():
        control.cursor().execute(
            f"DO $$ BEGIN CREATE ROLE {_APP_ROLE} NOLOGIN; EXCEPTION WHEN duplicate_object OR unique_violation THEN NULL; END $$"
        )
    control.cursor().execute(f'CREATE DATABASE "{name}"')
    admin_engine = app_engine = None
    built = None
    try:
        sync = psycopg2.connect(_url(name, driver="postgresql"))
        sync.autocommit = True
        cur = sync.cursor()
        with role_catalog_lock():
            for fname in _BEFORE_BOOTSTRAP:
                cur.execute((_MIGRATIONS_DIR / fname).read_text("utf-8"))
        admin_engine = create_async_engine(_url(name))
        await bootstrap_tenant_schema(admin_engine, 1)
        for fname in _AFTER_BOOTSTRAP:
            cur.execute((_MIGRATIONS_DIR / fname).read_text("utf-8"))
        # 表の migration が自分で付けた権限を、下でまとめて付ける前に覚える
        cur.execute(
            "SELECT "
            + ", ".join(
                f"has_table_privilege('{_APP_ROLE}', 'public.tenant_ai_credentials', '{p}')"
                for p in ("SELECT", "INSERT", "UPDATE", "DELETE")
            )
        )
        migration_grants = cur.fetchone()
        cur.execute(f"GRANT USAGE ON SCHEMA public TO {_APP_ROLE}")
        cur.execute(f"GRANT ALL ON ALL TABLES IN SCHEMA public TO {_APP_ROLE}")
        cur.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {_APP_ROLE}")
        sync.close()

        app_engine = create_async_engine(_url(name), connect_args={"server_settings": {"role": _APP_ROLE}})
        app_factory = async_sessionmaker(app_engine, expire_on_commit=False)
        built = _Env(app_factory, async_sessionmaker(admin_engine, expire_on_commit=False), name)
        built.migration_grants = migration_grants
        monkeypatch.setattr("app.database.AsyncSessionLocal", app_factory)
        await built.run(
            "INSERT INTO public.tenants (id, tenant_code, tenant_name, company_name)"
            " VALUES (4, 'tenant_004', 'Test Four', 'Test Four') ON CONFLICT (id) DO NOTHING"
        )
        yield built
    finally:
        if built is not None:
            for s in built.sessions:
                await s.close()
        for engine in (app_engine, admin_engine):
            if engine is not None:
                await engine.dispose()
        control.cursor().execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        control.close()


async def _insert_as(env: _Env, tenant_id: int, value: str) -> None:
    s = await env.session(tenant_id)
    await s.execute(text(_INSERT_CREDENTIAL), {"t": tenant_id, "k": value})
    await s.commit()


# ---- 表（A1・migration） ----------------------------------------------------------


async def test_a1_two_companies_and_rls(env):
    await _insert_as(env, 1, "cipher-one")
    await _insert_as(env, 4, "cipher-four")

    s1 = await env.session(1)
    assert (await s1.execute(text("SELECT tenant_id FROM public.tenant_ai_credentials"))).fetchall() == [(1,)]
    s4 = await env.session(4)
    assert (await s4.execute(text("SELECT tenant_id FROM public.tenant_ai_credentials"))).fetchall() == [(4,)]
    n = await s4.execute(text("SELECT count(*) FROM public.tenant_ai_credentials WHERE tenant_id = 1"))
    assert n.scalar() == 0
    none = await env.session(None)
    assert (await none.execute(text("SELECT count(*) FROM public.tenant_ai_credentials"))).scalar() == 0

    assert await env.run(
        "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE oid = 'public.tenant_ai_credentials'::regclass"
    ) == [(True, True)]
    assert env.migration_grants == (True, True, True, True)


async def test_app_role_cannot_write_other_company(env):
    from sqlalchemy.exc import DBAPIError

    s = await env.session(1)
    with pytest.raises(DBAPIError) as error:
        await s.execute(text(_INSERT_CREDENTIAL), {"t": 4, "k": "cipher-four"})
    # 権限の不足でも同じ SQLSTATE（42501）になるので、RLS の拒否の文まで見る
    assert getattr(error.value.orig, "sqlstate", None) == "42501"
    assert "row-level security" in str(error.value.orig)


async def test_table_checks(env):
    from sqlalchemy.exc import IntegrityError

    insert = (
        "INSERT INTO public.tenant_ai_credentials (tenant_id, provider, api_key_encrypted, verified_at)"
        " VALUES (1, :p, :k, now())"
    )
    for params in ({"p": "claude", "k": "x"}, {"p": "gemini", "k": ""}):
        with pytest.raises(IntegrityError):
            await env.run(insert, params)
    await env.run(insert, {"p": "openai", "k": "x"})
    with pytest.raises(IntegrityError, match="llm_usage_events_billed_to_check"):
        await env.run(
            "INSERT INTO public.llm_usage_events (purpose, model, sdk, billed_to)"
            " VALUES ('translation_inbound', 'm', 'google-genai', 'other')"
        )
    # 行に当たる UPDATE でも、同じ決まりで断られる
    await env.run(
        "INSERT INTO public.llm_usage_events (purpose, model, sdk)"
        " VALUES ('translation_inbound', 'm', 'google-genai')"
    )
    with pytest.raises(IntegrityError, match="llm_usage_events_billed_to_check"):
        await env.run("UPDATE public.llm_usage_events SET billed_to = 'x' WHERE model = 'm'")


async def test_migrations_can_run_twice_with_same_result(env):
    import psycopg2

    snapshot_sql = (
        "SELECT 'col', table_name, column_name, data_type, is_nullable, column_default FROM information_schema.columns"
        " WHERE table_schema = 'public' AND table_name IN ('tenant_ai_credentials', 'llm_usage_events')"
        " UNION ALL SELECT 'con', conrelid::regclass::text, conname, pg_get_constraintdef(oid), '', ''"
        " FROM pg_constraint WHERE conrelid IN ('public.tenant_ai_credentials'::regclass, 'public.llm_usage_events'::regclass)"
        " UNION ALL SELECT 'pol', tablename, policyname, qual, with_check, cmd FROM pg_policies"
        " WHERE tablename = 'tenant_ai_credentials' ORDER BY 1, 2, 3"
    )
    await _insert_as(env, 1, "cipher-one")
    before = await env.run(snapshot_sql)
    conn = psycopg2.connect(_url(env.dbname, driver="postgresql"))
    conn.autocommit = True
    try:
        for _ in range(2):
            for fname in _NEW_MIGRATIONS:
                conn.cursor().execute((_MIGRATIONS_DIR / fname).read_text("utf-8"))
    finally:
        conn.close()
    assert await env.run(snapshot_sql) == before
    assert await env.run("SELECT count(*) FROM public.tenant_ai_credentials") == [(1,)]


# ---- 移行だけが先に出た間（今のコードの INSERT） ------------------------------------


async def test_insert_without_billed_to_still_works_and_is_platform(env):
    """本番では移行より先に新しいコードが動かないよう、表を先に出す。billed_to を知らないコードの書き込みは platform になる。"""
    from app.services import llm_budget

    s = await env.session(1)
    # billed_to の列を足す前のコードが書いていた列だけの INSERT
    await s.execute(
        text(
            "INSERT INTO public.llm_usage_events (id, purpose, tenant_id, model, sdk)"
            " VALUES (:id, 'translation_inbound', 1, 'm', 'google-genai')"
        ),
        {"id": str(uuid.uuid4())},
    )
    counts = llm_budget.UsageCounts(prompt_tokens=1, candidates_tokens=1)
    await llm_budget.record_usage_event(
        s, purpose="translation_outbound", model="m", sdk="google-genai", counts=counts, tenant_id=1
    )
    await s.commit()
    await llm_budget.record_usage_isolated(
        purpose="secretary_intent",
        model="m",
        sdk="codex-cli",
        counts=counts,
        outcome="ok",
        error_code=None,
        tenant_id=1,
    )

    assert await env.run("SELECT purpose, billed_to FROM public.llm_usage_events ORDER BY purpose") == [
        ("secretary_intent", "platform"),
        ("translation_inbound", "platform"),
        ("translation_outbound", "platform"),
    ]
