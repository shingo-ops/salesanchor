"""PayPal の請求の送付と取り消しの順番（invoice-order-link 便2-API の B・設計 D42・D55）。

受け口はここだけを通して PayPal の請求を作る・送る・消す・取り下げる。

- この部品は commit する。PayPal と話す前に必ず取引を終える（通信の間は取引も鍵も持たない）。
  呼ぶ側は、commit してよい状態で呼ぶ。戻った時は会社の指定を付け直し済み（ADR-072）。
- 断る時は order_flow.OrderFlowError を投げる（受け口が as_http() で返す）。知らせは投げる前に commit する。
- 記録には、請求書の番号（id）と HTTP の番号だけを書く（鍵・宛先・返事の本文は書かない）。
"""
from __future__ import annotations

from typing import Any

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import reset_tenant_context, tenant_table_ref
from app.cache import invalidate_dashboard_cache
from app.realtime.publisher import publish_change
from app.realtime.topics import SCOPE_TENANT, TOPIC_OWN_INVENTORY
from app.services import order_flow, paypal_payments, user_notices
from app.services.audit import record_audit_log
from app.services.payment_dates import paypal_paid_at

# PayPal にその番号の請求が無い（404）
MISSING = "NOT_FOUND"

_DRAFT_STATES = ("DRAFT", "SCHEDULED")
_OPEN_STATES = ("SENT", "UNPAID")
_GONE_STATES = ("CANCELLED", "AUTO_CANCELLED", MISSING)


def decide_cancel(status: str) -> str:
    """取り消しの時にすること: delete / cancel / done / paid / refuse。"""
    if status in _DRAFT_STATES:
        return "delete"
    if status in _OPEN_STATES:
        return "cancel"
    if status in _GONE_STATES:
        return "done"
    if status == "PAID":
        return "paid"
    return "refuse"


def decide_resend(status: str) -> str:
    """送り直しの時にすること: send / keep / recreate / paid / refuse。"""
    if status in _DRAFT_STATES:
        return "send"
    if status in _OPEN_STATES:
        return "keep"
    if status in _GONE_STATES:
        return "recreate"
    if status == "PAID":
        return "paid"
    return "refuse"


async def _call(db: AsyncSession, tenant_id: int, creds: dict, fn, *args, **kwargs) -> dict:
    """取引を終えてから PayPal を呼び、会社の指定を付け直して返す。"""
    await db.commit()
    result = await run_in_threadpool(
        fn, creds["environment"], creds["client_id"], creds["client_secret"], *args, **kwargs
    )
    await reset_tenant_context(db, tenant_id)
    return result


async def fetch_status(db: AsyncSession, tenant_id: int, creds: dict, pp_id: str) -> dict:
    """PayPal の請求の状態の返事（取引を終えてから読む）。"""
    return await _call(db, tenant_id, creds, paypal_payments.get_invoice_status, pp_id)


async def _commit(db: AsyncSession, tenant_id: int) -> None:
    await db.commit()
    await reset_tenant_context(db, tenant_id)


async def _read_state(db: AsyncSession, tenant_id: int, creds: dict, pp_id: str) -> tuple[str | None, dict]:
    """(状態, 返事)。読めなければ状態は None。"""
    result = await fetch_status(db, tenant_id, creds, pp_id)
    if result.get("ok") and result.get("status"):
        return str(result["status"]), result
    if result.get("status_code") == 404:
        return MISSING, result
    return None, result


async def notify(
    db: AsyncSession, tenant_id: int, kind: str, invoice_id: int, *, once: bool = False,
) -> None:
    """担当者へ知らせて commit する。once=True は、同じ種類で同じ請求書番号の行があれば足さない。"""
    await _commit(db, tenant_id)
    # 同じ通知が同時に来ても1つにするため、請求書の行の鍵を取ってから確かめる
    number = (await db.execute(
        text("SELECT invoice_number FROM invoices WHERE id = :id" + (" FOR UPDATE" if once else "")),
        {"id": invoice_id},
    )).scalar_one_or_none()
    if number is None:
        await _commit(db, tenant_id)
        return
    if once:
        notices = tenant_table_ref(db, tenant_id, "user_notices")
        found = (await db.execute(
            text(f"SELECT 1 FROM {notices} WHERE kind = :kind AND channel_name = :number LIMIT 1"),
            {"kind": kind, "number": number},
        )).first()
        if found is not None:
            await _commit(db, tenant_id)
            return
    user_ids = await user_notices.resolve_fallback_recipients(db, tenant_id)
    await user_notices.insert_notices(
        db, tenant_id, user_ids, kind=kind, actor_name=None, channel_name=number, link_url=None,
    )
    await _commit(db, tenant_id)
    await user_notices.signal_notices_changed(user_ids)


