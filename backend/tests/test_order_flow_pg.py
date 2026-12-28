# ruff: noqa: F811
"""請求書の発行で注文を作り、取り置き・入金・取り消しが動くことの PostgreSQL 試験（便2-API の A）。値はすべて架空。

土台は test_item_candidates_pg と同じ使い捨て DB。受け口は本物の DB に HTTP で呼ぶ。
(p) 取り置きのずれは、各試験の終わりの `assert_no_drift` で見る:
自社在庫の行ごとに「引当済み − 注文の reserved_qty の合計」が、始めに入れた手での分（MANUAL）と同じ。
"""
from __future__ import annotations

import asyncio
import os
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.dependencies import reset_tenant_context, set_tenant_context
from app.services import order_flow
from app.services.tenant import create_tenant_schema
from tests.test_item_candidates_pg import ADMIN_PERMS, TID, _company, _scalar, _sql, client, own
from tests.test_item_candidates_pg import ids as ids  # noqa: F401  fixture
from tests.test_item_candidates_pg import pg as pg  # noqa: F401  fixture
from tests.test_item_candidates_pg import v102 as v102  # noqa: F401  fixture
from tests.test_item_candidates_pg import world as world  # noqa: F401  fixture
from tests.test_item_sources_pg import _item

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

S = f"tenant_{TID}"
PERMS = ADMIN_PERMS | {"orders.update", "orders.confirm_purchase", "orders.view", "orders.view_cost"}
TIMINGS = ("on_issue", "on_payment", "on_purchase", "none")


# ---------------------------------------------------------------------------
# 道具
# ---------------------------------------------------------------------------


def run(env, requests: list[tuple], *, tenant_id: int = TID, perms: frozenset = PERMS) -> list:
    """(method, path, json) を同じアプリに同時に送る。返事の列を返す。"""

    async def _run():
        async with client(env, perms=perms, tenant_id=tenant_id) as c:
            return await asyncio.gather(
                *[c.request(m, f"/api/v1{p}", json=body) for m, p, body in requests]
            )

    return asyncio.run(_run())


def api(env, method: str, path: str, body=None, *, status: int = 200, tenant_id: int = TID, perms: frozenset = PERMS):
    res = run(env, [(method, path, body)], tenant_id=tenant_id, perms=perms)[0]
    assert res.status_code == status, (method, path, res.status_code, res.text)
    return res.json() if res.content else None


def set_timing(env, timing: str, tenant_id: int = TID) -> None:
    _sql(env, "UPDATE public.tenant_settings SET reservation_timing = %s WHERE tenant_id = %s", (timing, tenant_id))


def draft(env, items: list, *, tenant_id: int = TID, company=None, contact=None, **over) -> dict:
    body = {
        "company_id": company or env.company, "contact_id": contact or env.contact,
        "shipping": {"mode": "none"}, "items": items, **over,
    }
    return api(env, "POST", "/invoices", body, status=201, tenant_id=tenant_id)


def issue(env, invoice_id: int, **kw):
    return api(env, "POST", f"/invoices/{invoice_id}/issue", **kw)


def pay(env, invoice_id: int, **kw):
    return api(env, "POST", f"/invoices/{invoice_id}/pay", **kw)


def void(env, invoice_id: int, **kw):
    return api(env, "POST", f"/invoices/{invoice_id}/void", {"reason": "架空の理由"}, **kw)


def own_item(env, product_id: int, own_id: int, quantity: int, *, price: int = 2000, **over) -> dict:
    return _item(env, product_id, [{"row_id": f"own-{own_id}", "quantity": quantity}], quantity=quantity,
                 price=price, **over)


def issued(env, items: list, **over) -> dict:
    doc = draft(env, items, **over)
    issue(env, doc["id"])
    return doc


def order_of(env, invoice_id: int, *, schema: str = S) -> dict:
    rows = _sql(
        env,
        f"SELECT id, order_number, status, paid_at, reservation_timing FROM {schema}.orders WHERE invoice_id = %s",
        (invoice_id,),
    )
    assert len(rows) == 1, rows
    return dict(zip(("id", "order_number", "status", "paid_at", "reservation_timing"), rows[0]))


def stock(env, own_id: int) -> tuple[int, int]:
    return _sql(env, f"SELECT physical_qty, reserved_qty FROM {S}.own_inventory WHERE id = %s", (own_id,))[0]


