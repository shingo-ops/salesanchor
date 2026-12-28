"""AI の使い所の一覧と、会社ごとの選択（docs/handoff/ai-tenant-choice/design.md）。実 PostgreSQL が必要。

アプリの接続は RLS が効く役 salesanchor_app（test_ai_credentials_pg.py の env・api を使う）。
容器は差し替える。鍵もログインも作り物。

見るもの: B1〜B6・B8〜B11（設計の受け入れ基準）。
"""

from __future__ import annotations

import httpx
import pytest

from app.services import ai_credentials, codex_agent
from app.services.ai_assignment import (
    AiAssignment,
    AiChoiceMismatch,
    AiJobNotFound,
    AiSwitchNotAllowed,
    change_tenant_secretary,
    change_tenant_translation,
    get_ai_assignment,
    list_tenant_secretaries,
    list_tenant_translations,
)
from tests.test_ai_credentials_pg import (  # noqa: F401  env・api は fixture
    _BASE,
    _KEY_1,
    _MIGRATIONS_DIR,
    _Env,
    _url,
    api,
    env,
    pytestmark,
)
from tests.test_chatgpt_login_pg import _Container, _entry

_JOBS = ["translation_inbound", "translation_inbound_escalation", "translation_outbound"]
_MIGRATION = "20261228_100000_allow_secretary_tenant_assignment.sql"
_USES = f"{_BASE}/uses"
_AUDIT_TABLE = "ai_job_tenant_assignments"


async def _feature(env: _Env, tenant_id: int, key: str, enabled: bool = True) -> None:
    await env.run(
        "INSERT INTO public.tenant_features (tenant_id, feature_key, enabled) VALUES (:t, :k, :e)"
        " ON CONFLICT (tenant_id, feature_key) DO UPDATE SET enabled = EXCLUDED.enabled",
        {"t": tenant_id, "k": key, "e": enabled},
    )


async def _set_global(env: _Env, job_key: str, provider: str, model: str) -> None:
    await env.run(
        "UPDATE public.ai_job_assignments SET choice_id = (SELECT id FROM public.ai_job_choices"
        " WHERE job_key = :j AND provider = :p AND model = :m) WHERE job_key = :j",
        {"j": job_key, "p": provider, "m": model},
    )


async def _global(env: _Env, job_key: str) -> tuple[str, str]:
    rows = await env.run(
        "SELECT c.provider, c.model FROM public.ai_job_assignments a JOIN public.ai_job_choices c"
        " ON c.id = a.choice_id WHERE a.job_key = :j",
        {"j": job_key},
    )
    return rows[0]


async def _company(env: _Env, tenant_id: int, job_key: str) -> tuple[str, str] | None:
    rows = await env.run(
        "SELECT c.provider, c.model FROM public.ai_job_tenant_assignments a JOIN public.ai_job_choices c"
        " ON c.id = a.choice_id WHERE a.tenant_id = :t AND a.job_key = :j",
        {"t": tenant_id, "j": job_key},
    )
    return rows[0] if rows else None


async def _set_company(env: _Env, tenant_id: int, job_key: str, provider: str, model: str) -> None:
    await env.run(
        "INSERT INTO public.ai_job_tenant_assignments (tenant_id, job_key, choice_id)"
        " SELECT :t, :j, id FROM public.ai_job_choices WHERE job_key = :j AND provider = :p AND model = :m"
        " ON CONFLICT (tenant_id, job_key) DO UPDATE SET choice_id = EXCLUDED.choice_id",
        {"t": tenant_id, "j": job_key, "p": provider, "m": model},
    )


async def _snapshot(env: _Env) -> tuple:
    return (
        await env.run("SELECT * FROM public.ai_job_tenant_assignments ORDER BY tenant_id, job_key"),
        await env.run("SELECT * FROM public.ai_job_assignment_history ORDER BY id"),
        await env.run("SELECT * FROM tenant_001.audit_logs ORDER BY id"),
    )


async def _audit(env: _Env) -> list[tuple]:
    return await env.run(
        "SELECT action, user_id, old_data, new_data FROM tenant_001.audit_logs WHERE table_name = :t ORDER BY id",
        {"t": _AUDIT_TABLE},
    )