async def _settle_paid(
    db: AsyncSession, tenant_id: int, invoice_id: int, result: dict, *, actor_user_id: int, audit,
) -> None:
    """PayPal で支払い済みと分かった: 入金の道へ回し、今の操作は断る。"""
    paid = await order_flow.mark_invoice_paid(
        db, tenant_id, invoice_id, actor_user_id=actor_user_id, via="invoice_paypal_check", audit=audit,
        paid_at=paypal_paid_at(result.get("payment_date")),
        payment_fee=result.get("fee"), payment_method="paypal",
        payment_fee_currency=result.get("fee_currency"),
    )
    if paid:
        await audit(db=db, tenant_id=tenant_id, user_id=actor_user_id, action="paypal_confirm",
                    table_name="invoices", record_id=invoice_id,
                    new_data={"status": "paid", "payment_fee": result.get("fee")})
    await _commit(db, tenant_id)
    if paid:
        # 受け口は断って返るので、合図はここから送る
        await publish_change(TOPIC_OWN_INVENTORY, SCOPE_TENANT, tenant_id)
        await invalidate_dashboard_cache(tenant_id)
    else:
        status = (await db.execute(
            text("SELECT status FROM invoices WHERE id = :id"), {"id": invoice_id},
        )).scalar_one_or_none()
        if status == "voided":
            # 確認している間に取り消された。お金は PayPal にあるので担当者へ知らせる
            await notify(db, tenant_id, user_notices.KIND_PAYPAL_PAID_AFTER_VOID, invoice_id, once=True)
            raise order_flow.OrderFlowError("paypal_invoice_changed")
    raise order_flow.OrderFlowError("paypal_already_paid")


async def cancel_at_paypal(
    db: AsyncSession, tenant_id: int, invoice_id: int, creds: dict, pp_id: str,
) -> dict | None:
    """PayPal の請求を、状態に合わせて消すか取り下げる。

    済めば None。支払い済みなら状態の返事を返す（呼ぶ側が入金の道へ回す）。できなければ投げる。
    """
    state, result = await _read_state(db, tenant_id, creds, pp_id)
    if state is None:
        raise order_flow.OrderFlowError("paypal_status_unreadable", 502)
    for attempt in (0, 1):
        action = decide_cancel(state)
        if action == "done":
            return None
        if action == "paid":
            return result
        if action == "refuse":
            await notify(db, tenant_id, user_notices.KIND_PAYPAL_STATUS_UNUSUAL, invoice_id)
            raise order_flow.OrderFlowError("paypal_status_not_allowed")
        fn = paypal_payments.delete_invoice if action == "delete" else paypal_payments.cancel_sent_invoice
        done = await _call(db, tenant_id, creds, fn, pp_id)
        # 「もう無い」は済み
        if done.get("ok") or done.get("status_code") == 404:
            return None
        if attempt == 0:
            # 断られたら状態を1回だけ読み直して、表に戻る（取り下げ済み・消し済みはここで「済み」になる）
            state, result = await _read_state(db, tenant_id, creds, pp_id)
            if state is None:
                break
    await notify(db, tenant_id, user_notices.KIND_PAYPAL_CANCEL_FAILED, invoice_id)
    raise order_flow.OrderFlowError("paypal_cancel_failed", 502)


