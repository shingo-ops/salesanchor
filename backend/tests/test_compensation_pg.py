# ruff: noqa: F811
"""月の報酬の集計・支払い・権限の PostgreSQL 試験（compensation-page カード3 §7）。値はすべて架空。

土台は test_order_costs_pg と同じ使い捨て DB。注文は本物の受け口で発送まで進め、発送の日と担当は行を直接そろえる。
請求の円は 6000、仕入れは 3000（税込み）。期待の数は式を呼ばず数字で書き、1行のコメントに計算の過程を書く。
"""
from __future__ import annotations

import json
import os
import time

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.services.time import JST
from app.services.compensation import now_utc
from tests.test_item_candidates_pg import OTHER, TID, _company, _scalar, _sql
from tests.test_item_candidates_pg import world as world  # noqa: F401  fixture
from tests.test_item_candidates_pg import world_template as world_template  # noqa: F401  fixture
from tests.test_order_costs_pg import confirm, confirmed_on, invoiced, pay, ship, shipped
from tests.test_order_flow_pg import api, manual, run
from tests.test_order_sales_pg import PERMS, row_of, sales_list
from tests.test_order_sales_pg import shop as shop  # noqa: F401  fixture

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

S = f"tenant_{TID}"
MANAGER = frozenset(PERMS | {"compensation.manage", "orders.update"})
MEMBER = frozenset({"orders.view"})
ME, A, B, EMPLOYEE = 999, 1001, 1002, 1003
ROLES = ("sales_acquired", "sales_current", "order", "purchase", "ship", "trouble")


# ---------------------------------------------------------------------------
# 道具
# ---------------------------------------------------------------------------


@pytest.fixture
def pay_world(shop):
    for user_id, name, employee in ((A, "甲", False), (B, "乙", False), (EMPLOYEE, "丙", True)):
        add_staff(shop, user_id, name, employee=employee)
    return shop


def add_staff(env, user_id: int, name: str, *, employee: bool = False, tenant_id: int = TID) -> None:
    _sql(env, "INSERT INTO public.users (id, tenant_id, username, email) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
         (user_id, tenant_id, f"u{user_id}", f"u{user_id}@example.com"))
    _sql(env, f"INSERT INTO tenant_{tenant_id}.staff (tenant_id, user_id, staff_code, surname_jp, given_name_jp, "
              "is_employee) VALUES (%s,%s,%s,%s,'架空',%s)",
         (tenant_id, user_id, f"E-{user_id}", name, employee))


def version(env, *, include: bool = False, at: str = "2026-01-01", **roles) -> None:
    """設定の版を直接足す。指定しない役は固定0・率0。roles は 役=(固定, 基準, 率)。"""
    values = {role: roles.get(role, (0, "gross", "0")) for role in ROLES}
    rates = {role: {"fixed": f, "basis": b, "rate": r} for role, (f, b, r) in values.items()}
    _sql(env, f"INSERT INTO {S}.tenant_commission_setting_versions (effective_from, rates, include_tax_refund) "
              "VALUES (%s, %s, %s)", (f"{at} 00:00:00+09", json.dumps(rates), include))


def assign(env, target, **people) -> None:
    for role, user_id in people.items():
        _sql(env, f"INSERT INTO {S}.order_commissions (order_id, tenant_id, role, staff_id) VALUES (%s,%s,%s,%s) "
                  "ON CONFLICT (order_id, role) DO UPDATE SET staff_id = excluded.staff_id",
             (target.order_id, TID, role, user_id))


def shipped_on(env, order, at: str) -> None:
    value = at if " " in at else f"{at} 12:00:00+09"
    _sql(env, f"UPDATE {S}.orders SET shipped_at = %s WHERE id = %s", (value, order.order_id))


def done(env, *, on: str = "2026-06-10", confirmed: str = "2026-06-05", people: dict | None = None, **kw):
    """請求の円 6000・仕入れ 3000・ほかの費用0で発送済みの注文。"""
    order = shipped(env, fee=0, purchase_shipping=0, shipping_fee=0, **kw)
    shipped_on(env, order, on)
    confirmed_on(env, order, f"{confirmed} 12:00:00+09" if " " not in confirmed else confirmed)
    assign(env, order, **(people or {}))
    return order


def monthly(env, month: str = "2026-06", *, perms: frozenset = MANAGER, **kw) -> dict:
    return api(env, "GET", f"/compensation/monthly?month={month}", perms=perms, **kw)


