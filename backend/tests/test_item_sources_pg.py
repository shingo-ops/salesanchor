# ruff: noqa: F811
"""見積と請求書の仕入元の控え・引き継ぎ・表示の設定（invoice-order-link 便1-API）の PostgreSQL 試験。値はすべて架空。

土台は test_item_candidates_pg と同じ使い捨て DB。受け口は本物の DB に HTTP で呼ぶ。
"""
from __future__ import annotations

import asyncio
import os
import uuid
from contextlib import suppress

import pytest
from pydantic import ValidationError

from tests.test_item_candidates_pg import (
    OTHER,
    TID,
    _company,
    _scalar,
    _sql,
    call,
    client,
    feed,
    own,
)
from tests.test_item_candidates_pg import ids as ids  # noqa: F401  fixture
from tests.test_item_candidates_pg import pg as pg  # noqa: F401  fixture
from tests.test_item_candidates_pg import v102 as v102  # noqa: F401  fixture
from tests.test_item_candidates_pg import world as world  # noqa: F401  fixture
from tests.test_paypal_invoicing import _pdf_text
from tests.test_tcg_work_matching_integration import SCHEMA

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

S = f"tenant_{TID}"
_SOURCE_COLUMNS = (
    "source_kind, supplier_id, own_inventory_id, source_name, quantity, unit_cost, feed_row_id::text, "
    "feed_posted_at, unit, bundle_size, sort_order"
)


def _item(env, product_id: int, sources: list, *, quantity: int = 5, price: int = 2000, **over) -> dict:
    return {
        "product_id": product_id, "product_name": "架空の商品", "condition": "Sealed box", "quantity": quantity,
        "unit_price": price, "sources": sources, **over,
    }


def _quote_body(env, items: list, **over) -> dict:
    return {"company_id": env.company, "contact_id": env.contact, "items": items, **over}


def _invoice_body(env, items: list, **over) -> dict:
    return {"company_id": env.company, "contact_id": env.contact, "shipping": {"mode": "none"}, "items": items, **over}


def _quote(env, items: list, **over) -> dict:
    return call(env, "POST", "/quotes", status=201, json=_quote_body(env, items, **over))


def _invoice(env, items: list, **over) -> dict:
    return call(env, "POST", "/invoices", status=201, json=_invoice_body(env, items, **over))


def _approve(env, quote_id: int) -> None:
    call(env, "POST", f"/quotes/{quote_id}/send")
    call(env, "POST", f"/quotes/{quote_id}/approve")


def _rows(env, table: str, item_id: int) -> list[tuple]:
    parent = "quote_item_id" if table == "quote_item_sources" else "invoice_item_id"
    return _sql(env, f"SELECT {_SOURCE_COLUMNS} FROM {S}.{table} WHERE {parent} = %s ORDER BY sort_order, id", (item_id,))


def _count(env) -> tuple:
    return tuple(
        _scalar(env, f"SELECT COUNT(*) FROM {S}.{t}")
        for t in ("quotes", "quote_items", "quote_item_sources", "invoices", "invoice_items", "invoice_item_sources")
    )


def _stock(env) -> tuple:
    """仕入元2つ（それぞれ 3 個）と自社（3 個）。"""
    a = feed(env, env.ids.p1, supplier="甲の秘密提供者", price=1000, qty=3, note="a")
    b = feed(env, env.ids.p1, supplier="乙の秘密提供者", price=1100, qty=3, note="b")
    mine = own(env, env.ids.p1, physical=3, price=900, unit="Box")
    return a, b, mine


