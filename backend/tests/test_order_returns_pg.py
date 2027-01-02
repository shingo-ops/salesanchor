# ruff: noqa: F811
"""返品の検品（order-returns 便4a）の PostgreSQL 試験。値はすべて架空。

土台は test_order_flow_pg と同じ使い捨て DB。発行 → 入金 → 確定 → 発送まで本物の受け口で進め、
トラブルにした注文から始める。設計: docs/handoff/order-returns/design.md。
"""
from __future__ import annotations

import os
from datetime import date
from decimal import Decimal

import pytest

from app.services import own_inventory_svc
from tests.test_item_candidates_pg import OTHER, TID, _scalar, _sql, feed
from tests.test_item_candidates_pg import world as world  # noqa: F401  fixture
from tests.test_item_candidates_pg import world_template as world_template  # noqa: F401  fixture
from tests.test_item_sources_pg import _item
from tests.test_order_flow_pg import PERMS as FLOW_PERMS
from tests.test_order_flow_pg import (
    api,
    assert_no_drift,
    issued,
    manual,
    manual_own,
    order_of,
    own_item,
    pay,
    ready_to_ship,
    run,
    ship,
    view,
)
from tests.test_order_sales_pg import (
    at,
    channel_margin,
    inbound_lead,
    make,
    monthly,
    revenue_summary,
    row_of,
    sales_list,
    summary,
    today,
)

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

S = f"tenant_{TID}"
PERMS = FLOW_PERMS | {"orders.create"}
NO_COST = PERMS - {"orders.view_cost"}


# ---------------------------------------------------------------------------
# 道具
# ---------------------------------------------------------------------------


@pytest.fixture
def env(world):
    # 土台の public は状態と単位の正本が本番の名前になっていないので、読む分だけそろえる
    # （本番は line_conditions が実表。単位は 'Box'・'Pack' を足す）
    _sql(world, "ALTER TABLE public.conditions ADD COLUMN IF NOT EXISTS tenant_id INTEGER")
    _sql(world, "CREATE VIEW public.line_conditions AS SELECT * FROM public.conditions")
    _sql(world, "INSERT INTO public.units (code, canonical, kubun, is_active) VALUES "
                "('RT0001','Box','箱系',TRUE), ('RT0002','Pack','パック系',TRUE)")
    # 土台の public.tenant_settings は報酬の移行を流していないので、集計が読む列だけ足す
    _sql(world, "ALTER TABLE public.tenant_settings ADD COLUMN IF NOT EXISTS "
                "receives_tax_refund BOOLEAN NOT NULL DEFAULT TRUE")
    world.manual = {}
    yield world
    assert_no_drift(world)


def trouble(env, order_id: int) -> None:
    api(env, "POST", f"/orders/{order_id}/trouble", {"reason": "架空の返品"}, perms=PERMS)


def troubled(env, items: list) -> int:
    """発送済みでトラブルの注文を1件作り、番号を返す。"""
    order_id = ready_to_ship(env, items).order_id
    ship(env, order_id)
    trouble(env, order_id)
    return order_id


def read(env, order_id: int, **kw) -> dict:
    return api(env, "GET", f"/orders/{order_id}/returns", **{"perms": PERMS, **kw})


def allocation_ids(env, order_id: int) -> list[int]:
    return [a["allocation_id"] for a in read(env, order_id)["allocations"]]


def line(allocation_id: int, disposition: str | None = "as_is", quantity: int | None = 1, **over) -> dict:
    return {"allocation_id": allocation_id, "disposition": disposition, "quantity": quantity, **over}


def body(env, order_id: int, lines: tuple, seen: int | None = None) -> dict:
    if seen is None:
        seen = _scalar(
            env,
            f"SELECT COUNT(*) FROM {S}.order_item_returns r JOIN {S}.order_item_allocations a ON a.id = r.allocation_id "
            f"JOIN {S}.order_items i ON i.id = a.order_item_id WHERE i.order_id = %s",
            (order_id,),
        )
    return {"seen_count": seen, "lines": list(lines)}


def save(env, order_id: int, *lines, seen: int | None = None, status: int = 200, perms=PERMS) -> dict:
    return api(env, "POST", f"/orders/{order_id}/returns", body(env, order_id, lines, seen), status=status,
               perms=perms)


def preview(env, order_id: int, *lines, status: int = 200, perms=PERMS) -> dict:
    return api(env, "POST", f"/orders/{order_id}/returns/preview", body(env, order_id, lines), status=status,
               perms=perms)


def void_return(env, order_id: int, return_id: int, *, status: int = 200, perms=PERMS) -> dict:
    return api(env, "POST", f"/orders/{order_id}/returns/{return_id}/void", status=status, perms=perms)


def records(answer: dict) -> list[dict]:
    return [r for a in answer["allocations"] for r in a["returns"]]


def own_rows(env) -> dict[int, tuple]:
    """自社在庫の全部の行: 番号 → (状態, 単位, まとめの数, 手持ち, 取り置き, 単価, 販売の状態)。"""
    return {
        r[0]: r[1:] for r in _sql(
            env,
            f"SELECT id, condition, unit, bundle_size, physical_qty, reserved_qty, unit_price, status "
            f"FROM {S}.own_inventory ORDER BY id",
        )
    }


