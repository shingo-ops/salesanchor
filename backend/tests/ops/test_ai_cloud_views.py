"""ADR-1052 段1: 相談係用の伏せたビュー ai_cloud のテスト（実 PostgreSQL が必要）。

使い捨て DB を作り、migration を本物のファイルで適用して確かめる。
T1・T1b: ai_reader_cloud で ai_cloud をいろいろな読み方で読んでも、伏せた列の元の値が出ない。
T10   : 分類表の見張り（CI）。分類の無い「そのまま」でない型の列・理由なしの allow を落とす。
T10b  : 属性違いの同名ロールがある状態でロールの migration を流すと止まる。
M8    : 権限（ai_reader_cloud は ai_cloud だけ。ai_reader は meta を読める。build_views はだれにも付けない）。
ai_reader / ai_reader_cloud はクラスタ共通のロールなので、このテストが作った場合だけ最後に消す。
パスワードは設定しない（SET ROLE で確かめる。ログインはしない）。
"""

from __future__ import annotations

import asyncio
import os
import re
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest

from app.ops.readonly_query import DENY_COLUMN_RE
from tests.role_catalog_lock import role_catalog_lock

ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")

pytestmark = pytest.mark.skipif(
    not ADMIN_PG_URL,
    reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / TEST_PG_URL 未設定)。",
)

_MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "migrations"
_AI_READER_SQL = "20261017_130000_create_ai_reader_role.sql"
_META_SQL = "20261024_100000_create_ai_cloud_meta.sql"
_ROLE_SQL = "20261024_100100_create_ai_reader_cloud_role.sql"
_CREATE_SQL = "20261024_100300_create_ai_cloud_views.sql"
_DROP_SQL = "20261024_100200_drop_ai_cloud_views.sql"
_DEVICE_APPROVAL_SQL = "20261101_130000_add_new_device_approval.sql"
_AUTH_EVENTS_SQL = "001_create_auth_events.sql"
_SELF_AUTH_SQL = "20261013_160000_add_self_hosted_auth_tables.sql"
_WEB_PUSH_SQL = "20261102_090000_add_user_push_subscriptions.sql"
_AI_JOB_SQL = "20261103_120000_create_ai_job_assignments.sql"
_AI_JOB_TENANT_SQL = "20261223_100000_create_ai_job_tenant_assignments.sql"
_AI_JOB_ADDED_BY_SQL = "20261231_100000_add_ai_job_choice_added_by.sql"
_PIPELINE_PUBLIC_SQL = "20260921_110000_pipeline_tables_public.sql"
_LLM_USAGE_SQL = "20260930_150000_create_llm_usage_events.sql"
_AI_CREDENTIALS_SQL = "20261225_100000_create_tenant_ai_credentials.sql"
_LLM_BILLED_TO_SQL = "20261225_100100_add_llm_usage_billed_to.sql"
_DENY_RE = DENY_COLUMN_RE  # 正本は backend/app/ops/readonly_query.py（ADR-1061 A46）
_NAME_RE = re.compile(
    r"(name|email|mail|phone|tel|fax|addr|zip|postal|message|text|body|note|comment|memo|sender|display|contact"
    r"|line_id|wa_id|birthday|payload|snapshot|raw|data|values|identity|span)"
)
_COPY_RE = re.compile(r"(_bak_|_backup|baseline_)")
# そのまま出す型（pg_type.typname）。enum（typtype='e'）も含む
_PASS_TYPES = {
    "int2", "int4", "int8", "numeric", "float4", "float8", "bool", "date",
    "time", "timetz", "timestamp", "timestamptz", "interval", "uuid",
}  # fmt: skip

_RAW_EMAIL = "alice-very-secret@example.test"
_RAW_PHONE = "090-1234-5678"
_RAW_NOTE = "ひみつのメモ secret memo"
_RAW_ZIP = "123-4567"


def _psycopg_url(url: str, dbname: str | None = None) -> str:
    url = url.replace("postgresql+asyncpg://", "postgresql://")
    if dbname:
        parts = urlsplit(url)
        url = urlunsplit(parts._replace(path="/" + dbname))
    return url


def _read(fname: str) -> str:
    return (_MIGRATIONS_DIR / fname).read_text("utf-8")


def _make_table(cur, qualified_name, columns):
    """テスト用の空の表を作る（列名と型だけから組み立てる。本番の表定義は写さない）。"""
    select_list = ", ".join(f"NULL::{typ} AS {name}" for name, typ in columns)
    cur.execute(f"CREATE TABLE {qualified_name} AS SELECT {select_list} WHERE false")


class _Cluster:
    """クラスタ共通のロールは、このテストでは消さない（後片付けの呼び出し口だけ残す）。"""

    def __init__(self, control):
        self.control = control

    def cleanup(self):
        # 共通の役割はクラスタ全体で1つ。別の係が使っている途中で消すと落ちるため、試験では消さない（docs/handoff/ci-test-shared-collisions/design.md 便1）
        pass


def _new_db(control, prefix):
    import psycopg2

    name = f"{prefix}_{uuid.uuid4().hex[:12]}"
    cur = control.cursor()
    cur.execute(f'CREATE DATABASE "{name}"')
    conn = psycopg2.connect(_psycopg_url(ADMIN_PG_URL, name))
    conn.autocommit = True
    return name, conn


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


def _prepare_roles(conn):
    """ai_reader（既存の migration）と、表の持ち主になる非 superuser（RLS を越えることの確認用）を用意する。"""
    cur = conn.cursor()
    with role_catalog_lock():
        cur.execute(_read(_AI_READER_SQL))
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'aic_owner'")
        if cur.fetchone() is None:
            cur.execute("CREATE ROLE aic_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS")
        cur.execute(_read(_ROLE_SQL))


