"""連携の画面「AI アカウント」の API（docs/handoff/ai-tenant-accounts/design.md §5-3・鍵は Gemini と OpenAI、ChatGPT はログイン）。

会社の番号は必ずログイン中の会社から取る（画面から受け取らない）。鍵の値は返さない・ログに書かない・監査ログに書かない。
鍵の欄は pydantic で受けない（FastAPI の既定の 422 は入力値を返すため、本文を自分で読んで決まった合図を返す）。
ChatGPT のログインのアドレスと短いコードは、頼んだ管理者への応答だけに出す（ログ・監査ログ・DB に書かない）。
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    get_user_system_keys,
    is_tenant_admin,
    require_feature,
    require_permission,
    require_tenant_admin,
    reset_tenant_context,
    tenant_table_ref,
)
from app.database import get_db
from app.middleware.rate_limit import _check_rate_limit
from app.models import User
from app.services import ai_credentials, codex_agent
from app.services.ai_assignment import get_ai_assignment
from app.services.audit import record_audit_log

router = APIRouter()

_NO_STORE = {"Cache-Control": "no-store"}
_AUDIT_TABLE = "tenant_ai_credentials"
# 鍵の登録・確かめは会社ごとに1分10回まで
_RATE_LIMIT = 10
_RATE_WINDOW_SECONDS = 60
# 鍵は512字まで。本文はこれを超えたら読まずに断る
_MAX_BODY_BYTES = 4096

_KEY_BODY_SCHEMA = {
    "requestBody": {
        "required": True,
        "content": {
            "application/json": {
                "schema": {
                    "type": "object",
                    "required": ["api_key"],
                    "properties": {"api_key": {"type": "string", "format": "password"}},
                }
            }
        },
    }
}


class AiTranslationNowOut(BaseModel):
    provider: str
    model: str


class AiKeyStatusOut(BaseModel):
    # own=自社の鍵を使う・shared=登録が無いので全社共通を使う・none=登録が無く、共通の鍵も無い（openai）
    source: Literal["own", "shared", "none"]
    hint: str | None
    verified_at: datetime | None
    updated_at: datetime | None


class AiChatgptStatusOut(BaseModel):
    # own=自社のログインを登録済み・own_unready=登録はあるが読めない（共通には替えない）・shared=全社共通を使う・
    # none=登録が無く共通も未ログイン・unknown=容器に聞けず確かめられない
    state: Literal["own", "own_unready", "shared", "none", "unknown"]
    # 自社のログインが全社共通と同じアカウント（印の値は返さない）
    same_as_shared: bool
    login_pending: bool


class AiAccountsOut(BaseModel):
    translation: AiTranslationNowOut
    gemini: AiKeyStatusOut
    openai: AiKeyStatusOut
    can_manage: bool
    # 月額の ChatGPT を使ってよい会社の GET /integrations/ai だけ。ほかは null
    chatgpt: AiChatgptStatusOut | None = None


class AiChatgptLoginStartOut(BaseModel):
    verification_url: str
    user_code: str
    expires_in_seconds: int


class AiChatgptLoginStatusOut(BaseModel):
    status: Literal["none", "pending", "completed", "failed", "expired"]


class AiChatgptLogoutOut(BaseModel):
    removed: bool


def _error(status_code: int, code: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code}, headers=dict(_NO_STORE))


def _require_provider(provider: str) -> None:
    if provider not in ai_credentials.PROVIDERS:
        raise _error(404, "not_found")


async def _limit(tenant_id: int) -> None:
    if await _check_rate_limit(f"ai-key:{tenant_id}", _RATE_LIMIT, _RATE_WINDOW_SECONDS):
        raise _error(429, "rate_limited")


async def _read_key(request: Request) -> str:
    """本文の api_key を読む。どんな不備でも同じ合図（入力値は返さない）。"""
    size = 0
    chunks: list[bytes] = []
    async for chunk in request.stream():
        size += len(chunk)
        if size > _MAX_BODY_BYTES:
            raise _error(422, "invalid_key_format")
        chunks.append(chunk)
    try:
        body = json.loads(b"".join(chunks).decode("utf-8"))
        raw = body["api_key"]
        if not isinstance(raw, str):
            raise ai_credentials.InvalidKeyFormat("invalid key format")
        return ai_credentials.normalize_key(raw)
    except (ValueError, KeyError, TypeError, RecursionError):
        raise _error(422, "invalid_key_format") from None


async def _status(db: AsyncSession, tenant_id: int, user_id: int) -> AiAccountsOut:
    assignment = await get_ai_assignment(db, "translation_inbound", tenant_id)
    statuses = await ai_credentials.list_status(db, tenant_id)
    return AiAccountsOut(
        translation=AiTranslationNowOut(provider=assignment.provider, model=assignment.model),
        gemini=_key_status(statuses.get(ai_credentials.PROVIDER_GEMINI), "shared"),
        openai=_key_status(statuses.get(ai_credentials.PROVIDER_OPENAI), "none"),
        can_manage=is_tenant_admin(await get_user_system_keys(db, user_id)),
    )


def _key_status(
    own: ai_credentials.AiCredentialStatus | None, without: Literal["shared", "none"]
) -> AiKeyStatusOut:
    if own is None:
        return AiKeyStatusOut(source=without, hint=None, verified_at=None, updated_at=None)
    return AiKeyStatusOut(source="own", hint=own.hint, verified_at=own.verified_at, updated_at=own.updated_at)


async def _verify_outside_transaction(db: AsyncSession, tenant_id: int, provider: str, key: str) -> None:
    """取引を閉じてから外へ確かめ、会社の文脈を張り直して返す。通らなければ例外。"""
    model = await ai_credentials.verify_model(db, tenant_id, provider)
    await db.commit()
    result = await ai_credentials.verify_key(provider, key, model)
    await reset_tenant_context(db, tenant_id)
    if result == ai_credentials.VERIFY_OK:
        return
    status_code = 503 if result == ai_credentials.VERIFY_UNREACHABLE else 422
    raise _error(status_code, result)


async def _audit(db: AsyncSession, tenant_id: int, user_id: int, action: str, provider: str) -> None:
    data = {"provider": provider}
    await record_audit_log(
        db=db,
        tenant_id=tenant_id,
        user_id=user_id,
        action=action,
        table_name=_AUDIT_TABLE,
        record_id=None,
        old_data=data if action == "delete" else None,
        new_data=None if action == "delete" else data,
    )


@router.get(
    "/integrations/ai",
    response_model=AiAccountsOut,
    dependencies=[Depends(require_permission("erp.view"))],
)
async def get_ai_accounts(
    response: Response,
    tenant_id: int = Depends(get_current_tenant),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiAccountsOut:
    response.headers.update(_NO_STORE)
    user_id = user.id
    out = await _status(db, tenant_id, user_id)
    if await _codex_enabled(db, tenant_id):
        out.chatgpt = await _chatgpt_state(db, tenant_id, user_id)
    return out


@router.put("/integrations/ai/keys/{provider}", response_model=AiAccountsOut, openapi_extra=_KEY_BODY_SCHEMA)
async def save_ai_key(
    provider: str,
    request: Request,
    response: Response,
    tenant_id: int = Depends(get_current_tenant),
    user: User = Depends(require_tenant_admin),
    db: AsyncSession = Depends(get_db),
) -> AiAccountsOut:
    """鍵を確かめてから保存する。確かめが通らなければ保存しない（前の鍵が残る）。"""
    response.headers.update(_NO_STORE)
    _require_provider(provider)
    key = await _read_key(request)
    user_id = user.id
    await _limit(tenant_id)
    await _verify_outside_transaction(db, tenant_id, provider, key)
    existed = provider in await ai_credentials.list_status(db, tenant_id)
    await ai_credentials.save_key(db, tenant_id, provider, key, user_id)
    await _audit(db, tenant_id, user_id, "update" if existed else "create", provider)
    await db.commit()
    await reset_tenant_context(db, tenant_id)
    return await _status(db, tenant_id, user_id)


@router.delete("/integrations/ai/keys/{provider}", response_model=AiAccountsOut)
async def delete_ai_key(
    provider: str,
    response: Response,
    tenant_id: int = Depends(get_current_tenant),
    user: User = Depends(require_tenant_admin),
    db: AsyncSession = Depends(get_db),
) -> AiAccountsOut:
    response.headers.update(_NO_STORE)
    _require_provider(provider)
    user_id = user.id
    try:
        deleted = await ai_credentials.delete_key(db, tenant_id, provider)
    except ai_credentials.AiCredentialInUse:
        await db.rollback()
        raise _error(409, "key_in_use") from None
    if deleted:
        await _audit(db, tenant_id, user_id, "delete", provider)
    await db.commit()
    await reset_tenant_context(db, tenant_id)
    return await _status(db, tenant_id, user_id)


@router.post("/integrations/ai/keys/{provider}/test", response_model=AiAccountsOut)
async def test_ai_key(
    provider: str,
    response: Response,
    tenant_id: int = Depends(get_current_tenant),
    user: User = Depends(require_tenant_admin),
    db: AsyncSession = Depends(get_db),
) -> AiAccountsOut:
    """保存してある鍵で、もう一度確かめる。"""
    response.headers.update(_NO_STORE)
    _require_provider(provider)
    user_id = user.id
    await _limit(tenant_id)
    try:
        key = await ai_credentials.get_tenant_api_key(db, tenant_id, provider)
    except ai_credentials.AiCredentialUnusable:
        raise _error(422, "key_rejected") from None
    if key is None:
        raise _error(404, "key_missing")
    await _verify_outside_transaction(db, tenant_id, provider, key)
    await ai_credentials.mark_verified(db, tenant_id, provider, key)
    await db.commit()
    await reset_tenant_context(db, tenant_id)
    return await _status(db, tenant_id, user_id)


# ---- 会社ごとの ChatGPT（月額）のログイン（design.md §5-2・§5-3・§6-1） ----------------

_CODEX_FEATURE = "codex_subscription"
_CHATGPT_AUDIT_TABLE = "tenant_ai_chatgpt"
# 完了の監査ログを会社ごとに1本ずつにする勧告ロックの1つ目の数
_COMPLETION_LOCK_CLASS = 1097
_STATE_TIMEOUT_SECONDS = 3.0
# 容器は開始の返事を20秒まで待つ（画面の api.post の25秒より短くする）
_START_TIMEOUT_SECONDS = 23.0
_CANCEL_TIMEOUT_SECONDS = 10.0
# 容器の解除は順番を90秒まで待つ（画面は110秒待つ）
_LOGOUT_TIMEOUT_SECONDS = 100.0
_LOGIN_STATUSES = frozenset({"none", "pending", "completed", "failed", "expired"})

_CHATGPT_DEPENDENCIES = [Depends(require_tenant_admin), Depends(require_feature(_CODEX_FEATURE))]


async def _codex_enabled(db: AsyncSession, tenant_id: int) -> bool:
    row = await db.execute(
        text(
            "SELECT 1 FROM public.tenant_features"
            " WHERE tenant_id = :tenant_id AND feature_key = :feature_key AND enabled = true"
        ),
        {"tenant_id": tenant_id, "feature_key": _CODEX_FEATURE},
    )
    return row.first() is not None


async def _container(
    method: str,
    path: str,
    *,
    timeout_seconds: float,
    json_body: dict | None = None,
    params: dict | None = None,
) -> tuple[int, dict]:
    """容器を呼ぶ。届かない・時間切れは 503 not_ready（解除の時間切れだけ呼び手が分ける）。"""
    try:
        return await codex_agent.call_accounts(
            method, path, timeout_seconds=timeout_seconds, json_body=json_body, params=params
        )
    except codex_agent.AgentCallError:
        raise _error(503, "not_ready") from None


async def _account_entry(tenant_id: int) -> tuple[dict | None, str]:
    """GET /accounts から自社の分と、共通の印だけを取り出す（ほかの会社の分は持ち出さない）。"""
    status_code, body = await _container("GET", "/accounts", timeout_seconds=_STATE_TIMEOUT_SECONDS)
    accounts = body.get("accounts")
    if status_code != 200 or not isinstance(accounts, list):
        raise _error(503, "not_ready")
    shared = body.get("shared")
    shared_mark = shared.get("account_mark") if isinstance(shared, dict) else ""
    entry = next((a for a in accounts if isinstance(a, dict) and a.get("tenant_id") == tenant_id), None)
    return entry, shared_mark if isinstance(shared_mark, str) else ""


async def _login_status(tenant_id: int) -> tuple[str, bool]:
    """(status, newly_completed)。容器の newly_completed は読むと消える。"""
    status_code, body = await _container(
        "GET", "/accounts/login/status", timeout_seconds=_STATE_TIMEOUT_SECONDS, params={"tenant_id": tenant_id}
    )
    value = body.get("status")
    if status_code != 200 or value not in _LOGIN_STATUSES:
        raise _error(503, "not_ready")
    return value, value == "completed" and body.get("newly_completed") is True


async def _audit_chatgpt(db: AsyncSession, tenant_id: int, user_id: int, action: str) -> None:
    """会社・人・AI の名前だけ。コード・アドレスは書かない。"""
    data = {"provider": "codex"}
    await record_audit_log(
        db=db,
        tenant_id=tenant_id,
        user_id=user_id,
        action=action,
        table_name=_CHATGPT_AUDIT_TABLE,
        record_id=None,
        old_data=data if action == "logout" else None,
        new_data=None if action == "logout" else data,
    )


async def _commit_audit(db: AsyncSession, tenant_id: int, user_id: int, action: str) -> None:
    await _audit_chatgpt(db, tenant_id, user_id, action)
    await db.commit()
    await reset_tenant_context(db, tenant_id)


async def _record_completion(db: AsyncSession, tenant_id: int, user_id: int) -> None:
    """ログイン完了の監査ログを1回だけ書く。人は、そのログインを始めた人。

    直近の「開始」「完了」が完了なら書かない（状態の読み取り・画面を開く・取り消しが重なっても1回）。
    """
    await db.execute(
        text("SELECT pg_advisory_xact_lock(CAST(:lock_class AS integer), CAST(:tenant_id AS integer))"),
        {"lock_class": _COMPLETION_LOCK_CLASS, "tenant_id": tenant_id},
    )
    table = tenant_table_ref(db, tenant_id, "audit_logs")
    last = (
        await db.execute(
            text(
                f"SELECT action, user_id FROM {table}"
                " WHERE tenant_id = :tenant_id AND table_name = :table_name"
                " AND action IN ('login_start', 'login_complete') ORDER BY id DESC LIMIT 1"
            ),
            {"tenant_id": tenant_id, "table_name": _CHATGPT_AUDIT_TABLE},
        )
    ).first()
    if last is None or last[0] != "login_complete":
        await _audit_chatgpt(db, tenant_id, last[1] if last is not None else user_id, "login_complete")
    await db.commit()
    await reset_tenant_context(db, tenant_id)


async def _chatgpt_state(db: AsyncSession, tenant_id: int, user_id: int) -> AiChatgptStatusOut:
    """連携の画面の月額のカードの状態。読まれていないログインの完了はここでも監査ログに補う。"""
    await db.commit()  # 容器を待つ間は取引を開かない
    health, accounts, login = await asyncio.gather(
        _container("GET", "/health", timeout_seconds=_STATE_TIMEOUT_SECONDS),
        _account_entry(tenant_id),
        _login_status(tenant_id),
        return_exceptions=True,
    )
    await reset_tenant_context(db, tenant_id)
    for result in (health, accounts, login):
        if isinstance(result, BaseException) and not isinstance(result, HTTPException):
            raise result
    pending = False
    if not isinstance(login, BaseException):
        status, newly = login
        pending = status == "pending"
        if newly:
            await _record_completion(db, tenant_id, user_id)
    unknown = AiChatgptStatusOut(state="unknown", same_as_shared=False, login_pending=pending)
    if isinstance(accounts, BaseException):
        return unknown
    entry, shared_mark = accounts
    if entry is not None:
        mark = entry.get("account_mark")
        return AiChatgptStatusOut(
            state="own" if entry.get("ready") is True else "own_unready",
            same_as_shared=bool(mark) and mark == shared_mark,
            login_pending=pending,
        )
    if isinstance(health, BaseException) or health[0] != 200:
        return unknown
    return AiChatgptStatusOut(
        state="shared" if health[1].get("ready") is True else "none", same_as_shared=False, login_pending=pending
    )


@router.post(
    "/integrations/ai/chatgpt/login",
    response_model=AiChatgptLoginStartOut,
    dependencies=_CHATGPT_DEPENDENCIES,
)
async def start_chatgpt_login(
    response: Response,
    tenant_id: int = Depends(get_current_tenant),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiChatgptLoginStartOut:
    response.headers.update(_NO_STORE)
    user_id = user.id
    await _limit(tenant_id)
    await db.commit()
    status_code, body = await _container(
        "POST", "/accounts/login/start", timeout_seconds=_START_TIMEOUT_SECONDS, json_body={"tenant_id": tenant_id}
    )
    await reset_tenant_context(db, tenant_id)
    if status_code == 409:
        raise _error(409, "login_in_progress")
    if status_code == 502:
        raise _error(502, "login_failed")
    if status_code != 200:
        raise _error(503, "not_ready")
    url, code, expires = body.get("verification_url"), body.get("user_code"), body.get("expires_in_seconds")
    if not (isinstance(url, str) and url and isinstance(code, str) and code and isinstance(expires, int)):
        raise _error(502, "login_failed")
    await _commit_audit(db, tenant_id, user_id, "login_start")
    return AiChatgptLoginStartOut(verification_url=url, user_code=code, expires_in_seconds=expires)


@router.get(
    "/integrations/ai/chatgpt/login",
    response_model=AiChatgptLoginStatusOut,
    dependencies=_CHATGPT_DEPENDENCIES,
)
async def get_chatgpt_login(
    response: Response,
    tenant_id: int = Depends(get_current_tenant),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiChatgptLoginStatusOut:
    response.headers.update(_NO_STORE)
    user_id = user.id
    await db.commit()
    status, newly = await _login_status(tenant_id)
    await reset_tenant_context(db, tenant_id)
    if newly:
        await _record_completion(db, tenant_id, user_id)
    return AiChatgptLoginStatusOut(status=status)


@router.post(
    "/integrations/ai/chatgpt/login/cancel",
    response_model=AiChatgptLoginStatusOut,
    dependencies=_CHATGPT_DEPENDENCIES,
)
async def cancel_chatgpt_login(
    response: Response,
    tenant_id: int = Depends(get_current_tenant),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiChatgptLoginStatusOut:
    """取り消し。まだ読まれていない完了があれば、取り消さずに完了にする。

    容器の取り消しは完了の結果を消すので、取り消した後も GET /accounts を読み直し、
    登録が増えた・入れ替わった時は完了にする（入れ直しの途中の取り消しは、前の登録のままなので完了にしない）。
    """
    response.headers.update(_NO_STORE)
    user_id = user.id
    await db.commit()
    before, _ = await _account_entry(tenant_id)
    status, newly = await _login_status(tenant_id)
    completed = status == "completed"
    if not completed:
        status_code, _body = await _container(
            "POST", "/accounts/login/cancel", timeout_seconds=_CANCEL_TIMEOUT_SECONDS,
            json_body={"tenant_id": tenant_id},
        )
        if status_code != 200:
            raise _error(503, "not_ready")
        after, _ = await _account_entry(tenant_id)
        completed = newly = after is not None and after != before
    await reset_tenant_context(db, tenant_id)
    if newly:
        await _record_completion(db, tenant_id, user_id)
    return AiChatgptLoginStatusOut(status="completed" if completed else "none")


@router.delete(
    "/integrations/ai/chatgpt",
    response_model=AiChatgptLogoutOut,
    dependencies=_CHATGPT_DEPENDENCIES,
)
async def logout_chatgpt(
    response: Response,
    tenant_id: int = Depends(get_current_tenant),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiChatgptLogoutOut:
    """解除。容器が順番を取ってから会社のログインを消す（最大100秒待つ）。"""
    response.headers.update(_NO_STORE)
    user_id = user.id
    await db.commit()
    try:
        status_code, body = await codex_agent.call_accounts(
            "POST", "/accounts/logout", timeout_seconds=_LOGOUT_TIMEOUT_SECONDS, json_body={"tenant_id": tenant_id}
        )
    except codex_agent.AgentCallError as exc:
        if exc.reason == "timeout":
            raise _error(504, "timeout") from None
        raise _error(503, "not_ready") from None
    await reset_tenant_context(db, tenant_id)
    if status_code == 429:
        raise _error(429, "busy")
    removed = body.get("removed")
    if status_code != 200 or not isinstance(removed, bool):
        raise _error(503, "not_ready")
    if removed:
        await _commit_audit(db, tenant_id, user_id, "logout")
    return AiChatgptLogoutOut(removed=removed)
