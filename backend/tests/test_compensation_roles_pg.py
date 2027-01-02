# ruff: noqa: F811
"""担当の自動記録の PostgreSQL 試験（compensation-page カード3 §4・§7 の h）。値はすべて架空。

注文の発行・入金・確定・発送・トラブルは本物の受け口で行い、操作する人は 999（名簿に入れる）。
"""
from __future__ import annotations

import os

import pytest

from tests.test_compensation_pg import A, B, MANAGER, ME, add_staff, version
from tests.test_item_candidates_pg import _MIGRATIONS_DIR, TID, _scalar, _sql
from tests.test_item_candidates_pg import world as world  # noqa: F401  fixture
from tests.test_item_candidates_pg import world_template as world_template  # noqa: F401  fixture
from tests.test_order_costs_pg import confirm, invoiced, pay, ship
from tests.test_order_flow_pg import api
from tests.test_order_sales_pg import shop as shop  # noqa: F401  fixture

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

S = f"tenant_{TID}"


@pytest.fixture
def staffed(shop):
    for user_id, name in ((ME, "操作"), (A, "甲"), (B, "乙")):
        add_staff(shop, user_id, name)
    return shop


def people(env, order) -> dict:
    rows = _sql(env, f"SELECT role, staff_id FROM {S}.order_commissions WHERE order_id = %s", (order.order_id,))
    return dict(rows)


def lead_of(env) -> tuple:
    return _sql(env, f"SELECT l.status, l.acquired_by_user_id FROM {S}.companies c "
                     f"JOIN {S}.leads l ON l.id = c.lead_id WHERE c.id = %s", (env.company,))[0]


def rep(env, user_id: int | None) -> None:
    _sql(env, f"UPDATE {S}.companies SET sales_rep_id = %s WHERE id = %s", (user_id, env.company))


def act(env, order, path: str, body=None) -> None:
    api(env, "POST", f"/orders/{order.order_id}/{path}", body, perms=MANAGER)


def trouble_and_resolve(env, order) -> None:
    act(env, order, "trouble", {"reason": "架空の理由"})
    act(env, order, "trouble/resolve")


def put(env, order, role: str, user_id: int) -> None:
    api(env, "PUT", f"/compensation/orders/{order.order_id}/roles/{role}", {"user_id": user_id}, perms=MANAGER)


def test_h_all_six_roles_are_recorded(staffed):
    rep(staffed, A)
    order = invoiced(staffed)
    assert people(staffed, order) == {"order": ME}
    pay(staffed, order)
    assert lead_of(staffed) == ("existing_customer", A)  # 切り替えの時の担当が獲得者
    new_data = _scalar(staffed, f"SELECT new_data->>'acquired_by_user_id' FROM {S}.audit_logs "
                                "WHERE action = 'auto_convert'")
    assert int(new_data) == A
    confirm(staffed, order)
    assert people(staffed, order)["purchase"] == ME
    rep(staffed, B)
    ship(staffed, order)
    trouble_and_resolve(staffed, order)
    assert people(staffed, order) == {
        "order": ME, "purchase": ME, "ship": ME, "trouble": ME, "sales_acquired": A, "sales_current": B,
    }
    assert _scalar(staffed, f"SELECT trouble_resolved_at IS NOT NULL FROM {S}.orders WHERE id = %s",
                   (order.order_id,))
    assert _scalar(
        staffed, f"SELECT COUNT(*) FROM {S}.order_commissions WHERE order_id = %s AND assigned_by IS NULL "
                 "AND assigned_at IS NOT NULL", (order.order_id,),
    ) == 6