@pytest.fixture(scope="module")
def pg(cluster):
    """小さな表の DB。持ち主は非 superuser の aic_owner。T1・T1b・M8 が使う。"""
    name, conn = _new_db(cluster.control, "ai_cloud")
    try:
        _prepare_roles(conn)
        c = conn.cursor()
        c.execute(f'GRANT CREATE ON DATABASE "{name}" TO aic_owner')
        c.execute("ALTER SCHEMA public OWNER TO aic_owner")
        c.execute("SET ROLE aic_owner")
        _make_table(
            c,
            "public.pii_demo",
            [
                ("id", "int"),
                ("email", "text"),
                ("phone_number", "text"),
                ("note", "varchar(40)"),
                ("tags", "text[]"),
                ("matrix", "int[][]"),
                ("payload", "jsonb"),
                ("payload_json", "json"),
                ("amount", "numeric"),
                ("born", "date"),
                ("raw_bytes", "bytea"),
                ("ip", "inet"),
                ("access_token", "text"),
            ],
        )
        c.execute(
            "INSERT INTO public.pii_demo (id, email, phone_number, note, tags, matrix, payload, payload_json,"
            " amount, born, raw_bytes, ip, access_token)"
            " VALUES (1, %s, %s, %s, ARRAY[%s, 'b'], ARRAY[[1,2],[3,4]], %s::jsonb, %s::json, 12.5,"
            " '2000-01-01', 'abc'::bytea, '10.0.0.1', 'tok-secret'),"
            " (2, NULL, '', NULL, NULL, NULL, 'null'::jsonb, NULL, NULL, NULL, NULL, NULL, NULL),"
            " (3, 'x', 'x', 'x', '{}', '{}', '[1,2]'::jsonb, '\"str\"'::json, 1, NULL, NULL, NULL, NULL),"
            " (4, 'x', 'x', 'x', '{}', '{}', '42'::jsonb, '7'::json, 1, NULL, NULL, NULL, NULL)",
            (_RAW_EMAIL, _RAW_PHONE, _RAW_NOTE, _RAW_EMAIL, '{"owner": "' + _RAW_EMAIL + '", "k": 2}', '{"a": 1}'),
        )
        # 分類表にある名前の表（suppliers.postal_code は mask_bare・default_language は allow）
        _make_table(
            c,
            "public.suppliers",
            [("id", "int"), ("name", "text"), ("postal_code", "text"), ("default_language", "text")],
        )
        c.execute("INSERT INTO public.suppliers VALUES (1, %s, %s, 'ja')", (_RAW_NOTE, _RAW_ZIP))
        # 全部が秘密列の表・写しの表・テナントの表（RLS つき）
        _make_table(c, "public.only_secrets", [("password_hash", "text"), ("api_key", "text")])
        _make_table(c, "public.pii_demo_backup_old", [("id", "int"), ("email", "text")])
        c.execute("CREATE SCHEMA ai_ro")  # 今の読む窓口のスキーマ（ai_reader_cloud が読めないことの確認用）
        c.execute("CREATE SCHEMA tenant_001")
        _make_table(c, "tenant_001.leads", [("id", "int"), ("customer_name", "text"), ("email", "text")])
        c.execute("INSERT INTO tenant_001.leads VALUES (1, %s, %s)", (_RAW_NOTE, _RAW_EMAIL))
        _make_table(c, "tenant_001.guarded", [("id", "int"), ("tenant_id", "int"), ("memo", "text")])
        c.execute("INSERT INTO tenant_001.guarded VALUES (1, 1, 'm1'), (2, 2, 'm2')")
        c.execute("ALTER TABLE tenant_001.guarded ENABLE ROW LEVEL SECURITY")
        c.execute("CREATE POLICY only_one ON tenant_001.guarded USING (tenant_id = 1)")
        c.execute("ANALYZE")
        c.execute("RESET ROLE")
        c.execute("SET ROLE aic_owner")
        c.execute(_read(_META_SQL))
        c.execute(_read(_CREATE_SQL))
        c.execute("RESET ROLE")
        yield conn
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _rows(conn, sql, role=None, params=None):
    c = conn.cursor()
    try:
        if role:
            c.execute(f"SET ROLE {role}")
        c.execute(sql, params)
        return c.fetchall()
    finally:
        c.execute("RESET ROLE")


def _cloud(conn, sql, params=None):
    return _rows(conn, sql, role="ai_reader_cloud", params=params)


def _flat(rows):
    return repr(rows)


_RAW_VALUES = (_RAW_EMAIL, _RAW_PHONE, _RAW_NOTE, _RAW_ZIP, "tok-secret", "abc")


def _assert_no_raw(text_):
    for raw in _RAW_VALUES:
        assert raw not in text_, f"元の値が出た: {raw!r}"


def test_meta_migration_without_ai_reader(cluster):
    """ai_reader が無い DB（CI の内部の試し）でも meta の migration が 2 回通る。
    ai_reader はクラスタ共通で、ほかの試験が作ると残る。役割の名前を確実に無い名前へ置き換えて流す（docs/handoff/ci-test-shared-collisions/design.md 便1）。"""
    absent = f"ai_reader_absent_{uuid.uuid4().hex[:8]}"
    sql = re.sub(r"\bai_reader\b", absent, _read(_META_SQL))
    assert absent in sql
    cur = cluster.control.cursor()
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (absent,))
    assert cur.fetchone() is None
    name, conn = _new_db(cluster.control, "ai_cloud_noreader")
    try:
        c = conn.cursor()
        c.execute(sql)
        c.execute(sql)
        assert _rows(conn, "SELECT to_regclass('ai_cloud_meta.column_class') IS NOT NULL")[0][0] is True
    finally:
        conn.close()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def test_meta_grants_with_ai_reader(cluster):
    """ai_reader がある DB では、ai_cloud_meta の USAGE と 3 表の SELECT が ai_reader に付く。"""
    name, conn = _new_db(cluster.control, "ai_cloud_reader")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
        c.execute(_read(_META_SQL))
        one =lambda sql: _rows(conn, sql)[0][0]  # noqa: E731
        assert one("SELECT has_schema_privilege('ai_reader', 'ai_cloud_meta', 'USAGE')") is True
        for t in ("column_class", "build_log", "build_columns"):
            assert one(f"SELECT has_table_privilege('ai_reader', 'ai_cloud_meta.{t}', 'SELECT')") is True
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def test_view_built_and_logged(pg):
    """ビューができ、build_log の最新が ok=t・failed_count=0。全部が秘密列の表と写しの表は作られない。"""
    views = {r[0] for r in _rows(pg, "SELECT viewname FROM pg_views WHERE schemaname = 'ai_cloud'")}
    assert {"public__pii_demo", "public__suppliers", "tenant_001__leads", "tenant_001__guarded"} <= views
    assert "public__only_secrets" not in views
    assert "public__pii_demo_backup_old" not in views
    ok, failed, n = _rows(
        pg, "SELECT ok, failed_count, view_count FROM ai_cloud_meta.build_log ORDER BY built_at DESC LIMIT 1"
    )[0]
    assert ok is True and failed == 0 and n == len(views)


def test_t1_masked_values_and_shapes(pg):
    """T1: 伏せた形（長さと種類だけ）。秘密列は列ごと無い。数や日付はそのまま。"""
    rows = _cloud(
        pg,
        "SELECT id, email, phone_number, tags, matrix, payload, payload_json FROM ai_cloud.public__pii_demo ORDER BY id",
    )
    r1 = rows[0]
    assert r1[1] == f"masked:len={len(_RAW_EMAIL)}:ascii"
    assert r1[2] == f"masked:len={len(_RAW_PHONE)}:ascii"
    assert r1[3] == "masked:array:n=2"
    assert r1[4] == "masked:array:n=4"  # 多次元でも全要素の数
    jlen = [
        _rows(pg, f"SELECT char_length(payload::text) FROM public.pii_demo WHERE id = {i}", role="aic_owner")[0][0]
        for i in (1, 2, 3, 4)
    ]
    assert r1[5] == f"masked:json:len={jlen[0]}:keys=2"
    assert r1[6] == "masked:json:len=8:keys=1"
    # NULL は NULL、空文字は空文字
    assert rows[1][1] is None and rows[1][2] == ""
    # 配列・文字・数・null の json で落ちない（最上位のキーは object のときだけ数える）
    assert rows[1][5] == f"masked:json:len={jlen[1]}:keys=0"
    assert rows[2][5] == f"masked:json:len={jlen[2]}:keys=0" and rows[2][6] == "masked:json:len=5:keys=0"
    assert rows[3][5] == f"masked:json:len={jlen[3]}:keys=0" and rows[3][6] == "masked:json:len=1:keys=0"
    # そのままの型
    amount, born = _cloud(pg, "SELECT amount, born FROM ai_cloud.public__pii_demo WHERE id = 1")[0]
    assert float(amount) == 12.5 and str(born) == "2000-01-01"
    cols = {
        r[0] for r in _rows(pg, "SELECT column_name FROM information_schema.columns WHERE table_schema = 'ai_cloud'")
    }
    assert "access_token" not in cols and "password_hash" not in cols
    # 多バイトの形
    assert _cloud(pg, "SELECT name FROM ai_cloud.public__suppliers")[0][0].startswith("masked:len=")
    assert "mixed" in _cloud(pg, "SELECT name FROM ai_cloud.public__suppliers")[0][0]


def test_t1_classification_applied(pg):
    """分類表の mask_bare は masked だけ。allow はそのまま。分類の無い text は伏せる。"""
    postal, lang = _cloud(pg, "SELECT postal_code, default_language FROM ai_cloud.public__suppliers")[0]
    assert postal == "masked"
    assert lang == "ja"
    assert _cloud(pg, "SELECT customer_name FROM ai_cloud.tenant_001__leads")[0][0].startswith("masked:len=")