class _Claude:
    """claude の容器の /health の代わり。呼ばれた時の呼び手の取引の状態を覚える。"""

    def __init__(self, monkeypatch, api, ready: bool | None = True):
        self.ready = ready
        self.calls: list[str] = []
        self.in_transaction: list[bool] = []

        async def health(url, timeout_seconds=None):
            self.calls.append(url)
            self.in_transaction.append(api.sessions[-1].in_transaction())
            return None if self.ready is None else {"ready": self.ready}

        monkeypatch.setattr(codex_agent, "agent_health", health)


@pytest.fixture()
async def world(api, env, monkeypatch):
    """会社1は秘書の入口あり・月額の印あり。容器は両方とも ready、会社1の ChatGPT は自社のログイン。"""
    await _feature(env, 1, "secretary_chat")
    await _feature(env, 1, "codex_subscription")
    await _feature(env, 4, "secretary_chat")
    await _feature(env, 4, "codex_subscription")
    await _set_global(env, "secretary_intent", "codex", "gpt-5.6-terra")
    container = _Container(monkeypatch)
    container.accounts = [_entry(1)]
    claude = _Claude(monkeypatch, api)
    return api, env, container, claude


async def _uses(api) -> dict[str, dict]:
    response = await api.client.get(_BASE)
    assert response.status_code == 200, response.text
    return {u["use_key"]: u for u in response.json()["uses"]}


async def _put(api, use_key: str, provider: str, model: str, **extra):
    return await api.client.put(f"{_USES}/{use_key}", json={"provider": provider, "model": model, **extra})


def _reasons(use: dict) -> dict[tuple[str, str], str | None]:
    return {(c["provider"], c["model"]): c["reason"] for c in use["choices"]}


# ---- 一覧（B8・B9・B10） -----------------------------------------------------------


async def test_list_without_secretary_has_two_rows_and_no_claude_call(api, env, monkeypatch):
    claude = _Claude(monkeypatch, api)
    _Container(monkeypatch)
    response = await api.client.get(_BASE)
    assert response.status_code == 200, response.text
    uses = response.json()["uses"]
    assert [u["use_key"] for u in uses] == ["translation", "line_extraction"]
    assert claude.calls == []
    extraction = uses[1]
    provider, model = await _global(env, "line_extraction")
    assert extraction == {
        "use_key": "line_extraction", "provider": provider, "model": model, "uses_default": True,
        "account": "shared", "changeable": False, "choices": [],
    }


async def test_list_with_secretary_has_four_rows(world):
    api, env, _, claude = world
    response = await api.client.get(_BASE)
    uses = response.json()["uses"]
    assert [u["use_key"] for u in uses] == ["translation", "secretary", "secretary_voice", "line_extraction"]
    by_key = {u["use_key"]: u for u in uses}
    translation = by_key["translation"]
    assert (translation["provider"], translation["model"]) == await _company_or_global(env, 1, "translation_inbound")
    # 会社1は翻訳の会社の行がある（20261223 の移行が入れる）。秘書の行は無い
    assert translation["uses_default"] is False and translation["changeable"] is True
    assert [c["provider"] for c in translation["choices"]] == ["gemini", "codex", "openai"]
    assert translation["choices"][2]["reason"] == "key_missing"
    secretary = by_key["secretary"]
    assert (secretary["provider"], secretary["model"]) == ("codex", "gpt-5.6-terra")
    assert (secretary["account"], secretary["uses_default"]) == ("own", True)
    rows = await env.run("SELECT provider, model FROM public.ai_job_choices WHERE job_key = 'secretary_intent'")
    assert sorted(_reasons(secretary)) == sorted(rows)
    assert set(_reasons(secretary).values()) == {None}
    assert by_key["secretary_voice"] == {
        "use_key": "secretary_voice", "provider": "google", "model": None, "uses_default": False,
        "account": "shared", "changeable": False, "choices": [],
    }
    assert claude.calls == [codex_agent.agent_url("claude")]
    assert claude.in_transaction == [False]  # B9


