"""OpenAI の API の鍵と会社ごとの切り替え（docs/handoff/ai-tenant-accounts/card-b.md）。実 PostgreSQL が必要。

土台（使い捨て DB・RLS が効く役 salesanchor_app・口の呼び方）は test_ai_credentials_pg.py と同じ物を使う。
鍵は全部作り物で、外へは何も送らない（httpx の送り先を差し替える）。

見るもの: A3・A4・A6〜A10・A15・A16、unknown の行、全社に openai を選べないこと、行が無い会社の切り替え、
会社の鍵の Gemini が取引を閉じて呼ぶこと、確かめの途中で鍵が差し替わった時の確認済みの時刻。
"""

from __future__ import annotations

import asyncio
import json
import logging

from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.services import ai_assignment, ai_credentials, codex_agent, message_translator, openai_translate
from app.services.ai_assignment import AiSwitchNotAllowed
from app.services.translation_errors import TranslationFailure, UnsupportedLanguage
from app.services.translation_prompts import compose

from tests.test_ai_credentials_pg import (  # noqa: F401  env・api は fixture
    _APP_ROLE,
    _BASE,
    _ENV_KEY,
    _KEY_1,
    _KEY_4,
    _Env,
    _Google,
    _all_log_text,
    _audit,
    _budget,
    _inbound,
    _ledger,
    _ok_answer,
    _outbound,
    _save,
    _url,
    api,
    env,
    pytestmark,
)

_OPENAI_KEY = "sk-TENANT-OPENAI-KEY-MARKER-77777777"
_OPENAI_KEY_2 = "sk-SECOND-OPENAI-KEY-MARKER-88888888"
_OPENAI_MODEL = "gpt-5.6-terra"
_BODY = "OPENAI-RESPONSE-BODY-MARKER"
_PUT = f"{_BASE}/keys/openai"
_JOBS = ["translation_inbound", "translation_inbound_escalation", "translation_outbound"]


# ---- 道具 -----------------------------------------------------------------------


def _responses(translated: str = "訳した文", confidence: float = 0.95, *, status: str = "completed", content=None):
    answer = {
        "translated_text": translated,
        "confidence": confidence,
        "original_language": "en",
        "flagged_terms": [],
    }
    content = content if content is not None else [{"type": "output_text", "text": json.dumps(answer)}]
    return httpx.Response(
        200,
        json={
            "status": status,
            "output": [{"type": "reasoning"}, {"type": "message", "content": content}],
            "usage": {
                "input_tokens": 100,
                "input_tokens_details": {"cached_tokens": 40},
                "output_tokens": 30,
                "output_tokens_details": {"reasoning_tokens": 10},
            },
        },
    )


class _OpenAI:
    """api.openai.com の代わり。届いた頼みを全部覚え、用意した返事（または例外）を返す。"""

    def __init__(self, monkeypatch, *answers):
        self.requests: list[httpx.Request] = []
        self.in_transaction: list[bool] = []
        self.session = None
        self.sessions: list = []
        self.answers = list(answers)
        self.before_answer = None
        real = httpx.AsyncClient
        fake = self

        async def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "secretary-codex":
                # 連携の画面が ChatGPT の容器の状態を読む分は、OpenAI の頼みに数えない
                raise httpx.ConnectError("no container in test")
            fake.requests.append(request)
            watched = fake.session or (fake.sessions[-1] if fake.sessions else None)
            if watched is not None:
                fake.in_transaction.append(watched.in_transaction())
            if fake.before_answer is not None:
                await fake.before_answer()
            answer = fake.answers.pop(0) if len(fake.answers) > 1 else (fake.answers or [_responses()])[0]
            if isinstance(answer, BaseException):
                raise answer
            return answer

        def factory(*args, **kwargs):
            # 試験の口の呼び手（ASGITransport を渡す）はそのまま通す
            if "transport" not in kwargs:
                kwargs["transport"] = httpx.MockTransport(handler)
            return real(*args, **kwargs)

        monkeypatch.setattr(httpx, "AsyncClient", factory)

    @property
    def bodies(self) -> list[dict]:
        return [json.loads(r.content) for r in self.requests]


async def _save_openai(env: _Env, key: str = _OPENAI_KEY, tenant_id: int = 1) -> None:
    s = await env.session(tenant_id)
    await ai_credentials.save_key(s, tenant_id, "openai", key, None)
    await s.commit()


