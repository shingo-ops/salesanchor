# ruff: noqa: F811
"""粗利の式・費用の必須入力・後から直す受け口の PostgreSQL 試験（compensation-page カード2 §5）。値はすべて架空。

土台は test_order_flow_pg と同じ使い捨て DB。請求の金額は、手計算と比べるために請求書の行を直接そろえる。
期待の数は式を呼ばず数字で書き、1行のコメントに計算の過程を書く。
"""
from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.routers import invoices as invoices_router
from app.services import fedex_ship
from tests.test_item_candidates_pg import OTHER, TID, _company, _scalar, _sql
from tests.test_item_candidates_pg import world as world  # noqa: F401  fixture
from tests.test_item_candidates_pg import world_template as world_template  # noqa: F401  fixture
from tests.test_item_sources_pg import _item
from tests.test_order_flow_pg import api, draft, issue, manual, order_of, run
from tests.test_order_sales_pg import PERMS, row_of, sales_list, summary, today
from tests.test_order_sales_pg import shop as shop  # noqa: F401  fixture

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

S = f"tenant_{TID}"


# ---------------------------------------------------------------------------
# 道具
# ---------------------------------------------------------------------------


def invoiced(env, *, sources: list | None = None, quantity: int = 3, tenant_id: int = TID, company=None,
             contact=None, **over) -> SimpleNamespace:
    """発行まで済んだ注文1件（支払い待ち）。"""
    items = [_item(env, env.ids.p1, sources or [manual(quantity, 1000)], quantity=quantity, price=2000)]
    doc = draft(env, items, tenant_id=tenant_id, company=company, contact=contact, **over)
    issue(env, doc["id"], tenant_id=tenant_id)
    schema = f"tenant_{tenant_id}"
    return SimpleNamespace(order_id=order_of(env, doc["id"], schema=schema)["id"], invoice_id=doc["id"], schema=schema)


def amounts(env, order, *, total, tax=0, duty=0, rate_jpy=None, rate_usd=None) -> None:
    """請求書の金額と為替を、手計算の数にそろえる。"""
    _sql(env, f"UPDATE {order.schema}.invoices SET total_amount = %s, tax_amount = %s, duty_amount = %s, "
              "exchange_rate_jpy = COALESCE(%s, exchange_rate_jpy), exchange_rate_usd = %s WHERE id = %s",
         (total, tax, duty, rate_jpy, rate_usd, order.invoice_id))


def pay(env, order, fee=0, **kw):
    return api(env, "POST", f"/invoices/{order.invoice_id}/pay", {"payment_fee": fee}, **kw)


def confirm(env, order, purchase_shipping=0, **kw):
    return api(env, "POST", f"/orders/{order.order_id}/purchase/confirm",
               {"purchase_shipping": purchase_shipping}, **kw)


def ship(env, order, shipping_fee=0, **kw):
    body = {"tracking_number": "TRACK-1"}
    if shipping_fee is not None:
        body["shipping_fee"] = shipping_fee
    return api(env, "POST", f"/orders/{order.order_id}/ship", body, **kw)


def confirmed_shipping(env, order, fee, currency: str, est=None) -> None:
    _sql(env, f"UPDATE {order.schema}.order_shipping_details SET confirmed_shipping_fee = %s, "
              "confirmed_currency = %s, est_shipping_fee = %s WHERE order_id = %s",
         (fee, currency, est, order.order_id))


def sale(env, order, **kw) -> dict:
    return row_of(sales_list(env, **kw), order)


def money(row: dict) -> tuple:
    return tuple(None if row[k] is None else float(row[k]) for k in ("cost_total", "gross_profit"))


def shipped(env, *, fee=50, purchase_shipping=100, shipping_fee=200, **over) -> SimpleNamespace:
    """請求の円 6000（合計 6600 − 消費税 600）、仕入れ 3000 の発送済みの注文。"""
    order = invoiced(env, **over)
    amounts(env, order, total=6600, tax=600)
    pay(env, order, fee)
    confirm(env, order, purchase_shipping)
    ship(env, order, shipping_fee)
    return order