async def _company_or_global(env: _Env, tenant_id: int, job_key: str) -> tuple[str, str]:
    return await _company(env, tenant_id, job_key) or await _global(env, job_key)


@pytest.mark.parametrize("ready", [False, None])
async def test_claude_not_ready_is_not_selectable(world, ready):
    api, env, _, claude = world
    claude.ready = ready
    secretary = (await _uses(api))["secretary"]
    assert _reasons(secretary)[("claude", "sonnet")] == "not_ready"


async def test_codex_reasons(world):
    api, env, container, _ = world
    container.accounts = []
    container.shared_ready = False
    uses = await _uses(api)
    assert uses["secretary"]["account"] == "none"
    assert _reasons(uses["translation"])[("codex", "gpt-5.6-terra")] == "not_ready"
    await _feature(env, 1, "codex_subscription", False)
    uses = await _uses(api)
    assert _reasons(uses["translation"])[("codex", "gpt-5.6-terra")] == "codex_not_allowed"
    assert {r for (p, _), r in _reasons(uses["secretary"]).items() if p == "codex"} == {"codex_not_allowed"}


async def test_gemini_is_hidden_when_a_global_job_is_not_gemini(world):
    api, env, _, _ = world
    await _set_global(env, "translation_outbound", "codex", "gpt-5.6-terra")
    translation = (await _uses(api))["translation"]
    # 今の担当（gemini）は選択肢に無いので先頭に足す
    assert translation["choices"][0]["provider"] == translation["provider"] == "gemini"
    assert [c["provider"] for c in translation["choices"]] == ["gemini", "codex", "openai"]
    assert translation["choices"][0]["reason"] is None


async def test_key_routes_keep_uses_null(world, monkeypatch):
    api, env, _, _ = world
    s = await env.session(1)
    await ai_credentials.save_key(s, 1, "gemini", _KEY_1, None)
    await s.commit()
    response = await api.client.delete(f"{_BASE}/keys/gemini")
    assert response.status_code == 200 and response.json()["uses"] is None


async def test_listed_translation_model_is_the_one_that_gets_saved(world):
    """B10: 同じ AI の選択肢が2つある状態。"""
    api, env, _, _ = world
    for job in _JOBS:
        await env.run(
            "INSERT INTO public.ai_job_choices (job_key, provider, model) VALUES (:j, 'codex', 'newer-model')",
            {"j": job},
        )
    listed = [c for c in (await _uses(api))["translation"]["choices"] if c["provider"] == "codex"]
    assert [c["model"] for c in listed] == ["newer-model"]
    assert (await _put(api, "translation", "codex", "newer-model")).status_code == 204
    for job in _JOBS:
        assert await _company(env, 1, job) == ("codex", "newer-model")


async def test_current_old_model_is_listed_first_and_saving_it_writes_nothing(world):
    api, env, _, _ = world
    for job in _JOBS:
        await _set_company(env, 1, job, "codex", "gpt-5.6-terra")
        await env.run(
            "INSERT INTO public.ai_job_choices (job_key, provider, model) VALUES (:j, 'codex', 'newer-model')",
            {"j": job},
        )
    translation = (await _uses(api))["translation"]
    assert translation["choices"][0] == {"provider": "codex", "model": "gpt-5.6-terra", "reason": None}
    assert translation["uses_default"] is False
    before = await _snapshot(env)
    assert (await _put(api, "translation", "codex", "gpt-5.6-terra")).status_code == 204
    assert await _snapshot(env) == before


# ---- 切り替え（B1・B2・B3・B4） ----------------------------------------------------