def detail(env, user_id: int, month: str = "2026-06", *, perms: frozenset = MANAGER, **kw) -> dict:
    return api(env, "GET", f"/compensation/monthly/{user_id}?month={month}", perms=perms, **kw)


def person(body: dict, user_id: int) -> dict:
    return next(r for r in body["rows"] if r["user_id"] == user_id)


def amount(env, user_id: int, month: str = "2026-06") -> float:
    return float(person(monthly(env, month), user_id)["amount"])


def set_paid(env, user_id: int, month: str = "2026-06", paid: bool = True, *, status: int = 200,
             perms: frozenset = MANAGER):
    return api(env, "PUT", f"/compensation/monthly/{user_id}/payout", {"month": month, "paid": paid},
               status=status, perms=perms)


def payouts(env) -> int:
    return _scalar(env, f"SELECT COUNT(*) FROM {S}.commission_payouts")


def gross_of(env, order) -> float:
    return float(row_of(sales_list(env), order)["gross_profit"])


def supplier(env, *, excludes: bool = False, partial: bool = False) -> int:
    supplier_id = _scalar(env, "INSERT INTO public.suppliers (name) VALUES ('架空の仕入先') RETURNING id")
    api(env, "PUT", f"/compensation/suppliers/{supplier_id}",
        {"price_excludes_tax": excludes, "partial_refund": partial}, perms=MANAGER)
    return supplier_id


def use_supplier(env, order, supplier_id: int) -> None:
    _sql(env, f"UPDATE {S}.order_item_allocations SET supplier_id = %s WHERE order_item_id IN "
              f"(SELECT id FROM {S}.order_items WHERE order_id = %s)", (supplier_id, order.order_id))


def make_owner(env) -> None:
    role_id = _scalar(env, "SELECT id FROM public.roles WHERE tenant_id IS NULL AND system_key = 'owner'")
    _sql(env, "INSERT INTO public.user_roles (tenant_id, user_id, role_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
         (TID, ME, role_id))


# ---------------------------------------------------------------------------
# (a) 手計算の見本 10 件
# ---------------------------------------------------------------------------


def test_a1_same_person_gets_both_sales_roles(pay_world):
    version(pay_world, sales_acquired=(0, "gross", "0.10"), sales_current=(0, "gross", "0.10"))
    done(pay_world, people={"sales_acquired": A, "sales_current": A})
    assert amount(pay_world, A) == 600  # 粗利 6000−3000=3000、10%+10%=20% で 300+300


def test_a2_two_people_get_ten_percent_each(pay_world):
    version(pay_world, sales_acquired=(0, "gross", "0.10"), sales_current=(0, "gross", "0.10"))
    done(pay_world, people={"sales_acquired": A, "sales_current": B})
    assert (amount(pay_world, A), amount(pay_world, B)) == (300, 300)  # 3000×10% ずつ


def test_a3_sales_basis(pay_world):
    version(pay_world, order=(0, "sales", "0.05"))
    order = done(pay_world, people={"order": A})
    assert amount(pay_world, A) == 300  # 請求の円 6000×5%
    assert gross_of(pay_world, order) == 3000  # 受注は粗利から引かない


def test_a4_fixed_and_rate_are_deducted_from_gross(pay_world):
    version(pay_world, ship=(200, "sales", "0.01"), trouble=(500, "gross", "0"), sales_current=(0, "gross", "0.10"))
    order = done(pay_world, people={"ship": A, "trouble": A, "sales_current": B})
    _sql(pay_world, f"UPDATE {S}.orders SET trouble_resolved_at = '2026-06-11 12:00:00+09' WHERE id = %s",
         (order.order_id,))
    assert gross_of(pay_world, order) == 2240  # 3000 − (200+6000×1%) − 500
    assert (amount(pay_world, A), amount(pay_world, B)) == (760, 224)  # 260+500、2240×10%


def test_a5_negative_gross_keeps_only_the_fixed_part(pay_world):
    version(pay_world, ship=(200, "gross", "0.10"), sales_current=(50, "gross", "0.10"))
    order = done(pay_world, people={"ship": A, "sales_current": B}, sources=[manual(3, 2500)])
    assert gross_of(pay_world, order) == -1700  # 6000−7500−200
    assert (amount(pay_world, A), amount(pay_world, B)) == (200, 50)  # 率の分は0


def test_a6_employee_gets_nothing_and_is_not_deducted(pay_world):
    version(pay_world, ship=(200, "gross", "0"), sales_current=(0, "gross", "0.10"),
            sales_acquired=(0, "gross", "0.10"))
    order = done(pay_world, people={"ship": EMPLOYEE, "sales_current": EMPLOYEE, "sales_acquired": A})
    assert gross_of(pay_world, order) == 3000
    assert (amount(pay_world, A), amount(pay_world, EMPLOYEE)) == (300, 0)  # 3000×10%