def allocations(env, order_id: int, *, schema: str = S) -> list[tuple]:
    """(source_kind, own_inventory_id, quantity, reserved_qty, shipped_qty) の列。"""
    return _sql(
        env,
        f"SELECT a.source_kind, a.own_inventory_id, a.quantity, a.reserved_qty, a.shipped_qty "
        f"FROM {schema}.order_item_allocations a JOIN {schema}.order_items i ON i.id = a.order_item_id "
        f"WHERE i.order_id = %s ORDER BY i.sort_order, i.id, a.sort_order, a.id",
        (order_id,),
    )


def manual_own(env, product_id: int, *, manual: int = 0, **kw) -> int:
    """自社在庫の行を作り、手での取り置き分を入れる。"""
    own_id = own(env, product_id, **kw)
    if manual:
        _sql(env, f"UPDATE {S}.own_inventory SET reserved_qty = %s WHERE id = %s", (manual, own_id))
    env.manual[own_id] = manual
    return own_id


def assert_no_drift(env) -> None:
    for own_id, manual in env.manual.items():
        reserved = stock(env, own_id)[1]
        held = _scalar(
            env, f"SELECT COALESCE(SUM(reserved_qty), 0) FROM {S}.order_item_allocations WHERE own_inventory_id = %s",
            (own_id,),
        )
        assert reserved - held == manual, (own_id, reserved, held, manual)


@pytest.fixture
def env(world):
    world.manual = {}
    yield world
    assert_no_drift(world)


def counts(env) -> tuple:
    return tuple(
        _scalar(env, f"SELECT COUNT(*) FROM {S}.{t}")
        for t in ("orders", "order_items", "order_item_allocations", "order_shipping_details")
    )


def _new_tenant(env, tenant_id: int) -> None:
    """全部の移行を流した後に、tenant.py で会社の部屋を新しく作る。"""

    async def _make():
        engine = create_async_engine(env.pg[2])
        try:
            async with engine.begin() as conn:
                await conn.exec_driver_sql(
                    "INSERT INTO public.tenants (id, tenant_code, tenant_name, company_name) "
                    f"VALUES ({tenant_id}, 'tenant_{tenant_id}', 'x', 'x') ON CONFLICT (id) DO NOTHING"
                )
                await create_tenant_schema(conn, tenant_id, admin_db=conn)
        finally:
            await engine.dispose()

    asyncio.run(_make())
    _sql(env, "INSERT INTO public.tenant_settings (tenant_id) VALUES (%s) ON CONFLICT DO NOTHING", (tenant_id,))


# ---------------------------------------------------------------------------
# (a) K1: 発行1件に注文1件
# ---------------------------------------------------------------------------


def test_a_draft_has_no_order_and_issue_makes_one(env):
    own_id = manual_own(env, env.ids.p1, physical=5)
    doc = draft(env, [own_item(env, env.ids.p1, own_id, 2)])
    assert counts(env) == (0, 0, 0, 0)
    issue(env, doc["id"])
    assert counts(env) == (1, 1, 1, 1)
    assert stock(env, own_id) == (5, 2)


def test_a_issuing_the_same_invoice_twice_at_once_makes_one_order(env):
    own_id = manual_own(env, env.ids.p1, physical=5)
    doc = draft(env, [own_item(env, env.ids.p1, own_id, 2)])
    path = f"/invoices/{doc['id']}/issue"
    results = run(env, [("POST", path, None), ("POST", path, None)])
    assert sorted(r.status_code for r in results) == [200, 400], [r.text for r in results]
    assert counts(env) == (1, 1, 1, 1)
    assert stock(env, own_id) == (5, 2)


def test_a_failure_in_the_middle_of_the_items_rolls_everything_back(env):
    own_id = manual_own(env, env.ids.p1, physical=5)
    doc = draft(env, [own_item(env, env.ids.p1, own_id, 1), own_item(env, env.ids.p1, own_id, 1, price=3000)])
    # 2行目の注文の商品行で失敗させる
    _sql(env, "CREATE FUNCTION public.fail_second_item() RETURNS trigger LANGUAGE plpgsql AS "
              "$$ BEGIN IF NEW.sort_order = 1 THEN RAISE EXCEPTION 'injected'; END IF; RETURN NEW; END $$")
    _sql(env, f"CREATE TRIGGER fail_second BEFORE INSERT ON {S}.order_items "
              "FOR EACH ROW EXECUTE FUNCTION public.fail_second_item()")
    assert run(env, [("POST", f"/invoices/{doc['id']}/issue", None)])[0].status_code == 500
    assert _scalar(env, f"SELECT status FROM {S}.invoices WHERE id = %s", (doc["id"],)) == "draft"
    assert counts(env) == (0, 0, 0, 0)
    assert stock(env, own_id) == (5, 0)


