"""ADR-1058 段1a: AI の担当の表3つと使用の記録の列 outcome・error_code の migration のテスト（実 PostgreSQL が必要）。

使い捨て DB を作り、migration を本物のファイルで適用して確かめる。
(a) 行の数と初めの担当。
(b) 流し直しで、画面で変えた担当が初めの値に戻らない。
(c) 後の migration が CHECK を広げていても、流し直しで値が消えず、例外も出ない。
(d) 履歴は足すだけ（書き換え・消し・TRUNCATE は例外。users を消した時の changed_by の NULL 化だけ通る）。
(e) outcome と error_code の組み合わせの決まり。
(f) 読む関数 get_ai_assignment（秘1）。
(i〜o) 会社ごとの担当の表（便2a）: 初めの行・流し直し・参照と job_key の決まり・履歴の tenant_id・会社の削除・権限。
ai_reader / ai_reader_cloud はクラスタ共通のロールなので、このテストが作った場合だけ最後に消す。
"""

from __future__ import annotations

import asyncio
import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest

ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")

pytestmark = pytest.mark.skipif(
    not ADMIN_PG_URL,
    reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / TEST_PG_URL 未設定)。",
)

_MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "migrations"
_AI_READER_SQL = "20261017_130000_create_ai_reader_role.sql"
_META_SQL = "20261024_100000_create_ai_cloud_meta.sql"
_ROLE_SQL = "20261024_100100_create_ai_reader_cloud_role.sql"
_PIPELINE_PUBLIC_SQL = "20260921_110000_pipeline_tables_public.sql"
_LLM_USAGE_SQL = "20260930_150000_create_llm_usage_events.sql"
_AI_JOB_SQL = "20261103_120000_create_ai_job_assignments.sql"
_CODEX_CHOICES_SQL = "20261111_120000_add_codex_secretary_choices.sql"
_TENANT_AI_JOB_SQL = "20261223_100000_create_ai_job_tenant_assignments.sql"
_ADDED_BY_SQL = "20261231_100000_add_ai_job_choice_added_by.sql"

_JOB_KEYS = (
    "line_extraction",
    "translation_inbound",
    "translation_inbound_escalation",
    "translation_outbound",
    "secretary_intent",
)
_EXPECTED_ASSIGNMENTS = {
    "line_extraction": ("gemini", "gemini-3.1-flash-lite"),
    "translation_inbound": ("gemini", "gemini-3.5-flash-lite"),
    "translation_inbound_escalation": ("gemini", "gemini-3.5-flash-lite"),
    "translation_outbound": ("gemini", "gemini-3.5-flash-lite"),
    "secretary_intent": ("claude", "sonnet"),
}


def _psycopg_url(url: str, dbname: str | None = None) -> str:
    url = url.replace("postgresql+asyncpg://", "postgresql://")
    if dbname:
        parts = urlsplit(url)
        url = urlunsplit(parts._replace(path="/" + dbname))
    return url


def _read(fname: str) -> str:
    return (_MIGRATIONS_DIR / fname).read_text("utf-8")


class _Cluster:
    """クラスタ共通のロールは、このテストでは消さない（後片付けの呼び出し口だけ残す）。"""

    def __init__(self, control):
        self.control = control

    def cleanup(self):
        # 共通の役割はクラスタ全体で1つ。別の係が使っている途中で消すと落ちるため、試験では消さない（docs/handoff/ci-test-shared-collisions/design.md 便1）
        pass


@pytest.fixture(scope="module")
def cluster():
    import psycopg2

    control = psycopg2.connect(_psycopg_url(ADMIN_PG_URL))
    control.autocommit = True
    c = _Cluster(control)
    try:
        yield c
    finally:
        c.cleanup()
        control.close()