def test_a7_supplier_price_without_tax(pay_world):
    version(pay_world, include=True, sales_acquired=(0, "gross", "0.10"))
    order = done(pay_world, people={"sales_acquired": A})
    use_supplier(pay_world, order, supplier(pay_world, excludes=True))
    assert gross_of(pay_world, order) == 2700  # 6000 − 3000×1.1
    assert amount(pay_world, A) == 300  # (2700 + 還付 3000×10%=300)×10%


def test_a8_partially_refunded_supplier(pay_world):
    version(pay_world, include=True, sales_acquired=(0, "gross", "0.10"))
    order = done(pay_world, people={"sales_acquired": A})
    use_supplier(pay_world, order, supplier(pay_world, partial=True))
    assert amount(pay_world, A) == 321  # 還付 floor(272.7…×80%)=218、(3000+218)×10%


def test_a9_tax_rate_of_the_confirmation_day(pay_world):
    _sql(pay_world, "INSERT INTO public.tax_rates (rate_percent, effective_from) VALUES (8, DATE '2026-06-08')")
    version(pay_world, include=True, sales_acquired=(0, "gross", "0.10"))
    done(pay_world, people={"sales_acquired": A}, confirmed="2026-06-08 00:00:00+09")
    done(pay_world, people={"sales_acquired": B}, confirmed="2026-06-07 23:59:00+09")
    assert amount(pay_world, A) == 322  # 還付 floor(3000×8÷108)=222、(3000+222)×10%
    assert amount(pay_world, B) == 327  # 還付 floor(3000×10÷110)=272、(3000+272)×10%


def test_a10_empty_role_is_neither_paid_nor_deducted(pay_world):
    version(pay_world, ship=(200, "gross", "0"), sales_acquired=(0, "gross", "0.10"), include=False)
    order = done(pay_world, people={"sales_acquired": A})
    assert gross_of(pay_world, order) == 3000
    assert amount(pay_world, A) == 300
    assert [line["role"] for line in detail(pay_world, A)["lines"]] == ["sales_acquired"]


# ---------------------------------------------------------------------------
# (b) 2つの切り替え
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("receives", "include", "expected"),
    [(True, True, 327), (True, False, 300), (False, True, 300), (False, False, 300)],
)
def test_b_refund_enters_only_when_both_switches_are_on(pay_world, receives, include, expected):
    version(pay_world, include=include, sales_acquired=(0, "gross", "0.10"))
    order = done(pay_world, people={"sales_acquired": A})
    make_owner(pay_world)
    api(pay_world, "PUT", "/compensation/tax-refund", {"receives_tax_refund": receives}, perms=MANAGER)
    assert amount(pay_world, A) == expected  # 272 が入るのは両方 ON の時だけ
    financial = api(pay_world, "POST", f"/orders/{order.order_id}/financial", {}, status=201, perms=MANAGER)
    assert float(financial["operating_profit_with_tax_refund"]) == (3272 if receives else 3000)


def test_b2_missing_tax_rate_waits_for_input(pay_world):
    version(pay_world, include=True, sales_acquired=(0, "gross", "0.10"))
    # 土台の税率は 2020-01-01 からなので、それより前の確定日には税率の行が無い
    done(pay_world, people={"sales_acquired": A}, confirmed="2019-06-01")
    body = monthly(pay_world)
    assert [p["missing_costs"] for p in body["pending_orders"]] == [["tax_rate"]]
    assert person(body, A)["blocked_reasons"][0] == "compensation_costs_missing"


# ---------------------------------------------------------------------------
# (c) 設定の版・(d) 月の境
# ---------------------------------------------------------------------------


def test_c_each_order_uses_the_version_of_its_shipping_time(pay_world):
    version(pay_world, sales_acquired=(0, "gross", "0.10"), include=False)
    version(pay_world, at="2026-06-15", sales_acquired=(0, "gross", "0.20"), include=False)
    done(pay_world, on="2026-06-10", people={"sales_acquired": A})
    done(pay_world, on="2026-06-20", people={"sales_acquired": A})
    done(pay_world, on="2025-12-20", people={"sales_acquired": A})  # 最初の版より前は対象外
    assert amount(pay_world, A) == 900  # 300 + 600
    assert detail(pay_world, A, "2025-12")["lines"] == []


