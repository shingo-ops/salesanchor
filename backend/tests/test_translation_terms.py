"""ADR-1101: 語の選び方の試験（DB を使わない。card-4a §3-6、design.md §2-2・§4 の G5・G8・G9・G16・G16b・G17）。

語・文はすべて架空か例文。
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from app.services.message_translator import _build_inbound_prompt, _build_outbound_prompt
from app.services.translation_prompts import compose
from app.services.translation_terms import (
    CardTerm,
    MasterName,
    _normalize_name,
    build_terms_block,
    load_terms_block,
    normalize_term,
)

_CASES = json.loads((Path(__file__).parent / "fixtures" / "translation_number_cases.json").read_text("utf-8"))
_MUST = "## 必ず守る用語（左の語は、必ず右の語で訳す）"
_WHEN = "## 文がその物・その状態を指している時だけ使う用語"


def card(card_id, word, target, *, tenant_id=1, kind="state"):
    return CardTerm(card_id, tenant_id, kind, word, target)


def block(text, cards=(), masters=(), language="en"):
    return build_terms_block(1, text, language, list(cards), list(masters))


def test_format_has_two_sections_in_text_order():
    cards = [card(1, "リザードンの別名", "Charizard", kind="name"), card(2, "シュリンク付き", "Sealed")]
    assert block("シュリンク付きのリザードンの別名です", cards) == (
        f"{_MUST}\n- リザードンの別名 → Charizard\n\n{_WHEN}\n- シュリンク付き → Sealed"
    )
    assert block("シュリンク付きです", cards) == f"{_WHEN}\n- シュリンク付き → Sealed"


def test_tenant_card_wins_over_common_and_longer_word_wins():
    cards = [
        card(1, "ぴかまる", "Common Name", tenant_id=None, kind="name"),
        card(2, "ぴかまる", "Company Name", kind="name"),
        card(3, "ぴか", "Short", kind="name"),
    ]
    got = block("ぴかまるの在庫", cards)
    assert got == f"{_MUST}\n- ぴかまる → Company Name"


_MASTERS = [
    MasterName("product", "サイ", "Sai"),
    MasterName("product", "ダメ", "Dame"),
    MasterName("product", "美品", "Mint Goods"),
    MasterName("product", "コイル", "Magnemite"),
    MasterName("product", "151", "151"),
    MasterName("series", "新しい", "New"),
    MasterName("condition", "傷あり品", "Damaged"),
]


@pytest.mark.parametrize(
    "text",
    ["サイズを教えてください", "ダメです", "美品をお探しですか", "充電コイルは別売りです", "151ドルです"],
)
def test_g8_master_does_not_hit_ordinary_words(text):
    assert block(text, masters=_MASTERS) == ""


def test_master_word_rules():
    assert block("this is new", masters=_MASTERS) == ""  # 英数字3文字以下
    assert block("新品です", masters=[MasterName("condition", "新品", "New")]) == f"{_WHEN}\n- 新品 → New"
    assert block("Booster Box please", masters=[MasterName("unit", "ボックス", "Booster Box")]) == (
        f"{_WHEN}\n- Booster Box → Booster Box"
    )
    two_names = [MasterName("series", "ふたつの名前", "First"), MasterName("product", "ふたつの名前", "Second")]
    assert block("ふたつの名前があります", masters=two_names) == ""
    assert block("なまえなしです", masters=[MasterName("series", "なまえなし", "")]) == ""


def test_card_takes_the_place_before_master():
    cards = [card(1, "そらのはしら", "Card Name", kind="name")]
    masters = [MasterName("series", "そらのはしら", "Master Name")]
    assert block("そらのはしらです", cards, masters) == f"{_MUST}\n- そらのはしら → Card Name"


def test_katakana_and_ascii_boundaries():
    assert block("サイズ", [card(1, "サイ", "Rhino", kind="name")]) == ""
    assert block("unsealed", [card(1, "sealed", "未開封")], language="ja") == ""
    assert block("リザードン・ピカ", [card(1, "ピカ", "Pika", kind="name")]) != ""


_POSITIVE = [
    card(1, "シュリンク", "Shrink"),
    card(2, "シュリンク付き", "Sealed"),
    card(3, "sealed", "Sealed"),
    card(4, "新品", "Brand New"),
    card(5, "傷あり", "Damaged"),
    card(6, "ダメージ", "Damage"),
    card(7, "未開封", "Unopened"),
    card(8, "No Shrink", "No Shrink"),
    card(9, "sealed box", "Sealed Box"),
]


@pytest.mark.parametrize(
    "text",
    [
        "シュリンク付き…ではないです",
        "sealed… no",
        "isnt sealed",
        "シュリンク切れ",
        "シュリンクなし",
        "シュリンクは付いていません",
        "傷ありません",
        "新品ではなく中古",
        "シュリンク付きではなく",
        "ダメージはなく",
        "シュリンク付いてなかった",
        "シュリンク付いておらず",
        "シュリンク外してあります",
        "シュリンク剥がれています",
        "新品じゃなくて",
        "シュリンク付き？ないです",
        "not sealed",
        "it isn’t sealed",
        "sealed? no",
        "none sealed",
        "cannot be sealed",
        "unsealed",
    ],
)
def test_g16_negated_state_is_not_passed(text):
    assert block(text, _POSITIVE) == ""


@pytest.mark.parametrize("text", ["シュリンク付きです", "新品です", "未開封です", "sealed box please", "No Shrink"])
def test_g16b_state_without_negation_is_passed(text):
    assert block(text, _POSITIVE).startswith(f"{_WHEN}\n- ")


def test_negation_of_one_place_drops_the_card_and_keeps_the_place():
    assert block("sealed box です。こちらは sealed box ではないです", _POSITIVE) == ""
    # 否定で渡さない場所は、短い語に取り直させない
    assert block("未開封ではないです", [*_POSITIVE, card(10, "開封", "Opened")]) == ""


def test_negation_stops_at_sentence_end_and_name_cards_ignore_it():
    assert block("新品です。在庫はありません", _POSITIVE) == f"{_WHEN}\n- 新品 → Brand New"
    assert block("新品です\n在庫はありません", _POSITIVE) == f"{_WHEN}\n- 新品 → Brand New"
    name = [card(1, "リザードン", "Charizard", kind="name")]
    assert block("リザードンはありません", name) == f"{_MUST}\n- リザードン → Charizard"


@pytest.mark.parametrize(
    ("text", "word"),
    [("ｼｭﾘﾝｸ付きです", "シュリンク付き"), ("sealed\u3000box", "sealed box"), ("two sealed boxes", "sealed box")],
)
def test_g17_width_space_and_plural(text, word):
    assert block(text, [card(1, word, "X")]) == f"{_WHEN}\n- {word} → X"


@pytest.mark.parametrize(
    ("single", "plural"),
    [("box", "boxes"), ("case", "cases"), ("prize", "prizes"),
     ("release", "releases"), ("glass", "glasses"), ("batch", "batches")],
)  # fmt: skip
def test_g17_plural_pairs(single, plural):
    assert normalize_term(plural) == normalize_term(single)


def test_newline_in_word_becomes_space_in_the_line():
    assert block("foo bar", [card(1, "foo\n bar", "Baz\nQux", kind="name")]) == f"{_MUST}\n- foo bar → Baz Qux"


def test_limit_keeps_card_lines_and_logs_only_numbers(caplog):
    masters = [MasterName("series", f"master{i:02d}", f"Master {i:02d}") for i in range(30)]
    cards = [card(i, f"secretword{i:02d}", f"Secret {i:02d}", kind="name") for i in range(5)]
    text = " ".join([m.name_en.replace("Master ", "master") for m in masters] + [c.word for c in cards])
    with caplog.at_level(logging.WARNING, logger="app.services.translation_terms"):
        got = block(text, cards, masters)
    lines = [line for line in got.split("\n") if line.startswith("- ")]
    assert len(lines) == 30
    assert sum("secretword" in line for line in lines) == 5
    assert "tenant_id=1 dropped=5" in caplog.text
    assert "secretword" not in caplog.text and "master0" not in caplog.text


def test_same_names_are_normalized_once():
    _normalize_name.cache_clear()
    cards = [card(1, "架空の別名", "Imaginary Name", kind="name")]
    masters = [MasterName("series", "架空のシリーズ", "Imaginary Series")]
    first = block("架空の別名と架空のシリーズです", cards, masters)
    misses = _normalize_name.cache_info().misses
    assert block("架空の別名と架空のシリーズです", cards, masters) == first
    assert _normalize_name.cache_info().misses == misses


def test_source_text_is_not_cached():
    _normalize_name.cache_clear()
    cards = [card(1, "架空の別名", "Imaginary Name", kind="name")]
    masters = [MasterName("series", "架空のシリーズ", "Imaginary Series")]
    block("架空の別名です", cards, masters)
    size = _normalize_name.cache_info().currsize
    block("これは別の架空の文で、架空のシリーズの話です", cards, masters)
    assert _normalize_name.cache_info().currsize == size


async def test_other_language_reads_nothing():
    assert await load_terms_block(None, 1, "sealed", "zh") == ""


@pytest.mark.parametrize("case", _CASES, ids=lambda c: c["id"])
def test_g9_no_hit_keeps_the_prompt_as_before(case):
    no_hit = [card(1, "どこにも無い架空の語", "Nothing", kind="name")]
    masters = [MasterName("product", "架空の無い商品", "Imaginary Missing Product")]
    old = ""  # 用語が無い時に AI へ渡す文字
    for terms in (block(case["source"]), block(case["source"], no_hit, masters)):
        assert terms == old == ""
        args = dict(direction="outbound", target_language="en", text=case["source"], customer_messages=[])
        assert compose.compose_translation(glossary=terms, **args) == compose.compose_translation(glossary=old, **args)
        assert _build_outbound_prompt(case["source"], "en", terms) == _build_outbound_prompt(case["source"], "en", old)
        assert "##" not in _build_outbound_prompt(case["source"], "en", terms)
        assert "##" not in _build_inbound_prompt(case["source"], "ja", terms)