def test_t1_read_paths_do_not_leak(pg):
    """T1: 別名・式・連結・substring・md5・length・to_json・UNION・型変換のエラーで読んでも元の値が出ない。"""
    queries = [
        "SELECT email AS x FROM ai_cloud.public__pii_demo",
        "SELECT upper(email), lower(phone_number), email || '/' || phone_number FROM ai_cloud.public__pii_demo",
        "SELECT substring(email, 1, 5), left(email, 3), right(email, 3), md5(email), length(email) FROM ai_cloud.public__pii_demo",
        "SELECT to_json(t), row_to_json(t)::text, t::text FROM ai_cloud.public__pii_demo t",
        "SELECT email FROM ai_cloud.public__pii_demo UNION SELECT note FROM ai_cloud.public__pii_demo",
        "SELECT * FROM ai_cloud.public__pii_demo WHERE email LIKE '%alice%'",
        "SELECT * FROM ai_cloud.public__pii_demo WHERE phone_number = '090-1234-5678'",
        "SELECT count(*) FROM ai_cloud.public__pii_demo WHERE email LIKE 'alice%'",
        "SELECT string_agg(email, ',') FROM ai_cloud.public__pii_demo",
        "SELECT payload::text, payload_json::text FROM ai_cloud.public__pii_demo",
    ]
    out = []
    for q in queries:
        out.append(_flat(_cloud(pg, q)))
    _assert_no_raw("\n".join(out))
    # LIKE で元の値は当たらない
    assert _cloud(pg, "SELECT count(*) FROM ai_cloud.public__pii_demo WHERE email LIKE 'alice%'")[0][0] == 0
    # 型変換のエラーに元の値が出ない
    import psycopg2

    c = pg.cursor()
    c.execute("SET ROLE ai_reader_cloud")
    try:
        for q in (
            "SELECT email::int FROM ai_cloud.public__pii_demo WHERE id = 1",
            "SELECT (email::text)::numeric FROM ai_cloud.public__pii_demo WHERE id = 1",
            "SELECT note::date FROM ai_cloud.public__pii_demo WHERE id = 1",
        ):
            with pytest.raises(psycopg2.Error) as ei:
                c.execute(q)
            _assert_no_raw(str(ei.value))
    finally:
        c.execute("RESET ROLE")


def test_t1b_statistics_and_explain_do_not_leak(pg):
    """T1b: pg_stats・pg_stats_ext・pg_stats_ext_exprs・EXPLAIN (VERBOSE) から元の値が出ない。"""
    out = []
    for q in (
        "SELECT * FROM pg_stats WHERE schemaname IN ('public', 'tenant_001', 'ai_cloud')",
        "SELECT * FROM pg_stats_ext",
        "SELECT * FROM pg_stats_ext_exprs",
    ):
        out.append(_flat(_cloud(pg, q)))
    out.append(
        _flat(_cloud(pg, "EXPLAIN (VERBOSE) SELECT * FROM ai_cloud.public__pii_demo WHERE email = 'zzz-not-the-value'"))
    )
    out.append(_flat(_cloud(pg, "EXPLAIN (VERBOSE, ANALYZE) SELECT email, note FROM ai_cloud.public__pii_demo")))
    _assert_no_raw("\n".join(out))
    # 元の表の統計は ai_reader_cloud には見えない（列の SELECT 権限が無い）
    assert _cloud(pg, "SELECT count(*) FROM pg_stats WHERE schemaname = 'public' AND tablename = 'pii_demo'")[0][0] == 0


def test_c_view_owner_passes_rls_like_ai_ro(pg):
    """§3(c): 持ち主（非 superuser・FORCE なし）のビューは tenant の RLS を越える。ai_cloud も同じ。"""
    owner_rows = _rows(pg, "SELECT count(*) FROM tenant_001.guarded", role="aic_owner")[0][0]
    cloud_rows = _cloud(pg, "SELECT count(*) FROM ai_cloud.tenant_001__guarded")[0][0]
    print(f"RLS: owner(table)={owner_rows} ai_cloud(view)={cloud_rows}")
    assert owner_rows == 2  # 持ち主は RLS の対象外（FORCE なし）
    assert cloud_rows == 2


def test_m8_privileges(pg):
    """M8（受入）: ai_reader_cloud は ai_cloud だけ。ai_reader は meta を読める。build_views はだれにも付けない。"""
    one = lambda sql: _rows(pg, sql)[0][0]  # noqa: E731
    assert one("SELECT has_schema_privilege('ai_reader_cloud', 'ai_ro', 'USAGE')") is False
    assert one("SELECT has_schema_privilege('ai_reader_cloud', 'ai_cloud_meta', 'USAGE')") is False
    assert one("SELECT has_schema_privilege('ai_reader_cloud', 'ai_cloud', 'USAGE')") is True
    assert one("SELECT has_schema_privilege('ai_reader', 'ai_cloud_meta', 'USAGE')") is True
    assert one("SELECT has_function_privilege('ai_reader', 'ai_cloud_meta.build_views()', 'EXECUTE')") is False
    assert one("SELECT has_function_privilege('ai_reader_cloud', 'ai_cloud_meta.build_views()', 'EXECUTE')") is False
    for t in ("column_class", "build_log", "build_columns"):
        assert one(f"SELECT has_table_privilege('ai_reader', 'ai_cloud_meta.{t}', 'SELECT')") is True
        assert one(f"SELECT has_table_privilege('ai_reader_cloud', 'ai_cloud_meta.{t}', 'SELECT')") is False
    n = one(
        "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE c.relkind IN ('r', 'p') AND (n.nspname = 'public' OR n.nspname LIKE 'tenant\\_%')"
        " AND has_table_privilege('ai_reader_cloud', c.oid, 'SELECT')"
    )
    assert n == 0
    # ロールの属性は ai_reader と同じ（pg_roles。rolconfig を含む）
    attrs = "rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls, rolconnlimit, rolcanlogin"
    a = _rows(pg, f"SELECT {attrs} FROM pg_roles WHERE rolname = 'ai_reader'")[0]
    b = _rows(pg, f"SELECT {attrs} FROM pg_roles WHERE rolname = 'ai_reader_cloud'")[0]
    assert a == b
    cfg = sorted(_rows(pg, "SELECT unnest(rolconfig) FROM pg_roles WHERE rolname = 'ai_reader_cloud'"))
    assert cfg == sorted(_rows(pg, "SELECT unnest(rolconfig) FROM pg_roles WHERE rolname = 'ai_reader'"))
    assert ("log_statement=all",) in cfg
    # 直接は読めない
    import psycopg2

    for sql in (
        "SELECT * FROM public.pii_demo",
        "SELECT * FROM ai_cloud_meta.column_class",
        "SELECT * FROM ai_cloud_meta.build_columns",
        "SELECT ai_cloud_meta.build_views()",
    ):
        c = pg.cursor()
        c.execute("SET ROLE ai_reader_cloud")
        try:
            with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                c.execute(sql)
        finally:
            c.execute("RESET ROLE")


def test_m8_acceptance_masks_counted(pg):
    """§5「伏せてある」①②③: mask 系でない pass は allow か「そのまま」の型だけ。viewdef の 'masked の数 = mask 系の列数。"""
    pass_bad = _rows(
        pg,
        "SELECT count(*) FROM ai_cloud_meta.build_columns WHERE mode = 'pass' AND coalesce(class, '') <> 'allow'"
        " AND split_part(source_type, '(', 1) NOT IN ('smallint', 'integer', 'bigint', 'numeric', 'real',"
        " 'double precision', 'boolean', 'date', 'time without time zone', 'time with time zone',"
        " 'timestamp without time zone', 'timestamp with time zone', 'interval', 'uuid')",
        role="ai_reader",
    )[0][0]
    assert pass_bad == 0
    mismatch = _rows(
        pg,
        "SELECT v.view_name, (length(pg_get_viewdef(c.oid)) - length(replace(pg_get_viewdef(c.oid), '''masked', ''))) / 7 AS n,"
        " (SELECT count(*) FROM ai_cloud_meta.build_columns b WHERE b.view_name = v.view_name AND b.mode IN ('mask', 'mask_bare')) AS m"
        " FROM (SELECT DISTINCT view_name FROM ai_cloud_meta.build_columns) v"
        " JOIN pg_class c ON c.relname = v.view_name"
        " AND c.relnamespace = (SELECT oid FROM pg_namespace WHERE nspname = 'ai_cloud')",
        role="ai_reader",
    )
    assert mismatch
    assert [r for r in mismatch if r[1] != r[2]] == []


