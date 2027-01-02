"""ADR-1101: 翻訳の用語カードの会社の受け口（docs/specs/inbox/translation-glossary/design.md §2-2）。

  GET    /translation/terms                              一覧（messaging.view）
  GET    /translation/terms/master-options               つなぐ相手の候補（messaging.send）
  POST   /translation/terms                              案を出す（messaging.send）
  POST   /translation/terms/{card_id}/words              語を足す（messaging.send）
  DELETE /translation/terms/{card_id}/words/{word_id}    語を消す（messaging.send）
  POST   /translation/terms/{card_id}/approve|reject|remove|replace|propose|withdraw（translation.terms.manage）

この受け口は自社のカードだけを変える。書き込みは同じ取引で監査の記録に残す（語とメモの中身は入れない）。
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_permission,
    reset_tenant_context,
)
from app.database import get_db
from app.models import User
from app.schemas.translation_terms import (
    CardStatus,
    TermCardIn,
    TermCardListOut,
    TermCardOut,
    TermExpectedIn,
    TermMasterOptionListOut,
    TermWordIn,
)
from app.services import translation_term_cards as cards
from app.services.audit import record_audit_log

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/translation/terms", tags=["translation-terms"])

_VIEW = [Depends(require_permission("messaging.view"))]
_SEND = [Depends(require_permission("messaging.send"))]
_MANAGE = [Depends(require_permission("translation.terms.manage"))]

CardId = Path(ge=1, le=9223372036854775807)
WRITE_ERRORS = (cards.TermError, cards.TermInvalid, IntegrityError)


def to_http(exc: Exception) -> HTTPException:
    """用語の断りを HTTP の返事にする。DB の断りは、記録に制約の名前だけを残す（語や値は出さない）。"""
    if isinstance(exc, cards.TermError):
        return HTTPException(status_code=exc.status_code, detail=exc.code)
    if isinstance(exc, cards.TermInvalid):
        return HTTPException(status_code=422, detail=str(exc))
    logger.warning("[translation_terms] rejected by db: constraint=%s", cards.constraint_name(exc))
    return HTTPException(status_code=409, detail=cards.conflict_code(exc))


async def _write(db: AsyncSession, tenant_id: int, work: Callable[[], Awaitable[dict]]) -> dict:
    try:
        view = await work()
        await db.commit()
    except WRITE_ERRORS as exc:
        await db.rollback()
        await reset_tenant_context(db, tenant_id)
        raise to_http(exc) from None
    return view


async def _audit(
    db: AsyncSession,
    tenant_id: int,
    user_id: int,
    action: str,
    move: str,
    change: cards.Change,
    **extra: int,
) -> None:
    before = None
    if change.before_status is not None:
        before = {"status": change.before_status, "share_status": change.before_share_status}
    await record_audit_log(
        db=db,
        tenant_id=tenant_id,
        user_id=user_id,
        action=action,
        table_name="translation_term_cards",
        record_id=change.card_id,
        old_data=before,
        new_data={"move": move, "status": change.status, "share_status": change.share_status, **extra},
    )


@router.get("", response_model=TermCardListOut, dependencies=_VIEW)
async def list_terms(
    status: CardStatus | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000000),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
):
    items, total = await cards.list_cards(db, tenant_id, status=status, q=q, limit=limit, offset=offset)
    return {"items": items, "total": total}


@router.get("/master-options", response_model=TermMasterOptionListOut, dependencies=_SEND)
async def list_term_master_options(
    master_type: Literal["condition", "product"] = Query(alias="type"),
    q: str | None = Query(default=None, max_length=100),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
):
    return {"items": await cards.list_master_options(db, tenant_id, master_type=master_type, q=q)}


@router.post("", response_model=TermCardOut, status_code=201, dependencies=_SEND)
async def create_term(
    body: TermCardIn,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id

    async def work() -> dict:
        change = await cards.create_card(db, tenant_id, user_id, body)
        await _audit(db, tenant_id, user_id, "create", "propose_card", change)
        return await cards.get_card(db, tenant_id, change.card_id)

    return await _write(db, tenant_id, work)


@router.post("/{card_id}/words", response_model=TermCardOut, status_code=201, dependencies=_SEND)
async def add_term_word(
    body: TermWordIn,
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id

    async def work() -> dict:
        change = await cards.add_word(db, tenant_id, card_id, body)
        await _audit(db, tenant_id, user_id, "update", "add_word", change)
        return await cards.get_card(db, tenant_id, card_id)

    return await _write(db, tenant_id, work)


@router.delete("/{card_id}/words/{word_id}", response_model=TermCardOut, dependencies=_SEND)
async def delete_term_word(
    card_id: int = CardId,
    word_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id

    async def work() -> dict:
        change = await cards.delete_word(db, tenant_id, card_id, word_id)
        await _audit(db, tenant_id, user_id, "update", "delete_word", change, word_id=word_id)
        return await cards.get_card(db, tenant_id, card_id)

    return await _write(db, tenant_id, work)


@router.post("/{card_id}/approve", response_model=TermCardOut, dependencies=_MANAGE)
async def approve_term(
    body: TermExpectedIn,
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id

    async def work() -> dict:
        change = await cards.approve_card(db, tenant_id, card_id, user_id, body.expected_updated_at)
        await _audit(db, tenant_id, user_id, "update", "approve", change)
        return await cards.get_card(db, tenant_id, card_id)

    return await _write(db, tenant_id, work)


@router.post("/{card_id}/reject", response_model=TermCardOut, dependencies=_MANAGE)
async def reject_term(
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id

    async def work() -> dict:
        change = await cards.reject_card(db, tenant_id, card_id, user_id)
        await _audit(db, tenant_id, user_id, "update", "reject", change)
        return await cards.get_card(db, tenant_id, card_id)

    return await _write(db, tenant_id, work)


@router.post("/{card_id}/remove", response_model=TermCardOut, dependencies=_MANAGE)
async def remove_term(
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id

    async def work() -> dict:
        change = await cards.remove_card(db, tenant_id, card_id, user_id)
        await _audit(db, tenant_id, user_id, "update", "remove", change)
        return await cards.get_card(db, tenant_id, card_id)

    return await _write(db, tenant_id, work)


@router.post("/{card_id}/replace", response_model=TermCardOut, dependencies=_MANAGE)
async def replace_term(
    body: TermCardIn,
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id

    async def work() -> dict:
        removed, approved = await cards.replace_card(db, tenant_id, card_id, user_id, body)
        await _audit(db, tenant_id, user_id, "update", "replace_old", removed, new_card_id=approved.card_id)
        await _audit(db, tenant_id, user_id, "create", "replace_new", approved, old_card_id=card_id)
        return await cards.get_card(db, tenant_id, approved.card_id)

    return await _write(db, tenant_id, work)


@router.post("/{card_id}/propose", response_model=TermCardOut, dependencies=_MANAGE)
async def propose_term(
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id

    async def work() -> dict:
        change = await cards.propose_card(db, tenant_id, card_id)
        await _audit(db, tenant_id, user_id, "update", "propose_shared", change)
        return await cards.get_card(db, tenant_id, card_id)

    return await _write(db, tenant_id, work)


@router.post("/{card_id}/withdraw", response_model=TermCardOut, dependencies=_MANAGE)
async def withdraw_term(
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id

    async def work() -> dict:
        change = await cards.withdraw_card(db, tenant_id, card_id)
        await _audit(db, tenant_id, user_id, "update", "withdraw_shared", change)
        return await cards.get_card(db, tenant_id, card_id)

    return await _write(db, tenant_id, work)
