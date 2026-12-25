"""会社ごとの AI の鍵（docs/handoff/ai-tenant-accounts/design.md 便 A）。実 PostgreSQL が必要。

専用の使い捨て DB を作り、本物の migration と本物の会社のスキーマで確かめる。
アプリの接続は、RLS が効く役 salesanchor_app にする。鍵は全部作り物で、外へは何も送らない。

見るもの: RLS（A1）・共通の鍵に逃げない（A3）・使用の記録と予算（A4・A4b）・鍵の口（A8・A9・A10）・
全社の担当の画面の集計・migration を2回流せること。
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx
import pytest
from cryptography.fernet import Fernet
from google.genai import errors as genai_errors
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.services import ai_credentials, encryption, gemini_route, message_translator
from app.services.translation_errors import TranslationFailure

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
_MODEL = "gemini-3.5-flash-lite"
_ENV_KEY = "ENV-SHARED-KEY-MARKER-0000000000"
_KEY_1 = "TENANT-ONE-KEY-MARKER-1111111111"
_KEY_4 = "TENANT-FOUR-KEY-MARKER-444444444"
_BODY_MARK = "GOOGLE-RESPONSE-BODY-MARKER"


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

    from tests.rls_bootstrap import _apply_migration_on_conn, bootstrap_tenant_schema

    name = f"ai_credentials_{uuid.uuid4().hex[:12]}"
    control = psycopg2.connect(ADMIN_PG_URL.replace("postgresql+asyncpg://", "postgresql://"))
    control.autocommit = True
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
        for fname in _BEFORE_BOOTSTRAP:
            cur.execute((_MIGRATIONS_DIR / fname).read_text("utf-8"))
        admin_engine = create_async_engine(_url(name))
        await bootstrap_tenant_schema(admin_engine, 1)
        async with admin_engine.begin() as conn:
            await _apply_migration_on_conn(
                conn, "20260604_220000_create_translation_glossary.sql", schema_name="tenant_001"
            )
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
        for schema in ("public", "tenant_001"):
            cur.execute(f"GRANT USAGE ON SCHEMA {schema} TO {_APP_ROLE}")
            cur.execute(f"GRANT ALL ON ALL TABLES IN SCHEMA {schema} TO {_APP_ROLE}")
            cur.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO {_APP_ROLE}")
        sync.close()

        app_engine = create_async_engine(_url(name), connect_args={"server_settings": {"role": _APP_ROLE}})
        app_factory = async_sessionmaker(app_engine, expire_on_commit=False)
        built = _Env(app_factory, async_sessionmaker(admin_engine, expire_on_commit=False), name)
        built.migration_grants = migration_grants
        monkeypatch.setattr("app.database.AsyncSessionLocal", app_factory)
        monkeypatch.setenv("GEMINI_API_KEY", _ENV_KEY)
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        monkeypatch.delenv("GEMINI_PROXY_URL", raising=False)
        monkeypatch.setenv("METADATA_FERNET_KEY", Fernet.generate_key().decode())
        encryption.reset_cache()
        gemini_route.reset_state()
        monkeypatch.setattr(gemini_route, "_count_switch", lambda *_a: None)
        await built.run(
            "INSERT INTO public.tenants (id, tenant_code, tenant_name, company_name)"
            " VALUES (4, 'tenant_004', 'Test Four', 'Test Four') ON CONFLICT (id) DO NOTHING"
        )
        await built.run(
            "INSERT INTO public.tenant_llm_budgets (tenant_id, monthly_budget_usd, current_month_usd, last_reset_at)"
            " VALUES (1, 10, 3, timestamptz '2000-01-01') ON CONFLICT (tenant_id) DO UPDATE"
            " SET monthly_budget_usd = 10, current_month_usd = 3, last_reset_at = timestamptz '2000-01-01'"
        )
        await built.run("INSERT INTO tenant_001.leads (id, customer_name) VALUES (1, 'lead-a')")
        await built.run(
            "INSERT INTO tenant_001.meta_messages (lead_id, sender_id, message_id, message_text, direction)"
            " VALUES (1, 's', 'in-1', 'Do you have it in stock?', 'inbound')"
        )
        yield built
    finally:
        encryption.reset_cache()
        gemini_route.reset_state()
        if built is not None:
            for s in built.sessions:
                await s.close()
        for engine in (app_engine, admin_engine):
            if engine is not None:
                await engine.dispose()
        control.cursor().execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        control.close()


async def _save(env: _Env, key: str = _KEY_1, tenant_id: int = 1) -> None:
    s = await env.session(tenant_id)
    await ai_credentials.save_key(s, tenant_id, "gemini", key, None)
    await s.commit()


def _api_error(code: int, status: str, message: str, reason: str | None = None):
    error = {"code": code, "status": status, "message": message}
    if reason:
        error["details"] = [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason}]
    return genai_errors.APIError(code, {"error": error})


def _location_error():
    return _api_error(400, "FAILED_PRECONDITION", f"User location is not supported for the API use. {_BODY_MARK}")


def _ok_answer(translated: str = "訳した文", confidence: float = 0.95):
    response = type("R", (), {})()
    response.text = json.dumps({"translated_text": translated, "confidence": confidence, "original_language": "en"})
    usage = type("U", (), {})()
    usage.prompt_token_count = 100
    usage.candidates_token_count = 20
    response.usage_metadata = usage
    return response


class _Google:
    """google.genai.Client の代わり。渡った鍵を全部覚え、用意した返事を順に返す。"""

    def __init__(self, monkeypatch, *answers, models_answers=()):
        self.keys: list[str | None] = []
        self.proxied: list[bool] = []
        self.models_asked: list[str] = []
        self.in_transaction: list[bool] = []
        self.session: AsyncSession | None = None
        self.answers = list(answers) or [_ok_answer()]
        self.models_answers = list(models_answers) or [None]
        google = self

        def _next(answers):
            return answers.pop(0) if len(answers) > 1 else answers[0]

        class _Models:
            async def generate_content(self, **_kwargs):
                answer = _next(google.answers)
                if isinstance(answer, BaseException):
                    raise answer
                return answer

            async def get(self, *, model):
                google.models_asked.append(model)
                if google.session is not None:
                    google.in_transaction.append(google.session.in_transaction())
                answer = _next(google.models_answers)
                if callable(answer):
                    return await answer()
                if isinstance(answer, BaseException):
                    raise answer
                return object()

        class _Client:
            def __init__(self, *, api_key=None, http_options=None):
                google.keys.append(api_key)
                google.proxied.append(http_options is not None)
                self.aio = type("A", (), {})()
                self.aio.models = _Models()

        monkeypatch.setattr("google.genai.Client", _Client)


async def _inbound(env: _Env, tenant_id: int = 1, message_id: str = "in-1", body: str = "Do you have it in stock?"):
    s = await env.session(tenant_id)
    return await message_translator.translate_inbound(
        s, tenant_id, "tenant_001.message_translations", message_id, body
    )


async def _outbound(env: _Env):
    s = await env.session(1)
    return await message_translator.generate_outbound_draft(
        s, 1, "tenant_001.outbound_translation_drafts", 1, "在庫はあります"
    )


async def _ledger(env: _Env) -> list[tuple]:
    return await env.run(
        "SELECT purpose, billed_to, outcome, error_code, cost_usd IS NULL, sdk, tenant_id"
        " FROM public.llm_usage_events ORDER BY occurred_at, purpose"
    )


async def _budget(env: _Env) -> list[tuple]:
    return await env.run(
        "SELECT monthly_budget_usd, current_month_usd, last_reset_at FROM public.tenant_llm_budgets WHERE tenant_id = 1"
    )


# ---- 表（A1・migration） ----------------------------------------------------------


async def test_a1_two_companies_and_rls(env):
    await _save(env, _KEY_1, 1)
    await _save(env, _KEY_4, 4)

    s1 = await env.session(1)
    assert await ai_credentials.get_tenant_api_key(s1, 1, "gemini") == _KEY_1
    assert (await s1.execute(text("SELECT tenant_id FROM public.tenant_ai_credentials"))).fetchall() == [(1,)]
    s4 = await env.session(4)
    assert await ai_credentials.get_tenant_api_key(s4, 4, "gemini") == _KEY_4
    n = await s4.execute(text("SELECT count(*) FROM public.tenant_ai_credentials WHERE tenant_id = 1"))
    assert n.scalar() == 0

    stored = await env.run("SELECT api_key_encrypted FROM public.tenant_ai_credentials ORDER BY tenant_id")
    assert _KEY_1 not in stored[0][0] and _KEY_4 not in stored[1][0]
    assert await env.run(
        "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE oid = 'public.tenant_ai_credentials'::regclass"
    ) == [(True, True)]
    assert env.migration_grants == (True, True, True, True)


@pytest.mark.parametrize("context", [None, 4])
async def test_a1_wrong_context_raises_instead_of_looking_empty(env, context):
    await _save(env)
    s = await env.session(context)
    with pytest.raises(RuntimeError):
        await ai_credentials.get_tenant_api_key(s, 1, "gemini")
    with pytest.raises(RuntimeError):
        await ai_credentials.list_status(s, 1)


async def test_app_role_cannot_write_other_company(env):
    from sqlalchemy.exc import DBAPIError

    s = await env.session(1)
    with pytest.raises(DBAPIError):
        await ai_credentials.save_key(s, 4, "gemini", _KEY_4, None)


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
    with pytest.raises(IntegrityError):
        await env.run("UPDATE public.llm_usage_events SET billed_to = 'x'" " WHERE false") or await env.run(
            "INSERT INTO public.llm_usage_events (purpose, model, sdk, billed_to)"
            " VALUES ('translation_inbound', 'm', 'google-genai', 'other')"
        )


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
    await _save(env)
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


async def test_save_overwrites_and_status_shows_last_four_only(env):
    await _save(env, _KEY_1)
    await _save(env, "REPLACED-KEY-ABCDEFGHIJKLMN-WXYZ")
    s = await env.session(1)
    status = (await ai_credentials.list_status(s, 1))["gemini"]
    assert status.hint == "WXYZ"
    assert status.verified_at is not None and status.updated_at is not None
    assert await ai_credentials.get_tenant_api_key(s, 1, "gemini") == "REPLACED-KEY-ABCDEFGHIJKLMN-WXYZ"
    await ai_credentials.delete_key(s, 1, "gemini")
    await s.commit()
    s = await env.session(1)
    assert await ai_credentials.list_status(s, 1) == {}
    assert await ai_credentials.get_tenant_api_key(s, 1, "gemini") is None


@pytest.mark.parametrize(
    "raw",
    [
        "short-key",
        "x" * 513,
        "has space inside the key 123456",
        "line\nbreak-inside-the-key-123456",
        "日本語の鍵日本語の鍵日本語の鍵日本語の鍵日本語の鍵",
        "tab\tinside-the-key-12345678901",
        "",
    ],
)
def test_key_format_rejects(raw):
    with pytest.raises(ai_credentials.InvalidKeyFormat) as err:
        ai_credentials.normalize_key(raw)
    assert not raw or raw not in str(err.value)


def test_key_format_strips_outer_whitespace():
    assert ai_credentials.normalize_key(f"  \n{_KEY_1}\r\n ") == _KEY_1


# ---- 会社の鍵で訳す（A2・A4） -----------------------------------------------------


async def test_company_key_is_the_only_key_across_retry_and_route_switch(env, monkeypatch):
    """道の切り替えと取り直しを全部通し、Client に渡った鍵を全部集めて比べる。共通の鍵は1回も渡らない。"""
    await _save(env)
    google = _Google(monkeypatch, _location_error(), _ok_answer("下訳", 0.1), _ok_answer("上訳", 0.99))
    # 取り直しの担当を、受信と違うモデルにする
    await env.run(
        "UPDATE public.ai_job_assignments SET choice_id = (SELECT id FROM public.ai_job_choices"
        " WHERE job_key = 'translation_inbound_escalation' AND provider = 'gemini' AND model <> :m ORDER BY id LIMIT 1)"
        " WHERE job_key = 'translation_inbound_escalation'",
        {"m": _MODEL},
    )
    await env.run("DELETE FROM public.ai_job_tenant_assignments WHERE tenant_id = 1")
    before = await _budget(env)

    result = await _inbound(env)

    assert result.translated_text == "上訳"
    assert len(google.keys) >= 3  # 1つ目の道・もう一方の道・取り直し
    assert set(google.keys) == {_KEY_1}
    assert True in google.proxied and False in google.proxied
    assert await _ledger(env) == [
        ("translation_inbound", "tenant", "ok", None, True, "google-genai", 1),
        ("translation_inbound_escalation", "tenant", "ok", None, True, "google-genai", 1),
    ]
    assert await env.run("SELECT sum(prompt_tokens) FROM public.llm_usage_events") == [(200,)]
    assert await _budget(env) == before


async def test_company_key_ignores_budget_stop(env, monkeypatch):
    await _save(env)
    await env.run("UPDATE public.tenant_llm_budgets SET current_month_usd = 999, last_reset_at = now() WHERE tenant_id = 1")
    google = _Google(monkeypatch)
    before = await _budget(env)
    draft_id, result = await _outbound(env)
    assert draft_id and result.translated_text == "訳した文"
    assert google.keys == [_KEY_1]
    assert await _ledger(env) == [("translation_outbound", "tenant", "ok", None, True, "google-genai", 1)]
    assert await _budget(env) == before


async def test_without_company_key_platform_is_billed_as_before(env, monkeypatch):
    google = _Google(monkeypatch)
    await _inbound(env)
    assert google.keys == [_ENV_KEY]
    assert await _ledger(env) == [("translation_inbound", "platform", None or "ok", None, False, "google-genai", 1)]
    budget = await _budget(env)
    assert budget[0][2].year > 2000  # 月の切り替えも今と同じに動く


# ---- 失敗（A3・A4b） --------------------------------------------------------------

_FAILURES = {
    # 名前: (Gemini の例外か返事, 画面への合図, 使用の記録の値)
    "invalid_key": (
        _api_error(400, "INVALID_ARGUMENT", f"API key not valid. {_BODY_MARK}", "API_KEY_INVALID"),
        "translation_key_rejected",
        "auth_failed",
    ),
    "401": (_api_error(401, "UNAUTHENTICATED", _BODY_MARK), "translation_key_rejected", "auth_failed"),
    "403": (_api_error(403, "PERMISSION_DENIED", _BODY_MARK), "translation_key_rejected", "auth_failed"),
    "429": (_api_error(429, "RESOURCE_EXHAUSTED", _BODY_MARK), "translation_quota", "rate_limited"),
    "400": (_api_error(400, "INVALID_ARGUMENT", _BODY_MARK), "translation_failed", "http_error"),
    "503": (_api_error(503, "UNAVAILABLE", _BODY_MARK), "translation_failed", "http_error"),
    "read_timeout": (httpx.ReadTimeout(f"{_BODY_MARK} {_KEY_1}"), "translation_failed", "timeout"),
    "asyncio_timeout": (TimeoutError(), "translation_failed", "timeout"),
    "connect_error": (httpx.ConnectError(f"{_BODY_MARK} {_KEY_1}"), "translation_failed", "http_error"),
    "tool_error": (ValueError(f"Illegal header value {_KEY_1} {_BODY_MARK}"), "translation_failed", "http_error"),
    "empty": (type("R", (), {"text": "", "usage_metadata": None})(), "translation_failed", "unreadable"),
    "blank_translation": (_ok_answer(""), "translation_failed", "unreadable"),
    "not_a_dict": (
        type("R", (), {"text": json.dumps([_BODY_MARK]), "usage_metadata": None})(),
        "translation_failed",
        "unreadable",
    ),
}


def _all_log_text(caplog) -> str:
    formatter = logging.Formatter("%(levelname)s %(name)s %(message)s")
    return "\n".join(formatter.format(r) + repr(r.args) for r in caplog.records)


@pytest.mark.parametrize("call", [_inbound, _outbound])
@pytest.mark.parametrize("failure", sorted(_FAILURES))
async def test_company_key_failures(env, monkeypatch, caplog, call, failure):
    answer, code, ledger_code = _FAILURES[failure]
    await _save(env)
    google = _Google(monkeypatch, answer)
    before = await _budget(env)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(TranslationFailure) as err:
            await call(env)
    assert err.value.code == code
    assert not err.value.retryable
    assert _ENV_KEY not in google.keys and set(google.keys) == {_KEY_1}
    purpose = "translation_inbound" if call is _inbound else "translation_outbound"
    assert await _ledger(env) == [(purpose, "tenant", "failed", ledger_code, True, "google-genai", 1)]
    assert await _budget(env) == before
    logs = _all_log_text(caplog)
    assert _BODY_MARK not in logs and _KEY_1 not in logs and _ENV_KEY not in logs
    assert err.value.__context__ is None and err.value.__cause__ is None


@pytest.mark.parametrize("stored", ["undecryptable", "bad_format"])
async def test_company_key_unusable_never_uses_shared_key(env, monkeypatch, stored):
    await _save(env)
    value = "not-a-fernet-token" if stored == "undecryptable" else encryption.encrypt("has a space inside 1234567890")
    await env.run("UPDATE public.tenant_ai_credentials SET api_key_encrypted = :v", {"v": value})
    google = _Google(monkeypatch)
    for call in (_inbound, _outbound):
        with pytest.raises(TranslationFailure) as err:
            await call(env)
        assert err.value.code == "translation_key_rejected"
    assert google.keys == []
    assert [r[1:5] for r in await _ledger(env)] == [("tenant", "failed", "auth_failed", True)] * 2


@pytest.mark.parametrize("context", [None, 4])
async def test_wrong_context_never_uses_shared_key(env, monkeypatch, context):
    await _save(env)
    google = _Google(monkeypatch)
    s = await env.session(context)
    with pytest.raises(RuntimeError):
        await message_translator.translate_inbound(s, 1, "tenant_001.message_translations", "in-1", "hello there")
    assert google.keys == []
    assert await _ledger(env) == []


async def test_route_switch_log_has_no_body_or_key(env, monkeypatch, caplog):
    await _save(env)
    second = _api_error(500, "INTERNAL", f"{_BODY_MARK} {_KEY_1}")
    google = _Google(monkeypatch, _location_error(), second)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(TranslationFailure):
            await _inbound(env)
    logs = _all_log_text(caplog)
    assert "道を切り替えます" in logs
    assert _BODY_MARK not in logs and _KEY_1 not in logs
    assert google.keys == [_KEY_1, _KEY_1]


async def test_unparsable_answer_is_not_logged_for_company_key(env, monkeypatch, caplog):
    await _save(env)
    raw = type("R", (), {"text": f"plain {_BODY_MARK}", "usage_metadata": None})()
    _Google(monkeypatch, raw)
    with caplog.at_level(logging.DEBUG):
        result = await _inbound(env)
    assert result.translated_text == f"plain {_BODY_MARK}"  # 読めない形の扱いは共通の鍵と同じ
    assert _BODY_MARK not in _all_log_text(caplog)


# ---- 全社の担当の画面の集計 --------------------------------------------------------


async def test_company_key_failure_does_not_mark_global_row(env, monkeypatch):
    from app.routers import super_admin_ai_jobs as ai_jobs

    _Google(monkeypatch)
    await _inbound(env)  # 共通の鍵の成功
    await _save(env)
    async with env.admin() as s:
        before = await ai_jobs._usage_stats(s, "translation_inbound", "gemini")
    _Google(monkeypatch, _api_error(401, "UNAUTHENTICATED", "x"))
    await env.run("DELETE FROM tenant_001.message_translations")
    with pytest.raises(TranslationFailure):
        await _inbound(env)
    async with env.admin() as s:
        after = await ai_jobs._usage_stats(s, "translation_inbound", "gemini")
    assert after == before
    assert ai_jobs._login_state("gemini", after["newest_error_code"], True, None) == (True, None)
    # 会社ごとの行には会社の鍵の失敗が出る
    async with env.admin() as s:
        tenant = await ai_jobs._tenant_usage_stats(s, 1, "gemini")
    assert tenant["newest_error_code"] == "auth_failed"


# ---- 鍵の確かめ（A8） -------------------------------------------------------------

_VERIFY = {
    "ok": (None, "ok"),
    "401": (_api_error(401, "UNAUTHENTICATED", "x"), "key_rejected"),
    "403": (_api_error(403, "PERMISSION_DENIED", "x"), "key_rejected"),
    "400_invalid": (_api_error(400, "INVALID_ARGUMENT", "x", "API_KEY_INVALID"), "key_rejected"),
    "404": (_api_error(404, "NOT_FOUND", "x"), "model_unavailable"),
    "400_other": (_api_error(400, "INVALID_ARGUMENT", "x"), "verify_unreachable"),
    "429": (_api_error(429, "RESOURCE_EXHAUSTED", "x"), "verify_unreachable"),
    "500": (_api_error(500, "INTERNAL", "x"), "verify_unreachable"),
    "timeout": (httpx.ReadTimeout("x"), "verify_unreachable"),
    "tool_error": (ValueError(f"Illegal header value {_KEY_1}"), "verify_unreachable"),
}


@pytest.mark.parametrize("name", sorted(_VERIFY))
async def test_verify_results(env, monkeypatch, caplog, name):
    answer, expected = _VERIFY[name]
    google = _Google(monkeypatch, models_answers=[answer])
    with caplog.at_level(logging.DEBUG):
        assert await ai_credentials.verify_key("gemini", _KEY_1, _MODEL) == expected
    assert google.keys == [_KEY_1]
    assert google.models_asked == [_MODEL]
    assert _KEY_1 not in _all_log_text(caplog)


@pytest.mark.parametrize(
    ("second", "expected"),
    [(None, "ok"), (_location_error(), "verify_unreachable"), (httpx.ConnectError("x"), "verify_unreachable")],
)
async def test_verify_tries_other_route_once_with_same_key(env, monkeypatch, second, expected):
    google = _Google(monkeypatch, models_answers=[_location_error(), second])
    assert await ai_credentials.verify_key("gemini", _KEY_1, _MODEL) == expected
    assert google.keys == [_KEY_1, _KEY_1]
    assert google.proxied == [False, True]


async def test_verify_is_bounded_in_time(env, monkeypatch):
    assert ai_credentials.VERIFY_TOTAL_SECONDS == 20 and ai_credentials.VERIFY_ROUTE_SECONDS == 8

    async def _hang():
        await asyncio.sleep(30)

    monkeypatch.setattr(ai_credentials, "VERIFY_ROUTE_SECONDS", 0.05)
    _Google(monkeypatch, models_answers=[_hang])
    loop = asyncio.get_running_loop()
    started = loop.time()
    assert await ai_credentials.verify_key("gemini", _KEY_1, _MODEL) == "verify_unreachable"
    assert loop.time() - started < 5


async def test_verify_model_is_company_model_or_global_gemini(env):
    s = await env.session(1)
    assert await ai_credentials.gemini_verify_model(s, 1) == _MODEL
    other = (
        await env.run(
            "SELECT id, model FROM public.ai_job_choices WHERE job_key = 'translation_inbound'"
            " AND provider = 'gemini' AND model <> :m ORDER BY id LIMIT 1",
            {"m": _MODEL},
        )
    )[0]
    await env.run(
        "INSERT INTO public.ai_job_tenant_assignments (tenant_id, job_key, choice_id)"
        " VALUES (1, 'translation_inbound', :c)"
        " ON CONFLICT (tenant_id, job_key) DO UPDATE SET choice_id = :c",
        {"c": other[0]},
    )
    assert await ai_credentials.gemini_verify_model(s, 1) == other[1]
    await env.run(
        "UPDATE public.ai_job_tenant_assignments SET choice_id = (SELECT id FROM public.ai_job_choices"
        " WHERE job_key = 'translation_inbound' AND provider = 'codex' LIMIT 1)"
        " WHERE tenant_id = 1 AND job_key = 'translation_inbound'"
    )
    assert await ai_credentials.gemini_verify_model(s, 1) == _MODEL


# ---- 口（A8・A9・A10） ------------------------------------------------------------

_BASE = "/api/v1/integrations/ai"
_PUT = f"{_BASE}/keys/gemini"


class _Api:
    def __init__(self, client, env):
        self.client = client
        self.env = env
        self.system_keys: set[str] = {"owner"}
        self.sessions: list[AsyncSession] = []
        self.texts: list[str] = []

    async def call(self, method: str, path: str, **kwargs):
        response = await self.client.request(method, path, **kwargs)
        self.texts.append(response.text + repr(dict(response.headers)))
        return response


@pytest.fixture()
async def api(env, monkeypatch):
    """本物の app。DB は使い捨て・利用者と権限だけ差し替える。"""
    from app.auth import dependencies as deps
    from app.database import get_db
    from app.main import app
    from app.routers import ai_accounts

    await env.run(
        "INSERT INTO public.users (id, tenant_id, username, email, full_name, role)"
        " VALUES (901, 1, 'u901', 'u901@example.test', 'U', 'admin') ON CONFLICT (id) DO NOTHING"
    )
    user = type("U", (), {"id": 901, "tenant_id": 1, "email": "u901@example.test", "is_super_admin": False})()
    holder: dict = {}

    async def _db():
        async with env.factory() as s:
            holder["api"].sessions.append(s)
            yield s

    async def _tenant(db: AsyncSession = deps.Depends(_db)):
        await deps.set_tenant_context(db, 1)
        return 1

    async def _system_keys(_db, _user_id):
        return set(holder["api"].system_keys)

    async def _perms(_db, _tenant_id, _user_id):
        return {"erp.view"}

    monkeypatch.setattr(deps, "get_user_system_keys", _system_keys)
    # 画面向けの can_manage は router が名前で取り込んだ参照を使うので、そちらも差し替える
    monkeypatch.setattr(ai_accounts, "get_user_system_keys", _system_keys)
    monkeypatch.setattr(deps, "load_user_permissions", _perms)
    saved = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[deps.get_current_user] = lambda: user

    async def _current_tenant(db: AsyncSession = deps.Depends(get_db)):
        await deps.set_tenant_context(db, 1)
        return 1

    app.dependency_overrides[deps.get_current_tenant] = _current_tenant
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            holder["api"] = _Api(client, env)
            yield holder["api"]
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


async def _audit(env: _Env) -> list[tuple]:
    return await env.run(
        "SELECT action, table_name, user_id, old_data::text, new_data::text FROM tenant_001.audit_logs"
        " WHERE table_name = 'tenant_ai_credentials' ORDER BY id"
    )


async def test_api_register_read_test_delete(api, env, monkeypatch, caplog):
    google = _Google(monkeypatch)
    with caplog.at_level(logging.DEBUG):
        got = await api.call("GET", _BASE)
        assert got.status_code == 200, got.text
        assert got.json() == {
            "translation": {"provider": "gemini", "model": _MODEL},
            "gemini": {"source": "shared", "hint": None, "verified_at": None, "updated_at": None},
            "can_manage": True,
        }
        assert got.headers["cache-control"] == "no-store"

        put = await api.call("PUT", _PUT, json={"api_key": f"  {_KEY_1}\n"})
        assert put.status_code == 200, put.text
        assert put.headers["cache-control"] == "no-store"
        assert put.json()["gemini"]["source"] == "own"
        assert put.json()["gemini"]["hint"] == _KEY_1[-4:]
        assert google.keys == [_KEY_1]

        tested = await api.call("POST", f"{_PUT}/test")
        assert tested.status_code == 200, tested.text
        assert google.keys == [_KEY_1, _KEY_1]

        again = await api.call("PUT", _PUT, json={"api_key": _KEY_4})
        assert again.status_code == 200

        deleted = await api.call("DELETE", _PUT)
        assert deleted.status_code == 200, deleted.text
        assert deleted.json()["gemini"]["source"] == "shared"

    assert [(r[0], r[2]) for r in await _audit(env)] == [("create", 901), ("update", 901), ("delete", 901)]
    everything = "\n".join(api.texts) + _all_log_text(caplog) + repr(await _audit(env))
    for secret in (_KEY_1, _KEY_4, _ENV_KEY):
        assert secret not in everything


async def test_api_verification_runs_outside_a_transaction(api, env, monkeypatch):
    google = _Google(monkeypatch)

    async def _spy():
        google.in_transaction.extend(s.in_transaction() for s in api.sessions[-1:])
        return object()

    google.models_answers = [_spy]
    assert (await api.call("PUT", _PUT, json={"api_key": _KEY_1})).status_code == 200
    assert (await api.call("POST", f"{_PUT}/test")).status_code == 200
    assert google.in_transaction == [False, False]


@pytest.mark.parametrize(
    ("answer", "status", "code"),
    [
        (_api_error(401, "UNAUTHENTICATED", _BODY_MARK), 422, "key_rejected"),
        (_api_error(404, "NOT_FOUND", _BODY_MARK), 422, "model_unavailable"),
        (_api_error(503, "UNAVAILABLE", _BODY_MARK), 503, "verify_unreachable"),
        (ValueError(f"Illegal header value {_KEY_4}"), 503, "verify_unreachable"),
    ],
)
async def test_api_failed_verification_keeps_previous_key(api, env, monkeypatch, caplog, answer, status, code):
    await _save(env, _KEY_1)
    stored = await env.run("SELECT api_key_encrypted, verified_at FROM public.tenant_ai_credentials")
    _Google(monkeypatch, models_answers=[answer])
    with caplog.at_level(logging.DEBUG):
        response = await api.call("PUT", _PUT, json={"api_key": _KEY_4})
    assert (response.status_code, response.json()) == (status, {"detail": {"code": code}})
    assert response.headers["cache-control"] == "no-store"
    assert await env.run("SELECT api_key_encrypted, verified_at FROM public.tenant_ai_credentials") == stored
    assert await _audit(env) == []
    everything = "\n".join(api.texts) + _all_log_text(caplog)
    assert _KEY_4 not in everything and _BODY_MARK not in everything


@pytest.mark.parametrize(
    "request_kwargs",
    [
        {"json": {"api_key": "MARK-SECRET has spaces 123456789"}},
        {"json": {"api_key": "MARK-SECRET-with\nnewline-123456789"}},
        {"json": {"api_key": "MARK-SECRET-日本語-12345678901234"}},
        {"json": {"api_key": "MARK-SECRET"}},
        {"json": {"api_key": ["MARK-SECRET-1234567890123456"]}},
        {"json": {"key": "MARK-SECRET-1234567890123456"}},
        {"json": "MARK-SECRET-1234567890123456"},
        {"content": b'{"api_key": "MARK-SECRET-1234567890', "headers": {"content-type": "application/json"}},
        {"content": b"\xff\xfeMARK-SECRET"},
        {"content": b'{"api_key": "MARK-SECRET' + b"x" * 5000 + b'"}'},
    ],
)
async def test_api_bad_input_is_never_echoed(api, env, monkeypatch, caplog, request_kwargs):
    google = _Google(monkeypatch)
    with caplog.at_level(logging.DEBUG):
        response = await api.call("PUT", _PUT, **request_kwargs)
    assert (response.status_code, response.json()) == (422, {"detail": {"code": "invalid_key_format"}})
    assert response.headers["cache-control"] == "no-store"
    assert "MARK-SECRET" not in "\n".join(api.texts) + _all_log_text(caplog)
    assert google.keys == []
    assert await env.run("SELECT count(*) FROM public.tenant_ai_credentials") == [(0,)]


async def test_api_test_without_or_with_broken_saved_key(api, env, monkeypatch):
    google = _Google(monkeypatch)
    missing = await api.call("POST", f"{_PUT}/test")
    assert (missing.status_code, missing.json()) == (404, {"detail": {"code": "key_missing"}})
    await _save(env)
    await env.run("UPDATE public.tenant_ai_credentials SET api_key_encrypted = 'broken'")
    broken = await api.call("POST", f"{_PUT}/test")
    assert (broken.status_code, broken.json()) == (422, {"detail": {"code": "key_rejected"}})
    assert google.keys == []
    # 壊れた登録も画面には「自社の鍵」と出て、消せる
    got = (await api.call("GET", _BASE)).json()
    assert (got["gemini"]["source"], got["gemini"]["hint"]) == ("own", None)
    assert (await api.call("DELETE", _PUT)).status_code == 200


@pytest.mark.parametrize("provider", ["openai", "claude", "codex"])
async def test_api_only_gemini_in_this_step(api, monkeypatch, provider):
    google = _Google(monkeypatch)
    for method, suffix, kwargs in (
        ("PUT", "", {"json": {"api_key": _KEY_1}}),
        ("DELETE", "", {}),
        ("POST", "/test", {}),
    ):
        response = await api.call(method, f"{_BASE}/keys/{provider}{suffix}", **kwargs)
        assert (response.status_code, response.json()) == (404, {"detail": {"code": "not_found"}})
    assert google.keys == []


async def test_api_a10_general_user_is_forbidden(api, env, monkeypatch):
    await _save(env)
    google = _Google(monkeypatch)
    api.system_keys = {"sales"}
    for method, path, kwargs in (
        ("PUT", _PUT, {"json": {"api_key": _KEY_4}}),
        ("DELETE", _PUT, {}),
        ("POST", f"{_PUT}/test", {}),
    ):
        assert (await api.call(method, path, **kwargs)).status_code == 403
    got = await api.call("GET", _BASE)
    assert got.status_code == 200 and got.json()["can_manage"] is False
    assert google.keys == []
    assert await env.run("SELECT count(*) FROM public.tenant_ai_credentials") == [(1,)]


async def test_api_rate_limit_is_ten_per_minute_per_company(api, monkeypatch):
    counts: dict[str, int] = {}

    class _Redis:
        async def incr(self, key):
            counts[key] = counts.get(key, 0) + 1
            return counts[key]

        async def expire(self, *_a):
            return True

    from app.routers import ai_accounts

    real = ai_accounts._check_rate_limit

    async def _only_company_bucket(identifier, limit, window_sec):
        monkeypatch.setattr("app.cache.get_redis", lambda: _Redis())
        try:
            return await real(identifier, limit, window_sec)
        finally:
            monkeypatch.setattr("app.cache.get_redis", lambda: None)

    monkeypatch.setattr(ai_accounts, "_check_rate_limit", _only_company_bucket)
    monkeypatch.setattr("app.middleware.rate_limit.time.time", lambda: 6000.0)
    _Google(monkeypatch)
    for i in range(10):
        response = await api.call("PUT" if i % 2 == 0 else "POST", _PUT if i % 2 == 0 else f"{_PUT}/test",
                                  json={"api_key": _KEY_1})
        assert response.status_code == 200, response.text
    over = await api.call("PUT", _PUT, json={"api_key": _KEY_1})
    assert (over.status_code, over.json()) == (429, {"detail": {"code": "rate_limited"}})
    assert (await api.call("DELETE", _PUT)).status_code == 200  # 消すのは数えない


async def test_openapi_has_the_routes():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "get" in paths[_BASE]
    assert set(paths[f"{_BASE}/keys/{{provider}}"]) >= {"put", "delete"}
    assert "post" in paths[f"{_BASE}/keys/{{provider}}/test"]
