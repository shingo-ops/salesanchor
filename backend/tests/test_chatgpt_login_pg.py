"""会社ごとの ChatGPT（月額）のログイン（docs/handoff/ai-tenant-accounts/design.md 便 D）。実 PostgreSQL が必要。

容器（secretary-codex）は偽物の受け口。口の形は secretary-codex/server.mjs・accounts.mjs のとおり。
コード・アドレスは作り物の目印で、本物のログインはしない。

見るもの: 送る会社の番号（会社1と4）・account と billed_to・account の無い成功の答え・ログインの口（A10・A15）・
完了の監査ログが1回だけ・コードとアドレスが残らない（A9）・取り消しの後の完了・スーパー管理の一覧。
"""

from __future__ import annotations

import json
import logging

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.services import codex_agent, message_translator
from app.services.translation_errors import TranslationFailure
from tests.test_ai_credentials_pg import (  # noqa: F401  env・api は fixture
    _BASE,
    _Env,
    _all_log_text,
    _inbound,
    _outbound,
    _url,
    api,
    env,
    pytestmark,
)

_APP_ROLE = "salesanchor_app"
_LOGIN = f"{_BASE}/chatgpt/login"
_CANCEL = f"{_BASE}/chatgpt/login/cancel"
_LOGOUT = f"{_BASE}/chatgpt"
_URL_MARK = "https://auth.openai.com/codex/device?MARKER-URL-7777"
_CODE_MARK = "MARK-CODE1"
_JOBS = ["translation_inbound", "translation_inbound_escalation", "translation_outbound"]


class _Container:
    """secretary-codex の代わり。届いた頼みを全部覚える。"""

    def __init__(self, monkeypatch):
        self.requests: list[tuple[str, str, dict | None]] = []
        self.accounts: list[dict] = []
        self.shared_mark = "aaaaaaaa"
        self.shared_ready = True
        self.login_status: dict = {"status": "none"}
        self.start = (200, {"status": "pending", "verification_url": _URL_MARK,
                            "user_code": _CODE_MARK, "expires_in_seconds": 900})
        self.cancel = (200, {"status": "none"})
        self.logout = (200, {"removed": True})
        self.translate = (200, self.translation("tenant"))
        self.down: Exception | None = None
        self.on_cancel = None
        real = httpx.AsyncClient
        fake = self

        async def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            body = json.loads(request.content) if request.content else dict(request.url.params) or None
            fake.requests.append((request.method, path, body))
            if fake.down is not None:
                raise fake.down
            if path == "/health":
                return httpx.Response(200, json={"ready": fake.shared_ready, "last_refresh": None})
            if path == "/accounts":
                return httpx.Response(
                    200, json={"accounts": fake.accounts, "shared": {"account_mark": fake.shared_mark}}
                )
            if path == "/accounts/login/status":
                answer = fake.login_status
                if answer.get("status") == "completed" and answer.get("newly_completed"):
                    fake.login_status = {"status": "completed", "newly_completed": False}
                return httpx.Response(200, json=answer)
            if path == "/accounts/login/start":
                return httpx.Response(fake.start[0], json=fake.start[1])
            if path == "/accounts/login/cancel":
                if fake.on_cancel is not None:
                    fake.on_cancel()
                return httpx.Response(fake.cancel[0], json=fake.cancel[1])
            if path == "/accounts/logout":
                return httpx.Response(fake.logout[0], json=fake.logout[1])
            return httpx.Response(fake.translate[0], json=fake.translate[1])

        def factory(*args, **kwargs):
            # 試験の口の呼び手（ASGITransport を渡す）はそのまま通す
            if "transport" not in kwargs:
                kwargs["transport"] = httpx.MockTransport(handler)
            return real(*args, **kwargs)

        monkeypatch.setattr(httpx, "AsyncClient", factory)

    @staticmethod
    def translation(account: str | None) -> dict:
        body = {
            "translation": {"translated_text": "訳した文", "confidence": 0.95,
                            "original_language": "en", "flagged_terms": []},
            "usage": {"input_tokens": 10, "output_tokens": 5},
        }
        if account is not None:
            body["account"] = account
        return body

    def paths(self) -> list[str]:
        return [p for _, p, _ in self.requests]


def _entry(tenant_id: int, mark: str = "bbbbbbbb", refreshed: str = "2026-12-25T00:00:00Z", ready: bool = True):
    return {"tenant_id": tenant_id, "ready": ready, "last_refresh": refreshed, "account_mark": mark}


