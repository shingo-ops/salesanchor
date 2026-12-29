"""OpenAI の API の前に出す移行（docs/handoff/ai-tenant-accounts/design.md §3-2・§3-3・便 B1）。実 PostgreSQL が必要。

専用の使い捨て DB を作り、本物の migration を本番と同じ順で流してから、今回の移行を流す。

見るもの: 2回流して同じ結果・前の CHECK の値が全部残る・新しい値が入り知らない値は断られる（落ちた決まりの名前まで）・
選択肢は3件だけ増え担当の表の行は変わらない・印は会社1と4だけ・会社が無い DB でも失敗しない・enabled=false を上書きしない。
"""

from __future__ import annotations

import asyncio
import os
import re
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest

ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")

pytestmark = pytest.mark.skipif(
    not ADMIN_PG_URL,
    reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / TEST_PG_URL 未設定)。",
)

_MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"
_BEFORE_BOOTSTRAP = (
    "20261017_130000_create_ai_reader_role.sql",
    "20261024_100100_create_ai_reader_cloud_role.sql",
    "20261024_100000_create_ai_cloud_meta.sql",
)
_AFTER_BOOTSTRAP = (
    "20260627_120000_add_tenant_features_table.sql",
    "20260921_110000_pipeline_tables_public.sql",
    "20260930_150000_create_llm_usage_events.sql",
    "20261103_120000_create_ai_job_assignments.sql",
    "20261111_120000_add_codex_secretary_choices.sql",
    "20261117_100100_add_llm_usage_tts_characters.sql",
    "20261223_100000_create_ai_job_tenant_assignments.sql",
    "20261225_100100_add_llm_usage_billed_to.sql",
)
_MIGRATION = "20261226_100000_add_openai_api_choices.sql"

_SDKS_BEFORE = {"google-genai", "google-generativeai", "codex-cli", "claude-code", "google-tts-rest"}
_PROVIDERS_BEFORE = {"gemini", "codex", "claude"}
_TRANSLATION_JOBS = ("translation_inbound", "translation_inbound_escalation", "translation_outbound")


def _url(dbname: str | None = None, *, driver: str = "postgresql") -> str:
    parts = urlsplit(ADMIN_PG_URL.replace("postgresql+asyncpg://", "postgresql://"))
    if dbname:
        parts = parts._replace(path="/" + dbname)
    return urlunsplit(parts._replace(scheme=driver))


def _run(conn, fname: str) -> None:
    conn.cursor().execute((_MIGRATIONS_DIR / fname).read_text("utf-8"))


def _rows(conn, sql: str, params=None) -> list:
    cur = conn.cursor()
    cur.execute(sql, params)
    return cur.fetchall()


@contextmanager
def _database(bootstrap_tenant: int, extra_tenants: tuple[int, ...] = ()):
    """今回の移行の前までを流した専用の DB。終わったら消す。"""
    import psycopg2
    from sqlalchemy.ext.asyncio import create_async_engine

    from tests.rls_bootstrap import bootstrap_tenant_schema
    from tests.role_catalog_lock import role_catalog_lock

    name = f"openai_choices_{uuid.uuid4().hex[:12]}"
    control = psycopg2.connect(_url())
    control.autocommit = True
    control.cursor().execute(f'CREATE DATABASE "{name}"')
    conn = None
    try:
        conn = psycopg2.connect(_url(name))
        conn.autocommit = True
        with role_catalog_lock():
            for fname in _BEFORE_BOOTSTRAP:
                _run(conn, fname)

        async def build():
            engine = create_async_engine(_url(name, driver="postgresql+asyncpg"))
            try:
                await bootstrap_tenant_schema(engine, bootstrap_tenant)
            finally:
                await engine.dispose()

        asyncio.run(build())
        for tenant_id in extra_tenants:
            conn.cursor().execute(
                "INSERT INTO public.tenants (id, tenant_code, tenant_name, company_name)"
                " VALUES (%s, %s, 'Test Tenant', 'Test Tenant') ON CONFLICT (id) DO NOTHING",
                (tenant_id, f"tenant_{tenant_id:03d}"),
            )
        for fname in _AFTER_BOOTSTRAP:
            _run(conn, fname)
        yield conn
    finally:
        if conn is not None:
            conn.close()
        control.cursor().execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        control.close()


@pytest.fixture()
def db():
    """会社1・4・5（と試験の土台の 999）がある DB。"""
    with _database(1, extra_tenants=(4, 5)) as conn:
        yield conn


def _check_values(conn, table: str, conname: str) -> set[str]:
    rows = _rows(
        conn,
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid = %s::regclass AND conname = %s",
        (f"public.{table}", conname),
    )
    assert len(rows) == 1, (conname, rows)
    return set(re.findall(r"'([^']+)'::text", rows[0][0]))


def _sdk_values(conn) -> set[str]:
    return _check_values(conn, "llm_usage_events", "llm_usage_events_sdk_check")


