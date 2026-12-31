"""正規化ルール（public.knowledge_rules）の種類の定義。

種類の定義はここだけ。画面は GET /super-admin/knowledge/categories で受け取る。
設計: docs/handoff/knowledge-rules-list-fix/design.md
"""
from __future__ import annotations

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

# 理由コード（画面の文は frontend/src/lib/apiErrorReason.ts）。
NORMALIZED_TO_REQUIRED = "knowledge_normalized_to_required"


def resolve_normalized_to(category: str, value: str | None) -> str | None:
    """保存する変換後を返す。空の時、要る種類と表に無い種類は ValueError、要らない種類は None。"""
    if value is None or not value.strip():
        if KNOWLEDGE_RULE_CATEGORIES.get(category, True):
            raise ValueError(NORMALIZED_TO_REQUIRED)
        return None
    return value