async def _assign(env: _Env, provider: str, tenant_id: int = 1) -> None:
    """担当の行を管理者の接続で直接そろえる（切り替えの条件は別の試験）。"""
    for job in _JOBS:
        await env.run(
            "INSERT INTO public.ai_job_tenant_assignments (tenant_id, job_key, choice_id)"
            " SELECT :t, :j, id FROM public.ai_job_choices WHERE job_key = :j AND provider = :p ORDER BY id LIMIT 1"
            " ON CONFLICT (tenant_id, job_key) DO UPDATE SET choice_id = EXCLUDED.choice_id",
            {"t": tenant_id, "j": job, "p": provider},
        )


async def _saved_rows(env: _Env) -> tuple[int, int]:
    a = await env.run("SELECT count(*) FROM tenant_001.message_translations")
    b = await env.run("SELECT count(*) FROM tenant_001.outbound_translation_drafts")
    return a[0][0], b[0][0]


# ---- 訳す（A4・A6） ----------------------------------------------------------------


async def test_openai_inbound_request_record_and_budget(env, monkeypatch, caplog):
    await _save_openai(env)
    await _assign(env, "openai")
    google = _Google(monkeypatch)
    openai = _OpenAI(monkeypatch)
    before = await _budget(env)
    s = await env.session(1)
    openai.session = s

    with caplog.at_level(logging.DEBUG):
        result = await message_translator.translate_inbound(
            s, 1, "tenant_001.message_translations", "in-1", "Do you have it in stock?"
        )

    assert (result.translated_text, result.engine) == ("訳した文", _OPENAI_MODEL)
    assert openai.in_transaction == [False]
    assert len(openai.requests) == 1
    request = openai.requests[0]
    assert (request.method, str(request.url)) == ("POST", "https://api.openai.com/v1/responses")
    body = openai.bodies[0]
    assert body["store"] is False
    assert body["model"] == _OPENAI_MODEL
    assert body["max_output_tokens"] == 16000
    assert "tools" not in body
    assert body["text"]["format"]["type"] == "json_schema"
    assert body["text"]["format"]["strict"] is True
    assert body["text"]["format"]["schema"] == compose.answer_schema()
    assert body["input"] == compose.compose_translation(
        direction="inbound", target_language="ja", text="Do you have it in stock?",
        glossary="", customer_messages=[],
    )
    # 鍵は Authorization の見出しにだけある
    assert request.headers["authorization"] == f"Bearer {_OPENAI_KEY}"
    others = str(request.url) + request.content.decode() + repr(
        {k: v for k, v in request.headers.items() if k != "authorization"}
    )
    assert _OPENAI_KEY not in others
    assert _OPENAI_KEY not in _all_log_text(caplog)
    assert google.keys == []
    assert await _ledger(env) == [("translation_inbound", "tenant", "ok", None, True, "openai-rest", 1)]
    assert await env.run(
        "SELECT prompt_tokens, cached_content_tokens, candidates_tokens, thoughts_tokens FROM public.llm_usage_events"
    ) == [(100, 40, 20, 10)]
    assert await _budget(env) == before
    assert await _saved_rows(env) == (1, 0)


async def test_openai_outbound_passes_three_customer_messages(env, monkeypatch):
    await _save_openai(env)
    await _assign(env, "openai")
    openai = _OpenAI(monkeypatch, _responses("We have it."))
    draft_id, result = await _outbound(env)
    assert draft_id and result.translated_text == "We have it."
    assert openai.bodies[0]["input"] == compose.compose_translation(
        direction="outbound", target_language="en", text="在庫はあります",
        glossary="", customer_messages=["Do you have it in stock?"],
    )
    assert await _ledger(env) == [("translation_outbound", "tenant", "ok", None, True, "openai-rest", 1)]


async def test_openai_ignores_budget_stop(env, monkeypatch):
    await _save_openai(env)
    await _assign(env, "openai")
    await env.run("UPDATE public.tenant_llm_budgets SET current_month_usd = 999, last_reset_at = now() WHERE tenant_id = 1")
    _OpenAI(monkeypatch)
    before = await _budget(env)
    await _inbound(env)
    assert await _budget(env) == before