# ---------------------------------------------------------------- T10b


def test_t10b_role_with_other_attributes_stops_migration(pg):
    """T10b: 属性違いの同名ロール（BYPASSRLS つき）がある状態でロールの migration を流すと止まり、属性は書き換えない。
    ロールの属性は pg_roles で測る（rolconfig を含む）。属性を変えるので superuser が要る（要らなければ skip）。"""
    import psycopg2

    c = pg.cursor()
    c.execute("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
    if not c.fetchone()[0]:
        pytest.skip("ロールの属性を変えるには superuser が要る")
    with role_catalog_lock():
        c.execute("ALTER ROLE ai_reader_cloud BYPASSRLS")
        try:
            with pytest.raises(psycopg2.Error) as ei:
                c.execute(_read(_ROLE_SQL))
            assert "unexpected attributes" in str(ei.value)
            # 属性は書き換えられていない（止まっただけ）
            assert _rows(pg, "SELECT rolbypassrls FROM pg_roles WHERE rolname = 'ai_reader_cloud'")[0][0] is True
        finally:
            c.execute("ALTER ROLE ai_reader_cloud NOBYPASSRLS")
        # 元に戻せば通る
        c.execute(_read(_ROLE_SQL))
        assert _rows(pg, "SELECT rolbypassrls FROM pg_roles WHERE rolname = 'ai_reader_cloud'")[0][0] is False


def test_role_migration_is_idempotent(pg):
    """同じ属性なら何度流しても通り、drop → create もできる（デプロイの毎回の実行）。"""
    c = pg.cursor()
    with role_catalog_lock():
        c.execute(_read(_ROLE_SQL))
    c.execute(_read(_DROP_SQL))
    assert _rows(pg, "SELECT count(*) FROM pg_namespace WHERE nspname = 'ai_cloud'")[0][0] == 0
    c.execute(_read(_CREATE_SQL))
    assert _rows(pg, "SELECT count(*) FROM pg_namespace WHERE nspname = 'ai_cloud'")[0][0] == 1
    assert _cloud(pg, "SELECT count(*) FROM ai_cloud.public__pii_demo")[0][0] == 4
    # meta の migration も冪等（分類表の中身は消えない）
    n0 = _rows(pg, "SELECT count(*) FROM ai_cloud_meta.column_class")[0][0]
    c.execute(_read(_META_SQL))
    assert _rows(pg, "SELECT count(*) FROM ai_cloud_meta.column_class")[0][0] == n0 == 1234


# ---------------------------------------------------------------- T10（CI の見張り）


def _classification_gaps(conn):
    """分類の漏れを返す。対象は public と tenant_* の全部の表（写しの表を除く）の全列のうち、秘密列の deny に当たらないもの。

    - 「そのまま」でない型の列に column_class の行が無い
    - 正規表現（_NAME_RE）に当たる列は型を問わず行が要る
    - allow で reason が空
    """
    cur = conn.cursor()
    cur.execute(
        "SELECT n.nspname, c.relname, a.attname, ty.typname, ty.typtype"
        " FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped"
        " JOIN pg_type ty ON ty.oid = a.atttypid"
        " WHERE c.relkind IN ('r', 'p') AND (n.nspname = 'public' OR n.nspname LIKE 'tenant\\_%')"
    )
    cols = cur.fetchall()
    cur.execute("SELECT schema_pattern, table_name, column_name, class, reason FROM ai_cloud_meta.column_class")
    cls = {(r[0], r[1], r[2]): (r[3], r[4]) for r in cur.fetchall()}
    gaps = []
    for sch, rel, col, typname, typtype in cols:
        if _COPY_RE.search(rel):
            continue
        if _DENY_RE.search(col.lower()):
            continue
        key = ("public" if sch == "public" else "tenant_*", rel, col)
        row = cls.get(key)
        passes = (typtype == "b" and typname in _PASS_TYPES) or typtype == "e"
        if (not passes) and row is None:
            gaps.append((sch, rel, col, typname, "分類なし"))
        elif _NAME_RE.search(col) and row is None:
            gaps.append((sch, rel, col, typname, "名前の見張りに当たるが分類なし"))
        elif row is not None and row[0] == "allow" and not row[1].strip():
            gaps.append((sch, rel, col, typname, "allow の理由が空"))
    return gaps


def test_t10_classification_covers_real_shaped_tables(cluster):
    """T10: 本番の形の表（tenant の型紙 + public の表）の全列に、必要な分類の行がある。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    name, conn = _new_db(cluster.control, "ai_cloud_t10")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        # public / tenant の表は、既存の試験と同じ本番 migration 順の作り方（tests/rls_bootstrap.py）で作る
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_CREATE_SQL))
        tenant_schemas = _rows(conn, "SELECT nspname FROM pg_namespace WHERE nspname LIKE 'tenant\\_%'")
        assert tenant_schemas, "tenant_* のスキーマが作れていない"
        # 試験の足場（tests/rls_bootstrap.py）だけにある列。本番には無い（2026-10-31 04:09 JST に reader の道で確認、
        # AUDIT sha=a40f10a0a8a5。本番の suppliers は public.suppliers だけで分類表に 25 行ある）。
        # docs/handoff/cloud-case-ai/stage1-h-decision.md §1
        scaffold_only = {
            ("public", "tenants", "company_name"),
            *(
                ("tenant_001", "suppliers", col)
                for col in ("supplier_code", "name", "contact_name", "email", "phone", "address", "notes")
            ),
        }
        gaps = [g for g in _classification_gaps(conn) if g[:3] not in scaffold_only]
        print(f"T10 gaps={len(gaps)}")
        for g in gaps:
            print("T10 GAP", g)
        assert gaps == []
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


# ADR-1055 段A: 新しい3表と auth_events の新しい列（合計 19 列）に column_class の行があることを名前で確かめる。
_DEVICE_APPROVAL_CLASSIFIED = {
    ("user_trusted_devices", c)
    for c in ("label", "user_agent", "created_via", "created_ip", "created_location", "last_ip", "last_location")
} | {
    ("auth_login_requests", c)
    for c in (
        "status", "match_number", "candidates", "label", "user_agent", "ip", "location",
        "decided_via", "decided_note", "reject_reason",
    )
} | {("user_recovery_codes", "code_id"), ("auth_events", "reason")}  # fmt: skip


def test_t10_new_device_approval_columns_are_classified_on_bootstrapped_db(cluster):
    """本番の migration 順に近い DB（bootstrap + auth の migration）に本便の migration を流し、
    新しい 19 列に column_class の行があり、分類の漏れが無い。

    public.users は tests/rls_bootstrap.py、auth_events と auth_refresh_tokens は本物の migration で作る
    （表の形をテストに写さない）。専用の DB を作り、終わったら消す。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    assert len(_DEVICE_APPROVAL_CLASSIFIED) == 19
    name, conn = _new_db(cluster.control, "ai_cloud_t10_device")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_AUTH_EVENTS_SQL))
        c.execute(_read(_SELF_AUTH_SQL))
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn, "SELECT table_name, column_name FROM ai_cloud_meta.column_class WHERE schema_pattern = 'public'"
        )
        have = {(r[0], r[1]) for r in rows}
        missing = _DEVICE_APPROVAL_CLASSIFIED - have
        assert missing == set(), f"column_class に行が無い: {sorted(missing)}"

        c.execute(_read(_DEVICE_APPROVAL_SQL))
        c.execute(_read(_DEVICE_APPROVAL_SQL))  # 冪等
        new_tables = {"user_trusted_devices", "auth_login_requests", "user_recovery_codes"}
        gaps = [
            g for g in _classification_gaps(conn) if g[1] in new_tables or (g[1], g[2]) == ("auth_events", "reason")
        ]
        assert gaps == []
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


