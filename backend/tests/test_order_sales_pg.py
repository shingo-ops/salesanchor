# ruff: noqa: F811
"""売上の集計を order_sales にそろえ、払いと利益を権限で隠すことの PostgreSQL 試験（便2-API の C）。値はすべて架空。

土台は test_order_flow_pg と同じ使い捨て DB（試験ごとに作って消す）。会社の部屋は tenant_961 / tenant_962。
請求書の発行・入金・確定・発送は本物の受け口で行い、日付だけを行を直接そろえて決める。
"""
from __future__ import annotations

import ast
import os
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import get_args

import pytest
from fastapi.routing import APIRoute
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.routers import analytics as analytics_router
from app.routers import dashboard as dashboard_router
from app.routers import goals as goals_router
from app.services.invoice_totals import line_amount_jpy
from app.tasks.dashboard import _compute_kpis
from app.tasks.reports import EXPORT_QUERIES
from tests.test_item_candidates_pg import OTHER, TID, _company, _scalar, _sql
from tests.test_item_candidates_pg import world as world  # noqa: F401  fixture
from tests.test_item_candidates_pg import world_template as world_template  # noqa: F401  fixture
from tests.test_item_sources_pg import _item
from tests.test_order_flow_pg import PERMS as FLOW_PERMS
from tests.test_order_flow_pg import api, confirm, draft, issue, manual, order_of, pay, run, ship

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

S = f"tenant_{TID}"
PERMS = FLOW_PERMS | {"dashboard.view", "goals.view", "orders.create"}
NO_COST = PERMS - {"orders.view_cost"}
COMMISSION_REQUESTS = (
    ("POST", "/orders/{id}/commissions/assign", {"role": "sales", "staff_id": 999}, "orders.update"),
    ("DELETE", "/orders/{id}/commissions/sales", None, "orders.update"),
    ("GET", "/orders/{id}/commissions", None, "orders.view"),
    ("POST", "/orders/{id}/commissions/recalc", None, "orders.update"),
    ("GET", "/commissions/monthly?year=2026&month=6", None, "orders.view"),
)


# ---------------------------------------------------------------------------
# 道具
# ---------------------------------------------------------------------------


@pytest.fixture
def shop(world, monkeypatch):
    monkeypatch.setattr(dashboard_router, "get_redis", lambda: None)
    # 土台の public.tenant_settings は報酬の移行を流していないので、集計が読む列だけ足す
    _sql(world, "ALTER TABLE public.tenant_settings ADD COLUMN IF NOT EXISTS "
                "receives_tax_refund BOOLEAN NOT NULL DEFAULT TRUE")
    return world


def today(monkeypatch, value: date) -> None:
    for module in (analytics_router, goals_router):
        monkeypatch.setattr(module, "_today_jst", lambda: value)


def at(day: str, clock: str = "12:00:00") -> str:
    return f"{day} {clock}+09"


def make(env, *, quantity: int = 3, price=2000, cost: int = 1000, sources: list | None = None,
         created: str = "2026-06-01", paid: str | None = "2026-06-05", shipped: str | None = "2026-06-10",
         tenant_id: int = TID, company=None, contact=None, **over) -> SimpleNamespace:
    """発行（→ 入金 → 確定 → 発送）した注文1件。日付は日本時間の正午にそろえる（時刻つきも渡せる）。"""
    schema = f"tenant_{tenant_id}"
    items = [_item(env, env.ids.p1, sources or [manual(quantity, cost)], quantity=quantity, price=price)]
    doc = draft(env, items, tenant_id=tenant_id, company=company, contact=contact, **over)
    issue(env, doc["id"], tenant_id=tenant_id)
    order_id = order_of(env, doc["id"], schema=schema)["id"]
    if paid:
        pay(env, doc["id"], tenant_id=tenant_id)
    if paid and shipped:
        confirm(env, order_id, tenant_id=tenant_id)
        ship(env, order_id, tenant_id=tenant_id)

    def stamp(value: str | None) -> str | None:
        return None if value is None else (value if " " in value else at(value))

    _sql(env, f"UPDATE {schema}.orders SET created_at = %s, shipped_at = %s WHERE id = %s",
         (stamp(created), stamp(shipped), order_id))
    if paid:
        _sql(env, f"UPDATE {schema}.invoices SET paid_at = %s WHERE id = %s", (stamp(paid), doc["id"]))
    return SimpleNamespace(order_id=order_id, invoice_id=doc["id"], schema=schema)


def invoice_jpy(env, order) -> float:
    return float(_scalar(env, f"SELECT amount_jpy FROM {order.schema}.invoices WHERE id = %s", (order.invoice_id,)))


def monthly(env, year: int, month: int, **kw) -> dict:
    return api(env, "GET", f"/financials/monthly?year={year}&month={month}", **{"perms": PERMS, **kw})


def sales_list(env, **kw) -> dict:
    return api(env, "GET", "/financials/orders", **{"perms": PERMS, **kw})


def row_of(listed: dict, order) -> dict:
    return next(r for r in listed["items"] if r["order_id"] == order.order_id)


def revenue_summary(env, month: str, **kw) -> dict:
    return api(env, "GET", f"/analytics/revenue-summary?month={month}", **{"perms": PERMS, **kw})


def summary(env, **kw) -> dict:
    return api(env, "GET", "/analytics/summary?period=1m", **{"perms": PERMS, **kw})


def chart(env) -> dict:
    body = api(env, "GET", "/analytics/monthly-revenue?period=3m", perms=PERMS)
    return {e["label"]: e["actual"] for e in body["entries"]}


def goal_revenue(env) -> float:
    body = api(env, "GET", "/goals/summary?tab=team&team_id=1", perms=PERMS)
    return next(e["actual_value"] for e in body["monthly"] if e["kpi_type"] == "revenue")


def channel_margin(env, month: str, **kw):
    rows = api(env, "GET", f"/analytics/channels?month={month}", **{"perms": PERMS, **kw})["rows"]
    return next(r["gross_margin"] for r in rows if r["channel"] == "instagram")


