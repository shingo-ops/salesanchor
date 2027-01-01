"""還付の見込み（tax_refund）の試験。DB を使わない。期待の数は数字で書く。"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.services.tax_refund import RefundPart, order_tax_refund, partial_ratio

TEN = Decimal(10)


@pytest.mark.parametrize(
    ("day", "ratio"),
    [
        (date(2023, 9, 30), "1"), (date(2023, 10, 1), "0.80"), (date(2026, 9, 30), "0.80"),
        (date(2026, 10, 1), "0.70"), (date(2028, 9, 30), "0.70"), (date(2028, 10, 1), "0.50"),
        (date(2030, 9, 30), "0.50"), (date(2030, 10, 1), "0.30"), (date(2031, 9, 30), "0.30"),
        (date(2031, 10, 1), "0"),
    ],
)
def test_partial_ratio_changes_on_the_legal_days(day, ratio):
    assert partial_ratio(day) == Decimal(ratio)


def _refund(parts, day=date(2026, 6, 5), rate=TEN):
    return order_tax_refund(parts, rate_percent=rate, day=day)


def test_tax_included_and_excluded():
    assert _refund([RefundPart(Decimal(3000))]) == 272  # floor(3000×10÷110)
    assert _refund([RefundPart(Decimal(3000), price_excludes_tax=True)]) == 300  # 3000×10÷100


def test_partial_supplier_uses_the_ratio_of_the_day():
    assert _refund([RefundPart(Decimal(3000), partial_refund=True)]) == 218  # floor(272.7…×0.8)
    assert _refund([RefundPart(Decimal(3000), partial_refund=True)], day=date(2026, 10, 2)) == 190  # ×0.7


def test_floors_once_per_order():
    # 105円3行: 1行ずつ切り捨てると 9+9+9=27。合計してから1回だけ切り捨てると floor(28.63…)=28
    assert _refund([RefundPart(Decimal(105)) for _ in range(3)]) == 28


def test_exact_value_is_not_lowered_by_the_division():
    assert _refund([RefundPart(Decimal(110)) for _ in range(3)]) == 30
    assert _refund([RefundPart(Decimal(36)), RefundPart(Decimal(36)), RefundPart(Decimal(38))]) == 10
