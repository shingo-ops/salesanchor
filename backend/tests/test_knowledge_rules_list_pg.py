"""正規化ルールの口の実 PostgreSQL の試験。

CI の使い捨て DB（pg fixture）。書き込みはアプリの役割 salesanchor_app。手元では skip と出てよい（needs_ci_pg）。
テストデータはすべて架空。
設計: docs/handoff/knowledge-rules-list-fix/design.md
"""
# ruff: noqa: F811
from __future__ import annotations

import asyncio

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.database import get_db
from app.services.knowledge_rule_categories import KNOWLEDGE_RULE_CATEGORIES
from tests.test_super_admin_viewers import _make_user
from tests.test_tcg_work_matching_integration import MIGRATIONS
from tests.test_tcg_work_matching_integration import pg as pg  # noqa: F401  fixture
from tests.test_viewer_contract_public_tables_pg import _app_conn_and_url, needs_ci_pg
from tests.test_viewer_contract_public_tables_pg import _setup as _base_setup

BASE = "/api/v1/super-admin/knowledge"
CODE = "knowledge_normalized_to_required"
REQUIRED = [c for c, required in KNOWLEDGE_RULE_CATEGORIES.items() if required] + ["unknown_category"]
NOT_REQUIRED = [c for c, required in KNOWLEDGE_RULE_CATEGORIES.items() if not required]
CSV_HEADER = "category,pattern_type,pattern,normalized_to\n"
ALIASES = "/api/v1/super-admin/aliases"
SIMPLE = "/api/v1/super-admin/knowledge-rules"
PATTERN_CODE = "knowledge_pattern_required"
ALIAS_CODE = "supplier_alias_text_required"
BLANKS = ["   ", "\u3000", "\n"]


def _prepare_world(pg_fixture):
    """表は本番の定義を流し、アプリの役割で読み書きできるようにする。"""
    conn, _, async_url = pg_fixture
    cur = _base_setup(conn, async_url)
    cur.execute((MIGRATIONS / "058_create_knowledge_rules.sql").read_text(encoding="utf-8"))
    cur.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON public.knowledge_rules TO salesanchor_app")
    cur.execute("GRANT USAGE, SELECT ON SEQUENCE public.knowledge_rules_id_seq TO salesanchor_app")
    app_conn, url = _app_conn_and_url(conn)
    app_conn.close()
    return cur, url


def _call(async_url, method, path, **kwargs):
    async def _go():
        from app.auth.dependencies import get_current_tenant, get_current_user
        from app.main import app

        engine = create_async_engine(async_url, echo=False)

        async def _db():
            async with AsyncSession(engine, expire_on_commit=False) as session:
                yield session

        app.dependency_overrides[get_db] = _db
        app.dependency_overrides[get_current_user] = lambda: _make_user(is_super_admin=True)
        app.dependency_overrides[get_current_tenant] = lambda: 999
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
                return await http.request(method, path, **kwargs)
        finally:
            app.dependency_overrides.clear()
            await engine.dispose()

    return asyncio.run(_go())


def _insert(cur, category, normalized_to, pattern="fake word"):
    cur.execute(
        "INSERT INTO public.knowledge_rules (category, pattern_type, pattern, normalized_to) "
        "VALUES (%s, 'substring', %s, %s) RETURNING id",
        (category, pattern, normalized_to),
    )
    return cur.fetchone()[0]


def _rows(cur):
    cur.execute(
        "SELECT id, category, pattern, normalized_to, priority, is_active FROM public.knowledge_rules ORDER BY id"
    )
    return cur.fetchall()


def _value(cur, rule_id):
    cur.execute("SELECT normalized_to FROM public.knowledge_rules WHERE id = %s", (rule_id,))
    return cur.fetchone()[0]


def _body(category, **extra):
    return {"category": category, "pattern_type": "substring", "pattern": f"fake {category}", **extra}


def _import(url, csv_text):
    return _call(
        url,
        "POST",
        f"{BASE}/import?dry_run=false",
        files={"file": ("rules.csv", csv_text.encode("utf-8"), "text/csv")},
    )


@needs_ci_pg
def test_k1_list_returns_rows_with_null(pg):
    cur, url = _prepare_world(pg)
    ids = [_insert(cur, "message_exclude", None), _insert(cur, "normalize", "fake to")]
    resp = _call(url, "GET", f"{BASE}?per_page=500")
    assert resp.status_code == 200, resp.text
    assert {r["id"]: r["normalized_to"] for r in resp.json()} == {ids[0]: None, ids[1]: "fake to"}