@pytest.fixture()
def db(cluster):
    """専用の DB。migration を 4-1 と同じ順（段1a の前まで）で流した状態。終わったら消す。"""
    import psycopg2
    from sqlalchemy.ext.asyncio import create_async_engine

    from tests.rls_bootstrap import bootstrap_tenant_schema
    from tests.role_catalog_lock import role_catalog_lock

    name = f"ai_job_assign_{uuid.uuid4().hex[:12]}"
    cur = cluster.control.cursor()
    cur.execute(f'CREATE DATABASE "{name}"')
    conn = psycopg2.connect(_psycopg_url(ADMIN_PG_URL, name))
    conn.autocommit = True
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_PIPELINE_PUBLIC_SQL))
        c.execute(_read(_LLM_USAGE_SQL))
        yield conn
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _rows(conn, sql, params=None):
    c = conn.cursor()
    c.execute(sql, params)
    return c.fetchall()


def _count(conn, table):
    return _rows(conn, f"SELECT count(*) FROM public.{table}")[0][0]


def _choice_id(conn, job_key, provider, model):
    rows = _rows(
        conn,
        "SELECT id FROM public.ai_job_choices WHERE job_key = %s AND provider = %s AND model = %s",
        (job_key, provider, model),
    )
    assert len(rows) == 1, (job_key, provider, model, rows)
    return rows[0][0]


def _assignment(conn, job_key):
    return _rows(
        conn,
        "SELECT c.provider, c.model FROM public.ai_job_assignments a"
        " JOIN public.ai_job_choices c ON c.id = a.choice_id WHERE a.job_key = %s",
        (job_key,),
    )[0]


def _constraint_def(conn, name):
    return _rows(
        conn,
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint"
        " WHERE conrelid = 'public.llm_usage_events'::regclass AND conname = %s",
        (name,),
    )[0][0]


def _fails(conn, sql, params=None):
    """この文が例外になることを確かめる（接続は自動確定なので、後の文に影響しない）。"""
    import psycopg2

    c = conn.cursor()
    with pytest.raises(psycopg2.Error):
        c.execute(sql, params)


def _insert_usage(conn, outcome=None, error_code=None, purpose="line_extraction", sdk="google-genai"):
    cols = ["purpose", "model", "sdk"]
    vals = [purpose, "m", sdk]
    if outcome is not None:
        cols.append("outcome")
        vals.append(outcome)
    cols.append("error_code")
    vals.append(error_code)
    marks = ", ".join(["%s"] * len(cols))
    conn.cursor().execute(f"INSERT INTO public.llm_usage_events ({', '.join(cols)}) VALUES ({marks})", vals)


def test_a_row_counts_and_initial_assignments(db):
    c = db.cursor()
    c.execute(_read(_AI_JOB_SQL))
    assert _count(db, "ai_job_choices") == 17
    assert _count(db, "ai_job_assignments") == 5
    assert _count(db, "ai_job_assignment_history") == 0
    for job_key in _JOB_KEYS:
        assert _assignment(db, job_key) == _EXPECTED_ASSIGNMENTS[job_key], job_key


def test_b_rerun_keeps_changed_assignment(db):
    c = db.cursor()
    c.execute(_read(_AI_JOB_SQL))
    flash_id = _choice_id(db, "translation_outbound", "gemini", "gemini-2.5-flash")
    c.execute(
        "UPDATE public.ai_job_assignments SET choice_id = %s WHERE job_key = 'translation_outbound'",
        (flash_id,),
    )
    c.execute(_read(_AI_JOB_SQL))
    assert _assignment(db, "translation_outbound") == ("gemini", "gemini-2.5-flash")
    assert _count(db, "ai_job_choices") == 17
    assert _count(db, "ai_job_assignments") == 5
    assert _count(db, "ai_job_assignment_history") == 0


