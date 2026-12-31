"""正規化ルールの種類の定義と返事の型の試験（DB なし）。値はすべて架空。

設計: docs/handoff/knowledge-rules-list-fix/design.md
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.schemas.central_masters import KnowledgeRuleResponse
from app.services.knowledge_rule_categories import (
    KNOWLEDGE_RULE_CATEGORIES,
    NORMALIZED_TO_REQUIRED,
    resolve_normalized_to,
)

LOCALES = Path(__file__).resolve().parents[2] / "frontend" / "src" / "locales"

REQUIRED = ["normalize", "split", "alias_normalize", "status_keyword"]
NOT_REQUIRED = [
    "exclude",
    "message_exclude",
    "message_exclude_no_digit",
    "followup_plural_word",
    "block_delimiter",
]


@pytest.mark.parametrize(
    "extra",
    [
        {"normalized_to": None},
        {"normalized_to": ""},
        {"language": "x"},
        {"language": "long-language", "pattern": "p" * 600, "category": "c" * 60},
    ],
)
def test_k1_response_accepts_stored_rows(extra):
    row = {
        "id": 1,
        "category": "message_exclude",
        "pattern_type": "substring",
        "pattern": "fake word",
        "normalized_to": "fake",
        "priority": 100,
        "language": "ja",
        "is_active": True,
        "created_by": None,
        "created_at": datetime.now(timezone.utc),
        **extra,
    }
    response = KnowledgeRuleResponse(**row)
    assert response.normalized_to == row["normalized_to"]


@pytest.mark.parametrize("value", [None, "", "   "])
@pytest.mark.parametrize("category", [*REQUIRED, "unknown_category"])
def test_k3_empty_is_rejected_when_required(category, value):
    with pytest.raises(ValueError, match=NORMALIZED_TO_REQUIRED):
        resolve_normalized_to(category, value)


@pytest.mark.parametrize("value", [None, "", "   "])
@pytest.mark.parametrize("category", NOT_REQUIRED)
def test_k2_empty_becomes_none_when_not_required(category, value):
    assert resolve_normalized_to(category, value) is None


@pytest.mark.parametrize("category", [*REQUIRED, *NOT_REQUIRED, "unknown_category"])
def test_k2_value_is_kept_as_is(category):
    assert resolve_normalized_to(category, " fake value ") == " fake value "


def test_k6_nine_categories():
    assert list(KNOWLEDGE_RULE_CATEGORIES) == [
        "normalize",
        "split",
        "alias_normalize",
        "exclude",
        "message_exclude",
        "message_exclude_no_digit",
        "followup_plural_word",
        "block_delimiter",
        "status_keyword",
    ]
    assert [k for k, v in KNOWLEDGE_RULE_CATEGORIES.items() if v] == REQUIRED


@pytest.mark.parametrize("lang", ["ja", "en"])
def test_k6_every_category_has_a_name(lang):
    locale = json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))
    names = locale["superAdmin"]["knowledge"]["categories"]
    assert not [c for c in KNOWLEDGE_RULE_CATEGORIES if not names.get(c)]