@pytest.mark.parametrize("call", [_inbound, _outbound])
async def test_openai_without_key_is_not_ready_and_never_calls(env, monkeypatch, call):
    await _assign(env, "openai")
    google = _Google(monkeypatch)
    openai = _OpenAI(monkeypatch)
    before = await _budget(env)
    with pytest.raises(TranslationFailure) as err:
        await call(env)
    assert err.value.code == "translation_not_ready"
    assert openai.requests == [] and google.keys == []
    purpose = "translation_inbound" if call is _inbound else "translation_outbound"
    assert await _ledger(env) == [(purpose, "tenant", "failed", "not_ready", True, "openai-rest", 1)]
    assert await _budget(env) == before
    assert await _saved_rows(env) == (0, 0)


# ---- 失敗の表（A3・A7） --------------------------------------------------------------


def _status(code: int, error: dict | None = None):
    return httpx.Response(code, json={"error": {"message": _BODY, **(error or {})}})


_FAILURES = {
    # 名前: (返事か例外, 画面への合図, 使用の記録の値, 裏で送り直すか)
    "401": (_status(401), "translation_key_rejected", "auth_failed", False),
    "403": (_status(403), "translation_key_rejected", "auth_failed", False),
    "429_quota_code": (_status(429, {"code": "insufficient_quota"}), "translation_quota", "rate_limited", False),
    "429_quota_type": (_status(429, {"type": "insufficient_quota"}), "translation_quota", "rate_limited", False),
    "429_other": (_status(429, {"code": "rate_limit_exceeded"}), "translation_busy", "rate_limited", True),
    "429_unreadable": (httpx.Response(429, content=_BODY.encode()), "translation_busy", "rate_limited", True),
    "read_timeout": (httpx.ReadTimeout(f"{_BODY} {_OPENAI_KEY}"), "translation_timeout", "timeout", True),
    "connect_timeout": (httpx.ConnectTimeout(_BODY), "translation_not_ready", "http_error", True),
    "connect_error": (httpx.ConnectError(f"{_BODY} {_OPENAI_KEY}"), "translation_not_ready", "http_error", True),
    "500": (_status(500), "translation_not_ready", "http_error", True),
    "503": (_status(503), "translation_not_ready", "http_error", True),
    "400": (_status(400), "translation_failed", "http_error", False),
    "404": (_status(404), "translation_failed", "http_error", False),
    "redirect": (
        httpx.Response(307, headers={"location": "https://elsewhere.invalid/v1/responses"}),
        "translation_failed", "http_error", False,
    ),
    "incomplete": (_responses(status="incomplete"), "translation_failed", "unreadable", False),
    "refusal": (_responses(content=[{"type": "refusal", "refusal": _BODY}]), "translation_failed", "unreadable", False),
    "empty_translation": (_responses(""), "translation_failed", "unreadable", False),
    "no_message": (httpx.Response(200, json={"status": "completed", "output": []}), "translation_failed", "unreadable", False),
    "not_json": (httpx.Response(200, content=_BODY.encode()), "translation_failed", "unreadable", False),
    "text_not_json": (
        _responses(content=[{"type": "output_text", "text": _BODY}]), "translation_failed", "unreadable", False,
    ),
    "tool_error": (ValueError(f"Illegal header value {_OPENAI_KEY} {_BODY}"), "translation_not_ready", "http_error", True),
}


@pytest.mark.parametrize("call", [_inbound, _outbound])
@pytest.mark.parametrize("failure", sorted(_FAILURES))
async def test_openai_failures(env, monkeypatch, caplog, call, failure):
    answer, code, ledger_code, retryable = _FAILURES[failure]
    await _save_openai(env)
    await _assign(env, "openai")
    google = _Google(monkeypatch)
    openai = _OpenAI(monkeypatch, answer)
    before = await _budget(env)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(TranslationFailure) as err:
            await call(env)
    assert (err.value.code, err.value.retryable) == (code, retryable)
    assert len(openai.requests) == 1  # リダイレクトは追わない・送り直さない
    assert google.keys == []  # 共通の鍵にも Gemini にも替えない
    purpose = "translation_inbound" if call is _inbound else "translation_outbound"
    assert await _ledger(env) == [(purpose, "tenant", "failed", ledger_code, True, "openai-rest", 1)]
    assert await _budget(env) == before
    assert await _saved_rows(env) == (0, 0)
    logs = _all_log_text(caplog)
    assert _BODY not in logs and _OPENAI_KEY not in logs
    assert err.value.__context__ is None and err.value.__cause__ is None