def test_c2_first_saved_setting_does_not_reach_back(pay_world):
    done(pay_world, people={"sales_acquired": A})
    before = api(pay_world, "GET", "/compensation/settings", perms=MANAGER)
    assert before["saved"] is False and before["rates"]["purchase"]["fixed"] == 100
    body = {"rates": before["rates"], "include_tax_refund": True}
    saved = api(pay_world, "POST", "/compensation/settings", body, status=201, perms=MANAGER)
    assert saved["saved"] is True and len(saved["history"]) == 1
    assert amount(pay_world, A) == 0


def test_d_month_boundary_is_japan_midnight_and_trouble_moves_to_the_later_month(pay_world):
    version(pay_world, ship=(200, "gross", "0"), trouble=(500, "gross", "0"))
    may = done(pay_world, on="2026-05-31 23:59:59+09", people={"ship": A, "trouble": B})
    done(pay_world, on="2026-06-01 00:00:00+09", people={"ship": B})
    _sql(pay_world, f"UPDATE {S}.orders SET trouble_resolved_at = '2026-06-03 12:00:00+09' WHERE id = %s",
         (may.order_id,))
    assert (amount(pay_world, A, "2026-05"), amount(pay_world, B, "2026-05")) == (200, 0)
    assert (amount(pay_world, A, "2026-06"), amount(pay_world, B, "2026-06")) == (0, 700)  # 発送200 + 解決500


# ---------------------------------------------------------------------------
# (e) 発送前のキャンセル
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("confirmed", [True, False])
def test_e_cancelled_before_shipping_pays_the_fixed_parts_in_the_cancel_month(pay_world, confirmed):
    version(pay_world, purchase=(100, "gross", "0.10"), trouble=(500, "gross", "0.10"), ship=(200, "gross", "0"))
    order = invoiced(pay_world)
    pay(pay_world, order)
    if confirmed:
        confirm(pay_world, order)
    assign(pay_world, order, purchase=A, trouble=B, ship=A)
    api(pay_world, "POST", f"/orders/{order.order_id}/cancel", perms=MANAGER)
    assert _scalar(pay_world, f"SELECT cancelled_at IS NOT NULL FROM {S}.orders WHERE id = %s", (order.order_id,))
    _sql(pay_world, f"UPDATE {S}.orders SET cancelled_at = '2026-06-20 12:00:00+09' WHERE id = %s", (order.order_id,))
    assert (amount(pay_world, A), amount(pay_world, B)) == (100 if confirmed else 0, 500)
    (line,) = detail(pay_world, B)["lines"]
    assert (line["role"], line["basis_amount"], float(line["rate"]), line["shipped_date"]) == ("trouble", None, 0, None)


# ---------------------------------------------------------------------------
# (f) 支払い・(g) 二重に数えない
# ---------------------------------------------------------------------------


def test_f_four_refusals(pay_world):
    version(pay_world, ship=(200, "gross", "0"), sales_current=(0, "gross", "0.10"))
    order = done(pay_world, people={"ship": A})
    current = now_utc().astimezone(JST).strftime("%Y-%m")
    assert set_paid(pay_world, A, current, status=409)["detail"] == "compensation_month_not_closed"
    assert set_paid(pay_world, A, status=409)["detail"] == "compensation_sales_unassigned"
    body = monthly(pay_world)
    assert [u["roles"] for u in body["unassigned_orders"]] == [["sales_current"]]  # 率0の獲得は数えない
    _sql(pay_world, f"UPDATE {S}.order_purchase_details SET purchase_shipping = NULL WHERE order_id = %s",
         (order.order_id,))
    assert set_paid(pay_world, A, status=409)["detail"] == "compensation_costs_missing"
    assert monthly(pay_world)["pending_orders"][0]["missing_costs"] == ["purchase_shipping"]
    assert set_paid(pay_world, B, status=409)["detail"] == "compensation_sales_unassigned"  # 入力待ちは担当の人だけ
    assign(pay_world, order, sales_current=A)
    assert set_paid(pay_world, B, status=409)["detail"] == "compensation_nothing_to_pay"
    assert payouts(pay_world) == 0