def inbound_lead(env, company: int, created: str = "2026-06-01") -> None:
    _sql(env, f"UPDATE {S}.leads SET initiative = 'inbound', channel_type = 'instagram', created_at = %s "
              f"WHERE id = (SELECT lead_id FROM {S}.companies WHERE id = %s)", (at(created), company))


def kpis(env) -> dict:
    engine = create_engine(env.pg[2].set(drivername="postgresql+psycopg2"))
    try:
        with Session(engine) as session:
            return _compute_kpis(session, TID)
    finally:
        engine.dispose()


def csv_numbers(env) -> list[str]:
    engine = create_engine(env.pg[2].set(drivername="postgresql+psycopg2"))
    try:
        with engine.connect() as conn:
            conn.execute(text(f"SET search_path TO {S}, public"))
            return [r[2] for r in conn.execute(text(EXPORT_QUERIES["orders"]["query"])).fetchall()]
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# (a) 5か所で1円も違わない
# ---------------------------------------------------------------------------


def test_a_five_places_show_the_same_sales_and_profit(shop, monkeypatch):
    today(monkeypatch, date(2026, 6, 15))
    inbound_lead(shop, shop.company)
    order = make(shop)
    revenue = invoice_jpy(shop, order)
    assert revenue == 6600  # 商品 6000 と消費税 600

    listed = sales_list(shop)
    row = row_of(listed, order)
    assert (float(row["revenue_amount"]), float(row["cost_total"]), float(row["gross_profit"])) == (6600, 3000, 3000)
    assert (float(listed["revenue_total"]), float(listed["cost_total"]), float(listed["gross_profit_total"])) == (
        6600, 3000, 3000)
    assert float(listed["gross_profit_rate"]) == 0.5
    month = monthly(shop, 2026, 6)
    assert (month["count"], float(month["revenue_total"]), float(month["cost_total"]),
            float(month["gross_profit_total"]), month["uncosted_orders"]) == (1, 6600, 3000, 3000, 0)
    board = summary(shop)["orders"]
    assert (board["total_revenue"], board["gross_profit"], board["gross_profit_margin"],
            board["cost_coverage_rate"]) == (6600, 3000, 50.0, 100.0)
    totals = revenue_summary(shop, "2026-06")
    assert totals["revenue"]["actual"] == 6600
    assert totals["gross_margin"] == {"amount": 3000.0, "uncosted_orders": 0}
    assert channel_margin(shop, "2026-06") == 3000

    home = api(shop, "GET", "/dashboard", perms=PERMS)
    assert (home["order_total_amount"], home["order_count"]) == (6600, 1)
    assert kpis(shop)["order_total_amount"] == 6600
    assert chart(shop)["2026-06"] == 6600 and goal_revenue(shop) == 6600
    single = api(shop, "POST", f"/orders/{order.order_id}/financial", {}, status=201, perms=PERMS)
    assert (float(single["revenue_amount"]), float(single["purchase_cost"]), float(single["gross_profit"])) == (
        6600, 3000, 3000)
    assert single["sales_state"] == "sold" and single["amounts_from_invoice"] is True


# ---------------------------------------------------------------------------
# (b) 外貨の円
# ---------------------------------------------------------------------------


def test_b_foreign_goods_yen_is_floored_once(shop):
    _sql(shop, "INSERT INTO public.app_fx_rate_history (currency, rate_jpy, fetched_at) VALUES ('USD', 151.37, NOW())")
    order = make(shop, price=19.99, cost=2000, currency="USD")
    month = monthly(shop, 2026, 6)
    billed = line_amount_jpy(3, "19.99", "USD", "151.37")
    assert billed == 9077
    assert float(month["gross_profit_total"]) == billed - 6000
    assert abs(float(month["gross_profit_rate"]) - (billed - 6000) / billed) < 1e-6
    assert float(month["revenue_total"]) == invoice_jpy(shop, order)


def test_b2_invoice_orders_refuse_hand_written_amounts(shop):
    order = make(shop, paid=None, shipped=None)
    path = f"/orders/{order.order_id}/financial"
    for body in ({"revenue_amount": 1}, {"purchase_cost": 1}):
        assert api(shop, "POST", path, body, status=409, perms=PERMS)["detail"] == "order_value_from_invoice"
    count = f"SELECT COUNT(*) FROM {S}.order_financials WHERE order_id = %s"
    assert _scalar(shop, count, (order.order_id,)) == 0
    # 請求書のある注文では、仕入れ送料・PayPal手数料・報酬の基準額・還付も手で書けない
    for body in ({"purchase_shipping": 1}, {"paypal_fee": 1}, {"commission_base_amount": 1}, {"tax_refund": 1}):
        assert api(shop, "POST", path, body, status=409, perms=PERMS)["detail"] == "order_value_from_invoice"
    made = api(shop, "POST", path, {"wise_fee": 100}, status=201, perms=PERMS)
    assert made["amounts_from_invoice"] is True and made["sales_state"] == "awaiting_payment"
    assert made["has_invoice"] is True and made["missing_costs"] == []
    assert (made["revenue_amount"], made["purchase_cost"], made["gross_profit"]) == (None, None, None)
    assert float(made["wise_fee"]) == 100

    stored = f"SELECT revenue_amount, purchase_cost, wise_fee FROM {S}.order_financials WHERE order_id = %s"
    before = _sql(shop, stored, (order.order_id,))
    for body in ({"revenue_amount": 5}, {"purchase_cost": 5, "wise_fee": 7}, {"paypal_fee": 7},
                 {"purchase_shipping": 7}, {"commission_base_amount": 7}, {"tax_refund": 7}):
        assert api(shop, "PATCH", path, body, status=409, perms=PERMS)["detail"] == "order_value_from_invoice"
    assert _sql(shop, stored, (order.order_id,)) == before
    assert float(api(shop, "PATCH", path, {"wise_fee": 200}, perms=PERMS)["wise_fee"]) == 200

    manual_order = _scalar(
        shop, f"INSERT INTO {S}.orders (tenant_id, company_id, order_number, total_amount) "
              "VALUES (%s,%s,'HAND-1',500) RETURNING id", (TID, shop.company),
    )
    other = api(shop, "POST", f"/orders/{manual_order}/financial",
                {"revenue_amount": 500, "purchase_cost": 100}, status=201, perms=PERMS)
    assert other["amounts_from_invoice"] is False and float(other["revenue_amount"]) == 500
    assert float(other["gross_profit"]) == 400 and other["sales_state"] is None
    assert float(api(shop, "PATCH", f"/orders/{manual_order}/financial", {"revenue_amount": 600},
                     perms=PERMS)["revenue_amount"]) == 600
    flags = {r["order_id"]: r["amounts_from_invoice"] for r in sales_list(shop)["items"]}
    assert flags == {order.order_id: True, manual_order: False}