def supplier(env, *, price_excludes_tax: bool = True) -> int:
    supplier_id = _scalar(env, "INSERT INTO public.suppliers (name) VALUES ('架空の仕入先') RETURNING id")
    _sql(env, f"INSERT INTO {S}.tenant_supplier_tax_settings (tenant_id, supplier_id, price_excludes_tax) "
              "VALUES (%s, %s, %s)", (TID, supplier_id, price_excludes_tax))
    return supplier_id


def use_supplier(env, order, supplier_id: int, unit_cost: int) -> None:
    _sql(env, f"UPDATE {S}.order_item_allocations SET supplier_id = %s WHERE unit_cost = %s AND order_item_id IN "
              f"(SELECT id FROM {S}.order_items WHERE order_id = %s)", (supplier_id, unit_cost, order.order_id))


def confirmed_on(env, order, at: str) -> None:
    """仕入れを確定した時刻をそろえる。税率は土台に 2020-01-01 から 10% の行がある。"""
    _sql(env, f"UPDATE {S}.order_item_allocations SET confirmed_at = %s WHERE order_item_id IN "
              f"(SELECT id FROM {S}.order_items WHERE order_id = %s)", (at, order.order_id))


# ---------------------------------------------------------------------------
# (a) 手計算の見本
# ---------------------------------------------------------------------------


def test_a1_yen_with_all_three_costs(shop):
    order = shipped(shop)
    assert money(sale(shop, order)) == (3350, 2650)  # 費用 3000+100+50+200=3350、粗利 6000−3350


def test_a2_tax_and_duty_are_not_billed(shop):
    order = invoiced(shop)
    amounts(shop, order, total=10000, tax=800, duty=1200)
    pay(shop, order)
    confirm(shop, order)
    ship(shop, order)
    assert money(sale(shop, order)) == (3000, 5000)  # 請求の円 10000−800−1200=8000、粗利 8000−3000


def test_a3_foreign_currency_is_floored_per_item(shop):
    _sql(shop, "INSERT INTO public.app_fx_rate_history (currency, rate_jpy, fetched_at) VALUES ('USD', 151.37, NOW())")
    order = invoiced(shop, currency="USD")
    amounts(shop, order, total="110.50", tax="10.00", duty="0.50", rate_jpy="151.37")
    pay(shop, order, 4.41)
    confirm(shop, order, 500)
    ship(shop, order, 1200)
    # 請求の円 floor(100.00×151.37)=15137、手数料 floor(4.41×151.37=667.54)=667、費用 3000+500+667+1200=5367
    assert money(sale(shop, order)) == (5367, 9770)


def test_a4_tax_excluded_supplier(shop):
    order = shipped(shop, fee=0, purchase_shipping=0, shipping_fee=0)
    use_supplier(shop, order, supplier(shop), 1000)
    assert money(sale(shop, order)) == (3300, 2700)  # 仕入れ floor(3000×1.10)=3300、粗利 6000−3300
    body = api(shop, "POST", f"/orders/{order.order_id}/financial", {}, status=201, perms=PERMS)
    assert float(body["purchase_cost"]) == 3300


def test_a5_zero_fees(shop):
    order = shipped(shop, fee=0, purchase_shipping=0, shipping_fee=0)
    assert money(sale(shop, order)) == (3000, 3000)  # 6000−3000


def test_a6_confirmed_usd_shipping_needs_no_input(shop):
    order = invoiced(shop)
    amounts(shop, order, total=6600, tax=600, rate_usd="150.5")
    pay(shop, order)
    confirm(shop, order)
    confirmed_shipping(shop, order, "10.01", "USD")
    ship(shop, order, None)  # 円に直せる確定送料があるので、発送送料は送らない
    assert money(sale(shop, order)) == (4506, 1494)  # 発送 floor(10.01×150.5=1506.505)=1506、6000−3000−1506
    assert _scalar(shop, f"SELECT est_shipping_fee FROM {S}.order_shipping_details WHERE order_id = %s",
                   (order.order_id,)) is None