def state(env) -> tuple:
    return (
        own_rows(env),
        _sql(env, f"SELECT * FROM {S}.order_item_returns ORDER BY id"),
        _scalar(env, f"SELECT COUNT(*) FROM {S}.audit_logs"),
    )


def new_rows(env, before: dict) -> list[tuple]:
    return [row for own_id, row in own_rows(env).items() if own_id not in before]


def tax_excluded(env, supplier_id: int) -> None:
    _sql(env, f"INSERT INTO {S}.tenant_supplier_tax_settings (tenant_id, supplier_id, price_excludes_tax) "
              "VALUES (%s,%s,TRUE)", (TID, supplier_id))


def feed_item(env, *, price: int = 1000, quantity: int = 3, unit: str = "Box", bundle: int | None = None,
              supplier: str = "甲の架空提供者", excluded: bool = False) -> dict:
    row = feed(env, env.ids.p1, supplier=supplier, price=price, unit=unit, bundle=bundle, qty=20)
    if excluded:
        tax_excluded(env, row.supplier_id)
    over = {"bundle_size": bundle} if bundle else {}
    return _item(env, env.ids.p1, [{"row_id": row.row_id, "quantity": quantity}], quantity=quantity, price=2000,
                 **over)


def bundle_order(env, *, cost: int = 1200, quantity: int = 2, bundle: int = 12) -> tuple[int, int]:
    order_id = troubled(env, [_item(env, env.ids.p1, [manual(quantity, cost)], quantity=quantity, price=9000,
                                    bundle_size=bundle)])
    return order_id, allocation_ids(env, order_id)[0]


def plain_order(env, quantity: int = 3, cost: int = 1000) -> tuple[int, int]:
    order_id = troubled(env, [_item(env, env.ids.p1, [manual(quantity, cost)], quantity=quantity, price=2000)])
    return order_id, allocation_ids(env, order_id)[0]


def own_order(env, *, physical: int = 10, quantity: int = 3, **own_kw) -> tuple[int, int, int]:
    own_id = manual_own(env, env.ids.p1, physical=physical, **own_kw)
    item = own_item(env, env.ids.p1, own_id, quantity)
    if own_kw.get("bundle"):
        item["bundle_size"] = own_kw["bundle"]
    order_id = troubled(env, [item])
    return order_id, allocation_ids(env, order_id)[0], own_id


def open_financial(env, order_id: int) -> None:
    api(env, "POST", f"/orders/{order_id}/financial", {}, status=201, perms=PERMS)


def money(env, order_id: int) -> tuple[float, float, float, float]:
    """注文1件の (仕入れ代金, 原価の合計, 粗利, 還付の見込みを足した利益)。"""
    answer = api(env, "GET", f"/orders/{order_id}/financial", perms=PERMS)
    return tuple(float(answer[key]) for key in (
        "purchase_cost", "cost_total", "gross_profit", "operating_profit_with_tax_refund"))


def month_money(env, year: int, month: int) -> tuple[float, float, float]:
    """月の集計の (売上, 原価の合計, 粗利)。"""
    answer = monthly(env, year, month)
    return tuple(float(answer[key]) for key in ("revenue_total", "cost_total", "gross_profit_total"))


def ship_on(env, order_id: int, stamp: str) -> None:
    _sql(env, f"UPDATE {S}.orders SET shipped_at = %s WHERE id = %s", (stamp, order_id))


def save_at(env, order_id: int, stamp: str, *lines) -> int:
    """検品して、検品の時刻を直接置く。足した記録の番号（1件目）を返す。"""
    before = {r["id"] for r in records(read(env, order_id))}
    added = sorted(r["id"] for r in records(save(env, order_id, *lines)) if r["id"] not in before)
    for return_id in added:
        _sql(env, f"UPDATE {S}.order_item_returns SET inspected_at = %s WHERE id = %s", (stamp, return_id))
    return added[0]


def void_at(env, order_id: int, return_id: int, stamp: str) -> None:
    void_return(env, order_id, return_id)
    _sql(env, f"UPDATE {S}.order_item_returns SET voided_at = %s WHERE id = %s", (stamp, return_id))


# ---------------------------------------------------------------------------
# k1: 結果の空の行では何も変わらない
# ---------------------------------------------------------------------------


def test_k1_empty_results_change_nothing_and_mixed_lines_move_only_the_selected(env):
    order_id = troubled(env, [
        _item(env, env.ids.p1, [manual(3, 1000)], quantity=3, price=2000),
        _item(env, env.ids.p2, [manual(2, 500)], quantity=2, price=900),
    ])
    first, second = allocation_ids(env, order_id)
    before = state(env)
    empty = (line(first, None, 3, restock_unit=""), line(second, None, None))
    assert save(env, order_id, *empty, status=422)["detail"] == "order_return_empty"
    assert preview(env, order_id, *empty, status=422)["detail"] == "order_return_empty"
    assert state(env) == before

    answer = save(env, order_id, line(first, None, 3, restock_unit=""), line(second, quantity=2, restock_unit=""))
    assert [(r["disposition"], r["quantity"]) for r in records(answer)] == [("as_is", 2)]
    assert [a["remaining_pieces"] for a in answer["allocations"]] == [3, 0]
    assert [(row[3]) for row in new_rows(env, before[0])] == [2]