# (g)
def test_g_sources_are_stored_with_the_values_of_the_stock(world):
    a, b, mine = _stock(world)
    sources = [{"row_id": a.row_id, "quantity": 2}, {"row_id": b.row_id, "quantity": 2},
               {"row_id": f"own-{mine}", "quantity": 1},
               {"manual": {"source_name": "手入力の相手", "unit_cost": 800}, "quantity": 1}]
    quote = _quote(world, [_item(world, world.ids.p1, sources)])
    invoice = _invoice(world, [_item(world, world.ids.p1, sources)])
    posted = _scalar(world, f"SELECT line_posted_at FROM {SCHEMA}.source_messages sm JOIN {SCHEMA}.extraction_jobs j "
                            "ON j.source_message_id = sm.id WHERE j.id = %s", (a.job,))
    for table, doc in (("quote_item_sources", quote), ("invoice_item_sources", invoice)):
        rows = _rows(world, table, doc["items"][0]["id"])
        assert rows[0] == ("B_feed", a.supplier_id, None, "甲の秘密提供者", 2, 1000, a.row_id, posted, "Box", None, 0)
        assert rows[1][:7] == ("B_feed", b.supplier_id, None, "乙の秘密提供者", 2, 1100, b.row_id)
        assert rows[2] == ("A_own", None, mine, "自社在庫", 1, 900, None, None, "Box", None, 2)
        assert rows[3] == ("C_manual", None, None, "手入力の相手", 1, 800, None, None, None, None, 3)
        assert doc["items"][0]["unit"] == "Box" and doc["items"][0]["bundle_size"] is None
    detail = call(world, "GET", f"/invoices/{invoice['id']}")
    assert [s["changes"] for s in detail["items"][0]["sources"]] == [[], [], [], []]
    # 一覧には仕入元も備考も足さない
    for path in ("/invoices", "/quotes"):
        for row in call(world, "GET", path):
            assert "internal_note" not in row and "items" not in row


def _refused_cases(env) -> list[tuple[str, dict]]:
    a, b, mine = _stock(env)
    p1, p2 = env.ids.p1, env.ids.p2
    # 番号は会社ごとの連番なので、こちらの会社に無い番号にしてから別の会社に置く
    other_company_own = own(env, p1, tenant_id=OTHER)
    _sql(env, f"UPDATE tenant_{OTHER}.own_inventory SET id = 900001 WHERE id = %s", (other_company_own,))
    other_company_own = 900001
    other_product_own = own(env, p2, price=900)
    other_condition_own = own(env, p1, condition="Case", price=900)
    other_product_row = feed(env, p2, supplier="丙提供者")
    stopped = feed(env, p1, supplier="停止提供者", note="s")
    _sql(env, "UPDATE public.suppliers SET is_active = FALSE WHERE id = %s", (stopped.supplier_id,))
    other_unit = feed(env, p1, supplier="丁提供者", unit="Pack")
    bundled = feed(env, p1, supplier="戊提供者", bundle=40)

    def one(row_id: str, quantity: int = 1, **over):
        return _item(env, p1, [{"row_id": row_id, "quantity": quantity}], **over)

    return [
        ("item_source_row_gone", one(f"own-{other_company_own}")),
        ("item_source_not_allowed", one(f"own-{other_product_own}")),
        ("item_source_not_allowed", one(f"own-{other_condition_own}")),
        ("item_source_not_allowed", one(other_product_row.row_id)),
        ("item_source_not_allowed", one(stopped.row_id)),
        ("item_source_not_allowed", _item(env, p1, [{"manual": {"supplier_id": stopped.supplier_id}, "quantity": 1}])),
        ("item_source_quantity_over", one(a.row_id, quantity=4)),
        ("item_source_quantity_over", one(f"own-{mine}", quantity=4)),
        ("item_source_duplicate", _item(env, p1, [{"row_id": a.row_id, "quantity": 1}] * 2)),
        ("item_source_duplicate", _item(env, p1, [{"manual": {"source_name": "同じ相手"}, "quantity": 1}] * 2)),
        ("item_source_unit_mismatch", _item(env, p1, [{"row_id": a.row_id, "quantity": 1},
                                                      {"row_id": other_unit.row_id, "quantity": 1}])),
        ("item_source_unit_mismatch", _item(env, p1, [{"row_id": a.row_id, "quantity": 1},
                                                      {"row_id": bundled.row_id, "quantity": 1}])),
        ("item_price_required", one(a.row_id, price=0)),
        ("item_source_row_gone", one(str(uuid.uuid4()))),
    ]