async def test_admin_switches_translation(world):
    """B2: 3つの仕事が一度に変わり、履歴が3行・監査ログが1行。"""
    api, env, _, _ = world
    before = {job: await _company_or_global(env, 1, job) for job in _JOBS}
    history = await env.run("SELECT count(*) FROM public.ai_job_assignment_history")
    response = await _put(api, "translation", "codex", "gpt-5.6-terra")
    assert response.status_code == 204, response.text
    for job in _JOBS:
        assert await _company(env, 1, job) == ("codex", "gpt-5.6-terra")
        assert await _company(env, 4, job) != ("codex", "gpt-5.6-terra")
    after = await env.run("SELECT count(*) FROM public.ai_job_assignment_history")
    assert after[0][0] - history[0][0] == 3
    assert await env.run(
        "SELECT DISTINCT tenant_id, changed_by FROM public.ai_job_assignment_history WHERE tenant_id IS NOT NULL"
    ) == [(1, 901)]
    assert await _audit(env) == [
        (
            "update",
            901,
            {"use": "translation", "provider": before["translation_inbound"][0],
             "model": before["translation_inbound"][1]},
            {"use": "translation", "provider": "codex", "model": "gpt-5.6-terra"},
        )
    ]


async def test_admin_switches_only_own_secretary(world):
    """B1 と、会社4の担当が変わらないこと。本文に会社の番号を足しても使わない。"""
    api, env, _, _ = world
    translation_before = {job: await _company(env, 1, job) for job in _JOBS}
    response = await _put(api, "secretary", "claude", "sonnet", tenant_id=4)
    assert response.status_code == 204, response.text
    s1 = await env.session(1)
    assert await get_ai_assignment(s1, "secretary_intent", 1) == AiAssignment("claude", "sonnet")
    s4 = await env.session(4)
    assert await get_ai_assignment(s4, "secretary_intent", 4) == AiAssignment("codex", "gpt-5.6-terra")
    assert await env.run("SELECT tenant_id, job_key FROM public.ai_job_tenant_assignments"
                         " WHERE job_key = 'secretary_intent'") == [(1, "secretary_intent")]
    history = await env.run(
        "SELECT job_key, tenant_id, old_choice_id IS NOT NULL FROM public.ai_job_assignment_history"
        " WHERE job_key = 'secretary_intent' AND tenant_id IS NOT NULL"
    )
    assert history == [("secretary_intent", 1, True)]
    assert len(await _audit(env)) == 1
    uses = await _uses(api)
    assert (uses["secretary"]["uses_default"], uses["secretary"]["account"]) == (False, "shared")
    # 翻訳の行は書かない
    assert {job: await _company(env, 1, job) for job in _JOBS} == translation_before


async def test_non_admin_is_forbidden(world):
    api, env, _, _ = world
    api.system_keys = {"sales"}
    before = await _snapshot(env)
    for use_key in ("translation", "secretary"):
        assert (await _put(api, use_key, "codex", "gpt-5.6-terra")).status_code == 403
    assert await _snapshot(env) == before
    assert (await api.client.get(_BASE)).json()["can_manage"] is False


@pytest.mark.parametrize(
    ("use_key", "provider", "model", "setup", "status", "code"),
    [
        ("secretary_voice", "google", "x", None, 404, "not_found"),
        ("line_extraction", "gemini", "x", None, 404, "not_found"),
        ("bogus", "gemini", "x", None, 404, "not_found"),
        ("secretary", "claude", "sonnet", "no_secretary", 409, "secretary_not_enabled"),
        ("secretary", "claude", "nope", None, 422, "choice_mismatch"),
        ("translation", "claude", "sonnet", None, 422, "choice_mismatch"),
        ("translation", "codex", "nope", None, 422, "choice_mismatch"),
        ("translation", "codex", "gpt-5.6-terra", "no_codex", 409, "codex_not_allowed"),
        ("secretary", "codex", "gpt-6-luna", "no_codex", 409, "codex_not_allowed"),
        ("translation", "openai", "gpt-5.6-terra", None, 409, "key_missing"),
        ("secretary", "claude", "sonnet", "claude_down", 409, "not_ready"),
        ("translation", "codex", "gpt-5.6-terra", "codex_down", 409, "not_ready"),
    ],
)
async def test_refusals_change_nothing(world, use_key, provider, model, setup, status, code):
    api, env, container, claude = world
    if setup == "no_secretary":
        await _feature(env, 1, "secretary_chat", False)
    elif setup == "no_codex":
        await _feature(env, 1, "codex_subscription", False)
    elif setup == "claude_down":
        claude.ready = False
    elif setup == "codex_down":
        container.accounts = []
        container.shared_ready = False
    before = await _snapshot(env)
    response = await _put(api, use_key, provider, model)
    assert (response.status_code, response.json()) == (status, {"detail": {"code": code}})
    assert await _snapshot(env) == before