# ---------------------------------------------------------------------------
# k2: 上限は1個の単位
# ---------------------------------------------------------------------------


def test_k2_limit_counts_pieces_across_bundles_and_loose(env):
    order_id, aid = bundle_order(env)
    ok = (line(aid, quantity=1, is_loose=False, restock_unit=""), line(aid, quantity=12, is_loose=True, restock_unit=""))
    over = (line(aid, quantity=1, is_loose=False, restock_unit=""), line(aid, quantity=13, is_loose=True, restock_unit=""))
    before = state(env)
    assert save(env, order_id, *over, status=409)["detail"] == "order_return_over"
    assert state(env) == before
    assert save(env, order_id, *ok)["allocations"][0]["remaining_pieces"] == 0


def test_k2_limit_holds_across_two_requests_and_counts_discards(env):
    order_id, aid = bundle_order(env)
    save(env, order_id, line(aid, quantity=1, is_loose=False, restock_unit=""))
    assert save(env, order_id, line(aid, quantity=13, is_loose=True, restock_unit=""),
                status=409)["detail"] == "order_return_over"
    save(env, order_id, line(aid, "discard", 1, is_loose=False))
    assert save(env, order_id, line(aid, quantity=1, is_loose=True, restock_unit=""),
                status=409)["detail"] == "order_return_over"


def test_k2_missing_quantity_or_loose_choice_is_refused(env):
    order_id, aid = bundle_order(env)
    assert save(env, order_id, line(aid, quantity=None, is_loose=True),
                status=422)["detail"] == "order_return_quantity_required"
    assert save(env, order_id, line(aid, quantity=1), status=422)["detail"] == "order_return_loose_required"


# ---------------------------------------------------------------------------
# k3: 状態を変えて戻す・行を探す・作る
# ---------------------------------------------------------------------------


def test_k3_changed_condition_adds_only_to_the_chosen_condition(env):
    order_id, aid, own_id = own_order(env, physical=10, quantity=3)
    other = manual_own(env, env.ids.p1, physical=4, condition="Case")
    before = own_rows(env)
    save(env, order_id, line(aid, "changed_condition", 2, restock_condition="Case"))
    after = own_rows(env)
    assert after[own_id] == before[own_id]
    assert after[other][3] == before[other][3] + 2 and set(after) == set(before)

    assert save(env, order_id, line(aid, "changed_condition", 1, restock_condition="架空の状態"),
                status=422)["detail"] == "order_return_condition_invalid"
    assert save(env, order_id, line(aid, "changed_condition", 1),
                status=422)["detail"] == "order_return_condition_invalid"


def test_k3b_sold_out_becomes_active_and_stopped_stays_stopped(env):
    for status, expected in (("sold_out", "active"), ("inactive", "inactive")):
        order_id, aid, own_id = own_order(env, physical=3, quantity=3)
        _sql(env, f"UPDATE {S}.own_inventory SET status = %s WHERE id = %s", (status, own_id))
        before = own_rows(env)
        shown = preview(env, order_id, line(aid, quantity=2))["lines"][0]
        assert (shown["target"], shown["own_inventory_id"], shown["status"]) == ("existing", own_id, status)
        save(env, order_id, line(aid, quantity=2))
        row = own_rows(env)[own_id]
        assert (row[3], row[6]) == (before[own_id][3] + 2, expected)
        _sql(env, f"DELETE FROM {S}.order_item_returns")
        _sql(env, f"UPDATE {S}.own_inventory SET condition = %s WHERE id = %s", (f"used-{own_id}", own_id))


def test_k3b_a_missing_row_is_created(env):
    order_id, aid = plain_order(env, quantity=3, cost=1000)
    before = own_rows(env)
    save(env, order_id, line(aid, quantity=2, restock_unit=""))
    assert new_rows(env, before) == [("Sealed box", None, None, 2, 0, Decimal("1000.00"), "active")]
    save(env, order_id, line(aid, quantity=1, restock_unit=""))
    assert new_rows(env, before) == [("Sealed box", None, None, 3, 0, Decimal("1000.00"), "active")]
    assert _scalar(env, f"SELECT COUNT(*) FROM {S}.audit_logs WHERE table_name = 'own_inventory' "
                        "AND action = 'create'") == 1


# ---------------------------------------------------------------------------
# k4: 「戻さない」
# ---------------------------------------------------------------------------


def test_k4_discard_moves_no_stock(env):
    order_id, aid = plain_order(env)
    ship_on(env, order_id, at("2026-06-10"))
    open_financial(env, order_id)
    before = own_rows(env)
    amounts = (money(env, order_id), monthly(env, 2026, 6), sales_list(env))
    assert amounts[0][:3] == (3000, 3000, 3000)
    answer = save(env, order_id, line(aid, "discard", 2, restock_condition="Case", restock_unit="Box",
                                      note="架空のメモ"))
    _sql(env, f"UPDATE {S}.order_item_returns SET inspected_at = %s", (at("2026-06-20"),))
    assert (money(env, order_id), monthly(env, 2026, 6), sales_list(env)) == amounts
    assert own_rows(env) == before
    (record,) = records(answer)
    assert (record["disposition"], record["quantity"], record["restock_condition"],
            record["restock_own_inventory_id"], record["note"]) == ("discard", 2, None, None, "架空のメモ")