def test_f2_paid_amount_does_not_move_and_unpaid_is_calculated_again(pay_world):
    version(pay_world, ship=(200, "gross", "0"), sales_current=(0, "gross", "0.10"))
    order = done(pay_world, people={"ship": A, "sales_current": A, "order": B})
    paid = set_paid(pay_world, A)
    # 粗利 2800（発送200を引く）: 200 + 280
    assert (float(paid["amount"]), paid["status"], payouts(pay_world)) == (480, "paid", 1)
    assert float(set_paid(pay_world, A)["amount"]) == 480 and payouts(pay_world) == 1  # 2回送っても1件
    api(pay_world, "PATCH", f"/orders/{order.order_id}/costs", {"purchase_shipping": 1000}, perms=MANAGER)
    version(pay_world, at="2026-02-01", ship=(900, "gross", "0"), sales_current=(0, "gross", "0.50"))
    assert amount(pay_world, A) == 480
    shown = detail(pay_world, A)
    assert sum(float(line["amount"]) for line in shown["lines"]) == 480
    assert not any(line["editable"] for line in shown["lines"])
    blocked = api(pay_world, "PUT", f"/compensation/orders/{order.order_id}/roles/order", {"user_id": A},
                  status=409, perms=MANAGER)
    assert blocked["detail"] == "compensation_order_paid"
    assert set_paid(pay_world, A, paid=False)["status"] == "unpaid"
    assert set_paid(pay_world, A, paid=False)["status"] == "unpaid" and payouts(pay_world) == 0
    assert amount(pay_world, A) == 1450  # 粗利 6000−3000−1000−900=1100: 900 + 550
    actions = _sql(pay_world, f"SELECT action FROM {S}.audit_logs WHERE table_name = 'commission_payouts' ORDER BY id")
    assert [a[0] for a in actions] == ["pay", "unpay"]
    old = _scalar(pay_world, f"SELECT old_data::text FROM {S}.audit_logs WHERE action = 'unpay'")
    assert json.loads(old)["total_amount"] == "480" and len(json.loads(old)["lines"]) == 2


def test_f3_two_requests_at_once_make_one_payout(pay_world):
    version(pay_world, ship=(200, "gross", "0"))
    done(pay_world, people={"ship": A})
    body = {"month": "2026-06", "paid": True}
    results = run(pay_world, [("PUT", f"/compensation/monthly/{A}/payout", body)] * 2, perms=MANAGER)
    assert [r.status_code for r in results] == [200, 200], [r.text for r in results]
    assert payouts(pay_world) == 1
    assert _scalar(pay_world, f"SELECT COUNT(*) FROM {S}.commission_payout_lines") == 1
    assert _scalar(pay_world, f"SELECT COUNT(*) FROM {S}.audit_logs WHERE table_name = 'commission_payouts'") == 1


def test_f4_a_month_already_paid_cannot_get_a_new_person(pay_world):
    version(pay_world, ship=(200, "gross", "0"))
    done(pay_world, people={"ship": A})
    other = done(pay_world, people={"ship": B})
    set_paid(pay_world, A)
    refused = api(pay_world, "PUT", f"/compensation/orders/{other.order_id}/roles/ship", {"user_id": A},
                  status=409, perms=MANAGER)
    assert refused["detail"] == "compensation_month_paid"


def test_g_resolving_trouble_again_does_not_count_the_role_twice(pay_world):
    add_staff(pay_world, ME, "操作")
    version(pay_world, trouble=(500, "gross", "0"))
    order = done(pay_world, people={"trouble": A})
    _sql(pay_world, f"UPDATE {S}.orders SET trouble_resolved_at = '2026-06-12 12:00:00+09' WHERE id = %s",
         (order.order_id,))
    set_paid(pay_world, A)
    api(pay_world, "POST", f"/orders/{order.order_id}/trouble", {"reason": "架空の理由"}, perms=MANAGER)
    api(pay_world, "POST", f"/orders/{order.order_id}/trouble/resolve", perms=MANAGER)
    current = now_utc().astimezone(JST).strftime("%Y-%m")
    assert [r for r in monthly(pay_world, current)["rows"] if float(r["amount"]) != 0] == []
    assert amount(pay_world, A) == 500
    # 支払い済みの担当は、解決した人（999）へ替わらない
    assert _sql(pay_world, f"SELECT staff_id, assigned_at FROM {S}.order_commissions "
                           "WHERE order_id = %s AND role = 'trouble'", (order.order_id,)) == [(A, None)]


def test_g2_a_person_removed_from_the_roster_can_still_be_paid(pay_world):
    gone, unknown = 1005, 1006
    _sql(pay_world, "INSERT INTO public.users (id, tenant_id, username, email) VALUES (%s,%s,%s,%s)",
         (gone, TID, f"u{gone}", f"u{gone}@example.com"))  # 名簿（staff）の行は無い
    version(pay_world, ship=(200, "gross", "0"))
    done(pay_world, people={"ship": gone})
    paid = set_paid(pay_world, gone)
    assert (float(paid["amount"]), paid["status"], payouts(pay_world)) == (200, "paid", 1)
    assert set_paid(pay_world, unknown, status=404)["detail"] == "not_found:user"


