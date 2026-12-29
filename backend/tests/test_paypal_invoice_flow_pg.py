# ruff: noqa: F811
"""PayPal の請求の送付と取り消しの順番の PostgreSQL 試験（便2-API の B・カード §3）。値はすべて架空。

土台は test_order_flow_pg と同じ使い捨て DB。PayPal は、請求の状態を覚えて呼ばれた順番を記録する偽物に
置き換える（本物へは通信しない）。
"""
from __future__ import annotations

import os
import threading

import pytest

from app.services import paypal_invoice_flow as flow
from app.services import paypal_payments
from tests.test_item_candidates_pg import _sql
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
        return {"ok": True, "status_code": 204, "message": "OK"}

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
                 "get_invoice_status"):
        monkeypatch.setattr(paypal_payments, name, getattr(fake, name))
    _sql(env, f"UPDATE {S}.contacts SET primary_email = %s WHERE id = %s", (EMAIL, env.contact))
    return fake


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