def test_k4_audit_has_numbers_only(env):
    order_id, aid = plain_order(env, cost=98712)
    save(env, order_id, line(aid, quantity=1, restock_unit="", note="架空の秘密のメモ"))
    rows = _sql(env, f"SELECT CAST(new_data AS text) FROM {S}.audit_logs WHERE action = 'return_inspect'")
    assert len(rows) == 1
    for secret in ("98712", "架空の相手", "架空の秘密のメモ"):
        assert secret not in rows[0][0]


# ---------------------------------------------------------------------------
# k5: 単価と、戻した品を売った時の仕入れ代金
# ---------------------------------------------------------------------------


def _resell_cost(env, own_id: int, quantity: int = 3) -> int:
    doc = issued(env, [own_item(env, env.ids.p1, own_id, quantity)])
    pay(env, doc["id"])
    return view(env, order_of(env, doc["id"])["id"])["items"][0]["cost_jpy"]


@pytest.mark.parametrize("excluded,price", [(False, "1000.00"), (True, "1100.00")])
def test_k5_restocked_goods_cost_the_same_when_sold_again(env, excluded, price):
    order_id = troubled(env, [feed_item(env, price=1000, quantity=3, excluded=excluded)])
    aid = allocation_ids(env, order_id)[0]
    before = own_rows(env)
    open_financial(env, order_id)
    original = int(Decimal(price)) * 3
    assert money(env, order_id)[0] == original
    save(env, order_id, line(aid, quantity=3))
    assert money(env, order_id)[:2] == (0, 0)  # 全部戻すと元の注文の仕入れ代金は 0 円
    assert money(env, order_id)[3] == money(env, order_id)[2]  # 還付の見込みも残らない
    ((own_id, row),) = [(k, v) for k, v in own_rows(env).items() if k not in before]
    assert row[5] == Decimal(price)
    assert _resell_cost(env, own_id) == original


@pytest.mark.parametrize("excluded,price", [(False, "333.33"), (True, "366.66")])
def test_k5_loose_unit_price_is_divided_once_and_floored(env, excluded, price):
    order_id = troubled(env, [feed_item(env, price=1000, quantity=1, unit="Pack", bundle=3, excluded=excluded)])
    aid = allocation_ids(env, order_id)[0]
    before = own_rows(env)
    save(env, order_id, line(aid, quantity=3, is_loose=True))
    assert new_rows(env, before) == [("Sealed box", "Pack", None, 3, 0, Decimal(price), "active")]


def test_k5_existing_row_keeps_its_price(env):
    order_id, aid, own_id = own_order(env, price=700)
    _sql(env, f"UPDATE {S}.own_inventory SET unit_price = 555 WHERE id = %s", (own_id,))
    shown = preview(env, order_id, line(aid))["lines"][0]
    assert (float(shown["current_unit_price"]), float(shown["new_unit_price"])) == (555, 700)
    save(env, order_id, line(aid))
    assert own_rows(env)[own_id][5] == Decimal("555.00")


# ---------------------------------------------------------------------------
# k6・k7: 起きた月に数える
# ---------------------------------------------------------------------------


def _shipped_in_june(env, item: dict) -> tuple[int, int]:
    order_id = troubled(env, [item])
    ship_on(env, order_id, at("2026-06-10"))
    open_financial(env, order_id)
    return order_id, allocation_ids(env, order_id)[0]


def test_k6_inspection_in_the_next_month_leaves_the_shipped_month_alone(env):
    order_id, aid = _shipped_in_june(env, _item(env, env.ids.p1, [manual(3, 1000)], quantity=3, price=2000))
    june = (monthly(env, 2026, 6), revenue_summary(env, "2026-06"))
    assert month_money(env, 2026, 6) == (6600, 3000, 3000)
    assert month_money(env, 2026, 7) == (0, 0, 0)
    # 日本時間では7月1日、UTC では6月30日の時刻
    save_at(env, order_id, "2026-07-01 00:30:00+09", line(aid, quantity=2, restock_unit=""))
    assert (monthly(env, 2026, 6), revenue_summary(env, "2026-06")) == june
    assert month_money(env, 2026, 7) == (0, -2000, 2000)
    assert monthly(env, 2026, 7)["count"] == 0
    assert revenue_summary(env, "2026-07")["gross_margin"]["amount"] == 2000
    assert money(env, order_id)[:3] == (1000, 1000, 5000)


def test_k7_single_order_matches_the_sum_of_months_and_void_counts_on_its_day(env):
    item = _item(env, env.ids.p1, [manual(1, 1000)], quantity=1, price=9000, bundle_size=3)
    order_id, aid = _shipped_in_june(env, item)
    one = line(aid, quantity=1, is_loose=True, restock_unit="")
    assert money(env, order_id)[:3] == (1000, 1000, 8000)
    first = save_at(env, order_id, at("2026-06-20"), one)
    save_at(env, order_id, "2026-07-01 00:30:00+09", one)
    save_at(env, order_id, at("2026-07-15"), one)
    # 累計の切り捨て: 333 → 666 → 1000
    assert [month_money(env, 2026, m)[2] for m in (6, 7)] == [8333, 667]
    assert money(env, order_id)[:3] == (0, 0, 9000) and 8333 + 667 == 9000

    void_at(env, order_id, first, "2026-08-01 00:10:00+09")
    assert [month_money(env, 2026, m)[2] for m in (6, 7, 8)] == [8333, 667, -334]
    assert money(env, order_id)[:3] == (334, 334, 8666) and 8333 + 667 - 334 == 8666
    row = next(r for r in sales_list(env)["items"] if r["order_id"] == order_id)
    assert (float(row["cost_total"]), float(row["gross_profit"])) == (334, 8666)

    at_once, other = _shipped_in_june(env, item)
    save_at(env, at_once, at("2026-06-20"), line(other, quantity=3, is_loose=True, restock_unit=""))
    assert money(env, at_once)[:3] == (0, 0, 9000)