@pytest.mark.parametrize("stored", ["undecryptable", "bad_format"])
async def test_openai_unusable_key(env, monkeypatch, stored):
    from app.services import encryption

    await _save_openai(env)
    await _assign(env, "openai")
    value = "not-a-fernet-token" if stored == "undecryptable" else encryption.encrypt("has a space inside 1234567890")
    await env.run("UPDATE public.tenant_ai_credentials SET api_key_encrypted = :v", {"v": value})
    google = _Google(monkeypatch)
    openai = _OpenAI(monkeypatch)
    with pytest.raises(TranslationFailure) as err:
        await _inbound(env)
    assert err.value.code == "translation_key_rejected"
    assert openai.requests == [] and google.keys == []
    assert await _ledger(env) == [("translation_inbound", "tenant", "failed", "auth_failed", True, "openai-rest", 1)]


async def test_openai_wrong_context_raises_and_never_calls(env, monkeypatch):
    await _save_openai(env)
    await _assign(env, "openai")
    openai = _OpenAI(monkeypatch)
    s = await env.session(4)
    with pytest.raises(RuntimeError):
        await message_translator.translate_inbound(s, 1, "tenant_001.message_translations", "in-1", "hello there")
    assert openai.requests == []


async def test_openai_too_long_and_unsupported_language(env, monkeypatch):
    await _save_openai(env)
    await _assign(env, "openai")
    openai = _OpenAI(monkeypatch)
    with pytest.raises(TranslationFailure) as err:
        await _inbound(env, body="a" * (64 * 1024))
    assert err.value.code == "translation_too_long"
    s = await env.session(1)
    with pytest.raises(UnsupportedLanguage):
        await message_translator.translate_inbound(
            s, 1, "tenant_001.message_translations", "in-1", "hello", target_language="zh"
        )
    assert openai.requests == []


async def test_openai_total_time_is_40_seconds(env, monkeypatch):
    assert openai_translate.TIMEOUT_SECONDS == 40
    await _save_openai(env)
    await _assign(env, "openai")
    openai = _OpenAI(monkeypatch)

    async def _hang():
        await asyncio.sleep(30)

    openai.before_answer = _hang
    monkeypatch.setattr(openai_translate, "TIMEOUT_SECONDS", 0.05)
    with pytest.raises(TranslationFailure) as err:
        await _inbound(env)
    assert err.value.code == "translation_timeout"


# ---- 会社の鍵の Gemini は取引を閉じて呼ぶ ------------------------------------------------


@pytest.mark.parametrize("direction", ["inbound", "outbound"])
@pytest.mark.parametrize("ok", [True, False])
async def test_company_gemini_calls_outside_transaction(env, monkeypatch, direction, ok):
    await _save(env)
    google = _Google(monkeypatch, _ok_answer() if ok else httpx.ReadTimeout("x"))
    s = await env.session(1)
    google.session = s
    if direction == "inbound":
        call = message_translator.translate_inbound(s, 1, "tenant_001.message_translations", "in-1", "hello there")
    else:
        call = message_translator.generate_outbound_draft(
            s, 1, "tenant_001.outbound_translation_drafts", 1, "在庫はあります"
        )
    if ok:
        await call
    else:
        with pytest.raises(TranslationFailure):
            await call
    assert google.in_transaction == [False]
    # 返った後は会社の文脈が張り直してある
    assert await ai_credentials.get_tenant_api_key(s, 1, "gemini") == _KEY_1


# ---- 鍵の確かめ（A8・A9・A10） ----------------------------------------------------------

_VERIFY = {
    "ok": (httpx.Response(200, json={"id": _OPENAI_MODEL}), "ok"),
    "401": (_status(401), "key_rejected"),
    "403": (_status(403), "model_unavailable"),
    "404": (_status(404), "model_unavailable"),
    "429": (_status(429), "verify_unreachable"),
    "500": (_status(500), "verify_unreachable"),
    "400": (_status(400), "verify_unreachable"),
    "redirect": (httpx.Response(302, headers={"location": "https://elsewhere.invalid/"}), "verify_unreachable"),
    "timeout": (httpx.ReadTimeout("x"), "verify_unreachable"),
    "tool_error": (ValueError(f"Illegal header value {_OPENAI_KEY}"), "verify_unreachable"),
}


