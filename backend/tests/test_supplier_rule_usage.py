"""仕入元の抽出ルールの一覧（supplier_rule_usage）が、今の解析とずれていないかの試験（DB なし。値はすべて架空）。

設計: docs/handoff/supplier-rule-usage/design.md
"""
from __future__ import annotations

import inspect

import pytest

import app.services.line_analysis_v102_svc as svc
from app.schemas.central_masters import SupplierExtractionRulesUpdate
from app.services.gemini_raw_copy_v8 import build_prompt_v8
from app.services.supplier_rule_usage import (
    FIELD_USAGE,
    LINK_CATEGORY_USAGE,
    RULE_USAGE,
    has_effective_rules,
)

_NEW_FIELDS = ("extraction_layout_rules", "extraction_hard_cases")
_ORDER = '["price", "quantity"]'


def test_prompt_contains_exactly_the_prompt_rules():
    """本物の指示文を組み、目印が出るのが一覧の prompt とちょうど同じであること。"""
    fields = SupplierExtractionRulesUpdate.model_fields
    markers = {name: f"MARK_{name}_END" for name in [*fields, *LINK_CATEGORY_USAGE]}
    # 本番（tcg_extraction）と同じく、新しい2欄は new_system_rules、残りは supplier_context に入る
    supplier_context = {name: markers[name] for name in fields if name not in _NEW_FIELDS}
    new_system_rules = {name: markers[name] for name in _NEW_FIELDS}
    knowledge_links = [
        {"category": category, "pattern": markers[category], "normalized_to": None} for category in LINK_CATEGORY_USAGE
    ]

    prompt = build_prompt_v8(
        "架空の原文", prompt_text="架空の指示書",
        supplier_context=svc.without_legacy_supplier_fields(supplier_context),
        knowledge_links=knowledge_links,
        new_system_rules=svc.effective_new_system_rules(new_system_rules),
    )

    assert {name for name, marker in markers.items() if marker in prompt} == {
        name for name, usage in RULE_USAGE.items() if usage == "prompt"
    }


def test_check_field_is_the_order_pattern_read_by_the_analysis():
    assert [name for name, usage in RULE_USAGE.items() if usage == "check"] == ["extraction_order_pattern"]
    source = inspect.getsource(svc)
    assert 'order_from_pattern((ctx.supplier_context or {}).get("extraction_order_pattern"))' in source


def test_field_usage_covers_every_updatable_field():
    assert set(FIELD_USAGE) == set(SupplierExtractionRulesUpdate.model_fields)


@pytest.mark.parametrize(
    ("fields", "categories", "expected"),
    [
        ({}, [], False),
        ({"extraction_price_format": "x", "extraction_notes": "x", "extraction_default_unit": "x"}, [], False),
        ({"extraction_layout_rules": "", "extraction_hard_cases": ""}, [], False),
        ({"extraction_layout_rules": "x"}, [], True),
        ({"extraction_hard_cases": "x"}, [], True),
        ({}, ["block_delimiter"], True),
        ({}, ["status_keyword"], False),
        ({"extraction_order_pattern": _ORDER}, [], True),
        ({"extraction_order_pattern": '["price"]'}, [], False),
        ({"extraction_order_pattern": "[price"}, [], False),
    ],
)
def test_has_effective_rules(fields, categories, expected):
    assert has_effective_rules(fields, categories) is expected
