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
from tests.test_item_candidates_pg import ADMIN_PERMS, OTHER, TID, _company, _scalar, _sql, client, feed, own
from tests.test_item_candidates_pg import world as world  # noqa: F401  fixture
from tests.test_item_candidates_pg import world_template as world_template  # noqa: F401  fixture
from tests.test_item_sources_pg import _item
from tests.test_tcg_work_matching_integration import SCHEMA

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
    return api(env, "POST", f"/invoices/{invoice_id}/pay", {"payment_fee": 0}, **kw)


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
        requests = [("POST", f"/invoices/{doc['id']}/pay", {"payment_fee": 0}),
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


# ---------------------------------------------------------------------------
# 仕入れ中の道具
# ---------------------------------------------------------------------------


def view(env, order_id: int, **kw) -> dict:
    return api(env, "GET", f"/orders/{order_id}/allocations", **kw)


def put(env, order_id: int, order_item_id: int, sources: list, **kw):
    return api(env, "PUT", f"/orders/{order_id}/items/{order_item_id}/allocations", {"allocations": sources}, **kw)


def confirm(env, order_id: int, **kw):
    return api(env, "POST", f"/orders/{order_id}/purchase/confirm", {"purchase_shipping": 0}, **kw)


def unconfirm(env, order_id: int, **kw):
    return api(env, "POST", f"/orders/{order_id}/purchase/unconfirm", **kw)


def manual(quantity: int, cost: int | None = 800, name: str = "架空の相手") -> dict:
    return {"manual": {"source_name": name, "unit_cost": cost}, "quantity": quantity}


def item_and_allocations(env, order_id: int, index: int = 0) -> tuple[int, list[dict]]:
    item = view(env, order_id)["items"][index]
    return item["order_item_id"], item["allocations"]


def snapshot(env, order_id: int) -> tuple:
    """断られた後に何も変わっていないことを見るための控え。"""
    return (
        _sql(env, f"SELECT status, paid_at, shipped_at FROM {S}.orders WHERE id = %s", (order_id,)),
        _sql(
            env,
            f"SELECT a.id, a.quantity, a.unit_cost, a.reserved_qty, a.shipped_qty, a.confirmed_at "
            f"FROM {S}.order_item_allocations a JOIN {S}.order_items i ON i.id = a.order_item_id "
            "WHERE i.order_id = %s ORDER BY a.id",
            (order_id,),
        ),
        _sql(env, f"SELECT id, physical_qty, reserved_qty FROM {S}.own_inventory ORDER BY id"),
    )


# ---------------------------------------------------------------------------
# (d) K5: 4-3 の表（確定前の数の増減・確定・確定の取り消し）
# ---------------------------------------------------------------------------

# 設定ごとの取り置きの数: (発行, 入金前に4へ増やす, 入金, 5へ増やす, 3へ減らす, 確定, 確定の取り消し)
_CELLS = {
    "on_issue": (2, 4, 4, 5, 3, 3, 3),
    "on_payment": (0, 0, 4, 5, 3, 3, 3),
    "on_purchase": (0, 0, 0, 0, 0, 3, 0),
    "none": (0, 0, 0, 0, 0, 0, 0),
}


@pytest.mark.parametrize("timing", TIMINGS)
def test_d_every_cell_of_change_confirm_and_unconfirm(env, timing):
    set_timing(env, timing)
    own_id = manual_own(env, env.ids.p1, physical=10, manual=1)
    doc = issued(env, [_item(env, env.ids.p1, [{"row_id": f"own-{own_id}", "quantity": 2}], quantity=5, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    item_id, (first,) = item_and_allocations(env, order_id)

    def expect(reserved: int, quantity: int) -> None:
        assert stock(env, own_id) == (10, 1 + reserved)
        assert allocations(env, order_id)[0] == ("A_own", own_id, quantity, reserved, 0)

    def change(quantity: int, *extra: dict) -> None:
        put(env, order_id, item_id, [{"id": first["id"], "quantity": quantity}, *extra])

    cells = _CELLS[timing]
    expect(cells[0], 2)
    change(4)
    expect(cells[1], 4)
    pay(env, doc["id"])
    expect(cells[2], 4)
    change(5)
    expect(cells[3], 5)
    change(3)
    expect(cells[4], 3)
    change(3, manual(2))
    expect(cells[4], 3)
    confirm(env, order_id)
    expect(cells[5], 3)
    assert order_of(env, doc["id"])["status"] == "awaiting_shipping"
    assert put(env, order_id, item_id, [manual(5)], status=409)["detail"] == "order_allocation_confirmed"
    unconfirm(env, order_id)
    expect(cells[6], 3)
    assert order_of(env, doc["id"])["status"] == "sourcing"
    assert all(a["confirmed_at"] is None for a in item_and_allocations(env, order_id)[1])
    # 残した行の番号は変わらない。自社を外すと、取り置いている分が全部戻る
    assert item_and_allocations(env, order_id)[1][0]["id"] == first["id"]
    put(env, order_id, item_id, [manual(5)])
    assert stock(env, own_id) == (10, 1)


@pytest.mark.parametrize("timing", TIMINGS)
def test_d_adding_own_stock_after_payment(env, timing):
    set_timing(env, timing)
    own_id = manual_own(env, env.ids.p1, physical=10, manual=1)
    doc = issued(env, [_item(env, env.ids.p1, [manual(1)], quantity=4, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    item_id, (first,) = item_and_allocations(env, order_id)
    keep = {"id": first["id"], "quantity": 1}
    added = {"row_id": f"own-{own_id}", "quantity": 3}
    pay(env, doc["id"])
    put(env, order_id, item_id, [keep, added])
    reserved = 3 if timing in ("on_issue", "on_payment") else 0
    assert stock(env, own_id) == (10, 1 + reserved)
    put(env, order_id, item_id, [keep])
    assert stock(env, own_id) == (10, 1)


def test_d_payment_setting_adds_before_payment_without_reserving(env):
    set_timing(env, "on_payment")
    own_id = manual_own(env, env.ids.p1, physical=10)
    doc = issued(env, [_item(env, env.ids.p1, [], quantity=3, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    item_id, _ = item_and_allocations(env, order_id)
    put(env, order_id, item_id, [{"row_id": f"own-{own_id}", "quantity": 3}])
    assert stock(env, own_id) == (10, 0)
    pay(env, doc["id"])
    assert stock(env, own_id) == (10, 3)


def test_d_confirm_is_refused_when_own_stock_cannot_cover(env):
    set_timing(env, "on_purchase")
    own_id = manual_own(env, env.ids.p1, physical=5)
    doc = issued(env, [own_item(env, env.ids.p1, own_id, 3)])
    pay(env, doc["id"])
    order_id = order_of(env, doc["id"])["id"]
    _sql(env, f"UPDATE {S}.own_inventory SET physical_qty = 2 WHERE id = %s", (own_id,))
    before = snapshot(env, order_id)
    assert confirm(env, order_id, status=409)["detail"]["code"] == "order_stock_short"
    assert snapshot(env, order_id) == before
    assert view(env, order_id)["items"][0]["allocations"][0]["short_qty"] == 1


def test_d_no_reserving_setting_confirms_with_a_warning(env):
    set_timing(env, "none")
    own_id = manual_own(env, env.ids.p1, physical=5)
    doc = issued(env, [own_item(env, env.ids.p1, own_id, 3)])
    pay(env, doc["id"])
    order_id = order_of(env, doc["id"])["id"]
    _sql(env, f"UPDATE {S}.own_inventory SET physical_qty = 1 WHERE id = %s", (own_id,))
    answer = confirm(env, order_id)
    assert answer["warnings"] == [{"product_name": "架空の商品", "short_qty": 2}]
    assert answer["status"] == "awaiting_shipping" and stock(env, own_id) == (1, 0)


# ---------------------------------------------------------------------------
# (d) K5・K6: 発送のマス。(e) 発送の例
# ---------------------------------------------------------------------------


def ship(env, order_id: int, tracking: str | None = "TRACK-1", **kw):
    body = {"shipping_fee": 0, **({} if tracking is None else {"tracking_number": tracking})}
    return api(env, "POST", f"/orders/{order_id}/ship", body, **kw)


def ready_to_ship(env, items: list) -> SimpleNamespace:
    """発行 → 入金 → 確定。"""
    doc = issued(env, items)
    pay(env, doc["id"])
    order_id = order_of(env, doc["id"])["id"]
    confirm(env, order_id)
    return SimpleNamespace(invoice_id=doc["id"], order_id=order_id)


@pytest.mark.parametrize("timing", TIMINGS)
def test_d_ship_takes_stock_out_in_every_setting(env, timing):
    set_timing(env, timing)
    own_id = manual_own(env, env.ids.p1, physical=5, manual=1)
    made = ready_to_ship(env, [own_item(env, env.ids.p1, own_id, 3)])
    ship(env, made.order_id)
    assert stock(env, own_id) == (2, 1)
    assert allocations(env, made.order_id) == [("A_own", own_id, 3, 0, 3)]
    assert order_of(env, made.invoice_id)["status"] == "completed"
    assert _sql(env, f"SELECT o.shipped_at IS NOT NULL, d.shipped_at IS NOT NULL, d.tracking_number "
                     f"FROM {S}.orders o JOIN {S}.order_shipping_details d ON d.order_id = o.id WHERE o.id = %s",
                (made.order_id,)) == [(True, True, "TRACK-1")]
    # 発送した後はキャンセルも、2度目の発送もできない
    before = snapshot(env, made.order_id)
    assert api(env, "POST", f"/orders/{made.order_id}/cancel", status=409)["detail"] == "order_status_not_allowed"
    assert ship(env, made.order_id, status=409)["detail"] == "order_status_not_allowed"
    assert snapshot(env, made.order_id) == before


def test_d_ship_needs_a_tracking_number_and_reads_the_shipping_row(env):
    own_id = manual_own(env, env.ids.p1, physical=5)
    made = ready_to_ship(env, [own_item(env, env.ids.p1, own_id, 2)])
    for tracking in (None, "  "):
        before = snapshot(env, made.order_id)
        assert ship(env, made.order_id, tracking, status=409)["detail"] == "order_tracking_missing"
        assert snapshot(env, made.order_id) == before
    path = f"/orders/{made.order_id}/shipping"
    assert api(env, "DELETE", path, status=409)["detail"] == "order_shipping_row_fixed"
    assert api(env, "POST", path, {}, status=409)["detail"] == "order_shipping_row_fixed"
    # 変更の受け口は shipped_at を受け取らない
    api(env, "PATCH", path, {"shipped_at": "2026-01-02T00:00:00Z"}, status=400)
    api(env, "PATCH", path, {"tracking_number": "SAVED-1", "shipped_at": "2026-01-02T00:00:00Z"})
    assert _scalar(env, f"SELECT shipped_at FROM {S}.order_shipping_details WHERE order_id = %s",
                   (made.order_id,)) is None
    ship(env, made.order_id, None)
    assert stock(env, own_id) == (3, 0)


def test_e_ship_does_not_eat_another_order_reservation(env):
    set_timing(env, "on_payment")
    own_id = manual_own(env, env.ids.p1, physical=5)
    mine = issued(env, [own_item(env, env.ids.p1, own_id, 1)])
    pay(env, mine["id"])
    set_timing(env, "none")
    other = ready_to_ship(env, [own_item(env, env.ids.p1, own_id, 2)])
    _sql(env, f"UPDATE {S}.own_inventory SET physical_qty = 2 WHERE id = %s", (own_id,))
    assert stock(env, own_id) == (2, 1)
    before = snapshot(env, other.order_id)
    assert ship(env, other.order_id, status=409)["detail"] == "order_ship_stock_short"
    assert snapshot(env, other.order_id) == before
    set_timing(env, "none")
    third = issued(env, [own_item(env, env.ids.p1, own_id, 1)])
    pay(env, third["id"])
    third_id = order_of(env, third["id"])["id"]
    confirm(env, third_id)
    ship(env, third_id)
    assert stock(env, own_id) == (1, 1)


# ---------------------------------------------------------------------------
# (e) 戻す数は、減った数ではなく、取り置いている数から決める
# ---------------------------------------------------------------------------


def test_e_release_is_decided_by_the_held_number(env):
    set_timing(env, "on_payment")
    own_id = manual_own(env, env.ids.p1, physical=5)
    doc = issued(env, [own_item(env, env.ids.p1, own_id, 5)])
    order_id = order_of(env, doc["id"])["id"]
    # ほかの注文の取り置き3（手での分として数える）
    _sql(env, f"UPDATE {S}.own_inventory SET reserved_qty = 3 WHERE id = %s", (own_id,))
    env.manual[own_id] = 3
    pay(env, doc["id"])
    item_id, (first,) = item_and_allocations(env, order_id)
    assert stock(env, own_id) == (5, 5) and first["reserved_qty"] == 2
    for quantity, reserved in ((4, 5), (2, 5), (1, 4)):
        put(env, order_id, item_id, [{"id": first["id"], "quantity": quantity}])
        assert stock(env, own_id) == (5, reserved), quantity


def test_e_paid_order_without_reservation_can_shrink_and_be_confirmed(env):
    own_id = manual_own(env, env.ids.p1, physical=5, manual=2)
    made = paid_invoice_without_order(env, [own_item(env, env.ids.p1, own_id, 3)])
    item_id, (first,) = item_and_allocations(env, made.order_id)
    put(env, made.order_id, item_id, [{"id": first["id"], "quantity": 2}])
    assert stock(env, own_id) == (5, 2)
    put(env, made.order_id, item_id, [{"id": first["id"], "quantity": 2}, manual(1)])
    confirm(env, made.order_id)
    assert stock(env, own_id) == (5, 4)
    assert order_of(env, made.invoice_id)["status"] == "awaiting_shipping"


# ---------------------------------------------------------------------------
# (h) K8: 請求・払い・見込み利益
# ---------------------------------------------------------------------------


def test_h_profit_in_yen_black_red_zero_and_empty(env):
    doc = issued(env, [_item(env, env.ids.p1, [manual(3, 1000)], quantity=3, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    item_id, (first,) = item_and_allocations(env, order_id)
    for cost, total, profit in ((1000, 3000, 3000), (2500, 7500, -1500), (2000, 6000, 0), (0, 0, 6000),
                                (None, None, None)):
        item = put(env, order_id, item_id, [{"id": first["id"], "quantity": 3, "unit_cost": cost}])["items"][0]
        assert (item["billed_jpy"], item["cost_jpy"], item["profit_jpy"]) == (6000, total, profit), cost
        assert item["allocations"][0]["subtotal"] == total and item["allocated_qty"] == 3
    # 割り当てが無い時は払いも利益も出さない
    item = put(env, order_id, item_id, [])["items"][0]
    assert (item["billed_jpy"], item["cost_jpy"], item["profit_jpy"], item["allocated_qty"]) == (6000, None, None, 0)


def test_h_foreign_currency_uses_the_rate_of_the_issue_day(env):
    rate = "INSERT INTO public.app_fx_rate_history (currency, rate_jpy, fetched_at) VALUES ('USD', %s, NOW())"
    _sql(env, rate, (151.37,))
    doc = issued(env, [_item(env, env.ids.p1, [manual(3, 2000)], quantity=3, price=19.99)], currency="USD")
    order_id = order_of(env, doc["id"])["id"]
    _sql(env, rate, (99,))  # 後の為替は使わない
    item = view(env, order_id)["items"][0]
    assert item["currency"] == "USD" and float(item["exchange_rate"]) == 151.37
    assert (item["billed_jpy"], item["cost_jpy"], item["profit_jpy"]) == (9077, 6000, 3077)
    _sql(env, f"UPDATE {S}.invoices SET exchange_rate_jpy = NULL WHERE id = %s", (doc["id"],))
    item = view(env, order_id)["items"][0]
    assert (item["billed_jpy"], item["cost_jpy"], item["profit_jpy"]) == (None, 6000, None)


# ---------------------------------------------------------------------------
# (i) K9: 確定できない時は、行が変わらない
# ---------------------------------------------------------------------------


def test_i_confirm_is_refused_and_nothing_changes(env):
    own_id = manual_own(env, env.ids.p1, physical=5)
    doc = issued(env, [_item(env, env.ids.p1, [{"row_id": f"own-{own_id}", "quantity": 2}], quantity=3, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    item_id, (first,) = item_and_allocations(env, order_id)
    keep = {"id": first["id"], "quantity": 2}

    def refused(code: str) -> None:
        before = snapshot(env, order_id)
        assert confirm(env, order_id, status=409)["detail"] == code
        assert snapshot(env, order_id) == before

    refused("order_status_not_allowed")  # 支払い待ち
    pay(env, doc["id"])
    refused("order_allocation_qty_mismatch")
    put(env, order_id, item_id, [keep, manual(1, None)])
    refused("order_allocation_cost_missing")
    before = snapshot(env, order_id)
    over = put(env, order_id, item_id, [keep, manual(2)], status=409)
    assert over["detail"] == "item_source_total_over" and snapshot(env, order_id) == before
    _sql(env, f"UPDATE {S}.orders SET status = 'trouble', trouble_reason = '架空' WHERE id = %s", (order_id,))
    refused("order_status_not_allowed")
    assert put(env, order_id, item_id, [keep], status=409)["detail"] == "order_status_not_allowed"
    assert unconfirm(env, order_id, status=409)["detail"] == "order_status_not_allowed"


def test_i_manual_order_is_not_handled_by_purchasing(env):
    order_id = _scalar(
        env,
        f"INSERT INTO {S}.orders (tenant_id, company_id, contact_id, order_number, status) "
        "VALUES (%s,%s,%s,'MANUAL-1','sourcing') RETURNING id",
        (TID, env.company, env.contact),
    )
    assert view(env, order_id)["items"] == []
    assert confirm(env, order_id, status=409)["detail"] == "order_status_not_allowed"


# ---------------------------------------------------------------------------
# (j) K10: 請求書の控えは、仕入れで変えても変わらない
# ---------------------------------------------------------------------------


def test_j_invoice_record_stays_when_the_supplier_is_changed(env):
    first_row = feed(env, env.ids.p1, supplier="甲の架空提供者", price=1000, qty=5, note="a")
    second_row = feed(env, env.ids.p1, supplier="乙の架空提供者", price=1100, qty=5, note="b")
    doc = issued(env, [_item(env, env.ids.p1, [{"row_id": first_row.row_id, "quantity": 2}], quantity=2, price=2000)])
    record = f"SELECT source_name, quantity, unit_cost, feed_row_id::text FROM {S}.invoice_item_sources ORDER BY id"
    before = _sql(env, record)
    order_id = order_of(env, doc["id"])["id"]
    item_id, _ = item_and_allocations(env, order_id)
    put(env, order_id, item_id, [{"row_id": second_row.row_id, "quantity": 2}])
    pay(env, doc["id"])
    confirm(env, order_id)
    assert _sql(env, record) == before and before[0][:3] == ("甲の架空提供者", 2, 1000)
    (chosen,) = item_and_allocations(env, order_id)[1]
    assert (chosen["source_name"], chosen["unit_cost"], chosen["feed_row_id"]) == (
        "乙の架空提供者", 1100, second_row.row_id)
    assert chosen["confirmed_at"] is not None


# ---------------------------------------------------------------------------
# (k) D53・D54
# ---------------------------------------------------------------------------


def _refused_put(env, order_id: int, item_id: int, source: dict, code: str) -> None:
    before = snapshot(env, order_id)
    assert put(env, order_id, item_id, [source], status=409)["detail"] == code
    assert snapshot(env, order_id) == before


def test_k_pack_row_refuses_a_forty_pack_set_and_box_rows_combine(env):
    packs = feed(env, env.ids.p1, supplier="甲の架空提供者", unit="Pack", qty=5)
    bundled = feed(env, env.ids.p1, supplier="乙の架空提供者", unit="Pack", bundle=40, qty=5)
    doc = issued(env, [_item(env, env.ids.p1, [{"row_id": packs.row_id, "quantity": 1}], quantity=3, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    item_id, _ = item_and_allocations(env, order_id)
    _refused_put(env, order_id, item_id, {"row_id": bundled.row_id, "quantity": 1}, "item_source_unit_mismatch")

    box = feed(env, env.ids.p1, supplier="丙の架空提供者", unit="Box", qty=5)
    own_id = manual_own(env, env.ids.p1, physical=5, unit="Box")
    doc = issued(env, [_item(env, env.ids.p1, [{"row_id": box.row_id, "quantity": 1}], quantity=3, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    item_id, (first,) = item_and_allocations(env, order_id)
    put(env, order_id, item_id, [{"id": first["id"], "quantity": 1}, {"row_id": f"own-{own_id}", "quantity": 2}])
    assert stock(env, own_id) == (5, 2)


@pytest.mark.parametrize("starts_with_source", [True, False])
def test_k_forty_pack_item_takes_only_forty_pack_sources(env, starts_with_source):
    bundled = feed(env, env.ids.p1, supplier="甲の架空提供者", unit="Pack", bundle=40, qty=5)
    loose = feed(env, env.ids.p1, supplier="乙の架空提供者", unit="Pack", qty=5, note="loose")
    loose_own = manual_own(env, env.ids.p1, physical=5)
    set_own = manual_own(env, env.ids.p1, physical=5, bundle=40)
    sources = [{"row_id": bundled.row_id, "quantity": 2}] if starts_with_source else []
    doc = issued(env, [_item(env, env.ids.p1, sources, quantity=2, price=50000, bundle_size=40)])
    order_id = order_of(env, doc["id"])["id"]
    item_id, _ = item_and_allocations(env, order_id)
    put(env, order_id, item_id, [])
    for row_id in (loose.row_id, f"own-{loose_own}"):
        _refused_put(env, order_id, item_id, {"row_id": row_id, "quantity": 1}, "item_source_unit_mismatch")
    put(env, order_id, item_id, [{"row_id": f"own-{set_own}", "quantity": 2}])
    assert stock(env, set_own) == (5, 2) and stock(env, loose_own) == (5, 0)


def test_k_an_unchanged_row_is_confirmed_after_the_post_is_gone(env):
    row = feed(env, env.ids.p1, supplier="甲の架空提供者", qty=5)
    doc = issued(env, [_item(env, env.ids.p1, [{"row_id": row.row_id, "quantity": 2}], quantity=3, price=2000)])
    pay(env, doc["id"])
    order_id = order_of(env, doc["id"])["id"]
    item_id, (first,) = item_and_allocations(env, order_id)
    _sql(env, f"UPDATE {SCHEMA}.analysis_results SET is_current = FALSE WHERE id = %s", (row.row_id,))
    # 数を増やすのは確かめ直すので断る。減らす・払いを直すのは通る
    _refused_put(env, order_id, item_id, {"id": first["id"], "quantity": 3}, "item_source_row_gone")
    put(env, order_id, item_id, [{"id": first["id"], "quantity": 1, "unit_cost": 1200}, manual(2)])
    assert confirm(env, order_id)["status"] == "awaiting_shipping"


def test_k_hidden_names_are_not_returned(env):
    own_id = manual_own(env, env.ids.p1, physical=5)
    row = feed(env, env.ids.p1, supplier="秘密の架空提供者", qty=5, unit="Box")
    doc = issued(env, [_item(env, env.ids.p1, [{"row_id": row.row_id, "quantity": 1},
                                               {"row_id": f"own-{own_id}", "quantity": 1}], quantity=2, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    _sql(env, "UPDATE public.tenant_settings SET orders_show_supplier_names = FALSE WHERE tenant_id = %s", (TID,))
    answer = view(env, order_id)
    assert "秘密の架空提供者" not in str(answer)
    for a in answer["items"][0]["allocations"]:
        assert (a["source_name"], a["supplier_id"], a["own_inventory_id"], a["feed_row_id"]) == (None,) * 4


# ---------------------------------------------------------------------------
# (l) K14: 別の会社・別の商品・別の状態の番号は通らない。権限の無い人は403
# ---------------------------------------------------------------------------


def test_l_foreign_numbers_are_refused(env):
    p1, p2 = env.ids.p1, env.ids.p2
    other_company_own = own(env, p1, tenant_id=OTHER)
    _sql(env, f"UPDATE tenant_{OTHER}.own_inventory SET id = 900001 WHERE id = %s", (other_company_own,))
    other_product_own = manual_own(env, p2)
    other_condition_own = manual_own(env, p1, condition="Case")
    other_product_row = feed(env, p2, supplier="丙の架空提供者")
    stopped = feed(env, p1, supplier="停止の架空提供者", note="s")
    _sql(env, "UPDATE public.suppliers SET is_active = FALSE WHERE id = %s", (stopped.supplier_id,))
    doc = issued(env, [_item(env, p1, [manual(1)], quantity=3, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    item_id, _ = item_and_allocations(env, order_id)
    for code, source in (
        ("item_source_row_gone", {"row_id": "own-900001", "quantity": 1}),
        ("item_source_not_allowed", {"row_id": f"own-{other_product_own}", "quantity": 1}),
        ("item_source_not_allowed", {"row_id": f"own-{other_condition_own}", "quantity": 1}),
        ("item_source_not_allowed", {"row_id": other_product_row.row_id, "quantity": 1}),
        ("item_source_not_allowed", {"row_id": stopped.row_id, "quantity": 1}),
        ("item_source_not_allowed", {"manual": {"supplier_id": stopped.supplier_id}, "quantity": 1}),
        ("item_source_not_allowed", {"manual": {"supplier_id": 999999}, "quantity": 1}),
        ("item_source_not_allowed", {"id": 999999, "quantity": 1}),
    ):
        _refused_put(env, order_id, item_id, source, code)
    # 別の会社から、この会社の注文の番号を送っても見えない
    view(env, order_id, status=404, tenant_id=OTHER)
    put(env, order_id, item_id, [], status=404, tenant_id=OTHER)
    confirm(env, order_id, status=404, tenant_id=OTHER)
    # 別の注文の商品行の番号は通らない
    other = issued(env, [_item(env, p1, [manual(1)], quantity=1, price=2000)])
    other_item, _ = item_and_allocations(env, order_of(env, other["id"])["id"])
    put(env, order_id, other_item, [], status=404)
    # 権限の無い人
    weak = frozenset({"orders.view", "orders.update"})
    put(env, order_id, item_id, [], status=403, perms=weak)
    confirm(env, order_id, status=403, perms=weak)
    unconfirm(env, order_id, status=403, perms=weak)
    view(env, order_id, status=403, perms=frozenset({"orders.update"}))


# ---------------------------------------------------------------------------
# (m) 4-2: 状態と操作の全部の組み合わせ
# ---------------------------------------------------------------------------

_STATES = ("awaiting_payment", "sourcing", "awaiting_shipping", "completed", "trouble", "cancelled")

# 操作 → {通る状態: 移った後の状態}。表に無い組は全部断る
_ALLOWED = {
    "pay": {"awaiting_payment": "sourcing"},
    "void": {"awaiting_payment": "cancelled"},
    "cancel": {"awaiting_payment": "cancelled", "sourcing": "cancelled", "awaiting_shipping": "cancelled",
               "trouble": "cancelled"},
    "allocations": {"awaiting_payment": "awaiting_payment", "sourcing": "sourcing"},
    "confirm": {"sourcing": "awaiting_shipping"},
    "unconfirm": {"awaiting_shipping": "sourcing"},
    "ship": {"awaiting_shipping": "completed"},
    "trouble": {"sourcing": "trouble", "awaiting_shipping": "trouble", "completed": "trouble"},
    "resolve": {"trouble": "sourcing"},
}


def _order_in(env, state: str) -> SimpleNamespace:
    """受け口だけを使って、その状態の注文を作る。"""
    doc = issued(env, [_item(env, env.ids.p1, [manual(2)], quantity=2, price=2000)])
    made = SimpleNamespace(invoice_id=doc["id"], order_id=order_of(env, doc["id"])["id"])
    if state == "awaiting_payment":
        return made
    if state == "cancelled":
        api(env, "POST", f"/orders/{made.order_id}/cancel")
        return made
    pay(env, made.invoice_id)
    if state in ("awaiting_shipping", "completed"):
        confirm(env, made.order_id)
    if state == "completed":
        ship(env, made.order_id)
    if state == "trouble":
        api(env, "POST", f"/orders/{made.order_id}/trouble", {"reason": "架空のトラブル"})
    return made


def _operation(env, name: str, made: SimpleNamespace):
    oid = made.order_id
    item_id, (first,) = item_and_allocations(env, oid)
    method, path, body = {
        "pay": ("POST", f"/invoices/{made.invoice_id}/pay", {"payment_fee": 0}),
        "void": ("POST", f"/invoices/{made.invoice_id}/void", {"reason": "架空の理由"}),
        "cancel": ("POST", f"/orders/{oid}/cancel", None),
        "allocations": ("PUT", f"/orders/{oid}/items/{item_id}/allocations",
                        {"allocations": [{"id": first["id"], "quantity": 2, "unit_cost": 1}]}),
        "confirm": ("POST", f"/orders/{oid}/purchase/confirm", {"purchase_shipping": 0}),
        "unconfirm": ("POST", f"/orders/{oid}/purchase/unconfirm", None),
        "ship": ("POST", f"/orders/{oid}/ship", {"tracking_number": "TRACK-2", "shipping_fee": 0}),
        "trouble": ("POST", f"/orders/{oid}/trouble", {"reason": "架空のトラブル2"}),
        "resolve": ("POST", f"/orders/{oid}/trouble/resolve", None),
    }[name]
    return run(env, [(method, path, body)])[0]


@pytest.mark.parametrize("state", _STATES)
def test_m_every_operation_in_every_state(env, state):
    made = _order_in(env, state)
    assert order_of(env, made.invoice_id)["status"] == state
    # 断られる操作を先に全部送り、行が変わらないことを見る
    for name, allowed in _ALLOWED.items():
        if state in allowed:
            continue
        before = snapshot(env, made.order_id)
        invoice = _sql(env, f"SELECT status, paid_at FROM {S}.invoices WHERE id = %s", (made.invoice_id,))
        res = _operation(env, name, made)
        # 入金と請求書の取り消しは請求書の操作。請求書の状態で断る（支払い済みのまま取り消せない）
        if name in ("pay", "void") and state in ("trouble", "completed", "sourcing", "awaiting_shipping"):
            assert res.status_code == 400, (state, name, res.text)
        else:
            assert res.status_code in (400, 409), (state, name, res.status_code, res.text)
        assert snapshot(env, made.order_id) == before, (state, name)
        assert _sql(env, f"SELECT status, paid_at FROM {S}.invoices WHERE id = %s", (made.invoice_id,)) == invoice
    for name, allowed in _ALLOWED.items():
        if state not in allowed:
            continue
        target = _order_in(env, state)
        res = _operation(env, name, target)
        assert res.status_code == 200, (state, name, res.text)
        assert order_of(env, target.invoice_id)["status"] == allowed[state], (state, name)


def test_m_resolve_returns_by_the_facts(env):
    for state in ("sourcing", "awaiting_shipping", "completed"):
        made = _order_in(env, state)
        api(env, "POST", f"/orders/{made.order_id}/trouble", {"reason": "架空のトラブル"})
        api(env, "POST", f"/orders/{made.order_id}/trouble/resolve")
        assert order_of(env, made.invoice_id)["status"] == state
        assert _scalar(env, f"SELECT trouble_reason FROM {S}.orders WHERE id = %s", (made.order_id,)) == "架空のトラブル"


def test_m_trouble_reason_is_trimmed_and_checked(env):
    made = _order_in(env, "sourcing")
    path = f"/orders/{made.order_id}/trouble"
    for reason in ("   ", "\t\t", "\n\n", "\u3000\u3000", "a" * 1001):
        api(env, "POST", path, {"reason": reason}, status=422)
    api(env, "POST", path, {}, status=422)
    assert order_of(env, made.invoice_id)["status"] == "sourcing"
    api(env, "POST", path, {"reason": " \t\u3000架空の理由\n\u3000 "})
    assert _scalar(env, f"SELECT trouble_reason FROM {S}.orders WHERE id = %s", (made.order_id,)) == "架空の理由"


# ---------------------------------------------------------------------------
# (n) 閉じた受け口と、返す項目
# ---------------------------------------------------------------------------

_CLOSING_PERMS = PERMS | {"orders.create", "orders.delete"}


def test_n_closed_entrances_and_new_response_values(env):
    doc = issued(env, [_item(env, env.ids.p1, [manual(1)], quantity=1, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    before = snapshot(env, order_id)
    item = {"product_name": "架空", "quantity": 1, "unit_price": 1, "subtotal": 1}
    for method, path, body, code in (
        ("POST", "/orders", {"company_id": env.company, "order_number": "X-1"}, "order_create_by_invoice"),
        ("DELETE", f"/orders/{order_id}", None, "order_delete_use_cancel"),
        ("POST", f"/orders/{order_id}/items", [item], "order_value_from_invoice"),
        ("PATCH", f"/orders/{order_id}/paid", {"paid": True}, "order_pay_by_invoice"),
    ):
        assert api(env, method, path, body, status=409, perms=_CLOSING_PERMS)["detail"] == code
        api(env, method, path, body, status=403, perms=frozenset({"orders.view"}))
    for field, value in (("invoice_id", 1), ("order_number", "X-2"), ("total_amount", 1), ("currency", "USD"),
                         ("status", "completed"), ("shipping_fee", 1), ("paid_at", "2026-01-01")):
        api(env, "PATCH", f"/orders/{order_id}", {field: value}, status=422)
    assert snapshot(env, order_id) == before
    assert _scalar(env, f"SELECT COUNT(*) FROM {S}.orders") == 1

    number = _scalar(env, f"SELECT invoice_number FROM {S}.invoices WHERE id = %s", (doc["id"],))
    one = api(env, "PATCH", f"/orders/{order_id}", {"notes": "架空の備考"})
    listed = api(env, "GET", "/orders")[0]
    for row in (one, api(env, "GET", f"/orders/{order_id}"), listed):
        assert (row["invoice_id"], row["invoice_number"], row["reservation_timing"], row["trouble_reason"],
                row["shipped_at"]) == (doc["id"], number, "on_issue", None, None)
    (line,) = api(env, "GET", f"/orders/{order_id}/items")
    assert line["bundle_size"] is None and line["invoice_item_id"] == doc["items"][0]["id"]


# ---------------------------------------------------------------------------
# (o) D57・D46: 自社在庫のページ
# ---------------------------------------------------------------------------

_STOCK_PERMS = PERMS | {"products.view", "products.update", "products.delete"}


def test_o_rows_used_by_an_open_order_are_protected(env):
    set_timing(env, "none")
    own_id = manual_own(env, env.ids.p1, physical=5, unit="Box")
    made = issued(env, [own_item(env, env.ids.p1, own_id, 2)])
    path = f"/own-inventory/{own_id}"

    def change(body: dict, status: int = 200) -> dict:
        return api(env, "PATCH", path, body, status=status, perms=_STOCK_PERMS)

    for body in ({"unit": None}, {"bundle_size": 40}, {"condition": "Case"}):
        assert change(body, 409)["detail"] == "own_inventory_used_by_order", body
    assert stock(env, own_id) == (5, 0)
    change({"unit_price": 1234, "note_ja": "架空", "unit": "Box", "expected_physical_qty": 5, "physical_qty": 6})
    api(env, "DELETE", path, status=409, perms=_STOCK_PERMS)
    # キャンセルした注文の行は、単位を変えられる。消すのは記録があるので断る
    api(env, "POST", f"/orders/{order_of(env, made['id'])['id']}/cancel")
    change({"unit": None})
    assert api(env, "DELETE", path, status=409, perms=_STOCK_PERMS)["detail"] == "own_inventory_in_use"


def test_o_manual_release_and_ship_stop_at_the_manual_part(env):
    own_id = manual_own(env, env.ids.p1, physical=10, manual=2)
    issued(env, [own_item(env, env.ids.p1, own_id, 3)])
    path = f"/own-inventory/{own_id}"
    one = api(env, "GET", path, perms=_STOCK_PERMS)
    listed = api(env, "GET", "/own-inventory", perms=_STOCK_PERMS)[0]
    for row in (one, listed):
        assert (row["reserved_qty"], row["order_reserved_qty"], row["manual_reserved_qty"]) == (5, 3, 2)
    for action in ("release", "ship"):
        answer = api(env, "POST", f"{path}/{action}", {"qty": 3}, status=409, perms=_STOCK_PERMS)
        assert answer["detail"] == "own_inventory_reserved_by_order"
        assert stock(env, own_id) == (10, 5)
    api(env, "POST", f"{path}/release", {"qty": 1}, status=204, perms=_STOCK_PERMS)
    api(env, "POST", f"{path}/ship", {"qty": 1}, status=204, perms=_STOCK_PERMS)
    assert stock(env, own_id) == (9, 3)
    env.manual[own_id] = 0


def test_settings_keep_the_values_that_are_not_sent(env):
    path = "/inventory/item-source-settings"
    perms = PERMS | {"products.view", "inventory.settings.manage"}
    assert api(env, "GET", path, perms=perms)["reservation_timing"] == "on_issue"
    assert api(env, "PUT", path, {"reservation_timing": "on_purchase"}, perms=perms) == {
        "invoice_show_supplier_names": True, "orders_show_supplier_names": True, "reservation_timing": "on_purchase"}
    assert api(env, "PUT", path, {"orders_show_supplier_names": False}, perms=perms)["reservation_timing"] == "on_purchase"
    api(env, "PUT", path, {"reservation_timing": "later"}, status=422, perms=perms)
    # 変えた設定は、次に作る注文から効く
    doc = issued(env, [_item(env, env.ids.p1, [manual(1)], quantity=1, price=2000)])
    assert order_of(env, doc["id"])["reservation_timing"] == "on_purchase"


# ---------------------------------------------------------------------------
# §2-5: 仕入れの詳細の受け口
# ---------------------------------------------------------------------------


def test_purchase_detail_takes_no_values_from_an_invoice_order(env):
    doc = issued(env, [_item(env, env.ids.p1, [manual(2, 700, "甲の架空提供者"), manual(1, 900, "乙の架空提供者")],
                             quantity=3, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    path = f"/orders/{order_id}/purchase"
    status_path = f"{path}/status"
    # 詳細の行が無くても404にせず、確定の道へ案内する
    assert api(env, "PATCH", status_path, status=409)["detail"] == "order_use_purchase_confirm"
    for field, value in (("supplier_name", "x"), ("purchase_amount", 1), ("purchase_total", 1),
                         ("purchase_quantity", 1)):
        assert api(env, "POST", path, {field: value}, status=409)["detail"] == "order_value_from_invoice"
    api(env, "POST", path, {"transaction_no": "T-1", "purchase_shipping": 500}, status=201)
    assert api(env, "PATCH", path, {"purchase_total": 1}, status=409)["detail"] == "order_value_from_invoice"
    api(env, "PATCH", path, {"purchase_date": "2026-01-02"})
    assert api(env, "PATCH", status_path, status=409)["detail"] == "order_use_purchase_confirm"

    # 確定の状態は POST と PATCH でも受け取らない。断った後、行は変わらない
    row = f"SELECT purchase_status, purchase_date, transaction_no, updated_at FROM {S}.order_purchase_details " \
          "WHERE order_id = %s"
    before = _sql(env, row, (order_id,))
    for value in ("confirmed", "", None):
        for method in ("POST", "PATCH"):
            answer = api(env, method, path, {"purchase_status": value, "transaction_no": "T-2"}, status=409)
            assert answer["detail"] == "order_use_purchase_confirm", (method, value)
    assert _sql(env, row, (order_id,)) == before

    manual_order = _scalar(
        env,
        f"INSERT INTO {S}.orders (tenant_id, company_id, contact_id, order_number, status) "
        "VALUES (%s,%s,%s,'MANUAL-2','sourcing') RETURNING id",
        (TID, env.company, env.contact),
    )
    api(env, "POST", f"/orders/{manual_order}/purchase",
        {"supplier_name": "手作りの架空提供者", "purchase_total": 100}, status=201)

    history = api(env, "GET", "/purchase/by-supplier?sort_by=purchase_total&sort_order=asc")
    rows = [(r["order_id"], r["supplier_name"], r["purchase_quantity"], r["purchase_total"] and float(r["purchase_total"]))
            for r in history["items"]]
    assert history["total"] == 3 and rows == [
        (manual_order, "手作りの架空提供者", None, 100.0),
        (order_id, "乙の架空提供者", 1, 900.0),
        (order_id, "甲の架空提供者", 2, 1400.0),
    ]
    found = api(env, "GET", "/purchase/by-supplier?supplier_name=甲の")
    assert [(r["order_id"], r["transaction_no"]) for r in found["items"]] == [(order_id, "T-1")]


# ---------------------------------------------------------------------------
# 便2-API の B §0: A の仕上げ（D16・D48・2-9）
# ---------------------------------------------------------------------------


def test_b0_a_shipped_order_in_trouble_cannot_be_cancelled(env):
    own_id = manual_own(env, env.ids.p1, physical=5, manual=1)
    made = ready_to_ship(env, [own_item(env, env.ids.p1, own_id, 2)])
    ship(env, made.order_id)
    api(env, "POST", f"/orders/{made.order_id}/trouble", {"reason": "架空のトラブル"})
    before = (snapshot(env, made.order_id), stock(env, own_id), allocations(env, made.order_id))
    assert api(env, "POST", f"/orders/{made.order_id}/cancel", status=409)["detail"] == "order_status_not_allowed"
    assert (snapshot(env, made.order_id), stock(env, own_id), allocations(env, made.order_id)) == before
    assert stock(env, own_id) == (3, 1)


@pytest.mark.parametrize("table", ["order_items", "own_inventory"])
def test_b0_a_product_used_only_by_one_table_cannot_be_deleted(env, table):
    # この使い捨て DB の public.products は列が少なく削除の受け口は動かないので、
    # 受け口が断るかどうかを決める部品を本物の DB で呼ぶ
    from app.routers.products import _check_product_references

    product_id = env.ids.p2
    if table == "own_inventory":
        manual_own(env, product_id)
    else:
        order_id = _scalar(
            env,
            f"INSERT INTO {S}.orders (tenant_id, company_id, contact_id, order_number, status) "
            "VALUES (%s,%s,%s,'MANUAL-DEL','sourcing') RETURNING id",
            (TID, env.company, env.contact),
        )
        _sql(
            env,
            f"INSERT INTO {S}.order_items (tenant_id, order_id, product_id, product_name, quantity, unit_price, "
            "subtotal) VALUES (%s,%s,%s,'架空',1,1,1)",
            (TID, order_id, product_id),
        )

    async def _check(target: int) -> list[str]:
        engine = create_async_engine(env.pg[2])
        try:
            async with async_sessionmaker(engine, class_=AsyncSession)() as session:
                await set_tenant_context(session, TID)
                return await _check_product_references(session, target, TID)
        finally:
            await engine.dispose()

    assert asyncio.run(_check(product_id)) == [table]
    assert asyncio.run(_check(env.ids.p1)) == []


@pytest.mark.parametrize("path", ["webhook", "return"])
def test_b0_a_background_paypal_payment_signals_own_stock_once_after_commit(env, monkeypatch, path):
    from app.routers import integrations as integ

    own_id = manual_own(env, env.ids.p1, physical=5)
    doc = issued(env, [own_item(env, env.ids.p1, own_id, 2)])
    _sql(env, f"UPDATE {S}.invoices SET paypal_order_id = 'PP-B0' WHERE id = %s", (doc["id"],))
    signals: list[tuple] = []

    async def _publish(topic, scope, tenant_id):
        # 別の接続から入金済みに見える = commit の後に送っている
        status = _scalar(env, f"SELECT status FROM {S}.invoices WHERE id = %s", (doc["id"],))
        signals.append((topic, scope, tenant_id, status))

    async def _creds(db, tenant_id):
        return {"client_id": "架空", "client_secret": "架空", "environment": "sandbox"}

    async def _webhook_id(db, tenant_id):
        return "WH-B0"

    monkeypatch.setattr(integ, "publish_change", _publish)
    monkeypatch.setattr(integ.paypal_payments, "get_credentials", _creds)
    monkeypatch.setattr(integ.paypal_payments, "get_webhook_id", _webhook_id)
    monkeypatch.setattr(integ.paypal_payments, "verify_webhook", lambda *a, **k: True)
    monkeypatch.setattr(integ.paypal_payments, "get_invoice_status",
                        lambda *a, **k: {"ok": True, "status": "PAID", "paid": True, "fee": None, "payment_date": None})
    monkeypatch.setattr(integ.paypal_payments, "parse_return_token", lambda t: (TID, doc["id"]))
    monkeypatch.setattr(integ.paypal_payments, "capture_order",
                        lambda *a, **k: {"captured": True, "fee": None, "payment_date": None})
    if path == "webhook":
        event = {"event_type": "INVOICING.INVOICE.PAID",
                 "resource": {"invoice": {"id": "PP-B0", "detail": {"reference": f"{TID}:{doc['id']}"}}}}
        request = ("POST", "/integrations/paypal/webhook", event)
    else:
        request = ("GET", "/integrations/paypal/return?t=dummy&token=PP-B0", None)
    for _ in range(2):
        res = run(env, [request])[0]
        assert res.status_code == 200, res.text
    assert signals == [(integ.TOPIC_OWN_INVENTORY, integ.SCOPE_TENANT, TID, "paid")]
    assert order_of(env, doc["id"])["status"] == "sourcing"


# ---------------------------------------------------------------------------
# (r)〜(v) D60: 注文の商品行ごとの候補
# ---------------------------------------------------------------------------

_PURCHASER = frozenset({"orders.confirm_purchase"})


def _order_line(env) -> tuple[int, int]:
    """p1 の商品行を1つ持つ注文。(注文の番号, 商品行の番号)。"""
    doc = issued(env, [_item(env, env.ids.p1, [manual(1)], quantity=3, price=2000)])
    order_id = order_of(env, doc["id"])["id"]
    item_id, _ = item_and_allocations(env, order_id)
    return order_id, item_id


def _line_candidates(env, order_id: int, item_id: int, **kw):
    return api(env, "GET", f"/orders/{order_id}/items/{item_id}/candidates", **kw)


def test_r_a_purchaser_reads_the_candidates_of_the_order_line(env):
    order_id, item_id = _order_line(env)
    mine = manual_own(env, env.ids.p1, physical=5, price=700)
    manual_own(env, env.ids.p2, physical=5)
    row = feed(env, env.ids.p1, supplier="甲の架空提供者", price=1000)
    # まとめの数や単位が商品行と違う候補も返す
    pack = feed(env, env.ids.p1, supplier="乙の架空提供者", price=1200, unit="Pack", bundle=40)
    feed(env, env.ids.p2, supplier="丙の架空提供者")
    body = _line_candidates(env, order_id, item_id, perms=_PURCHASER)
    assert [r["row_id"] for r in body["items"]] == [f"own-{mine}", row.row_id, pack.row_id]
    assert {r["product_id"] for r in body["items"]} == {env.ids.p1}
    assert (body["total"], body["page"], body["per_page"], body["show_supplier_names"]) == (3, 1, 50, True)
    api(env, "GET", "/inventory/item-candidates", status=403, perms=_PURCHASER)


def test_s_candidates_of_the_order_line_need_the_purchase_permission(env):
    order_id, item_id = _order_line(env)
    _line_candidates(env, order_id, item_id, status=403, perms=frozenset({"orders.view"}))


def test_t_supplier_names_are_returned_even_when_hidden(env):
    order_id, item_id = _order_line(env)
    mine = manual_own(env, env.ids.p1, physical=5)
    row = feed(env, env.ids.p1, supplier="秘密の架空提供者")
    stopped = feed(env, env.ids.p1, supplier="停止の架空提供者", note="s")
    _sql(env, "UPDATE public.suppliers SET is_active = FALSE WHERE id = %s", (stopped.supplier_id,))
    _sql(env, "UPDATE public.tenant_settings SET invoice_show_supplier_names = FALSE, "
              "orders_show_supplier_names = FALSE WHERE tenant_id = %s", (TID,))
    body = _line_candidates(env, order_id, item_id, perms=_PURCHASER)
    rows = {r["row_id"]: r for r in body["items"]}
    assert set(rows) == {f"own-{mine}", row.row_id}
    assert (rows[row.row_id]["source_name"], rows[row.row_id]["supplier_id"]) == ("秘密の架空提供者", row.supplier_id)
    assert rows[f"own-{mine}"]["own_inventory_id"] == mine
    assert body["show_supplier_names"] is True
    assert [(s["id"], s["name"]) for s in body["suppliers"]] == [(row.supplier_id, "秘密の架空提供者")]
    # 請求書用の候補の受け口は、名前を返さないまま
    other = api(env, "GET", "/inventory/item-candidates", perms=frozenset({"invoices.create"}))
    assert other["show_supplier_names"] is False and other["suppliers"] == []
    assert {(r["supplier_id"], r["own_inventory_id"], r["source_name"]) for r in other["items"]} == {(None,) * 3}


def test_u_a_returned_row_can_be_saved_as_an_allocation(env):
    order_id, item_id = _order_line(env)
    manual_own(env, env.ids.p1, physical=5)
    feed(env, env.ids.p1, supplier="甲の架空提供者", qty=5)
    found = _line_candidates(env, order_id, item_id, perms=_PURCHASER)["items"]
    assert len(found) == 2
    put(env, order_id, item_id, [{"row_id": r["row_id"], "quantity": 1} for r in found])
    _, saved = item_and_allocations(env, order_id)
    assert len(saved) == 2


def test_v_foreign_order_lines_are_not_found_and_a_line_without_a_product_is_empty(env, monkeypatch):
    from app.routers import inventory_offers as io

    order_id, item_id = _order_line(env)
    _, other_item = _order_line(env)
    for oid, iid, tenant_id in ((order_id, other_item, TID), (order_id, 999999, TID), (order_id, item_id, OTHER)):
        answer = _line_candidates(env, oid, iid, status=404, tenant_id=tenant_id, perms=_PURCHASER)
        assert answer["detail"] == "not_found:order_item", (oid, iid, tenant_id)
    empty_item = _scalar(
        env,
        f"INSERT INTO {S}.order_items (tenant_id, order_id, product_name, quantity, unit_price, subtotal) "
        "VALUES (%s,%s,'架空',1,1,1) RETURNING id",
        (TID, order_id),
    )
    feed(env, env.ids.p1)

    async def _must_not_read(*args, **kwargs):
        raise AssertionError("商品番号が空の行で在庫表を読んだ")

    monkeypatch.setattr(io, "read_inventory_view", _must_not_read)
    body = _line_candidates(env, order_id, empty_item, perms=_PURCHASER)
    assert (body["items"], body["total"], body["show_supplier_names"]) == ([], 0, True)


def test_v2_the_supplier_catalog_opens_with_either_permission(env):
    feed(env, env.ids.p1, supplier="甲の架空提供者")
    # この使い捨て DB の public.suppliers は列が少ないので、一覧が読む列を本番の形に足す
    _sql(env, "ALTER TABLE public.suppliers "
              "ADD COLUMN IF NOT EXISTS supplier_code text, ADD COLUMN IF NOT EXISTS contact_name text, "
              "ADD COLUMN IF NOT EXISTS email text, ADD COLUMN IF NOT EXISTS phone text, "
              "ADD COLUMN IF NOT EXISTS address text, ADD COLUMN IF NOT EXISTS notes text, "
              "ADD COLUMN IF NOT EXISTS is_active boolean NOT NULL DEFAULT TRUE, "
              "ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT NOW(), "
              "ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT NOW()")
    for perm in ("purchase_orders.view", "orders.confirm_purchase"):
        names = [r["name"] for r in api(env, "GET", "/suppliers/catalog", perms=frozenset({perm}))]
        assert "甲の架空提供者" in names, perm
    api(env, "GET", "/suppliers/catalog", status=403, perms=frozenset({"orders.view"}))