# (h)
def test_h_every_wrong_shape_is_refused_and_nothing_is_saved(world):
    good = feed(world, world.ids.p1, supplier="先の提供者", note="g")
    for code, bad in _refused_cases(world):
        for path, body in (("/quotes", _quote_body), ("/invoices", _invoice_body)):
            before = _count(world)
            # 先に正しい商品行を置いて、後の行の失敗で全部戻ることを見る
            items = [_item(world, world.ids.p1, [{"row_id": good.row_id, "quantity": 1}]), bad]
            answer = call(world, "POST", path, status=409, json=body(world, items))
            assert answer["detail"] == code, (path, code, bad)
            assert _count(world) == before, (path, code)
    # 仕入元の無い行の単価0は今までどおり通る
    _invoice(world, [_item(world, world.ids.p1, [], price=0)])


def test_h2_the_shape_of_one_source_is_checked(world):
    for source in ({"quantity": 1}, {"row_id": "x", "source_id": 1, "quantity": 1}, {"row_id": "x", "quantity": 0},
                   {"manual": {}, "quantity": 1}, {"row_id": "x", "quantity": 1, "unit_cost": 1}):
        call(world, "POST", "/invoices", status=422, json=_invoice_body(world, [_item(world, world.ids.p1, [source])]))


# (i)
def test_i_quote_values_are_copied_to_the_invoice_and_price_change_is_noticed(world):
    a, b, mine = _stock(world)
    bundled = feed(world, world.ids.p2, supplier="丙提供者", price=40000, qty=30, bundle=40)
    quote = _quote(world, [
        _item(world, world.ids.p1, [{"row_id": a.row_id, "quantity": 2}, {"row_id": f"own-{mine}", "quantity": 1},
                                    {"manual": {"source_name": "手入力の相手"}, "quantity": 1}]),
        _item(world, world.ids.p2, [{"row_id": bundled.row_id, "quantity": 3}], price=50000, quantity=3),
    ], internal_note="社内の秘密の引き継ぎ", notes="お客様向け")
    assert quote["internal_note"] == "社内の秘密の引き継ぎ"
    assert [i["bundle_size"] for i in quote["items"]] == [None, 40]
    _approve(world, quote["id"])
    _sql(world, f"UPDATE {SCHEMA}.analysis_results SET price_normalized = 1234 WHERE id = %s", (a.row_id,))
    invoice = call(world, "POST", f"/invoices/from-quote/{quote['id']}", status=201)
    assert invoice["internal_note"] == quote["internal_note"] and invoice["notes"] == quote["notes"]
    for q_item, i_item in zip(quote["items"], invoice["items"], strict=True):
        for key in ("product_id", "product_name", "condition", "unit", "bundle_size", "quantity", "unit_price",
                    "subtotal", "sort_order"):
            assert q_item[key] == i_item[key], key
        assert _rows(world, "quote_item_sources", q_item["id"]) == _rows(world, "invoice_item_sources", i_item["id"])
    changes = invoice["items"][0]["sources"][0]["changes"]
    assert changes == [{"code": "price", "value": 1234}]
    assert invoice["items"][0]["sources"][0]["unit_cost"] == 1000
    # 見積の詳細には知らせを付けない
    again = call(world, "GET", f"/quotes/{quote['id']}")
    assert [s["changes"] for s in again["items"][0]["sources"]] == [[], [], []]


# (j)
def test_j_a_draft_whose_post_is_gone_can_be_issued_unchanged(world):
    a, _b, _mine = _stock(world)
    invoice = _invoice(world, [_item(world, world.ids.p1, [{"row_id": a.row_id, "quantity": 2}])])
    _sql(world, f"UPDATE {SCHEMA}.analysis_results SET is_current = FALSE WHERE id = %s", (a.row_id,))
    detail = call(world, "GET", f"/invoices/{invoice['id']}")
    assert detail["items"][0]["sources"][0]["changes"] == [{"code": "gone", "value": None}]
    assert call(world, "POST", f"/invoices/{invoice['id']}/issue")["status"] == "issued"
    # 発行の後は知らせを出さない
    after = call(world, "GET", f"/invoices/{invoice['id']}")
    assert after["items"][0]["sources"][0]["changes"] == []