async def _assign_codex(env: _Env, tenant_id: int = 1) -> None:
    for job in _JOBS:
        await env.run(
            "INSERT INTO public.ai_job_tenant_assignments (tenant_id, job_key, choice_id)"
            " SELECT :t, :j, id FROM public.ai_job_choices WHERE job_key = :j AND provider = 'codex' ORDER BY id LIMIT 1"
            " ON CONFLICT (tenant_id, job_key) DO UPDATE SET choice_id = EXCLUDED.choice_id",
            {"t": tenant_id, "j": job},
        )


async def _rows(env: _Env) -> list[tuple]:
    return await env.run(
        "SELECT tenant_id, billed_to, outcome, error_code, cost_usd IS NULL FROM public.llm_usage_events"
        " ORDER BY occurred_at, id"
    )


async def _chatgpt_audit(env: _Env) -> list[tuple]:
    return await env.run(
        "SELECT action, user_id, old_data::text, new_data::text FROM tenant_001.audit_logs"
        " WHERE table_name = 'tenant_ai_chatgpt' ORDER BY id"
    )


async def _prepare_tenant_4(env: _Env) -> None:
    """会社4のスキーマ（翻訳に使う表だけ）。"""
    from tests.rls_bootstrap import _apply_migration_on_conn, bootstrap_tenant_schema

    engine = create_async_engine(_url(env.dbname))
    try:
        await bootstrap_tenant_schema(engine, 4)
        async with engine.begin() as conn:
            await _apply_migration_on_conn(
                conn, "20260604_220000_create_translation_glossary.sql", schema_name="tenant_004"
            )
    finally:
        await engine.dispose()
    await env.run(f"GRANT USAGE ON SCHEMA tenant_004 TO {_APP_ROLE}")
    await env.run(f"GRANT ALL ON ALL TABLES IN SCHEMA tenant_004 TO {_APP_ROLE}")
    await env.run(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA tenant_004 TO {_APP_ROLE}")


async def _translate_as(env: _Env, tenant_id: int):
    s = await env.session(tenant_id)
    return await message_translator.translate_inbound(
        s, tenant_id, f"tenant_{tenant_id:03d}.message_translations", "in-1", "Do you have it in stock?"
    )


# ---- 翻訳: 会社の番号と billed_to ------------------------------------------------


async def test_translation_sends_the_logged_in_company_number(env, monkeypatch):
    await _prepare_tenant_4(env)
    await _assign_codex(env, 1)
    await _assign_codex(env, 4)
    container = _Container(monkeypatch)
    await _translate_as(env, 1)
    await _translate_as(env, 4)
    sent = [b["tenant_id"] for _, p, b in container.requests if p == "/translate"]
    assert sent == [1, 4]


@pytest.mark.parametrize("account,billed_to", [("tenant", "tenant"), ("shared", "platform")])
async def test_translation_account_decides_billed_to(env, monkeypatch, account, billed_to):
    await _assign_codex(env)
    container = _Container(monkeypatch)
    container.translate = (200, container.translation(account))
    await _inbound(env)
    [(tenant_id, billed, outcome, error_code, cost_is_null)] = await _rows(env)
    assert (tenant_id, billed, outcome, error_code) == (1, billed_to, "ok", None)
    if billed_to == "tenant":
        assert cost_is_null


@pytest.mark.parametrize("call", [_inbound, _outbound])
async def test_translation_success_without_account_fails(env, monkeypatch, call):
    await _assign_codex(env)
    container = _Container(monkeypatch)
    container.translate = (200, container.translation(None))
    with pytest.raises(TranslationFailure) as err:
        await call(env)
    assert err.value.code == "translation_not_ready"
    assert [r[1:] for r in await _rows(env)] == [("unknown", "failed", "not_ready", True)]
    assert await env.run("SELECT count(*) FROM tenant_001.message_translations") == [(0,)]
    assert await env.run("SELECT count(*) FROM tenant_001.outbound_translation_drafts") == [(0,)]


@pytest.mark.parametrize(
    "answer,billed_to",
    [
        ((502, {"code": "auth_failed", "account": "tenant"}), "tenant"),
        ((503, {"code": "not_ready", "account": "shared"}), "platform"),
        ((429, {"code": "busy"}), "unknown"),
    ],
)
async def test_translation_failure_billed_to(env, monkeypatch, answer, billed_to):
    await _assign_codex(env)
    container = _Container(monkeypatch)
    container.translate = answer
    with pytest.raises(TranslationFailure):
        await _inbound(env)
    [row] = await _rows(env)
    assert (row[1], row[2], row[4]) == (billed_to, "failed", True if billed_to != "platform" else row[4])


async def test_translation_timeout_is_unknown(env, monkeypatch):
    await _assign_codex(env)
    container = _Container(monkeypatch)
    container.down = httpx.ConnectTimeout("x")
    with pytest.raises(TranslationFailure):
        await _inbound(env)
    assert [r[1:4] for r in await _rows(env)] == [("unknown", "failed", "timeout")]


# ---- 秘書の台帳: account と billed_to ---------------------------------------------


@pytest.mark.parametrize(
    "billed_to,cost_is_null", [("tenant", True), ("unknown", True), ("platform", False)]
)
async def test_secretary_ledger_row_billed_to(env, billed_to, cost_is_null):
    from app.routers import assistant
    from app.services.llm_budget import UsageCounts

    await assistant._record_ledger(
        1, "gpt-5.6-terra", "codex-cli", "ok", None,
        UsageCounts(prompt_tokens=1000, candidates_tokens=1000), billed_to=billed_to,
    )
    [row] = await _rows(env)
    assert row[1] == billed_to
    if cost_is_null:
        assert row[4]


# ---- ログインの口（A9・A10・A15） ----------------------------------------------------


async def test_login_start_returns_code_only_to_the_admin(api, env, monkeypatch, caplog):
    container = _Container(monkeypatch)
    with caplog.at_level(logging.DEBUG):
        response = await api.client.post(_LOGIN)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "verification_url": _URL_MARK, "user_code": _CODE_MARK, "expires_in_seconds": 900,
    }
    assert ("POST", "/accounts/login/start", {"tenant_id": 1}) in container.requests
    audit = await _chatgpt_audit(env)
    assert [(a[0], a[1]) for a in audit] == [("login_start", 901)]
    kept = _all_log_text(caplog) + repr(audit) + repr(await _rows(env))
    assert "MARKER-URL" not in kept and _CODE_MARK not in kept


