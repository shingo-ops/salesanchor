"""報酬の設定の形と、1行の報酬の計算（設計 docs/handoff/compensation-page/design.md §4-3）。DB は読まない。

- 役は6つ、基準は `sales`（請求の円）と `gross`（粗利 + 還付）の2つ。
- 1行の報酬 = 固定 + floor(基準額 × 率)。基準額がマイナスなら率の分は0円。計算は Decimal だけで行う。
- 画面に初めて出す値の受注（order）の 0 は、今の既定 10% からの意図した変更（2027-01-01 の PO の決定）。
"""
from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_FLOOR, Decimal
from typing import Any

SALES_ACQUIRED = "sales_acquired"
SALES_CURRENT = "sales_current"
ORDER = "order"
PURCHASE = "purchase"
SHIP = "ship"
TROUBLE = "trouble"

ROLES: tuple[str, ...] = (SALES_ACQUIRED, SALES_CURRENT, ORDER, PURCHASE, SHIP, TROUBLE)
SALES_ROLES: tuple[str, ...] = (SALES_ACQUIRED, SALES_CURRENT)
# 粗利から引く役（営業の2つと受注は引かない）
DEDUCTED_ROLES: tuple[str, ...] = (SHIP, PURCHASE, TROUBLE)

BASIS_SALES = "sales"
BASIS_GROSS = "gross"
BASES: tuple[str, ...] = (BASIS_SALES, BASIS_GROSS)

DEFAULT_RATES: dict[str, dict[str, Any]] = {
    SALES_ACQUIRED: {"fixed": 0, "basis": BASIS_GROSS, "rate": "0.10"},
    SALES_CURRENT: {"fixed": 0, "basis": BASIS_GROSS, "rate": "0.10"},
    ORDER: {"fixed": 0, "basis": BASIS_GROSS, "rate": "0"},
    PURCHASE: {"fixed": 100, "basis": BASIS_GROSS, "rate": "0"},
    SHIP: {"fixed": 200, "basis": BASIS_GROSS, "rate": "0"},
    TROUBLE: {"fixed": 500, "basis": BASIS_GROSS, "rate": "0"},
}


@dataclass(frozen=True)
class Rule:
    fixed: Decimal
    basis: str
    rate: Decimal

    @property
    def is_zero(self) -> bool:
        return self.fixed == 0 and self.rate == 0


@dataclass(frozen=True)
class SettingVersion:
    id: int
    effective_from: datetime
    rules: Mapping[str, Rule]
    include_tax_refund: bool


def parse_rates(raw: Any) -> dict[str, Rule]:
    """DB の rates（JSONB。SQLite の試験では文字列）を役ごとの Rule にする。無い役は固定0・率0。"""
    if isinstance(raw, str):
        raw = json.loads(raw)
    rules = {}
    for role in ROLES:
        value = (raw or {}).get(role) or {}
        rules[role] = Rule(
            fixed=Decimal(str(value.get("fixed") or 0)),
            basis=value.get("basis") or BASIS_GROSS,
            rate=Decimal(str(value.get("rate") or 0)),
        )
    return rules


def pick_version(versions: Iterable[SettingVersion], at: datetime) -> SettingVersion | None:
    """at の時に有効だった設定（effective_from <= at の最新。同じ時刻は id の大きい方）。無ければ None。"""
    active = [v for v in versions if v.effective_from <= at]
    return max(active, key=lambda v: (v.effective_from, v.id)) if active else None


def floor_yen(value: Decimal) -> Decimal:
    return value.to_integral_value(rounding=ROUND_FLOOR)


def basis_amount(
    basis: str, billed: Decimal | None, gross: Decimal | None, tax_refund: Decimal | None, include_tax_refund: bool,
) -> Decimal | None:
    """基準額（円）。gross は、設定の版が還付を含める時だけ還付を足す。円未満は切り捨てる。"""
    if basis == BASIS_SALES:
        return None if billed is None else floor_yen(billed)
    if gross is None:
        return None
    refund = (tax_refund or Decimal(0)) if include_tax_refund else Decimal(0)
    return floor_yen(gross + refund)


def line_amount(rule: Rule, base: Decimal | None) -> Decimal:
    """1行の報酬 = 固定 + floor(基準額 × 率)。基準額が空かマイナスなら率の分は0円。"""
    rate_part = Decimal(0) if base is None or base <= 0 else floor_yen(base * rule.rate)
    return rule.fixed + rate_part


def deductible(rule: Rule, billed: Decimal | None) -> Decimal:
    """粗利から引く分（固定の分と、売上が基準の率の分）。粗利が基準の率は引かない（引くと循環するため）。"""
    rate = rule.rate if rule.basis == BASIS_SALES else Decimal(0)
    return line_amount(Rule(rule.fixed, BASIS_SALES, rate), billed)