# (b) K1: 見積 → 承認 → 請求書 → 発行を、tenant.py で新しく作った会社でも通す


def test_b_quote_to_issue_works_in_a_newly_created_tenant(env):
    new_id = 963
    _new_tenant(env, new_id)
    company, contact = _company(env, new_id)
    own_id = own(env, env.ids.p1, physical=5, tenant_id=new_id)
    quote = api(env, "POST", "/quotes", {
        "company_id": company, "contact_id": contact, "items": [own_item(env, env.ids.p1, own_id, 2)],
    }, status=201, tenant_id=new_id)
    api(env, "POST", f"/quotes/{quote['id']}/send", tenant_id=new_id)
    api(env, "POST", f"/quotes/{quote['id']}/approve", tenant_id=new_id)
    invoice = api(env, "POST", f"/invoices/from-quote/{quote['id']}", status=201, tenant_id=new_id)
    issue(env, invoice["id"], tenant_id=new_id)
    order = order_of(env, invoice["id"], schema=f"tenant_{new_id}")
    assert order["status"] == "awaiting_payment" and order["reservation_timing"] == "on_issue"
    assert allocations(env, order["id"], schema=f"tenant_{new_id}") == [("A_own", own_id, 2, 2, 0)]
    pay(env, invoice["id"], tenant_id=new_id)
    assert order_of(env, invoice["id"], schema=f"tenant_{new_id}")["status"] == "sourcing"


# ---------------------------------------------------------------------------
# (c) K2: 注文の中身が請求書と同じ
# ---------------------------------------------------------------------------


def test_c_order_values_are_the_invoice_values(env):
    own_id = manual_own(env, env.ids.p1, physical=5, price=900, unit="Box")
    sources = [
        {"row_id": f"own-{own_id}", "quantity": 2},
        {"manual": {"source_name": "架空の相手", "unit_cost": 800}, "quantity": 3},
    ]
    doc = draft(env, [_item(env, env.ids.p1, sources, quantity=5, price=2000, weight=1.5, name_en="Fake box"),
                      _item(env, env.ids.p2, [], quantity=1, price=500)],
                currency="JPY", internal_note="社内の架空の備考", notes="お客様向け")
    issue(env, doc["id"])
    order = order_of(env, doc["id"])
    assert order["order_number"] == "ORD-" + _scalar(env, f"SELECT invoice_number FROM {S}.invoices WHERE id = %s",
                                                     (doc["id"],))
    assert order["status"] == "awaiting_payment" and order["paid_at"] is None
    header = "company_id, contact_id, currency, total_amount, shipping_fee"
    assert _sql(env, f"SELECT {header} FROM {S}.orders WHERE id = %s", (order["id"],)) == \
        _sql(env, f"SELECT {header} FROM {S}.invoices WHERE id = %s", (doc["id"],))
    assert _scalar(env, f"SELECT notes FROM {S}.orders WHERE id = %s", (order["id"],)) is None

    item_columns = ("product_id, product_name, name_en, condition, unit, bundle_size, weight, hs_code, quantity, "
                    "unit_price, subtotal, sort_order")
    mine = _sql(env, f"SELECT invoice_item_id, {item_columns} FROM {S}.order_items WHERE order_id = %s "
                     "ORDER BY sort_order, id", (order["id"],))
    theirs = _sql(env, f"SELECT id, {item_columns} FROM {S}.invoice_items WHERE invoice_id = %s "
                       "ORDER BY sort_order, id", (doc["id"],))
    assert mine == theirs and len(mine) == 2
    rate = _scalar(env, f"SELECT exchange_rate_usd FROM {S}.invoices WHERE id = %s", (doc["id"],))
    assert {r[0] for r in _sql(env, f"SELECT exchange_rate_usd FROM {S}.order_items WHERE order_id = %s",
                               (order["id"],))} == {rate}

    columns = ("source_kind, supplier_id, own_inventory_id, source_name, quantity, unit_cost, feed_row_id, "
               "feed_posted_at, unit, bundle_size, sort_order")
    prefixed = ", ".join(f"s.{c}" for c in columns.split(", "))
    mine = _sql(env, f"SELECT i.invoice_item_id, {prefixed} FROM {S}.order_item_allocations s "
                     f"JOIN {S}.order_items i ON i.id = s.order_item_id WHERE i.order_id = %s "
                     "ORDER BY i.sort_order, s.sort_order, s.id", (order["id"],))
    theirs = _sql(env, f"SELECT i.id, {prefixed} FROM {S}.invoice_item_sources s "
                       f"JOIN {S}.invoice_items i ON i.id = s.invoice_item_id WHERE i.invoice_id = %s "
                       "ORDER BY i.sort_order, s.sort_order, s.id", (doc["id"],))
    assert mine == theirs and len(mine) == 2
    assert _scalar(env, f"SELECT COUNT(*) FROM {S}.order_shipping_details WHERE order_id = %s", (order["id"],)) == 1