def test_c_rerun_keeps_values_added_by_later_migrations(db):
    c = db.cursor()
    c.execute(_read(_AI_JOB_SQL))

    purposes = (
        "'line_extraction', 'line_extraction_shadow', 'inventory_parse_fallback', 'translation_inbound',"
        " 'translation_inbound_escalation', 'translation_outbound', 'secretary_intent', 'test_future_purpose'"
    )
    c.execute("ALTER TABLE public.llm_usage_events DROP CONSTRAINT llm_usage_events_purpose_check")
    c.execute(
        "ALTER TABLE public.llm_usage_events ADD CONSTRAINT llm_usage_events_purpose_check"
        f" CHECK (purpose IN ({purposes}))"
    )
    _insert_usage(db, purpose="test_future_purpose")
    c.execute(_read(_AI_JOB_SQL))
    assert "test_future_purpose" in _constraint_def(db, "llm_usage_events_purpose_check")

    sdks = "'google-genai', 'google-generativeai', 'codex-cli', 'claude-code', 'test_future_sdk'"
    c.execute("ALTER TABLE public.llm_usage_events DROP CONSTRAINT llm_usage_events_sdk_check")
    c.execute(f"ALTER TABLE public.llm_usage_events ADD CONSTRAINT llm_usage_events_sdk_check CHECK (sdk IN ({sdks}))")
    _insert_usage(db, sdk="test_future_sdk")
    c.execute(_read(_AI_JOB_SQL))
    assert "test_future_sdk" in _constraint_def(db, "llm_usage_events_sdk_check")
    assert "test_future_purpose" in _constraint_def(db, "llm_usage_events_purpose_check")


def test_d_history_is_append_only(db):
    c = db.cursor()
    c.execute(_read(_AI_JOB_SQL))
    old_id = _choice_id(db, "translation_outbound", "gemini", "gemini-3.5-flash-lite")
    new_id = _choice_id(db, "translation_outbound", "gemini", "gemini-2.5-flash")
    c.execute("INSERT INTO public.users (id, email) VALUES (1001, 'ai-job-a@example.test')")
    c.execute(
        "INSERT INTO public.ai_job_assignment_history (job_key, old_choice_id, new_choice_id, changed_by)"
        " VALUES ('translation_outbound', %s, %s, 1001)",
        (old_id, new_id),
    )
    assert _count(db, "ai_job_assignment_history") == 1

    _fails(db, "UPDATE public.ai_job_assignment_history SET job_key = 'translation_inbound'")
    _fails(db, "DELETE FROM public.ai_job_assignment_history")
    _fails(db, "TRUNCATE public.ai_job_assignment_history")
    assert _count(db, "ai_job_assignment_history") == 1

    # users を消すと、履歴は消えず changed_by だけが NULL になる
    c.execute("DELETE FROM public.users WHERE id = 1001")
    rows = _rows(db, "SELECT job_key, old_choice_id, new_choice_id, changed_by FROM public.ai_job_assignment_history")
    assert rows == [("translation_outbound", old_id, new_id, None)]


def test_e_outcome_and_error_code(db):
    c = db.cursor()
    c.execute(_read(_AI_JOB_SQL))
    _fails(
        db,
        "INSERT INTO public.llm_usage_events (purpose, model, sdk, outcome, error_code)"
        " VALUES ('line_extraction', 'm', 'google-genai', 'ok', 'timeout')",
    )
    _fails(
        db,
        "INSERT INTO public.llm_usage_events (purpose, model, sdk, outcome, error_code)"
        " VALUES ('line_extraction', 'm', 'google-genai', 'failed', NULL)",
    )
    _fails(
        db,
        "INSERT INTO public.llm_usage_events (purpose, model, sdk, outcome, error_code)"
        " VALUES ('line_extraction', 'm', 'google-genai', 'failed', 'bad_code')",
    )
    assert _count(db, "llm_usage_events") == 0

    _insert_usage(db)
    assert _rows(db, "SELECT outcome, error_code FROM public.llm_usage_events") == [("ok", None)]
    _insert_usage(db, outcome="failed", error_code="timeout")
    assert _count(db, "llm_usage_events") == 2


def test_f_get_ai_assignment_reads_choice_and_raises_when_missing(db):
    """秘1: 読む関数が担当表から provider・model を返し、行が無ければ例外（既定値に逃げない）。"""
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from app.services.ai_assignment import AiAssignment, AiAssignmentMissing, get_ai_assignment

    c = db.cursor()
    c.execute(_read(_AI_JOB_SQL))
    url = _psycopg_url(ADMIN_PG_URL, db.info.dbname).replace("postgresql://", "postgresql+asyncpg://", 1)

    async def read(job_key):
        eng = create_async_engine(url)
        try:
            async with AsyncSession(eng) as s:
                return await get_ai_assignment(s, job_key)
        finally:
            await eng.dispose()

    assert asyncio.run(read("secretary_intent")) == AiAssignment("claude", "sonnet")
    assert asyncio.run(read("line_extraction")) == AiAssignment("gemini", "gemini-3.1-flash-lite")
    c.execute("DELETE FROM public.ai_job_assignments WHERE job_key = 'secretary_intent'")
    with pytest.raises(AiAssignmentMissing):
        asyncio.run(read("secretary_intent"))


