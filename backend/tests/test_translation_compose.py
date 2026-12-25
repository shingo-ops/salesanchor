"""翻訳の指示文の差し込み（Python）が、容器（JS）と同じ共通の表と1文字も違わないこと（ADR-1096・A17）。

表は backend/app/services/translation_prompts/compose-cases.json の1つだけ。
同じ表を secretary-codex/server.test.mjs の (49) も読む。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.translation_prompts import compose

_CASES = json.loads(
    (Path(compose.__file__).parent / "compose-cases.json").read_text("utf-8")
)["cases"]


def test_table_covers_both_directions_and_marks():
    """表が、日英の両方向・相手の文0通と3通・差し込みの印と同じ文字列の本文を含むこと。"""
    assert len(_CASES) == 12
    assert {(c["direction"], c["target_language"]) for c in _CASES} == {
        ("inbound", "ja"), ("inbound", "en"), ("outbound", "ja"), ("outbound", "en"),
    }
    assert {len(c["customer_messages"]) for c in _CASES} == {0, 3}
    assert all("{{glossary}}" in c["text"] for c in _CASES)


@pytest.mark.parametrize("case", _CASES, ids=[c["name"] for c in _CASES])
def test_python_compose_equals_table(case):
    assert compose.compose_translation(
        direction=case["direction"],
        target_language=case["target_language"],
        text=case["text"],
        glossary=case["glossary"],
        customer_messages=case["customer_messages"],
    ) == case["expected"]


def test_answer_schema_is_the_shared_file():
    schema = compose.answer_schema()
    assert schema["additionalProperties"] is False
    assert schema["required"] == ["translated_text", "confidence", "original_language", "flagged_terms"]
