"""仕入れ代金の消費税の還付の見込み（設計 compensation-page §4-4）。DB は読まない。

対象は仕入れ代金だけ。税込みは 払い×税率÷(100+税率)、税抜きの印がある仕入先は 払い×税率÷100。
「一部だけ戻る」印の仕入先は、仕入れ日の割合を掛ける（印の無い仕入先と、仕入先の分からない分は100%）。
注文ごとに合計してから、円未満を1回だけ切り捨てる。

割合の根拠は、国税庁の令和8年度改正の資料。30% と 0% の期間は民間の解説だけで確かめた。
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_FLOOR, Decimal

# (この日から, 戻る割合)。新しい順。最初の日より前は 100%
PARTIAL_REFUND_RATIOS: tuple[tuple[date, Decimal], ...] = (
    (date(2031, 10, 1), Decimal("0")),
    (date(2030, 10, 1), Decimal("0.30")),
    (date(2028, 10, 1), Decimal("0.50")),
    (date(2026, 10, 1), Decimal("0.70")),
    (date(2023, 10, 1), Decimal("0.80")),
)


@dataclass(frozen=True)
class RefundPart:
    """割り当て1行の分。"""

    subtotal: Decimal
    price_excludes_tax: bool = False
    partial_refund: bool = False


def partial_ratio(day: date) -> Decimal:
    return next((ratio for start, ratio in PARTIAL_REFUND_RATIOS if day >= start), Decimal(1))


def order_tax_refund(parts: Iterable[RefundPart], *, rate_percent: Decimal, day: date) -> Decimal:
    """注文1件の還付（円）。rate_percent と割合は day（仕入れを確定した日）のもの。"""
    ratio = partial_ratio(day)
    total = Decimal(0)
    for part in parts:
        base = Decimal(100) if part.price_excludes_tax else Decimal(100) + rate_percent
        refund = Decimal(part.subtotal) * rate_percent / base
        total += refund * ratio if part.partial_refund else refund
    # 割り切れない割り算の末尾の誤差で1円下がらないよう、小数9桁に丸めてから切り捨てる
    return total.quantize(Decimal("0.000000001")).to_integral_value(rounding=ROUND_FLOOR)