def _run_async(db, fn):
    """db の準備で作った DB に asyncpg で繋ぎ、fn(session) を流す（test_f と同じ作り方）。"""
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    url = _psycopg_url(ADMIN_PG_URL, db.info.dbname).replace("postgresql://", "postgresql+asyncpg://", 1)

    async def go():
        eng = create_async_engine(url)
        try:
            async with AsyncSession(eng) as s:
                return await fn(s)
        finally:
            await eng.dispose()

    return asyncio.run(go())


def test_g_change_assignment_k9_and_order(db):
    """段2（K9・判定の順）: 秘書の担当を変えると次の読み取りが新しい model・履歴が1行。
    同じ choice は何も書かない。読まない仕事は 409 相当・別の仕事の choice は 422 相当で、どちらも書かない。
    """
    from app.services.ai_assignment import (
        AiAssignment,
        AiChoiceMismatch,
        AiJobNotFound,
        AiJobNotWired,
        change_ai_assignment,
        get_ai_assignment,
        list_ai_jobs,
    )

    c = db.cursor()
    c.execute(_read(_AI_JOB_SQL))
    c.execute(_read(_ADDED_BY_SQL))
    c.execute("INSERT INTO public.users (id, email, full_name) VALUES (1002, 'ai-job-g@example.test', '担当G')")
    c.execute(
        "INSERT INTO public.ai_job_choices (job_key, provider, model) VALUES ('secretary_intent', 'claude', 'test-model-g')"
    )
    sonnet_id = _choice_id(db, "secretary_intent", "claude", "sonnet")
    new_id = _choice_id(db, "secretary_intent", "claude", "test-model-g")
    line_id = _choice_id(db, "line_extraction", "gemini", "gemini-3.1-flash-lite")

    async def change(s, job_key, choice_id):
        changed = await change_ai_assignment(s, job_key, choice_id, 1002)
        await s.commit()
        return changed

    assert _run_async(db, lambda s: change(s, "secretary_intent", new_id)) is True
    assert _run_async(db, lambda s: get_ai_assignment(s, "secretary_intent")) == AiAssignment("claude", "test-model-g")
    assert _rows(
        db,
        "SELECT job_key, old_choice_id, new_choice_id, changed_by FROM public.ai_job_assignment_history",
    ) == [("secretary_intent", sonnet_id, new_id, 1002)]
    assert _rows(db, "SELECT updated_by FROM public.ai_job_assignments WHERE job_key = 'secretary_intent'") == [(1002,)]

    # 同じ choice は何も書かない
    assert _run_async(db, lambda s: change(s, "secretary_intent", new_id)) is False
    assert _count(db, "ai_job_assignment_history") == 1

    # 判定の順: 5つの外は 404 → 読まない仕事は（choice が合っていても違っても）409 → 別の仕事の choice は 422
    with pytest.raises(AiJobNotFound):
        _run_async(db, lambda s: change(s, "no_such_job", 999999))
    with pytest.raises(AiJobNotWired):
        _run_async(db, lambda s: change(s, "line_extraction", line_id))
    with pytest.raises(AiJobNotWired):
        _run_async(db, lambda s: change(s, "line_extraction", sonnet_id))
    with pytest.raises(AiChoiceMismatch):
        _run_async(db, lambda s: change(s, "secretary_intent", line_id))
    assert _count(db, "ai_job_assignment_history") == 1
    assert _assignment(db, "line_extraction") == ("gemini", "gemini-3.1-flash-lite")
    assert _assignment(db, "secretary_intent") == ("claude", "test-model-g")

    # 一覧は担当表の5行から作られ、秘書の選択肢は2つ
    jobs = _run_async(db, list_ai_jobs)
    assert [j.job_key for j in jobs] == sorted(_JOB_KEYS)
    secretary = next(j for j in jobs if j.job_key == "secretary_intent")
    assert (secretary.provider, secretary.model, secretary.choice_id) == ("claude", "test-model-g", new_id)
    assert sorted(ch.model for ch in secretary.choices) == ["sonnet", "test-model-g"]