# ---------------------------------------------------------------------------
# (i) 権限
# ---------------------------------------------------------------------------


def test_i_without_the_key_only_my_own_rows_are_returned(pay_world):
    add_staff(pay_world, ME, "操作")
    version(pay_world, include=True, ship=(200, "gross", "0"), sales_current=(0, "gross", "0.10"),
            purchase=(100, "gross", "0"))
    order = done(pay_world, people={"ship": ME, "purchase": A, "order": ME})
    # 発行・確定・発送の操作は 999 が記録されるので、担当を甲へ替えて「自分が担当でない入力待ち」にする
    waiting = done(pay_world, people={"order": A, "purchase": A, "ship": A})
    _sql(pay_world, f"UPDATE {S}.order_purchase_details SET purchase_shipping = NULL WHERE order_id = %s",
         (waiting.order_id,))
    body = monthly(pay_world, perms=MEMBER)
    assert [r["user_id"] for r in body["rows"]] == [ME]
    assert body["pending_orders"] == [] and body["unassigned_orders"] == []
    mine = detail(pay_world, ME, perms=MEMBER)
    assert {line["role"]: line["basis_amount"] for line in mine["lines"]} == {"ship": None, "order": None}
    assert not any(line["editable"] for line in mine["lines"])
    seen = detail(pay_world, ME, perms=MEMBER | {"orders.view_cost"})
    assert float(seen["lines"][0]["basis_amount"]) == 2972  # 3000 − 300 + 還付 272
    detail(pay_world, A, perms=MEMBER, status=403)
    for method, path, body_ in (
        ("GET", "/compensation/settings", None),
        ("POST", "/compensation/settings", {}),
        ("PUT", f"/compensation/monthly/{ME}/payout", {"month": "2026-06", "paid": True}),
        ("PUT", "/compensation/suppliers/1", {"price_excludes_tax": True, "partial_refund": False}),
        ("PUT", f"/compensation/orders/{order.order_id}/roles/ship", {"user_id": A}),
    ):
        assert run(pay_world, [(method, path, body_)], perms=MEMBER)[0].status_code == 403, path
    refused = api(pay_world, "PUT", "/compensation/tax-refund", {"receives_tax_refund": False}, status=403,
                  perms=MANAGER)
    assert refused["detail"] == "owner_only"


def test_i3_sales_basis_amount_needs_the_cost_permission(pay_world):
    add_staff(pay_world, ME, "操作")
    version(pay_world, order=(0, "sales", "0.05"))
    done(pay_world, people={"order": ME})

    def mine(perms: frozenset) -> dict:
        return next(line for line in detail(pay_world, ME, perms=perms)["lines"] if line["role"] == "order")

    hidden = mine(MEMBER)
    assert (hidden["basis"], hidden["basis_amount"], float(hidden["amount"])) == ("sales", None, 300)  # 6000×5%
    assert float(mine(MEMBER | {"orders.view_cost"})["basis_amount"]) == 6000


def test_i4_role_name_comes_from_the_shared_role_table(pay_world):
    add_staff(pay_world, ME, "操作")
    make_owner(pay_world)
    assert person(monthly(pay_world), ME)["role_name"] == "オーナー"


def test_i2_other_tenant_is_not_visible(pay_world):
    version(pay_world, ship=(200, "gross", "0"))
    company, contact = _company(pay_world, OTHER)
    add_staff(pay_world, 1004, "他社", tenant_id=OTHER)
    invoiced(pay_world, tenant_id=OTHER, company=company, contact=contact)
    theirs = invoiced(pay_world, tenant_id=OTHER, company=company, contact=contact)
    refused = api(pay_world, "PUT", f"/compensation/orders/{theirs.order_id}/roles/ship", {"user_id": A},
                  status=404, perms=MANAGER)
    assert refused["detail"] == "not_found:order"
    assert set_paid(pay_world, 1004, status=404)["detail"] == "not_found:user"
    detail(pay_world, 1004, status=404)
    assert 1004 not in [r["user_id"] for r in monthly(pay_world)["rows"]]
    mine = done(pay_world)
    outsider = api(pay_world, "PUT", f"/compensation/orders/{mine.order_id}/roles/ship", {"user_id": 1004},
                   status=422, perms=MANAGER)
    assert outsider["detail"] == "compensation_user_not_found"
    hidden = _scalar(pay_world, "INSERT INTO public.suppliers (name, tenant_id) VALUES ('他社の先', %s) RETURNING id",
                     (OTHER,))
    body = {"price_excludes_tax": True, "partial_refund": False}
    assert api(pay_world, "PUT", f"/compensation/suppliers/{hidden}", body, status=404,
               perms=MANAGER)["detail"] == "not_found:supplier"
    assert hidden not in [s["supplier_id"] for s in
                          api(pay_world, "GET", "/compensation/settings", perms=MANAGER)["suppliers"]]