def test_a7_estimate_only_when_the_confirmed_fee_cannot_be_converted(shop):
    order = invoiced(shop)
    amounts(shop, order, total=6600, tax=600)
    pay(shop, order)
    confirm(shop, order)
    confirmed_shipping(shop, order, "10", "EUR")
    assert ship(shop, order, None, status=422)["detail"] == "order_shipping_fee_required"
    ship(shop, order, 800)
    assert money(sale(shop, order)) == (3800, 2200)  # EUR は円に直せないので見込み 800、6000−3000−800


def test_a8_other_costs(shop):
    order = shipped(shop, fee=0, purchase_shipping=0, shipping_fee=0)
    body = {"wise_fee": 100, "exchange_fee": 50.9, "outsource_fee": 200, "packing_fee": 30, "ad_cost": 10,
            "refund_amount": 5, "return_fee": 5.99}
    made = api(shop, "POST", f"/orders/{order.order_id}/financial", body, status=201, perms=PERMS)
    assert money(sale(shop, order)) == (3400, 2600)  # その他 100+50+200+30+10+5+5=400、6000−3000−400
    assert (float(made["purchase_cost"]), float(made["cost_total"]), float(made["gross_profit"])) == (3000, 3400, 2600)
    assert float(made["operating_profit_with_tax_refund"]) == 2872  # 2600 + floor(3000×10÷110)=272


def test_a9_loss(shop):
    order = shipped(shop, fee=0, purchase_shipping=0, shipping_fee=100, sources=[manual(3, 2500)])
    assert money(sale(shop, order)) == (7600, -1600)  # 6000−7500−100


def test_a10_two_sources_and_only_the_marked_supplier_gets_tax(shop):
    sources = [manual(1, 700, "甲の架空提供者"), manual(1, 800, "乙の架空提供者"), manual(1, 900, "丙の架空提供者")]
    order = shipped(shop, fee=0, purchase_shipping=0, shipping_fee=0, sources=sources)
    use_supplier(shop, order, supplier(shop), 900)
    use_supplier(shop, order, supplier(shop, price_excludes_tax=False), 800)
    assert money(sale(shop, order)) == (2490, 3510)  # 700+800+floor(900×1.10)=990 → 2490、6000−2490


@pytest.mark.parametrize("confirmed_at,cost,gross", [
    ("2026-06-07 23:59:00+09", 3303, 2697),  # 10%: floor(3003×1.10=3303.3)
    ("2026-06-08 00:00:00+09", 3363, 2637),  # 12%: floor(3003×1.12=3363.36)
])
def test_a11_tax_rate_of_the_japanese_confirmation_day(shop, confirmed_at, cost, gross):
    _sql(shop, "INSERT INTO public.tax_rates (rate_percent, effective_from) VALUES (12, DATE '2026-06-08')")
    order = shipped(shop, fee=0, purchase_shipping=0, shipping_fee=0, sources=[manual(3, 1001)])
    use_supplier(shop, order, supplier(shop), 1001)
    confirmed_on(shop, order, confirmed_at)
    assert money(sale(shop, order)) == (cost, gross)


def test_a12_no_tax_rate_row_leaves_the_cost_unknown(shop):
    order = shipped(shop)
    use_supplier(shop, order, supplier(shop), 1000)
    confirmed_on(shop, order, "2019-01-01 12:00:00+09")  # その日に有効な税率の行が無い
    row = sale(shop, order)
    assert money(row) == (None, None) and row["missing_costs"] == []
    assert sales_list(shop)["uncosted_orders"] == 1


# ---------------------------------------------------------------------------
# (b) 空の費用は入力待ち。0 を入れると粗利が出る
# ---------------------------------------------------------------------------

_EMPTY = {
    "purchase_shipping": "UPDATE {s}.order_purchase_details SET purchase_shipping = NULL WHERE order_id = {o}",
    "payment_fee": "UPDATE {s}.invoices SET payment_fee = NULL WHERE id = {i}",
    "shipping_fee": "UPDATE {s}.order_shipping_details SET est_shipping_fee = NULL WHERE order_id = {o}",
}


