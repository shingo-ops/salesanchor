# ruff: noqa: F811
"""PayPal の請求の送付と取り消しの順番の PostgreSQL 試験（便2-API の B・カード §3）。値はすべて架空。

土台は test_order_flow_pg と同じ使い捨て DB。PayPal は、請求の状態を覚えて呼ばれた順番を記録する偽物に
置き換える（本物へは通信しない）。
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading
from types import SimpleNamespace

import httpx
import pytest

from app.services import paypal_invoice_flow as flow
from app.services import paypal_payments
from tests.test_item_candidates_pg import TID, _sql
from tests.test_item_candidates_pg import ids as ids  # noqa: F401  fixture
from tests.test_item_candidates_pg import pg as pg  # noqa: F401  fixture
from tests.test_item_candidates_pg import v102 as v102  # noqa: F401  fixture
from tests.test_item_candidates_pg import world as world  # noqa: F401  fixture
from tests.test_order_flow_pg import (
    S,
    api,
    issued,
    manual_own,
    order_of,
    own_item,
    run,
    stock,
)
from tests.test_order_flow_pg import env as env  # noqa: F401  fixture

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

EMAIL = "buyer@example.com"
LIVE = ("DRAFT", "SCHEDULED", "SENT", "UNPAID")


class FakePayPal:
    """PayPal の請求の偽物。invoices: 番号 → {status, email}。calls: (操作, 番号) の順。"""

    def __init__(self, env):
        self.env = env
        self.invoices: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.hooks: dict[str, object] = {}
        self.fail: dict[str, list[dict]] = {}  # 操作 → 次に返す失敗の返事
        self.open_transactions: list[int] = []
        self.captures = False  # True: 支払いのリンクの受け取りが通る
        self._lock = threading.Lock()
        self._count = 0

    def add(self, number: str, status: str = "DRAFT", email: str = EMAIL) -> None:
        self.invoices[number] = {"status": status, "email": email}

    def live(self) -> list[str]:
        """お客様に払える（払えるようになる）請求。"""
        return sorted(k for k, v in self.invoices.items() if v["status"] in LIVE)

    def ops(self) -> list[str]:
        return [op for op, _ in self.calls]

    def _enter(self, op: str, number: str) -> dict | None:
        with self._lock:
            self.calls.append((op, number))
            with self.env.pg[0].cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM pg_stat_activity WHERE datname = current_database() "
                    "AND state LIKE 'idle in transaction%%'"
                )
                self.open_transactions.append(cur.fetchone()[0])
            queued = self.fail.get(op)
            return queued.pop(0) if queued else None

    def _hook(self, op: str, number: str) -> None:
        hook = self.hooks.get(op)
        if hook is not None:
            hook(number)

    def create_invoice_draft(self, env, client_id, client_secret, *, recipient_email, **_):
        failed = self._enter("create", "")
        if failed is not None:
            self._hook("create_failed", "")
            return {"ok": False, "paypal_invoice_id": None, "duplicate_number": False, **failed}
        with self._lock:
            self._count += 1
            number = f"INV2-NEW-{self._count}"
            self.add(number, "DRAFT", recipient_email)
        self._hook("create", number)
        return {"ok": True, "paypal_invoice_id": number, "status_code": 201, "message": "OK",
                "duplicate_number": False}

    def send_invoice(self, env, client_id, client_secret, number):
        failed = self._enter("send", number)
        if failed is not None:
            return {"ok": False, **failed}
        invoice = self.invoices.get(number)
        if invoice is None or invoice["status"] not in ("DRAFT", "SCHEDULED"):
            return {"ok": False, "status_code": 422, "message": "送れない状態"}
        invoice["status"] = "SENT"
        self._hook("send", number)
        return {"ok": True, "status_code": 200, "recipient_view_url": f"https://pay.example/{number}",
                "invoicer_view_url": f"https://own.example/{number}", "message": "OK"}

    def _remove(self, op: str, number: str, allowed: tuple, after: str | None) -> dict:
        failed = self._enter(op, number)
        if failed is not None:
            return {"ok": False, **failed}
        invoice = self.invoices.get(number)
        if invoice is None:
            return {"ok": False, "status_code": 404, "message": "HTTP 404"}
        if invoice["status"] not in allowed:
            return {"ok": False, "status_code": 422, "message": "HTTP 422"}
        if after is None:
            del self.invoices[number]
        else:
            invoice["status"] = after
        self._hook(op, number)
        return {"ok": True, "status_code": 204, "message": "OK"}

    def capture_order(self, env, client_id, client_secret, number):
        self._enter("capture", number)
        if not self.captures:
            return {"ok": True, "captured": False, "fee": None, "status_code": 422, "message": "未承認"}
        self._hook("capture", number)
        return {"ok": True, "captured": True, "fee": None, "payment_date": None, "status_code": 201, "message": "OK"}

    def delete_invoice(self, env, client_id, client_secret, number):
        return self._remove("delete", number, ("DRAFT", "SCHEDULED"), None)

    def cancel_sent_invoice(self, env, client_id, client_secret, number):
        return self._remove("cancel", number, ("SENT", "UNPAID"), "CANCELLED")

    def get_invoice_status(self, env, client_id, client_secret, number):
        failed = self._enter("status", number)
        base = {"paid": False, "fee": None, "payment_date": None, "recipient_email": None,
                "recipient_view_url": None, "invoicer_view_url": None}
        if failed is not None:
            return {**base, "ok": False, "status": None, "message": "失敗", **failed}
        self._hook("status", number)
        invoice = self.invoices.get(number)
        if invoice is None:
            return {**base, "ok": False, "status": None, "status_code": 404, "message": "HTTP 404"}
        url = None if invoice["status"] == "DRAFT" else f"https://pay.example/{number}"
        return {**base, "ok": True, "status": invoice["status"], "paid": invoice["status"] == "PAID",
                "status_code": 200, "recipient_email": invoice["email"], "recipient_view_url": url,
                "message": "OK"}


@pytest.fixture
def paypal(env, monkeypatch):
    fake = FakePayPal(env)

    async def _creds(db, tenant_id):
        return {"client_id": "架空", "client_secret": "架空", "environment": "sandbox"}

    monkeypatch.setattr(paypal_payments, "get_credentials", _creds)
    for name in ("create_invoice_draft", "send_invoice", "delete_invoice", "cancel_sent_invoice",
                 "get_invoice_status", "capture_order"):
        monkeypatch.setattr(paypal_payments, name, getattr(fake, name))
    _sql(env, f"UPDATE {S}.contacts SET primary_email = %s WHERE id = %s", (EMAIL, env.contact))
    # 知らせを受け取る人を1人入れる
    _sql(env, "INSERT INTO public.users (id, tenant_id, username, email, full_name, is_active) "
              "VALUES (5961, %s, 'staff961', 'staff961@example.com', '架空担当', TRUE) ON CONFLICT DO NOTHING",
         (TID,))
    _sql(env, f"INSERT INTO {S}.notice_fallback_recipients (user_id) VALUES (5961)")
    return fake


@pytest.fixture
def webhook(paypal, monkeypatch):
    """入金の通知と戻りの画面に要る偽物。返すのは、認証情報の偽物。"""
    creds = paypal_payments.get_credentials

    async def _webhook_id(db, tenant_id):
        return "WH-1"

    monkeypatch.setattr(paypal_payments, "get_webhook_id", _webhook_id)
    monkeypatch.setattr(paypal_payments, "verify_webhook", lambda *a, **k: True)
    return creds


def kinds(env) -> list[str]:
    return [r[0] for r in _sql(env, f"SELECT kind FROM {S}.user_notices ORDER BY id")]


def paid_event(invoice_id: int, number: str) -> dict:
    return {"event_type": "INVOICING.INVOICE.PAID",
            "resource": {"invoice": {"id": number, "detail": {"reference": f"{TID}:{invoice_id}"}}}}


def notify_paid(env, invoice_id: int, number: str) -> None:
    res = run(env, [("POST", "/integrations/paypal/webhook", paid_event(invoice_id, number))])[0]
    assert res.status_code == 200, res.text


def pay_return(env, invoice_id: int, number: str, *, status: int) -> None:
    original = paypal_payments.parse_return_token
    paypal_payments.parse_return_token = lambda t: (TID, invoice_id)
    try:
        res = run(env, [("GET", f"/integrations/paypal/return?t=dummy&token={number}", None)])[0]
    finally:
        paypal_payments.parse_return_token = original
    assert res.status_code == status, res.text


# ---------------------------------------------------------------------------
# 道具
# ---------------------------------------------------------------------------


def paypal_invoice(env, *, number: str | None = None, url: str | None = None) -> tuple[int, int]:
    """自社在庫を2つ取り置いた、PayPal 払いの発行済み請求書。(請求書, 自社在庫)。"""
    own_id = manual_own(env, env.ids.p1, physical=5)
    doc = issued(env, [own_item(env, env.ids.p1, own_id, 2)])
    _sql(env, f"UPDATE {S}.invoices SET payment_method = 'paypal', paypal_order_id = %s, "
              "paypal_approval_url = %s WHERE id = %s", (number, url, doc["id"]))
    return doc["id"], own_id


def saved(env, invoice_id: int) -> tuple:
    """(請求書の状態, PayPal の番号, 支払いのリンク)。"""
    return _sql(env, f"SELECT status, paypal_order_id, paypal_approval_url FROM {S}.invoices WHERE id = %s",
                (invoice_id,))[0]


def send_link(env, invoice_id: int, status: int = 200) -> dict:
    return api(env, "POST", f"/invoices/{invoice_id}/paypal-link", status=status)


def void_invoice(env, invoice_id: int, status: int = 200) -> dict:
    return api(env, "POST", f"/invoices/{invoice_id}/void", {"reason": "架空の理由"}, status=status)


def together(env, invoice_id: int, own_id: int, invoice_status: str) -> None:
    """請求書・注文・引当済みがそろっていること。"""
    order_status = {"issued": "awaiting_payment", "voided": "cancelled", "paid": "sourcing"}[invoice_status]
    assert saved(env, invoice_id)[0] == invoice_status
    assert order_of(env, invoice_id)["status"] == order_status
    assert stock(env, own_id) == (5, 0 if invoice_status == "voided" else 2)


# ---------------------------------------------------------------------------
# (a) 表の全部のマス: 送り直し
# ---------------------------------------------------------------------------

_UNUSUAL = ("MARKED_AS_PAID", "PAID_EXTERNAL", "PARTIALLY_PAID", "PAYMENT_PENDING", "REFUNDED",
            "PARTIALLY_REFUNDED", "MARKED_AS_REFUNDED", "SOMETHING_NEW")


@pytest.mark.parametrize("state,cancel,resend", [
    ("DRAFT", "delete", "send"), ("SCHEDULED", "delete", "send"), ("SENT", "cancel", "keep"),
    ("UNPAID", "cancel", "keep"), ("CANCELLED", "done", "recreate"), ("AUTO_CANCELLED", "done", "recreate"),
    (flow.MISSING, "done", "recreate"), ("PAID", "paid", "paid"),
    *[(state, "refuse", "refuse") for state in _UNUSUAL],
])
def test_a_table_of_decisions(state, cancel, resend):
    assert (flow.decide_cancel(state), flow.decide_resend(state)) == (cancel, resend)


@pytest.mark.parametrize("state", ["DRAFT", "SCHEDULED", "SENT", "UNPAID", "CANCELLED", "AUTO_CANCELLED",
                                   flow.MISSING, "PAID", *_UNUSUAL])
def test_a_resend_in_every_state(env, paypal, state):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD", url="https://pay.example/old")
    if state != flow.MISSING:
        paypal.add("INV2-OLD", state)
    action = flow.decide_resend(state)
    status = 409 if action in ("paid", "refuse") else 200
    answer = send_link(env, invoice_id, status)
    if action == "send":
        assert paypal.ops() == ["status", "send"]
        assert saved(env, invoice_id)[1:] == ("INV2-OLD", "https://pay.example/INV2-OLD")
    elif action == "keep":
        assert paypal.ops() == ["status"]
        assert saved(env, invoice_id)[1:] == ("INV2-OLD", "https://pay.example/old")
        assert answer["paypal_approval_url"] == "https://pay.example/old"
    elif action == "recreate":
        assert paypal.ops() == ["status", "create", "send"]
        assert saved(env, invoice_id)[1:] == ("INV2-NEW-1", "https://pay.example/INV2-NEW-1")
        assert paypal.live() == ["INV2-NEW-1"]
    else:
        assert paypal.ops() == ["status"]
        assert answer["detail"] == ("paypal_already_paid" if action == "paid" else "paypal_status_not_allowed")
        assert saved(env, invoice_id)[1] == "INV2-OLD"
    together(env, invoice_id, own_id, "paid" if action == "paid" else "issued")


def test_a_resend_is_refused_while_the_status_cannot_be_read(env, paypal):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD")
    for code in (None, 401, 500):
        paypal.fail["status"] = [{"status_code": code}]
        assert send_link(env, invoice_id, 502)["detail"] == "paypal_status_unreadable"
    assert paypal.ops() == ["status"] * 3
    together(env, invoice_id, own_id, "issued")
    send_link(env, invoice_id)
    assert paypal.invoices["INV2-OLD"]["status"] == "SENT"


def test_a_failed_send_keeps_the_number_and_the_next_press_sends_the_same_draft(env, paypal):
    invoice_id, _ = paypal_invoice(env)
    paypal.fail["send"] = [{"status_code": 500, "message": "架空の失敗"}]
    assert send_link(env, invoice_id, 502)["detail"] == "架空の失敗"
    assert saved(env, invoice_id)[1:] == ("INV2-NEW-1", None)
    send_link(env, invoice_id)
    assert paypal.ops() == ["create", "send", "status", "send"] and paypal.live() == ["INV2-NEW-1"]


def test_a_sent_invoice_without_a_saved_link_gets_the_link(env, paypal):
    invoice_id, _ = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "SENT")
    assert send_link(env, invoice_id)["paypal_approval_url"] == "https://pay.example/INV2-OLD"
    assert paypal.ops() == ["status"]


def test_a_duplicate_invoice_number_keeps_the_old_number(env, paypal):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.fail["create"] = [{"status_code": 422, "message": "架空", "duplicate_number": True}]
    assert send_link(env, invoice_id, 409)["detail"] == "paypal_invoice_number_conflict"
    assert saved(env, invoice_id)[1] == "INV2-OLD"
    together(env, invoice_id, own_id, "issued")


# ---------------------------------------------------------------------------
# (b) 送っている間の取り消し
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("during", ["create", "send"])
def test_b_void_while_sending_leaves_nothing_payable(env, paypal, during):
    invoice_id, own_id = paypal_invoice(env)
    voided = []
    paypal.hooks[during] = lambda number: voided.append(void_invoice(env, invoice_id))
    assert send_link(env, invoice_id, 409)["detail"] == "paypal_invoice_changed"
    assert len(voided) == 1 and paypal.live() == []
    together(env, invoice_id, own_id, "voided")


# ---------------------------------------------------------------------------
# (c) 番号を保存した直後にサーバーが落ちた形
# ---------------------------------------------------------------------------


def _crash_after_saving_the_number(env, paypal, invoice_id: int) -> None:
    def _down(*_args, **_kwargs):
        raise RuntimeError("架空の停止")

    original = paypal_payments.send_invoice
    paypal_payments.send_invoice = _down
    try:
        with pytest.raises(RuntimeError):
            send_link(env, invoice_id)
    finally:
        paypal_payments.send_invoice = original
    assert saved(env, invoice_id)[1:] == ("INV2-NEW-1", None) and paypal.live() == ["INV2-NEW-1"]


def test_c_void_after_a_crash_deletes_the_draft(env, paypal):
    invoice_id, own_id = paypal_invoice(env)
    _crash_after_saving_the_number(env, paypal, invoice_id)
    void_invoice(env, invoice_id)
    assert paypal.invoices == {} and paypal.ops()[-2:] == ["status", "delete"]
    together(env, invoice_id, own_id, "voided")


def test_c_resend_after_a_crash_makes_only_one_invoice(env, paypal):
    invoice_id, _ = paypal_invoice(env)
    _crash_after_saving_the_number(env, paypal, invoice_id)
    send_link(env, invoice_id)
    assert paypal.ops().count("create") == 1 and paypal.live() == ["INV2-NEW-1"]


# ---------------------------------------------------------------------------
# (d) 送付を2つ同時に押す
# ---------------------------------------------------------------------------


def test_d_two_sends_at_once_leave_one_invoice(env, paypal):
    invoice_id, own_id = paypal_invoice(env)
    barrier = threading.Barrier(2, timeout=20)
    paypal.hooks["create"] = lambda number: barrier.wait()  # 2つとも「番号なし」を読んだ後にそろう
    request = ("POST", f"/invoices/{invoice_id}/paypal-link", None)
    answers = run(env, [request, request])
    assert sorted(a.status_code for a in answers) == [200, 409], [a.text for a in answers]
    assert len(paypal.live()) == 1 and saved(env, invoice_id)[1] == paypal.live()[0]
    assert paypal.ops().count("send") == 1
    together(env, invoice_id, own_id, "issued")


# ---------------------------------------------------------------------------
# (i) 宛先が変わった下書き・(j) 番号の入れ替え・(k) 通信中の取引
# ---------------------------------------------------------------------------


def test_i_a_draft_for_an_old_address_is_recreated(env, paypal):
    invoice_id, _ = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "DRAFT", "old@example.com")
    send_link(env, invoice_id)
    assert paypal.ops() == ["status", "delete", "create", "send"]
    assert paypal.live() == ["INV2-NEW-1"] and paypal.invoices["INV2-NEW-1"]["email"] == EMAIL


def test_i_the_old_draft_that_cannot_be_deleted_stops_the_send(env, paypal):
    invoice_id, _ = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "DRAFT", "old@example.com")
    paypal.fail["delete"] = [{"status_code": 500}]
    assert send_link(env, invoice_id, 502)["detail"] == "paypal_cancel_failed"
    assert paypal.ops() == ["status", "delete"] and saved(env, invoice_id)[1] == "INV2-OLD"


def test_j_replacing_the_number_clears_the_old_link(env, paypal):
    invoice_id, _ = paypal_invoice(env, number="INV2-OLD", url="https://pay.example/old")
    paypal.add("INV2-OLD", "CANCELLED")
    paypal.fail["send"] = [{"status_code": 500, "message": "架空の失敗"}]
    send_link(env, invoice_id, 502)
    assert saved(env, invoice_id)[1:] == ("INV2-NEW-1", None)


def test_k_no_transaction_is_open_while_talking_to_paypal(env, paypal):
    invoice_id, _ = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "DRAFT", "old@example.com")
    send_link(env, invoice_id)
    void_invoice(env, invoice_id)
    assert paypal.ops() == ["status", "delete", "create", "send", "status", "cancel"]
    assert paypal.open_transactions == [0] * 6


def test_k_no_transaction_is_open_in_the_other_entrances(env, paypal, webhook):
    invoice_id, _ = paypal_invoice(env, number="INV2-A")
    paypal.add("INV2-A", "SENT")
    api(env, "POST", f"/invoices/{invoice_id}/paypal-confirm", status=409)
    notify_paid(env, invoice_id, "INV2-A")
    pay_return(env, invoice_id, "INV2-A", status=409)
    api(env, "POST", f"/orders/{order_of(env, invoice_id)['id']}/cancel")
    assert paypal.ops() == ["status", "status", "capture", "status", "cancel"]
    assert paypal.open_transactions == [0] * 5


# ---------------------------------------------------------------------------
# (a) 表の全部のマス: 取り消し（請求書の取り消しと、注文のキャンセル）
# ---------------------------------------------------------------------------


def cancel_from(env, entrance: str, invoice_id: int, status: int = 200) -> dict:
    if entrance == "void":
        return void_invoice(env, invoice_id, status)
    return api(env, "POST", f"/orders/{order_of(env, invoice_id)['id']}/cancel", status=status)


@pytest.mark.parametrize("entrance", ["void", "order"])
@pytest.mark.parametrize("state", ["DRAFT", "SCHEDULED", "SENT", "UNPAID", "CANCELLED", "AUTO_CANCELLED",
                                   flow.MISSING, "PAID", *_UNUSUAL])
def test_a_cancel_in_every_state(env, paypal, state, entrance):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    if state != flow.MISSING:
        paypal.add("INV2-OLD", state)
    action = flow.decide_cancel(state)
    status = 409 if action in ("paid", "refuse") else 200
    answer = cancel_from(env, entrance, invoice_id, status)
    expected_ops = {"delete": ["status", "delete"], "cancel": ["status", "cancel"]}.get(action, ["status"])
    assert paypal.ops() == expected_ops
    if action == "paid":
        assert answer["detail"] == "paypal_already_paid"
        together(env, invoice_id, own_id, "paid")
    elif action == "refuse":
        assert answer["detail"] == "paypal_status_not_allowed"
        together(env, invoice_id, own_id, "issued")
        assert kinds(env) == ["paypal_status_unusual"]
    else:
        assert paypal.live() == []
        together(env, invoice_id, own_id, "voided")
        assert kinds(env) == []


@pytest.mark.parametrize("state", _UNUSUAL[:1])
def test_a_resend_of_an_unusual_state_tells_the_staff(env, paypal, state):
    invoice_id, _ = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", state)
    send_link(env, invoice_id, 409)
    assert kinds(env) == ["paypal_status_unusual"]


def test_a_a_refused_delete_reads_the_status_once_and_follows_the_table(env, paypal, monkeypatch):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "DRAFT")
    paypal.fail["delete"] = [{"status_code": 422}]

    def _delete(*args):
        answer = paypal.delete_invoice(*args)
        paypal.invoices["INV2-OLD"]["status"] = "SENT"  # 消す前に送られていた
        return answer

    monkeypatch.setattr(paypal_payments, "delete_invoice", _delete)
    void_invoice(env, invoice_id)
    assert paypal.ops() == ["status", "delete", "status", "cancel"]
    together(env, invoice_id, own_id, "voided")


def test_a_a_delete_that_says_gone_is_done(env, paypal):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "DRAFT")
    paypal.fail["delete"] = [{"status_code": 404}]
    void_invoice(env, invoice_id)
    assert paypal.ops() == ["status", "delete"]
    together(env, invoice_id, own_id, "voided")


# ---------------------------------------------------------------------------
# (f) 状態が読めない・消せない・取り下げられない時は変わらず、もう一度押すと通る
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("entrance", ["void", "order"])
@pytest.mark.parametrize("state,op,failures,code,notices", [
    ("SENT", "status", 1, "paypal_status_unreadable", []),
    ("DRAFT", "delete", 2, "paypal_cancel_failed", ["paypal_cancel_failed"]),
    ("SENT", "cancel", 2, "paypal_cancel_failed", ["paypal_cancel_failed"]),
])
def test_f_a_failure_changes_nothing_and_the_next_press_passes(
    env, paypal, entrance, state, op, failures, code, notices,
):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", state)
    paypal.fail[op] = [{"status_code": 500}] * failures
    assert cancel_from(env, entrance, invoice_id, 502)["detail"] == code
    together(env, invoice_id, own_id, "issued")
    assert kinds(env) == notices
    cancel_from(env, entrance, invoice_id)
    assert paypal.live() == []
    together(env, invoice_id, own_id, "voided")


def test_f_a_disconnected_paypal_refuses_only_paypal_invoices(env, paypal, monkeypatch):
    async def _none(db, tenant_id):
        return None

    monkeypatch.setattr(paypal_payments, "get_credentials", _none)
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    for entrance in ("void", "order"):
        assert cancel_from(env, entrance, invoice_id, 409)["detail"] == "paypal_not_connected_for_cancel"
    together(env, invoice_id, own_id, "issued")
    _sql(env, f"UPDATE {S}.invoices SET payment_method = 'bank' WHERE id = %s", (invoice_id,))
    void_invoice(env, invoice_id)
    assert paypal.calls == []
    together(env, invoice_id, own_id, "voided")


@pytest.mark.parametrize("entrance", ["void", "order"])
def test_f_a_number_changed_meanwhile_is_refused(env, paypal, entrance):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "SENT")
    paypal.hooks["status"] = lambda number: _sql(
        env, f"UPDATE {S}.invoices SET paypal_order_id = 'INV2-OTHER' WHERE id = %s", (invoice_id,))
    assert cancel_from(env, entrance, invoice_id, 409)["detail"] == "paypal_invoice_changed"
    together(env, invoice_id, own_id, "issued")


def test_f_order_cancel_without_the_void_permission_does_not_touch_paypal(env, paypal):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "SENT")
    order_id = order_of(env, invoice_id)["id"]
    api(env, "POST", f"/orders/{order_id}/cancel", status=403,
        perms=frozenset({"orders.view", "orders.update"}))
    assert paypal.calls == []
    together(env, invoice_id, own_id, "issued")


# ---------------------------------------------------------------------------
# (e) 取り消しと入金の通知を同時に送る
# ---------------------------------------------------------------------------


def test_e_cancel_and_the_paid_notice_at_once_stay_together(env, paypal, webhook, monkeypatch):
    own_id = manual_own(env, env.ids.p1, physical=100)
    held = 0
    for n in range(20):
        number = f"INV2-E{n}"
        doc = issued(env, [own_item(env, env.ids.p1, own_id, 2)])
        invoice_id = doc["id"]
        _sql(env, f"UPDATE {S}.invoices SET payment_method = 'paypal', paypal_order_id = %s WHERE id = %s",
             (number, invoice_id))
        paid_first = n % 2 == 0
        paypal.add(number, "PAID" if paid_first else "SENT")

        def _pays(*_args, _number=number, **_kwargs):
            # 通知が出る = お客様が払った（取り下げが先なら払えない）
            if paypal.invoices[_number]["status"] == "SENT":
                paypal.invoices[_number]["status"] = "PAID"
            return True

        monkeypatch.setattr(paypal_payments, "verify_webhook", _pays)
        answers = run(env, [
            ("POST", f"/invoices/{invoice_id}/void", {"reason": "架空の理由"}),
            ("POST", "/integrations/paypal/webhook", paid_event(invoice_id, number)),
        ])
        assert answers[0].status_code in (200, 400, 409) and answers[1].status_code == 200, [a.text for a in answers]
        status = saved(env, invoice_id)[0]
        assert status in ("paid", "voided"), (n, status)
        if paid_first:
            assert status == "paid", n
        if paypal.invoices[number]["status"] == "PAID" and status == "voided":
            raise AssertionError(f"{n}: PayPal で払われたのに取り消し済み")
        assert order_of(env, invoice_id)["status"] == ("sourcing" if status == "paid" else "cancelled"), n
        held += 2 if status == "paid" else 0
        assert stock(env, own_id) == (100, held), n


# ---------------------------------------------------------------------------
# (g) 取り消し済み・番号違いの入金の通知・(h) 戻りの画面
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("case", ["voided", "other_number"])
def test_g_a_paid_notice_that_does_not_fit_tells_the_staff_once(env, paypal, webhook, case):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "SENT")
    if case == "voided":
        void_invoice(env, invoice_id)
    status = "voided" if case == "voided" else "issued"
    for _ in range(3):
        notify_paid(env, invoice_id, "INV2-OLD" if case == "voided" else "INV2-SOMEWHERE")
    assert kinds(env) == ["paypal_paid_after_void"]
    number = _sql(env, f"SELECT invoice_number FROM {S}.invoices WHERE id = %s", (invoice_id,))[0][0]
    assert _sql(env, f"SELECT channel_name, actor_name, link_url FROM {S}.user_notices") == [(number, None, None)]
    together(env, invoice_id, own_id, status)


def test_g_an_invoice_voided_while_checking_tells_the_staff(env, paypal, webhook):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "CANCELLED")

    def _voided_meanwhile(number):
        paypal.hooks.pop("status")
        void_invoice(env, invoice_id)
        paypal.invoices[number]["status"] = "PAID"

    paypal.hooks["status"] = _voided_meanwhile
    notify_paid(env, invoice_id, "INV2-OLD")
    assert kinds(env) == ["paypal_paid_after_void"]
    together(env, invoice_id, own_id, "voided")


@pytest.mark.parametrize("when", ["before", "during"])
def test_h_return_does_not_capture_a_voided_invoice(env, paypal, webhook, monkeypatch, when):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "SENT")
    if when == "before":
        void_invoice(env, invoice_id)
    else:
        async def _creds(db, tenant_id):
            # 状態を1回読んだ後に、ほかの人が取り消す（別のスレッドで、本物の取り消しの受け口を呼ぶ）
            monkeypatch.setattr(paypal_payments, "get_credentials", webhook)
            await asyncio.to_thread(void_invoice, env, invoice_id)
            return await webhook(db, tenant_id)

        monkeypatch.setattr(paypal_payments, "get_credentials", _creds)
    pay_return(env, invoice_id, "INV2-OLD", status=400)
    assert "capture" not in paypal.ops()
    together(env, invoice_id, own_id, "voided")


# ---------------------------------------------------------------------------
# (n)〜(q) 取り消し・送付・入金が重なった時（カード B の仕上げ）
# ---------------------------------------------------------------------------


def _once(paypal, op: str, action) -> None:
    """op の呼び出しで1回だけ action を流す（中で呼ぶ受け口が同じ op を使っても繰り返さない）。"""
    def _hook(number):
        paypal.hooks.pop(op)
        action(number)

    paypal.hooks[op] = _hook


@pytest.mark.parametrize("state,op", [("DRAFT", "delete"), ("SENT", "cancel")])
def test_n_an_order_paid_while_cancelling_is_not_cancelled(env, paypal, state, op):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", state)
    order_id = order_of(env, invoice_id)["id"]
    paid = []
    _once(paypal, op, lambda number: paid.append(api(env, "POST", f"/invoices/{invoice_id}/pay")))
    answer = api(env, "POST", f"/orders/{order_id}/cancel", status=409)
    assert answer["detail"] == "order_status_changed" and len(paid) == 1
    together(env, invoice_id, own_id, "paid")


def test_o_money_received_on_return_for_a_voided_invoice_tells_the_staff_once(env, paypal, webhook):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "SENT")
    paypal.captures = True
    _once(paypal, "capture", lambda number: void_invoice(env, invoice_id))
    pay_return(env, invoice_id, "INV2-OLD", status=200)
    assert kinds(env) == ["paypal_paid_after_void"]
    together(env, invoice_id, own_id, "voided")
    pay_return(env, invoice_id, "INV2-OLD", status=400)
    assert kinds(env) == ["paypal_paid_after_void"]
    assert paypal.ops().count("capture") == 1


@pytest.mark.parametrize("entrance", ["resend", "void", "order"])
def test_p_a_paid_status_for_a_just_voided_invoice_tells_the_staff(env, paypal, entrance):
    invoice_id, own_id = paypal_invoice(env, number="INV2-OLD")
    paypal.add("INV2-OLD", "SENT")

    def _voided_then_paid(number):
        void_invoice(env, invoice_id)
        paypal.invoices[number]["status"] = "PAID"

    order_id = order_of(env, invoice_id)["id"]
    _once(paypal, "status", _voided_then_paid)
    if entrance == "resend":
        answer = send_link(env, invoice_id, 409)
    elif entrance == "void":
        answer = void_invoice(env, invoice_id, 409)
    else:
        answer = api(env, "POST", f"/orders/{order_id}/cancel", status=409)
    assert answer["detail"] == "paypal_invoice_changed"
    assert kinds(env) == ["paypal_paid_after_void"]
    together(env, invoice_id, own_id, "voided")


@pytest.mark.parametrize("changed", [True, False])
def test_q_a_duplicate_number_after_another_send_is_reported_as_changed(env, paypal, changed):
    invoice_id, own_id = paypal_invoice(env)
    paypal.fail["create"] = [{"status_code": 422, "message": "架空", "duplicate_number": True}]
    if changed:
        _once(paypal, "create_failed", lambda number: _sql(
            env, f"UPDATE {S}.invoices SET paypal_order_id = 'INV2-OTHER' WHERE id = %s", (invoice_id,)))
    code = "paypal_invoice_changed" if changed else "paypal_invoice_number_conflict"
    assert send_link(env, invoice_id, 409)["detail"] == code
    assert saved(env, invoice_id)[1] == ("INV2-OTHER" if changed else None)
    together(env, invoice_id, own_id, "issued")


# ---------------------------------------------------------------------------
# (l) 動作試験の請求書
# ---------------------------------------------------------------------------


def test_l_the_test_invoice_makes_one_order_that_can_be_confirmed(env, paypal):
    from app.auth.dependencies import require_tenant_admin
    from app.main import app

    async def _admin():
        return SimpleNamespace(id=999, tenant_id=TID)

    app.dependency_overrides[require_tenant_admin] = _admin
    try:
        answer = api(env, "POST", "/integrations/paypal/test-invoice", {}, perms=frozenset({"erp.view"}))
    finally:
        app.dependency_overrides.pop(require_tenant_admin, None)
    invoice_id = answer["invoice_id"]
    assert answer["approval_url"] == "https://pay.example/INV2-NEW-1" and paypal.open_transactions == [0, 0]
    assert saved(env, invoice_id)[1] == "INV2-NEW-1"
    assert _sql(env, f"SELECT exchange_rate_jpy, amount_jpy, total_amount FROM {S}.invoices WHERE id = %s",
                (invoice_id,))[0] == (1, 600, 600)
    assert _sql(env, f"SELECT COUNT(*) FROM {S}.orders") == [(1,)]
    api(env, "POST", f"/invoices/{invoice_id}/pay")
    order_id = order_of(env, invoice_id)["id"]
    assert api(env, "POST", f"/orders/{order_id}/purchase/confirm")["status"] == "awaiting_shipping"


def test_w_the_test_invoice_makes_the_company_and_the_lead_once(env, paypal):
    from app.auth.dependencies import require_tenant_admin
    from app.main import app

    async def _admin():
        return SimpleNamespace(id=999, tenant_id=TID)

    companies = f"SELECT id, lead_id, name FROM {S}.companies WHERE company_code = 'PAYPAL-TEST'"
    leads = f"SELECT id, customer_name, status FROM {S}.leads WHERE lead_code = 'PAYPAL-TEST'"
    assert _sql(env, companies) == [] and _sql(env, leads) == []
    app.dependency_overrides[require_tenant_admin] = _admin
    try:
        for _ in range(2):
            api(env, "POST", "/integrations/paypal/test-invoice", {}, perms=frozenset({"erp.view"}))
    finally:
        app.dependency_overrides.pop(require_tenant_admin, None)
    ((lead_id, customer_name, status),) = _sql(env, leads)
    assert (customer_name, status) == ("PayPal決済テスト", "out_of_scope")
    ((_, company_lead, name),) = _sql(env, companies)
    assert (company_lead, name) == (lead_id, "PayPal決済テスト")


# ---------------------------------------------------------------------------
# (m) 記録に、鍵・宛先メール・返事の本文が出ない
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("code", [201, 422, 500])
def test_m_nothing_secret_is_logged(caplog, monkeypatch, code):
    body = {"message": "BODY-MARKER", "details": [{"description": f"BODY-MARKER {EMAIL}"}]}
    response = httpx.Response(code, json=body)
    for name in ("post", "get", "request"):
        monkeypatch.setattr(paypal_payments.httpx, name, lambda *a, **k: response)
    monkeypatch.setattr(paypal_payments, "_get_token", lambda *a: "TOKEN-MARKER")
    caplog.set_level(logging.DEBUG)
    keys = ("sandbox", "CLIENT-MARKER", "SECRET-MARKER")
    paypal_payments.create_invoice_draft(*keys, invoice_number="IN-1", currency="JPY", amount=1,
                                         recipient_email=EMAIL, reference="1:1")
    paypal_payments.send_invoice(*keys, "INV2-1")
    paypal_payments.delete_invoice(*keys, "INV2-1")
    paypal_payments.cancel_sent_invoice(*keys, "INV2-1")
    paypal_payments.get_invoice_status(*keys, "INV2-1")
    for marker in ("BODY-MARKER", EMAIL, "TOKEN-MARKER", "CLIENT-MARKER", "SECRET-MARKER"):
        assert marker not in caplog.text, marker