# ---------------------------------------------------------------------------
# (c)(d) 粗利の4通りと、仕入元の分割
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("currency", ["JPY", "USD"])
def test_c_black_red_zero_and_unknown_cost(shop, currency):
    price, cost_unit = (2000, 1000) if currency == "JPY" else (20, 1000)
    if currency == "USD":
        _sql(shop, "INSERT INTO public.app_fx_rate_history (currency, rate_jpy, fetched_at) VALUES ('USD', 100, NOW())")
    billed = 3 * 2000
    over = {"currency": currency}
    black = make(shop, price=price, cost=cost_unit, **over)
    red = make(shop, price=price, cost=2500, **over)
    zero = make(shop, price=price, cost=2000, **over)
    unknown = make(shop, price=price, cost=cost_unit, **over)
    before = monthly(shop, 2026, 6)
    _sql(shop, f"UPDATE {S}.order_item_allocations SET unit_cost = NULL WHERE order_item_id IN "
               f"(SELECT id FROM {S}.order_items WHERE order_id = %s)", (unknown.order_id,))
    month = monthly(shop, 2026, 6)
    assert month["uncosted_orders"] == before["uncosted_orders"] + 1 == 1
    assert float(month["cost_total"]) == 3000 + 7500 + 6000
    assert float(month["gross_profit_total"]) == 3000 - 1500 + 0
    assert abs(float(month["gross_profit_rate"]) - 1500 / (billed * 3)) < 1e-6
    listed = sales_list(shop)
    assert [float(row_of(listed, o)["gross_profit"]) for o in (black, red, zero)] == [3000, -1500, 0]
    empty = row_of(listed, unknown)
    assert (empty["cost_total"], empty["gross_profit"], empty["gross_profit_rate"]) == (None, None, None)
    assert float(empty["revenue_amount"]) > 0


def test_d_split_sources_do_not_double_the_sales(shop):
    sources = [manual(1, 700, "甲の架空提供者"), manual(1, 800, "乙の架空提供者"), manual(1, 900, "丙の架空提供者")]
    order = make(shop, sources=sources)
    month = monthly(shop, 2026, 6)
    assert (month["count"], float(month["revenue_total"]), float(month["cost_total"]),
            float(month["gross_profit_total"])) == (1, invoice_jpy(shop, order), 2400, 3600)
    assert abs(float(month["gross_profit_rate"]) - 0.6) < 1e-6


# ---------------------------------------------------------------------------
# (e)(f) 数える注文
# ---------------------------------------------------------------------------


def test_e_cancelled_and_test_company_orders_are_counted_nowhere(shop, monkeypatch):
    today(monkeypatch, date(2026, 6, 15))
    inbound_lead(shop, shop.company)
    kept = make(shop)
    cancelled = make(shop)
    test_company, test_contact = _company(shop, TID)
    inbound_lead(shop, test_company)
    test_order = make(shop, company=test_company, contact=test_contact)
    _sql(shop, f"UPDATE {S}.companies SET company_code = 'PAYPAL-TEST' WHERE id = %s", (test_company,))
    _sql(shop, f"UPDATE {S}.orders SET status = 'cancelled' WHERE id = %s", (cancelled.order_id,))
    gone = (cancelled.order_id, test_order.order_id)

    listed = sales_list(shop)
    assert [r["order_id"] for r in listed["items"]] == [kept.order_id] and listed["count"] == 1
    assert float(listed["revenue_total"]) == 6600 and float(listed["gross_profit_total"]) == 3000
    month = monthly(shop, 2026, 6)
    assert (month["count"], float(month["revenue_total"])) == (1, 6600)
    board = summary(shop)
    assert (board["orders"]["total_revenue"], board["orders"]["order_count"], board["orders"]["gross_profit"]) == (
        6600, 1, 3000)
    assert board["customers"]["new_count"] == 1
    totals = revenue_summary(shop, "2026-06")
    assert (totals["revenue"]["actual"], totals["new_customers"]["actual"], totals["gross_margin"]["amount"]) == (
        6600, 1, 3000)
    assert totals["split"] == {"new": 6600.0, "repeat": 0.0}
    assert chart(shop)["2026-06"] == 6600 and goal_revenue(shop) == 6600
    assert channel_margin(shop, "2026-06") == 3000
    home = api(shop, "GET", "/dashboard", perms=PERMS)
    assert (home["order_count"], home["order_total_amount"]) == (1, 6600)
    background = kpis(shop)
    assert (background["order_count"], background["order_total_amount"]) == (1, 6600)
    numbers = csv_numbers(shop)
    assert len(numbers) == 1 and _scalar(
        shop, f"SELECT order_number FROM {S}.orders WHERE id = %s", (kept.order_id,)) == numbers[0]
    for order_id in gone:
        assert order_id not in [r["order_id"] for r in listed["items"]]

    today(monkeypatch, date(2026, 8, 15))  # 30日超: 数える注文だけで「発注停止」を出す
    stopped = api(shop, "GET", "/analytics/follow-ups", perms=PERMS)["items"]
    assert [i["customer_id"] for i in stopped if i["segment"] == "order_stopped"] == [shop.company]
    advisor = api(shop, "GET", "/analytics/weekly-advisor-defensive?scope=team&period=3m", perms=PERMS)["actions"]
    assert test_company not in [a["company_id"] for a in advisor]
    for action in advisor:
        assert action["expected_value"] == 6600