def test_h_history_names_fall_back(db):
    """段2: 変えた記録の名前は full_name。空なら id だけ、その人が消えたら名前も id も None。"""
    from app.services.ai_assignment import change_ai_assignment, list_ai_job_history

    c = db.cursor()
    # 変えた記録の一覧は会社の列（便2a で追加）も読むので、本番と同じ順で便2a まで流す
    _apply_tenant_assignment_chain(db)
    c.execute("INSERT INTO public.users (id, email, full_name) VALUES (1003, 'ai-job-h1@example.test', '担当H')")
    c.execute("INSERT INTO public.users (id, email) VALUES (1004, 'ai-job-h2@example.test')")
    c.execute("INSERT INTO public.users (id, email, full_name) VALUES (1005, 'ai-job-h3@example.test', '担当消える')")
    c.execute(
        "INSERT INTO public.ai_job_choices (job_key, provider, model) VALUES ('secretary_intent', 'claude', 'test-model-h')"
    )
    sonnet_id = _choice_id(db, "secretary_intent", "claude", "sonnet")
    new_id = _choice_id(db, "secretary_intent", "claude", "test-model-h")

    async def change(s, choice_id, user_id):
        await change_ai_assignment(s, "secretary_intent", choice_id, user_id)
        await s.commit()

    _run_async(db, lambda s: change(s, new_id, 1003))
    _run_async(db, lambda s: change(s, sonnet_id, 1004))
    _run_async(db, lambda s: change(s, new_id, 1005))
    c.execute("DELETE FROM public.users WHERE id = 1005")

    items = _run_async(db, lambda s: list_ai_job_history(s, 50))
    assert [(i.changed_by_name, i.changed_by_id) for i in items] == [(None, None), (None, 1004), ("担当H", 1003)]
    assert [(i.old_model, i.new_model) for i in items] == [
        ("sonnet", "test-model-h"),
        ("test-model-h", "sonnet"),
        ("sonnet", "test-model-h"),
    ]
    assert len(_run_async(db, lambda s: list_ai_job_history(s, 2))) == 2


def test_g_codex_choices_added_once_and_assignment_kept(db):
    """ADR-1058 段3: codex の選択肢3つが足され、流し直しても増えず、秘書の担当は claude・sonnet のまま。"""
    c = db.cursor()
    c.execute(_read(_AI_JOB_SQL))
    c.execute(_read(_CODEX_CHOICES_SQL))
    c.execute(_read(_AI_JOB_SQL))
    c.execute(_read(_CODEX_CHOICES_SQL))
    assert _count(db, "ai_job_choices") == 20
    assert _rows(
        db,
        "SELECT model FROM public.ai_job_choices WHERE job_key = 'secretary_intent' AND provider = 'codex' ORDER BY model",
    ) == [("gpt-5.6-luna",), ("gpt-5.6-terra",), ("gpt-6-luna",)]
    assert _assignment(db, "secretary_intent") == ("claude", "sonnet")
    assert _count(db, "ai_job_assignment_history") == 0


# ---- ADR-1058 追記・便2a: 会社ごとの担当 ----

_TENANT_JOB_KEYS = ("translation_inbound", "translation_inbound_escalation", "translation_outbound")


def _add_tenant(conn, tenant_id):
    conn.cursor().execute(
        "INSERT INTO public.tenants (id, tenant_code, tenant_name, company_name) VALUES (%s, %s, %s, %s)",
        (tenant_id, f"tenant_{tenant_id:03d}", f"Tenant {tenant_id}", f"Tenant {tenant_id}"),
    )