@pytest.mark.parametrize("name", list(_EMPTY))
def test_b_each_missing_cost_hides_the_profit_until_it_is_entered(shop, name):
    order = shipped(shop, fee=0, purchase_shipping=0, shipping_fee=0)
    _sql(shop, _EMPTY[name].format(s=S, o=order.order_id, i=order.invoice_id))
    listed = sales_list(shop)
    row = row_of(listed, order)
    assert row["missing_costs"] == [name] and money(row) == (None, None) and row["gross_profit_rate"] is None
    assert listed["uncosted_orders"] == 1 and float(listed["cost_total"]) == 0
    costs = api(shop, "GET", f"/orders/{order.order_id}/costs", perms=PERMS)
    assert costs["missing_costs"] == [name] and costs[name] is None

    fixed = api(shop, "PATCH", f"/orders/{order.order_id}/costs", {name: 0}, perms=PERMS)
    assert fixed["missing_costs"] == [] and float(fixed[name]) == 0
    assert money(sale(shop, order)) == (3000, 3000)


def test_b2_all_missing_in_the_fixed_order_and_not_before_shipping(shop):
    order = invoiced(shop)
    row = sale(shop, order)
    assert row["missing_costs"] == []  # 発送前は今と同じ
    costs = api(shop, "GET", f"/orders/{order.order_id}/costs", perms=PERMS)
    assert costs["missing_costs"] == ["purchase_shipping", "payment_fee", "shipping_fee"]
    assert costs["payment_fee_currency"] == "JPY" and costs["shipping_fee_confirmed"] is False


# ---------------------------------------------------------------------------
# (c) どの画面でも同じ粗利
# ---------------------------------------------------------------------------


def test_c_the_same_profit_everywhere(shop, monkeypatch):
    today(monkeypatch, __import__("datetime").date(2026, 6, 15))
    order = shipped(shop)
    _sql(shop, f"UPDATE {S}.orders SET created_at = '2026-06-01 12:00:00+09', "
               "shipped_at = '2026-06-10 12:00:00+09' WHERE id = %s", (order.order_id,))
    single = api(shop, "POST", f"/orders/{order.order_id}/financial", {}, status=201, perms=PERMS)
    listed = sales_list(shop)
    month = api(shop, "GET", "/financials/monthly?year=2026&month=6", perms=PERMS)
    board = summary(shop)["orders"]
    totals = api(shop, "GET", "/analytics/revenue-summary?month=2026-06", perms=PERMS)
    assert [float(single["gross_profit"]), float(row_of(listed, order)["gross_profit"]),
            float(listed["gross_profit_total"]), float(month["gross_profit_total"]), board["gross_profit"],
            totals["gross_margin"]["amount"]] == [2650] * 6
    assert abs(float(listed["gross_profit_rate"]) - 2650 / 6000) < 1e-6
    assert board["gross_profit_margin"] == 44.2 and board["cost_coverage_rate"] == 100.0


# ---------------------------------------------------------------------------
# (d) 入金・確定・発送は空で断る。0 は通る
# ---------------------------------------------------------------------------


def _state(env, order) -> tuple:
    return (
        _sql(env, f"SELECT status, shipped_at FROM {S}.orders WHERE id = %s", (order.order_id,)),
        _sql(env, f"SELECT status, payment_fee FROM {S}.invoices WHERE id = %s", (order.invoice_id,)),
        _sql(env, f"SELECT purchase_shipping FROM {S}.order_purchase_details WHERE order_id = %s", (order.order_id,)),
        _sql(env, f"SELECT est_shipping_fee, tracking_number FROM {S}.order_shipping_details WHERE order_id = %s",
             (order.order_id,)),
    )


def _refused(env, order, path: str, bodies: list) -> None:
    before = _state(env, order)
    for body in bodies:
        response = run(env, [("POST", path, body)], perms=PERMS)[0]
        assert response.status_code == 422, (path, body, response.text)
    assert _state(env, order) == before