def test_f_order_without_a_company_is_counted(shop):
    order = make(shop)
    _sql(shop, f"ALTER TABLE {S}.orders ALTER COLUMN company_id DROP NOT NULL")
    _sql(shop, f"UPDATE {S}.orders SET company_id = NULL WHERE id = %s", (order.order_id,))
    assert monthly(shop, 2026, 6)["count"] == 1
    assert revenue_summary(shop, "2026-06")["revenue"]["actual"] == 6600
    assert api(shop, "GET", "/dashboard", perms=PERMS)["order_count"] == 1


def test_csv_takes_carrier_and_tracking_from_the_shipping_record(shop):
    order = make(shop)
    _sql(shop, f"UPDATE {S}.orders SET shipping_carrier = 'yamato', tracking_number = 'OLD-ORDERS' WHERE id = %s",
         (order.order_id,))
    _sql(shop, f"INSERT INTO {S}.order_shipping_details (order_id, tenant_id, carrier, tracking_number) "
               "VALUES (%s, %s, 'fedex', 'NEW-DETAIL') ON CONFLICT (order_id) DO UPDATE "
               "SET carrier = EXCLUDED.carrier, tracking_number = EXCLUDED.tracking_number",
         (order.order_id, TID))
    engine = create_engine(shop.pg[2].set(drivername="postgresql+psycopg2"))
    try:
        with engine.connect() as conn:
            conn.execute(text(f"SET search_path TO {S}, public"))
            rows = conn.execute(text(EXPORT_QUERIES["orders"]["query"])).mappings().fetchall()
    finally:
        engine.dispose()
    assert [(r["carrier"], r["tracking_number"]) for r in rows] == [("fedex", "NEW-DETAIL")]


# ---------------------------------------------------------------------------
# (g) 売上に数える日
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("zone", ["UTC", "Asia/Tokyo"])
def test_g_month_boundary_is_the_japanese_day(shop, monkeypatch, zone):
    database = shop.pg[2].database
    _sql(shop, f'ALTER DATABASE "{database}" SET timezone TO \'{zone}\'')
    make(shop, price=1000, shipped="2026-06-30 23:59:00+09")
    make(shop, price=3000, shipped="2026-07-01 00:00:00+09")
    june, july = 3300.0, 9900.0
    assert (monthly(shop, 2026, 6)["count"], float(monthly(shop, 2026, 6)["revenue_total"])) == (1, june)
    assert float(monthly(shop, 2026, 7)["revenue_total"]) == july
    assert revenue_summary(shop, "2026-06")["revenue"]["actual"] == june
    assert revenue_summary(shop, "2026-07")["revenue"]["actual"] == july
    today(monkeypatch, date(2026, 7, 15))
    assert (chart(shop)["2026-06"], chart(shop)["2026-07"]) == (june, july)
    assert goal_revenue(shop) == july
    today(monkeypatch, date(2026, 6, 15))
    assert goal_revenue(shop) == june


def test_g2_paid_in_december_and_shipped_in_january(shop, monkeypatch):
    order = make(shop, created="2026-12-10", paid="2026-12-15", shipped="2027-01-05")
    revenue = invoice_jpy(shop, order)
    assert float(monthly(shop, 2026, 12)["revenue_total"]) == 0
    assert float(monthly(shop, 2027, 1)["revenue_total"]) == revenue
    today(monkeypatch, date(2026, 12, 20))
    december = summary(shop)["orders"]
    assert (december["order_count"], december["total_revenue"]) == (1, 0)
    today(monkeypatch, date(2027, 1, 20))
    january = summary(shop)["orders"]
    assert (january["order_count"], january["total_revenue"]) == (0, revenue)


def test_g3_unshipped_orders_are_not_sales(shop, monkeypatch):
    today(monkeypatch, date(2026, 6, 15))
    order = make(shop, shipped=None)
    month = monthly(shop, 2026, 6)
    assert (month["count"], float(month["revenue_total"]), float(month["gross_profit_total"]),
            month["uncosted_orders"]) == (0, 0, 0, 0)
    board = summary(shop)["orders"]
    assert (board["total_revenue"], board["gross_profit"], board["order_count"]) == (0, 0, 1)
    totals = revenue_summary(shop, "2026-06")
    assert totals["revenue"]["actual"] == 0 and totals["gross_margin"] == {"amount": 0.0, "uncosted_orders": 0}
    listed = sales_list(shop)
    row = row_of(listed, order)
    assert (row["revenue_amount"], row["cost_total"], row["gross_profit"], row["gross_profit_rate"]) == (
        None, None, None, None)
    assert listed["count"] == 1 and listed["uncosted_orders"] == 0 and row["paid_at"] and row["shipped_at"] is None

    confirm(shop, order.order_id)
    ship(shop, order.order_id)
    _sql(shop, f"UPDATE {S}.orders SET shipped_at = %s WHERE id = %s", (at("2026-06-20"), order.order_id))
    assert (monthly(shop, 2026, 6)["count"], float(monthly(shop, 2026, 6)["revenue_total"])) == (1, 6600)


def test_g4_new_and_repeat(shop):
    make(shop, price=1000, created="2026-05-01", paid="2026-05-02", shipped="2026-05-10")
    make(shop, price=2000)
    second, contact = _company(shop, TID)
    make(shop, price=3000, company=second, contact=contact, created="2026-05-20", paid="2026-05-25",
         shipped="2026-06-12")
    june = revenue_summary(shop, "2026-06")
    assert june["split"] == {"new": 9900.0, "repeat": 6600.0}
    assert june["active_existing_customers"] == 1 and june["new_customers"]["actual"] == 0
    may = revenue_summary(shop, "2026-05")
    assert may["new_customers"]["actual"] == 2
    assert may["split"] == {"new": 3300.0, "repeat": 0.0}