def test_h2_current_rep_falls_back_to_the_lead_and_unknown_sales_stay_empty(staffed):
    order = invoiced(staffed)
    pay(staffed, order)
    confirm(staffed, order)
    ship(staffed, order)
    assert people(staffed, order)["sales_acquired"] is None and people(staffed, order)["sales_current"] is None
    _sql(staffed, f"UPDATE {S}.leads SET assigned_to = %s", (B,))
    second = invoiced(staffed)
    pay(staffed, second)
    confirm(staffed, second)
    ship(staffed, second)
    assert people(staffed, second)["sales_current"] == B


def test_h2_a_rep_missing_from_users_does_not_block_the_conversion(staffed):
    _sql(staffed, f"UPDATE {S}.leads SET assigned_to = %s", (987654,))
    order = invoiced(staffed)
    pay(staffed, order)
    assert lead_of(staffed) == ("existing_customer", None)


def test_h3_unconfirm_clears_the_purchase_person(staffed):
    order = invoiced(staffed)
    pay(staffed, order)
    confirm(staffed, order)
    put(staffed, order, "purchase", A)
    act(staffed, order, "purchase/unconfirm")
    assert _sql(staffed, f"SELECT staff_id, assigned_by, assigned_at FROM {S}.order_commissions "
                         "WHERE order_id = %s AND role = 'purchase'", (order.order_id,)) == [(None, None, None)]
    confirm(staffed, order)
    assert people(staffed, order)["purchase"] == ME


def test_h4_people_fixed_by_hand_are_not_overwritten(staffed):
    order = invoiced(staffed)
    put(staffed, order, "order", A)
    pay(staffed, order)
    put(staffed, order, "purchase", A)
    confirm(staffed, order)
    put(staffed, order, "ship", B)
    put(staffed, order, "sales_current", B)
    rep(staffed, A)
    ship(staffed, order)
    put(staffed, order, "trouble", B)
    trouble_and_resolve(staffed, order)
    got = people(staffed, order)
    assert (got["order"], got["purchase"], got["ship"], got["sales_current"], got["trouble"]) == (A, A, B, B, B)


def test_h5_trouble_goes_to_the_last_resolver(staffed):
    version(staffed)
    order = invoiced(staffed)
    pay(staffed, order)
    confirm(staffed, order)
    trouble_and_resolve(staffed, order)
    _sql(staffed, f"UPDATE {S}.order_commissions SET staff_id = %s WHERE order_id = %s AND role = 'trouble'",
         (A, order.order_id))
    trouble_and_resolve(staffed, order)
    assert people(staffed, order)["trouble"] == ME


def test_h6_actor_outside_the_roster_makes_no_row_but_sales_rows_are_made(shop):
    order = invoiced(shop)
    pay(shop, order)
    confirm(shop, order)
    ship(shop, order)
    trouble_and_resolve(shop, order)
    assert people(shop, order) == {"sales_acquired": None, "sales_current": None}


def test_h7_acquirer_is_not_rewritten_and_follows_a_lead_merge(staffed):
    rep(staffed, A)
    pay(staffed, invoiced(staffed))
    rep(staffed, B)
    pay(staffed, invoiced(staffed))
    assert lead_of(staffed)[1] == A
    lead = _scalar(staffed, f"SELECT lead_id FROM {S}.companies WHERE id = %s", (staffed.company,))
    keep = _scalar(staffed, f"INSERT INTO {S}.leads (tenant_id, customer_name) VALUES (%s,'残す側') RETURNING id",
                   (TID,))
    _sql(staffed, f"UPDATE {S}.leads SET status = 'lead' WHERE id = %s", (lead,))
    # 統合が付け替える public の表のうち、土台に無いもの（本番の移行をそのまま流す）
    _sql(staffed, (_MIGRATIONS_DIR / "20260604_080000_create_registration_tokens.sql").read_text("utf-8"))
    api(staffed, "POST", f"/leads/{keep}/merge", {"loser_id": lead},
        perms=MANAGER | {"leads.delete", "leads.view"})
    assert _scalar(staffed, f"SELECT acquired_by_user_id FROM {S}.leads WHERE id = %s", (keep,)) == A