def test_k7_tax_excluded_supplier_split_into_three_days_adds_up(env):
    order_id, aid = _shipped_in_june(env, feed_item(env, price=1000, quantity=1, unit="Pack", bundle=3, excluded=True))
    cost, _, gross, with_refund = money(env, order_id)
    assert (cost, gross) == (1100, 900) and with_refund > gross
    for day in ("2026-07-10", "2026-08-10", "2026-09-10"):
        save_at(env, order_id, at(day), line(aid, quantity=1, is_loose=True))
    assert [month_money(env, 2026, m)[2] for m in (7, 8, 9)] == [367, 366, 367]
    assert money(env, order_id) == (0, 0, 2000, 2000)


def test_k7_restock_and_void_on_the_same_day_leave_nothing(env):
    order_id, aid = _shipped_in_june(env, _item(env, env.ids.p1, [manual(3, 1000)], quantity=3, price=2000))
    june = monthly(env, 2026, 6)
    return_id = save_at(env, order_id, at("2026-07-05"), line(aid, quantity=2, restock_unit=""))
    void_at(env, order_id, return_id, at("2026-07-05", "18:00:00"))
    assert month_money(env, 2026, 7) == (0, 0, 0)
    assert monthly(env, 2026, 6) == june and money(env, order_id)[:3] == (3000, 3000, 3000)


# ---------------------------------------------------------------------------
# places: 足し込む6か所で1回だけ
# ---------------------------------------------------------------------------


def test_places_add_the_adjustment_exactly_once(env, monkeypatch):
    today(monkeypatch, date(2026, 6, 15))
    inbound_lead(env, env.company)
    order = make(env)
    trouble(env, order.order_id)
    open_financial(env, order.order_id)
    aid = allocation_ids(env, order.order_id)[0]

    def six() -> tuple:
        listed = sales_list(env)
        row = row_of(listed, order)
        board = summary(env)["orders"]
        return (
            money(env, order.order_id)[2],
            float(monthly(env, 2026, 6)["gross_profit_total"]),
            (float(row["gross_profit"]), float(listed["gross_profit_total"])),
            board["gross_profit"],
            revenue_summary(env, "2026-06")["gross_margin"]["amount"],
            channel_margin(env, "2026-06"),
        )

    assert six() == (3000, 3000, (3000, 3000), 3000, 3000, 3000)
    save_at(env, order.order_id, at("2026-06-12"), line(aid, quantity=3, restock_unit=""))
    assert six() == (6000, 6000, (6000, 6000), 6000, 6000, 6000)
    listed = sales_list(env)
    assert (float(row_of(listed, order)["cost_total"]), float(listed["cost_total"]),
            float(listed["revenue_total"])) == (0, 0, 6600)
    assert float(row_of(listed, order)["gross_profit_rate"]) == 1.0
    assert summary(env)["orders"]["total_revenue"] == 6600

    # 担当の絞り込み: 自分の会社の分だけ入る
    _sql(env, f"UPDATE {S}.companies SET sales_rep_id = 999 WHERE id = %s", (env.company,))
    mine = api(env, "GET", "/analytics/revenue-summary?month=2026-06&scope=mine", perms=PERMS | {"dashboard.view"})
    assert mine["gross_margin"]["amount"] == 6000
    _sql(env, f"UPDATE {S}.companies SET sales_rep_id = NULL WHERE id = %s", (env.company,))
    _sql(env, f"UPDATE {S}.leads SET assigned_to = NULL")
    other = api(env, "GET", "/analytics/revenue-summary?month=2026-06&scope=mine", perms=PERMS | {"dashboard.view"})
    assert other["gross_margin"]["amount"] == 0


# ---------------------------------------------------------------------------
# k8: 取り消し
# ---------------------------------------------------------------------------


def test_k8_void_restores_the_stock_and_is_refused_twice(env):
    order_id, aid, own_id = own_order(env)
    before = own_rows(env)
    answer = save(env, order_id, line(aid, quantity=2), line(aid, "discard", 1))
    restocked, discarded = records(answer)
    for record in (restocked, discarded):
        voided = void_return(env, order_id, record["id"])
    assert own_rows(env) == before
    assert [r["voided_at"] is not None for r in records(voided)] == [True, True]
    assert voided["allocations"][0]["remaining_pieces"] == 3 and voided["seen_count"] == 2
    assert void_return(env, order_id, restocked["id"], status=409)["detail"] == "order_return_already_voided"
    assert own_rows(env) == before
    assert _scalar(env, f"SELECT COUNT(*) FROM {S}.order_item_returns WHERE voided_by = 999") == 2