def test_d_pay_confirm_and_ship_need_the_cost_and_accept_zero(shop):
    order = invoiced(shop)
    _refused(shop, order, f"/invoices/{order.invoice_id}/pay",
             [None, {}, {"payment_fee": None}, {"payment_fee": -1}])
    pay(shop, order, 0)
    _refused(shop, order, f"/orders/{order.order_id}/purchase/confirm",
             [None, {}, {"purchase_shipping": None}, {"purchase_shipping": -1}, {"purchase_shipping": 1.5}])
    confirm(shop, order, 0)
    # 追跡番号の無い発送は別の断り（409）になるので、先に入れておく
    _sql(shop, f"UPDATE {S}.order_shipping_details SET tracking_number = 'T' WHERE order_id = %s", (order.order_id,))
    _refused(shop, order, f"/orders/{order.order_id}/ship",
             [None, {}, {"tracking_number": "T"}, {"tracking_number": "T", "shipping_fee": None}])
    # 今ある見込み送料があっても、空なら断る
    _sql(shop, f"UPDATE {S}.order_shipping_details SET est_shipping_fee = 900 WHERE order_id = %s", (order.order_id,))
    _refused(shop, order, f"/orders/{order.order_id}/ship", [{"tracking_number": "T"}])
    ship(shop, order, 0)
    assert _state(shop, order)[3][0][0] == 0
    assert sale(shop, order)["missing_costs"] == []


def test_d2_manual_payment_writes_the_fee_and_keeps_the_method(shop):
    order = invoiced(shop)
    method = f"SELECT payment_method FROM {S}.invoices WHERE id = %s"
    before = _scalar(shop, method, (order.invoice_id,))
    pay(shop, order, 12.34)
    assert _scalar(shop, f"SELECT payment_fee FROM {S}.invoices WHERE id = %s", (order.invoice_id,)) == Decimal("12.34")
    assert _scalar(shop, method, (order.invoice_id,)) == before


# ---------------------------------------------------------------------------
# (e) 仕入れ送料は1行
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("has_row", [False, True])
def test_e_purchase_shipping_keeps_one_row(shop, has_row):
    order = invoiced(shop)
    pay(shop, order)
    rows = f"SELECT purchase_shipping, purchase_note FROM {S}.order_purchase_details WHERE order_id = %s"
    if has_row:
        api(shop, "POST", f"/orders/{order.order_id}/purchase", {"purchase_note": "架空"}, status=201, perms=PERMS)
    else:
        assert _sql(shop, rows, (order.order_id,)) == []
    first = confirm(shop, order, 300, perms=PERMS)
    assert float(first["purchase_shipping"]) == 300
    api(shop, "POST", f"/orders/{order.order_id}/purchase/unconfirm", perms=PERMS)
    confirm(shop, order, 450)
    assert _sql(shop, rows, (order.order_id,)) == [(Decimal("450"), "架空" if has_row else None)]


# ---------------------------------------------------------------------------
# (e2) 一度入れた送料は空に戻せない
# ---------------------------------------------------------------------------


def _blanking(order) -> list[tuple]:
    base = f"/orders/{order.order_id}"
    return [
        ("PATCH", f"{base}/purchase", {"purchase_shipping": None}),
        ("DELETE", f"{base}/purchase", None),
        ("PATCH", f"{base}/shipping", {"est_shipping_fee": None}),
    ]


def _blanking_refused(env, order) -> None:
    before = _state(env, order)
    for method, path, body in _blanking(order):
        response = api(env, method, path, body, status=409, perms=PERMS)
        assert response["detail"] == "order_cost_cannot_be_blank", (method, path)
        assert _state(env, order) == before, (method, path)


def test_e2_an_entered_cost_cannot_be_cleared(shop):
    _blanking_refused(shop, shipped(shop))


def test_e2_zero_is_a_value_and_can_be_sent(shop):
    order = shipped(shop, fee=0, purchase_shipping=0, shipping_fee=0)
    _blanking_refused(shop, order)
    base = f"/orders/{order.order_id}"
    api(shop, "PATCH", f"{base}/purchase", {"purchase_shipping": 0}, perms=PERMS)
    api(shop, "PATCH", f"{base}/shipping", {"est_shipping_fee": 0}, perms=PERMS)


def test_e2_an_empty_value_can_be_sent_before_confirming(shop):
    order = invoiced(shop)
    api(shop, "POST", f"/orders/{order.order_id}/purchase", {"purchase_note": "架空"}, status=201, perms=PERMS)
    patch_purchase, delete_purchase, patch_shipping = _blanking(order)
    for (method, path, body), status in ((patch_purchase, 200), (patch_shipping, 200), (delete_purchase, 204)):
        api(shop, method, path, body, status=status, perms=PERMS)


