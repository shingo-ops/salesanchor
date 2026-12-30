"""ADR-1058 段2: AI の担当の画面の API の試験（DB 不要。担当表の読み書きは差し替える）。

K10（スーパー管理だけ）・判定の順 404 → 409 → 422・K11（switchable）・ログインの○×・K4（鍵とメールが出ない）。
本物の DB での切り替えと履歴（K9）は tests/ops/test_ai_job_assignments_db.py。
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models import User
from app.routers import super_admin_ai_jobs as mod
from app.services.ai_assignment import (
    AiChoice,
    AiChoiceMismatch,
    AiJobHistoryRow,
    AiJobNotFound,
    AiJobNotWired,
    AiJobRow,
    TenantJobAssignment,
    TenantTranslationRow,
)
from app.services.llm_budget import USAGE_SDKS, USAGE_SDKS_BY_PROVIDER

_JOB_KEYS = [
    "line_extraction",
    "secretary_intent",
    "translation_inbound",
    "translation_inbound_escalation",
    "translation_outbound",
]

_FAKE_GEMINI_KEY = "AIza" + "x" * 35

_K4_PATTERNS = [
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"eyJ[A-Za-z0-9_-]{10,}\."),
    re.compile(r"refresh_token"),
    re.compile(r"access_token"),
]


class _FakeDb:
    def __init__(self):
        self.commit = AsyncMock()
        self.rollback = AsyncMock()


def _user(*, super_admin: bool, role: str) -> User:
    """role は試験の読みやすさのための名前だけ（User に role の列は無い。判定は is_super_admin だけ）。"""
    return User(
        id=7,
        tenant_id=1,
        username=f"u7-{role}",
        email="u7@example.test",
        full_name="担当者",
        is_super_admin=super_admin,
    )


def _app(db: _FakeDb, user: User | None) -> FastAPI:
    app = FastAPI()
    app.include_router(mod.router, prefix="/api/v1")

    async def _db():
        yield db

    app.dependency_overrides[get_db] = _db
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    return app


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def _jobs() -> list[AiJobRow]:
    rows = []
    for i, key in enumerate(_JOB_KEYS, start=1):
        if key == "secretary_intent":
            rows.append(AiJobRow(key, i, "claude", "sonnet", (AiChoice(i, "claude", "sonnet"),)))
        else:
            rows.append(
                AiJobRow(key, i, "gemini", "gemini-3.1-flash-lite", (AiChoice(i, "gemini", "gemini-3.1-flash-lite"),))
            )
    return rows


def _stats(**over) -> dict:
    base = {
        "last_ok_at": None,
        "count_24h": 0,
        "failed_24h": 0,
        "newest_error_code": None,
        "last_error_code": None,
        "last_error_at": None,
    }
    base.update(over)
    return base


def _tenant_stats(**over) -> dict:
    base = {"last_ok_at": None, "newest_error_code": None, "last_error_code": None, "last_error_at": None}
    base.update(over)
    return base


def _tenant(tenant_id: int, provider: str) -> TenantTranslationRow:
    model = "gpt-5.6-terra" if provider == "codex" else "gemini-3.5-flash-lite"
    keys = ("translation_inbound", "translation_inbound_escalation", "translation_outbound")
    return TenantTranslationRow(
        tenant_id, f"会社{tenant_id}", tuple(TenantJobAssignment(k, provider, model) for k in keys)
    )


@pytest.fixture()
def wired(monkeypatch):
    """担当表の読み書き・使用の記録・容器の /health を差し替える。"""
    monkeypatch.setenv("GEMINI_API_KEY", _FAKE_GEMINI_KEY)
    monkeypatch.setattr(mod, "list_ai_jobs", AsyncMock(return_value=_jobs()))
    monkeypatch.setattr(mod, "list_tenant_translations", AsyncMock(return_value=[]))
    monkeypatch.setattr(
        mod, "_load_tenant_access", AsyncMock(return_value=mod._TenantAccess({}, frozenset({1, 4})))
    )
    monkeypatch.setattr(mod, "_tenant_usage_stats", AsyncMock(return_value=_tenant_stats()))
    monkeypatch.setattr(mod, "_usage_stats", AsyncMock(return_value=_stats()))
    monkeypatch.setattr(mod, "_secretary_health", AsyncMock(return_value={"ready": True, "last_refresh": None}))
    change = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "change_ai_assignment", change)
    # 切り替える前の試し（本物の DB の試験は test_ai_uses_pg.py）
    monkeypatch.setattr(mod, "codex_switch_test_model", AsyncMock(return_value=None))
    history = AsyncMock(
        return_value=[
            AiJobHistoryRow(
                "secretary_intent",
                "claude",
                "sonnet",
                "claude",
                "sonnet",
                "担当者",
                7,
                datetime(2026, 11, 3, 12, 0, tzinfo=timezone.utc),
            )
        ]
    )
    monkeypatch.setattr(mod, "list_ai_job_history", history)
    return {"change": change, "history": history}


# --- K10: スーパー管理だけ ---------------------------------------------------------


@pytest.mark.asyncio
async def test_k10_tenant_admin_gets_403(wired):
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=False, role="admin"))) as c:
        r = await c.put("/api/v1/super-admin/ai-jobs/secretary_intent", json={"choice_id": 1})
    assert r.status_code == 403, r.text
    wired["change"].assert_not_awaited()


@pytest.mark.asyncio
async def test_k10_general_user_gets_403(wired):
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=False, role="staff"))) as c:
        r = await c.put("/api/v1/super-admin/ai-jobs/secretary_intent", json={"choice_id": 1})
    assert r.status_code == 403, r.text
    wired["change"].assert_not_awaited()


@pytest.mark.asyncio
async def test_k10_no_login_gets_401(wired):
    db = _FakeDb()
    async with _client(_app(db, None)) as c:
        r = await c.put("/api/v1/super-admin/ai-jobs/secretary_intent", json={"choice_id": 1})
    assert r.status_code == 401, r.text
    wired["change"].assert_not_awaited()


@pytest.mark.asyncio
async def test_get_routes_are_super_admin_only(wired):
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=False, role="admin"))) as c:
        r1 = await c.get("/api/v1/super-admin/ai-jobs")
        r2 = await c.get("/api/v1/super-admin/ai-jobs/history")
    assert (r1.status_code, r2.status_code) == (403, 403)


# --- PUT の失敗の返事（判定の順は本物の DB の試験で見る） -----------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("exc", "status", "code"),
    [
        (AiJobNotFound("nope"), 404, "not_found"),
        (AiJobNotWired("line_extraction"), 409, "not_wired"),
        (AiChoiceMismatch(99), 422, "choice_mismatch"),
    ],
)
async def test_put_errors_have_code_and_do_not_commit(wired, exc, status, code):
    wired["change"].side_effect = exc
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        r = await c.put("/api/v1/super-admin/ai-jobs/secretary_intent", json={"choice_id": 1})
    assert r.status_code == status, r.text
    assert r.json() == {"detail": {"code": code}}
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_put_success_commits_and_returns_get_row_shape(wired):
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        put = await c.put("/api/v1/super-admin/ai-jobs/secretary_intent", json={"choice_id": 2})
        got = await c.get("/api/v1/super-admin/ai-jobs")
    assert put.status_code == 200, put.text
    wired["change"].assert_awaited_once_with(db, "secretary_intent", 2, 7)
    db.commit.assert_awaited_once()
    row = next(j for j in got.json()["jobs"] if j["job_key"] == "secretary_intent")
    assert set(put.json()) == set(row)
    assert put.json()["job_key"] == "secretary_intent"


# --- K11: switchable ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_k11_only_secretary_is_switchable(wired):
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        r = await c.get("/api/v1/super-admin/ai-jobs")
    assert r.status_code == 200, r.text
    jobs = r.json()["jobs"]
    assert sorted(j["job_key"] for j in jobs) == _JOB_KEYS
    assert {j["job_key"]: j["switchable"] for j in jobs} == {k: k == "secretary_intent" for k in _JOB_KEYS}
    assert all(j["login_refreshed_at"] is None for j in jobs)


# --- ログインの○×（design.md §6 の①②③） ------------------------------------------


@pytest.mark.parametrize(
    ("provider", "newest", "key", "ready", "expected"),
    [
        ("gemini", None, True, None, (True, None)),
        ("gemini", "auth_failed", True, None, (False, "auth_failed")),
        ("gemini", None, False, None, (False, "key_missing")),
        ("gemini", "auth_failed", False, None, (False, "auth_failed")),
        ("gemini", "timeout", True, None, (True, None)),
        ("claude", None, False, True, (True, None)),
        ("claude", None, True, False, (False, "not_ready")),
        ("claude", "auth_failed", True, False, (False, "auth_failed")),
        ("codex", None, False, False, (False, "not_ready")),
    ],
)
def test_login_state(provider, newest, key, ready, expected):
    assert mod._login_state(provider, newest, key, ready) == expected


@pytest.mark.asyncio
async def test_secretary_row_is_not_ready_when_agent_is_down(wired, monkeypatch):
    monkeypatch.setattr(mod, "_secretary_health", AsyncMock(return_value=None))
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        r = await c.get("/api/v1/super-admin/ai-jobs")
    row = next(j for j in r.json()["jobs"] if j["job_key"] == "secretary_intent")
    assert (row["login_ok"], row["login_reason"]) == (False, "not_ready")


@pytest.mark.asyncio
async def test_gemini_rows_are_key_missing_without_key(wired, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        r = await c.get("/api/v1/super-admin/ai-jobs")
    rows = [j for j in r.json()["jobs"] if j["provider"] == "gemini"]
    assert len(rows) == 4
    assert all((j["login_ok"], j["login_reason"]) == (False, "key_missing") for j in rows)


@pytest.mark.asyncio
async def test_agent_health_unreachable_is_none():
    """容器に届かない時は例外を出さず None（2 秒の打ち切りと同じ扱い）。"""
    assert await mod._secretary_health("http://127.0.0.1:9") is None


def test_usage_sdks_belong_to_exactly_one_provider():
    """USAGE_SDKS のどの値もどれか1つの provider に属する（design.md §6 の①）。"""
    for sdk in USAGE_SDKS:
        owners = [p for p, sdks in USAGE_SDKS_BY_PROVIDER.items() if sdk in sdks]
        assert len(owners) == 1, (sdk, owners)
    assert set().union(*USAGE_SDKS_BY_PROVIDER.values()) == set(USAGE_SDKS)
    assert set(USAGE_SDKS_BY_PROVIDER) == {"gemini", "codex", "claude", "google_tts", "openai"}


# --- 履歴 -------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_history_limit_default_and_bounds(wired):
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        ok = await c.get("/api/v1/super-admin/ai-jobs/history")
        low = await c.get("/api/v1/super-admin/ai-jobs/history?limit=0")
        high = await c.get("/api/v1/super-admin/ai-jobs/history?limit=201")
    assert ok.status_code == 200, ok.text
    wired["history"].assert_awaited_once_with(db, 50)
    assert (low.status_code, high.status_code) == (422, 422)
    item = ok.json()["items"][0]
    assert item["old"] == {"provider": "claude", "model": "sonnet"}
    assert item["changed_by_name"] == "担当者"
    assert item["changed_by_id"] == 7


# --- K4: 鍵・メールが出ない -------------------------------------------------------------


@pytest.mark.asyncio
async def test_k4_responses_have_no_secret_or_email(wired):
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        jobs = await c.get("/api/v1/super-admin/ai-jobs")
        history = await c.get("/api/v1/super-admin/ai-jobs/history")
    for r in (jobs, history):
        assert r.status_code == 200, r.text
        for pattern in _K4_PATTERNS:
            assert pattern.search(r.text) is None, (pattern.pattern, r.text)


# --- ADR-1058 段3: ChatGPT の容器の ready とログインの更新日時 ------------------------


def _codex_jobs() -> list[AiJobRow]:
    rows = _jobs()
    return [
        AiJobRow(j.job_key, j.choice_id, "codex", "gpt-5.6-luna", (AiChoice(j.choice_id, "codex", "gpt-5.6-luna"),))
        if j.job_key == "secretary_intent"
        else j
        for j in rows
    ]


@pytest.mark.asyncio
async def test_codex_row_reads_codex_health_and_refreshed_at(wired, monkeypatch):
    monkeypatch.setattr(mod, "list_ai_jobs", AsyncMock(return_value=_codex_jobs()))
    health = AsyncMock(return_value={"ready": True, "last_refresh": "2026-11-11T00:00:00.123456789Z"})
    monkeypatch.setattr(mod, "_secretary_health", health)
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        r = await c.get("/api/v1/super-admin/ai-jobs")
    assert r.status_code == 200, r.text
    health.assert_awaited_once()
    from app.services.codex_agent import agent_url

    assert health.await_args.args == (agent_url("codex"),)
    row = next(j for j in r.json()["jobs"] if j["job_key"] == "secretary_intent")
    assert (row["login_ok"], row["login_reason"]) == (True, None)
    got = datetime.fromisoformat(row["login_refreshed_at"].replace("Z", "+00:00"))
    assert got == datetime(2026, 11, 11, 0, 0, 0, 123456, tzinfo=timezone.utc)
    others = [j for j in r.json()["jobs"] if j["job_key"] != "secretary_intent"]
    assert all(j["login_refreshed_at"] is None for j in others)


@pytest.mark.asyncio
async def test_claude_row_has_no_refreshed_at(wired, monkeypatch):
    monkeypatch.setattr(
        mod, "_secretary_health", AsyncMock(return_value={"ready": True, "last_refresh": "2026-11-11T00:00:00Z"})
    )
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        r = await c.get("/api/v1/super-admin/ai-jobs")
    row = next(j for j in r.json()["jobs"] if j["job_key"] == "secretary_intent")
    assert row["login_ok"] is True
    assert row["login_refreshed_at"] is None


@pytest.mark.asyncio
async def test_codex_row_not_logged_in_is_not_ready(wired, monkeypatch):
    monkeypatch.setattr(mod, "list_ai_jobs", AsyncMock(return_value=_codex_jobs()))
    monkeypatch.setattr(mod, "_secretary_health", AsyncMock(return_value={"ready": False, "last_refresh": None}))
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        r = await c.get("/api/v1/super-admin/ai-jobs")
    row = next(j for j in r.json()["jobs"] if j["job_key"] == "secretary_intent")
    assert (row["login_ok"], row["login_reason"], row["login_refreshed_at"]) == (False, "not_ready", None)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-11-11T00:00:00Z", datetime(2026, 11, 11, tzinfo=timezone.utc)),
        ("2026-11-11T09:00:00+09:00", datetime(2026, 11, 11, tzinfo=timezone.utc)),
        ("2026-11-11T00:00:00.5Z", datetime(2026, 11, 11, 0, 0, 0, 500000, tzinfo=timezone.utc)),
        ("2026-11-11", None),
        ("あした", None),
        (123, None),
        (None, None),
        ("2026-13-40T00:00:00Z", None),
    ],
)
def test_parse_refreshed(value, expected):
    assert mod._parse_refreshed(value) == expected


# --- 会社ごとの翻訳（inbox-translation-chatgpt design.md §3-4） -------------------------


async def _get_jobs():
    async with _client(_app(_FakeDb(), _user(super_admin=True, role="admin"))) as c:
        return await c.get("/api/v1/super-admin/ai-jobs")


@pytest.mark.asyncio
async def test_login_is_shown_only_for_chatgpt_company_and_container_is_asked_once(wired, monkeypatch):
    monkeypatch.setattr(mod, "list_ai_jobs", AsyncMock(return_value=_codex_jobs()))
    monkeypatch.setattr(
        mod, "list_tenant_translations",
        AsyncMock(return_value=[_tenant(1, "codex"), _tenant(2, "gemini"), _tenant(4, "codex")]),
    )
    health = AsyncMock(return_value={"ready": True, "last_refresh": "2026-11-11T00:00:00Z"})
    monkeypatch.setattr(mod, "_secretary_health", health)
    r = await _get_jobs()
    assert r.status_code == 200, r.text
    health.assert_awaited_once()
    tenants = {t["tenant_id"]: t for t in r.json()["tenants"]}
    assert [(tenants[i]["provider"], tenants[i]["login_ok"]) for i in (1, 2, 4)] == [
        ("codex", True), ("gemini", None), ("codex", True),
    ]
    assert tenants[1]["login_refreshed_at"] is not None
    assert tenants[2]["login_refreshed_at"] is None
    assert tenants[2]["login_reason"] is None


@pytest.mark.asyncio
async def test_chatgpt_company_is_not_ready_when_container_is_down(wired, monkeypatch):
    monkeypatch.setattr(mod, "list_tenant_translations", AsyncMock(return_value=[_tenant(1, "codex")]))
    monkeypatch.setattr(mod, "_secretary_health", AsyncMock(return_value=None))
    r = await _get_jobs()
    row = r.json()["tenants"][0]
    assert (row["login_ok"], row["login_reason"]) == (False, "not_ready")


def _wire_accounts(monkeypatch, tenants, accounts, health):
    monkeypatch.setattr(mod, "list_tenant_translations", AsyncMock(return_value=[_tenant(i, "codex") for i in tenants]))
    monkeypatch.setattr(mod, "_secretary_health", AsyncMock(return_value=health))
    monkeypatch.setattr(
        mod.codex_agent, "call_accounts", AsyncMock(return_value=(200, {"accounts": accounts}))
    )


def _login_of(row: dict) -> tuple:
    at = row["login_refreshed_at"]
    return (row["login_ok"], row["login_reason"], at and datetime.fromisoformat(at.replace("Z", "+00:00")))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("shared_health", "shared_login"),
    [
        (
            {"ready": True, "last_refresh": "2026-11-11T00:00:00Z"},
            (True, None, datetime(2026, 11, 11, tzinfo=timezone.utc)),
        ),
        ({"ready": False, "last_refresh": None}, (False, "not_ready", None)),
    ],
)
async def test_registered_company_shows_its_own_login(wired, monkeypatch, shared_health, shared_login):
    own_at = "2026-12-20T00:00:00Z"
    _wire_accounts(
        monkeypatch,
        (1, 2, 4),
        [
            {"tenant_id": 1, "ready": True, "last_refresh": own_at},
            {"tenant_id": 2, "ready": False, "last_refresh": own_at},
        ],
        shared_health,
    )
    r = await _get_jobs()
    assert r.status_code == 200, r.text
    tenants = {t["tenant_id"]: t for t in r.json()["tenants"]}
    assert _login_of(tenants[1]) == (True, None, datetime(2026, 12, 20, tzinfo=timezone.utc))
    assert _login_of(tenants[2]) == (False, "not_ready", None)
    assert _login_of(tenants[4]) == shared_login


@pytest.mark.asyncio
async def test_registered_company_keeps_auth_failed_first(wired, monkeypatch):
    _wire_accounts(monkeypatch, (1,), [{"tenant_id": 1, "ready": False}], {"ready": True, "last_refresh": None})
    monkeypatch.setattr(
        mod, "_tenant_usage_stats", AsyncMock(return_value=_tenant_stats(newest_error_code="auth_failed"))
    )
    r = await _get_jobs()
    assert _login_of(r.json()["tenants"][0]) == (False, "auth_failed", None)


@pytest.mark.asyncio
async def test_tenant_switch_commits_and_returns_row(wired, monkeypatch):
    change = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "change_tenant_translation", change)
    monkeypatch.setattr(mod, "list_tenant_translations", AsyncMock(return_value=[_tenant(1, "codex")]))
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        r = await c.put("/api/v1/super-admin/ai-jobs/tenants/1", json={"provider": "codex"})
    assert r.status_code == 200, r.text
    change.assert_awaited_once_with(db, 1, "codex", 7)
    db.commit.assert_awaited_once()
    assert (r.json()["tenant_id"], r.json()["provider"]) == (1, "codex")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("exc", "status", "code"),
    [(AiJobNotFound(9), 404, "not_found"), (AiChoiceMismatch("x"), 422, "choice_mismatch")],
)
async def test_tenant_switch_failure_rolls_back(wired, monkeypatch, exc, status, code):
    monkeypatch.setattr(mod, "change_tenant_translation", AsyncMock(side_effect=exc))
    db = _FakeDb()
    async with _client(_app(db, _user(super_admin=True, role="admin"))) as c:
        r = await c.put("/api/v1/super-admin/ai-jobs/tenants/9", json={"provider": "codex"})
    assert (r.status_code, r.json()) == (status, {"detail": {"code": code}})
    db.commit.assert_not_awaited()
    db.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_tenant_switch_is_super_admin_only(wired, monkeypatch):
    change = AsyncMock()
    monkeypatch.setattr(mod, "change_tenant_translation", change)
    async with _client(_app(_FakeDb(), _user(super_admin=False, role="admin"))) as c:
        r = await c.put("/api/v1/super-admin/ai-jobs/tenants/1", json={"provider": "codex"})
    assert r.status_code == 403, r.text
    change.assert_not_awaited()


@pytest.mark.asyncio
async def test_history_has_company(wired):
    wired["history"].return_value = [
        AiJobHistoryRow("translation_outbound", None, None, "codex", "m", None, None,
                        datetime(2026, 12, 23, tzinfo=timezone.utc), tenant_id, name)
        for tenant_id, name in ((None, None), (1, "会社1"), (9, None))
    ]
    async with _client(_app(_FakeDb(), _user(super_admin=True, role="admin"))) as c:
        r = await c.get("/api/v1/super-admin/ai-jobs/history")
    assert [(i["tenant_id"], i["tenant_name"]) for i in r.json()["items"]] == [(None, None), (1, "会社1"), (9, None)]


async def test_tenant_rows_show_secretary(wired, monkeypatch):
    """会社が自分で選んだ秘書の AI を運営が見られる。秘書の入口が無い会社は null。"""
    monkeypatch.setattr(mod, "list_tenant_translations", AsyncMock(return_value=[_tenant(1, "gemini"), _tenant(2, "gemini")]))
    monkeypatch.setattr(mod, "_chatgpt_accounts", AsyncMock(return_value=None))
    monkeypatch.setattr(mod, "set_operator_context", AsyncMock())
    monkeypatch.setattr(mod, "reset_operator_context", AsyncMock())
    access = mod._TenantAccess({}, frozenset({1}), {1: ("claude", "sonnet", False)})
    monkeypatch.setattr(mod, "_load_tenant_access", AsyncMock(return_value=access))
    async with _client(_app(_FakeDb(), _user(super_admin=True, role="admin"))) as c:
        r = await c.get("/api/v1/super-admin/ai-jobs")
    assert r.status_code == 200, r.text
    assert [t["secretary"] for t in r.json()["tenants"]] == [
        {"provider": "claude", "model": "sonnet", "uses_global": False},
        None,
    ]