def test_k8_void_is_refused_when_the_stock_is_reserved(env):
    order_id, aid = plain_order(env)
    before = own_rows(env)
    answer = save(env, order_id, line(aid, quantity=2, restock_unit=""))
    own_id = records(answer)[0]["restock_own_inventory_id"]
    assert own_id not in before
    _sql(env, f"UPDATE {S}.own_inventory SET reserved_qty = 1 WHERE id = %s", (own_id,))
    held = state(env)
    assert void_return(env, order_id, records(answer)[0]["id"], status=409)["detail"] == "order_return_void_short"
    assert state(env) == held
    _sql(env, f"UPDATE {S}.own_inventory SET reserved_qty = 0 WHERE id = %s", (own_id,))
    void_return(env, order_id, records(answer)[0]["id"])
    assert own_rows(env)[own_id][3] == 0  # 自動で作った行は残る


def test_k8_void_needs_the_trouble_status_and_the_same_order(env):
    order_id, aid = plain_order(env)
    other, _ = plain_order(env)
    return_id = records(save(env, order_id, line(aid, restock_unit="")))[0]["id"]
    assert void_return(env, other, return_id, status=404)["detail"] == "not_found:order_item_return"
    api(env, "POST", f"/orders/{order_id}/trouble/resolve", perms=PERMS)
    assert void_return(env, order_id, return_id, status=409)["detail"] == "order_status_not_allowed"


# ---------------------------------------------------------------------------
# k9: 同時の検品
# ---------------------------------------------------------------------------


def test_k9_the_same_inspection_sent_twice_passes_once(env):
    order_id, aid = plain_order(env)
    before = own_rows(env)
    payload = body(env, order_id, (line(aid, quantity=1, restock_unit=""),))
    results = run(env, [("POST", f"/orders/{order_id}/returns", payload)] * 2, perms=PERMS)
    assert sorted(r.status_code for r in results) == [200, 409], [r.text for r in results]
    assert next(r for r in results if r.status_code == 409).json()["detail"] == "order_return_stale"
    assert [row[3] for row in new_rows(env, before)] == [1]


@pytest.mark.parametrize("existing", [True, False])
def test_k9_two_orders_restocking_two_rows_in_reverse_order_do_not_deadlock(env, existing):
    rows = [manual_own(env, env.ids.p1, physical=0, condition=c) for c in ("Sealed box", "Case")] if existing else []
    pairs = [(plain_order(env, quantity=8), plain_order(env, quantity=8)) for _ in range(2)]
    before = own_rows(env)
    for (first, a), (second, b) in pairs:
        def two(order_id, aid, reverse):
            lines = [
                line(aid, quantity=1, restock_unit=""),
                line(aid, "changed_condition", 1, restock_condition="Case", restock_unit=""),
            ]
            return ("POST", f"/orders/{order_id}/returns", body(env, order_id, tuple(lines[::-1] if reverse else lines)))

        results = run(env, [two(first, a, False), two(second, b, True)], perms=PERMS)
        assert [r.status_code for r in results] == [200, 200], [r.text for r in results]
    after = own_rows(env)
    if existing:
        assert [after[i][3] - before[i][3] for i in rows] == [4, 4]
    else:
        assert sorted((row[0], row[3]) for row in new_rows(env, before)) == [("Case", 4), ("Sealed box", 4)]


# ---------------------------------------------------------------------------
# k10: 断る相手
# ---------------------------------------------------------------------------


def test_k10_only_shipped_trouble_orders_of_this_company(env):
    order_id, aid = plain_order(env)
    completed = ready_to_ship(env, [_item(env, env.ids.p1, [manual(1)], quantity=1, price=2000)]).order_id
    unshipped = ready_to_ship(env, [_item(env, env.ids.p1, [manual(1)], quantity=1, price=2000)]).order_id
    ship(env, completed)
    trouble(env, unshipped)
    before = state(env)
    for target in (completed, unshipped):
        target_aid = allocation_ids(env, target)[0]
        assert save(env, target, line(target_aid, restock_unit=""),
                    status=409)["detail"] == "order_status_not_allowed"
    # ほかの注文の割り当て
    foreign = allocation_ids(env, completed)[0]
    assert save(env, order_id, line(foreign, restock_unit=""),
                status=404)["detail"] == "not_found:order_item_allocation"
    assert state(env) == before
    # ほかの会社からは注文そのものが見えない
    for method, path, payload in (
        ("GET", f"/orders/{order_id}/returns", None),
        ("POST", f"/orders/{order_id}/returns", body(env, order_id, (line(aid, restock_unit=""),))),
    ):
        assert api(env, method, path, payload, status=404, perms=PERMS, tenant_id=OTHER)["detail"] == "not_found:order"
    assert state(env) == before


def test_k10_stale_count_is_refused(env):
    order_id, aid = plain_order(env)
    assert save(env, order_id, line(aid, restock_unit=""), seen=1, status=409)["detail"] == "order_return_stale"


# ---------------------------------------------------------------------------
# k12: 払いと仕入元名を隠す
# ---------------------------------------------------------------------------


def _all_values(value, key: str) -> list:
    if isinstance(value, dict):
        return ([value[key]] if key in value else []) + [x for v in value.values() for x in _all_values(v, key)]
    if isinstance(value, list):
        return [x for v in value for x in _all_values(v, key)]
    return []