def _provider_values(conn) -> set[str]:
    return _check_values(conn, "ai_job_choices", "ai_job_choices_provider_check")


def _choices(conn) -> set[tuple]:
    return set(_rows(conn, "SELECT id, job_key, provider, model FROM public.ai_job_choices"))


def _assignments(conn) -> tuple[list, list]:
    return (
        _rows(conn, "SELECT * FROM public.ai_job_assignments ORDER BY job_key"),
        _rows(conn, "SELECT * FROM public.ai_job_tenant_assignments ORDER BY tenant_id, job_key"),
    )


def _marks(conn) -> list:
    return _rows(
        conn,
        "SELECT tenant_id, enabled FROM public.tenant_features WHERE feature_key = 'codex_subscription' ORDER BY tenant_id",
    )


def _snapshot(conn):
    return (
        _rows(
            conn,
            "SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid) FROM pg_constraint"
            " WHERE conrelid IN ('public.llm_usage_events'::regclass, 'public.ai_job_choices'::regclass)"
            " ORDER BY 1, 2",
        ),
        _choices(conn),
        _assignments(conn),
        _rows(conn, "SELECT * FROM public.tenant_features ORDER BY tenant_id, feature_key"),
    )


def test_runs_twice_with_same_result(db):
    _run(db, _MIGRATION)
    first = _snapshot(db)
    _run(db, _MIGRATION)
    assert _snapshot(db) == first


def test_rerun_of_earlier_migrations_keeps_new_values(db):
    """本番は配備のたびに移行を最初から流し直す。openai の行がある状態で古い移行が流れても、失敗せず値が残る。"""
    _run(db, _MIGRATION)
    db.cursor().execute(
        "INSERT INTO public.llm_usage_events (purpose, model, sdk)"
        " VALUES ('translation_inbound', 'gpt-5.6-terra', 'openai-rest')"
    )
    first = _snapshot(db)
    for fname in (*_AFTER_BOOTSTRAP, _MIGRATION):
        _run(db, fname)
    assert _snapshot(db) == first


def test_check_values_keep_old_and_add_only_new(db):
    assert _sdk_values(db) == _SDKS_BEFORE
    assert _provider_values(db) == _PROVIDERS_BEFORE
    _run(db, _MIGRATION)
    assert _sdk_values(db) == _SDKS_BEFORE | {"openai-rest"}
    assert _provider_values(db) == _PROVIDERS_BEFORE | {"openai"}


def test_new_values_are_accepted_and_unknown_are_rejected(db):
    from psycopg2 import errors

    _run(db, _MIGRATION)
    cur = db.cursor()
    usage = (
        "INSERT INTO public.llm_usage_events (purpose, model, sdk) VALUES ('translation_inbound', 'gpt-5.6-terra', %s)"
    )
    cur.execute(usage, ("openai-rest",))
    with pytest.raises(errors.CheckViolation) as sdk_error:
        cur.execute(usage, ("unknown-sdk",))
    assert sdk_error.value.diag.constraint_name == "llm_usage_events_sdk_check"

    choice = "INSERT INTO public.ai_job_choices (job_key, provider, model) VALUES ('translation_inbound', %s, 'm')"
    cur.execute(choice, ("openai",))
    with pytest.raises(errors.CheckViolation) as provider_error:
        cur.execute(choice, ("unknown-provider",))
    assert provider_error.value.diag.constraint_name == "ai_job_choices_provider_check"


def test_adds_exactly_three_choices_and_keeps_assignments(db):
    choices_before = _choices(db)
    assignments_before = _assignments(db)
    assert len(assignments_before[0]) == 5
    assert len(assignments_before[1]) == 6  # 会社1と4の翻訳3つ
    _run(db, _MIGRATION)
    added = _choices(db) - choices_before
    assert choices_before <= _choices(db)
    assert sorted(row[1:] for row in added) == [(job, "openai", "gpt-5.6-terra") for job in _TRANSLATION_JOBS]
    assert _assignments(db) == assignments_before


def test_mark_is_only_for_companies_1_and_4(db):
    assert _marks(db) == []
    _run(db, _MIGRATION)
    assert _marks(db) == [(1, True), (4, True)]


def test_disabled_mark_is_not_overwritten(db):
    db.cursor().execute("SELECT set_config('app.is_operator', 'true', false)")
    db.cursor().execute(
        "INSERT INTO public.tenant_features (tenant_id, feature_key, enabled) VALUES (1, 'codex_subscription', false)"
    )
    _run(db, _MIGRATION)
    _run(db, _MIGRATION)
    assert _marks(db) == [(1, False), (4, True)]


def test_database_without_companies_1_and_4():
    with _database(999) as conn:
        assert _rows(conn, "SELECT count(*) FROM public.tenants WHERE id IN (1, 4)") == [(0,)]
        _run(conn, _MIGRATION)
        _run(conn, _MIGRATION)
        assert _marks(conn) == []
        assert sum(1 for row in _choices(conn) if row[2] == "openai") == 3