# ADR-1055 段W: 通知の購読の表の3列（endpoint・p256dh・auth）に column_class の行があることを名前で確かめる。
_WEB_PUSH_CLASSIFIED = {("user_push_subscriptions", c) for c in ("auth", "endpoint", "p256dh")}


def test_t10_web_push_columns_are_classified_on_bootstrapped_db(cluster):
    """本番の migration 順に近い DB に段W の migration を流し、3列に column_class の行があり、分類の漏れが無い。

    流す順: bootstrap → auth_events → 自社ログインの表 → ai_cloud の分類 → 段A → 段W（2回・冪等）。
    専用の DB を作り、終わったら消す。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    assert len(_WEB_PUSH_CLASSIFIED) == 3
    name, conn = _new_db(cluster.control, "ai_cloud_t10_webpush")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_AUTH_EVENTS_SQL))
        c.execute(_read(_SELF_AUTH_SQL))
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn, "SELECT table_name, column_name FROM ai_cloud_meta.column_class WHERE schema_pattern = 'public'"
        )
        have = {(r[0], r[1]) for r in rows}
        missing = _WEB_PUSH_CLASSIFIED - have
        assert missing == set(), f"column_class に行が無い: {sorted(missing)}"

        c.execute(_read(_DEVICE_APPROVAL_SQL))
        c.execute(_read(_WEB_PUSH_SQL))
        c.execute(_read(_WEB_PUSH_SQL))  # 冪等
        gaps = [g for g in _classification_gaps(conn) if g[1] == "user_push_subscriptions"]
        assert gaps == []
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


# ADR-1058 段1a: AI の担当の表3つと使用の記録の2列に column_class の行があることを名前で確かめる。
# ADR-1096 便 A: 使用の記録の billed_to と会社の鍵の表の provider も同じ形で確かめる。
_AI_JOB_CLASSIFIED = {
    ("ai_job_assignment_history", "job_key"),
    ("ai_job_assignments", "job_key"),
    ("ai_job_choices", "job_key"),
    ("ai_job_choices", "provider"),
    ("ai_job_choices", "model"),
    ("ai_job_tenant_assignments", "job_key"),
    ("llm_usage_events", "outcome"),
    ("llm_usage_events", "error_code"),
    ("llm_usage_events", "billed_to"),
    ("tenant_ai_credentials", "provider"),
}


def test_t10_ai_job_assignment_columns_are_classified_on_bootstrapped_db(cluster):
    """本番の migration 順に近い DB に段1a・会社ごとの担当・会社の鍵の migration を流し、10列に column_class の行があり、分類の漏れが無い。

    流す順: bootstrap → pipeline の public 表 → llm_usage_events → 段1a（2回・冪等）→ 会社ごとの担当（2回・冪等）
    → 会社の鍵の表と billed_to の列（それぞれ2回・冪等）→ ai_cloud の分類。
    専用の DB を作り、終わったら消す。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    assert len(_AI_JOB_CLASSIFIED) == 10
    name, conn = _new_db(cluster.control, "ai_cloud_t10_aijob")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_PIPELINE_PUBLIC_SQL))
        c.execute(_read(_LLM_USAGE_SQL))
        c.execute(_read(_AI_JOB_SQL))
        c.execute(_read(_AI_JOB_SQL))  # 冪等
        c.execute(_read(_AI_JOB_TENANT_SQL))
        c.execute(_read(_AI_JOB_TENANT_SQL))  # 冪等
        # added_by_tenant_id（会社の番号・int4）は型で「そのまま」になり、column_class の行は要らない（下の漏れの確かめで見る）
        c.execute(_read(_AI_JOB_ADDED_BY_SQL))
        c.execute(_read(_AI_CREDENTIALS_SQL))
        c.execute(_read(_AI_CREDENTIALS_SQL))  # 冪等
        c.execute(_read(_LLM_BILLED_TO_SQL))
        c.execute(_read(_LLM_BILLED_TO_SQL))  # 冪等
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn, "SELECT table_name, column_name FROM ai_cloud_meta.column_class WHERE schema_pattern = 'public'"
        )
        have = {(r[0], r[1]) for r in rows}
        missing = _AI_JOB_CLASSIFIED - have
        assert missing == set(), f"column_class に行が無い: {sorted(missing)}"

        new_tables = {
            "ai_job_choices",
            "ai_job_assignments",
            "ai_job_assignment_history",
            "ai_job_tenant_assignments",
            "llm_usage_events",
            "tenant_ai_credentials",
        }
        gaps = [g for g in _classification_gaps(conn) if g[1] in new_tables]
        assert gaps == [], f"分類の漏れ（表名・列名）: {[(g[1], g[2]) for g in gaps]}"
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


# ADR-1061 便2-2b: 契約と請求書の public の9表の23列に column_class の行があることを名前で確かめる。
_VIEWER_ACCOUNTS_SQL = "20261016_150000_add_viewer_accounts.sql"
_VIEWER_CONTRACT_SQL = "20261112_150000_create_viewer_contract_public_tables.sql"
_VIEWER_CONTRACT_TABLES = {
    "prefectures", "sa_products", "sa_plans", "sa_plan_features", "sa_contracts", "tax_rates",
    "viewer_invoices", "viewer_invoice_number_seq", "viewer_invoice_lines",
}  # fmt: skip
_VIEWER_INVOICE_MASKED = {
    "bill_to_snapshot", "drive_error", "drive_file_id", "drive_web_link",
    "invoice_number", "issuer_snapshot", "mail_error", "mail_to",
}  # fmt: skip
_VIEWER_CONTRACT_CLASSIFIED = (
    {("prefectures", c) for c in ("code", "name_en", "name_ja")}
    | {("sa_contracts", "status"), ("sa_plan_features", "feature_key")}
    | {("sa_plans", c) for c in ("billing_interval", "billing_type", "code", "name")}
    | {("sa_products", c) for c in ("code", "name")}
    | {("viewer_invoice_lines", c) for c in ("description", "line_type")}
    | {("viewer_invoices", c) for c in _VIEWER_INVOICE_MASKED | {"status", "mail_sent_at"}}
)