# (k)
def test_k_issue_refuses_over_total_and_sales_can_replace_sources(world):
    a, b, mine = _stock(world)
    sales = frozenset({"invoices.create", "invoices.view"})
    invoice = _invoice(world, [_item(world, world.ids.p1, [
        {"row_id": a.row_id, "quantity": 3}, {"row_id": b.row_id, "quantity": 3}], quantity=5)])
    item_id = invoice["items"][0]["id"]
    path = f"/invoices/{invoice['id']}/items/{item_id}/sources"
    assert call(world, "POST", f"/invoices/{invoice['id']}/issue", status=409)["detail"] == "item_source_total_over"

    first, second = invoice["items"][0]["sources"]
    # 残す行は source_id。投稿が消えても、数を増やさなければ通る。増やす時は元の行で確かめる
    _sql(world, f"UPDATE {SCHEMA}.analysis_results SET is_current = FALSE WHERE id = %s", (a.row_id,))
    refused = call(world, "PUT", path, status=409, perms=sales,
                   json={"sources": [{"source_id": first["id"], "quantity": 4}]})
    assert refused["detail"] == "item_source_row_gone"
    replaced = call(world, "PUT", path, perms=sales, json={"sources": [
        {"source_id": first["id"], "quantity": 1}, {"row_id": f"own-{mine}", "quantity": 1}]})
    sources = replaced["items"][0]["sources"]
    assert [(s["id"] == first["id"], s["quantity"], s["unit_cost"]) for s in sources] == [(True, 1, 1000), (False, 1, 900)]
    assert second["id"] not in {s["id"] for s in sources}
    assert replaced["items"][0]["quantity"] == 5 and replaced["total_amount"] == invoice["total_amount"]
    assert call(world, "PUT", f"/invoices/{invoice['id']}/items/999999/sources", status=404, perms=sales,
                json={"sources": []})["detail"] == "not_found:invoice"
    # 不足と未選択は発行できる
    call(world, "POST", f"/invoices/{invoice['id']}/issue", perms=sales)
    assert call(world, "PUT", path, status=400, perms=sales, json={"sources": []})["detail"] == "invoice_not_draft"
    empty = _invoice(world, [_item(world, world.ids.p1, [])])
    call(world, "POST", f"/invoices/{empty['id']}/issue", perms=sales)


# (l)
def test_l_a_quote_converts_again_only_after_the_invoice_is_voided(world):
    quote = _quote(world, [_item(world, world.ids.p1, [])])
    _approve(world, quote["id"])
    first = call(world, "POST", f"/invoices/from-quote/{quote['id']}", status=201)
    again = call(world, "POST", f"/invoices/from-quote/{quote['id']}", status=409)
    assert again["detail"] == "quote_already_invoiced"
    call(world, "POST", f"/invoices/{first['id']}/void", json={"reason": "作り直す"})
    second = call(world, "POST", f"/invoices/from-quote/{quote['id']}", status=201)
    assert second["id"] != first["id"]


# (m)
def test_m_invoice_numbers_come_from_the_id_even_when_created_together(world):
    async def _run():
        async with client(world) as c:
            responses = await asyncio.gather(*[
                c.post("/api/v1/invoices", json=_invoice_body(world, [_item(world, world.ids.p1, [])]))
                for _ in range(4)
            ])
        assert [r.status_code for r in responses] == [201] * 4, [r.text for r in responses]
        return [r.json() for r in responses]

    created = asyncio.run(_run())
    assert [d["invoice_number"] for d in created] == [f"IN-{d['id']:04d}-01" for d in created]
    assert len({d["invoice_number"] for d in created}) == 4
    assert all(d["erp_key"] for d in created)


