"""ADR-1101: 訳で数が変わっていないかを、AI も DB も使わずに比べる（design.md §2-2「数の見張り」）。

数字で書かれた数は、相手の文に同じ値が無ければ食い違いにする。相手側は、言葉で書かれた数
（英語の数詞・漢数字・月の名前・午前午後の時刻）でも満たせる。言葉の数が余っても食い違いにしない。
比べるのは値だけ（通貨と単位は見ない）。数はログに出さない。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from typing import NamedTuple


class NumberMismatch(NamedTuple):
    missing: list[str]  # 元の文だけにある数
    extra: list[str]  # 訳だけにある数


@dataclass(frozen=True)
class _Numbers:
    written: list[tuple[Decimal, frozenset[Decimal]]]  # 数字で書かれた数（出す値, 同じと数える値）
    words: frozenset[Decimal]  # 言葉で書かれた数


_JA_UNITS = {"百": Decimal(100), "千": Decimal(1000), "万": Decimal(10**4), "億": Decimal(10**8)}
_EN_UNITS = {
    "k": Decimal(1000),
    "hundred": Decimal(100),
    "thousand": Decimal(1000),
    "million": Decimal(10**6),
    "billion": Decimal(10**9),
}
_THOUSANDS_RE = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_ON_THE_HOUR_RE = re.compile(r"(?<=\d):00(?!\d)")  # 「15:00」の 00 は数に数えない
_NUMBER_RE = re.compile(
    r"(?P<ja>(?:\d+(?:\.\d+)?[百千万億]+)+(?:\d+(?:\.\d+)?)?)"
    r"|(?P<num>\d+(?:\.\d+)?)(?:\s?(?P<en>k|hundred|thousand|million|billion)(?![a-z]))?"
)
_JA_PART_RE = re.compile(r"\d+(?:\.\d+)?|[百千万億]")
_PM_AFTER_RE = re.compile(r"(?::\d{2})?\s?(a\.?m\.?|p\.?m\.?)(?![a-z])")
_PM_BEFORE_RE = re.compile(r"(午前|午後)\s?$")

_EN_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_EN_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_EN_ORDINALS = (
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth "
    "fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth"
).split()
_EN_WORD_VALUES = {
    **{word: value for value, word in enumerate(_EN_ONES)},
    **{word: (index + 2) * 10 for index, word in enumerate(_EN_TENS)},
    **{word: index + 1 for index, word in enumerate(_EN_ORDINALS)},
    "once": 1, "single": 1, "each": 1, "per": 1, "apiece": 1, "twice": 2, "pair": 2, "couple": 2, "dozen": 12,
    "hundred": 100, "thousand": 1000, "million": 10**6,
}  # fmt: skip
_MONTHS = "january february march april may june july august september october november december".split()
_EN_WORD_VALUES.update({name: index + 1 for index, name in enumerate(_MONTHS)})
_EN_WORD_VALUES.update({name[:3]: index + 1 for index, name in enumerate(_MONTHS)})
_EN_WORD_VALUES["sept"] = 9
_EN_WORD_RE = re.compile(r"[a-z]+")

_KANJI_DIGITS = {char: index for index, char in enumerate("〇一二三四五六七八九")}
_KANJI_RE = re.compile(r"[〇一二三四五六七八九十百千万億]+")


def _japanese_value(parts: list[str]) -> Decimal:
    """「1万8500」「2万3千」のような、数と単位の並びの値。"""
    total = section = Decimal(0)
    current: Decimal | None = None
    for part in parts:
        unit = _JA_UNITS.get(part)
        if unit is None:
            current = Decimal(part)
        elif unit >= 10**4:
            base = section + (current or 0)
            total += (base or 1) * unit
            section, current = Decimal(0), None
        else:
            section += (current if current is not None else Decimal(1)) * unit
            current = None
    return total + section + (current or 0)


def _kanji_values(value: str) -> set[Decimal]:
    found: set[Decimal] = set()
    for run in _KANJI_RE.findall(value):
        total = section = digit = 0
        for char in run:
            if char in _KANJI_DIGITS:
                digit = digit * 10 + _KANJI_DIGITS[char]
            elif char == "十":
                section, digit = section + (digit or 1) * 10, 0
            elif _JA_UNITS[char] < 10**4:
                section, digit = section + (digit or 1) * int(_JA_UNITS[char]), 0
            else:
                total += ((section + digit) or 1) * int(_JA_UNITS[char])
                section = digit = 0
        found.add(Decimal(total + section + digit))
        found.update(Decimal(_KANJI_DIGITS[c]) for c in run if c in _KANJI_DIGITS)
    return found


def _english_values(value: str) -> set[Decimal]:
    """英語の数詞。「twenty five」「two hundred」は、まとめた値も数える。"""
    found: set[Decimal] = set()
    previous: int | None = None
    for word in _EN_WORD_RE.findall(value):
        number = _EN_WORD_VALUES.get(word)
        if number is None:
            previous = 1 if word == "a" else None
            continue
        found.add(Decimal(number))
        if previous is not None and number >= 100:
            number *= previous
            found.add(Decimal(number))
        elif previous is not None and previous >= 20 and previous % 10 == 0 and 0 < number < 10:
            number += previous
            found.add(Decimal(number))
        previous = number
    return found


def _extract(value: str) -> _Numbers:
    normalized = unicodedata.normalize("NFKC", value or "").lower()
    normalized = _ON_THE_HOUR_RE.sub("", _THOUSANDS_RE.sub("", normalized))
    written: list[tuple[Decimal, frozenset[Decimal]]] = []
    for match in _NUMBER_RE.finditer(normalized):
        if match.group("ja"):
            number = _japanese_value(_JA_PART_RE.findall(match.group("ja")))
        else:
            number = Decimal(match.group("num")) * _EN_UNITS.get(match.group("en") or "", Decimal(1))
        same = {number}
        after = _PM_AFTER_RE.match(normalized, match.end())
        before = _PM_BEFORE_RE.search(normalized, 0, match.start())
        half = after.group(1)[0] if after else {"午前": "a", "午後": "p"}.get(before.group(1) if before else "")
        if half and 1 <= number <= 12:
            same.add(number % 12 + (12 if half == "p" else 0))
        written.append((number, frozenset(same)))
    words = _english_values(normalized) | _kanji_values(normalized)
    if "時半" in normalized or "half past" in normalized:
        words.add(Decimal(30))
    return _Numbers(written, frozenset(words))


def _format(number: Decimal) -> str:
    plain = format(number, "f")
    return plain.rstrip("0").rstrip(".") if "." in plain else plain


def _unmatched(own: _Numbers, other: _Numbers) -> list[str]:
    available = set(other.words)
    for _, same in other.written:
        available |= same
    return list(dict.fromkeys(_format(number) for number, same in own.written if not same & available))


def find_number_mismatch(source: str, translated: str) -> NumberMismatch:
    """足りない数（元の文だけ）と余分な数（訳だけ）を返す。食い違いが無ければ空の一覧2つ。"""
    source_numbers, translated_numbers = _extract(source), _extract(translated)
    return NumberMismatch(
        missing=_unmatched(source_numbers, translated_numbers),
        extra=_unmatched(translated_numbers, source_numbers),
    )


__all__ = ["NumberMismatch", "find_number_mismatch"]
