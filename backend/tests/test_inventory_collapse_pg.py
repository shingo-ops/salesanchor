# ruff: noqa: F811
"""在庫表で同じ物を1行にまとめる（inventory-collapse-same-item 便3）の PostgreSQL 試験。値はすべて架空。

部屋と行の作り方は test_inventory_sources_pg.py と同じ。受け口 GET /inventory を本物の DB に対して叩く。
"""
from __future__ import annotations

import os

import pytest

from app.services.inventory_aggregation import AggregationOffer, AggregationRule, _pick_best_offer
from tests.test_inventory_distribution_rows_pg import SCHEMA, _add_job, _add_row, _set_supplier
from tests.test_inventory_sources_pg import _get, _own
from tests.test_inventory_sources_pg import ids as ids  # noqa: F401  fixture
from tests.test_inventory_sources_pg import mixed as mixed  # noqa: F401  fixture
from tests.test_inventory_sources_pg import pg as pg  # noqa: F401  fixture
from tests.test_inventory_sources_pg import v102 as v102  # noqa: F401  fixture

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")


def _offer(env, supplier: str, price: int, qty: int | None = 1, *, product_id: int | None = None,
           unit: str = "Box", bundle: int | None = None) -> str:
    """仕入元の行を1つ足して row_key（analysis_results の id）を返す。"""
    job = _add_job(env.pg, 1)
    _set_supplier(env.pg, job, supplier)
    result_id = _add_row(env.pg, job, product_id or env.ids.p1, env.ids.box, unit=unit, price=price, qty=qty)
    if bundle is not None:
        with env.pg[0].cursor() as cur:
            cur.execute(f"UPDATE {SCHEMA}.analysis_results SET bundle_size = %s WHERE id = %s", (bundle, result_id))
    return result_id


def _keys(body: dict) -> list[str]:
    return [r["id"] for r in body["items"]]


# K2 と総数
def test_cheapest_leaves_one_row_of_the_same_item(mixed):
    cheap = _offer(mixed, "甲提供者", 100)
    _offer(mixed, "乙提供者", 200)
    _offer(mixed, "丙提供者", 300)
    body = _get(mixed, collapse="cheapest")
    assert body["total"] == 1 and _keys(body) == [cheap]
    for params in ({}, {"collapse": "none"}):
        body = _get(mixed, **params)
        assert body["total"] == 3 and len(body["items"]) == 3


def test_total_and_pages_count_the_collapsed_rows(mixed):
    for i, price in enumerate((100, 200)):
        _offer(mixed, f"甲{i}", price)
        _offer(mixed, f"乙{i}", price, product_id=mixed.ids.p2)
    first = _get(mixed, collapse="cheapest", per_page=1)
    second = _get(mixed, collapse="cheapest", per_page=1, page=2)
    assert first["total"] == second["total"] == 2
    assert len(first["items"]) == len(second["items"]) == 1
    assert _keys(first) != _keys(second)


# K3: _pick_best_offer と同じ行を選ぶ（値段, 数量）。数量が空の行は Python に 0 を渡す
_K3_CASES = [
    ([(100, 1), (150, 10)], 100, 0),
    ([(100, 1), (300, 10)], 100, 0),
    ([(100, 1), (150, 4)], 100, 5),
    ([(100, 1), (150, 6)], 100, 5),
    ([(100, 1), (200, 10)], 100, 0),
    ([(100, 2), (100, 7), (120, 3)], 0, 0),
    ([(100, 2), (100, 7), (150, 30)], 100, 0),
    ([(100, None), (150, 3)], 100, 0),
    ([(100, 5), (150, None)], 100, 0),
    ([(100, None), (110, None), (120, 1)], 100, 0),
    ([(100, 1), (110, 9), (120, 9)], 100, 0),
    ([(100, 3), (110, 3)], 100, 0),
    ([(200, 8), (100, 1), (150, 8)], 50, 0),
]


