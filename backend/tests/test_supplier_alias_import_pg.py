"""Supplier alias CSV import against a real PostgreSQL: all rows go in, or none do.

Disposable CI database (pg fixture). The app writes as salesanchor_app. Skips locally (needs_ci_pg).
All test data is fictitious.
Design: docs/handoff/alias-csv-all-or-nothing/design.md (K1-K7)
"""
# ruff: noqa: F811
from __future__ import annotations

import pytest

from tests.test_knowledge_rules_list_pg import ALIASES, _call, _prepare_aliases, _prepare_world
from tests.test_tcg_work_matching_integration import MIGRATIONS
from tests.test_tcg_work_matching_integration import pg as pg  # noqa: F401  fixture
from tests.test_viewer_contract_public_tables_pg import needs_ci_pg

HEADER = "supplier_id,alias_text,language,product_id,confidence,source\n"
BOOM = "fake boom"


def _world(pg_fixture):
    cur, url = _prepare_world(pg_fixture)
    supplier_id = _prepare_aliases(cur)
    # Same shape as production: suppliers has row-level security and the app role can read it.
    cur.execute((MIGRATIONS / "20261016_020000_add_suppliers_rls.sql").read_text(encoding="utf-8"))
    cur.execute("GRANT SELECT ON public.suppliers TO salesanchor_app")
    return cur, url, supplier_id


def _line(supplier_id, alias_text, language="ja", product_id="", confidence="", source="manual"):
    return f"{supplier_id},{alias_text},{language},{product_id},{confidence},{source}\n"


def _import(url, csv_text, dry_run=False):
    return _call(
        url,
        "POST",
        f"{ALIASES}/import?dry_run={'true' if dry_run else 'false'}",
        files={"file": ("aliases.csv", csv_text.encode("utf-8"), "text/csv")},
    )


def _rows(cur):
    cur.execute(
        "SELECT supplier_id, alias_text, language, confidence, source "
        "FROM public.supplier_aliases ORDER BY alias_text, language"
    )
    return cur.fetchall()


def _assert_rejected_at(resp, line_no):
    assert resp.status_code == 400, resp.text
    errors = resp.json()["detail"]["errors"]
    assert len(errors) == 1, errors
    assert errors[0].startswith(f"L{line_no}:"), errors


@needs_ci_pg
def test_k1_empty_source_row_keeps_every_row(pg):
    cur, url, sid = _world(pg)
    csv_text = (
        HEADER
        + _line(sid, "fake a", source="manual")
        + _line(sid, "fake b", source="")
        + _line(sid, "fake c", source="llm_suggested")
    )
    resp = _import(url, csv_text)
    assert resp.status_code == 200, resp.text
    assert (resp.json()["inserted"], [r[1] for r in _rows(cur)]) == (3, ["fake a", "fake b", "fake c"])
    assert [(r[1], r[4]) for r in _rows(cur)] == [
        ("fake a", "manual"),
        ("fake b", "csv_import"),
        ("fake c", "llm_suggested"),
    ]


@needs_ci_pg
def test_k2_unknown_supplier_rejects_dry_run_and_commit(pg):
    cur, url, sid = _world(pg)
    csv_text = HEADER + _line(sid, "fake a") + _line(sid, "fake b") + _line(sid + 1000, "fake c")
    for dry_run in (True, False):
        _assert_rejected_at(_import(url, csv_text, dry_run=dry_run), 4)
        assert _rows(cur) == []


@needs_ci_pg
@pytest.mark.parametrize(
    "bad",
    [
        {"language": "fr"},
        {"source": "other"},
        {"confidence": "1.5"},
        {"confidence": "-0.1"},
        {"confidence": "nan"},
        {"alias_text": "x" * 501},
        {"supplier_id": "2147483648"},
        {"product_id": "2147483648"},
    ],
    ids=["language", "source", "conf_high", "conf_low", "conf_nan", "too_long", "supplier_int", "product_int"],
)
def test_k3_bad_value_rejects_whole_file(pg, bad):
    cur, url, sid = _world(pg)
    second = {"supplier_id": sid, "alias_text": "fake b", **bad}
    resp = _import(url, HEADER + _line(sid, "fake a") + _line(**second))
    assert (resp.status_code, _rows(cur)) == (400, []), resp.text
    _assert_rejected_at(resp, 3)


@needs_ci_pg
def test_k4_failure_while_writing_rolls_back_all(pg):
    cur, url, sid = _world(pg)
    cur.execute(
        "CREATE FUNCTION public.fake_boom() RETURNS TRIGGER AS $f$ "
        f"BEGIN IF NEW.alias_text = '{BOOM}' THEN RAISE EXCEPTION 'fake failure'; END IF; "
        "RETURN NEW; END; $f$ LANGUAGE plpgsql"
    )
    cur.execute(
        "CREATE TRIGGER fake_boom BEFORE INSERT ON public.supplier_aliases "
        "FOR EACH ROW EXECUTE FUNCTION public.fake_boom()"
    )
    resp = _import(url, HEADER + _line(sid, "fake a") + _line(sid, BOOM))
    assert resp.status_code == 500, resp.text
    assert resp.json()["detail"] == "ALIAS_IMPORT_COMMIT_ERROR"
    assert _rows(cur) == []


@needs_ci_pg
def test_k5_duplicates_are_skipped_and_not_counted(pg):
    cur, url, sid = _world(pg)
    cur.execute(
        "INSERT INTO public.supplier_aliases (supplier_id, alias_text) VALUES (%s, %s)",
        (sid, "fake a"),
    )
    csv_text = HEADER + _line(sid, "fake a") + _line(sid, "fake b") + _line(sid, "fake b")
    resp = _import(url, csv_text)
    assert resp.status_code == 200, resp.text
    assert (resp.json()["inserted"], resp.json()["skipped"]) == (1, 2)
    assert [r[1] for r in _rows(cur)] == ["fake a", "fake b"]


@needs_ci_pg
def test_k6_exported_csv_imports_into_empty_table(pg):
    cur, url, sid = _world(pg)
    for alias_text, language, confidence, source in (
        ("fake a", "ja", None, "manual"),
        ("fake b", "en", "0.000", "discord_inbound"),
        ("fake c", "ko", "0.555", "csv_import"),
        ("fake d", "zh", "1.000", "llm_suggested"),
    ):
        cur.execute(
            "INSERT INTO public.supplier_aliases (supplier_id, alias_text, language, confidence, source) "
            "VALUES (%s, %s, %s, %s, %s)",
            (sid, alias_text, language, confidence, source),
        )
    before = _rows(cur)
    exported = _call(url, "GET", f"{ALIASES}/export")
    assert exported.status_code == 200, exported.text
    cur.execute("DELETE FROM public.supplier_aliases")
    resp = _import(url, exported.text)
    assert resp.status_code == 200, resp.text
    assert resp.json()["inserted"] == 4
    assert _rows(cur) == before


@needs_ci_pg
@pytest.mark.parametrize("extra", [{}, {"source": None}], ids=["omitted", "null"])
def test_k7_create_without_source_uses_manual(pg, extra):
    cur, url, sid = _world(pg)
    resp = _call(url, "POST", ALIASES, json={"supplier_id": sid, "alias_text": "fake a", **extra})
    assert resp.status_code == 201, resp.text
    assert resp.json()["source"] == "manual"
    assert [r[4] for r in _rows(cur)] == ["manual"]
