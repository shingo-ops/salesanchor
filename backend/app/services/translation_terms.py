"""ADR-1101: 認めた用語とマスタの正式な名前を選んで、翻訳の AI へ渡す文字を作る。

設計: docs/specs/inbox/translation-glossary/design.md §2-2（語の選び方）。
翻訳に渡すために読む SQL はこのファイルにだけ書く。書き込みと一覧は `translation_term_cards.py`。
読むだけ（書き込み・commit はしない）。
RLS（会社の文脈）に加えて、tenant_id の列がある表は WHERE でも「全社共通か自分の会社」に絞る。
語・文・訳はログに出さない。
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import Sequence

from sqlalchemy import text as sql_text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

MAX_TERMS = 30
_TARGET_LANGUAGES = ("ja", "en")
_MUST_HEADING = "## 必ず守る用語（左の語は、必ず右の語で訳す）"
_WHEN_HEADING = "## 文がその物・その状態を指している時だけ使う用語"

# ---------------------------------------------------------------------------
# そろえ方
# ---------------------------------------------------------------------------

_SPACES_RE = re.compile(r"\s+")
_ENGLISH_WORD_RE = re.compile(r"[a-z]+")
_ES_STEMS = ("ss", "x", "zz", "ch", "sh")


def _singular(match: re.Match[str]) -> str:
    word = match.group(0)
    if len(word) < 4:
        return word
    if word.endswith("es") and word[:-2].endswith(_ES_STEMS):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _fold(value: str) -> str:
    """NFKC・小文字・引用符・複数形をそろえる。続く空白は1つ（改行を含めば改行。否定の範囲を止めるため）。"""
    folded = unicodedata.normalize("NFKC", value or "").lower().replace("\u2019", "'").replace("\u2018", "'")
    folded = _SPACES_RE.sub(lambda m: "\n" if "\n" in m.group(0) or "\r" in m.group(0) else " ", folded)
    return _ENGLISH_WORD_RE.sub(_singular, folded.strip())


def normalize_term(value: str) -> str:
    """照合用にそろえた形。文と語の両方に同じ物を使う。"""
    return _fold(value).replace("\n", " ")


# カードの語とマスタの名前だけに使う。同じ名前を翻訳のたびにそろえ直さない（設計 G11）。
# お客様の文には使わない（文を記憶に残さないため）。
_normalize_name = lru_cache(maxsize=16384)(normalize_term)


def _one_line(value: str | None) -> str:
    """AI へ渡す形。改行と続く空白を1つの空白にし、前後の空白を取る。"""
    return _SPACES_RE.sub(" ", value or "").strip()


# ---------------------------------------------------------------------------
# 型
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CardTerm:
    """認めたカードの語1つと、訳す先の言語で渡す言葉。"""

    card_id: int
    tenant_id: int | None
    kind: str  # name / state
    word: str
    target: str


@dataclass(frozen=True)
class MasterName:
    """使用中のマスタの1行。"""

    source: str  # product / series / condition / unit
    name_ja: str | None
    name_en: str | None


@dataclass(frozen=True)
class _Candidate:
    norm: str
    word: str
    target: str
    key: tuple  # 同じ物（カード・マスタの言葉）をまとめる鍵
    is_state: bool
    tenant_rank: int  # 会社のカードは 0、全社共通は 1


@dataclass(frozen=True)
class _Hit:
    start: int
    end: int
    term: _Candidate
    is_card: bool


# ---------------------------------------------------------------------------
# 当て方
# ---------------------------------------------------------------------------


def _is_ascii_alnum(char: str) -> bool:
    return char.isascii() and char.isalnum()


def _is_katakana(char: str) -> bool:
    # 「・」と「゠」は区切りなので、カタカナに数えない
    return ("\u30a1" <= char <= "\u30fa") or ("\u30fc" <= char <= "\u30ff") or ("\u31f0" <= char <= "\u31ff")


def _boundary_ok(haystack: str, start: int, end: int, term: str) -> bool:
    before = haystack[start - 1] if start > 0 else ""
    after = haystack[end] if end < len(haystack) else ""
    if _is_ascii_alnum(term[0]) and before and _is_ascii_alnum(before):
        return False
    if _is_ascii_alnum(term[-1]) and after and _is_ascii_alnum(after):
        return False
    if all(_is_katakana(c) for c in term) and ((before and _is_katakana(before)) or (after and _is_katakana(after))):
        return False
    return True


def _place(haystack: str, candidates: Sequence[_Candidate], taken: list[bool], is_card: bool) -> list[_Hit]:
    """長い語から順に場所を取る。取った場所は、ほかの語に使わせない。"""
    hits: list[_Hit] = []
    for term in sorted(candidates, key=lambda c: (-len(c.norm), c.tenant_rank, c.norm)):
        start = haystack.find(term.norm)
        while start != -1:
            end = start + len(term.norm)
            if not any(taken[start:end]) and _boundary_ok(haystack, start, end, term.norm):
                taken[start:end] = [True] * (end - start)
                hits.append(_Hit(start, end, term, is_card))
            start = haystack.find(term.norm, start + 1)
    return hits


# ---------------------------------------------------------------------------
# 否定
# ---------------------------------------------------------------------------

_JA_AFTER_CHARS = 12
_JA_AFTER = (
    "ない", "なし", "なく", "なかっ", "なけれ", "無", "ません", "おらず", "付かず", "抜き", "不要", "違",
    "外し", "外れ", "外さ", "剥が", "はが", "破", "取れ", "取っ", "開け", "切れ", "欠", "ゼロ", "未満",
)  # fmt: skip
_JA_BEFORE = ("未", "非", "無", "不")
_EN_WORDS = 3
_EN_BOTH = frozenset({"not", "no", "none", "without", "never", "cannot", "nope", "isnt", "arent", "aint"})
_EN_AFTER_ONLY = frozenset({"removed", "missing", "ripped", "off", "gone"})
_EN_PREFIXES = ("un-", "non-")
_EN_TOKEN_RE = re.compile(r"[a-z]+(?:'[a-z]+)?")


def _is_stop(haystack: str, index: int) -> bool:
    """否定を見る範囲を止める文字。点が2つ以上続く所（「...」）では止めない。"""
    char = haystack[index]
    if char in "。!\n":
        return True
    if char != ".":
        return False
    before = index > 0 and haystack[index - 1] == "."
    after = index + 1 < len(haystack) and haystack[index + 1] == "."
    return not (before or after)


def _span_before(haystack: str, start: int, blocked: list[bool]) -> str:
    index = start
    while index > 0 and not _is_stop(haystack, index - 1) and not blocked[index - 1]:
        index -= 1
    return haystack[index:start]


def _span_after(haystack: str, end: int, blocked: list[bool]) -> str:
    index = end
    while index < len(haystack) and not _is_stop(haystack, index) and not blocked[index]:
        index += 1
    return haystack[end:index]


def _is_negation_word(word: str) -> bool:
    return word in _EN_BOTH or word.endswith("n't")


def _negated(haystack: str, hit: _Hit, blocked: list[bool]) -> bool:
    """当たった語の外だけを見る（語そのものの否定は数えない）。"""
    before = _span_before(haystack, hit.start, blocked)
    after = _span_after(haystack, hit.end, blocked)
    if before.endswith(_JA_BEFORE) or before.endswith(_EN_PREFIXES) or after.startswith("-free"):
        return True
    if any(token in after[:_JA_AFTER_CHARS] for token in _JA_AFTER):
        return True
    if any(_is_negation_word(w) for w in _EN_TOKEN_RE.findall(before)[-_EN_WORDS:]):
        return True
    return any(_is_negation_word(w) or w in _EN_AFTER_ONLY for w in _EN_TOKEN_RE.findall(after)[:_EN_WORDS])


# ---------------------------------------------------------------------------
# 語の候補
# ---------------------------------------------------------------------------


def _card_candidates(cards: Sequence[CardTerm]) -> list[_Candidate]:
    by_word: dict[str, _Candidate] = {}
    for card in cards:
        norm, word, target = _normalize_name(card.word), _one_line(card.word), _one_line(card.target)
        if not norm or not target:
            continue
        candidate = _Candidate(
            norm, word, target, ("card", card.card_id), card.kind == "state", 1 if card.tenant_id is None else 0
        )
        current = by_word.get(norm)
        if current is None or candidate.tenant_rank < current.tenant_rank:
            by_word[norm] = candidate
    return list(by_word.values())


def _usable_master_word(norm: str, is_condition: bool) -> bool:
    if not any(char.isalpha() for char in norm):
        return False  # 数字と記号だけの名前
    if norm.isascii():
        return len(norm) > 3
    return len(norm) >= (2 if is_condition else 4)


def _master_candidates(masters: Sequence[MasterName], target_language: str) -> list[_Candidate]:
    targets: dict[str, dict[str, str]] = {}  # そろえた語 → {そろえた訳: 訳}
    words: dict[str, str] = {}
    conditions: set[str] = set()
    for row in masters:
        target = _one_line(row.name_ja if target_language == "ja" else row.name_en)
        if not target:
            continue
        for name in (row.name_ja, row.name_en):
            norm = _normalize_name(name or "")
            if not norm:
                continue
            targets.setdefault(norm, {}).setdefault(_normalize_name(target), target)
            words.setdefault(norm, _one_line(name))
            if row.source == "condition":
                conditions.add(norm)
    candidates: list[_Candidate] = []
    for norm, found in targets.items():
        is_condition = norm in conditions
        if len(found) != 1 or not _usable_master_word(norm, is_condition):
            continue
        target_norm, target = next(iter(found.items()))
        candidates.append(_Candidate(norm, words[norm], target, ("master", target_norm), is_condition, 1))
    return candidates


# ---------------------------------------------------------------------------
# AI へ渡す文字
# ---------------------------------------------------------------------------


def build_terms_block(
    tenant_id: int,
    source_text: str,
    target_language: str,
    cards: Sequence[CardTerm],
    masters: Sequence[MasterName],
) -> str:
    """当てる処理（DB を使わない）。当たる語が無ければ空文字。"""
    haystack = _fold(source_text)
    matchable = haystack.replace("\n", " ")  # 改行をまたぐ語も当てる（長さは同じ）
    taken = [False] * len(haystack)
    hits = _place(matchable, _card_candidates(cards), taken, True)
    hits += _place(matchable, _master_candidates(masters, target_language), taken, False)

    # 場所を全部取ってから、否定を見る。1か所でも否定なら、その物は渡さない
    negated: set[tuple] = set()
    for hit in hits:
        if hit.term.is_state:
            blocked = taken.copy()
            blocked[hit.start : hit.end] = [False] * (hit.end - hit.start)
            if _negated(haystack, hit, blocked):
                negated.add(hit.term.key)

    lines: dict[str, tuple[bool, bool, int]] = {}  # 行 → (カードでない, 「指している時だけ」, 出た場所)
    for hit in sorted(hits, key=lambda h: h.start):
        if hit.term.key in negated:
            continue
        line = f"- {hit.term.word} → {hit.term.target}"
        rank = (not hit.is_card, not hit.is_card or hit.term.is_state, hit.start)
        if line not in lines or rank < lines[line]:
            lines[line] = rank

    ordered = sorted(lines.items(), key=lambda item: (item[1][0], item[1][2]))  # カードの行を先に残す
    if len(ordered) > MAX_TERMS:
        logger.warning(
            "[translation_terms] too many terms: tenant_id=%s dropped=%d", tenant_id, len(ordered) - MAX_TERMS
        )
    kept = sorted(ordered[:MAX_TERMS], key=lambda item: item[1][2])  # 文に出た順

    sections = []
    for heading, only_when in ((_MUST_HEADING, False), (_WHEN_HEADING, True)):
        rows = [line for line, rank in kept if rank[1] is only_when]
        if rows:
            sections.append("\n".join([heading, *rows]))
    return "\n\n".join(sections)


# ---------------------------------------------------------------------------
# 読み方
# ---------------------------------------------------------------------------

_SELECT_CARD_WORDS = sql_text(
    "SELECT c.id, c.tenant_id, c.kind, c.condition_definition_id, c.product_id, w.lang, w.role, w.word, "
    "       d.name, d.name_en, p.name, p.name_en "
    "FROM public.translation_term_cards c "
    "JOIN public.translation_term_words w ON w.card_id = c.id "
    "LEFT JOIN public.condition_definitions d ON d.id = c.condition_definition_id AND d.is_active "
    "LEFT JOIN public.products p ON p.id = c.product_id AND p.is_active "
    "  AND (p.tenant_id IS NULL OR p.tenant_id = :tenant_id) "
    "WHERE c.status = 'approved' AND w.card_status = 'approved' "
    "  AND (c.tenant_id IS NULL OR c.tenant_id = :tenant_id) "
    "  AND (w.tenant_id IS NULL OR w.tenant_id = :tenant_id) "
    "ORDER BY c.id, w.id"
)
_SELECT_MASTER_NAMES = sql_text(
    "SELECT 'product', name, name_en FROM public.products "
    "WHERE is_active AND (tenant_id IS NULL OR tenant_id = :tenant_id) "
    "UNION ALL SELECT 'series', name_ja, name_en FROM public.tcg_series_master WHERE is_active "
    "UNION ALL SELECT 'condition', name, name_en FROM public.condition_definitions WHERE is_active "
    "UNION ALL SELECT 'unit', name_ja, name_en FROM public.line_units "
    "WHERE is_active AND (tenant_id IS NULL OR tenant_id = :tenant_id)"
)


def _card_terms(rows: Sequence, target_language: str) -> list[CardTerm]:
    """訳す先の言葉を決める。つないだ先が使用中でない・名前が空・正式な語が無いカードは使わない。"""
    officials: dict[int, str] = {}
    for card_id, _, _, _, _, lang, role, word, *_ in rows:
        if role == "official" and lang in (target_language, "both"):
            officials[card_id] = word
    terms: list[CardTerm] = []
    for card_id, tenant_id, kind, condition_id, product_id, _, _, word, d_ja, d_en, p_ja, p_en in rows:
        if condition_id is not None:
            target = d_ja if target_language == "ja" else d_en
        elif product_id is not None:
            target = p_ja if target_language == "ja" else p_en
        else:
            target = officials.get(card_id)
        if _one_line(target):
            terms.append(CardTerm(card_id, tenant_id, kind, word, target))
    return terms


async def load_terms_block(db: AsyncSession, tenant_id: int, text: str, target_language: str) -> str:
    """翻訳の AI へ渡す用語の文字を返す。当たる語が無い時と、訳す先が ja でも en でもない時は空文字。

    読めなかった時は例外をそのまま上へ渡す（黙って「語なし」にしない）。
    """
    language = re.split(r"[-_]", target_language.strip().lower(), maxsplit=1)[0]  # "ja-JP" は ja
    if language not in _TARGET_LANGUAGES:
        return ""
    params = {"tenant_id": tenant_id}
    card_rows = (await db.execute(_SELECT_CARD_WORDS, params)).fetchall()
    master_rows = (await db.execute(_SELECT_MASTER_NAMES, params)).fetchall()
    return build_terms_block(
        tenant_id,
        text,
        language,
        _card_terms(card_rows, language),
        [MasterName(row[0], row[1], row[2]) for row in master_rows],
    )


__all__ = ["CardTerm", "MAX_TERMS", "MasterName", "build_terms_block", "load_terms_block", "normalize_term"]