def test_g5_sales_states_and_balances(shop):
    waiting = make(shop, price=1000, paid=None, shipped=None)
    advance = make(shop, price=2000, shipped=None)
    receivable = make(shop, price=3000, paid=None, shipped=None)
    _sql(shop, f"UPDATE {S}.orders SET shipped_at = %s WHERE id = %s", (at("2026-06-11"), receivable.order_id))
    sold = make(shop, price=4000)

    def look() -> tuple:
        listed = sales_list(shop)
        states = [row_of(listed, o)["sales_state"] for o in (waiting, advance, receivable, sold)]
        money = [float(listed[k]) for k in (
            "awaiting_payment_total", "advance_received_total", "accounts_receivable_total", "revenue_total")]
        return states, money

    states, money = look()
    assert states == ["awaiting_payment", "advance_received", "accounts_receivable", "sold"]
    assert money == [3300, 6600, 9900, 9900 + 13200]
    confirm(shop, advance.order_id)
    ship(shop, advance.order_id)
    states, money = look()
    assert states[1] == "sold"
    assert money == [3300, 0, 9900, 9900 + 13200 + 6600]


def test_h_shipping_and_paypal_fee_charged_are_in_the_billed_amount(shop):
    order = make(shop, shipping={"mode": "calculate", "carrier": "架空便", "fee": 1500, "currency": "JPY"})
    _sql(shop, f"UPDATE {S}.invoices SET payment_fee_charged = 300, total_amount = total_amount + 300, "
               "amount_jpy = amount_jpy + 300 WHERE id = %s", (order.invoice_id,))
    month = monthly(shop, 2026, 6)
    assert float(month["revenue_total"]) == invoice_jpy(shop, order) == 6000 + 1500 + 750 + 300
    # 請求の円 = 合計 8550 − 消費税 750 = 7800。仕入れ 3000、費用3つは0円
    assert float(month["gross_profit_total"]) == 4800


# ---------------------------------------------------------------------------
# (i)(j) 払いと利益の権限
# ---------------------------------------------------------------------------

SECRET_NUMBERS = ("98712", "296136", "303864", "7728.00")
PURCHASE_MONEY = ("purchase_amount", "purchase_total", "purchase_shipping")
PURCHASE_HIDDEN = (*PURCHASE_MONEY, "total_with_shipping")
FORBIDDEN_COST = "権限が不足しています: orders.view_cost"


def _secret_order(shop, monkeypatch):
    today(monkeypatch, date(2026, 6, 15))
    inbound_lead(shop, shop.company)
    order = make(shop, price=200000, cost=98712)
    api(shop, "POST", f"/orders/{order.order_id}/financial", {}, status=201, perms=PERMS)
    # 仕入れ情報の行は、仕入れの確定で作られている
    api(shop, "PATCH", f"/orders/{order.order_id}/purchase", {"purchase_shipping": 7728}, perms=PERMS)
    return order


def _read_requests(order) -> list[tuple]:
    return [
        ("GET", f"/orders/{order.order_id}/financial", None),
        ("GET", "/financials/monthly?year=2026&month=6", None),
        ("GET", "/financials/orders", None),
        ("GET", "/analytics/summary?period=1m", None),
        ("GET", "/analytics/revenue-summary?month=2026-06", None),
        ("GET", "/analytics/channels?month=2026-06", None),
        ("GET", f"/orders/{order.order_id}/allocations", None),
        ("GET", "/purchase/by-supplier", None),
        ("GET", f"/orders/{order.order_id}/purchase", None),
    ]


def _answers(shop, order, perms) -> list:
    responses = []
    for request in _read_requests(order):
        response = run(shop, [request], perms=perms)[0]
        assert response.status_code == 200, (request, response.text)
        responses.append(response)
    return responses


def test_i_without_view_cost_costs_and_profit_are_empty(shop, monkeypatch):
    order = _secret_order(shop, monkeypatch)
    responses = _answers(shop, order, NO_COST)
    for response in responses:
        for number in SECRET_NUMBERS:
            assert number not in response.text, (str(response.url), number)
    single, month, listed, board, totals, channels, allocations, history, detail = [r.json() for r in responses]
    assert [detail[key] for key in PURCHASE_HIDDEN] == [None, None, None, None]
    assert float(single["revenue_amount"]) == 660000 and single["sales_state"] == "sold"
    assert single["missing_costs"] is None and listed["items"][0]["missing_costs"] is None
    assert allocations["purchase_shipping"] is None
    for key in ("purchase_cost", "purchase_shipping", "paypal_fee", "cost_total", "gross_profit",
                "gross_profit_rate", "operating_profit_with_tax_refund"):
        assert single[key] is None, key
    for body in (month, listed):
        assert (body["cost_total"], body["gross_profit_total"], body["gross_profit_rate"],
                body["uncosted_orders"]) == (None, None, None, None)
        assert float(body["revenue_total"]) == 660000 and body["count"] == 1
    row = listed["items"][0]
    assert (row["cost_total"], row["gross_profit"], row["gross_profit_rate"]) == (None, None, None)
    assert row["sales_state"] == "sold" and float(listed["advance_received_total"]) == 0
    assert (board["orders"]["gross_profit"], board["orders"]["gross_profit_margin"],
            board["orders"]["cost_coverage_rate"]) == (None, None, None)
    assert totals["gross_margin"] == {"amount": None, "uncosted_orders": None}
    assert [r["gross_margin"] for r in channels["rows"]] == [None]
    item = allocations["items"][0]
    assert (item["cost_jpy"], item["profit_jpy"], item["billed_jpy"]) == (None, None, 600000)
    assert [(a["unit_cost"], a["subtotal"], a["quantity"], a["source_name"]) for a in item["allocations"]] == [
        (None, None, 3, "架空の相手")]
    supplier = history["items"][0]
    assert (supplier["purchase_amount"], supplier["purchase_total"], supplier["purchase_shipping"]) == (
        None, None, None)
    assert supplier["supplier_name"] == "架空の相手" and supplier["purchase_quantity"] == 3


