"""Allowed values for supplier aliases match the table definition, and one CSV row is checked.

No database. Design: docs/handoff/alias-csv-all-or-nothing/design.md (K8)
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.services import supplier_alias_rules as rules

MIGRATION = Path(__file__).resolve().parents[2] / "migrations" / "057_create_supplier_aliases.sql"


def _find(pattern: str) -> str:
    found = re.search(pattern, MIGRATION.read_text(encoding="utf-8"))
    assert found, f"not found in {MIGRATION.name}: {pattern}"
    return found.group(1)


def _values(column: str) -> tuple[str, ...]:
    return tuple(re.findall(r"'([^']*)'", _find(rf"CHECK \({column} IN \(([^)]*)\)\)")))


def test_k8_languages_match_check():
    assert rules.ALIAS_LANGUAGES == _values("language")


def test_k8_sources_match_check():
    assert rules.ALIAS_SOURCES == _values("source")


def test_k8_default_source_matches_column_default():
    assert rules.DEFAULT_SOURCE == _find(r"\n\s+source\s+VARCHAR\(\d+\)\s+NOT NULL DEFAULT '([^']*)'")


def test_k8_max_length_matches_column():
    assert rules.ALIAS_TEXT_MAX_LENGTH == int(_find(r"\n\s+alias_text\s+VARCHAR\((\d+)\)"))


def _raw(**extra):
    return {"supplier_id": "1", "alias_text": "fake a", **extra}


def test_good_row_is_converted():
    raw = _raw(language=" en ", product_id="7", confidence="0.5", source=" manual ")
    assert rules.parse_import_row(raw) == {
        "supplier_id": 1,
        "alias_text": "fake a",
        "language": "en",
        "product_id": 7,
        "confidence": 0.5,
        "source": "manual",
    }


@pytest.mark.parametrize("source", [None, "", "  "])
def test_empty_source_becomes_csv_import(source):
    row = rules.parse_import_row(_raw(source=source))
    assert (row["source"], row["language"], row["product_id"], row["confidence"]) == (
        rules.CSV_IMPORT_SOURCE,
        "ja",
        None,
        None,
    )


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
        {"supplier_id": "0"},
        {"product_id": "2147483648"},
        {"supplier_id": ""},
        {"alias_text": " "},
    ],
    ids=[
        "language", "source", "conf_high", "conf_low", "conf_nan", "too_long",
        "supplier_int", "supplier_zero", "product_int", "no_supplier", "no_text",
    ],
)
def test_bad_value_is_rejected(bad):
    with pytest.raises(ValueError):
        rules.parse_import_row(_raw(**bad))


def test_too_long_reason_does_not_echo_text():
    with pytest.raises(ValueError) as caught:
        rules.parse_import_row(_raw(alias_text="x" * 501))
    assert "501" in str(caught.value)
    assert "xxx" not in str(caught.value)