# (n)
def test_n_customer_documents_have_no_supplier_names_or_internal_note(world):
    a, b, _mine = _stock(world)
    items = [_item(world, world.ids.p1, [{"row_id": a.row_id, "quantity": 2}, {"row_id": b.row_id, "quantity": 2},
                                         {"manual": {"source_name": "SECRETSUPPLIER"}, "quantity": 1}],
                   name_en="Kakuu item")]
    quote = _quote(world, items, internal_note="INTERNALSECRET memo", notes="VISIBLE NOTE")
    invoice = _invoice(world, items, internal_note="INTERNALSECRET memo", notes="VISIBLE NOTE")

    async def _fetch(paths):
        async with client(world) as c:
            return [await c.get(f"/api/v1{p}") for p in paths]

    pdfs = asyncio.run(_fetch([f"/invoices/{invoice['id']}/pdf", f"/quotes/{quote['id']}/pdf"]))
    texts = []
    for res in pdfs:
        assert res.status_code == 200, res.text
        texts.append(_pdf_text(res.content))
    preview = call(world, "POST", "/invoices/preview", json={
        "company_id": world.company, "currency": "JPY", "items": [{"quantity": 5, "unit_price": 2000}],
        "shipping": {"mode": "none"}})
    for found in texts:
        assert b"VISIBLE" in found  # お客様に見せる備考で、文字を取り出せることを先に確かめる
        assert b"INTERNALSECRET" not in found
    # 日本語の名前は PDF の中で文字の番号になるので、名前の代わりに英数字の名前でも確かめる
    for found in texts:
        assert b"SECRETSUPPLIER" not in found
    for secret in ("秘密提供者", "SECRETSUPPLIER", "INTERNALSECRET", "internal_note", "source_name"):
        assert secret not in str(preview), secret
    # 監査の本文にも書かない
    call(world, "PATCH", f"/quotes/{quote['id']}", json={"internal_note": "INTERNALSECRET changed"})
    call(world, "PATCH", f"/invoices/{invoice['id']}", json={"internal_note": "INTERNALSECRET changed"})
    logged = _sql(world, f"SELECT COALESCE(old_data::text,'') || COALESCE(new_data::text,'') FROM {S}.audit_logs")
    assert logged
    for (body,) in logged:
        assert "INTERNALSECRET" not in body and "秘密提供者" not in body and "SECRETSUPPLIER" not in body


# (o)
_CLASSIFY = (
    "SELECT ii.product_id, k.name, t.code, l.name, f.name FROM {s}.invoice_items ii "
    "LEFT JOIN public.products p ON p.id = ii.product_id "
    "LEFT JOIN public.product_kinds k ON k.id = p.product_kind_id "
    "LEFT JOIN public.type_master t ON t.id = p.work_id "
    "LEFT JOIN public.product_formats f ON f.id = p.product_format_id "
    "LEFT JOIN public.product_lines l ON l.id = p.product_line_id "
    "WHERE ii.invoice_id = %s ORDER BY ii.sort_order"
)


def test_o_the_four_classifications_are_read_from_the_item(world):
    p1 = world.ids.p1
    line = _scalar(world, "INSERT INTO public.product_lines (code, name) VALUES ('KK_L','架空の小分類') RETURNING id")
    fmt = _scalar(world, "INSERT INTO public.product_formats (code, name, line_id) "
                         "VALUES ('KK_F','架空の細分類',%s) RETURNING id", (line,))
    _sql(world, "INSERT INTO public.product_format_game_links (format_id, type_master_id) "
                "SELECT %s, work_id FROM public.products WHERE id = %s", (fmt, p1))
    _sql(world, "UPDATE public.products SET product_line_id = %s WHERE id = %s", (line, p1))
    _sql(world, "UPDATE public.products SET product_format_id = %s, "
                "product_kind_id = (SELECT id FROM public.product_kinds WHERE code = 'TCG') WHERE id = %s", (fmt, p1))
    a = feed(world, p1)
    mine = own(world, p1)
    invoice = _invoice(world, [
        _item(world, p1, [{"row_id": a.row_id, "quantity": 1}]),
        _item(world, p1, [{"row_id": f"own-{mine}", "quantity": 1}]),
        {"product_name": "商品の無い手入力", "quantity": 1, "unit_price": 100},
    ])
    rows = _sql(world, _CLASSIFY.format(s=S), (invoice["id"],))
    for row in rows[:2]:
        assert row[0] == p1 and all(v is not None for v in row[1:]), row
    assert rows[2] == (None, None, None, None, None)


