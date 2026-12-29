"""PayPal 決済テスト用 test-invoice エンドポイントのテスト。

対応 AC: design.md #2(live拒否)/#3(未接続400)/#4(会社・担当者 find-or-create 再利用)。
DB は conftest の SQLite、PayPal 呼び出し(get_credentials/create_invoice_draft/send_invoice)はモック。
ADR-101 改訂 2026-06-12: Invoicing 方式へ移行（下書きを作ってから送る）。
"""

import pytest_asyncio
from sqlalchemy import text

from app.services import paypal_payments as svc


@pytest_asyncio.fixture(autouse=True)
async def _remove_allocations(db_session):
    """動作試験の請求書は注文の割り当ての行も作る。共通の後片付けはこの表を消さないので、ここで消す。"""
    yield
    await db_session.execute(text("DELETE FROM order_item_allocations"))
    await db_session.commit()


async def test_test_invoice_live_rejected(client, monkeypatch):
    """live 環境では 400（実課金防止）。"""
    async def _creds(db, tid):
        return {"client_id": "x", "client_secret": "y", "environment": "live"}

    monkeypatch.setattr(svc, "get_credentials", _creds)
    resp = await client.post("/api/v1/integrations/paypal/test-invoice", json={})
    assert resp.status_code == 400
    assert "sandbox" in resp.json()["detail"]


async def test_test_invoice_not_configured(client, monkeypatch):
    """PayPal 未接続では 400。"""
    async def _none(db, tid):
        return None

    monkeypatch.setattr(svc, "get_credentials", _none)
    resp = await client.post("/api/v1/integrations/paypal/test-invoice", json={})
    assert resp.status_code == 400


async def test_test_invoice_success_and_dedup(client, monkeypatch):
    """sandbox でテスト請求書＋PayPal 請求書送付。2回呼んでも会社/担当者は再利用（重複作成しない）。"""
    async def _creds(db, tid):
        return {"client_id": "x", "client_secret": "y", "environment": "sandbox"}

    monkeypatch.setattr(svc, "get_credentials", _creds)
    monkeypatch.setattr(
        svc, "create_invoice_draft",
        lambda *a, **k: {"ok": True, "paypal_invoice_id": "INV2-TEST", "status_code": 201,
                         "message": "OK", "duplicate_number": False},
    )
    monkeypatch.setattr(
        svc, "send_invoice",
        lambda *a, **k: {"ok": True, "recipient_view_url": "https://sandbox.paypal/x",
                         "invoicer_view_url": None, "status_code": 200, "message": "OK"},
    )

    r1 = await client.post("/api/v1/integrations/paypal/test-invoice", json={})
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["approval_url"] == "https://sandbox.paypal/x"
    assert b1["amount"] == 600
    assert b1["currency"] == "JPY"

    r2 = await client.post("/api/v1/integrations/paypal/test-invoice", json={})
    assert r2.status_code == 200, r2.text
    # 2回目は別請求書（採番が進む）だが会社/担当者は再利用される
    assert r2.json()["invoice_id"] != b1["invoice_id"]


async def test_test_invoice_create_failure_502(client, db_session, monkeypatch):
    """PayPal の下書き作成に失敗した時は 502。請求書と注文は残る（カード B §2-7）。"""
    async def _creds(db, tid):
        return {"client_id": "x", "client_secret": "y", "environment": "sandbox"}

    monkeypatch.setattr(svc, "get_credentials", _creds)
    monkeypatch.setattr(
        svc, "create_invoice_draft",
        lambda *a, **k: {"ok": False, "paypal_invoice_id": None, "status_code": 500, "message": "fail",
                         "duplicate_number": False},
    )
    count = text("SELECT (SELECT COUNT(*) FROM invoices), (SELECT COUNT(*) FROM orders)")
    before = (await db_session.execute(count)).one()
    resp = await client.post("/api/v1/integrations/paypal/test-invoice", json={})
    assert resp.status_code == 502
    assert resp.json()["detail"] == "fail"
    after = (await db_session.execute(count)).one()
    assert (after[0] - before[0], after[1] - before[1]) == (1, 1)