def test_balanced_picks_the_same_row_as_pick_best_offer(mixed):
    for case, (offers, _price_diff, _qty_diff) in enumerate(_K3_CASES):
        for i, (price, qty) in enumerate(offers):
            _offer(mixed, f"仕入{case}-{i}", price, qty, bundle=case + 2)  # セット数で通りを分ける
    for case, (offers, price_diff, qty_diff) in enumerate(_K3_CASES):
        body = _get(mixed, collapse="balanced", collapse_price_diff=price_diff, collapse_qty_diff=qty_diff, per_page=200)
        assert body["total"] == len(_K3_CASES)
        (row,) = [r for r in body["items"] if r["bundle_size"] == case + 2]
        python_offers = [
            (i, AggregationOffer(
                row_id=i, product_id=1, supplier_id=i, supplier_name=f"仕入{case}-{i}", series="s",
                condition="Sealed box", quantity=qty or 0, unit_price=price, status="In Stock"))
            for i, (price, qty) in enumerate(offers)
        ]
        rule = AggregationRule(condition="Sealed box", price_tolerance=price_diff, stock_tolerance=qty_diff)
        expected = _pick_best_offer(python_offers, rule)[0]
        assert (row["unit_price"], row["quantity"] or 0) == (expected.unit_price, expected.quantity), case


# K4
def test_different_unit_or_set_size_stays_separate(mixed):
    keys = [
        _offer(mixed, "甲", 100),
        _offer(mixed, "乙", 200, unit="Pack"),
        _offer(mixed, "丙", 300, bundle=10),
    ]
    body = _get(mixed, collapse="cheapest")
    assert body["total"] == 3 and sorted(_keys(body)) == sorted(keys)


# K7
def test_own_row_is_kept_or_dropped_by_the_setting(mixed):
    cheap = _offer(mixed, "甲", 100, 5)
    own = f"own-{_own(mixed, mixed.ids.p1, physical=2, price=200, unit='Box')}"
    for method in ("cheapest", "balanced"):
        assert sorted(_keys(_get(mixed, collapse=method))) == sorted([cheap, own])  # 省略時は true
        assert _keys(_get(mixed, collapse=method, collapse_show_own="false")) == [cheap]


def test_own_row_wins_a_tie_with_the_same_price_and_quantity(mixed):
    _offer(mixed, "甲", 100, 5)
    own = f"own-{_own(mixed, mixed.ids.p1, physical=5, price=100, unit='Box')}"
    body = _get(mixed, collapse="cheapest", collapse_show_own="false")
    assert _keys(body) == [own] and body["total"] == 1


def test_own_row_without_price_follows_the_setting(mixed):
    cheap = _offer(mixed, "甲", 100, 5)
    own = f"own-{_own(mixed, mixed.ids.p1, price=None, unit='Box')}"
    assert sorted(_keys(_get(mixed, collapse="cheapest", collapse_show_own="true"))) == sorted([cheap, own])
    assert _keys(_get(mixed, collapse="cheapest", collapse_show_own="false")) == [cheap]


# K8
def test_none_is_the_same_as_omitting_collapse(mixed):
    _offer(mixed, "甲", 100, 1)
    _offer(mixed, "乙", 200, 9)
    _offer(mixed, "丙", 150, 3, product_id=mixed.ids.p2)
    _own(mixed, mixed.ids.p1, price=None, unit="Box")

    def _view(body: dict):
        return body["total"], [(r["id"], r["badge_cheapest"], r["badge_most_stock"]) for r in body["items"]]

    assert _view(_get(mixed, collapse="none")) == _view(_get(mixed))


# K9
def test_badges_are_compared_within_the_same_set_size(mixed):
    single_cheap = _offer(mixed, "甲", 100, 1)
    single_stock = _offer(mixed, "乙", 200, 5)
    set_cheap = _offer(mixed, "丙", 1000, 1, bundle=10)
    set_stock = _offer(mixed, "丁", 2000, 5, bundle=10)
    by_id = {r["id"]: r for r in _get(mixed)["items"]}
    assert {k for k, r in by_id.items() if r["badge_cheapest"]} == {single_cheap, set_cheap}
    assert {k for k, r in by_id.items() if r["badge_most_stock"]} == {single_stock, set_stock}


@pytest.mark.parametrize("params", [
    {"collapse": "x"}, {"collapse_price_diff": 10_000_001}, {"collapse_qty_diff": -1},
])
def test_rejects_out_of_range_query_values(mixed, params):
    with pytest.raises(AssertionError, match="422|detail"):
        _get(mixed, **params)