def test_i_change_and_confirm_answers_are_hidden_too(shop):
    order = make(shop, price=200000, cost=98712, shipped=None)
    perms = NO_COST
    view = api(shop, "GET", f"/orders/{order.order_id}/allocations", perms=perms)["items"][0]
    path = f"/orders/{order.order_id}/items/{view['order_item_id']}/allocations"
    kept = {"allocations": [{"id": view["allocations"][0]["id"], "quantity": 3, "unit_cost": 98712}]}
    answers = [
        run(shop, [("PUT", path, kept)], perms=perms)[0],
        run(shop, [("POST", f"/orders/{order.order_id}/purchase/confirm", {"purchase_shipping": 7728})],
            perms=perms)[0],
        run(shop, [("POST", f"/orders/{order.order_id}/purchase/unconfirm", None)], perms=perms)[0],
    ]
    for response in answers:
        assert response.status_code == 200, response.text
        assert all(number not in response.text for number in SECRET_NUMBERS)
        item = response.json()["items"][0]
        assert (item["cost_jpy"], item["profit_jpy"], item["allocations"][0]["unit_cost"]) == (None, None, None)


def test_i2_both_permissions_are_required(shop, monkeypatch):
    order = _secret_order(shop, monkeypatch)
    financial = f"/orders/{order.order_id}/financial"
    requests = [
        ("POST", financial, {}, "orders.update"),
        ("PATCH", financial, {"notes": "架空"}, "orders.update"),
        ("DELETE", financial, None, "orders.update"),
        *[(m, p.format(id=order.order_id), body, key) for m, p, body, key in COMMISSION_REQUESTS],
    ]
    for method, path, body, current in requests:
        for perms in (frozenset({"orders.view_cost"}), frozenset({current}), NO_COST):
            response = run(shop, [(method, path, body)], perms=perms)[0]
            assert response.status_code == 403, (method, path, sorted(perms)[:3], response.text)
    assert _scalar(shop, f"SELECT COUNT(*) FROM {S}.order_financials") == 1


def test_j_with_view_cost_numbers_are_returned(shop, monkeypatch):
    order = _secret_order(shop, monkeypatch)
    single, month, listed, board, totals, channels, allocations, history, detail = [
        r.json() for r in _answers(shop, order, PERMS)]
    assert float(detail["purchase_shipping"]) == 7728
    # 粗利 = 請求の円 600000 − 仕入れ代金 296136 − 仕入れ送料 7728 = 296136
    assert (float(single["purchase_cost"]), float(single["cost_total"]), float(single["gross_profit"])) == (
        296136, 303864, 296136)
    assert float(month["cost_total"]) == float(listed["cost_total"]) == 303864
    assert float(allocations["purchase_shipping"]) == 7728
    assert board["orders"]["gross_profit"] == totals["gross_margin"]["amount"] == channels["rows"][0][
        "gross_margin"] == 296136
    assert (allocations["items"][0]["cost_jpy"], allocations["items"][0]["profit_jpy"]) == (296136, 303864)
    assert float(history["items"][0]["purchase_total"]) == 296136
    for method, path, body, current in COMMISSION_REQUESTS:
        if method == "GET":
            response = run(shop, [(method, path.format(id=order.order_id), body)],
                           perms=frozenset({current, "orders.view_cost"}))[0]
            assert response.status_code == 200, (path, response.text)


# ---------------------------------------------------------------------------
# (m) 注文1件ごとの仕入れ情報の払い
# ---------------------------------------------------------------------------

PURCHASE_BODY = {
    "supplier_name": "架空の仕入先", "purchase_quantity": 3, "purchase_note": "架空のメモ",
    "purchase_amount": 98712, "purchase_total": 296136, "purchase_shipping": 7728,
}


def _hand_order(shop, number: str = "HAND-M") -> int:
    return _scalar(
        shop, f"INSERT INTO {S}.orders (tenant_id, company_id, order_number, total_amount) "
              "VALUES (%s,%s,%s,500) RETURNING id", (TID, shop.company, number),
    )


def _hand_purchase(shop) -> str:
    path = f"/orders/{_hand_order(shop)}/purchase"
    api(shop, "POST", path, PURCHASE_BODY, status=201, perms=PERMS)
    return path


def _stored_purchase(shop) -> list:
    return _sql(shop, f"SELECT order_id, purchase_amount, purchase_total, purchase_shipping, purchase_note, "
                      f"purchase_status FROM {S}.order_purchase_details ORDER BY id")


