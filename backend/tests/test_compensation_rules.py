"""報酬の設定の形と1行の計算（compensation_rules）の試験。DB を使わない。期待の数は数字で書く。"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.services import compensation_rules as rules


def _rule(fixed=0, basis="gross", rate="0") -> rules.Rule:
    return rules.Rule(Decimal(fixed), basis, Decimal(rate))


def test_default_rates_are_the_first_values():
    parsed = rules.parse_rates(rules.DEFAULT_RATES)
    assert tuple(parsed) == ("sales_acquired", "sales_current", "order", "purchase", "ship", "trouble")
    assert parsed["sales_acquired"] == _rule(0, "gross", "0.10") == parsed["sales_current"]
    assert parsed["order"] == _rule(0, "gross", "0")
    assert [parsed[r].fixed for r in ("purchase", "ship", "trouble")] == [100, 200, 500]


def test_parse_rates_reads_a_json_string():
    assert rules.parse_rates('{"ship": {"fixed": 7, "basis": "sales", "rate": "0.5"}}')["ship"] == _rule(7, "sales", "0.5")


@pytest.mark.parametrize(
    ("fixed", "rate", "base", "expected"),
    [
        (100, "0.10", "3000", 400),  # 100 + floor(3000×0.10)
        (0, "0.10", "3009", 300),  # floor(300.9)
        (100, "0.10", "-3000", 100),  # マイナスは率の分が0
        (100, "0.10", None, 100),
        (0, "0", "3000", 0),
    ],
)
def test_line_amount(fixed, rate, base, expected):
    assert rules.line_amount(_rule(fixed, "gross", rate), None if base is None else Decimal(base)) == expected


def test_deductible_takes_the_rate_only_for_the_sales_basis():
    billed = Decimal("6000")
    assert rules.deductible(_rule(200, "gross", "0.10"), billed) == 200
    assert rules.deductible(_rule(200, "sales", "0.01"), billed) == 260  # 200 + floor(6000×0.01)


@pytest.mark.parametrize(
    ("basis", "include", "expected"),
    [("sales", True, 6000), ("gross", True, 3272), ("gross", False, 3000)],
)
def test_basis_amount(basis, include, expected):
    assert rules.basis_amount(basis, Decimal("6000"), Decimal("3000"), Decimal("272"), include) == expected


def test_basis_amount_is_floored_to_yen():
    assert rules.basis_amount("gross", None, Decimal("-0.5"), Decimal(0), True) == -1


def test_pick_version_takes_the_latest_effective_one_and_the_larger_id_on_a_tie():
    def version(version_id: int, day: int) -> rules.SettingVersion:
        return rules.SettingVersion(version_id, datetime(2026, 1, day, tzinfo=timezone.utc), {}, True)

    versions = [version(3, 10), version(1, 1), version(2, 10), version(4, 20)]
    assert rules.pick_version(versions, datetime(2026, 1, 15, tzinfo=timezone.utc)).id == 3
    assert rules.pick_version(versions, datetime(2026, 1, 1, tzinfo=timezone.utc)).id == 1
    assert rules.pick_version(versions, datetime(2025, 12, 31, tzinfo=timezone.utc)) is None
