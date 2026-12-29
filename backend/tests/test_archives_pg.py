# ruff: noqa: F811
"""見積とリードの保管と復元（invoice-order-link 便2-API 追加その2）の PostgreSQL 試験。値はすべて架空。

土台は test_item_sources_pg と同じ使い捨て DB。受け口は本物の DB に HTTP で呼ぶ。
"""
from __future__ import annotations

import asyncio
import os

import pytest

from tests.test_item_candidates_pg import TID, _company, _scalar, _sql, call, client
from tests.test_item_candidates_pg import ids as ids  # noqa: F401  fixture
from tests.test_item_candidates_pg import pg as pg  # noqa: F401  fixture
from tests.test_item_candidates_pg import v102 as v102  # noqa: F401  fixture
from tests.test_item_candidates_pg import world as world  # noqa: F401  fixture
from tests.test_item_sources_pg import _approve, _item, _quote

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

S = f"tenant_{TID}"


def _make_quote(env, **over) -> dict:
    """商品2行の見積。日付・小数・空の値・社内用の備考を入れる。"""
    items = [
        _item(env, env.ids.p1, [], quantity=3, price=1234, name_en="Kakuu item"),
        _item(env, env.ids.p2, [], quantity=1, price=99),
    ]
    quote = _quote(env, items, internal_note="社内の架空の備考", notes="お客様向け", **over)
    _sql(env, f"UPDATE {S}.quotes SET validity_date = DATE '2027-01-31', tax_amount = 12.34, delivery_info = NULL, "
              "pdf_url = NULL, created_at = TIMESTAMPTZ '2026-05-06 07:08:09.123456+09' WHERE id = %s", (quote["id"],))
    _sql(env, f"UPDATE {S}.quote_items SET weight = 1.235, hs_code = '950440', unit = NULL "
              "WHERE quote_id = %s AND id = %s", (quote["id"], quote["items"][0]["id"]))
    return quote


def _snapshot(env, quote_id: int) -> tuple:
    head = _sql(env, f"SELECT to_jsonb(q)::text FROM {S}.quotes q WHERE id = %s", (quote_id,))
    items = _sql(env, f"SELECT to_jsonb(i)::text FROM {S}.quote_items i WHERE quote_id = %s ORDER BY id", (quote_id,))
    return head, items


def _counts(env) -> tuple:
    return tuple(_scalar(env, f"SELECT COUNT(*) FROM {S}.{t}") for t in ("quotes", "quote_items", "archives"))


def _archive(env, table: str, record_id: int, status: int = 201) -> dict:
    return call(env, "POST", "/archives", status=status, json={"source_table": table, "source_id": record_id})


def _restore(env, archive_id: int, status: int = 200) -> dict:
    return call(env, "POST", f"/archives/{archive_id}/restore", status=status)


# (a)
def test_a_archiving_a_quote_keeps_its_items_in_the_copy(world):
    quote = _make_quote(world)
    answer = _archive(world, "quotes", quote["id"])
    assert answer["archived_at"] and answer["restored_at"] is None
    assert _snapshot(world, quote["id"]) == ([], [])
    stored = _scalar(world, f"SELECT archived_data -> '_items' FROM {S}.archives WHERE id = %s", (answer["id"],))
    assert [i["id"] for i in stored] == [i["id"] for i in quote["items"]]
    # 商品の行が無い見積は空の配列
    empty = _quote(world, [_item(world, world.ids.p1, [])])
    _sql(world, f"DELETE FROM {S}.quote_items WHERE quote_id = %s", (empty["id"],))
    other = _archive(world, "quotes", empty["id"])
    assert _scalar(world, f"SELECT archived_data -> '_items' FROM {S}.archives WHERE id = %s", (other["id"],)) == []
    _restore(world, other["id"])