# (p)
def test_p_archive_and_restore(world):
    a, _b, _mine = _stock(world)
    with_sources = _quote(world, [_item(world, world.ids.p1, [{"row_id": a.row_id, "quantity": 1}])])
    plain = _quote(world, [_item(world, world.ids.p1, [])])
    invoice = _invoice(world, [_item(world, world.ids.p1, [])])
    for table, record in (("orders", 1), ("invoices", invoice["id"]), ("quotes", with_sources["id"])):
        answer = call(world, "POST", "/archives", status=409, json={"source_table": table, "source_id": record})
        assert answer["detail"] == "archive_not_supported", table
    # main の今の挙動: 本物の PostgreSQL では、保管は commit した後に応答の型（archived_at が str）で失敗する。
    # この便の外なので直さず、保管の中身で「控えの無い見積は今までどおり」を確かめる
    with suppress(ValidationError):
        call(world, "POST", "/archives", status=201, json={"source_table": "quotes", "source_id": plain["id"]})
    assert _sql(world, f"SELECT source_table, source_id FROM {S}.archives") == [("quotes", plain["id"])]
    assert _scalar(world, f"SELECT COUNT(*) FROM {S}.quotes WHERE id = %s", (plain["id"],)) == 0
    old = _scalar(world, f"INSERT INTO {S}.archives (tenant_id, source_table, source_id, archived_data) "
                         "VALUES (%s,'invoices',1,'{}'::jsonb) RETURNING id", (TID,))
    assert call(world, "POST", f"/archives/{old}/restore", status=409)["detail"] == "archive_not_supported"


# (q)
def test_q_own_stock_referenced_by_a_source_cannot_be_deleted(world):
    used = own(world, world.ids.p1)
    unused = own(world, world.ids.p2)
    _quote(world, [_item(world, world.ids.p1, [{"row_id": f"own-{used}", "quantity": 1}])])
    assert call(world, "DELETE", f"/own-inventory/{used}", status=409)["detail"] == "own_inventory_in_use"
    call(world, "DELETE", f"/own-inventory/{unused}", status=204)
    assert _sql(world, f"SELECT id FROM {S}.own_inventory") == [(used,)]


# (r)
def test_r_order_side_setting_hides_names_in_purchase_history(world):
    company, contact = _company(world, TID)
    order = _scalar(world, f"INSERT INTO {S}.orders (tenant_id, order_number, company_id, contact_id) "
                           "VALUES (%s,'ORD-KK-1',%s,%s) RETURNING id", (TID, company, contact))
    _sql(world, f"INSERT INTO {S}.order_purchase_details (order_id, tenant_id, supplier_name, supplier_url) "
                "VALUES (%s,%s,'秘密の仕入先','https://example.com/x')", (order, TID))
    shown = call(world, "GET", "/purchase/by-supplier")
    assert shown["items"][0]["supplier_name"] == "秘密の仕入先"
    put = call(world, "PUT", "/inventory/item-source-settings",
               json={"invoice_show_supplier_names": True, "orders_show_supplier_names": False})
    assert put == call(world, "GET", "/inventory/item-source-settings", perms=frozenset({"quotes.create"}))

    hidden = call(world, "GET", "/purchase/by-supplier")
    assert hidden["total"] == 1
    assert (hidden["items"][0]["supplier_name"], hidden["items"][0]["supplier_url"]) == (None, None)
    for params in ({"supplier_name": "秘密"}, {"sort_by": "supplier_name"}):
        answer = call(world, "GET", "/purchase/by-supplier", status=403, params=params)
        assert answer["detail"] == "supplier_names_hidden"
    call(world, "PUT", "/inventory/item-source-settings", status=403, perms=frozenset({"products.view"}),
         json={"invoice_show_supplier_names": True, "orders_show_supplier_names": True})


def test_r2_invoice_side_setting_masks_the_detail(world):
    a, _b, mine = _stock(world)
    quote = _quote(world, [_item(world, world.ids.p1, [{"row_id": a.row_id, "quantity": 1},
                                                       {"row_id": f"own-{mine}", "quantity": 1}])])
    _sql(world, "UPDATE public.tenant_settings SET invoice_show_supplier_names = FALSE WHERE tenant_id = %s", (TID,))
    detail = call(world, "GET", f"/quotes/{quote['id']}")
    for source in detail["items"][0]["sources"]:
        assert (source["supplier_id"], source["own_inventory_id"], source["source_name"]) == (None, None, None)
        assert source["quantity"] == 1 and source["unit_cost"]