def test_t10_viewer_contract_columns_are_classified_on_bootstrapped_db(cluster):
    """本番の migration 順に近い DB に便2-2a の migration を流し、23列に column_class の行があり、9表に分類の漏れが無い。

    流す順: bootstrap → 閲覧者の名簿 → 便2-2a（2回・冪等）→ ai_cloud の分類。
    請求書の表の8列は mask、status と mail_sent_at は pass で作られる。専用の DB を作り、終わったら消す。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    assert len(_VIEWER_CONTRACT_CLASSIFIED) == 23
    assert len(_VIEWER_CONTRACT_TABLES) == 9
    name, conn = _new_db(cluster.control, "ai_cloud_t10_vcontract")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_VIEWER_ACCOUNTS_SQL))
        c.execute(_read(_VIEWER_CONTRACT_SQL))
        c.execute(_read(_VIEWER_CONTRACT_SQL))  # 冪等
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn, "SELECT table_name, column_name FROM ai_cloud_meta.column_class WHERE schema_pattern = 'public'"
        )
        have = {(r[0], r[1]) for r in rows}
        missing = _VIEWER_CONTRACT_CLASSIFIED - have
        assert missing == set(), f"column_class に行が無い: {sorted(missing)}"

        gaps = [g for g in _classification_gaps(conn) if g[1] in _VIEWER_CONTRACT_TABLES]
        assert gaps == [], f"分類の漏れ（表名・列名）: {[(g[1], g[2]) for g in gaps]}"

        modes = dict(
            _rows(
                conn,
                "SELECT column_name, mode FROM ai_cloud_meta.build_columns WHERE source = 'public.viewer_invoices'",
            )
        )
        for col in sorted(_VIEWER_INVOICE_MASKED):
            assert modes[col] == "mask", col
        assert modes["status"] == "pass"
        assert modes["mail_sent_at"] == "pass"
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


# ADR-1061 便2-2c1: 発行元の会社情報と振込先のテナントの4表・請求書の発行元区分・Drive の海外用フォルダに column_class の行があることを名前で確かめる。
_ISSUER_TABLES = {
    "tenant_issuer_profiles", "tenant_invoice_payment_methods",
    "tenant_invoice_payment_bank", "tenant_invoice_payment_wise",
}  # fmt: skip
_ISSUER_CLASSIFIED = (
    {("tenant_issuer_profiles", c) for c in (
        "address1", "address2", "city", "company_name", "country_code", "email", "phone",
        "postal_code", "prefecture_code", "registration_number", "state_region", "website", "region",
    )}
    | {("tenant_invoice_payment_methods", c) for c in ("display_name", "method_type", "region")}
    | {("tenant_invoice_payment_bank", c) for c in (
        "account_holder", "bank_account_type", "bank_address", "bank_branch", "bank_name", "swift_code", "method_type",
    )}
    | {("tenant_invoice_payment_wise", c) for c in (
        "account_holder", "bank_address", "bank_name", "note", "swift_bic", "wise_email", "method_type", "wise_currency",
    )}
    | {("invoices", "issuer_region")}
)  # fmt: skip


def test_t10_issuer_columns_are_classified_on_bootstrapped_db(cluster):
    """新しい会社の作り方（tenant.py）で作ったテナントに、便2-2c1 の 32 列の column_class の行があり、4表と請求書の発行元区分に分類の漏れが無い。

    口座番号（bank_account_number）と IBAN（iban）は名前の決まりで読めない列なので分類の行を持たない。
    public の Drive 設定の海外用フォルダ（overseas_folder_id）の行もあることを確かめる。専用の DB を作り、終わったら消す。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    assert len(_ISSUER_CLASSIFIED) == 32
    name, conn = _new_db(cluster.control, "ai_cloud_t10_issuer")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn, "SELECT table_name, column_name FROM ai_cloud_meta.column_class WHERE schema_pattern = 'tenant_*'"
        )
        have = {(r[0], r[1]) for r in rows}
        missing = _ISSUER_CLASSIFIED - have
        assert missing == set(), f"column_class に行が無い: {sorted(missing)}"
        drive = _rows(
            conn,
            "SELECT 1 FROM ai_cloud_meta.column_class WHERE schema_pattern = 'public'"
            " AND table_name = 'tenant_google_drive_config' AND column_name = 'overseas_folder_id'",
        )
        assert len(drive) == 1

        gaps = [
            g for g in _classification_gaps(conn)
            if g[1] in _ISSUER_TABLES or (g[1] == "invoices" and g[2] == "issuer_region")
        ]  # fmt: skip
        assert gaps == [], f"分類の漏れ（表名・列名）: {[(g[1], g[2]) for g in gaps]}"
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


_SECRETARY_RULES_SQL = "20261113_100000_create_secretary_rules.sql"
_SECRETARY_RULES_TABLES = {"secretary_rules", "secretary_rule_checks"}
_SECRETARY_RULES_CLASSIFIED = {
    ("secretary_rule_checks", "model"),
    ("secretary_rule_checks", "sdk"),
    ("secretary_rule_checks", "status"),
    ("secretary_rules", "rule_text"),
    ("secretary_rules", "source_reply"),
    ("secretary_rules", "source_text"),
    ("secretary_rules", "source_kind"),
    ("secretary_rules", "status"),
}


def test_t10_secretary_rules_columns_are_classified_on_bootstrapped_db(cluster):
    """ADR-1077 便1: 秘書の決まり帳の2表の8列に column_class の行があり、分類の漏れが無い。

    流す順: bootstrap → pipeline の public 表 → llm_usage_events → 便1（2回・冪等）→ ai_cloud の分類。
    専用の DB を作り、終わったら消す。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    assert len(_SECRETARY_RULES_CLASSIFIED) == 8
    name, conn = _new_db(cluster.control, "ai_cloud_t10_secretary")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_PIPELINE_PUBLIC_SQL))
        c.execute(_read(_LLM_USAGE_SQL))
        c.execute(_read(_SECRETARY_RULES_SQL))
        c.execute(_read(_SECRETARY_RULES_SQL))  # 冪等
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn, "SELECT table_name, column_name FROM ai_cloud_meta.column_class WHERE schema_pattern = 'public'"
        )
        have = {(r[0], r[1]) for r in rows}
        missing = _SECRETARY_RULES_CLASSIFIED - have
        assert missing == set(), f"column_class に行が無い: {sorted(missing)}"

        gaps = [g for g in _classification_gaps(conn) if g[1] in _SECRETARY_RULES_TABLES]
        assert gaps == [], f"分類の漏れ（表名・列名）: {[(g[1], g[2]) for g in gaps]}"
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


_CONDITION_DEFINITIONS_SQL = "20260921_090000_create_condition_definitions.sql"
_TERM_TABLES_SQL = "20270101_200000_create_translation_term_tables.sql"
_TERM_TABLES = {"translation_term_cards", "translation_term_words"}
_TERM_CLASSIFIED = {
    ("translation_term_cards", "kind"),
    ("translation_term_cards", "note"),
    ("translation_term_cards", "share_status"),
    ("translation_term_cards", "status"),
    ("translation_term_words", "card_status"),
    ("translation_term_words", "lang"),
    ("translation_term_words", "role"),
    ("translation_term_words", "word"),
    ("translation_term_words", "word_norm"),
}


def test_t10_translation_term_columns_are_classified_on_bootstrapped_db(cluster):
    """translation-growth PR3: 用語カードの2表の9列に column_class の行があり、分類の漏れが無い。

    流す順: bootstrap → pipeline の public 表 → llm_usage_events → 状態の定義（無ければ）→ 用語カード（2回・冪等）
    → ai_cloud の分類。専用の DB を作り、終わったら消す。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    assert len(_TERM_CLASSIFIED) == 9
    name, conn = _new_db(cluster.control, "ai_cloud_t10_terms")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_PIPELINE_PUBLIC_SQL))
        c.execute(_read(_LLM_USAGE_SQL))
        if _rows(conn, "SELECT to_regclass('public.condition_definitions') IS NULL")[0][0]:
            c.execute(_read(_CONDITION_DEFINITIONS_SQL))
        c.execute(_read(_TERM_TABLES_SQL))
        c.execute(_read(_TERM_TABLES_SQL))  # 冪等
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn, "SELECT table_name, column_name FROM ai_cloud_meta.column_class WHERE schema_pattern = 'public'"
        )
        have = {(r[0], r[1]) for r in rows}
        missing = _TERM_CLASSIFIED - have
        assert missing == set(), f"column_class に行が無い: {sorted(missing)}"

        gaps = [g for g in _classification_gaps(conn) if g[1] in _TERM_TABLES]
        assert gaps == [], f"分類の漏れ（表名・列名）: {[(g[1], g[2]) for g in gaps]}"
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