async def withdraw_before_void(
    db: AsyncSession, tenant_id: int, invoice_id: int, *, actor_user_id: int, audit=record_audit_log,
) -> str | None:
    """請求書を取り消す前に、PayPal の側を消すか取り下げる。読んだ PayPal の番号を返す。

    呼ぶ側は、この後に請求書の行の鍵を取り、番号が返した値と同じかを確かめてから取り消す。
    請求書が無い・取り消し済み・入金済みの時は PayPal に触らない（断るのは呼ぶ側）。
    """
    row = (await db.execute(
        text("SELECT status, paypal_order_id, payment_method FROM invoices WHERE id = :id"), {"id": invoice_id},
    )).mappings().first()
    if row is None:
        return None
    number = row["paypal_order_id"] or None
    if number is None or row["status"] in ("voided", "paid"):
        return number
    creds = await paypal_payments.get_credentials(db, tenant_id)
    if not creds:
        if row["payment_method"] == "paypal":
            raise order_flow.OrderFlowError("paypal_not_connected_for_cancel")
        return number
    paid = await cancel_at_paypal(db, tenant_id, invoice_id, creds, number)
    if paid is not None:
        await _settle_paid(db, tenant_id, invoice_id, paid, actor_user_id=actor_user_id, audit=audit)
    return number


# 番号とリンクの保存は、請求書が発行済み・期限切れで、番号が読んだ時のままの時だけ通す（D55）。
# IS NOT DISTINCT FROM は、空と空も同じと数える。
_SAVE_GUARD = (
    "WHERE id = :id AND status IN ('issued', 'overdue') "
    "AND paypal_order_id IS NOT DISTINCT FROM :expected RETURNING id"
)


async def _save_number(
    db: AsyncSession, tenant_id: int, invoice_id: int, *, new: str, expected: str | None,
) -> bool:
    """新しい番号を保存して commit する。古い支払いのリンクは空にする。"""
    saved = (await db.execute(
        text(
            "UPDATE invoices SET paypal_order_id = :new, paypal_approval_url = NULL, "
            "paypal_invoicer_view_url = NULL, updated_at = NOW() " + _SAVE_GUARD
        ),
        {"id": invoice_id, "new": new, "expected": expected},
    )).first() is not None
    await _commit(db, tenant_id)
    return saved


async def _save_link(
    db: AsyncSession, tenant_id: int, invoice_id: int, pp_id: str, url: str | None, invoicer_url: str | None,
) -> bool:
    saved = (await db.execute(
        text(
            "UPDATE invoices SET paypal_approval_url = :url, paypal_invoicer_view_url = :iv, "
            "payment_method = COALESCE(payment_method, 'paypal'), updated_at = NOW() " + _SAVE_GUARD
        ),
        {"id": invoice_id, "url": url, "iv": invoicer_url, "expected": pp_id},
    )).first() is not None
    await _commit(db, tenant_id)
    return saved


async def _delete_draft(db: AsyncSession, tenant_id: int, invoice_id: int, creds: dict, pp_id: str) -> bool:
    """使わなくなった下書きを消す。消せなければ担当者へ知らせて False。"""
    done = await _call(db, tenant_id, creds, paypal_payments.delete_invoice, pp_id)
    if done.get("ok") or done.get("status_code") == 404:
        return True
    await notify(db, tenant_id, user_notices.KIND_PAYPAL_CANCEL_FAILED, invoice_id)
    return False


async def _withdraw_sent_of_changed_invoice(
    db: AsyncSession, tenant_id: int, invoice_id: int, creds: dict, pp_id: str,
) -> None:
    """送った後に請求書が変わっていた: 取り消しと同じ部品で取り下げる。"""
    try:
        paid = await cancel_at_paypal(db, tenant_id, invoice_id, creds, pp_id)
    except order_flow.OrderFlowError as exc:
        # 特別な状態・取り下げの失敗は cancel_at_paypal が知らせ済み。読めなかった時だけここで知らせる
        if exc.code == "paypal_status_unreadable":
            await notify(db, tenant_id, user_notices.KIND_PAYPAL_CANCEL_FAILED, invoice_id)
        return
    if paid is None:
        return
    status = (await db.execute(
        text("SELECT status FROM invoices WHERE id = :id"), {"id": invoice_id},
    )).scalar_one_or_none()
    if status == "voided":
        await notify(db, tenant_id, user_notices.KIND_PAYPAL_PAID_AFTER_VOID, invoice_id, once=True)