def _assert_purchase_hidden(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    for number in SECRET_NUMBERS:
        assert number not in response.text, (str(response.url), number)
    body = response.json()
    assert [body[key] for key in PURCHASE_HIDDEN] == [None, None, None, None]
    return body


def test_m_purchase_detail_hides_costs(shop):
    path = _hand_purchase(shop)
    body = _assert_purchase_hidden(run(shop, [("GET", path, None)], perms=NO_COST)[0])
    assert (body["supplier_name"], body["purchase_quantity"], body["purchase_note"]) == (
        "架空の仕入先", 3, "架空のメモ")
    assert body["total_with_shipping"] is None


def test_m2_change_and_status_answers_are_hidden_too(shop):
    path = _hand_purchase(shop)
    made = _assert_purchase_hidden(run(shop, [("POST", f"/orders/{_hand_order(shop, 'HAND-M2')}/purchase",
                                               {"purchase_note": "架空"})], perms=NO_COST)[0], status=201)
    assert made["purchase_note"] == "架空"
    _assert_purchase_hidden(run(shop, [("PATCH", path, {"purchase_note": "別の架空"})], perms=NO_COST)[0])
    _assert_purchase_hidden(run(shop, [("PATCH", f"{path}/status", None)], perms=NO_COST)[0])


def test_m3_without_view_cost_cannot_write_costs(shop):
    path = _hand_purchase(shop)
    empty = f"/orders/{_hand_order(shop, 'HAND-M3')}/purchase"
    before = _stored_purchase(shop)
    for field in PURCHASE_MONEY:
        for value in (1, None):
            for method, target in (("PATCH", path), ("POST", empty)):
                body = api(shop, method, target, {field: value}, status=403, perms=NO_COST)
                assert body["detail"] == FORBIDDEN_COST, (method, field, value)
    assert _stored_purchase(shop) == before

    # 断る順番は 404 → 403 → 409
    api(shop, "POST", "/orders/999999/purchase", {"purchase_total": 1}, status=404, perms=NO_COST)
    invoiced = f"/orders/{make(shop).order_id}/purchase"
    assert api(shop, "POST", invoiced, {"purchase_total": 1}, status=403, perms=NO_COST)["detail"] == FORBIDDEN_COST
    api(shop, "PATCH", invoiced, {"purchase_note": "架空"}, perms=PERMS)  # 行は仕入れの確定で作られている
    assert api(shop, "PATCH", invoiced, {"purchase_total": 1}, status=403, perms=NO_COST)["detail"] == FORBIDDEN_COST
    assert api(shop, "PATCH", invoiced, {"purchase_total": 1}, status=409, perms=PERMS)["detail"] == (
        "order_value_from_invoice")


def test_m4_delete_needs_both_permissions(shop):
    path = _hand_purchase(shop)
    before = _stored_purchase(shop)
    for perms in (NO_COST, frozenset({"orders.view_cost"})):
        response = run(shop, [("DELETE", path, None)], perms=perms)[0]
        assert response.status_code == 403, (sorted(perms)[:3], response.text)
    assert _stored_purchase(shop) == before


def test_m5_sorting_by_cost_needs_view_cost(shop):
    _hand_purchase(shop)
    refused = api(shop, "GET", "/purchase/by-supplier?sort_by=purchase_total", status=403, perms=NO_COST)
    assert refused["detail"] == FORBIDDEN_COST
    api(shop, "GET", "/purchase/by-supplier?sort_by=created_at", perms=NO_COST)


def test_m6_with_view_cost_everything_works(shop):
    path = _hand_purchase(shop)
    body = api(shop, "GET", path, perms=PERMS)
    assert [float(body[key]) for key in PURCHASE_HIDDEN] == [98712, 296136, 7728, 303864]
    changed = api(shop, "PATCH", path, {"purchase_total": 1000}, perms=PERMS)
    assert float(changed["total_with_shipping"]) == 8728
    listed = api(shop, "GET", "/purchase/by-supplier?sort_by=purchase_total", perms=PERMS)
    assert float(listed["items"][0]["purchase_total"]) == 1000
    api(shop, "DELETE", path, status=204, perms=PERMS)
    assert _stored_purchase(shop) == []


# ---------------------------------------------------------------------------
# (n) 注文1件の売上は、売上の一覧と同じ決まり
# ---------------------------------------------------------------------------


def test_n_single_order_matches_the_sales_list(shop):
    order = make(shop, shipped=None)
    path = f"/orders/{order.order_id}/financial"
    keys = ("revenue_amount", "purchase_cost", "gross_profit")
    made = api(shop, "POST", path, {}, status=201, perms=PERMS)
    assert [made[key] for key in keys] == [None, None, None]
    assert [api(shop, "GET", path, perms=PERMS)[key] for key in keys] == [None, None, None]

    confirm(shop, order.order_id)
    ship(shop, order.order_id)
    single = api(shop, "GET", path, perms=PERMS)
    row = row_of(sales_list(shop), order)
    assert [float(single[key]) for key in keys] == [
        float(row[key]) for key in ("revenue_amount", "cost_total", "gross_profit")]
    assert float(single["gross_profit_rate"]) == float(row["gross_profit_rate"])


# ---------------------------------------------------------------------------
# (o) 守り: 払い・利益の項目を返す受け口を、数え漏らさない
# ---------------------------------------------------------------------------

_MONEY_NAMES = frozenset({
    "purchase_amount", "purchase_total", "purchase_shipping", "total_with_shipping", "purchase_cost", "cost_total",
    "cost_jpy", "unit_cost", "subtotal", "gross_profit", "gross_margin", "profit_jpy",
})

# 払いを見る権限が無い人には隠すことを、この試験の (i)(m) で確かめた受け口
_HIDING_CHECKED = frozenset({
    ("GET", "/orders/{order_id}/allocations"),
    ("PUT", "/orders/{order_id}/items/{order_item_id}/allocations"),
    ("POST", "/orders/{order_id}/purchase/confirm"),
    ("POST", "/orders/{order_id}/purchase/unconfirm"),
    # 返品の検品の4つは test_order_returns_pg の k12 で確かめた
    ("GET", "/orders/{order_id}/returns"),
    ("POST", "/orders/{order_id}/returns/preview"),
    ("POST", "/orders/{order_id}/returns"),
    ("POST", "/orders/{order_id}/returns/{return_id}/void"),
    ("POST", "/orders/{order_id}/financial"),
    ("GET", "/orders/{order_id}/financial"),
    ("PATCH", "/orders/{order_id}/financial"),
    ("GET", "/financials/monthly"),
    ("GET", "/financials/orders"),
    ("POST", "/orders/{order_id}/purchase"),
    ("GET", "/orders/{order_id}/purchase"),
    ("PATCH", "/orders/{order_id}/purchase"),
    ("PATCH", "/orders/{order_id}/purchase/status"),
    ("GET", "/purchase/by-supplier"),
    ("GET", "/analytics/summary"),
    ("GET", "/analytics/revenue-summary"),
    ("GET", "/analytics/channels"),
})

# 隠さなくてよい受け口: 設計 §4-4 で今の権限のままと決めた画面（見積・請求書）
_QUOTE_REASON = "見積の画面は今の権限のまま（設計 §4-4）"
_INVOICE_REASON = "請求書の画面は今の権限のまま（設計 §4-4）"
_NOT_HIDDEN = {
    **{key: _QUOTE_REASON for key in (
        ("GET", "/quotes"),
        ("GET", "/quotes/{quote_id}"),
        ("POST", "/quotes"),
        ("PATCH", "/quotes/{quote_id}"),
        ("POST", "/quotes/{quote_id}/send"),
        ("POST", "/quotes/{quote_id}/approve"),
        ("POST", "/quotes/{quote_id}/reject"),
    )},
    **{key: _INVOICE_REASON for key in (
        ("GET", "/invoices"),
        ("POST", "/invoices/preview"),
        ("GET", "/invoices/{invoice_id}"),
        ("POST", "/invoices/from-quote/{quote_id}"),
        ("POST", "/invoices"),
        ("PATCH", "/invoices/{invoice_id}"),
        ("POST", "/invoices/{invoice_id}/issue"),
        ("PUT", "/invoices/{invoice_id}/items/{item_id}/sources"),
        ("POST", "/invoices/{invoice_id}/pay"),
        ("POST", "/invoices/{invoice_id}/void"),
        ("POST", "/invoices/{invoice_id}/paypal-link"),
        ("POST", "/invoices/{invoice_id}/paypal-confirm"),
    )},
    **{key: "受け口ごと orders.view_cost が必須（test_order_costs_pg で確かめる）" for key in (
        ("GET", "/orders/{order_id}/costs"),
        ("PATCH", "/orders/{order_id}/costs"),
    )},
    # 次の5つは、カード c2 の §3 で理由つきで一覧に入れると決めた受け口
    ("GET", "/purchase-orders/{po_id}"): "発注書は今は使わない。使い始める便で orders.view_cost を付ける（設計 D67）",
    ("POST", "/purchase-orders"): "発注書は今は使わない。使い始める便で orders.view_cost を付ける（設計 D67）",
    ("GET", "/orders/{order_id}/items"): "subtotal は売る値段の小計で、払いではない",
    ("POST", "/orders/{order_id}/items"): "subtotal は売る値段の小計で、払いではない",
    ("GET", "/tcg/analysis-dashboard/llm-usage"): "cost_jpy は AI の利用料で、注文の払いではない",
}


def _money_fields(annotation, seen: frozenset = frozenset()) -> set[str]:
    """応答の型（入れ子を含む）にある、払いか利益の項目。"""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if annotation in seen:
            return set()
        inside = seen | {annotation}
        found = {f"{annotation.__name__}.{name}"
                 for name in (*annotation.model_fields, *annotation.model_computed_fields) if name in _MONEY_NAMES}
        for field in annotation.model_fields.values():
            found |= _money_fields(field.annotation, inside)
        return found
    return set().union(*[_money_fields(arg, seen) for arg in get_args(annotation)])


def test_o_every_money_answer_is_accounted_for():
    from app.main import app

    collected = {}
    for route in app.routes:
        if not isinstance(route, APIRoute) or route.response_model is None:
            continue
        fields = _money_fields(route.response_model)
        if fields:
            for method in route.methods:
                collected[(method, route.path.removeprefix("/api/v1"))] = sorted(fields)
    listed = _HIDING_CHECKED | _NOT_HIDDEN.keys()
    assert _HIDING_CHECKED <= collected.keys() and not (_HIDING_CHECKED & _NOT_HIDDEN.keys())
    assert {key: value for key, value in collected.items() if key not in listed} == {}


# ---------------------------------------------------------------------------
# (k) 他社の注文は入らない（アプリと同じ権限の利用者）
# ---------------------------------------------------------------------------


def test_k_other_tenant_orders_are_not_counted(shop, monkeypatch):
    today(monkeypatch, date(2026, 6, 15))
    mine = make(shop)
    company, contact = _company(shop, OTHER)
    make(shop, price=9000, tenant_id=OTHER, company=company, contact=contact)

    assert _scalar(shop, "SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = 'salesanchor_app'") is False
    _sql(shop, "GRANT USAGE ON SCHEMA public TO salesanchor_app")
    _sql(shop, "GRANT SELECT ON ALL TABLES IN SCHEMA public TO salesanchor_app")
    url = shop.pg[2].set(username="salesanchor_app", password="apppass")
    app_user = SimpleNamespace(pg=(shop.pg[0], shop.pg[1], url), ids=shop.ids)

    listed = sales_list(app_user)
    assert [r["order_id"] for r in listed["items"]] == [mine.order_id] and float(listed["revenue_total"]) == 6600
    month = monthly(app_user, 2026, 6)
    assert (month["count"], float(month["revenue_total"]), float(month["gross_profit_total"])) == (1, 6600, 3000)
    assert summary(app_user)["orders"]["total_revenue"] == 6600
    assert revenue_summary(app_user, "2026-06")["revenue"]["actual"] == 6600
    assert chart(app_user)["2026-06"] == 6600 and goal_revenue(app_user) == 6600
    assert api(app_user, "GET", "/dashboard", perms=PERMS)["order_total_amount"] == 6600


# ---------------------------------------------------------------------------
# (l) 守り: 注文の合計を足す式を戻さない
# ---------------------------------------------------------------------------

_SUM_TOTAL = re.compile(r"\bSUM\s*\([^)]*\btotal_amount\b", re.I)
_ORDERS_TABLE = re.compile(r"\b(?:FROM|JOIN)\s+(?:[\w{}]+\.)?(?:orders\b|\{orders\w*\}|\{table\('orders'\)\})", re.I)


def _sql_strings(tree: ast.AST):
    inner = {id(part) for node in ast.walk(tree) if isinstance(node, ast.JoinedStr) for part in node.values}
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            yield node.lineno, "".join(
                str(p.value) if isinstance(p, ast.Constant) else "{" + ast.unparse(p.value) + "}" for p in node.values)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in inner:
            yield node.lineno, node.value


def test_l_no_query_sums_order_totals():
    assert _SUM_TOTAL.search("COALESCE(SUM(o.total_amount), 0)") and _ORDERS_TABLE.search("FROM {orders_t} o")
    root = Path(__file__).resolve().parent.parent / "app"
    found = []
    for path in sorted(root.rglob("*.py")):
        for line, value in _sql_strings(ast.parse(path.read_text("utf-8"))):
            if _SUM_TOTAL.search(value) and _ORDERS_TABLE.search(value):
                found.append(f"{path.relative_to(root)}:{line}")
    assert found == []