async def test_same_as_now_writes_nothing(world):
    api, env, _, _ = world
    before = await _snapshot(env)
    assert (await _put(api, "secretary", "codex", "gpt-5.6-terra")).status_code == 204
    provider, model = await _global(env, "translation_inbound")
    assert (await _put(api, "translation", provider, model)).status_code == 204
    assert await _snapshot(env) == before


@pytest.mark.parametrize("current", [("codex", "gpt-5.6-terra"), ("claude", "sonnet")])
async def test_same_as_now_is_accepted_even_when_not_selectable(world, current):
    api, env, _, claude = world
    if current[0] == "codex":
        await _feature(env, 1, "codex_subscription", False)
    else:
        await _set_company(env, 1, "secretary_intent", *current)
        claude.ready = False
    before = await _snapshot(env)
    response = await _put(api, "secretary", *current)
    assert response.status_code == 204, response.text
    assert await _snapshot(env) == before
    if current[0] == "codex":
        response = await _put(api, "secretary", "codex", "gpt-6-luna")
        assert (response.status_code, response.json()) == (409, {"detail": {"code": "codex_not_allowed"}})
        assert await _snapshot(env) == before


# ---- 担当の読み書き（B5・B6・関数の守り） -----------------------------------------


async def _operator(env: _Env):
    from app.auth.dependencies import set_operator_context

    s = await env.session(1)
    await set_operator_context(s)
    return s


async def test_secretary_row_does_not_leak_into_translation(world):
    """B5: 秘書の行だけがある会社の「会社ごとの翻訳」は、行が無い会社と同じ。"""
    api, env, _, _ = world
    await env.run(
        "INSERT INTO public.tenants (id, tenant_code, tenant_name, company_name)"
        " VALUES (5, 'tenant_005', 'Test Five', 'Test Five') ON CONFLICT (id) DO NOTHING"
    )
    # ChatGPT（月額）へ切り替えるには、会社ごとの印が要る（会社4は準備で付けてある）
    await _feature(env, 5, "codex_subscription")
    # 会社4と5は翻訳の行が無い（移行の後に足した会社）。会社4にだけ秘書の行を入れる
    await _set_company(env, 4, "secretary_intent", "claude", "sonnet")
    s = await _operator(env)
    rows = {r.tenant_id: r for r in await list_tenant_translations(s)}
    assert rows[4].uses_global is True and rows[5].uses_global is True
    assert rows[4].jobs == rows[5].jobs and rows[4].provider == rows[5].provider == "gemini"
    # 全社と同じ物を選んでも要らない行を書かない（2社とも）
    assert await change_tenant_translation(s, 4, "gemini", None) is False
    assert await change_tenant_translation(s, 5, "gemini", None) is False
    for tenant_id in (4, 5):
        assert await change_tenant_translation(s, tenant_id, "codex", None) is True
    await s.commit()
    for job in _JOBS:
        assert await _company(env, 4, job) == await _company(env, 5, job) == ("codex", "gpt-5.6-terra")
    assert await _company(env, 4, "secretary_intent") == ("claude", "sonnet")


async def test_secretary_row_does_not_change_openai_key_deletion(world):
    """B6: 秘書の行があっても、翻訳で使っていない openai の鍵は消せて、使っている鍵は消せない。"""
    api, env, _, _ = world
    await _set_company(env, 1, "secretary_intent", "codex", "gpt-5.6-terra")
    s = await env.session(1)
    await ai_credentials.save_key(s, 1, "openai", _KEY_1, None)
    await s.commit()
    await set_context(s, 1)
    assert await ai_credentials.delete_key(s, 1, "openai") is True
    await s.commit()
    await set_context(s, 1)
    await ai_credentials.save_key(s, 1, "openai", _KEY_1, None)
    for job in _JOBS:
        await _set_company(env, 1, job, "openai", "gpt-5.6-terra")
    with pytest.raises(ai_credentials.AiCredentialInUse):
        await ai_credentials.delete_key(s, 1, "openai")