@pytest.mark.parametrize("name", sorted(_VERIFY))
async def test_openai_verify_results(env, monkeypatch, caplog, name):
    answer, expected = _VERIFY[name]
    openai = _OpenAI(monkeypatch, answer)
    with caplog.at_level(logging.DEBUG):
        assert await ai_credentials.verify_key("openai", _OPENAI_KEY, _OPENAI_MODEL) == expected
    assert [(r.method, str(r.url)) for r in openai.requests] == [
        ("GET", f"https://api.openai.com/v1/models/{_OPENAI_MODEL}")
    ]
    assert openai.requests[0].headers["authorization"] == f"Bearer {_OPENAI_KEY}"
    assert _OPENAI_KEY not in _all_log_text(caplog)


async def test_openai_verify_is_bounded_in_time(env, monkeypatch):
    openai = _OpenAI(monkeypatch)

    async def _hang():
        await asyncio.sleep(30)

    openai.before_answer = _hang
    monkeypatch.setattr(ai_credentials, "VERIFY_ROUTE_SECONDS", 0.05)
    loop = asyncio.get_running_loop()
    started = loop.time()
    assert await ai_credentials.verify_key("openai", _OPENAI_KEY, _OPENAI_MODEL) == "verify_unreachable"
    assert loop.time() - started < 5


async def test_openai_api_register_test_delete(api, env, monkeypatch, caplog):
    openai = _OpenAI(monkeypatch, httpx.Response(200, json={}))
    openai.sessions = api.sessions
    with caplog.at_level(logging.DEBUG):
        got = await api.call("GET", _BASE)
        assert got.json()["openai"] == {"source": "none", "hint": None, "verified_at": None, "updated_at": None}
        put = await api.call("PUT", _PUT, json={"api_key": f" {_OPENAI_KEY}\n"})
        assert put.status_code == 200, put.text
        assert (put.json()["openai"]["source"], put.json()["openai"]["hint"]) == ("own", _OPENAI_KEY[-4:])
        assert put.json()["gemini"]["source"] == "shared"
        assert (await api.call("POST", f"{_PUT}/test")).status_code == 200
        deleted = await api.call("DELETE", _PUT)
        assert deleted.status_code == 200 and deleted.json()["openai"]["source"] == "none"
    assert openai.in_transaction == [False, False]
    assert [r[0] for r in await _audit(env)] == ["create", "delete"]
    everything = "\n".join(api.texts) + _all_log_text(caplog) + repr(await _audit(env))
    assert _OPENAI_KEY not in everything and _ENV_KEY not in everything


@pytest.mark.parametrize(
    ("answer", "status", "code"),
    [
        (_status(401), 422, "key_rejected"),
        (_status(403), 422, "model_unavailable"),
        (_status(404), 422, "model_unavailable"),
        (_status(503), 503, "verify_unreachable"),
        (ValueError(f"Illegal header value {_OPENAI_KEY_2}"), 503, "verify_unreachable"),
    ],
)
async def test_openai_api_failed_verification_keeps_previous_key(api, env, monkeypatch, caplog, answer, status, code):
    await _save_openai(env)
    sql = "SELECT api_key_encrypted, verified_at FROM public.tenant_ai_credentials"
    stored = await env.run(sql)
    _OpenAI(monkeypatch, answer)
    with caplog.at_level(logging.DEBUG):
        response = await api.call("PUT", _PUT, json={"api_key": _OPENAI_KEY_2})
    assert (response.status_code, response.json()) == (status, {"detail": {"code": code}})
    assert await env.run(sql) == stored
    assert await _audit(env) == []
    everything = "\n".join(api.texts) + _all_log_text(caplog)
    assert _OPENAI_KEY_2 not in everything and _BODY not in everything


async def test_openai_api_bad_input_is_never_echoed(api, env, monkeypatch, caplog):
    openai = _OpenAI(monkeypatch)
    mark = "MARK-SECRET"
    with caplog.at_level(logging.DEBUG):
        for bad in (f"{mark} has spaces 123456789", f"{mark}-日本語-12345678901234", f"{mark}\nx-123456789012"):
            response = await api.call("PUT", _PUT, json={"api_key": bad})
            assert (response.status_code, response.json()) == (422, {"detail": {"code": "invalid_key_format"}})
    assert mark not in "\n".join(api.texts) + _all_log_text(caplog)
    assert openai.requests == []


