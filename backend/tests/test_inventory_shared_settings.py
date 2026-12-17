"""テナント共有の在庫表設定の入力契約。"""

import pytest
from pydantic import ValidationError

from app.schemas.inventory_settings import InventoryCustomCondition, InventorySharedSettings


def condition(**overrides):
    values = {"id": "condition-1", "name": "Current offers", "price_min": 100}
    values.update(overrides)
    return InventoryCustomCondition(**values)


def test_accepts_a_partial_condition_and_trims_its_name():
    result = condition(name="  Current offers  ")
    assert result.name == "Current offers"


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": "   "},
        {"price_min": None, "conditions": []},
        {"price_min": 200, "price_max": 100},
        {"qty_min": 2, "qty_max": 1},
        {"sort_field": "not-a-sort", "sort_dir": "asc"},
        {"sort_field": "name", "sort_dir": None},
    ],
)
def test_rejects_invalid_condition(overrides):
    with pytest.raises(ValidationError):
        condition(**overrides)


def test_rejects_unknown_or_duplicate_hidden_columns():
    with pytest.raises(ValidationError):
        InventorySharedSettings(hidden_columns=["unknown"])
    with pytest.raises(ValidationError):
        InventorySharedSettings(hidden_columns=["mark", "mark"])


def test_rejects_more_than_six_conditions():
    with pytest.raises(ValidationError):
        InventorySharedSettings(
            custom_conditions=[condition(id=f"condition-{index}") for index in range(7)],
        )