def _four_answers(env, perms) -> list[dict]:
    order_id, aid, own_id = own_order(env, price=98712)
    feed_order = troubled(env, [feed_item(env, price=98712, quantity=1)])
    feed_aid = allocation_ids(env, feed_order)[0]
    answers = [
        read(env, order_id, perms=perms),
        preview(env, order_id, line(aid, quantity=1), perms=perms),
        preview(env, feed_order, line(feed_aid, quantity=1), perms=perms),
    ]
    saved = save(env, order_id, line(aid, quantity=1), perms=perms)
    answers.append(saved)
    answers.append(void_return(env, order_id, records(saved)[0]["id"], perms=perms))
    answers.append(read(env, feed_order, perms=perms))
    return answers


_COST_KEYS = ("unit_cost", "current_unit_price", "new_unit_price")


def test_k12_costs_are_hidden_without_view_cost(env):
    answers = _four_answers(env, NO_COST)
    for answer in answers:
        assert "98712" not in str(answer)
        for key in _COST_KEYS:
            assert all(v is None for v in _all_values(answer, key)), (key, answer)
    assert _all_values(answers[0], "supplier_name") != [None]


def test_k12_costs_are_shown_with_view_cost(env):
    answers = _four_answers(env, PERMS)
    assert all("98712" in str(answer) for answer in answers)


def test_k12_supplier_names_follow_the_company_setting(env):
    _sql(env, "UPDATE public.tenant_settings SET orders_show_supplier_names = FALSE WHERE tenant_id = %s", (TID,))
    answers = _four_answers(env, PERMS)
    for answer in answers:
        assert "架空の提供者" not in str(answer) and "甲の架空提供者" not in str(answer)
        for key in ("supplier_name", "supplier_id"):
            assert all(v is None for v in _all_values(answer, key))
    # s5: 出どころの種類は隠さない（窓が「自社在庫」と「仕入元n」を見分ける）
    own_views, feed_view = (answers[0], answers[3], answers[4]), answers[5]
    for answer in own_views:
        assert _all_values(answer, "source_kind") == ["A_own"]
    assert _all_values(feed_view, "source_kind") == ["B_feed"]


# ---------------------------------------------------------------------------
# unit: 単位の決まり
# ---------------------------------------------------------------------------


def _unit_of(env, order_id: int, aid: int, sent: str | None, *, status: int = 200):
    """状態を変える道（戻し先を必ず探す）で試し見し、決まった単位か断りの符号を返す。"""
    extra = {} if sent is None else {"restock_unit": sent}
    answer = preview(env, order_id, line(aid, "changed_condition", 1, restock_condition="Case", **extra),
                     status=status)
    return answer["detail"] if status != 200 else answer["lines"][0]["unit"]


def _needs_unit(env, order_id: int) -> bool:
    return read(env, order_id)["allocations"][0]["needs_unit"]


def test_unit_own_rows(env):
    order_id, aid, own_id = own_order(env)
    assert {"Box", "Pack"} <= {o["value"] for o in read(env, order_id)["unit_options"]}
    stored = f"UPDATE {S}.order_item_allocations SET unit = %s WHERE id = %s"
    # 控えが空 → 単位なし（送られた単位は使わない）
    assert _needs_unit(env, order_id) is False
    assert _unit_of(env, order_id, aid, None) is None and _unit_of(env, order_id, aid, "Box") is None
    # 控えが名簿にある → 控え
    _sql(env, stored, ("Box", aid))
    assert _unit_of(env, order_id, aid, "Pack") == "Box"
    # 控えが名簿に無い → 選ぶまで断る
    _sql(env, stored, ("架空単位", aid))
    assert _needs_unit(env, order_id) is True
    assert _unit_of(env, order_id, aid, None, status=422) == "order_return_unit_required"
    assert _unit_of(env, order_id, aid, "架空単位", status=422) == "order_return_unit_required"
    assert _unit_of(env, order_id, aid, "Pack") == "Pack" and _unit_of(env, order_id, aid, "") is None


def test_unit_feed_and_manual_rows(env):
    order_id = troubled(env, [feed_item(env, unit="Box", quantity=1)])
    aid = allocation_ids(env, order_id)[0]
    assert _unit_of(env, order_id, aid, "Pack") == "Box"

    order_id, aid = plain_order(env)
    item_unit = f"UPDATE {S}.order_items SET unit = %s WHERE order_id = %s"
    # 手入力の行: 控えも商品行も空 → 選ぶまで断る
    assert _needs_unit(env, order_id) is True
    assert _unit_of(env, order_id, aid, None, status=422) == "order_return_unit_required"
    assert _unit_of(env, order_id, aid, "架空単位", status=422) == "order_return_unit_required"
    assert _unit_of(env, order_id, aid, "Pack") == "Pack" and _unit_of(env, order_id, aid, "") is None
    # 控えが空 → 商品行の単位
    _sql(env, item_unit, ("Box", order_id))
    assert _needs_unit(env, order_id) is False and _unit_of(env, order_id, aid, None) == "Box"
    # 商品行の単位が名簿に無い → 選ぶまで断る
    _sql(env, item_unit, ("架空単位", order_id))
    assert _unit_of(env, order_id, aid, None, status=422) == "order_return_unit_required"
    assert _unit_of(env, order_id, aid, "Box") == "Box"


