"""ADR-1101: 数の見張りの試験（card-4a §3-5・§3-6、design.md §4 の G10）。

正しい 43 件は docs/handoff/inbox-translation-chatgpt の例文と、その訳の記録。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.services.translation_number_check import find_number_mismatch

_CASES = json.loads((Path(__file__).parent / "fixtures" / "translation_number_cases.json").read_text("utf-8"))
_CHANGED = ["A1", "A2", "C1", "D2", "S1", "S3", "T1", "T3", "J04", "J13"]


def test_g10_correct_translations_have_at_most_two_marks():
    assert len(_CASES) == 43
    marked = [c["id"] for c in _CASES if any(find_number_mismatch(c["source"], c["translated"]))]
    assert len(marked) <= 2, marked


@pytest.mark.parametrize("case_id", _CHANGED)
def test_g10_changed_number_is_marked(case_id):
    case = next(c for c in _CASES if c["id"] == case_id)
    changed, count = re.subn(r"\d[\d,]*", "987", case["translated"], count=1)
    assert count == 1
    assert "987" in find_number_mismatch(case["source"], changed).extra


@pytest.mark.parametrize(
    ("source", "translated"),
    [
        ("1万8500円です", "It is 18,500 yen"),
        ("1.85万円です", "It is 18.5k yen"),
        ("18,500円です", "It is 18500 yen"),
        ("12個あります", "We have a dozen"),
        ("1月5日以降です", "On or after January fifth"),
        ("15時までにご連絡します", "I will contact you by 3pm"),
        ("午後3時です", "It is at 15:00"),
        ("価格は1.50ドルで05番です", "The price is $1.5 for number 5"),
    ],
)
def test_same_value_is_not_marked(source, translated):
    assert find_number_mismatch(source, translated) == ([], [])


def test_missing_and_extra_are_listed():
    got = find_number_mismatch("12箱あります", "We have 10 boxes")
    assert (got.missing, got.extra) == (["12"], ["10"])


def test_leftover_word_numbers_are_not_marked():
    assert find_number_mismatch("一番のおすすめです", "One more thing, this is my top pick") == ([], [])
