"""翻訳の用語カードの2表の DB の試験（translation-growth PR3。card-3 §3-6、design.md §2-2・§4）。

PG（CI の使い捨て DB。pg fixture。見え方はアプリの役割 salesanchor_app で確かめる）。表は本物の migration を流して作る。
テストデータはすべて架空。使い捨ての DB は試験の後に fixture が DB ごと消す。
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import psycopg2
import pytest
from sqlalchemy.engine import make_url

from tests.test_tcg_work_matching_integration import MIGRATIONS
from tests.test_tcg_work_matching_integration import pg as pg  # noqa: F401  fixture

needs_ci_pg = pytest.mark.skipif(
    os.getenv("GITHUB_ACTIONS") != "true" or not os.getenv("RLS_TEST_DATABASE_URL"),
    reason="Disposable CI PostgreSQL service and app role required",
)

NEW_MIGRATION = "20270101_200000_create_translation_term_tables.sql"
REVOKE_MIGRATION = "20270101_210000_revoke_translation_term_cards_app_delete.sql"
CONDITION_DEFINITIONS_MIGRATION = "20260921_090000_create_condition_definitions.sql"
RLS_CHECK_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_public_tenant_rls.py"

CARDS = "translation_term_cards"
WORDS = "translation_term_words"
CARDS_COLUMNS = {
    "id", "tenant_id", "owner_key", "kind", "status", "condition_definition_id", "product_id", "note",
    "share_status", "created_by", "decided_by", "created_at", "updated_at", "decided_at",
}  # fmt: skip
WORDS_COLUMNS = {
    "id", "card_id", "card_status", "tenant_id", "owner_key", "lang", "role", "word", "word_norm", "created_at",
}  # fmt: skip
DECIDED_AT = "2027-01-01T00:00:00Z"

FK_VIOLATION = "23503"
UNIQUE_VIOLATION = "23505"
CHECK_VIOLATION = "23514"
DENIED = "42501"


def _app_conn(conn):
    """アプリの役割 salesanchor_app で同じ使い捨て DB へつなぐ。"""
    app_url = make_url(os.environ["RLS_TEST_DATABASE_URL"]).set(database=conn.info.dbname)
    return psycopg2.connect(
        dbname=app_url.database, host=app_url.host, port=app_url.port,
        user=app_url.username, password=app_url.password,
    )  # fmt: skip


def _setup(conn):
    """管理者の接続で、新しい migration を 2 回ずつ流し（冪等）、会社 999・998 と利用者を各社 1 人ずつ用意する。

    本番と同じく、public に作る表へ4つの許可が salesanchor_app に自動で付く状態で表を作る（使い捨て DB の中だけ）。
    """
    cur = conn.cursor()
    cur.execute("SELECT to_regclass('public.condition_definitions') IS NULL")
    if cur.fetchone()[0]:
        cur.execute((MIGRATIONS / CONDITION_DEFINITIONS_MIGRATION).read_text())
    cur.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO salesanchor_app"
    )
    for name in (NEW_MIGRATION, REVOKE_MIGRATION):
        sql_text = (MIGRATIONS / name).read_text()
        cur.execute(sql_text)
        cur.execute(sql_text)
    cur.execute(
        "INSERT INTO public.tenants (id, tenant_code, tenant_name, company_name) "
        "VALUES (998, 'tenant_998', 'Test Tenant B', 'Test Tenant B') ON CONFLICT (id) DO NOTHING"
    )
    cur.execute(
        "INSERT INTO public.users (id, tenant_id, username, email, full_name, role) "
        "VALUES (998, 998, 'testuser998', 'test998@example.com', 'Test User B', 'admin') ON CONFLICT (id) DO NOTHING"
    )
    return cur


def _card(cur, tenant, *, status="candidate", kind="name", share="none", decided_at="auto",
          condition=None, product=None, note=None, user=None):  # fmt: skip
    if decided_at == "auto":
        decided_at = None if status == "candidate" else DECIDED_AT
    cur.execute(
        "INSERT INTO public.translation_term_cards (tenant_id, kind, status, share_status, decided_at, "
        "condition_definition_id, product_id, note, created_by, decided_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (tenant, kind, status, share, decided_at, condition, product, note, user, user),
    )
    return cur.fetchone()[0]


def _word(cur, card, tenant, norm, *, status="candidate", lang="ja", role="alias", word=None, owner="auto"):
    if owner == "auto":
        owner = tenant or 0
    cur.execute(
        "INSERT INTO public.translation_term_words "
        "(card_id, card_status, tenant_id, owner_key, lang, role, word, word_norm) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (card, status, tenant, owner, lang, role, norm if word is None else word, norm),
    )
    return cur.fetchone()[0]


def _seed(cur):
    """管理者（RLS を通らない）で、会社 999・998・全社共通に、案のカードと語を 1 つずつ入れる。"""
    cards, words = {}, {}
    for tenant in (999, 998, None):
        cards[tenant] = _card(cur, tenant)
        words[tenant] = _word(cur, cards[tenant], tenant, f"fake word {tenant or 0}")
    return cards, words


def _ctx(acur, *, tenant=None, operator=False):
    if tenant is not None:
        acur.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant),))
    if operator:
        acur.execute("SELECT set_config('app.is_operator', 'true', true)")


def _fails(conn, code, action):
    """action が pgcode=code で断られることを確かめ、取引を巻き戻す（autocommit の接続では何もしない）。"""
    with pytest.raises(psycopg2.Error) as exc_info:
        action()
    assert exc_info.value.pgcode == code, str(exc_info.value)
    conn.rollback()


def _ids(cur, table):
    cur.execute(f"SELECT id FROM public.{table}")
    return {r[0] for r in cur.fetchall()}


def _rowcount(cur, sql, params):
    cur.execute(sql, params)
    return cur.rowcount


UPDATE_CARD_NOTE = "UPDATE public.translation_term_cards SET note = 'x' WHERE id = %s"
UPDATE_WORD = "UPDATE public.translation_term_words SET word = 'x' WHERE id = %s"
APPROVE_CARD = "UPDATE public.translation_term_cards SET status = 'approved', decided_at = now() WHERE id = %s"


def _shape(cur):
    """列・決まり・索引・方針の数。"""
    shape = []
    for query in (
        "SELECT count(*) FROM information_schema.columns WHERE table_schema = 'public' AND table_name = ANY(%s)",
        "SELECT count(*) FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid WHERE t.relname = ANY(%s)",
        "SELECT count(*) FROM pg_indexes WHERE schemaname = 'public' AND tablename = ANY(%s)",
        "SELECT count(*) FROM pg_policies WHERE schemaname = 'public' AND tablename = ANY(%s)",
    ):
        cur.execute(query, ([CARDS, WORDS],))
        shape.append(cur.fetchone()[0])
    return shape


@needs_ci_pg
def test_migration_is_repeatable(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    before = _shape(cur)
    cur.execute((MIGRATIONS / NEW_MIGRATION).read_text())
    assert _shape(cur) == before
    assert before[0] == len(CARDS_COLUMNS) + len(WORDS_COLUMNS)
    assert before[3] == 7  # カード 3（読む・足す・直す）+ 語 4
    for table, columns in ((CARDS, CARDS_COLUMNS), (WORDS, WORDS_COLUMNS)):
        cur.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = %s",
            (table,),
        )
        assert {r[0] for r in cur.fetchall()} == columns


@needs_ci_pg
def test_visibility_by_tenant_and_operator(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    cards, words = _seed(cur)
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        acur.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        assert acur.fetchone() == (False, False)
        app_conn.rollback()

        for own, other in ((999, 998), (998, 999)):
            _ctx(acur, tenant=own)
            assert _ids(acur, CARDS) == {cards[own], cards[None]}
            assert _ids(acur, WORDS) == {words[own], words[None]}
            for target, expected in ((own, 1), (other, 0), (None, 0)):
                assert _rowcount(acur, UPDATE_CARD_NOTE, (cards[target],)) == expected
                assert _rowcount(acur, UPDATE_WORD, (words[target],)) == expected
                delete_word = "DELETE FROM public.translation_term_words WHERE id = %s"
                assert _rowcount(acur, delete_word, (words[target],)) == expected
            app_conn.rollback()

        for target in (998, None):
            _ctx(acur, tenant=999)
            _fails(app_conn, DENIED, lambda: _card(acur, target))
            _ctx(acur, tenant=999)
            _fails(app_conn, DENIED, lambda: _word(acur, cards[target], target, "new word"))

        _ctx(acur, tenant=999)
        own_card = _card(acur, 999)
        _word(acur, own_card, 999, "own word")
        app_conn.rollback()

        _ctx(acur, tenant=999)
        _fails(app_conn, DENIED,
               lambda: acur.execute("DELETE FROM public.translation_term_cards WHERE id = %s", (cards[999],)))  # fmt: skip

        _ctx(acur, operator=True)
        new_global = _card(acur, None)
        _word(acur, new_global, None, "operator word")
        assert _rowcount(acur, UPDATE_CARD_NOTE, (cards[None],)) == 1
        assert _rowcount(acur, UPDATE_WORD, (words[None],)) == 1
        assert _rowcount(acur, UPDATE_CARD_NOTE, (cards[999],)) == 0
        assert _rowcount(acur, UPDATE_WORD, (words[999],)) == 0
        delete_word = "DELETE FROM public.translation_term_words WHERE id = %s"
        assert _rowcount(acur, delete_word, (words[999],)) == 0
        assert _rowcount(acur, delete_word, (words[None],)) == 1
        app_conn.rollback()

        _ctx(acur, operator=True)
        _fails(app_conn, DENIED, lambda: _card(acur, 999))
        _ctx(acur, operator=True)
        _fails(app_conn, DENIED, lambda: _word(acur, cards[999], 999, "new word"))
    finally:
        app_conn.close()


@needs_ci_pg
def test_no_context_sees_nothing(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    cards, _words = _seed(cur)
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        assert _ids(acur, CARDS) == set()
        assert _ids(acur, WORDS) == set()
        app_conn.rollback()
        for target in (999, None):
            _fails(app_conn, DENIED, lambda: _card(acur, target))
            _fails(app_conn, DENIED, lambda: _word(acur, cards[target], target, "new word"))
    finally:
        app_conn.close()


@needs_ci_pg
def test_words_cannot_fake_status_or_owner(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    cards, _words = _seed(cur)
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        _ctx(acur, tenant=999)
        _fails(app_conn, FK_VIOLATION, lambda: _word(acur, cards[999], 999, "fake approved", status="approved"))
        _ctx(acur, tenant=999)
        _fails(app_conn, DENIED, lambda: _word(acur, cards[999], None, "as global"))
        _ctx(acur, operator=True)
        _fails(app_conn, DENIED, lambda: _word(acur, cards[999], 999, "operator word"))
        _ctx(acur, tenant=999)
        _fails(app_conn, CHECK_VIOLATION, lambda: _word(acur, cards[999], 999, "fake owner", owner=0))
        _ctx(acur, tenant=999)
        _fails(app_conn, FK_VIOLATION, lambda: _word(acur, cards[None], 999, "onto global"))
    finally:
        app_conn.close()
    # 管理者の接続（RLS を通らない）でも、会社のカードに全社共通の語は付かない
    _fails(conn, FK_VIOLATION, lambda: _word(cur, cards[999], None, "as global"))


@needs_ci_pg
def test_card_status_follows_to_words(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    cards, words = _seed(cur)
    query = "SELECT card_status FROM public.translation_term_words WHERE id = %s"
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        _ctx(acur, tenant=999)
        assert _rowcount(acur, APPROVE_CARD, (cards[999],)) == 1
        acur.execute(query, (words[999],))
        assert acur.fetchone()[0] == "approved"
        acur.execute("UPDATE public.translation_term_cards SET status = 'removed' WHERE id = %s", (cards[999],))
        acur.execute(query, (words[999],))
        assert acur.fetchone()[0] == "removed"
        app_conn.commit()
    finally:
        app_conn.close()
    cur.execute(APPROVE_CARD, (cards[998],))
    cur.execute(query, (words[998],))
    assert cur.fetchone()[0] == "approved"


@needs_ci_pg
def test_approved_word_is_unique_per_owner(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)

    def add(tenant, status):
        card = _card(cur, tenant, status=status)
        _word(cur, card, tenant, "same word", status=status)
        return card

    add(999, "approved")
    _fails(conn, UNIQUE_VIOLATION, lambda: add(999, "approved"))
    # 案と断った物は重なってよい。会社と全社共通、会社どうしも重なってよい
    second = add(999, "candidate")
    add(999, "candidate")
    add(999, "rejected")
    add(None, "approved")
    add(998, "approved")
    # 案を認める時の写し（ON UPDATE CASCADE）でも断られる
    _fails(conn, UNIQUE_VIOLATION, lambda: cur.execute(APPROVE_CARD, (second,)))


@needs_ci_pg
def test_one_card_word_rules(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)

    card = _card(cur, 999)
    _word(cur, card, 999, "fake word", lang="ja", role="alias")
    _fails(conn, UNIQUE_VIOLATION, lambda: _word(cur, card, 999, "fake word", lang="en"))

    for first, second in (("ja", "ja"), ("en", "en"), ("both", "ja"), ("both", "en"), ("ja", "both")):
        card = _card(cur, 999)
        _word(cur, card, 999, "official one", lang=first, role="official")
        _word(cur, card, 999, "alias one", lang=first, role="alias")
        _fails(conn, UNIQUE_VIOLATION, lambda: _word(cur, card, 999, "official two", lang=second, role="official"))

    card = _card(cur, 999)
    _word(cur, card, 999, "official ja", lang="ja", role="official")
    _word(cur, card, 999, "official en", lang="en", role="official")


@needs_ci_pg
def test_removing_a_proposed_card(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    card = _card(cur, 999, status="approved", share="requested")
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        _ctx(acur, tenant=999)
        _fails(app_conn, CHECK_VIOLATION, lambda: acur.execute(
            "UPDATE public.translation_term_cards SET status = 'removed' WHERE id = %s", (card,)))  # fmt: skip
        _ctx(acur, tenant=999)
        acur.execute(
            "UPDATE public.translation_term_cards SET status = 'removed', share_status = 'none' WHERE id = %s", (card,)
        )
        assert acur.rowcount == 1
        app_conn.commit()
    finally:
        app_conn.close()


@needs_ci_pg
def test_replacing_an_approved_card(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    old = _card(cur, 999, status="approved")
    _word(cur, old, 999, "same word", status="approved")
    new = _card(cur, 999)
    _word(cur, new, 999, "same word")
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        _ctx(acur, tenant=999)
        _fails(app_conn, UNIQUE_VIOLATION, lambda: acur.execute(APPROVE_CARD, (new,)))
        _ctx(acur, tenant=999)
        acur.execute("UPDATE public.translation_term_cards SET status = 'removed' WHERE id = %s", (old,))
        assert _rowcount(acur, APPROVE_CARD, (new,)) == 1
        app_conn.commit()
    finally:
        app_conn.close()


@needs_ci_pg
def test_operator_decides_a_proposal_and_keeps_seeing_it(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    proposals = {}
    for decision in ("approved", "rejected"):
        card = _card(cur, 999, status="approved", share="requested")
        proposals[decision] = (card, _word(cur, card, 999, f"proposal {decision}", status="approved"))
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        for decision, (card, word) in proposals.items():
            _ctx(acur, operator=True)
            acur.execute(
                "UPDATE public.translation_term_cards SET share_status = %s, decided_at = now() WHERE id = %s",
                (decision, card),
            )
            assert acur.rowcount == 1
            app_conn.commit()
            _ctx(acur, operator=True)
            assert card in _ids(acur, CARDS)
            assert word in _ids(acur, WORDS)
            app_conn.rollback()
    finally:
        app_conn.close()


@needs_ci_pg
def test_operator_sees_only_proposed_tenant_rows(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    cards, words = _seed(cur)
    proposed = _card(cur, 999, status="approved", share="requested")
    proposed_word = _word(cur, proposed, 999, "proposed word", status="approved")
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        _ctx(acur, operator=True)
        assert _ids(acur, CARDS) == {cards[None], proposed}
        assert _ids(acur, WORDS) == {words[None], proposed_word}
    finally:
        app_conn.close()


@needs_ci_pg
def test_checks(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    cur.execute("INSERT INTO public.products (name) VALUES ('fake product') RETURNING id")
    product = cur.fetchone()[0]
    cur.execute("INSERT INTO public.condition_definitions (code, name) VALUES ('FAKE1', 'fake state') RETURNING id")
    condition = cur.fetchone()[0]

    bad_cards = {
        "kind": {"kind": "other"},
        "status": {"status": "other"},
        "share_status": {"status": "approved", "share": "other"},
        "both targets on state": {"kind": "state", "condition": condition, "product": product},
        "both targets on name": {"kind": "name", "condition": condition, "product": product},
        "condition on name": {"kind": "name", "condition": condition},
        "product on state": {"kind": "state", "product": product},
        "note 201": {"note": "a" * 201},
        "candidate with decided_at": {"decided_at": DECIDED_AT},
        "approved without decided_at": {"status": "approved", "decided_at": None},
        "share on candidate": {"share": "requested"},
    }
    for label, options in bad_cards.items():
        with pytest.raises(psycopg2.Error) as exc_info:
            _card(cur, 999, **options)
        assert exc_info.value.pgcode == CHECK_VIOLATION, label
    _fails(conn, CHECK_VIOLATION, lambda: _card(cur, None, status="approved", share="requested"))

    _card(cur, 999, kind="state", condition=condition)
    _card(cur, 999, kind="name", product=product, note="a" * 200)
    card = _card(cur, 999)

    bad_words = {
        "lang": {"norm": "ab", "lang": "fr"},
        "role": {"norm": "ab", "role": "other"},
        "word 101": {"norm": "ab", "word": "a" * 101},
        "word spaces": {"norm": "ab", "word": "   "},
        "word fullwidth spaces": {"norm": "ab", "word": "\u3000\u3000"},
        "norm one letter": {"norm": "a"},
        "norm one kana": {"norm": "あ"},
        "norm digits": {"norm": "12"},
        "norm symbols": {"norm": "--"},
        "norm digits and symbols": {"norm": "1-2"},
    }
    for label, options in bad_words.items():
        with pytest.raises(psycopg2.Error) as exc_info:
            _word(cur, card, 999, **options)
        assert exc_info.value.pgcode == CHECK_VIOLATION, label
    _fails(conn, CHECK_VIOLATION, lambda: _word(cur, card, 999, "ab", status="other"))

    _word(cur, card, 999, "新品", word="a" * 100)


@needs_ci_pg
def test_deleting_tenant_and_user(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    cur.execute(
        "INSERT INTO public.users (id, tenant_id, username, email, full_name, role) "
        "VALUES (997, 999, 'testuser997', 'test997@example.com', 'Test User C', 'admin')"
    )
    cards, words = {}, {}
    for tenant in (999, 998, None):
        cards[tenant] = _card(cur, tenant, status="approved", user=997)
        words[tenant] = _word(cur, cards[tenant], tenant, f"fake word {tenant or 0}", status="approved")

    cur.execute("DELETE FROM public.tenants WHERE id = 998")
    assert _ids(cur, CARDS) == {cards[999], cards[None]}
    assert _ids(cur, WORDS) == {words[999], words[None]}

    cur.execute("DELETE FROM public.users WHERE id = 997")
    cur.execute("SELECT created_by, decided_by, status, tenant_id FROM public.translation_term_cards ORDER BY tenant_id")
    assert cur.fetchall() == [(None, None, "approved", 999), (None, None, "approved", None)]


@needs_ci_pg
def test_tables_are_covered_by_rls_check(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    spec = importlib.util.spec_from_file_location("check_public_tenant_rls", RLS_CHECK_SCRIPT)
    assert spec is not None and spec.loader is not None
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)

    found = check.find_tables_without_rls(conn)
    assert CARDS not in found and WORDS not in found
    # この試験の DB にある他の表は、ここでは許す（見るのは用語の2表だけ）
    allowlist = {name: "この試験では見ない" for name in found}
    assert check.run(conn, allowlist, report_only=False) == 0
    for table in (CARDS, WORDS):
        cur.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
        assert table in check.find_tables_without_rls(conn)
        assert check.run(conn, allowlist, report_only=False) == 1
        cur.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        assert check.run(conn, allowlist, report_only=False) == 0


@needs_ci_pg
def test_app_role_cannot_delete_cards_even_with_default_privileges(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    # 前提の確認: 何もしなければ4つ付く（この接続の役割が public に作る表の、既定の権限の登録を読む）
    cur.execute(
        "SELECT acl.privilege_type FROM pg_default_acl d"
        " JOIN pg_namespace n ON n.oid = d.defaclnamespace"
        " CROSS JOIN LATERAL aclexplode(d.defaclacl) acl"
        " JOIN pg_roles grantee ON grantee.oid = acl.grantee"
        " JOIN pg_roles owner ON owner.oid = d.defaclrole"
        " WHERE n.nspname = 'public' AND d.defaclobjtype = 'r'"
        " AND grantee.rolname = 'salesanchor_app' AND owner.rolname = current_user"
    )
    defaults = cur.fetchall()
    assert sorted(row[0] for row in defaults) == ["DELETE", "INSERT", "SELECT", "UPDATE"], defaults

    def check_privileges():
        for table, delete_allowed in ((CARDS, False), (WORDS, True)):
            for name, expected in (("SELECT", True), ("INSERT", True), ("UPDATE", True), ("DELETE", delete_allowed)):
                cur.execute("SELECT has_table_privilege('salesanchor_app', %s, %s)", (f"public.{table}", name))
                assert cur.fetchone() == (expected,), (table, name)

    check_privileges()
    cards, _words = _seed(cur)
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        _ctx(acur, tenant=999)
        _fails(app_conn, DENIED,
               lambda: acur.execute("DELETE FROM public.translation_term_cards WHERE id = %s", (cards[999],)))  # fmt: skip
    finally:
        app_conn.close()

    cur.execute((MIGRATIONS / NEW_MIGRATION).read_text())
    check_privileges()