def _apply_tenant_assignment_chain(conn):
    """段1a → 秘書の選択肢 → 会社ごとの担当、の順（本番と同じ順）。"""
    c = conn.cursor()
    c.execute(_read(_AI_JOB_SQL))
    c.execute(_read(_CODEX_CHOICES_SQL))
    c.execute(_read(_TENANT_AI_JOB_SQL))
    c.execute(_read(_ADDED_BY_SQL))


def _tenant_rows(conn):
    return _rows(
        conn,
        "SELECT tenant_id, job_key, choice_id, updated_by FROM public.ai_job_tenant_assignments"
        " ORDER BY tenant_id, job_key",
    )


def _global_rows(conn):
    return _rows(
        conn,
        "SELECT job_key, choice_id, updated_by, updated_at FROM public.ai_job_assignments ORDER BY job_key",
    )


def test_i_tenant_rows_copy_global_choices(db):
    """会社1・4にだけ、全社の行と同じ選択肢で3行ずつ入る。全社の担当は変わらず、流し直しても同じ。"""
    _add_tenant(db, 2)
    _add_tenant(db, 4)
    c = db.cursor()
    c.execute(_read(_AI_JOB_SQL))
    c.execute(_read(_CODEX_CHOICES_SQL))
    global_before = _global_rows(db)
    assert len(global_before) == 5
    global_choice = {row[0]: row[1] for row in global_before}
    expected = [(t, job_key, global_choice[job_key], None) for t in (1, 4) for job_key in _TENANT_JOB_KEYS]

    for _ in range(2):
        c.execute(_read(_TENANT_AI_JOB_SQL))
        assert _count(db, "ai_job_choices") == 23
        assert _tenant_rows(db) == expected
        assert _global_rows(db) == global_before
    for job_key in _TENANT_JOB_KEYS:
        _choice_id(db, job_key, "codex", "gpt-5.6-terra")


def test_j_rerun_keeps_tenant_choice(db):
    _apply_tenant_assignment_chain(db)
    c = db.cursor()
    codex_id = _choice_id(db, "translation_outbound", "codex", "gpt-5.6-terra")
    c.execute(
        "UPDATE public.ai_job_tenant_assignments SET choice_id = %s"
        " WHERE tenant_id = 1 AND job_key = 'translation_outbound'",
        (codex_id,),
    )
    c.execute(_read(_TENANT_AI_JOB_SQL))
    assert _rows(
        db,
        "SELECT choice_id FROM public.ai_job_tenant_assignments"
        " WHERE tenant_id = 1 AND job_key = 'translation_outbound'",
    ) == [(codex_id,)]


def test_k_no_tenant_no_rows(db):
    """会社が1つも無い DB でも落ちず、会社の行は入らない。"""
    c = db.cursor()
    c.execute("DELETE FROM public.tenants")
    assert _count(db, "tenants") == 0
    _apply_tenant_assignment_chain(db)
    c.execute(_read(_TENANT_AI_JOB_SQL))
    assert _count(db, "ai_job_tenant_assignments") == 0
    assert _count(db, "ai_job_choices") == 23


def test_l_only_translation_jobs_and_matching_choice(db):
    _add_tenant(db, 2)
    _apply_tenant_assignment_chain(db)
    assert _rows(db, "SELECT count(*) FROM public.ai_job_tenant_assignments WHERE job_key = 'secretary_intent'") == [
        (0,)
    ]
    insert = "INSERT INTO public.ai_job_tenant_assignments (tenant_id, job_key, choice_id) VALUES (2, %s, %s)"
    secretary_id = _choice_id(db, "secretary_intent", "claude", "sonnet")
    outbound_id = _choice_id(db, "translation_outbound", "codex", "gpt-5.6-terra")
    _fails(db, insert, ("secretary_intent", secretary_id))
    _fails(db, insert, ("translation_inbound", outbound_id))
    assert _rows(db, "SELECT count(*) FROM public.ai_job_tenant_assignments WHERE tenant_id = 2") == [(0,)]


def _insert_history(conn, tenant_id, changed_by):
    old_id = _choice_id(conn, "translation_outbound", "gemini", "gemini-3.5-flash-lite")
    new_id = _choice_id(conn, "translation_outbound", "codex", "gpt-5.6-terra")
    return _rows(
        conn,
        "INSERT INTO public.ai_job_assignment_history (job_key, old_choice_id, new_choice_id, changed_by, tenant_id)"
        " VALUES ('translation_outbound', %s, %s, %s, %s) RETURNING id",
        (old_id, new_id, changed_by, tenant_id),
    )[0][0]


