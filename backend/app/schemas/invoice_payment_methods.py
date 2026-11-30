"""請求書に載せる振込先（銀行・Wise）の型（ADR-1061 便2-2c3。design.md §3-4f）。名前は DB の列名と同じ。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

PaymentRegion = Literal["domestic", "overseas"]
PaymentMethodType = Literal["bank", "wise"]


class BankDetail(BaseModel):
    account_holder: str | None = Field(default=None, max_length=500)
    bank_name: str | None = Field(default=None, max_length=500)
    bank_branch: str | None = Field(default=None, max_length=500)
    bank_account_type: str | None = Field(default=None, max_length=200)
    bank_account_number: str | None = Field(default=None, max_length=100)
    swift_code: str | None = Field(default=None, max_length=50)
    bank_address: str | None = Field(default=None, max_length=5000)


class WiseDetail(BaseModel):
    account_holder: str | None = Field(default=None, max_length=500)
    wise_currency: str | None = Field(default=None, max_length=10)
    wise_email: str | None = Field(default=None, max_length=1000)
    iban: str | None = Field(default=None, max_length=100)
    swift_bic: str | None = Field(default=None, max_length=50)
    bank_name: str | None = Field(default=None, max_length=500)
    bank_address: str | None = Field(default=None, max_length=5000)
    note: str | None = Field(default=None, max_length=5000)


class PaymentMethodBody(BaseModel):
    """POST・PUT の本文。入れ物は method_type と同じ名前の1つだけ。"""

    region: PaymentRegion
    method_type: PaymentMethodType
    display_name: str | None = Field(default=None, max_length=500)
    sort_order: int = Field(default=0, ge=-1_000_000, le=1_000_000)
    is_active: bool = True
    bank: BankDetail | None = None
    wise: WiseDetail | None = None


class PaymentMethodResponse(BaseModel):
    id: int
    region: PaymentRegion
    method_type: PaymentMethodType
    display_name: str
    sort_order: int
    is_active: bool
    updated_at: datetime
    bank: BankDetail | None = None
    wise: WiseDetail | None = None