async def send(
    db: AsyncSession, tenant_id: int, invoice_id: int, creds: dict, *,
    known_number: str | None, invoice_number: str, currency: str, amount: Any, recipient_email: str,
    actor_user_id: int, shipping_fee: int = 0, audit=record_audit_log,
) -> dict:
    """PayPal の請求を送る（設計 §2-3 の（2）〜（7））。

    known_number は呼ぶ側が請求書を読んだ時の PayPal の番号。
    戻り値: {"sent": True, "paypal_invoice_id", "recipient_view_url", "invoicer_view_url"}。
    もう送ってあって何も送らなかった時は {"sent": False}。
    """
    known_number = known_number or None
    pp_id: str | None = None
    if known_number is not None:
        state, result = await _read_state(db, tenant_id, creds, known_number)
        if state is None:
            raise order_flow.OrderFlowError("paypal_status_unreadable", 502)
        action = decide_resend(state)
        if action == "keep":
            # 送った直後に落ちてリンクが残っていなければ、PayPal のリンクを入れる
            if result.get("recipient_view_url"):
                await db.execute(
                    text(
                        "UPDATE invoices SET paypal_approval_url = :url, paypal_invoicer_view_url = :iv, "
                        "updated_at = NOW() WHERE id = :id AND status IN ('issued', 'overdue') "
                        "AND paypal_order_id = :expected AND paypal_approval_url IS NULL"
                    ),
                    {"id": invoice_id, "url": result["recipient_view_url"],
                     "iv": result.get("invoicer_view_url"), "expected": known_number},
                )
                await _commit(db, tenant_id)
            return {"sent": False}
        if action == "paid":
            await _settle_paid(db, tenant_id, invoice_id, result, actor_user_id=actor_user_id, audit=audit)
        if action == "refuse":
            await notify(db, tenant_id, user_notices.KIND_PAYPAL_STATUS_UNUSUAL, invoice_id)
            raise order_flow.OrderFlowError("paypal_status_not_allowed")
        if action == "send":
            old_email = str(result.get("recipient_email") or "").strip().lower()
            if state != "DRAFT" or old_email == recipient_email.strip().lower():
                pp_id = known_number
            elif not await _delete_draft(db, tenant_id, invoice_id, creds, known_number):
                raise order_flow.OrderFlowError("paypal_cancel_failed", 502)

    if pp_id is None:
        created = await _call(
            db, tenant_id, creds, paypal_payments.create_invoice_draft,
            invoice_number=invoice_number, currency=currency, amount=amount,
            recipient_email=recipient_email,
            reference=f"{tenant_id}:{invoice_id}",  # webhook ルーティング用（detail.reference）
            shipping_fee=shipping_fee,
        )
        if not created.get("ok"):
            if created.get("duplicate_number"):
                current = (await db.execute(
                    text("SELECT paypal_order_id FROM invoices WHERE id = :id"), {"id": invoice_id},
                )).scalar_one_or_none()
                if (current or None) != known_number:
                    # ほかの送付が先に番号を保存した
                    raise order_flow.OrderFlowError("paypal_invoice_changed")
                raise order_flow.OrderFlowError("paypal_invoice_number_conflict")
            raise order_flow.OrderFlowError(
                "paypal_create_failed", 502, detail=created.get("message", "PayPal 請求書の発行に失敗しました"),
            )
        pp_id = created["paypal_invoice_id"]
        if not await _save_number(db, tenant_id, invoice_id, new=pp_id, expected=known_number):
            await _delete_draft(db, tenant_id, invoice_id, creds, pp_id)
            raise order_flow.OrderFlowError("paypal_invoice_changed")

    sent = await _call(db, tenant_id, creds, paypal_payments.send_invoice, pp_id)
    if not sent.get("ok"):
        # 番号は残す。次に押した時は状態を読むところから始まる
        raise order_flow.OrderFlowError(
            "paypal_send_failed", 502, detail=sent.get("message", "PayPal 請求書の発行に失敗しました"),
        )
    url, invoicer_url = sent.get("recipient_view_url"), sent.get("invoicer_view_url")
    if not await _save_link(db, tenant_id, invoice_id, pp_id, url, invoicer_url):
        await _withdraw_sent_of_changed_invoice(db, tenant_id, invoice_id, creds, pp_id)
        raise order_flow.OrderFlowError("paypal_invoice_changed")
    return {"sent": True, "paypal_invoice_id": pp_id, "recipient_view_url": url, "invoicer_view_url": invoicer_url}