def _history_tenants(conn):
    return _rows(conn, "SELECT id, changed_by, tenant_id FROM public.ai_job_assignment_history ORDER BY id")


def test_m_history_tenant_id_is_append_only(db):
    _apply_tenant_assignment_chain(db)
    c = db.cursor()
    c.execute("INSERT INTO public.users (id, email) VALUES (1006, 'ai-job-m@example.test')")
    with_tenant = _insert_history(db, 4, 1006)
    global_row = _insert_history(db, None, 1006)

    update = "UPDATE public.ai_job_assignment_history SET tenant_id = %s WHERE id = %s"
    _fails(db, update, (1, with_tenant))
    _fails(db, update, (None, with_tenant))
    _fails(db, update, (4, global_row))
    # changed_by の NULL 化に紛れて tenant_id を変えることもできない
    _fails(
        db,
        "UPDATE public.ai_job_assignment_history SET changed_by = NULL, tenant_id = 1 WHERE id = %s",
        (with_tenant,),
    )
    assert _history_tenants(db) == [(with_tenant, 1006, 4), (global_row, 1006, None)]

    c.execute("DELETE FROM public.users WHERE id = 1006")
    assert _history_tenants(db) == [(with_tenant, None, 4), (global_row, None, None)]


def test_n_deleting_tenant_removes_rows_but_keeps_history(db):
    _add_tenant(db, 4)
    _apply_tenant_assignment_chain(db)
    history_id = _insert_history(db, 4, None)
    assert _rows(db, "SELECT count(*) FROM public.ai_job_tenant_assignments WHERE tenant_id = 4") == [(3,)]

    db.cursor().execute("DELETE FROM public.tenants WHERE id = 4")

    assert _rows(db, "SELECT count(*) FROM public.ai_job_tenant_assignments WHERE tenant_id = 4") == [(0,)]
    assert _history_tenants(db) == [(history_id, None, 4)]


def test_o_app_role_cannot_delete(db):
    """新しい表に4つの権限が自動で付く状態でも、salesanchor_app に DELETE は残らない。"""
    import psycopg2

    from tests.role_catalog_lock import role_catalog_lock

    c = db.cursor()
    with role_catalog_lock():
        c.execute("SELECT 1 FROM pg_roles WHERE rolname = 'salesanchor_app'")
        if c.fetchone() is None:
            c.execute("CREATE ROLE salesanchor_app NOLOGIN NOSUPERUSER NOBYPASSRLS")
    c.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO salesanchor_app"
    )
    privilege = "SELECT has_table_privilege('salesanchor_app', %s, %s)"
    # 前提の確認: 何もしなければ4つ付く（この接続の役割が public に作る表の、既定の権限の登録を読む）
    defaults = _rows(
        db,
        "SELECT acl.privilege_type FROM pg_default_acl d"
        " JOIN pg_namespace n ON n.oid = d.defaclnamespace"
        " CROSS JOIN LATERAL aclexplode(d.defaclacl) acl"
        " JOIN pg_roles grantee ON grantee.oid = acl.grantee"
        " JOIN pg_roles owner ON owner.oid = d.defaclrole"
        " WHERE n.nspname = 'public' AND d.defaclobjtype = 'r'"
        " AND grantee.rolname = 'salesanchor_app' AND owner.rolname = current_user",
    )
    assert sorted(row[0] for row in defaults) == ["DELETE", "INSERT", "SELECT", "UPDATE"], defaults

    _apply_tenant_assignment_chain(db)

    table = "public.ai_job_tenant_assignments"
    for name, expected in (("SELECT", True), ("INSERT", True), ("UPDATE", True), ("DELETE", False)):
        assert _rows(db, privilege, (table, name)) == [(expected,)], name

    _add_tenant(db, 2)
    choice_id = _choice_id(db, "translation_outbound", "codex", "gpt-5.6-terra")
    c.execute("SET ROLE salesanchor_app")
    try:
        c.execute(
            "INSERT INTO public.ai_job_tenant_assignments (tenant_id, job_key, choice_id)"
            " VALUES (2, 'translation_outbound', %s)",
            (choice_id,),
        )
        c.execute("UPDATE public.ai_job_tenant_assignments SET updated_at = now() WHERE tenant_id = 2")
        assert c.rowcount == 1
        c.execute("SELECT count(*) FROM public.ai_job_tenant_assignments WHERE tenant_id = 2")
        assert c.fetchone() == (1,)
        with pytest.raises(psycopg2.errors.InsufficientPrivilege):
            c.execute("DELETE FROM public.ai_job_tenant_assignments WHERE tenant_id = 2")
    finally:
        c.execute("RESET ROLE")