# ---------------------------------------------------------------------------
# (d) K5・K6: 4-3 の表（発行・入金・キャンセル・取り消し）
# ---------------------------------------------------------------------------


# 設定ごとの「発行の後」「入金の後」の取り置きの数（q=3）
_RESERVED = {"on_issue": (3, 3), "on_payment": (0, 3), "on_purchase": (0, 0), "none": (0, 0)}


@pytest.mark.parametrize("timing", TIMINGS)
def test_d_issue_and_pay_reserve_by_the_setting(env, timing):
    set_timing(env, timing)
    own_id = manual_own(env, env.ids.p1, physical=5, manual=1)
    after_issue, after_pay = _RESERVED[timing]
    doc = issued(env, [own_item(env, env.ids.p1, own_id, 3)])
    order = order_of(env, doc["id"])
    assert order["reservation_timing"] == timing
    assert stock(env, own_id) == (5, 1 + after_issue)
    assert allocations(env, order["id"]) == [("A_own", own_id, 3, after_issue, 0)]
    pay(env, doc["id"])
    order = order_of(env, doc["id"])
    assert order["status"] == "sourcing" and order["paid_at"] is not None
    assert stock(env, own_id) == (5, 1 + after_pay)
    assert allocations(env, order["id"]) == [("A_own", own_id, 3, after_pay, 0)]


@pytest.mark.parametrize("timing", TIMINGS)
@pytest.mark.parametrize("path", ["cancel_unpaid", "cancel_paid", "void"])
def test_d_cancel_and_void_return_everything(env, timing, path):
    set_timing(env, timing)
    own_id = manual_own(env, env.ids.p1, physical=5, manual=1)
    doc = issued(env, [own_item(env, env.ids.p1, own_id, 3)])
    order = order_of(env, doc["id"])
    if path == "cancel_paid":
        pay(env, doc["id"])
    if path == "void":
        void(env, doc["id"])
    else:
        api(env, "POST", f"/orders/{order['id']}/cancel")
    assert order_of(env, doc["id"])["status"] == "cancelled"
    assert stock(env, own_id) == (5, 1)
    assert allocations(env, order["id"]) == [("A_own", own_id, 3, 0, 0)]
    status = _scalar(env, f"SELECT status FROM {S}.invoices WHERE id = %s", (doc["id"],))
    assert status == ("paid" if path == "cancel_paid" else "voided")


def test_d_issue_is_refused_when_own_stock_is_short(env):
    own_id = manual_own(env, env.ids.p1, physical=5)
    # 同じ自社在庫を2つの商品行で使う時は、合計で見る
    doc = draft(env, [own_item(env, env.ids.p1, own_id, 3), own_item(env, env.ids.p1, own_id, 2, price=3000)])
    _sql(env, f"UPDATE {S}.own_inventory SET physical_qty = 4 WHERE id = %s", (own_id,))
    detail = issue(env, doc["id"], status=409)["detail"]
    assert (detail["code"], detail["required"], detail["available"]) == ("order_stock_short", 5, 4)
    assert counts(env) == (0, 0, 0, 0) and stock(env, own_id) == (4, 0)


def test_d_payment_takes_what_it_can_when_short(env):
    set_timing(env, "on_payment")
    own_id = manual_own(env, env.ids.p1, physical=5)
    doc = issued(env, [own_item(env, env.ids.p1, own_id, 3)])
    _sql(env, f"UPDATE {S}.own_inventory SET physical_qty = 2 WHERE id = %s", (own_id,))
    pay(env, doc["id"])
    order = order_of(env, doc["id"])
    assert order["status"] == "sourcing"
    assert stock(env, own_id) == (2, 2)
    assert allocations(env, order["id"]) == [("A_own", own_id, 3, 2, 0)]


# ---------------------------------------------------------------------------
# (e) 設計の例
# ---------------------------------------------------------------------------


