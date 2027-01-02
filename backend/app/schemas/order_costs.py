"""注文の費用（決済手数料・仕入れ送料・発送送料）の入力と応答の型。設計 compensation-page §4-5。"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

# 円は整数で受け取る（列の桁に収まる上限）
MAX_YEN = 9_999_999_999


class OrderCostsUpdate(BaseModel):
    """`PATCH /orders/{id}/costs`。送った欄だけを直す。空（null）は受け付けない。"""

    model_config = ConfigDict(extra="forbid")
    payment_fee: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    purchase_shipping: int | None = Field(default=None, ge=0, le=MAX_YEN)
    shipping_fee: int | None = Field(default=None, ge=0, le=MAX_YEN)

    @model_validator(mode="before")
    @classmethod
    def _refuse_null(cls, values: Any) -> Any:
        if isinstance(values, dict) and any(value is None for value in values.values()):
            raise ValueError("order_cost_required")
        return values


class OrderCostsResponse(BaseModel):
    order_id: int
    payment_fee: Decimal | None
    payment_fee_currency: str | None
    purchase_shipping: Decimal | None
    shipping_fee: Decimal | None  # 今の値（円）
    shipping_fee_confirmed: bool
    missing_costs: list[str]
