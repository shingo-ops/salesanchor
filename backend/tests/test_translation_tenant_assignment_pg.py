"""受信箱の翻訳を会社ごとの担当で分ける（inbox-translation-chatgpt 便2b）。実 PostgreSQL が必要。

専用の使い捨て DB を作り、本物の migration と本物の会社のスキーマで、受け口の関数を直接呼ぶ。
容器と Gemini は差し替える。文は全部作り物。

見るもの: 担当の読み分け（K4）・失敗の番号と合図と記録（K5）・容器へ渡す向き・相手の文の選び方・
取引を開いたまま待たないこと・会社ごとの切り替えと履歴（K8）。
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from unittest.mock import AsyncMock
from urllib.parse import urlsplit, urlunsplit

import httpx
import pytest
from fastapi import HTTPException

# 下で httpx.AsyncClient を差し替えるので、先に読み込んでおく（読み込みの時に AsyncClient を継承するため）
from google.genai import types as _genai_types  # noqa: F401
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.dependencies import set_tenant_context
from app.routers import leads as leads_router
from app.routers import translation as translation_router
from app.services import codex_agent
from app.services.ai_assignment import (
    AiAssignment,
    AiChoiceMismatch,
    AiJobNotFound,
    change_tenant_translation,
    get_ai_assignment,
    list_ai_job_history,
    list_tenant_translations,
)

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
_AFTER_BOOTSTRAP = (
    "20260921_110000_pipeline_tables_public.sql",
    "20260930_150000_create_llm_usage_events.sql",
    "20261103_120000_create_ai_job_assignments.sql",
    "20261111_120000_add_codex_secretary_choices.sql",
    "20261117_100100_add_llm_usage_tts_characters.sql",
    "20261223_100000_create_ai_job_tenant_assignments.sql",
    "20261225_100000_create_tenant_ai_credentials.sql",
    "20261225_100100_add_llm_usage_billed_to.sql",
    "20260627_120000_add_tenant_features_table.sql",
    "20261226_100000_add_openai_api_choices.sql",
    "20261228_100000_allow_secretary_tenant_assignment.sql",
    "20261231_100000_add_ai_job_choice_added_by.sql",
)
_GEMINI_MODEL = "gemini-3.5-flash-lite"
_CODEX_MODEL = "gpt-5.6-terra"
_META = "tenant_001.meta_messages"


def _url(dbname: str, *, driver: str = "postgresql+asyncpg") -> str:
    parts = urlsplit(ADMIN_PG_URL.replace("postgresql+asyncpg://", "postgresql://"))
    return urlunsplit(parts._replace(scheme=driver, path="/" + dbname))


class _Env:
    def __init__(self, factory):
        self.factory = factory
        self.sessions: list[AsyncSession] = []

    def session(self) -> AsyncSession:
        s = self.factory()
        self.sessions.append(s)
        return s

    async def run(self, sql: str, params: dict | None = None) -> list:
        async with self.factory() as s:
            result = await s.execute(text(sql), params or {})
            rows = result.fetchall() if result.returns_rows else []
            await s.commit()
        return [tuple(r) for r in rows]


@pytest.fixture()
async def env(monkeypatch):
    """使い捨て DB（会社1のスキーマ・担当の表・会社の行6行のうち会社1の3行）。終わったら消す。"""
    import psycopg2

    from tests.rls_bootstrap import TRANSLATION_TERMS_MIGRATIONS, _apply_migration_on_conn, bootstrap_tenant_schema
    from tests.role_catalog_lock import role_catalog_lock

    name =f"translation_tenant_{uuid.uuid4().hex[:12]}"
    control = psycopg2.connect(ADMIN_PG_URL.replace("postgresql+asyncpg://", "postgresql://"))
    control.autocommit = True
    control.cursor().execute(f'CREATE DATABASE "{name}"')
    engine = None
    built = None
    try:
        sync = psycopg2.connect(_url(name, driver="postgresql"))
        sync.autocommit = True
        cur = sync.cursor()
        with role_catalog_lock():
            for fname in _BEFORE_BOOTSTRAP:
                cur.execute((_MIGRATIONS_DIR / fname).read_text("utf-8"))
        engine = create_async_engine(_url(name))
        await bootstrap_tenant_schema(engine, 1)
        async with engine.begin() as conn:
            await _apply_migration_on_conn(
                conn, "20260604_220000_create_translation_glossary.sql", schema_name="tenant_001"
            )
        for fname in (*_AFTER_BOOTSTRAP, *TRANSLATION_TERMS_MIGRATIONS):
            cur.execute((_MIGRATIONS_DIR / fname).read_text("utf-8"))
        sync.close()

        factory = async_sessionmaker(engine, expire_on_commit=False)
        built = _Env(factory)
        # 使用の記録は別の取引で書く（app.database.AsyncSessionLocal を使う）
        monkeypatch.setattr("app.database.AsyncSessionLocal", factory)
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        await built.run(
            "INSERT INTO public.tenant_llm_budgets (tenant_id, monthly_budget_usd) VALUES (1, 10)"
            " ON CONFLICT (tenant_id) DO NOTHING"
        )
        await built.run("INSERT INTO tenant_001.leads (id, customer_name) VALUES (1, 'lead-a'), (2, 'lead-b')")
        await _message(built, "in-1", "Do you have it in stock?")
        await _message(built, "out-1", "Yes, we have it.", direction="outbound", minutes=1)
        yield built
    finally:
        if built is not None:
            for s in built.sessions:
                await s.close()
        if engine is not None:
            await engine.dispose()
        control.cursor().execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        control.close()


async def _message(
    env: _Env,
    message_id: str,
    body: str | None,
    *,
    lead_id: int = 1,
    direction: str = "inbound",
    minutes: int = 0,
    manual: bool = False,
    deleted: bool = False,
) -> None:
    await env.run(
        f"INSERT INTO {_META} (lead_id, sender_id, message_id, message_text, direction, created_at, is_manual, deleted_at)"
        " VALUES (:lead_id, 's', :message_id, :body, :direction,"
        "         timestamptz '2026-01-01 00:00:00+00' + make_interval(mins => :minutes), :manual,"
        "         CASE WHEN :deleted THEN now() END)",
        {
            "lead_id": lead_id,
            "message_id": message_id,
            "body": body,
            "direction": direction,
            "minutes": minutes,
            "manual": manual,
            "deleted": deleted,
        },
    )


async def _switch(env: _Env, provider: str, tenant_id: int = 1) -> bool:
    async with env.factory() as s:
        changed = await change_tenant_translation(s, tenant_id, provider, 999)
        await s.commit()
    return changed


def _answer(translated: str = "訳した文") -> dict:
    return {
        "translation": {
            "translated_text": translated,
            "confidence": 0.9,
            "original_language": "en",
            "flagged_terms": [{"term": "stock", "reason": "r"}],
        },
        "usage": {"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 5, "reasoning_output_tokens": 1},
        "error_events": 0,
        # ADR-1096: 会社の番号を付けた頼みの答えには account が要る
        "account": "shared",
    }


class _Agent:
    """容器の代わり。呼ばれた中身と、呼んだ時点で呼び手の取引が開いていたかを覚える。"""

    def __init__(self, monkeypatch, respond):
        self.calls: list[dict] = []
        self.timeouts: list[float] = []
        self.in_transaction: list[bool] = []
        self.session: AsyncSession | None = None
        real = httpx.AsyncClient

        def handler(request: httpx.Request) -> httpx.Response:
            if self.session is not None:
                self.in_transaction.append(self.session.in_transaction())
            self.calls.append({"url": str(request.url), "body": json.loads(request.content)})
            return respond(request)

        def factory(*args, **kwargs):
            self.timeouts.append(kwargs.get("timeout"))
            return real(transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr(codex_agent.httpx, "AsyncClient", factory)


def _ok(translated: str = "訳した文"):
    return lambda request: httpx.Response(200, json=_answer(translated))


@pytest.fixture()
def gemini(monkeypatch):
    """Gemini の呼び出しの差し替え。呼ばれたら分かる。"""
    response = type("R", (), {})()
    response.text = json.dumps({"translated_text": "Gemini の訳", "confidence": 0.95, "original_language": "en"})
    response.usage_metadata = None
    mock = AsyncMock(return_value=response)
    monkeypatch.setattr("app.services.gemini_route.agenerate_content_routed", mock)
    return mock


async def _translate_button(env: _Env, agent: _Agent | None, message_id: str = "in-1", language: str = "ja"):
    s = env.session()
    await set_tenant_context(s, 1)
    if agent is not None:
        agent.session = s
    return await leads_router.translate_message_endpoint(
        lead_id=1,
        message_id=message_id,
        body=leads_router._TranslateRequest(target_language=language),
        db=s,
        tenant_id=1,
        current_user=None,
    )


async def _preview(env: _Env, agent: _Agent | None, draft: str = "在庫はあります", language: str = "en", lead_id=1):
    s = env.session()
    await set_tenant_context(s, 1)
    if agent is not None:
        agent.session = s
    return await translation_router.outbound_preview(
        body=translation_router.OutboundPreviewRequest(draft_text=draft, lead_id=lead_id, target_language=language),
        db=s,
        tenant_id=1,
        current_user=None,
    )


async def _ledger(env: _Env) -> list[tuple]:
    return await env.run(
        "SELECT purpose, model, sdk, outcome, error_code, cost_usd, source_ref, tenant_id"
        " FROM public.llm_usage_events ORDER BY occurred_at, purpose"
    )


async def _saved(env: _Env) -> tuple[int, int, int]:
    """(訳の行, 下訳の行, 送った側の文の行)。"""
    return (
        (await env.run("SELECT count(*) FROM tenant_001.message_translations"))[0][0],
        (await env.run("SELECT count(*) FROM tenant_001.outbound_translation_drafts"))[0][0],
        (await env.run(f"SELECT count(*) FROM {_META} WHERE direction = 'outbound'"))[0][0],
    )


# ---- K4: 会社の行があればその AI、無ければ全社の AI -----------------------------


async def test_assignment_prefers_tenant_row_and_falls_back(env):
    await _switch(env, "codex")
    async with env.factory() as s:
        assert await get_ai_assignment(s, "translation_outbound", 1) == AiAssignment("codex", _CODEX_MODEL)
        assert await get_ai_assignment(s, "translation_outbound", 999) == AiAssignment("gemini", _GEMINI_MODEL)
        assert await get_ai_assignment(s, "translation_outbound") == AiAssignment("gemini", _GEMINI_MODEL)


async def test_gemini_tenant_never_calls_container(env, monkeypatch, gemini):
    agent = _Agent(monkeypatch, _ok())
    got = await _translate_button(env, agent)
    assert got["translated_text"] == "Gemini の訳"
    assert got["engine"] == _GEMINI_MODEL
    preview = await _preview(env, agent)
    assert preview.model == _GEMINI_MODEL
    assert agent.calls == []
    assert gemini.await_count == 2
    assert {r[2] for r in await _ledger(env)} == {"google-genai"}


# ---- ChatGPT の会社: 成功の道 ----------------------------------------------------


async def test_codex_button_inbound(env, monkeypatch, gemini):
    await _switch(env, "codex")
    agent = _Agent(monkeypatch, _ok())
    got = await _translate_button(env, agent, language="ja-JP")

    assert got == {
        "translated_text": "訳した文",
        "cached": False,
        "engine": _CODEX_MODEL,
        "needs_review": True,
        "flagged_terms": [{"term": "stock", "reason": "r"}],
    }
    gemini.assert_not_awaited()
    assert agent.calls[0]["url"].endswith("/translate")
    assert agent.calls[0]["body"] == {
        "text": "Do you have it in stock?",
        "target_language": "ja",
        "direction": "inbound",
        "model": _CODEX_MODEL,
        "glossary": "",
        "customer_messages": [],
        "max_wait_seconds": 20,
        "tenant_id": 1,
    }
    assert agent.timeouts == [70.0]
    assert agent.in_transaction == [False]  # 容器を待つ間、取引は開いていない
    assert await env.run(
        "SELECT message_id, target_language, translated_text, engine FROM tenant_001.message_translations"
    ) == [("in-1", "ja", "訳した文", _CODEX_MODEL)]
    assert await _ledger(env) == [
        ("translation_inbound", _CODEX_MODEL, "codex-cli", "ok", None, None, "in-1:ja", 1)
    ]
    # 2回目は保存した訳を返し、容器を呼ばない
    again = await _translate_button(env, agent)
    assert again["cached"] is True
    assert len(agent.calls) == 1


@pytest.mark.parametrize("language", ["ja", "en"])
async def test_codex_button_on_sent_message_is_outbound_without_history(env, monkeypatch, language):
    await _switch(env, "codex")
    agent = _Agent(monkeypatch, _ok())
    await _translate_button(env, agent, message_id="out-1", language=language)
    body = agent.calls[0]["body"]
    assert (body["direction"], body["target_language"], body["customer_messages"]) == ("outbound", language, [])


@pytest.mark.parametrize(("language", "with_history"), [("en", True), ("ja", False)])
async def test_codex_preview_direction_and_history(env, monkeypatch, gemini, language, with_history):
    await _switch(env, "codex")
    agent = _Agent(monkeypatch, _ok("We have it."))
    preview = await _preview(env, agent, language=language)

    assert (preview.draft_text, preview.model) == ("We have it.", _CODEX_MODEL)
    body = agent.calls[0]["body"]
    assert (body["direction"], body["target_language"]) == ("outbound", language)
    assert body["customer_messages"] == (["Do you have it in stock?"] if with_history else [])
    assert agent.in_transaction == [False]
    gemini.assert_not_awaited()
    assert await _saved(env) == (0, 1, 1)
    assert await _ledger(env) == [("translation_outbound", _CODEX_MODEL, "codex-cli", "ok", None, None, "1", 1)]


async def test_codex_preview_passes_glossary(env, monkeypatch):
    """認めた用語カードの語が、当たった時に容器へ渡る。返事には数の食い違いが入る。"""
    await _switch(env, "codex")
    [(card_id,)] = await env.run(
        "INSERT INTO public.translation_term_cards (tenant_id, kind, status, decided_at)"
        " VALUES (1, 'name', 'approved', now()) RETURNING id"
    )
    await env.run(
        "INSERT INTO public.translation_term_words"
        " (card_id, card_status, tenant_id, owner_key, lang, role, word, word_norm) VALUES"
        " (:card, 'approved', 1, 1, 'ja', 'official', 'テスト用語', 'テスト用語'),"
        " (:card, 'approved', 1, 1, 'en', 'official', 'test-term', 'test-term')",
        {"card": card_id},
    )
    agent = _Agent(monkeypatch, _ok("We have 10 test-term."))
    preview = await _preview(env, agent, draft="テスト用語は12個あります")
    assert "- テスト用語 → test-term" in agent.calls[0]["body"]["glossary"]
    assert (preview.number_mismatch.missing, preview.number_mismatch.extra) == (["12"], ["10"])


async def test_customer_messages_selection(env, monkeypatch):
    """新しい順に3通を古い順で。手の記録・消した文・本文の無い文・こちらの文・別の相手の文は入れない。"""
    await _switch(env, "codex")
    for i in range(2, 6):
        await _message(env, f"in-{i}", f"customer message {i}", minutes=10 * i)
    await _message(env, "manual", "manual note", minutes=100, manual=True)
    await _message(env, "deleted", "deleted text", minutes=101, deleted=True)
    await _message(env, "empty", "   ", minutes=102)
    await _message(env, "null", None, minutes=103)
    await _message(env, "ours", "our reply", minutes=104, direction="outbound")
    await _message(env, "other", "other lead", minutes=105, lead_id=2)
    agent = _Agent(monkeypatch, _ok())
    await _preview(env, agent)
    assert agent.calls[0]["body"]["customer_messages"] == [
        "customer message 3",
        "customer message 4",
        "customer message 5",
    ]


async def test_customer_messages_drop_oldest_over_2000_chars(env, monkeypatch):
    await _switch(env, "codex")
    await _message(env, "long-1", "a" * 900, minutes=10)
    await _message(env, "long-2", "b" * 900, minutes=20)
    await _message(env, "long-3", "c" * 900, minutes=30)
    agent = _Agent(monkeypatch, _ok())
    await _preview(env, agent)
    assert agent.calls[0]["body"]["customer_messages"] == ["b" * 900, "c" * 900]


async def test_no_lead_means_no_customer_messages(env, monkeypatch):
    await _switch(env, "codex")
    agent = _Agent(monkeypatch, _ok())
    await _preview(env, agent, lead_id=None)
    assert agent.calls[0]["body"]["customer_messages"] == []


@pytest.mark.parametrize("call", [_translate_button, _preview])
async def test_codex_unsupported_language_is_400(env, monkeypatch, gemini, call):
    await _switch(env, "codex")
    agent = _Agent(monkeypatch, _ok())
    with pytest.raises(HTTPException) as err:
        await call(env, agent, language="fr")
    assert (err.value.status_code, err.value.detail) == (400, {"code": "unsupported_language"})
    assert agent.calls == []
    gemini.assert_not_awaited()
    assert await _saved(env) == (0, 0, 1)


# ---- K5: 失敗は表どおり。送信0・Gemini の呼び出し0・保存0 ---------------------------


def _raise(exc):
    def respond(request):
        raise exc

    return respond


def _status(status: int, body: dict):
    return lambda request: httpx.Response(status, json=body)


_FAILURES = {
    "timeout": (_status(504, {"code": "timeout"}), 504, "translation_timeout", "timeout"),
    "client_timeout": (_raise(httpx.ReadTimeout("t")), 504, "translation_timeout", "timeout"),
    "busy": (_status(429, {"code": "busy"}), 503, "translation_busy", "busy"),
    "auth_failed": (_status(502, {"code": "auth_failed"}), 503, "translation_not_ready", "auth_failed"),
    "unreachable": (_raise(httpx.ConnectError("x")), 503, "translation_not_ready", "not_ready"),
    "not_ready": (_status(503, {"code": "not_ready"}), 503, "translation_not_ready", "not_ready"),
    "unreadable": (
        _status(200, {"translation": {"translated_text": ""}, "account": "shared"}),
        502, "translation_failed", "unreadable",
    ),
    "not_json": (lambda request: httpx.Response(200, content=b"raw answer"), 502, "translation_failed", "unreadable"),
    "tool_used": (_status(502, {"code": "tool_used"}), 502, "translation_failed", "tool_used"),
    "cli_failed": (_status(502, {"code": "cli_failed"}), 502, "translation_failed", "other"),
}


@pytest.mark.parametrize("failure", sorted(_FAILURES))
@pytest.mark.parametrize("call", [_translate_button, _preview])
async def test_k5_container_failures(env, monkeypatch, gemini, call, failure):
    respond, status, code, ledger_code = _FAILURES[failure]
    await _switch(env, "codex")
    agent = _Agent(monkeypatch, respond)
    with pytest.raises(HTTPException) as err:
        await call(env, agent)
    assert (err.value.status_code, err.value.detail) == (status, {"code": code})
    gemini.assert_not_awaited()
    assert await _saved(env) == (0, 0, 1)
    rows = await _ledger(env)
    assert [(r[2], r[3], r[4], r[5]) for r in rows] == [("codex-cli", "failed", ledger_code, None)]


async def test_k5_too_long_does_not_call_container(env, monkeypatch, gemini):
    await _switch(env, "codex")
    await _message(env, "huge", "あ" * 22_000, minutes=5)
    agent = _Agent(monkeypatch, _ok())
    with pytest.raises(HTTPException) as err:
        await _translate_button(env, agent, message_id="huge")
    assert (err.value.status_code, err.value.detail) == (413, {"code": "translation_too_long"})
    assert agent.calls == []
    gemini.assert_not_awaited()
    assert [(r[3], r[4]) for r in await _ledger(env)] == [("failed", "other")]


@pytest.mark.parametrize("call", [_translate_button, _preview])
async def test_k5_gemini_failure(env, gemini, call):
    gemini.side_effect = RuntimeError("upstream")
    with pytest.raises(HTTPException) as err:
        await call(env, None)
    assert (err.value.status_code, err.value.detail) == (502, {"code": "translation_failed"})
    assert await _saved(env) == (0, 0, 1)


@pytest.mark.parametrize("call", [_translate_button, _preview])
async def test_k5_gemini_key_missing(env, monkeypatch, gemini, call):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(HTTPException) as err:
        await call(env, None)
    assert (err.value.status_code, err.value.detail) == (503, {"code": "translation_not_ready"})
    gemini.assert_not_awaited()


@pytest.mark.parametrize("call", [_translate_button, _preview])
@pytest.mark.parametrize(
    ("sql", "status", "code"),
    [
        (
            "UPDATE public.tenant_llm_budgets SET monthly_budget_usd = 1, current_month_usd = 5,"
            " last_reset_at = now(), hard_stop = TRUE WHERE tenant_id = 1",
            429,
            "translation_budget_exceeded",
        ),
        ("DELETE FROM public.tenant_llm_budgets WHERE tenant_id = 1", 503, "translation_not_ready"),
    ],
    ids=["hard_stop", "no_budget_row"],
)
async def test_k5_budget(env, gemini, call, sql, status, code):
    await env.run(sql)
    with pytest.raises(HTTPException) as err:
        await call(env, None)
    assert (err.value.status_code, err.value.detail) == (status, {"code": code})
    gemini.assert_not_awaited()


@pytest.mark.parametrize("call", [_translate_button, _preview])
async def test_k5_no_assignment_row(env, gemini, call):
    await env.run("DELETE FROM public.ai_job_tenant_assignments")
    await env.run("DELETE FROM public.ai_job_assignments WHERE job_key LIKE 'translation%'")
    with pytest.raises(HTTPException) as err:
        await call(env, None)
    assert (err.value.status_code, err.value.detail) == (503, {"code": "translation_not_ready"})
    gemini.assert_not_awaited()


# ---- 裏の和訳 --------------------------------------------------------------------


async def test_background_saves_first_and_skips_it_on_retry(env, monkeypatch):
    """2回のうち2回目だけ失敗すると1回目の訳が残り、送り直しでは2回目だけを訳す。待ちは短い。"""
    from app.services.message_translator import ensure_inbound_translations
    from app.services.translation_errors import TranslationFailure

    await _switch(env, "codex")
    state = {"fail_en": True}

    def respond(request):
        if json.loads(request.content)["target_language"] == "en" and state["fail_en"]:
            return httpx.Response(429, json={"code": "busy"})
        return httpx.Response(200, json=_answer())

    agent = _Agent(monkeypatch, respond)

    async def run():
        s = env.session()
        agent.session = s
        return await ensure_inbound_translations(s, 1, "tenant_001.message_translations", "mix", "こんにちは stock")

    with pytest.raises(TranslationFailure) as err:
        await run()
    assert (err.value.reason, err.value.retryable, err.value.saved_count) == ("busy", True, 1)
    state["fail_en"] = False
    await run()

    assert [c["body"]["target_language"] for c in agent.calls] == ["ja", "en", "en"]
    assert {c["body"]["max_wait_seconds"] for c in agent.calls} == {5}
    assert set(agent.timeouts) == {55.0}
    assert agent.in_transaction == [False, False, False]
    assert await env.run("SELECT count(*) FROM tenant_001.message_translations") == [(2,)]


# ---- K8: 会社ごとの切り替えと履歴 ------------------------------------------------


async def _tenant_choices(env) -> list[tuple]:
    return await env.run(
        "SELECT a.job_key, c.provider, c.model FROM public.ai_job_tenant_assignments a"
        " JOIN public.ai_job_choices c ON c.id = a.choice_id WHERE a.tenant_id = 1 ORDER BY a.job_key"
    )


_HISTORY_SQL = "SELECT tenant_id, job_key, changed_by FROM public.ai_job_assignment_history ORDER BY id"
_JOBS = ["translation_inbound", "translation_inbound_escalation", "translation_outbound"]


async def test_switch_changes_three_rows_and_back(env):
    before = await _tenant_choices(env)
    assert await _switch(env, "codex") is True
    assert await _tenant_choices(env) == [(job, "codex", _CODEX_MODEL) for job in _JOBS]
    assert await env.run(_HISTORY_SQL) == [(1, job, 999) for job in _JOBS]
    assert await _switch(env, "codex") is False
    assert await _switch(env, "gemini") is True
    assert await _tenant_choices(env) == before
    assert len(await env.run(_HISTORY_SQL)) == 6
    assert await env.run("SELECT count(*) FROM public.ai_job_assignments WHERE updated_by IS NOT NULL") == [(0,)]


async def test_switch_rolls_back_everything_when_one_job_fails(env):
    """3つ目の仕事の選択肢が無いと、先の2つと履歴も戻る。"""
    before = await _tenant_choices(env)
    await env.run(
        "DELETE FROM public.ai_job_choices WHERE job_key = 'translation_outbound' AND provider = 'codex'"
    )
    async with env.factory() as s:
        with pytest.raises(AiChoiceMismatch):
            await change_tenant_translation(s, 1, "codex", 999)
    assert await _tenant_choices(env) == before
    assert await env.run(_HISTORY_SQL) == []


async def test_switch_unknown_tenant(env):
    async with env.factory() as s:
        with pytest.raises(AiJobNotFound):
            # 999 は土台が作る会社（行が無い会社は切り替えられる。ADR-1096）なので、無い番号を使う
            await change_tenant_translation(s, 424242, "codex", 999)


async def test_list_and_history_show_company(env):
    async with env.factory() as s:
        rows = await list_tenant_translations(s)
    # 動いている会社は全部出る。担当の行が無い会社は全社の担当を使用中
    assert [(r.tenant_id, r.tenant_name, r.provider, len(r.jobs), r.uses_global) for r in rows] == [
        (1, "tenant_001", "gemini", 3, False),
        (999, "Test Tenant", "gemini", 3, True),
    ]

    gemini_id, codex_id = (
        await env.run(
            "SELECT id FROM public.ai_job_choices WHERE job_key = 'translation_outbound'"
            " AND model IN (:g, :c) AND provider <> 'openai' ORDER BY provider DESC",
            {"g": _GEMINI_MODEL, "c": _CODEX_MODEL},
        )
    )
    for tenant_id in (None, 1, 4242):  # 全社の行・会社の行・消えた会社の行
        await env.run(
            "INSERT INTO public.ai_job_assignment_history"
            " (job_key, old_choice_id, new_choice_id, tenant_id) VALUES ('translation_outbound', :o, :n, :t)",
            {"o": gemini_id[0], "n": codex_id[0], "t": tenant_id},
        )
    async with env.factory() as s:
        history = await list_ai_job_history(s, 50)
    assert [(h.tenant_id, h.tenant_name) for h in history] == [(4242, None), (1, "tenant_001"), (None, None)]


async def test_tenant_usage_stats_are_per_company(env, monkeypatch):
    from app.routers import super_admin_ai_jobs as admin

    await _switch(env, "codex")
    agent = _Agent(monkeypatch, _status(502, {"code": "auth_failed"}))
    with pytest.raises(HTTPException):
        await _preview(env, agent)
    async with env.factory() as s:
        mine = await admin._tenant_usage_stats(s, 1, "codex")
        other = await admin._tenant_usage_stats(s, 999, "codex")
    assert (mine["newest_error_code"], mine["last_error_code"], mine["last_ok_at"]) == ("auth_failed", "auth_failed", None)
    assert mine["last_error_at"] is not None
    assert other == {"last_ok_at": None, "newest_error_code": None, "last_error_code": None, "last_error_at": None}