@needs_ci_pg
def test_k2_not_required_categories_save_empty_as_null(pg):
    cur, url = _prepare_world(pg)
    for category in NOT_REQUIRED:
        for value in (None, "", "  "):
            resp = _call(url, "POST", BASE, json=_body(category, normalized_to=value))
            assert resp.status_code == 201, resp.text
            assert resp.json()["normalized_to"] is None
            assert _value(cur, resp.json()["id"]) is None
        rule_id = _insert(cur, category, "fake to")
        resp = _call(url, "PATCH", f"{BASE}/{rule_id}", json={"normalized_to": ""})
        assert resp.status_code == 200, resp.text
        assert _value(cur, rule_id) is None
        resp = _import(url, f"{CSV_HEADER}{category},substring,fake csv {category},\n")
        assert resp.status_code == 200, resp.text
        cur.execute("SELECT normalized_to FROM public.knowledge_rules WHERE pattern = %s", (f"fake csv {category}",))
        assert cur.fetchone()[0] is None


@needs_ci_pg
def test_k2_exported_csv_with_empty_rows_imports(pg):
    cur, url = _prepare_world(pg)
    _insert(cur, "message_exclude", None)
    exported = _call(url, "GET", f"{BASE}/export")
    assert exported.status_code == 200, exported.text
    resp = _import(url, exported.text)
    assert resp.status_code == 200, resp.text
    assert [r[3] for r in _rows(cur)] == [None, None]


@needs_ci_pg
def test_k3_required_categories_reject_empty(pg):
    cur, url = _prepare_world(pg)
    for category in REQUIRED:
        rule_id = _insert(cur, category, "fake to")
        before = _rows(cur)
        for value in (None, "", "  "):
            resp = _call(url, "POST", BASE, json=_body(category, normalized_to=value))
            assert resp.status_code == 400, resp.text
            assert resp.json()["detail"] == CODE
            resp = _call(url, "PATCH", f"{BASE}/{rule_id}", json={"normalized_to": value})
            assert resp.status_code == 400, resp.text
            assert resp.json()["detail"] == CODE
        resp = _import(url, f"{CSV_HEADER}{category},substring,fake csv,\n")
        assert resp.status_code == 400, resp.text
        assert len(resp.json()["detail"]["errors"]) == 1
        assert resp.json()["detail"]["errors"][0].startswith("L2:")
        assert _rows(cur) == before


@needs_ci_pg
def test_k3_update_missing_id_is_404(pg):
    _, url = _prepare_world(pg)
    for body in ({"normalized_to": "fake"}, {"category": "split"}, {"priority": 5}):
        resp = _call(url, "PATCH", f"{BASE}/123456", json=body)
        assert resp.status_code == 404, resp.text
        assert resp.json()["detail"] == "not_found:knowledge_rule"


@needs_ci_pg
def test_k4_empty_row_cannot_become_required_but_other_updates_pass(pg):
    cur, url = _prepare_world(pg)
    rule_id = _insert(cur, "message_exclude", None)
    before = _rows(cur)
    for category in REQUIRED:
        resp = _call(url, "PATCH", f"{BASE}/{rule_id}", json={"category": category})
        assert resp.status_code == 400, resp.text
        assert resp.json()["detail"] == CODE
        assert _rows(cur) == before
    resp = _call(url, "PATCH", f"{BASE}/{rule_id}", json={"priority": 7, "is_active": False})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["priority"], resp.json()["is_active"], resp.json()["normalized_to"]) == (7, False, None)


@needs_ci_pg
def test_k5_empty_pattern_is_rejected(pg):
    cur, url = _prepare_world(pg)
    rule_id = _insert(cur, "normalize", "fake to")
    before = _rows(cur)
    resp = _call(url, "PATCH", f"{BASE}/{rule_id}", json={"pattern": ""})
    assert resp.status_code == 422, resp.text
    assert _rows(cur) == before


def _prepare_aliases(cur):
    """別名の表も本番の定義を流し、仕入元を1件作る。"""
    cur.execute((MIGRATIONS / "057_create_supplier_aliases.sql").read_text(encoding="utf-8"))
    cur.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON public.supplier_aliases TO salesanchor_app")
    cur.execute("GRANT USAGE, SELECT ON SEQUENCE public.supplier_aliases_id_seq TO salesanchor_app")
    cur.execute("INSERT INTO public.suppliers (name, is_active) VALUES ('fake supplier', TRUE) RETURNING id")
    return cur.fetchone()[0]