async def test_openai_api_general_user_is_forbidden(api, env, monkeypatch):
    await _save_openai(env)
    openai = _OpenAI(monkeypatch)
    api.system_keys = {"sales"}
    for method, path, kwargs in (
        ("PUT", _PUT, {"json": {"api_key": _OPENAI_KEY_2}}),
        ("DELETE", _PUT, {}),
        ("POST", f"{_PUT}/test", {}),
    ):
        assert (await api.call(method, path, **kwargs)).status_code == 403
    assert openai.requests == []
    assert await env.run("SELECT count(*) FROM public.tenant_ai_credentials") == [(1,)]


async def test_openai_key_in_use_cannot_be_deleted(api, env, monkeypatch):
    await _save_openai(env)
    await _save(env)
    await _assign(env, "openai")
    response = await api.call("DELETE", _PUT)
    assert (response.status_code, response.json()) == (409, {"detail": {"code": "key_in_use"}})
    assert await env.run("SELECT count(*) FROM public.tenant_ai_credentials") == [(2,)]
    # gemini の鍵はいつでも消せる。openai の鍵の上書きはできる
    assert (await api.call("DELETE", f"{_BASE}/keys/gemini")).status_code == 200
    _OpenAI(monkeypatch, httpx.Response(200, json={}))
    assert (await api.call("PUT", _PUT, json={"api_key": _OPENAI_KEY_2})).status_code == 200


@pytest.mark.parametrize("provider", ["gemini", "openai"])
async def test_key_replaced_during_test_is_not_marked_verified(api, env, monkeypatch, provider):
    """確かめの途中で鍵が差し替わったら、確かめていない新しい鍵に確認済みの時刻を書かない。"""
    save = _save if provider == "gemini" else _save_openai
    await save(env, _KEY_1 if provider == "gemini" else _OPENAI_KEY)

    async def _replace():
        await save(env, _KEY_4 if provider == "gemini" else _OPENAI_KEY_2)
        await env.run("UPDATE public.tenant_ai_credentials SET verified_at = timestamptz '2000-01-01'")
        return object()

    if provider == "gemini":
        _Google(monkeypatch, models_answers=[_replace])
    else:
        openai = _OpenAI(monkeypatch, httpx.Response(200, json={}))
        openai.before_answer = _replace
    response = await api.call("POST", f"{_BASE}/keys/{provider}/test")
    assert response.status_code == 200, response.text
    assert await env.run("SELECT extract(year FROM verified_at)::int FROM public.tenant_ai_credentials") == [(2000,)]


async def test_same_key_is_marked_verified(api, env, monkeypatch):
    await _save_openai(env)
    await env.run("UPDATE public.tenant_ai_credentials SET verified_at = timestamptz '2000-01-01'")
    _OpenAI(monkeypatch, httpx.Response(200, json={}))
    assert (await api.call("POST", f"{_PUT}/test")).status_code == 200
    assert await env.run("SELECT extract(year FROM verified_at)::int > 2000 FROM public.tenant_ai_credentials") == [(True,)]


# ---- スーパー管理の口（A15・全社に openai を選べない・行が無い会社） -------------------------------


@pytest.fixture()
async def admin(env, monkeypatch):
    """本物の app。接続は RLS が効く役で1本だけ（返した後の接続に運営の文脈が残れば見える）。"""
    from app.auth import dependencies as deps
    from app.database import get_db
    from app.main import app
    from app.routers import super_admin_ai_jobs

    engine = create_async_engine(
        _url(env.dbname), connect_args={"server_settings": {"role": _APP_ROLE}}, pool_size=1, max_overflow=0
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    await env.run("UPDATE public.tenants SET is_active = TRUE WHERE id IN (1, 4)")
    await env.run(
        "INSERT INTO public.users (id, tenant_id, username, email, full_name, role)"
        " VALUES (902, 1, 'u902', 'u902@example.test', 'S', 'admin') ON CONFLICT (id) DO NOTHING"
    )
    user = type("U", (), {"id": 902, "tenant_id": 1, "email": "u902@example.test", "is_super_admin": True})()

    async def _db():
        async with factory() as s:
            yield s

    async def _health(_url_):
        return {"ready": True, "last_refresh": None}

    monkeypatch.setattr(super_admin_ai_jobs, "_secretary_health", _health)
    saved = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[deps.get_current_user] = lambda: user

    class _Admin:
        def __init__(self, client):
            self.client = client

        async def leftover(self) -> str:
            async with factory() as s:
                value = (await s.execute(text("SELECT current_setting('app.is_operator', true)"))).scalar()
            return value or ""

        async def tenants(self) -> dict[int, dict]:
            response = await self.client.get("/api/v1/super-admin/ai-jobs")
            assert response.status_code == 200, response.text
            assert await self.leftover() == ""
            return {t["tenant_id"]: t for t in response.json()["tenants"]}

        async def switch(self, tenant_id: int, provider: str) -> httpx.Response:
            response = await self.client.put(
                f"/api/v1/super-admin/ai-jobs/tenants/{tenant_id}", json={"provider": provider}
            )
            assert await self.leftover() == ""
            return response

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield _Admin(client)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)
        await engine.dispose()