# (b) (c)
def test_b_c_restore_returns_every_column_and_new_numbers_do_not_collide(world):
    quote = _make_quote(world)
    before = _snapshot(world, quote["id"])
    assert len(before[1]) == 2
    archived = _archive(world, "quotes", quote["id"])
    answer = _restore(world, archived["id"])
    assert answer["restored_at"] and answer["archived_at"]
    assert _snapshot(world, quote["id"]) == before
    again = _quote(world, [_item(world, world.ids.p1, [])])
    assert again["id"] > quote["id"]
    assert min(i["id"] for i in again["items"]) > max(i["id"] for i in quote["items"])


# (d)
def test_d_a_quote_with_an_invoice_is_not_archived(world):
    quote = _make_quote(world)
    _approve(world, quote["id"])
    invoice = call(world, "POST", f"/invoices/from-quote/{quote['id']}", status=201)
    before, snapshot = _counts(world), _snapshot(world, quote["id"])
    assert _archive(world, "quotes", quote["id"], status=409)["detail"] == "archive_not_supported"
    call(world, "POST", f"/invoices/{invoice['id']}/void", json={"reason": "取り消し"})
    assert _archive(world, "quotes", quote["id"], status=409)["detail"] == "archive_not_supported"
    assert _counts(world) == before and _snapshot(world, quote["id"]) == snapshot


# (e)
def test_e_a_copy_is_restored_only_once(world):
    quote = _make_quote(world)
    archived = _archive(world, "quotes", quote["id"])
    _restore(world, archived["id"])
    _restore(world, archived["id"], status=400)
    assert _scalar(world, f"SELECT COUNT(*) FROM {S}.quotes WHERE id = %s", (quote["id"],)) == 1

    second = _archive(world, "quotes", quote["id"])

    async def _together():
        async with client(world) as c:
            path = f"/api/v1/archives/{second['id']}/restore"
            return await asyncio.gather(c.post(path), c.post(path))

    codes = sorted(r.status_code for r in asyncio.run(_together()))
    assert codes == [200, 400]
    assert _scalar(world, f"SELECT COUNT(*) FROM {S}.quotes WHERE id = %s", (quote["id"],)) == 1
    assert _scalar(world, f"SELECT COUNT(*) FROM {S}.quote_items WHERE quote_id = %s", (quote["id"],)) == 2


# (f)
def test_f_restore_without_the_contact_is_refused(world):
    quote = _make_quote(world)
    archived = _archive(world, "quotes", quote["id"])
    _sql(world, f"DELETE FROM {S}.contacts WHERE id = %s", (world.contact,))
    before = _counts(world)
    assert _restore(world, archived["id"], status=409)["detail"] == "archive_parent_missing"
    assert _counts(world) == before
    assert _scalar(world, f"SELECT restored_at FROM {S}.archives WHERE id = %s", (archived["id"],)) is None


# (g)
def test_g_the_list_shows_copies_before_and_after_restore(world):
    first = _make_quote(world)
    second = _quote(world, [_item(world, world.ids.p1, [])])
    a = _archive(world, "quotes", first["id"])
    b = _archive(world, "quotes", second["id"])
    _restore(world, a["id"])
    rows = {row["id"]: row for row in call(world, "GET", "/archives")}
    assert rows[a["id"]]["restored_at"] and rows[b["id"]]["restored_at"] is None
    assert rows[a["id"]]["archived_at"] and rows[b["id"]]["archived_at"]


# (h)
def test_h_a_lead_with_nothing_attached_round_trips(world):
    company, _contact = _company(world, TID)
    lead = _scalar(
        world, f"INSERT INTO {S}.leads (tenant_id, customer_name, expected_close_date, amount, notes) "
               "VALUES (%s,'架空の見込み客',DATE '2027-02-03',1234.56,NULL) RETURNING id", (TID,))
    before = _sql(world, f"SELECT to_jsonb(l)::text FROM {S}.leads l WHERE id = %s", (lead,))
    archived = _archive(world, "leads", lead)
    assert _sql(world, f"SELECT 1 FROM {S}.leads WHERE id = %s", (lead,)) == []
    _restore(world, archived["id"])
    assert _sql(world, f"SELECT to_jsonb(l)::text FROM {S}.leads l WHERE id = %s", (lead,)) == before
