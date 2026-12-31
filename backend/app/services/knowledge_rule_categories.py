"""正規化ルール（public.knowledge_rules）の種類の定義。

種類の定義はここだけ。画面は GET /super-admin/knowledge/categories で受け取る。
設計: docs/handoff/knowledge-rules-list-fix/design.md
"""
from __future__ import annotations

from app.services.supplier_rule_usage import LINK_CATEGORY_USAGE

# 種類 → 変換後（normalized_to）が要るか。並びは画面の選択肢の順。
KNOWLEDGE_RULE_CATEGORIES: dict[str, bool] = {
    "normalize": True,
    "split": True,
    "alias_normalize": True,
    "exclude": False,
    "message_exclude": False,
    "message_exclude_no_digit": False,
    "followup_plural_word": False,
    "block_delimiter": False,
    "status_keyword": True,
}

# 種類 → 今の解析で使うか。画面は使う種類だけを新しく選べる。解析の版を変えるときはここも直す。
CATEGORY_USED_IN_ANALYSIS: dict[str, bool] = {
    "normalize": False,
    "split": False,
    "alias_normalize": False,
    "exclude": False,
    "message_exclude": True,
    "message_exclude_no_digit": True,
    "followup_plural_word": True,
    # 仕入元とのリンクを通る2種類は supplier_rule_usage の定義から導く。
    "block_delimiter": LINK_CATEGORY_USAGE["block_delimiter"] != "unused",
    "status_keyword": LINK_CATEGORY_USAGE["status_keyword"] != "unused",
}

# 理由コード（画面の文は frontend/src/lib/apiErrorReason.ts）。
NORMALIZED_TO_REQUIRED = "knowledge_normalized_to_required"
PATTERN_REQUIRED = "knowledge_pattern_required"
ALIAS_TEXT_REQUIRED = "supplier_alias_text_required"


def require_not_blank(value: str | None, reason: str) -> None:
    """文字列が空白だけなら ValueError(reason)。None は通す。値は返さない・変えない。"""
    if isinstance(value, str) and not value.strip():
        raise ValueError(reason)


def resolve_normalized_to(category: str, value: str | None) -> str | None:
    """保存する変換後を返す。空の時、要る種類と表に無い種類は ValueError、要らない種類は None。"""
    if value is None or not value.strip():
        if KNOWLEDGE_RULE_CATEGORIES.get(category, True):
            raise ValueError(NORMALIZED_TO_REQUIRED)
        return None
    return value