def test_e2_an_order_without_an_invoice_can_still_be_cleared(shop):
    order_id = _scalar(
        shop, f"INSERT INTO {S}.orders (tenant_id, company_id, order_number, total_amount) "
              "VALUES (%s,%s,'HAND-E',500) RETURNING id", (TID, shop.company),
    )
    order = SimpleNamespace(order_id=order_id)
    base = f"/orders/{order_id}"
    api(shop, "POST", f"{base}/purchase", {"purchase_shipping": 100}, status=201, perms=PERMS)
    api(shop, "POST", f"{base}/shipping", {"est_shipping_fee": 200}, status=201, perms=PERMS)
    patch_purchase, delete_purchase, patch_shipping = _blanking(order)
    for (method, path, body), status in ((patch_purchase, 200), (patch_shipping, 200)):
        api(shop, method, path, body, status=status, perms=PERMS)
    api(shop, "PATCH", f"{base}/purchase", {"purchase_shipping": 100}, perms=PERMS)
    api(shop, *delete_purchase, status=204, perms=PERMS)


# ---------------------------------------------------------------------------
# (f) PayPal の手数料の通貨と、FedEx の金額なし
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fee_currency,stored", [("USD", None), ("JPY", Decimal("40"))])
def test_f_paypal_fee_in_another_currency_is_left_empty(shop, monkeypatch, fee_currency, stored):
    order = invoiced(shop)
    _sql(shop, f"UPDATE {S}.invoices SET paypal_order_id = 'INV2-X' WHERE id = %s", (order.invoice_id,))

    async def _creds(db, tenant_id):
        return {"client_id": "x", "client_secret": "y", "environment": "sandbox"}

    monkeypatch.setattr(invoices_router, "_require_paypal_creds", _creds)
    monkeypatch.setattr(
        invoices_router.paypal_payments, "get_invoice_status",
        lambda *a, **k: {"ok": True, "paid": True, "fee": "40", "fee_currency": fee_currency,
                         "payment_date": None, "status_code": 200, "message": "OK"},
    )
    body = api(shop, "POST", f"/invoices/{order.invoice_id}/paypal-confirm", perms=PERMS | {"invoices.update"})
    assert body["status"] == "paid"  # 入金は止めない
    assert _scalar(shop, f"SELECT payment_fee FROM {S}.invoices WHERE id = %s", (order.invoice_id,)) == stored


@pytest.mark.parametrize("rating,fee,currency", [
    ([], None, None),
    ([{"surCharges": []}], None, None),
    ([{"totalNetCharge": 0, "currency": "JPY"}], Decimal("0"), "JPY"),
])
def test_f_fedex_without_an_amount_is_empty_not_zero(monkeypatch, rating, fee, currency):
    body = {"output": {"transactionShipments": [{
        "masterTrackingNumber": "T1",
        "pieceResponses": [{"packageDocuments": [{"encodedLabel": "AAAA"}]}],
        "shipmentRating": {"shipmentRateDetails": rating},
    }]}}
    monkeypatch.setattr(fedex_ship, "get_or_refresh_token", lambda *a, **k: "token")
    monkeypatch.setattr(fedex_ship.httpx, "post",
                        lambda *a, **k: SimpleNamespace(status_code=200, json=lambda: body, text=""))
    result = fedex_ship.create_shipment(
        tenant_id=TID, environment="sandbox", client_id="x", client_secret="y", account_number="000000000",
        shipper={}, recipient={}, service_type="INTERNATIONAL_PRIORITY", weight_kg=Decimal("1"),
    )
    assert (result.confirmed_fee, result.confirmed_currency) == (fee, currency)


# ---------------------------------------------------------------------------
# (g) /costs の権限・断り方・監査記録
# ---------------------------------------------------------------------------


def test_g_permissions(shop):
    order = invoiced(shop)
    path = f"/orders/{order.order_id}/costs"
    for perms in (frozenset({"orders.view"}), frozenset({"orders.view_cost"})):
        assert run(shop, [("GET", path, None)], perms=perms)[0].status_code == 403, sorted(perms)
    for perms in (frozenset({"orders.update"}), frozenset({"orders.view_cost"})):
        assert run(shop, [("PATCH", path, {"purchase_shipping": 1})], perms=perms)[0].status_code == 403, sorted(perms)