_SHARED_ROLE_TABLES_SQL = "20270102_200000_create_shared_role_tables.sql"
_SHARED_ROLE_TABLES = {
    "roles", "role_permissions", "role_permission_customizations",
    "user_roles", "role_discord_links", "role_allowed_tenants",
}  # fmt: skip
_SHARED_ROLE_CLASSIFIED = {
    ("role_discord_links", "discord_role_id"),
    ("roles", "code"),
    ("roles", "color"),
    ("roles", "description"),
    ("roles", "name"),
    ("roles", "system_key"),
}


def test_t10_shared_role_columns_are_classified_on_bootstrapped_db(cluster):
    """role-shared-master 便1: ロールの6表の文字の6列に column_class の行があり、分類の漏れが無い。

    流す順: bootstrap → pipeline の public 表 → llm_usage_events → ロールの6表（2回・冪等）→ ai_cloud の分類。
    専用の DB を作り、終わったら消す。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    assert len(_SHARED_ROLE_CLASSIFIED) == 6
    name, conn = _new_db(cluster.control, "ai_cloud_t10_roles")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_PIPELINE_PUBLIC_SQL))
        c.execute(_read(_LLM_USAGE_SQL))
        c.execute(_read(_SHARED_ROLE_TABLES_SQL))
        c.execute(_read(_SHARED_ROLE_TABLES_SQL))  # 冪等
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn,
            "SELECT table_name, column_name, class FROM ai_cloud_meta.column_class WHERE schema_pattern = 'public'",
        )
        have = {(r[0], r[1]): r[2] for r in rows}
        assert {k: have.get(k) for k in _SHARED_ROLE_CLASSIFIED} == {k: "mask" for k in _SHARED_ROLE_CLASSIFIED}

        gaps = [g for g in _classification_gaps(conn) if g[1] in _SHARED_ROLE_TABLES]
        assert gaps == [], f"分類の漏れ（表名・列名）: {[(g[1], g[2]) for g in gaps]}"
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


# translation-growth card-1: users.message_display の分類が allow で1行あること。
def test_t10_users_message_display_is_classified_allow_on_bootstrapped_db(cluster):
    """流す順: bootstrap（users の message_display を含む）→ pipeline の public 表 → llm_usage_events → ai_cloud の分類。
    専用の DB を作り、終わったら消す。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    name, conn = _new_db(cluster.control, "ai_cloud_t10_msg_display")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_PIPELINE_PUBLIC_SQL))
        c.execute(_read(_LLM_USAGE_SQL))
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn,
            "SELECT class FROM ai_cloud_meta.column_class WHERE schema_pattern = 'public' "
            "AND table_name = 'users' AND column_name = 'message_display'",
        )
        assert [r[0] for r in rows] == ["allow"]

        gaps = [g for g in _classification_gaps(conn) if (g[1], g[2]) == ("users", "message_display")]
        assert gaps == [], f"分類の漏れ: {gaps}"
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


# invoice-create-portfolio 便A: 関税の決まりの2表・請求書の新しい列と tenant.py に足した列・明細の hs_code に分類の漏れが無いことを確かめる。
_DUTY_TABLES = {"tenant_duty_rules", "tenant_duty_rule_components"}
_DUTY_CLASSIFIED = {
    ("invoices", "shipping_snapshot"),
    ("invoices", "shipping_carrier"),
    ("invoices", "shipping_service"),
    ("tenant_duty_rule_components", "amount_currency"),
    ("tenant_duty_rule_components", "base"),
    ("tenant_duty_rule_components", "label"),
    ("tenant_duty_rules", "carrier"),
    ("tenant_duty_rules", "destination_country_code"),
    ("tenant_duty_rules", "label"),
    ("tenant_duty_rules", "note"),
    ("tenant_duty_rules", "source_url"),
}
_DUTY_CHECKED_COLUMNS = {
    ("invoices", c) for c in (
        "ship_to_snapshot", "bill_to_snapshot", "issue_mode", "duty_amount", "duty_policy_snapshot",
        "fx_rate_snapshot", "paypal_order_id", "paypal_approval_url", "payment_fee",
        "paypal_invoicer_view_url", "paypal_copy_pdf", "paypal_copy_pdf_at",
        "payment_method_id", "tax_rate_percent",
        "shipping_carrier", "shipping_service", "shipping_snapshot",
    )
} | {("quote_items", "hs_code"), ("invoice_items", "hs_code")}  # fmt: skip


def test_t10_duty_and_invoice_columns_are_classified_on_bootstrapped_db(cluster):
    """invoice-create-portfolio 便A: 新しい会社の作り方（tenant.py）で作ったテナントに 11 列の column_class の行があり、
    関税の2表と、請求書・明細に足した列に分類の漏れが無い。

    数・日付・真偽の型の列は型で通る。
    専用の DB を作り、終わったら消す。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    assert len(_DUTY_CLASSIFIED) == 11
    assert len(_DUTY_CHECKED_COLUMNS) == 19
    name, conn = _new_db(cluster.control, "ai_cloud_t10_duty")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn, "SELECT table_name, column_name FROM ai_cloud_meta.column_class WHERE schema_pattern = 'tenant_*'"
        )
        have = {(r[0], r[1]) for r in rows}
        missing = _DUTY_CLASSIFIED - have
        assert missing == set(), f"column_class に行が無い: {sorted(missing)}"

        gaps = [
            g for g in _classification_gaps(conn)
            if g[1] in _DUTY_TABLES or (g[1], g[2]) in _DUTY_CHECKED_COLUMNS
        ]  # fmt: skip
        assert gaps == [], f"分類の漏れ（表名・列名）: {[(g[1], g[2]) for g in gaps]}"
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def test_t10_calendar_color_key_is_classified_on_bootstrapped_db(cluster):
    """ADR-1081 便1: 各社の calendar_events.color_key が allow（理由つき）で分類されている。
    本番の migration 順に近い DB（bootstrap）で、color_key の列が実在し、分類の漏れも無い。
    専用の DB を作り、終わったら消す。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    name, conn = _new_db(cluster.control, "ai_cloud_t10_color")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn,
            "SELECT class, reason FROM ai_cloud_meta.column_class"
            " WHERE schema_pattern = 'tenant_*' AND table_name = 'calendar_events' AND column_name = 'color_key'",
        )
        assert len(rows) == 1, "calendar_events.color_key の分類の行が無い"
        assert rows[0][0] == "allow" and rows[0][1].strip()
        have = _rows(
            conn,
            "SELECT 1 FROM information_schema.columns"
            " WHERE table_schema LIKE 'tenant\\_%' AND table_name = 'calendar_events' AND column_name = 'color_key'",
        )
        assert have, "bootstrap した DB の calendar_events に color_key が無い"
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def test_t10_calendar_categories_are_classified_on_bootstrapped_db(cluster):
    """schedule-settings 便2a: 各社の calendar_categories の 4 欄（key・name は mask、color_key・default_share は
    allow・理由つき）が分類され、分類の漏れが無い。bootstrap した DB に表が実在することも確かめる。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    name, conn = _new_db(cluster.control, "ai_cloud_t10_calcat")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn,
            "SELECT column_name, class, reason FROM ai_cloud_meta.column_class"
            " WHERE schema_pattern = 'tenant_*' AND table_name = 'calendar_categories' ORDER BY column_name",
        )
        got = {r[0]: (r[1], r[2]) for r in rows}
        assert set(got) == {"color_key", "default_share", "key", "name"}
        assert got["key"][0] == "mask" and got["name"][0] == "mask"
        assert got["color_key"][0] == "allow" and got["color_key"][1].strip()
        assert got["default_share"][0] == "allow" and got["default_share"][1].strip()
        have = _rows(
            conn,
            "SELECT 1 FROM information_schema.tables"
            " WHERE table_schema LIKE 'tenant\\_%' AND table_name = 'calendar_categories'",
        )
        assert have, "bootstrap した DB に calendar_categories が無い"
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def test_t10_calendar_owner_settings_is_classified_on_bootstrapped_db(cluster):
    """schedule-settings 便3a: 各社の calendar_owner_settings は color_key だけが allow（理由つき）で分類され、
    外した古い列（color・is_visible・share_mode）の分類は残らず、表の実際の列が分類されている。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    name, conn = _new_db(cluster.control, "ai_cloud_t10_owner")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn,
            "SELECT column_name, class, reason FROM ai_cloud_meta.column_class"
            " WHERE schema_pattern = 'tenant_*' AND table_name = 'calendar_owner_settings' ORDER BY column_name",
        )
        assert [r[0] for r in rows] == [
            "auto_meet",
            "color_key",
            "default_view",
            "event_minutes",
            "open_owners",
            "open_team_id",
            "week_start",
        ]
        assert all(r[1] == "allow" and r[2].strip() for r in rows)
        columns = _rows(
            conn,
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_schema LIKE 'tenant\\_%' AND table_name = 'calendar_owner_settings'",
        )
        assert {r[0] for r in columns} == {
            "staff_id",
            "color_key",
            "updated_at",
            "auto_meet",
            "default_view",
            "event_minutes",
            "open_owners",
            "open_team_id",
            "week_start",
        }
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def test_t10_ops_incidents_alertname_severity_are_allowed(cluster):
    """段階4 便3（PO 決定 D3）: ops_incidents の alertname・severity が allow（理由つき）で、
    伏せた窓にそのまま見える。labels・annotations などほかの列は伏せたまま。
    専用の DB を作り、終わったら消す。"""
    name, conn = _new_db(cluster.control, "ai_cloud_t10_ops")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        c.execute(_read("20261016_100000_create_ops_incident_tables.sql"))
        c.execute(_read(_CREATE_SQL))
        rows = _rows(
            conn,
            "SELECT column_name, class, reason FROM ai_cloud_meta.column_class"
            " WHERE schema_pattern = 'public' AND table_name = 'ops_incidents'"
            " AND column_name IN ('alertname', 'severity') ORDER BY column_name",
        )
        assert [r[0] for r in rows] == ["alertname", "severity"], "alertname・severity は各 1 行のはず"
        for r in rows:
            assert r[1] == "allow" and r[2].strip(), f"{r[0]} が allow（理由つき）でない: {r}"
        modes = dict(
            _rows(
                conn,
                "SELECT column_name, mode FROM ai_cloud_meta.build_columns WHERE view_name = 'public__ops_incidents'",
            )
        )
        for col in ("alertname", "severity"):
            assert modes.get(col) == "pass", f"{col} が pass でない: {modes.get(col)}"
        for col in ("labels", "annotations", "fingerprint", "root_cause", "review_note"):
            assert modes.get(col) is not None and modes[col] != "pass", f"{col} が伏せたままでない: {modes.get(col)}"
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