async def set_context(s, tenant_id: int) -> None:
    from app.auth.dependencies import set_tenant_context

    await set_tenant_context(s, tenant_id)


async def test_change_tenant_secretary_rules(world):
    api, env, _, _ = world
    s = await env.session(1)
    # 全社と同じ物で行が無ければ何も書かない
    assert await change_tenant_secretary(s, 1, "codex", "gpt-5.6-terra", None) is False
    assert await change_tenant_secretary(s, 1, "claude", "sonnet", None) is True
    assert await change_tenant_secretary(s, 1, "claude", "sonnet", None) is False
    # 全社と同じ物でも、会社の行があれば書き換える
    assert await change_tenant_secretary(s, 1, "codex", "gpt-5.6-terra", None) is True
    with pytest.raises(AiChoiceMismatch):
        await change_tenant_secretary(s, 1, "codex", "nope", None)
    with pytest.raises(AiJobNotFound):
        await change_tenant_secretary(s, 555555, "claude", "sonnet", None)
    await s.rollback()
    await _feature(env, 1, "codex_subscription", False)
    await set_context(s, 1)
    with pytest.raises(AiSwitchNotAllowed) as exc:
        await change_tenant_secretary(s, 1, "codex", "gpt-6-luna", None)
    assert exc.value.code == "codex_not_allowed"
    await s.rollback()
    await _feature(env, 1, "secretary_chat", False)
    await set_context(s, 1)
    with pytest.raises(AiSwitchNotAllowed) as exc:
        await change_tenant_secretary(s, 1, "claude", "sonnet", None)
    assert exc.value.code == "secretary_not_enabled"


@pytest.mark.parametrize("context", [None, 4])
async def test_is_registered_needs_own_or_operator_context(env, context):
    s = await env.session(context)
    with pytest.raises(RuntimeError):
        await ai_credentials.is_registered(s, 1, "openai")


async def test_is_registered(env):
    s = await env.session(1)
    assert await ai_credentials.is_registered(s, 1, "openai") is False
    await ai_credentials.save_key(s, 1, "openai", _KEY_1, None)
    assert await ai_credentials.is_registered(s, 1, "openai") is True
    s = await _operator(env)
    assert await ai_credentials.is_registered(s, 4, "openai") is False


async def test_list_tenant_secretaries(world):
    api, env, _, _ = world
    await _feature(env, 4, "secretary_chat", False)
    s = await _operator(env)
    assert await list_tenant_secretaries(s) == {1: ("codex", "gpt-5.6-terra", True)}
    await _set_company(env, 1, "secretary_intent", "claude", "sonnet")
    s = await _operator(env)
    assert await list_tenant_secretaries(s) == {1: ("claude", "sonnet", False)}


# ---- migration（B11） ---------------------------------------------------------------


async def test_migration_is_idempotent_and_still_rejects_unknown_jobs(env):
    import psycopg2

    sql = (_MIGRATIONS_DIR / _MIGRATION).read_text("utf-8")

    async def state() -> tuple:
        return (
            await env.run(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint"
                " WHERE conname = 'ai_job_tenant_assignments_job_key_check'"
            ),
            await env.run("SELECT * FROM public.ai_job_choices ORDER BY id"),
            await env.run("SELECT * FROM public.ai_job_tenant_assignments ORDER BY tenant_id, job_key"),
        )

    before = await state()
    assert "secretary_intent" in before[0][0][0]
    conn = psycopg2.connect(_url(env.dbname, driver="postgresql"))
    conn.autocommit = True
    try:
        for _ in range(2):
            conn.cursor().execute(sql)
            assert await state() == before
        with pytest.raises(psycopg2.errors.CheckViolation):
            conn.cursor().execute(
                "INSERT INTO public.ai_job_tenant_assignments (tenant_id, job_key, choice_id)"
                " SELECT 1, 'line_extraction', id FROM public.ai_job_choices WHERE job_key = 'line_extraction' LIMIT 1"
            )
    finally:
        conn.close()