@pytest.mark.parametrize(
    "answer,status,code",
    [
        ((409, {"code": "login_in_progress"}), 409, "login_in_progress"),
        ((502, {"code": "login_failed"}), 502, "login_failed"),
        ((403, {"code": "forbidden"}), 503, "not_ready"),
        ((200, {"status": "pending"}), 502, "login_failed"),
    ],
)
async def test_login_start_failures(api, env, monkeypatch, answer, status, code):
    container = _Container(monkeypatch)
    container.start = answer
    response = await api.client.post(_LOGIN)
    assert (response.status_code, response.json()["detail"]) == (status, {"code": code})
    assert await _chatgpt_audit(env) == []


async def test_login_container_unreachable(api, env, monkeypatch):
    container = _Container(monkeypatch)
    container.down = httpx.ConnectError("x")
    for response in (
        await api.client.post(_LOGIN),
        await api.client.get(_LOGIN),
        await api.client.post(_CANCEL),
        await api.client.delete(_LOGOUT),
    ):
        assert (response.status_code, response.json()["detail"]) == (503, {"code": "not_ready"})


async def test_login_requires_admin(api, env, monkeypatch):
    container = _Container(monkeypatch)
    api.system_keys = set()
    for response in (
        await api.client.post(_LOGIN),
        await api.client.get(_LOGIN),
        await api.client.post(_CANCEL),
        await api.client.delete(_LOGOUT),
    ):
        assert response.status_code == 403
    assert container.requests == []


async def test_login_requires_codex_subscription(api, env, monkeypatch):
    container = _Container(monkeypatch)
    await env.run("DELETE FROM public.tenant_features WHERE feature_key = 'codex_subscription'")
    for response in (
        await api.client.post(_LOGIN),
        await api.client.get(_LOGIN),
        await api.client.post(_CANCEL),
        await api.client.delete(_LOGOUT),
    ):
        assert response.status_code == 403
    page = await api.client.get(_BASE)
    assert page.status_code == 200 and page.json()["chatgpt"] is None
    assert container.requests == []


async def test_login_start_is_rate_limited(api, env, monkeypatch):
    container = _Container(monkeypatch)

    async def _over(*_args):
        return True

    monkeypatch.setattr("app.routers.ai_accounts._check_rate_limit", _over)
    response = await api.client.post(_LOGIN)
    assert (response.status_code, response.json()["detail"]) == (429, {"code": "rate_limited"})
    assert container.requests == []


@pytest.mark.parametrize("status", ["none", "pending", "failed", "expired"])
async def test_login_status(api, env, monkeypatch, status):
    container = _Container(monkeypatch)
    container.login_status = {"status": status}
    response = await api.client.get(_LOGIN)
    assert (response.status_code, response.json()) == (200, {"status": status})
    assert response.headers["cache-control"] == "no-store"
    assert await _chatgpt_audit(env) == []


