"""連携の画面「AI アカウント」の API（docs/handoff/ai-tenant-accounts/design.md §5-3・鍵は Gemini と OpenAI）。

会社の番号は必ずログイン中の会社から取る（画面から受け取らない）。鍵の値は返さない・ログに書かない・監査ログに書かない。
鍵の欄は pydantic で受けない（FastAPI の既定の 422 は入力値を返すため、本文を自分で読んで決まった合図を返す）。
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    get_user_system_keys,
    is_tenant_admin,
    require_permission,
    require_tenant_admin,
    reset_tenant_context,
)
from app.database import get_db
from app.middleware.rate_limit import _check_rate_limit
from app.models import User
from app.services import ai_credentials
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


class AiAccountsOut(BaseModel):
    translation: AiTranslationNowOut
    gemini: AiKeyStatusOut
    openai: AiKeyStatusOut
    can_manage: bool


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
    return await _status(db, tenant_id, user.id)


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