_HISTORY = (
    "SELECT h.tenant_id, h.job_key, o.provider, n.provider FROM public.ai_job_assignment_history h"
    " LEFT JOIN public.ai_job_choices o ON o.id = h.old_choice_id"
    " JOIN public.ai_job_choices n ON n.id = h.new_choice_id WHERE h.tenant_id = :t ORDER BY h.id"
)
_ROWS = (
    "SELECT a.job_key, c.provider FROM public.ai_job_tenant_assignments a"
    " JOIN public.ai_job_choices c ON c.id = a.choice_id WHERE a.tenant_id = :t ORDER BY a.job_key"
)


def _reasons(row: dict) -> dict[str, str | None]:
    return {c["provider"]: c["reason"] for c in row["choices"]}


async def test_a15_conditions_and_list(admin, env, monkeypatch):
    tenants = await admin.tenants()
    assert {1, 4} <= set(tenants)
    assert (tenants[1]["uses_global"], tenants[4]["uses_global"]) == (False, True)
    assert tenants[4]["provider"] == "gemini" and len(tenants[4]["models"]) >= 1
    # 会社1は印の migration で月額の対象。会社4はこの DB では migration の後に作ったので対象外
    assert _reasons(tenants[1]) == {"gemini": None, "codex": None, "openai": "key_missing"}
    assert _reasons(tenants[4]) == {"gemini": None, "codex": "codex_not_allowed", "openai": "key_missing"}
    assert (tenants[1]["account"], tenants[4]["account"]) == ("shared", "shared")

    for tenant_id, provider, code in ((4, "codex", "codex_not_allowed"), (4, "openai", "key_missing"), (1, "openai", "key_missing")):
        response = await admin.switch(tenant_id, provider)
        assert (response.status_code, response.json()) == (409, {"detail": {"code": code}})
    assert await env.run(_ROWS, {"t": 4}) == []

    await _save(env, _KEY_4, 4)
    await _save_openai(env, _OPENAI_KEY, 4)
    tenants = await admin.tenants()
    assert tenants[4]["account"] == "own"  # 今の担当（gemini）の鍵
    assert _reasons(tenants[4])["openai"] is None

    switched = await admin.switch(4, "openai")
    assert switched.status_code == 200, switched.text
    assert (switched.json()["provider"], switched.json()["account"], switched.json()["uses_global"]) == ("openai", "own", False)
    assert switched.json()["login_ok"] is None
    assert await env.run(_ROWS, {"t": 4}) == [(job, "openai") for job in _JOBS]
    assert await env.run(_HISTORY, {"t": 4}) == [(4, job, "gemini", "openai") for job in _JOBS]

    await env.run(
        "INSERT INTO public.tenant_features (tenant_id, feature_key, enabled) VALUES (4, 'codex_subscription', true)"
    )
    # codex への切り替えは先に容器で1回試す（この DB の試験に容器は無いので差し替える。試しの試験は test_ai_uses_pg.py）
    tried = AsyncMock()
    monkeypatch.setattr(codex_agent, "try_model", tried)
    assert (await admin.switch(4, "codex")).json()["provider"] == "codex"
    assert (await admin.switch(1, "codex")).json()["provider"] == "codex"
    assert (await admin.switch(1, "gemini")).json()["provider"] == "gemini"
    tenants = await admin.tenants()
    assert (tenants[4]["provider"], tenants[1]["provider"]) == ("codex", "gemini")
    assert [call.args[0] for call in tried.await_args_list] == [4, 1]


