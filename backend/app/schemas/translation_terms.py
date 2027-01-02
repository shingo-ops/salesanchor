"""ADR-1101: 翻訳の用語カードの受け口の入れ物（design.md §2-2）。"""

from __future__ import annotations

import unicodedata
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

from app.services.translation_terms import normalize_term

MAX_WORDS = 20
MAX_WORD_LENGTH = 100
MAX_NOTE_LENGTH = 200
_MAX_INT = 2147483647

Kind = Literal["name", "state"]
Lang = Literal["ja", "en", "both"]
Role = Literal["official", "alias"]
CardStatus = Literal["candidate", "approved", "rejected", "removed"]
ShareStatus = Literal["none", "requested", "approved", "rejected"]


def _has_control_char(value: str) -> bool:
    return any(unicodedata.category(char) in ("Cc", "Cs") for char in value)


class TermWordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lang: Lang
    role: Role
    word: str

    @field_validator("word")
    @classmethod
    def _check_word(cls, value: str) -> str:
        word = value.strip()  # U+00A0 などの特殊な空白も落ちる
        if not word or len(word) > MAX_WORD_LENGTH:
            raise ValueError("語は1〜100字で入れてください")
        if _has_control_char(word):
            raise ValueError("語に制御文字は使えません")
        norm = normalize_term(word)
        if len(norm) < 2 or not any(char.isalpha() for char in norm):
            raise ValueError("語は2文字以上で、文字を1つ以上含めてください")
        return word


class TermCardIn(BaseModel):
    """案を出す時と、直す時の中身。"""

    model_config = ConfigDict(extra="forbid")

    kind: Kind
    condition_definition_id: int | None = Field(default=None, ge=1, le=_MAX_INT)
    product_id: int | None = Field(default=None, ge=1, le=_MAX_INT)
    note: str | None = None
    words: list[TermWordIn] = Field(min_length=1, max_length=MAX_WORDS)

    @field_validator("note")
    @classmethod
    def _check_note(cls, value: str | None) -> str | None:
        note = (value or "").strip()
        if not note:
            return None
        if len(note) > MAX_NOTE_LENGTH:
            raise ValueError("メモは200字以内で入れてください")
        if _has_control_char(note):
            raise ValueError("メモに制御文字は使えません")
        return note


class TermExpectedIn(BaseModel):
    """認める時に、呼ぶ側が見ていた updated_at を渡す。"""

    model_config = ConfigDict(extra="forbid")

    expected_updated_at: AwareDatetime


class TermWordOut(BaseModel):
    id: int
    lang: Lang
    role: Role
    word: str


class TermCardOut(BaseModel):
    id: int
    scope: Literal["company", "shared"]
    kind: Kind
    status: CardStatus
    share_status: ShareStatus | None
    note: str | None
    condition_definition_id: int | None
    product_id: int | None
    master_ja: str | None
    master_en: str | None
    master_inactive: bool
    words: list[TermWordOut]
    created_at: datetime
    decided_at: datetime | None
    updated_at: datetime


class TermCardListOut(BaseModel):
    items: list[TermCardOut]
    total: int


class TermMasterOptionOut(BaseModel):
    """用語をつなぐ相手の候補（状態の定義か商品）。"""

    id: int = Field(description="状態の定義か商品の番号")
    name_ja: str = Field(description="マスタの日本語の名前")
    name_en: str | None = Field(description="マスタの英語の名前（無ければ null）")


class TermMasterOptionListOut(BaseModel):
    items: list[TermMasterOptionOut] = Field(description="名前・番号の順で最大50件")


class TermProposalWordOut(BaseModel):
    lang: Lang
    role: Role
    word: str


class TermProposalOut(BaseModel):
    """運営が提案を確かめる時の中身。会社・人・メモは持たせない（design.md §4 G19）。"""

    card_id: int
    kind: Kind
    condition_definition_id: int | None
    product_id: int | None
    master_ja: str | None
    master_en: str | None
    words: list[TermProposalWordOut]
    updated_at: datetime


class TermProposalListOut(BaseModel):
    items: list[TermProposalOut]
    total: int


class OutboundMonthOut(BaseModel):
    month: str = Field(description="日本時間の月（例 2027-01）")
    sent: int = Field(description="送った訳の数")
    edited_rate: float | None = Field(description="手直し率（0から1）。件数が下限未満なら null")
    changed_ratio: float | None = Field(
        description="直した量（0から1）。件数が下限未満、または手直しが0件なら null"
    )
    confirm_seconds: int | None = Field(description="確認の時間の真ん中の値（秒）。件数が下限未満なら null")


class OutboundStatsOut(BaseModel):
    min_count: int = Field(description="割合と時間を出す件数の下限")
    months: list[OutboundMonthOut] = Field(description="新しい月が先。1件も無い月は入れない")


class TermProposalDecisionOut(BaseModel):
    card_id: int
    share_status: Literal["approved", "rejected"]
    shared_card_id: int | None