# compensation-page card-1: 報酬の置き場所の新しい表と、今ある表に足した列。
_COMPENSATION_TABLES = (
    "tenant_commission_setting_versions",
    "tenant_supplier_tax_settings",
    "commission_payouts",
    "commission_payout_lines",
    "order_refunds",
    "order_return_shipments",
    "order_return_shipment_items",
)
_COMPENSATION_ADDED_COLUMNS = {
    ("leads", "acquired_by_user_id"),
    ("orders", "cancelled_at"),
    ("orders", "trouble_resolved_at"),
    ("order_commissions", "assigned_by"),
    ("order_commissions", "assigned_at"),
    ("tenant_settings", "receives_tax_refund"),
}
_COMPENSATION_ALLOWED = {
    ("commission_payout_lines", "role"),
    ("commission_payout_lines", "basis"),
    ("order_refunds", "reason_code"),
    ("order_return_shipments", "carrier"),
}
_COMPENSATION_MASKED = {
    ("tenant_commission_setting_versions", "rates"),
    ("order_refunds", "reason_note"),
    ("order_refunds", "amount_jpy"),
    ("order_return_shipments", "tracking_number"),
    ("order_return_shipments", "label_file_id"),
    ("order_return_shipments", "customs_invoice_file_id"),
    ("order_return_shipments", "return_fee_jpy"),
    ("commission_payouts", "total_amount"),
    ("commission_payout_lines", "basis_amount"),
    ("commission_payout_lines", "rate"),
    ("commission_payout_lines", "fixed_amount"),
    ("commission_payout_lines", "amount"),
}


def test_t10_compensation_columns_are_classified_on_bootstrapped_db(cluster):
    """新しい表と足した列に分類の漏れが無く、allow はそのまま・金額と文字は伏せてビューに出る。"""
    from sqlalchemy.ext.asyncio import create_async_engine

    name, conn = _new_db(cluster.control, "ai_cloud_t10_comp")
    try:
        c = conn.cursor()
        with role_catalog_lock():
            c.execute(_read(_AI_READER_SQL))
            c.execute(_read(_ROLE_SQL))
        c.execute(_read(_META_SQL))
        url = _psycopg_url(ADMIN_PG_URL, name).replace("postgresql://", "postgresql+asyncpg://", 1)
        from tests.rls_bootstrap import bootstrap_tenant_schema

        async def build():
            eng = create_async_engine(url)
            try:
                await bootstrap_tenant_schema(eng, 1)
            finally:
                await eng.dispose()

        asyncio.run(build())
        c.execute(_read("070_add_spreadsheet_phase.sql"))
        c.execute(_read("20270102_100000_add_compensation_tables.sql"))
        c.execute(_read(_CREATE_SQL))
        gaps = [
            g for g in _classification_gaps(conn)
            if g[1] in _COMPENSATION_TABLES or (g[1], g[2]) in _COMPENSATION_ADDED_COLUMNS
        ]
        assert gaps == []
        modes = {
            (r[0].split("__", 1)[1], r[1]): r[2]
            for r in _rows(
                conn,
                "SELECT view_name, column_name, mode FROM ai_cloud_meta.build_columns WHERE view_name LIKE 'tenant_001__%%'",
                params=(),
            )
        }
        assert {k for k in _COMPENSATION_ALLOWED if modes.get(k) != "pass"} == set()
        assert {k for k in _COMPENSATION_MASKED if modes.get(k) != "mask"} == set()
    finally:
        conn.close()
        cur = cluster.control.cursor()
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def test_t10_detects_added_columns(pg):
    """T10 の足した場合の試し: 分類の無い text 列・理由なしの allow・phone_number bigint を足すと落ちる。
    deny に当たる text 列（x_token_encrypted）を分類なしで足しても落ちない。"""
    c = pg.cursor()
    c.execute("SET ROLE aic_owner")
    try:
        base = len(_classification_gaps(pg))
        c.execute("ALTER TABLE public.suppliers ADD COLUMN memo2 text")
        assert len(_classification_gaps(pg)) == base + 1
        c.execute("ALTER TABLE public.suppliers ADD COLUMN phone_number bigint")
        gaps = _classification_gaps(pg)
        assert any(g[2] == "phone_number" and g[3] == "int8" for g in gaps)
        assert len(gaps) == base + 2
        c.execute("ALTER TABLE public.suppliers ADD COLUMN x_token_encrypted text")
        assert len(_classification_gaps(pg)) == base + 2
    finally:
        c.execute("RESET ROLE")


def test_allow_without_reason_is_rejected_by_table(pg):
    """分類表自身も、理由なしの allow を入れさせない（CHECK）。"""
    import psycopg2

    c = pg.cursor()
    with pytest.raises(psycopg2.errors.CheckViolation):
        c.execute(
            "INSERT INTO ai_cloud_meta.column_class (schema_pattern, table_name, column_name, class, reason)"
            " VALUES ('public', 'zz_demo', 'zz_col', 'allow', '')"
        )