# ---------------------------------------------------------------------------
# (j) 全部の書き込みの道を、表の決まりに通す
# ---------------------------------------------------------------------------


def test_j_every_write_path_passes_the_table_rules(pay_world):
    rates = {role: {"fixed": 10, "basis": "sales", "rate": "0.000001"} for role in ROLES}
    saved = api(pay_world, "POST", "/compensation/settings", {"rates": rates, "include_tax_refund": False},
                status=201, perms=MANAGER)
    assert saved["rates"]["ship"]["basis"] == "sales" and saved["is_owner"] is False
    supplier_id = supplier(pay_world, partial=True)
    body = {"price_excludes_tax": True, "partial_refund": False}
    api(pay_world, "PUT", f"/compensation/suppliers/{supplier_id}", body, perms=MANAGER)
    listed = api(pay_world, "GET", "/compensation/settings", perms=MANAGER)["suppliers"]
    assert next(s for s in listed if s["supplier_id"] == supplier_id)["price_excludes_tax"] is True
    make_owner(pay_world)
    for value in (False, True):
        api(pay_world, "PUT", "/compensation/tax-refund", {"receives_tax_refund": value}, perms=MANAGER)
    order = done(pay_world)
    _sql(pay_world, f"UPDATE {S}.tenant_commission_setting_versions SET effective_from = '2026-01-01'")
    for role in ROLES:
        for user_id in (B, A):
            url = f"/compensation/orders/{order.order_id}/roles/{role}"
            api(pay_world, "PUT", url, {"user_id": user_id}, perms=MANAGER)
    _sql(pay_world, f"UPDATE {S}.orders SET trouble_resolved_at = '2026-06-12 12:00:00+09' WHERE id = %s",
         (order.order_id,))
    assert float(set_paid(pay_world, A)["amount"]) == 60  # 6役 × (10 + floor(6000×0.000001)=0)
    set_paid(pay_world, A, paid=False)
    set_paid(pay_world, A)
    assert _scalar(pay_world, f"SELECT COUNT(*) FROM {S}.commission_payout_lines") == 6
    assert _scalar(
        pay_world, f"SELECT COUNT(*) FROM {S}.order_commissions WHERE order_id = %s AND assigned_by = %s "
                   "AND assigned_at IS NOT NULL", (order.order_id, ME),
    ) == 6


def test_j2_manual_sales_assignment_fills_only_empty_company_and_lead(pay_world):
    order = done(pay_world)
    base = f"/compensation/orders/{order.order_id}/roles"
    for user_id in (A, B):
        api(pay_world, "PUT", f"{base}/sales_acquired", {"user_id": user_id}, perms=MANAGER)
        api(pay_world, "PUT", f"{base}/sales_current", {"user_id": user_id}, perms=MANAGER)
    assert _sql(pay_world, f"SELECT c.sales_rep_id, l.acquired_by_user_id FROM {S}.companies c "
                           f"JOIN {S}.leads l ON l.id = c.lead_id WHERE c.id = %s", (pay_world.company,)) == [(A, A)]


@pytest.mark.parametrize(
    "broken",
    [
        {"rate": "1.5"}, {"rate": "-0.1"}, {"rate": "0.0000001"}, {"fixed": -1}, {"fixed": 1.5}, {"basis": "net"},
    ],
)
def test_j3_bad_settings_are_refused(pay_world, broken):
    rates = {role: {"fixed": 0, "basis": "gross", "rate": "0"} for role in ROLES}
    rates["ship"] = {**rates["ship"], **broken}
    api(pay_world, "POST", "/compensation/settings", {"rates": rates, "include_tax_refund": True}, status=422,
        perms=MANAGER)


def test_j4_effective_from_and_missing_roles_are_refused(pay_world):
    rates = {role: {"fixed": 0, "basis": "gross", "rate": "0"} for role in ROLES}
    body = {"rates": rates, "include_tax_refund": True, "effective_from": "2020-01-01T00:00:00Z"}
    api(pay_world, "POST", "/compensation/settings", body, status=422, perms=MANAGER)
    del rates["trouble"]
    api(pay_world, "POST", "/compensation/settings", {"rates": rates, "include_tax_refund": True}, status=422,
        perms=MANAGER)