# ---------------------------------------------------------------------------
# prod: 商品と結び付かない行
# ---------------------------------------------------------------------------


def test_prod_unlinked_lines_need_a_product_unless_discarded(env):
    order_id, aid = plain_order(env)
    _sql(env, f"UPDATE {S}.order_items SET product_id = NULL WHERE order_id = %s", (order_id,))
    assert read(env, order_id)["allocations"][0]["needs_product"] is True
    for extra in ({}, {"restock_product_id": 2_000_000_000}):
        assert save(env, order_id, line(aid, restock_unit="", **extra),
                    status=422)["detail"] == "order_return_product_required"
    before = own_rows(env)
    save(env, order_id, line(aid, "discard", 1))
    assert own_rows(env) == before
    save(env, order_id, line(aid, restock_unit="", restock_product_id=env.ids.p2))
    ((own_id, _),) = [(k, v) for k, v in own_rows(env).items() if k not in before]
    assert _scalar(env, f"SELECT product_id FROM {S}.own_inventory WHERE id = %s", (own_id,)) == env.ids.p2


# ---------------------------------------------------------------------------
# prev: 試し見は何も書かず、保存と同じ単価を示す
# ---------------------------------------------------------------------------


def test_prev_writes_nothing_and_shows_the_price_that_is_saved(env):
    order_id = troubled(env, [
        feed_item(env, price=1000, quantity=1, unit="Pack", bundle=3, excluded=True),
        feed_item(env, price=900, quantity=1, unit="Pack", bundle=3, supplier="乙の架空提供者"),
    ])
    first, second = allocation_ids(env, order_id)
    lines = (line(first, quantity=1, is_loose=True), line(second, quantity=1, is_loose=True))
    before = state(env)
    shown = preview(env, order_id, *lines)["lines"]
    assert state(env) == before
    assert [(x["target"], x["add_quantity"]) for x in shown] == [("new", 1), ("new", 1)]
    # 同じ新しい行へ戻す2行は、先の行の単価でそろう
    assert [float(x["new_unit_price"]) for x in shown] == [366.66, 366.66]
    save(env, order_id, *lines)
    assert new_rows(env, before[0]) == [("Sealed box", "Pack", None, 2, 0, Decimal("366.66"), "active")]


# ---------------------------------------------------------------------------
# s: 作る途中で行が見えない・同時の取り消し・ほかの会社
# ---------------------------------------------------------------------------


def test_s1_a_row_that_cannot_be_found_after_the_conflict_is_refused_as_stale(env, monkeypatch):
    order_id, aid = plain_order(env)
    before = state(env)

    async def missing(*args, **kwargs):
        raise LookupError("own_inventory_variant_missing")

    monkeypatch.setattr(own_inventory_svc, "ensure_variant_row", missing)
    assert save(env, order_id, line(aid, restock_unit=""), status=409)["detail"] == "order_return_stale"
    assert state(env) == before


def test_s2_the_same_void_sent_twice_passes_once(env):
    order_id, aid = plain_order(env)
    saved = records(save(env, order_id, line(aid, quantity=2, restock_unit="")))[0]
    own_id = saved["restock_own_inventory_id"]
    assert own_rows(env)[own_id][3] == 2
    save(env, order_id, line(aid, quantity=1, restock_unit=""))
    path = f"/orders/{order_id}/returns/{saved['id']}/void"
    results = run(env, [("POST", path, None)] * 2, perms=PERMS)
    assert sorted(r.status_code for r in results) == [200, 409], [r.text for r in results]
    assert next(r for r in results if r.status_code == 409).json()["detail"] == "order_return_already_voided"
    assert own_rows(env)[own_id][3] == 1


def test_s3_a_save_and_a_void_sent_together_keep_the_stock_right(env):
    order_id, aid = plain_order(env)
    first = records(save(env, order_id, line(aid, quantity=1, restock_unit="")))[0]
    own_id = first["restock_own_inventory_id"]
    payload = body(env, order_id, (line(aid, quantity=1, restock_unit=""),))
    saved, voided = run(env, [
        ("POST", f"/orders/{order_id}/returns", payload),
        ("POST", f"/orders/{order_id}/returns/{first['id']}/void", None),
    ], perms=PERMS)
    assert voided.status_code == 200, voided.text
    assert saved.status_code in (200, 409), saved.text
    if saved.status_code == 409:
        assert saved.json()["detail"] == "order_return_stale"
    live = sum(r["quantity"] for r in records(read(env, order_id)) if r["voided_at"] is None)
    assert own_rows(env)[own_id][3] == live


def test_s4_another_company_cannot_preview_or_void(env):
    order_id, aid = plain_order(env)
    return_id = records(save(env, order_id, line(aid, restock_unit="")))[0]["id"]
    before = state(env)
    for path, payload in (
        (f"/orders/{order_id}/returns/preview", body(env, order_id, (line(aid, restock_unit=""),))),
        (f"/orders/{order_id}/returns/{return_id}/void", None),
    ):
        answer = api(env, "POST", path, payload, status=404, perms=PERMS, tenant_id=OTHER)
        assert answer["detail"] == "not_found:order"
    assert state(env) == before
