"""ADR-1056 段2: チャット秘書の口 POST /api/v1/assistant/messages。

利用者の文を担当表の provider の容器（claude は secretary-agent・codex は secretary-codex。どちらも DB を持たない）に渡し、頼みの形（請求書／予定／聞き返し）に
書き換えた下書きを返す。ここでは何も作らない（請求書・予定を作るのは画面が今の口を本人のログインで呼ぶとき）。

順番（厳守）: ①守りを通す・担当表と承認済みの決まりを読む・頼みの大きさを測る・Meet を付けてよいかを読む ②db.commit() ③容器を呼ぶ・容器の答えをカルテと合わせ日時を検査する（新しい画面の道。ADR-1078）・使用の記録に1行 ④会社の文脈を張り直す ⑤名前探し ⑥返す。
DB の取引を開いたまま AI を待たない。ログは 1 回 1 行（text と答えの中身は書かない）。
ADR-1077 便2b: 決まり帳の口（/assistant/rules・design.md §5）もここに置き、秘書の口と同じ守り _SECRETARY_DEPENDENCIES を使う。
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_feature,
    require_permission,
    require_super_admin,
    reset_tenant_context,
)
from app.database import get_db
from app.models import User
from app.schemas.assistant import (
    AgentEnvelope,
    AgentUsage,
    AssistantMessageIn,
    AssistantMessageOut,
    Candidates,
    DraftItem,
    EventDraft,
    IntentEvent,
    InvoiceDraft,
    KarteIn,
    SpeechIn,
    UnknownDraft,
    VoiceIn,
    VoiceOut,
    parse_iso,
)
from app.schemas.secretary_rules import RuleFeedbackIn, RuleListOut, RuleOut, RuleStatus, RuleTextIn
from app.services import secretary_tts
from app.services.ai_assignment import get_ai_assignment
from app.services.calendar_service import can_add_meet
from app.services.codex_agent import (
    BILLED_TO_UNKNOWN,
    AgentCallError,
    account_of,
    agent_url,
    billed_to_for,
    post_to_agent,
)
from app.services.llm_budget import (
    BILLED_TO_PLATFORM,
    USAGE_SDKS_BY_PROVIDER,
    UsageCounts,
    record_usage_isolated,
)
from app.services.secretary_dates import afternoon_hours, apply_day, same_day
from app.services.secretary_karte import edit_changed, merge_edit, merge_karte, next_ask, same_time, settle_dates
from app.services.secretary_resolve import resolve_names
from app.services.secretary_rules import (
    RuleNotFound,
    RulesFull,
    RuleWrongStatus,
    SecretaryRule,
    add_approved_rule,
    add_candidate,
    approve_candidate,
    list_approved_rule_texts,
    list_rules,
    reject_candidate,
    remove_rule,
)
from app.services.secretary_voice import (
    DEFAULT_SECRETARY_VOICE,
    SECRETARY_VOICES,
    VoiceNotSaved,
    read_voice,
    save_voice,
)

logger = logging.getLogger(__name__)

router = APIRouter()

AGENT_TIMEOUT_SECONDS = 85.0
# 容器へ送る頼みの大きさの上限（バイト）。容器の上限 MAX_BODY 16,384（secretary-agent/server.mjs）より小さくする（design.md §3「大きさ」）
AGENT_BODY_MAX_BYTES = 15_000
_JST = ZoneInfo("Asia/Tokyo")

# 守りの Depends。テストは router 側のこの名前で上書きする（require_feature は呼ぶたびに別の関数を返すため）
_feature_secretary_chat = require_feature("secretary_chat")
_perm_customers_view = require_permission("customers.view")
_perm_invoices_create = require_permission("invoices.create")

# 秘書の口と決まり帳の口が同じ 4 つの守りを使う（ADR-1077 便2b・design.md §5。承認できる人の判定は require_super_admin だけ）
_SECRETARY_DEPENDENCIES = [
    Depends(_feature_secretary_chat),
    Depends(require_super_admin),
    Depends(_perm_customers_view),
    Depends(_perm_invoices_create),
]


def _sdk_for(provider: str) -> str | None:
    """使用の記録の sdk（正本は llm_budget.USAGE_SDKS_BY_PROVIDER）。1つに決まらなければ None。"""
    sdks = USAGE_SDKS_BY_PROVIDER.get(provider, frozenset())
    return next(iter(sdks)) if len(sdks) == 1 else None


# 使用の記録の error_code にそのまま使うログの code（design.md §4-2-1 の秘書の読み替え）。ほかは "other"。
_LEDGER_ERROR_CODES = frozenset({"auth_failed", "timeout", "unreadable", "tool_used", "not_ready", "busy"})


def _fail(status_code: int, code: str, log_code: str | None = None) -> HTTPException:
    exc = HTTPException(status_code=status_code, detail={"code": code})
    exc._log_code = log_code or code  # type: ignore[attr-defined]
    return exc


def _log(
    user_id: int,
    tenant_id: int,
    started: float,
    code: str,
    cost: float | None = None,
    error_events: int | None = None,
) -> None:
    # error_events は secretary-codex の error の合図の数（1回あたり1を超えた件数を段3で数える。design.md §5-1）
    logger.info(
        "assistant_message user_id=%s tenant_id=%s seconds=%.2f code=%s total_cost_usd=%s error_events=%s",
        user_id,
        tenant_id,
        time.monotonic() - started,
        code,
        cost if cost is not None else "-",
        error_events if error_events is not None else "-",
    )


def _ledger_error_code(log_code: str) -> str:
    return log_code if log_code in _LEDGER_ERROR_CODES else "other"


def _counts_from(usage: AgentUsage | None) -> UsageCounts:
    """容器の使用量を台帳の列へ（design.md §5-1。tool_use_prompt_tokens・total_tokens は足し算で埋めず None）。"""
    if usage is None:
        return UsageCounts()
    return UsageCounts(
        prompt_tokens=usage.input_tokens,
        cached_content_tokens=usage.cached_input_tokens,
        candidates_tokens=usage.output_tokens,
        thoughts_tokens=usage.reasoning_output_tokens,
    )


async def _record_ledger(
    tenant_id: int,
    model: str,
    sdk: str,
    outcome: str,
    error_code: str | None,
    counts: UsageCounts | None = None,
    billed_to: str = BILLED_TO_PLATFORM,
) -> None:
    """秘書の1回の頼みを使用の記録に1行（別の取引ですぐ commit。失敗は record_usage_isolated がログに出して飲み込む）。"""
    await record_usage_isolated(
        purpose="secretary_intent",
        model=model,
        sdk=sdk,
        counts=counts if counts is not None else UsageCounts(),
        outcome=outcome,
        error_code=error_code,
        tenant_id=tenant_id,
        billed_to=billed_to,
    )


def _now_jst() -> datetime:
    """今の日本時間（date-reading/design.md §3-3。AI に渡す今と日付の決まりの「今日」を同じにする。試験で差し替える）。"""
    return datetime.now(_JST)


def _agent_payload(
    text: str,
    model: str,
    rules: list[str],
    karte: KarteIn | None = None,
    now: datetime | None = None,
    tenant_id: int | None = None,
) -> bytes:
    """容器への頼みの本文（ADR-1077 便2b）。測ったバイト数と送るバイト数を同じにするため、ここで JSON にする。

    ADR-1078: カルテがあるときだけ日時の 3 欄と直前に聞いた欄を足す（題名・場所・メモは送らない。design.md §4-3「大きさ」）。
    カルテが無いときは今と 1 バイトも違わない。now を省くとその場の今を使う（送る形は同じ）。
    """
    now_text = (now or _now_jst()).isoformat(timespec="seconds")
    body: dict[str, object] = {"text": text, "now": now_text, "model": model, "rules": rules}
    if karte is not None:
        body["karte"] = {"start": karte.start, "end": karte.end, "is_all_day": karte.is_all_day}
        body["asked"] = karte.asked
    if tenant_id is not None:
        # ADR-1096: 担当が codex の時だけ。ログイン中の会社の番号（claude の頼みは今と 1 バイトも違わない）
        body["tenant_id"] = tenant_id
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


async def _read_meet_available(db: AsyncSession, tenant_id: int, user_id: int) -> bool:
    """ADR-1078: Meet を付けてよいか（判定は can_add_meet の 1 か所だけ）。読めなければ False（Meet を聞かないだけ）。

    入れ子の取引（戻り点）の中で読み、例外は async with の外で捕まえる。PostgreSQL で失敗した文が外の取引を
    中断のまま残し、その後の commit と会社の文脈の張り直しを壊さないため（design.md §4-3 ①''）。
    """
    try:
        async with db.begin_nested():
            return await can_add_meet(db, tenant_id, user_id)
    except Exception:  # noqa: BLE001
        return False


# 容器の失敗の理由 → (番号, 画面への code, ログの code)。cli_failed と tool_used は画面には agent_failed。
_AGENT_FAILURES: dict[str, tuple[int, str, str]] = {
    "timeout": (504, "timeout", "timeout"),
    "not_ready": (503, "not_ready", "not_ready"),
    "busy": (429, "busy", "busy"),
    "auth_failed": (503, "auth_failed", "auth_failed"),
    "cli_failed": (502, "agent_failed", "cli_failed"),
    # ADR-1058 段3: 道具を使った合図で答えを捨てた（K2②。台帳の error_code も tool_used）
    "tool_used": (502, "agent_failed", "tool_used"),
    "unreadable": (502, "unreadable", "unreadable"),
}


async def _call_agent(payload: bytes, url: str) -> dict:
    """容器を呼ぶ（payload は _agent_payload の値・url は agent_url の値）。失敗は (HTTPException, ログの code) に直す。"""
    try:
        return await post_to_agent(url, "/intent", payload, AGENT_TIMEOUT_SECONDS)
    except AgentCallError as exc:
        failure = _fail(*_AGENT_FAILURES[exc.reason])
        failure._account = exc.account  # type: ignore[attr-defined]
        raise failure from None


@router.post(
    "/assistant/messages",
    response_model=AssistantMessageOut,
    dependencies=_SECRETARY_DEPENDENCIES,
)
async def post_assistant_message(
    body: AssistantMessageIn,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> AssistantMessageOut:
    started = time.monotonic()
    user_id = current_user.id

    # ① 担当を読む（commit の前。後に読むと AI を待つ間 DB の取引が開いたままになる。design.md §5-3）
    # 読めない時は容器を呼ばず、台帳にも書かない（sdk と model が分からないため）。
    try:
        assignment = await get_ai_assignment(db, "secretary_intent", tenant_id)
    except Exception:  # noqa: BLE001
        _log(user_id, tenant_id, started, "not_ready", None)
        raise _fail(503, "not_ready") from None
    url = agent_url(assignment.provider)
    sdk = _sdk_for(assignment.provider)
    if url is None or sdk is None:
        _log(user_id, tenant_id, started, "not_ready", None)
        raise _fail(503, "not_ready")

    # ①' 承認済みの決まりを読み、頼みの大きさを測る（commit の前。ADR-1077 便2b・design.md §3「大きさ」）
    # 読めない・大きすぎる時は容器を呼ばず、台帳にも書かない（AI を呼んでいないため）。
    try:
        rules = await list_approved_rule_texts(db, tenant_id)
    except Exception:  # noqa: BLE001
        _log(user_id, tenant_id, started, "rules_unreadable", None)
        raise _fail(503, "not_ready", "rules_unreadable") from None
    # ADR-1078: karte の鍵がある頼み＝新しい画面の道（1 通目は null）。鍵が無い頼み（開いたままの古い画面）は今と同じ動き
    new_path = "karte" in body.model_fields_set
    karte = body.karte
    edit_mode = karte is not None and karte.edit
    now = _now_jst()
    # ADR-1096: ChatGPT の容器にだけ会社の番号を送る（番号はログイン中の会社。画面から受け取らない）
    account_tenant = tenant_id if assignment.provider == "codex" else None
    payload = _agent_payload(body.text, assignment.model, rules, karte, now=now, tenant_id=account_tenant)
    if len(payload) > AGENT_BODY_MAX_BYTES:
        _log(user_id, tenant_id, started, "rules_too_long", None)
        raise _fail(413, "rules_too_long")

    # ①'' Meet を付けてよいかを読む（新しい画面の道だけ・commit の前）
    meet_available = await _read_meet_available(db, tenant_id, user_id) if new_path else False

    # ② 取引を閉じる（AI を待つ間 DB を開いたままにしない）
    await db.commit()

    # ③ 容器を呼ぶ
    cost: float | None = None
    error_events: int | None = None
    # 番号を付けない頼みは共通しか使われないので platform。番号を付けたら答えの account で決める
    billed_to = BILLED_TO_PLATFORM if account_tenant is None else BILLED_TO_UNKNOWN
    try:
        raw = await _call_agent(payload, url)
        if account_tenant is not None:
            account = account_of(raw)
            billed_to = billed_to_for(account)
            if account is None:
                # どのアカウントで動いたか分からない答えは使わない
                raise _fail(503, "not_ready")
        try:
            envelope = AgentEnvelope.model_validate(raw)
        except ValidationError:
            raise _fail(502, "unreadable")
        cost = envelope.total_cost_usd
        error_events = envelope.error_events
        intent = envelope.intent
        if intent.kind == "event" and intent.event is not None:
            # 便W3: 午前・午後を言わない 1〜6時は午後（カルテと合わせる前の AI の答えにだけ当てる）
            intent = intent.model_copy(update={"event": afternoon_hours(intent.event, body.text, karte)})

        # 予定の日時の検査（AI が unknown で聞き返すべきところを予定で返した場合もここで止まる）
        # ADR-1078: 新しい画面の道ではカルテと合わせてから検査する。最終の kind と ev で後の分かれ道を分ける
        final_kind = intent.kind
        final_ev: IntentEvent | None = intent.event
        event_start = event_end = None
        edited = False
        edit_dropped = False
        meet_refused = False
        if new_path:
            if edit_mode:
                # 便W: 直す頼み。AI が値を返した欄だけ替え、ほかはカルテのまま（請求書・unknown もカルテのまま）
                assert karte is not None
                ai_ev = intent.event if intent.kind == "event" else None
                if not meet_available and ai_ev is not None and ai_ev.add_meet is not None:
                    meet_refused = ai_ev.add_meet is True
                    ai_ev = ai_ev.model_copy(update={"add_meet": None})
                if ai_ev is not None and ai_ev.start is not None and (
                    karte.start is None
                    or (not same_time(ai_ev.start, karte.start) and not same_day(ai_ev.start, karte.start))
                ):
                    ai_ev = apply_day(ai_ev, body.text, now.date(), None)
                final_ev, edited = merge_edit(ai_ev, karte)
                final_kind = "event"
            elif karte is not None and intent.kind == "unknown":
                # ④' カルテの途中の unknown は予定のまま続け、同じ欄をもう一度聞く
                final_kind = "event"
                final_ev = merge_karte(None, karte)
            elif karte is not None and intent.kind == "event":
                assert intent.event is not None
                final_ev = merge_karte(intent.event, karte)
            if final_kind == "event":
                assert final_ev is not None
                if intent.kind == "event" and not edit_mode:
                    # date-reading: 今の文の日付の言い方を決まりの表で日付にする（AI の数えた日付の揺れを止める）
                    final_ev = apply_day(final_ev, body.text, now.date(), karte)
                try:
                    final_ev = settle_dates(final_ev)
                except (ValueError, TypeError):
                    raise _fail(502, "unreadable")
                if edit_mode:
                    assert karte is not None
                    base_ev, _ = merge_edit(None, karte)
                    if (base_ev.start is not None and final_ev.start is None) or (
                        base_ev.end is not None and final_ev.end is None
                    ):
                        # 直した結果が日時を失ったら、前の下書き（カルテ）のまま・変わった＝偽
                        edit_dropped = edited
                        final_ev, edited = base_ev, False
                    elif edited and not edit_changed(final_ev, base_ev):
                        edit_dropped = True
                        edited = False
        elif intent.kind == "event":
            ev = intent.event
            assert ev is not None
            # 古い画面の道: 題名か始まりが null なら今の形の検査と同じ 502（parse_iso に None を渡すと 500 になるため）
            if ev.title is None or ev.start is None:
                raise _fail(502, "unreadable")
            try:
                event_start = parse_iso(ev.start)
                event_end = parse_iso(ev.end) if ev.end is not None else event_start + timedelta(hours=1)
                if event_end < event_start:
                    raise ValueError("end before start")
            except (ValueError, TypeError):
                raise _fail(502, "unreadable")
    except HTTPException as exc:
        log_code = getattr(exc, "_log_code", "unreadable")
        _log(user_id, tenant_id, started, log_code, cost, error_events)
        if account_tenant is not None and hasattr(exc, "_account"):
            billed_to = billed_to_for(exc._account)  # type: ignore[attr-defined]
        await _record_ledger(
            tenant_id, assignment.model, sdk, "failed", _ledger_error_code(log_code), billed_to=billed_to
        )
        raise

    # AI の呼び出しが成功した（容器が 200・形と日時の検査を通った）。この後の失敗でも ok のまま（design.md §4-2-3）
    await _record_ledger(
        tenant_id, assignment.model, sdk, "ok", None, _counts_from(envelope.usage), billed_to=billed_to
    )

    # ④ 会社の文脈を張り直す
    await reset_tenant_context(db, tenant_id)

    # ⑤ 名前探し ⑥ 返す
    if final_kind == "invoice":
        inv = intent.invoice
        assert inv is not None
        candidates = await resolve_names(db, tenant_id, inv.company_name, inv.contact_name)
        draft: InvoiceDraft | EventDraft | UnknownDraft = InvoiceDraft(
            company_name=inv.company_name,
            contact_name=inv.contact_name,
            items=[
                DraftItem(product_name=i.product_name, quantity=i.quantity, unit_price=i.unit_price)
                for i in inv.items
            ],
            due_date=inv.due_date,
            notes=inv.notes,
            currency="JPY",
        )
    elif final_kind == "event" and new_path:
        ev = final_ev
        assert ev is not None
        candidates = {"companies": [], "contacts": []}
        asked = karte.asked if karte is not None else None
        asked_count = karte.asked_count if karte is not None else 0
        if edit_mode:
            ask, ask_count = None, 0
        else:
            ask, ask_count = next_ask(ev, meet_available, asked, asked_count)
        draft = EventDraft(
            title=ev.title,
            start=ev.start,
            end=ev.end,
            is_all_day=ev.is_all_day,
            location=ev.location,
            description=ev.description,
            calendar_type="personal",
            is_meeting=ev.is_meeting,
            add_meet=ev.add_meet if meet_available else None,
            meet_available=meet_available,
            ask=ask,
            ask_count=ask_count,
            edited=edited if edit_mode else None,
            meet_refused=meet_refused if edit_mode else None,
            edit_dropped=edit_dropped if edit_mode else None,
        )
    elif intent.kind == "event":
        ev = intent.event
        assert ev is not None and event_start is not None and event_end is not None
        candidates = {"companies": [], "contacts": []}
        draft = EventDraft(
            title=ev.title,
            start=ev.start,
            end=ev.end if ev.end is not None else event_end.isoformat(),
            is_all_day=ev.is_all_day,
            location=ev.location,
            description=ev.description,
            calendar_type="personal",
        )
    else:
        assert intent.reply is not None
        candidates = {"companies": [], "contacts": []}
        draft = UnknownDraft(reply=intent.reply)

    _log(user_id, tenant_id, started, "ok", cost, error_events)
    return AssistantMessageOut(
        kind=final_kind,
        draft=draft,
        candidates=Candidates(**candidates),
    )


# ---- ADR-1077 便2b: 決まり帳の口（design.md §5）----------------------------------------
# 守りは秘書の口と同じ _SECRETARY_DEPENDENCIES。承認できる人の判定は require_super_admin だけ（R6）。
# 書く口は commit の後に会社の文脈を張り直す（ADR-072）。


def _rule_out(rule: SecretaryRule) -> RuleOut:
    return RuleOut.model_validate(rule, from_attributes=True)


@router.get("/assistant/rules", response_model=RuleListOut, dependencies=_SECRETARY_DEPENDENCIES)
async def get_assistant_rules(
    status: RuleStatus,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
) -> RuleListOut:
    rules = await list_rules(db, tenant_id, status)
    return RuleListOut(rules=[_rule_out(r) for r in rules])


@router.post(
    "/assistant/rules",
    response_model=RuleOut,
    status_code=201,
    dependencies=_SECRETARY_DEPENDENCIES,
)
async def post_assistant_rule(
    body: RuleTextIn,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> RuleOut:
    user_id = current_user.id
    try:
        rule = await add_approved_rule(db, tenant_id, user_id, body.rule_text)
    except RulesFull:
        raise _fail(409, "rules_full") from None
    await db.commit()
    await reset_tenant_context(db, tenant_id)
    return _rule_out(rule)


@router.post(
    "/assistant/rules/feedback",
    response_model=RuleOut,
    status_code=201,
    dependencies=_SECRETARY_DEPENDENCIES,
)
async def post_assistant_rule_feedback(
    body: RuleFeedbackIn,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> RuleOut:
    user_id = current_user.id
    rule = await add_candidate(
        db, tenant_id, user_id, body.rule_text, body.source_text, body.source_kind, body.source_reply
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)
    return _rule_out(rule)


@router.post(
    "/assistant/rules/{rule_id}/approve",
    response_model=RuleOut,
    dependencies=_SECRETARY_DEPENDENCIES,
)
async def approve_assistant_rule(
    rule_id: int,
    body: RuleTextIn,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> RuleOut:
    user_id = current_user.id
    try:
        rule = await approve_candidate(db, tenant_id, rule_id, user_id, body.rule_text)
    except RuleNotFound:
        raise _fail(404, "rule_not_found") from None
    except RuleWrongStatus:
        raise _fail(409, "wrong_status") from None
    except RulesFull:
        raise _fail(409, "rules_full") from None
    await db.commit()
    await reset_tenant_context(db, tenant_id)
    return _rule_out(rule)


@router.post(
    "/assistant/rules/{rule_id}/reject",
    response_model=RuleOut,
    dependencies=_SECRETARY_DEPENDENCIES,
)
async def reject_assistant_rule(
    rule_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> RuleOut:
    user_id = current_user.id
    try:
        rule = await reject_candidate(db, tenant_id, rule_id, user_id)
    except RuleNotFound:
        raise _fail(404, "rule_not_found") from None
    except RuleWrongStatus:
        raise _fail(409, "wrong_status") from None
    await db.commit()
    await reset_tenant_context(db, tenant_id)
    return _rule_out(rule)


@router.post(
    "/assistant/rules/{rule_id}/remove",
    response_model=RuleOut,
    dependencies=_SECRETARY_DEPENDENCIES,
)
async def remove_assistant_rule(
    rule_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> RuleOut:
    user_id = current_user.id
    try:
        rule = await remove_rule(db, tenant_id, rule_id, user_id)
    except RuleNotFound:
        raise _fail(404, "rule_not_found") from None
    except RuleWrongStatus:
        raise _fail(409, "wrong_status") from None
    await db.commit()
    await reset_tenant_context(db, tenant_id)
    return _rule_out(rule)


# ---------------------------------------------------------------------------
# ADR-1080 便1: 秘書の声（保存）と読み上げの口。守りは秘書の口と同じ _SECRETARY_DEPENDENCIES。
# ---------------------------------------------------------------------------


def _voice_out(selected: str) -> VoiceOut:
    return VoiceOut(voices=list(SECRETARY_VOICES), default=DEFAULT_SECRETARY_VOICE, selected=selected)


@router.get("/assistant/voice", response_model=VoiceOut, dependencies=_SECRETARY_DEPENDENCIES)
async def get_assistant_voice(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> VoiceOut:
    return _voice_out(await read_voice(db, current_user.id))


@router.put("/assistant/voice", response_model=VoiceOut, dependencies=_SECRETARY_DEPENDENCIES)
async def put_assistant_voice(
    body: VoiceIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> VoiceOut:
    if body.voice not in SECRETARY_VOICES:
        raise _fail(422, "voice_invalid")
    user_id = current_user.id
    tenant_id = current_user.tenant_id
    try:
        await save_voice(db, user_id=user_id, tenant_id=tenant_id, voice=body.voice)
    except VoiceNotSaved:
        logger.error("assistant_voice_save user_id=%s tenant_id=%s kind=not_saved", user_id, tenant_id)
        raise _fail(500, "voice_not_saved") from None
    # commit の後に db を使わない。返す値は書いた値から作る
    return _voice_out(body.voice)


@router.post(
    "/assistant/speech",
    dependencies=_SECRETARY_DEPENDENCIES,
    response_class=Response,
    responses={200: {"content": {"audio/mpeg": {"schema": {"type": "string", "format": "binary"}}}}},
)
async def post_assistant_speech(
    body: SpeechIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    user_id = current_user.id
    tenant_id = current_user.tenant_id
    voice = await read_voice(db, user_id)
    try:
        try:
            month_total = await secretary_tts.read_month_total(db)
        finally:
            # Google を待つ前に読み取りの取引を閉じる。以後この db は使わない
            await db.rollback()
        secretary_tts.check_monthly_cap(month_total, len(body.text))
        audio = await secretary_tts.synthesize(
            text_in=body.text, voice=voice, user_id=user_id, tenant_id=tenant_id
        )
    except secretary_tts.TtsError as exc:
        raise _fail(exc.status_code, exc.code) from None
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