def _create_order_direct(env, invoice_id: int, **kw) -> int:
    async def _run():
        engine = create_async_engine(env.pg[2])
        try:
            async with async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)() as db:
                await set_tenant_context(db, TID)
                order_id = await order_flow.create_order_from_invoice(db, TID, invoice_id, actor_user_id=None, **kw)
                await db.commit()
                await reset_tenant_context(db, TID)
                return order_id
        finally:
            await engine.dispose()

    return asyncio.run(_run())


def paid_invoice_without_order(env, items: list) -> SimpleNamespace:
    """D27: この便の前に入金済みになった請求書（注文が無い）。"""
    doc = draft(env, items)
    _sql(env, f"UPDATE {S}.invoices SET status = 'paid', paid_at = '2026-01-02' WHERE id = %s", (doc["id"],))
    order_id = _create_order_direct(env, doc["id"], reserve=False)
    return SimpleNamespace(invoice_id=doc["id"], order_id=order_id)


def test_e_paid_invoice_becomes_sourcing_order_without_reserving(env):
    own_id = manual_own(env, env.ids.p1, physical=5)
    made = paid_invoice_without_order(env, [own_item(env, env.ids.p1, own_id, 3)])
    order = order_of(env, made.invoice_id)
    assert order["status"] == "sourcing" and order["paid_at"] is not None
    assert stock(env, own_id) == (5, 0)
    assert allocations(env, made.order_id) == [("A_own", own_id, 3, 0, 0)]
    with pytest.raises(order_flow.OrderFlowError) as again:
        _create_order_direct(env, made.invoice_id)
    assert again.value.code == "order_already_exists"


# ---------------------------------------------------------------------------
# (f) K7: 最後の1個を2つの接続から同時に発行する
# ---------------------------------------------------------------------------


def _race_issue(env, first: dict, second: dict) -> None:
    results = run(env, [("POST", f"/invoices/{first['id']}/issue", None),
                        ("POST", f"/invoices/{second['id']}/issue", None)])
    codes = sorted(r.status_code for r in results)
    assert codes == [200, 409], [r.text for r in results]
    refused = next(r for r in results if r.status_code == 409)
    assert refused.json()["detail"]["code"] == "order_stock_short", refused.text


def test_f_last_one_goes_to_exactly_one_of_two(env):
    own_id = manual_own(env, env.ids.p1, physical=0)
    for n in range(50):
        _sql(env, f"UPDATE {S}.own_inventory SET physical_qty = %s WHERE id = %s", (n + 1, own_id))
        first = draft(env, [own_item(env, env.ids.p1, own_id, 1)])
        second = draft(env, [own_item(env, env.ids.p1, own_id, 1)])
        _race_issue(env, first, second)
        assert stock(env, own_id) == (n + 1, n + 1)


def test_f_two_products_in_reverse_order_do_not_deadlock(env):
    a = manual_own(env, env.ids.p1, physical=0)
    b = manual_own(env, env.ids.p2, physical=0)
    for n in range(50):
        _sql(env, f"UPDATE {S}.own_inventory SET physical_qty = %s WHERE id IN (%s, %s)", (n + 1, a, b))
        first = draft(env, [own_item(env, env.ids.p1, a, 1), own_item(env, env.ids.p2, b, 1)])
        second = draft(env, [own_item(env, env.ids.p2, b, 1), own_item(env, env.ids.p1, a, 1)])
        _race_issue(env, first, second)
        assert stock(env, a) == stock(env, b) == (n + 1, n + 1)


# ---------------------------------------------------------------------------
# (g) 入金と取り消しを同時に送る
# ---------------------------------------------------------------------------


def test_g_pay_and_void_at_once_keep_invoice_and_order_together(env):
    own_id = manual_own(env, env.ids.p1, physical=100)
    for n in range(20):
        set_timing(env, ("on_issue", "on_payment")[n % 2])
        doc = issued(env, [own_item(env, env.ids.p1, own_id, 1)])
        requests = [("POST", f"/invoices/{doc['id']}/pay", None),
                    ("POST", f"/invoices/{doc['id']}/void", {"reason": "架空の理由"})]
        if n % 4 >= 2:
            requests.reverse()
        results = run(env, requests)
        assert sorted(r.status_code for r in results) == [200, 400], [r.text for r in results]
        invoice = _scalar(env, f"SELECT status FROM {S}.invoices WHERE id = %s", (doc["id"],))
        order = order_of(env, doc["id"])
        assert (invoice, order["status"]) in (("paid", "sourcing"), ("voided", "cancelled"))
        held = allocations(env, order["id"])[0][3]
        assert held == (1 if invoice == "paid" else 0)
        assert_no_drift(env)