def _alias_rows(cur):
    cur.execute("SELECT id, supplier_id, alias_text, language FROM public.supplier_aliases ORDER BY id")
    return cur.fetchall()


def _insert_alias(cur, supplier_id, alias_text):
    cur.execute(
        "INSERT INTO public.supplier_aliases (supplier_id, alias_text) VALUES (%s, %s) RETURNING id",
        (supplier_id, alias_text),
    )
    return cur.fetchone()[0]


def _assert_rejected(resp, code):
    assert resp.status_code == 400, resp.text
    assert resp.json()["detail"] == code


@needs_ci_pg
def test_f1_categories_tell_which_are_used(pg):
    _, url = _prepare_world(pg)
    resp = _call(url, "GET", f"{BASE}/categories")
    assert resp.status_code == 200, resp.text
    assert [c["value"] for c in resp.json()] == list(KNOWLEDGE_RULE_CATEGORIES)
    assert [c["value"] for c in resp.json() if c["used_in_analysis"]] == [
        "message_exclude",
        "message_exclude_no_digit",
        "followup_plural_word",
        "block_delimiter",
    ]


@needs_ci_pg
def test_f2_blank_pattern_is_rejected_on_every_rule_path(pg):
    cur, url = _prepare_world(pg)
    rule_id = _insert(cur, "message_exclude", None)
    before = _rows(cur)
    for value in BLANKS:
        _assert_rejected(_call(url, "POST", BASE, json=_body("message_exclude", pattern=value)), PATTERN_CODE)
        _assert_rejected(_call(url, "PATCH", f"{BASE}/{rule_id}", json={"pattern": value}), PATTERN_CODE)
        for category in ("block_delimiter", "status_keyword"):
            _assert_rejected(_call(url, "POST", SIMPLE, json={"category": category, "pattern": value}), PATTERN_CODE)
        assert _rows(cur) == before


@needs_ci_pg
def test_f2_blank_alias_text_is_rejected(pg):
    cur, url = _prepare_world(pg)
    supplier_id = _prepare_aliases(cur)
    alias_id = _insert_alias(cur, supplier_id, "fake alias")
    before = _alias_rows(cur)
    for value in BLANKS:
        resp = _call(url, "POST", ALIASES, json={"supplier_id": supplier_id, "alias_text": value})
        _assert_rejected(resp, ALIAS_CODE)
        _assert_rejected(_call(url, "PATCH", f"{ALIASES}/{alias_id}", json={"alias_text": value}), ALIAS_CODE)
        assert _alias_rows(cur) == before


@needs_ci_pg
def test_f3_surrounding_spaces_are_kept(pg):
    cur, url = _prepare_world(pg)
    supplier_id = _prepare_aliases(cur)

    def _saved(table, column, row_id):
        cur.execute(f"SELECT {column} FROM public.{table} WHERE id = %s", (row_id,))
        return cur.fetchone()[0]

    resp = _call(url, "POST", BASE, json=_body("message_exclude", pattern=" fake a "))
    assert resp.status_code == 201, resp.text
    rule_id = resp.json()["id"]
    assert _saved("knowledge_rules", "pattern", rule_id) == " fake a "
    resp = _call(url, "PATCH", f"{BASE}/{rule_id}", json={"pattern": "\u3000fake b\u3000"})
    assert resp.status_code == 200, resp.text
    assert _saved("knowledge_rules", "pattern", rule_id) == "\u3000fake b\u3000"

    resp = _call(url, "POST", SIMPLE, json={"category": "block_delimiter", "pattern": " fake c "})
    assert resp.status_code == 201, resp.text
    assert _saved("knowledge_rules", "pattern", resp.json()["id"]) == " fake c "

    alias_body = {"supplier_id": supplier_id, "alias_text": " fake d ", "source": "manual"}
    resp = _call(url, "POST", ALIASES, json=alias_body)
    assert resp.status_code == 201, resp.text
    alias_id = resp.json()["id"]
    assert _saved("supplier_aliases", "alias_text", alias_id) == " fake d "
    resp = _call(url, "PATCH", f"{ALIASES}/{alias_id}", json={"alias_text": "\u3000fake e\u3000"})
    assert resp.status_code == 200, resp.text
    assert _saved("supplier_aliases", "alias_text", alias_id) == "\u3000fake e\u3000"