async def test_rows_are_not_created_when_choice_equals_global(admin, env):
    response = await admin.switch(4, "gemini")
    assert response.status_code == 200, response.text
    assert (response.json()["provider"], response.json()["uses_global"]) == ("gemini", True)
    assert await env.run(_ROWS, {"t": 4}) == []
    assert await env.run(_HISTORY, {"t": 4}) == []


async def test_unknown_company_is_404(admin, env):
    response = await admin.switch(424242, "gemini")
    assert (response.status_code, response.json()) == (404, {"detail": {"code": "not_found"}})


async def test_global_cannot_be_openai(admin, env):
    jobs = (await admin.client.get("/api/v1/super-admin/ai-jobs")).json()["jobs"]
    assert all(c["provider"] != "openai" for job in jobs for c in job["choices"])
    before = await env.run("SELECT job_key, choice_id FROM public.ai_job_assignments ORDER BY job_key")
    for job_key in _JOBS:
        choice = await env.run(
            "SELECT id FROM public.ai_job_choices WHERE job_key = :j AND provider = 'openai'", {"j": job_key}
        )
        response = await admin.client.put(
            f"/api/v1/super-admin/ai-jobs/{job_key}", json={"choice_id": choice[0][0]}
        )
        assert (response.status_code, response.json()) == (422, {"detail": {"code": "choice_mismatch"}})
    assert await env.run("SELECT job_key, choice_id FROM public.ai_job_assignments ORDER BY job_key") == before


async def test_unknown_billed_to_stays_in_global_failures(env):
    from app.routers import super_admin_ai_jobs

    await env.run(
        "INSERT INTO public.llm_usage_events (id, purpose, tenant_id, model, sdk, outcome, error_code, billed_to)"
        " VALUES (gen_random_uuid(), 'translation_inbound', 1, :m, 'codex-cli', 'failed', 'timeout', 'unknown')",
        {"m": _OPENAI_MODEL},
    )
    async with env.admin() as s:
        stats = await super_admin_ai_jobs._usage_stats(s, "translation_inbound", "codex")
    assert (stats["failed_24h"], stats["last_error_code"]) == (1, "timeout")


# ---- 切り替えと鍵の削除がぶつかる（A16） ------------------------------------------------------


async def _operator_session(env: _Env):
    s = await env.session(None)
    await s.execute(text("SET app.is_operator = 'true'"))
    return s


async def _broken_companies(env: _Env) -> list[tuple]:
    return await env.run(
        "SELECT DISTINCT a.tenant_id FROM public.ai_job_tenant_assignments a"
        " JOIN public.ai_job_choices c ON c.id = a.choice_id"
        " WHERE c.provider = 'openai' AND NOT EXISTS (SELECT 1 FROM public.tenant_ai_credentials k"
        "   WHERE k.tenant_id = a.tenant_id AND k.provider = 'openai')"
    )


async def test_a16_delete_waits_for_switch_then_is_refused(env):
    await _save_openai(env)
    switching = await _operator_session(env)
    await ai_assignment.change_tenant_translation(switching, 1, "openai", None)  # 未確定

    deleting = await env.session(1)
    task = asyncio.ensure_future(ai_credentials.delete_key(deleting, 1, "openai"))
    done, _ = await asyncio.wait({task}, timeout=0.5)
    assert not done  # 同じ会社の錠を待つ
    await switching.commit()
    with pytest.raises(ai_credentials.AiCredentialInUse):
        await asyncio.wait_for(task, 5)
    await deleting.rollback()
    assert await _broken_companies(env) == []


async def test_a16_switch_waits_for_delete_then_is_refused(env):
    await _save_openai(env)
    deleting = await env.session(1)
    assert await ai_credentials.delete_key(deleting, 1, "openai") is True  # 未確定

    switching = await _operator_session(env)
    task = asyncio.ensure_future(ai_assignment.change_tenant_translation(switching, 1, "openai", None))
    done, _ = await asyncio.wait({task}, timeout=0.5)
    assert not done
    await deleting.commit()
    with pytest.raises(AiSwitchNotAllowed) as err:
        await asyncio.wait_for(task, 5)
    assert err.value.code == "key_missing"
    await switching.rollback()
    assert await _broken_companies(env) == []


async def test_credential_tenants_needs_operator_context(env):
    await _save_openai(env)
    s = await env.session(1)
    with pytest.raises(RuntimeError):
        await ai_credentials.credential_tenants(s)
    s = await _operator_session(env)
    assert await ai_credentials.credential_tenants(s) == {1: frozenset({"openai"})}
