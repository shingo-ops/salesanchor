"""テスト用の lead→company→order 生成ヘルパー。"""

async def _resolve_db_session(client):
    from app.database import get_db
    from app.main import app

    transport = getattr(client, "_transport", None)
    app_obj = getattr(transport, "app", None) or app
    override_get_db = app_obj.dependency_overrides.get(get_db)
    if override_get_db is None:
        raise RuntimeError("db_session override not found for test client")
    db_session_gen = override_get_db()
    db_session = await db_session_gen.__anext__()
    await db_session_gen.aclose()
    return db_session


async def create_lead(client, name="テストリード"):
    r = await client.post("/api/v1/leads", json={"customer_name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def create_company(client, lead_id, deal_id=None, name="テスト会社", **kw):
    body = {"lead_id": lead_id, "name": name, **({"deal_id": deal_id} if deal_id else {}), **kw}
    r = await client.post("/api/v1/companies", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


_ORDER_COLUMNS = (
    "company_id", "contact_id", "invoice_id", "order_number", "total_amount", "currency", "status",
    "shipping_carrier", "shipping_fee", "shipping_country", "notes",
)


async def insert_order(client, *, json: dict):
    """試験の準備の注文を、行を直接入れて作る（POST /orders は閉じた。invoice-order-link 便2-API D17）。

    返り値は `status_code`・`text`・`json()` を持つ（中身は GET /orders/{id} の返事）。
    """
    from types import SimpleNamespace

    from sqlalchemy import text

    values = {"tenant_id": 999, "currency": "JPY", "status": "awaiting_payment"}
    values.update({k: json[k] for k in _ORDER_COLUMNS if k in json})
    db = await _resolve_db_session(client)
    order_id = (await db.execute(
        text(
            f"INSERT INTO orders ({', '.join(values)}) VALUES ({', '.join(':' + k for k in values)}) RETURNING id"
        ),
        values,
    )).scalar_one()
    await db.commit()
    r = await client.get(f"/api/v1/orders/{order_id}")
    assert r.status_code == 200, r.text
    return SimpleNamespace(status_code=201, text=r.text, json=r.json)


async def insert_order_items(client, order_id: int, items: list[dict]) -> list[dict]:
    """試験の準備の商品行を直接入れて、GET /orders/{id}/items の返事を返す。"""
    from sqlalchemy import text

    db = await _resolve_db_session(client)
    for item in items:
        values = {"tenant_id": 999, "order_id": order_id, **item}
        await db.execute(
            text(f"INSERT INTO order_items ({', '.join(values)}) VALUES ({', '.join(':' + k for k in values)})"),
            values,
        )
    await db.commit()
    r = await client.get(f"/api/v1/orders/{order_id}/items")
    assert r.status_code == 200, r.text
    return r.json()


async def delete_order_row(client, order_id: int) -> None:
    """注文の行を消す（DELETE /orders は閉じた。子の行が CASCADE で消えることを見る試験用）。"""
    from sqlalchemy import text

    db = await _resolve_db_session(client)
    await db.execute(text("DELETE FROM orders WHERE id = :id"), {"id": order_id})
    await db.commit()


async def create_txn_chain(client, order_number="ORD-TEST-1", **order_kw):
    """lead→company→order まで一気通貫。戻り値: dict(ids)"""
    lead_id = await create_lead(client)
    company_id = await create_company(client, lead_id)
    r = await insert_order(client, json={"company_id": company_id, "order_number": order_number, **order_kw})
    return {"lead_id": lead_id, "company_id": company_id, "order_id": r.json()["id"]}
