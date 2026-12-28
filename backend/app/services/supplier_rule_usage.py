"""仕入元の抽出ルールが、今の本番の解析（v102）でどう働くかの一覧。定義はここだけ。

画面の「設定済み／未設定」と欄の説明は、この一覧から作る。解析とのずれは tests/test_supplier_rule_usage.py が止める。
解析の版（LINE_ANALYSIS_ENGINE）を v102 から変えるときは、この一覧も直す。API からは版が見えない。
設計: docs/handoff/supplier-rule-usage/design.md
"""
from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Literal

from app.services.extraction_judgement_svc import order_from_pattern

# prompt = AI への指示に入る / check = AI には渡さず、価格と数量の点検にだけ使う / unused = 使わない
RuleUsage = Literal["prompt", "check", "unused"]

ORDER_PATTERN_FIELD = "extraction_order_pattern"

# public.suppliers の列
FIELD_USAGE: dict[str, RuleUsage] = {
    "extraction_layout_rules": "prompt",
    "extraction_hard_cases": "prompt",
    ORDER_PATTERN_FIELD: "check",
    "extraction_price_format": "unused",
    "extraction_qty_format": "unused",
    "extraction_default_unit": "unused",
    "extraction_notes": "unused",
    "extraction_state_format": "unused",
    "extraction_example_text": "unused",
    "extraction_ship_format": "unused",
}

# public.knowledge_rules.category（仕入元とのリンク）
LINK_CATEGORY_USAGE: dict[str, RuleUsage] = {
    "block_delimiter": "prompt",
    "status_keyword": "unused",
}

RULE_USAGE: dict[str, RuleUsage] = {**FIELD_USAGE, **LINK_CATEGORY_USAGE}
PROMPT_FIELDS = tuple(f for f, usage in FIELD_USAGE.items() if usage == "prompt")
PROMPT_LINK_CATEGORIES = tuple(c for c, usage in LINK_CATEGORY_USAGE.items() if usage == "prompt")


def has_effective_rules(fields: Mapping[str, object], active_link_categories: Collection[str]) -> bool:
    """今の解析で働く設定が1つでもあれば True。空文字は無しと数える（解析側の判定と同じ）。"""
    return (
        any(fields.get(f) for f in PROMPT_FIELDS)
        or any(c in active_link_categories for c in PROMPT_LINK_CATEGORIES)
        or order_from_pattern(fields.get(ORDER_PATTERN_FIELD)) is not None
    )