def test_g2_refusals_and_audit(shop):
    order = invoiced(shop)
    path = f"/orders/{order.order_id}/costs"

    def patch(body, status):
        return api(shop, "PATCH", path, body, status=status, perms=PERMS)

    assert patch({"payment_fee": 1}, 409)["detail"] == "order_payment_not_recorded"
    for body in ({"purchase_shipping": None}, {"shipping_fee": -1}, {"other": 1}):
        patch(body, 422)
    assert patch({}, 400)["detail"] == "no_fields_to_update"

    pay(shop, order, 30)
    amounts(shop, order, total=6600, tax=600, rate_usd="150")
    confirmed_shipping(shop, order, "5", "USD")
    assert patch({"shipping_fee": 1, "purchase_shipping": 9}, 409)["detail"] == "order_shipping_fee_confirmed"
    assert _sql(shop, f"SELECT 1 FROM {S}.order_purchase_details WHERE order_id = %s", (order.order_id,)) == []

    body = patch({"payment_fee": 45, "purchase_shipping": 0}, 200)
    assert (float(body["payment_fee"]), float(body["purchase_shipping"]), float(body["shipping_fee"]),
            body["shipping_fee_confirmed"], body["missing_costs"]) == (45, 0, 750, True, [])
    old, new = _sql(shop, f"SELECT old_data, new_data FROM {S}.audit_logs WHERE action = 'update_costs' "
                          "AND record_id = %s", (order.order_id,))[0]
    old, new = (json.loads(v) if isinstance(v, str) else v for v in (old, new))
    assert old == {"payment_fee": "30.00", "purchase_shipping": None}
    assert new == {"payment_fee": "45", "purchase_shipping": 0}


def test_g2b_patch_waits_while_the_order_row_is_locked(shop):
    order = invoiced(shop)
    pay(shop, order, 30)
    # 手数料だけの直しは注文を指す行を書かないので、待つのは受け口が取る注文の行の鍵だけ
    waiting = ("SELECT COUNT(*) FROM pg_stat_activity WHERE datname = current_database() "
               "AND wait_event_type = 'Lock' AND query LIKE '%%FOR UPDATE%%'")
    # with は後ろから閉じるので、失敗しても鍵を放してから PATCH の終わりを待つ
    with ThreadPoolExecutor(max_workers=1) as pool, shop.pg[1].connect() as holder:
        holder.exec_driver_sql(f"SELECT id FROM {S}.orders WHERE id = {int(order.order_id)} FOR UPDATE")
        patched = pool.submit(api, shop, "PATCH", f"/orders/{order.order_id}/costs", {"payment_fee": 45},
                              perms=PERMS)
        deadline = time.monotonic() + 30
        while _scalar(shop, waiting, ()) == 0:
            assert not patched.done(), "注文の行の鍵を待たずに終わった"
            assert time.monotonic() < deadline, "鍵を待つ取引が現れない"
            time.sleep(0.05)
        holder.rollback()
        assert float(patched.result(timeout=30)["payment_fee"]) == 45


def test_g2c_patch_takes_the_invoice_lock_before_the_order_lock(shop):
    order = invoiced(shop)
    pay(shop, order, 30)
    waiting = ("SELECT COUNT(*) FROM pg_stat_activity WHERE datname = current_database() "
               "AND wait_event_type = 'Lock' AND query LIKE '%%FOR UPDATE%%'")
    # with は後ろから閉じるので、失敗しても鍵を放してから PATCH の終わりを待つ
    with ThreadPoolExecutor(max_workers=1) as pool, shop.pg[1].connect() as holder, shop.pg[1].connect() as probe:
        holder.exec_driver_sql(f"SELECT id FROM {S}.invoices WHERE id = {int(order.invoice_id)} FOR UPDATE")
        patched = pool.submit(api, shop, "PATCH", f"/orders/{order.order_id}/costs", {"payment_fee": 45},
                              perms=PERMS)
        deadline = time.monotonic() + 30
        while _scalar(shop, waiting, ()) == 0:
            assert not patched.done(), "請求書の行の鍵を待たずに終わった"
            assert time.monotonic() < deadline, "鍵を待つ取引が現れない"
            time.sleep(0.05)
        # 請求書の鍵を待つ間は、注文の行の鍵を持っていない（持っていれば NOWAIT が失敗する）
        probe.exec_driver_sql(f"SELECT id FROM {S}.orders WHERE id = {int(order.order_id)} FOR UPDATE NOWAIT")
        probe.rollback()
        holder.rollback()
        assert float(patched.result(timeout=30)["payment_fee"]) == 45
    assert _scalar(shop, f"SELECT payment_fee FROM {S}.invoices WHERE id = %s", (order.invoice_id,)) == Decimal("45")