# ---------------------------------------------------------------------------
# (l) 1か月 1,000 件
# ---------------------------------------------------------------------------


def _load_orders(env, start: int, count: int) -> None:
    _sql(env, f"""
        WITH inv AS (
            INSERT INTO {S}.invoices (tenant_id, company_id, invoice_number, currency, total_amount, tax_amount,
                                      amount_jpy, status, paid_at, payment_fee)
            SELECT %s, %s, 'LOAD-' || n, 'JPY', 6600, 600, 6600, 'paid', NOW(), 0
            FROM generate_series({int(start)}, {int(start + count - 1)}) n
            RETURNING id, invoice_number
        ), ord AS (
            INSERT INTO {S}.orders (tenant_id, company_id, invoice_id, order_number, total_amount, currency, status,
                                    shipped_at, reservation_timing)
            SELECT %s, %s, id, invoice_number, 6600, 'JPY', 'completed', '2026-06-10 12:00:00+09', 'none' FROM inv
            RETURNING id
        ), item AS (
            INSERT INTO {S}.order_items (tenant_id, order_id, product_name, quantity, unit_price, subtotal)
            SELECT %s, id, '架空の商品', 3, 2000, 6000 FROM ord RETURNING id
        ), alloc AS (
            INSERT INTO {S}.order_item_allocations (order_item_id, source_kind, source_name, quantity, unit_cost,
                                                    confirmed_at)
            SELECT id, 'C_manual', '架空の相手', 3, 1000, '2026-06-05 12:00:00+09' FROM item
        ), purchase AS (
            INSERT INTO {S}.order_purchase_details (order_id, tenant_id, purchase_shipping) SELECT id, %s, 0 FROM ord
        ), people AS (
            INSERT INTO {S}.order_commissions (order_id, tenant_id, role, staff_id)
            SELECT ord.id, %s, r.role, %s FROM ord CROSS JOIN (VALUES ('ship'), ('sales_current')) AS r(role)
        )
        INSERT INTO {S}.order_shipping_details (order_id, tenant_id, est_shipping_fee) SELECT id, %s, 0 FROM ord
    """, (TID, env.company, TID, env.company, TID, TID, TID, A, TID))


def test_l_a_thousand_orders_within_two_seconds_and_the_same_number_of_queries(pay_world):
    version(pay_world, include=True, ship=(200, "gross", "0"), sales_current=(0, "gross", "0.10"))
    counted: list[str] = []

    def count(conn, cursor, statement, parameters, context, executemany):
        counted.append(statement)

    def queries() -> int:
        counted.clear()
        event.listen(Engine, "before_cursor_execute", count)
        try:
            monthly(pay_world)
        finally:
            event.remove(Engine, "before_cursor_execute", count)
        return len(counted)

    _load_orders(pay_world, 1, 10)
    few = queries()
    assert amount(pay_world, A) == 5070  # 10件 × (200 + floor((3000−200+272)×10%)=307)
    _load_orders(pay_world, 11, 990)
    assert queries() == few
    started = time.perf_counter()
    assert amount(pay_world, A) == 507000
    assert time.perf_counter() - started < 2.0


def test_k_ship_records_are_the_same_number_in_detail_and_list(pay_world):
    version(pay_world, ship=(200, "gross", "0"), sales_current=(0, "gross", "0.10"))
    order = done(pay_world, people={"ship": A, "sales_current": A})
    shown = detail(pay_world, A)
    assert sum(float(line["amount"]) for line in shown["lines"]) == float(shown["row"]["amount"]) == amount(pay_world, A)
    assert gross_of(pay_world, order) == 2800  # 3000 − 発送200
    financial = api(pay_world, "POST", f"/orders/{order.order_id}/financial", {}, status=201, perms=MANAGER)
    assert float(financial["gross_profit"]) == 2800
    assert float(financial["operating_profit_with_tax_refund"]) == 3072  # 2800 + 272


def test_ship_path_is_used_for_a_current_month_order(pay_world):
    """発送を記録しただけで、その月の報酬に入る。"""
    add_staff(pay_world, ME, "操作")
    version(pay_world, ship=(200, "gross", "0"))
    order = invoiced(pay_world)
    pay(pay_world, order)
    confirm(pay_world, order)
    ship(pay_world, order)
    current = now_utc().astimezone(JST).strftime("%Y-%m")
    assert amount(pay_world, ME, current) == 200