@pytest.mark.parametrize("first", ["status", "page"])
async def test_completion_is_audited_exactly_once(api, env, monkeypatch, first):
    container = _Container(monkeypatch)
    assert (await api.client.post(_LOGIN)).status_code == 200
    container.login_status = {"status": "completed", "newly_completed": True}
    container.accounts = [_entry(1)]
    paths = [_LOGIN, _BASE] if first == "status" else [_BASE, _LOGIN]
    for path in paths + paths:
        assert (await api.client.get(path)).status_code == 200
    assert [a[0] for a in await _chatgpt_audit(env)] == ["login_start", "login_complete"]
    # 容器が同じ完了をもう一度「新しい」と言っても、監査ログは増えない
    container.login_status = {"status": "completed", "newly_completed": True}
    await api.client.get(_LOGIN)
    assert [a[0] for a in await _chatgpt_audit(env)] == ["login_start", "login_complete"]
    assert "MARKER-URL" not in repr(await _chatgpt_audit(env))


async def test_cancel_while_pending(api, env, monkeypatch):
    container = _Container(monkeypatch)
    await api.client.post(_LOGIN)
    container.login_status = {"status": "pending"}
    response = await api.client.post(_CANCEL)
    assert (response.status_code, response.json()) == (200, {"status": "none"})
    assert "/accounts/login/cancel" in container.paths()
    assert [a[0] for a in await _chatgpt_audit(env)] == ["login_start"]


async def test_cancel_after_unread_completion_is_completed(api, env, monkeypatch):
    """完了したがまだ読まれていない時の取り消し（前の審査の指摘1）。"""
    container = _Container(monkeypatch)
    await api.client.post(_LOGIN)
    container.login_status = {"status": "completed", "newly_completed": True}
    container.accounts = [_entry(1)]
    response = await api.client.post(_CANCEL)
    assert response.json() == {"status": "completed"}
    await api.client.get(_BASE)
    await api.client.get(_LOGIN)
    assert [a[0] for a in await _chatgpt_audit(env)] == ["login_start", "login_complete"]


@pytest.mark.parametrize("before", [[], [_entry(1, refreshed="2026-12-01T00:00:00Z")]])
async def test_completion_during_cancel_is_reflected(api, env, monkeypatch, before):
    """状態を読んだ後、取り消しが届く前に完了した時は、GET /accounts の読み直しで完了にする。"""
    container = _Container(monkeypatch)
    await api.client.post(_LOGIN)
    container.login_status = {"status": "pending"}
    container.accounts = before

    def _completes():
        container.accounts = [_entry(1, refreshed="2026-12-26T00:00:00Z")]

    container.on_cancel = _completes
    response = await api.client.post(_CANCEL)
    assert response.json() == {"status": "completed"}
    assert container.paths()[-1] == "/accounts"
    assert [a[0] for a in await _chatgpt_audit(env)] == ["login_start", "login_complete"]


async def test_cancel_of_a_second_login_does_not_report_completion(api, env, monkeypatch):
    """登録済みの会社が入れ直しを途中で取り消した時は、完了にしない。"""
    container = _Container(monkeypatch)
    container.accounts = [_entry(1)]
    await api.client.post(_LOGIN)
    container.login_status = {"status": "pending"}
    response = await api.client.post(_CANCEL)
    assert response.json() == {"status": "none"}
    assert [a[0] for a in await _chatgpt_audit(env)] == ["login_start"]


async def test_logout(api, env, monkeypatch):
    container = _Container(monkeypatch)
    response = await api.client.delete(_LOGOUT)
    assert (response.status_code, response.json()) == (200, {"removed": True})
    assert ("POST", "/accounts/logout", {"tenant_id": 1}) in container.requests
    assert [a[0] for a in await _chatgpt_audit(env)] == ["logout"]
    container.logout = (200, {"removed": False})
    await api.client.delete(_LOGOUT)
    assert [a[0] for a in await _chatgpt_audit(env)] == ["logout"]


@pytest.mark.parametrize(
    "answer,down,status,code",
    [
        ((429, {"code": "busy"}), None, 429, "busy"),
        ((500, {"code": "internal"}), None, 503, "not_ready"),
        ((200, {"removed": True}), httpx.ReadTimeout("x"), 504, "timeout"),
    ],
)
async def test_logout_failures(api, env, monkeypatch, answer, down, status, code):
    container = _Container(monkeypatch)
    container.logout = answer
    container.down = down
    response = await api.client.delete(_LOGOUT)
    assert (response.status_code, response.json()["detail"]) == (status, {"code": code})
    assert await _chatgpt_audit(env) == []