# ---- 会社が画面から足した codex の選択肢（docs/handoff/chatgpt-model-select/design.md §3） ----


def _choice_rows(conn):
    return _rows(conn, "SELECT id, job_key, provider, model, added_by_tenant_id FROM public.ai_job_choices ORDER BY id")


def test_p_added_by_migration_runs_twice_and_keeps_rows(db):
    """2回流しても成功し、2回目で行も制約も変わらない。今ある行は NULL のまま。足せるのは codex の行だけ。"""
    c = db.cursor()
    c.execute(_read(_AI_JOB_SQL))
    c.execute(_read(_CODEX_CHOICES_SQL))
    c.execute(_read(_TENANT_AI_JOB_SQL))
    constraint = (
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint"
        " WHERE conrelid = 'public.ai_job_choices'::regclass AND conname = 'ai_job_choices_added_by_codex_check'"
    )

    c.execute(_read(_ADDED_BY_SQL))
    first = (_choice_rows(db), _rows(db, constraint)[0][0])
    assert {row[4] for row in first[0]} == {None}
    c.execute(_read(_ADDED_BY_SQL))
    assert (_choice_rows(db), _rows(db, constraint)[0][0]) == first
    assert "codex" in first[1]

    c.execute(
        "INSERT INTO public.ai_job_choices (job_key, provider, model, added_by_tenant_id)"
        " VALUES ('secretary_intent', 'codex', 'added-model', 2)"
    )
    _fails(
        db,
        "INSERT INTO public.ai_job_choices (job_key, provider, model, added_by_tenant_id)"
        " VALUES ('secretary_intent', 'claude', 'added-model', 2)",
    )
    # 会社の行がある状態で流し直しても壊れない
    c.execute(_read(_ADDED_BY_SQL))
    assert len(_choice_rows(db)) == len(first[0]) + 1


def test_q_added_choices_stay_out_of_global_lists(db):
    """K6: 会社が足した AI は、運営の全社の選択肢・全社の切り替え・provider の既定・一覧が取れない時の選択肢に出ない。"""
    from app.services.ai_assignment import (
        AiChoiceMismatch,
        change_ai_assignment,
        curated_codex_models,
        list_ai_jobs,
        list_job_choices,
        translation_targets,
    )

    _apply_tenant_assignment_chain(db)
    c = db.cursor()
    for job_key in (*_TENANT_JOB_KEYS, "secretary_intent"):
        c.execute(
            "INSERT INTO public.ai_job_choices (job_key, provider, model, added_by_tenant_id)"
            " VALUES (%s, 'codex', 'added-model', 2)",
            (job_key,),
        )
    added_id = _choice_id(db, "secretary_intent", "codex", "added-model")

    async def read(s):
        jobs = await list_ai_jobs(s)
        targets = await translation_targets(s, "codex")
        unlisted = await list_job_choices(s, "secretary_intent")
        curated = await curated_codex_models(s, _TENANT_JOB_KEYS)
        with pytest.raises(AiChoiceMismatch):
            await change_ai_assignment(s, "secretary_intent", added_id, None)
        return (
            {c.model for job in jobs for c in job.choices},
            {model for _, model in targets.values()},
            {c.model for c in unlisted},
            set(curated),
        )

    for models in _run_async(db, read):
        assert "added-model" not in models
        assert models