def test_g3_hand_made_order_and_other_tenant(shop):
    manual_order = _scalar(
        shop, f"INSERT INTO {S}.orders (tenant_id, company_id, order_number, total_amount) "
              "VALUES (%s,%s,'HAND-C',500) RETURNING id", (TID, shop.company),
    )
    body = api(shop, "PATCH", f"/orders/{manual_order}/costs", {"purchase_shipping": 1}, status=409, perms=PERMS)
    assert body["detail"] == "order_costs_need_invoice"

    company, contact = _company(shop, OTHER)
    invoiced(shop, tenant_id=OTHER, company=company, contact=contact)
    theirs = invoiced(shop, tenant_id=OTHER, company=company, contact=contact)
    # ほかの会社にだけある番号は 404
    assert _scalar(shop, f"SELECT COUNT(*) FROM {S}.orders WHERE id = %s", (theirs.order_id,)) == 0
    for method, sent in (("GET", None), ("PATCH", {"purchase_shipping": 1})):
        response = api(shop, method, f"/orders/{theirs.order_id}/costs", sent, status=404, perms=PERMS)
        assert response["detail"] == "not_found:order"


# ---------------------------------------------------------------------------
# (h) 1か月 1,000 件でも 2 秒以内
# ---------------------------------------------------------------------------


def test_h_a_thousand_shipped_orders_are_listed_within_two_seconds(shop):
    first = shipped(shop)
    _sql(shop, f"""
        WITH inv AS (
            INSERT INTO {S}.invoices (tenant_id, company_id, invoice_number, currency, total_amount, tax_amount,
                                      amount_jpy, status, paid_at, payment_fee)
            SELECT %s, %s, 'LOAD-' || n, 'JPY', 6600, 600, 6600, 'paid', NOW(), 50 FROM generate_series(1, 999) n
            RETURNING id, invoice_number
        ), ord AS (
            INSERT INTO {S}.orders (tenant_id, company_id, invoice_id, order_number, total_amount, currency, status,
                                    shipped_at, reservation_timing)
            SELECT %s, %s, id, invoice_number, 6600, 'JPY', 'completed', NOW(), 'none' FROM inv RETURNING id
        ), item AS (
            INSERT INTO {S}.order_items (tenant_id, order_id, product_name, quantity, unit_price, subtotal)
            SELECT %s, id, '架空の商品', 3, 2000, 6000 FROM ord RETURNING id
        ), alloc AS (
            INSERT INTO {S}.order_item_allocations (order_item_id, source_kind, source_name, quantity, unit_cost)
            SELECT id, 'C_manual', '架空の相手', 3, 1000 FROM item
        ), purchase AS (
            INSERT INTO {S}.order_purchase_details (order_id, tenant_id, purchase_shipping)
            SELECT id, %s, 100 FROM ord
        )
        INSERT INTO {S}.order_shipping_details (order_id, tenant_id, est_shipping_fee) SELECT id, %s, 200 FROM ord
    """, (TID, shop.company, TID, shop.company, TID, TID, TID))
    sales_list(shop)  # 1回目はアプリの読み込みを含むので測らない
    started = time.perf_counter()
    listed = sales_list(shop)
    elapsed = time.perf_counter() - started
    assert listed["count"] == 1000 and float(listed["gross_profit_total"]) == 2650 * 1000
    assert row_of(listed, first)["missing_costs"] == []
    assert elapsed < 2.0, elapsed