async def test_logout_waits_100_seconds(monkeypatch):
    seen: list = []
    real = httpx.AsyncClient

    def factory(*args, **kwargs):
        seen.append(kwargs.get("timeout"))
        kwargs["transport"] = httpx.MockTransport(lambda r: httpx.Response(200, json={"removed": True}))
        return real(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", factory)
    from app.routers import ai_accounts

    await codex_agent.call_accounts(
        "POST", "/accounts/logout", json_body={"tenant_id": 1},
        timeout_seconds=ai_accounts._LOGOUT_TIMEOUT_SECONDS,
    )
    assert seen == [100.0]


# ---- 連携の画面の状態 ---------------------------------------------------------------


@pytest.mark.parametrize(
    "accounts,shared_ready,expected",
    [
        ([], True, {"state": "shared", "same_as_shared": False, "login_pending": False}),
        ([], False, {"state": "none", "same_as_shared": False, "login_pending": False}),
        ([_entry(1)], True, {"state": "own", "same_as_shared": False, "login_pending": False}),
        ([_entry(1, mark="aaaaaaaa")], True, {"state": "own", "same_as_shared": True, "login_pending": False}),
        ([_entry(1, mark="", ready=False)], True, {"state": "own_unready", "same_as_shared": False,
                                                   "login_pending": False}),
        ([_entry(4)], True, {"state": "shared", "same_as_shared": False, "login_pending": False}),
    ],
)
async def test_page_shows_only_own_company_state(api, env, monkeypatch, accounts, shared_ready, expected):
    container = _Container(monkeypatch)
    container.accounts = accounts
    container.shared_ready = shared_ready
    response = await api.client.get(_BASE)
    assert response.json()["chatgpt"] == expected
    for mark in ("aaaaaaaa", "bbbbbbbb"):
        assert mark not in response.text


async def test_page_pending_and_unreachable(api, env, monkeypatch):
    container = _Container(monkeypatch)
    container.login_status = {"status": "pending"}
    assert (await api.client.get(_BASE)).json()["chatgpt"]["login_pending"] is True
    container.down = httpx.ConnectError("x")
    response = await api.client.get(_BASE)
    assert response.status_code == 200
    assert response.json()["chatgpt"] == {"state": "unknown", "same_as_shared": False, "login_pending": False}


# ---- スーパー管理の一覧 -------------------------------------------------------------


@pytest.fixture()
async def admin(env, monkeypatch):
    from app.auth import dependencies as deps
    from app.database import get_db
    from app.main import app

    engine = create_async_engine(_url(env.dbname), connect_args={"server_settings": {"role": _APP_ROLE}})
    factory = async_sessionmaker(engine, expire_on_commit=False)
    await env.run("UPDATE public.tenants SET is_active = TRUE WHERE id IN (1, 4)")
    user = type("U", (), {"id": 902, "tenant_id": 1, "email": "u902@example.test", "is_super_admin": True})()

    async def _db():
        async with factory() as s:
            yield s

    saved = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[deps.get_current_user] = lambda: user
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:

            async def _tenants() -> dict[int, dict]:
                response = await client.get("/api/v1/super-admin/ai-jobs")
                assert response.status_code == 200, response.text
                return {t["tenant_id"]: t for t in response.json()["tenants"]}

            yield _tenants
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)
        await engine.dispose()


async def test_super_admin_account_column_and_duplicates(admin, env, monkeypatch):
    await env.run(
        "INSERT INTO public.tenant_features (tenant_id, feature_key, enabled) VALUES (4, 'codex_subscription', true)"
        " ON CONFLICT DO NOTHING"
    )
    await _assign_codex(env, 1)
    await _assign_codex(env, 4)
    container = _Container(monkeypatch)
    rows = await admin()
    assert [(rows[t]["account"], rows[t]["account_duplicated"]) for t in (1, 4)] == [("shared", False)] * 2
    container.accounts = [_entry(1, mark="cccccccc"), _entry(4, mark="cccccccc")]
    rows = await admin()
    assert [(rows[t]["account"], rows[t]["account_duplicated"]) for t in (1, 4)] == [("own", True)] * 2
    container.accounts = [_entry(1, mark="cccccccc"), _entry(4, mark="dddddddd")]
    rows = await admin()
    assert [(rows[t]["account"], rows[t]["account_duplicated"]) for t in (1, 4)] == [("own", False)] * 2
    container.down = httpx.ConnectError("x")
    rows = await admin()
    assert [(rows[t]["account"], rows[t]["account_duplicated"]) for t in (1, 4)] == [("unknown", False)] * 2
