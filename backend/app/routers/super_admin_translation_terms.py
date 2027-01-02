"""ADR-1101: 翻訳の用語カードの運営の受け口（全社共通のカードと、会社の提案の確認）。

全部 require_super_admin。文脈は「会社の番号を空にする → 運営の文脈を張る」の順（design.md §2-2・G19）。
逆にすると、提案していない会社のカードが運営に見える。
監査の記録に残すのは、全社共通のカードの番号と動きだけ（会社と元のカードの番号は残さない）。
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    clear_tenant_context,
    require_super_admin,
    reset_operator_context,
    reset_tenant_context,
    set_operator_context,
)
from app.database import get_db
from app.models import User
from app.routers.translation_terms import WRITE_ERRORS, CardId, to_http
from app.schemas.translation_terms import (
    CardStatus,
    TermCardIn,
    TermCardListOut,
    TermCardOut,
    TermExpectedIn,
    TermMasterOptionListOut,
    TermProposalDecisionOut,
    TermProposalListOut,
    TermWordIn,
)
from app.services import translation_term_cards as cards
from app.services.audit import record_audit_log

router = APIRouter(prefix="/super-admin/translation-terms", tags=["super-admin"])

_SUPER = [Depends(require_super_admin)]
_OWNER = cards.SHARED_OWNER


@asynccontextmanager
async def operator_context(db: AsyncSession) -> AsyncIterator[None]:
    """会社の番号を空にしてから運営の文脈を張る。失敗は巻き戻し、最後に必ず戻す。"""
    try:
        await clear_tenant_context(db)
        await set_operator_context(db)
        yield
    except Exception:
        await db.rollback()
        raise
    finally:
        await reset_operator_context(db)


async def _write(
    db: AsyncSession,
    current_user: User,
    action: str,
    move: str,
    work: Callable[[], Awaitable[tuple[int | None, Any]]],
) -> Any:
    """work は (監査に残す全社共通のカードの番号, 返事) を返す。監査は同じ取引の中で書く。"""
    user_id, own_tenant_id = current_user.id, int(current_user.tenant_id)
    try:
        async with operator_context(db):
            record_id, response = await work()
            # 監査の記録は運営者の会社の表に書くので、運営の文脈を外して会社の番号を張る
            await reset_operator_context(db)
            await reset_tenant_context(db, own_tenant_id)
            await record_audit_log(
                db=db,
                tenant_id=own_tenant_id,
                user_id=user_id,
                action=action,
                table_name="translation_term_cards",
                record_id=record_id,
                new_data={"move": move},
            )
            await db.commit()
    except WRITE_ERRORS as exc:
        raise to_http(exc) from None
    return response


async def _card_work(db: AsyncSession, card_id: int) -> tuple[int, dict]:
    return card_id, await cards.get_card(db, _OWNER, card_id)


@router.get("", response_model=TermCardListOut, dependencies=_SUPER)
async def list_shared_terms(
    status: CardStatus | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000000),
    db: AsyncSession = Depends(get_db),
):
    async with operator_context(db):
        items, total = await cards.list_cards(db, _OWNER, status=status, q=q, limit=limit, offset=offset)
    return {"items": items, "total": total}


@router.get("/master-options", response_model=TermMasterOptionListOut, dependencies=_SUPER)
async def list_shared_term_master_options(
    master_type: Literal["condition", "product"] = Query(alias="type"),
    q: str | None = Query(default=None, max_length=100),
    db: AsyncSession = Depends(get_db),
):
    async with operator_context(db):
        items = await cards.list_master_options(db, _OWNER, master_type=master_type, q=q)
    return {"items": items}


@router.post("", response_model=TermCardOut, status_code=201)
async def create_shared_term(
    body: TermCardIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    user_id = current_user.id

    async def work():
        change = await cards.create_card(db, _OWNER, user_id, body)
        return await _card_work(db, change.card_id)

    return await _write(db, current_user, "create", "create_card", work)


@router.get("/proposals", response_model=TermProposalListOut, dependencies=_SUPER)
async def list_proposals(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000000),
    db: AsyncSession = Depends(get_db),
):
    async with operator_context(db):
        items, total = await cards.list_proposals(db, limit=limit, offset=offset)
    return {"items": items, "total": total}


@router.post("/proposals/{card_id}/approve", response_model=TermProposalDecisionOut)
async def approve_proposal(
    body: TermExpectedIn,
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    user_id = current_user.id

    async def work():
        shared_id = await cards.approve_proposal(db, card_id, user_id, body.expected_updated_at)
        return shared_id, {"card_id": card_id, "share_status": "approved", "shared_card_id": shared_id}

    return await _write(db, current_user, "create", "approve_proposal", work)


@router.post("/proposals/{card_id}/reject", response_model=TermProposalDecisionOut)
async def reject_proposal(
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    async def work():
        await cards.reject_proposal(db, card_id)
        return None, {"card_id": card_id, "share_status": "rejected", "shared_card_id": None}

    return await _write(db, current_user, "update", "reject_proposal", work)


@router.post("/{card_id}/words", response_model=TermCardOut, status_code=201)
async def add_shared_word(
    body: TermWordIn,
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    async def work():
        await cards.add_word(db, _OWNER, card_id, body)
        return await _card_work(db, card_id)

    return await _write(db, current_user, "update", "add_word", work)


@router.delete("/{card_id}/words/{word_id}", response_model=TermCardOut)
async def delete_shared_word(
    card_id: int = CardId,
    word_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    async def work():
        await cards.delete_word(db, _OWNER, card_id, word_id)
        return await _card_work(db, card_id)

    return await _write(db, current_user, "update", "delete_word", work)


@router.post("/{card_id}/approve", response_model=TermCardOut)
async def approve_shared_term(
    body: TermExpectedIn,
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    user_id = current_user.id

    async def work():
        await cards.approve_card(db, _OWNER, card_id, user_id, body.expected_updated_at)
        return await _card_work(db, card_id)

    return await _write(db, current_user, "update", "approve", work)


@router.post("/{card_id}/reject", response_model=TermCardOut)
async def reject_shared_term(
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    user_id = current_user.id

    async def work():
        await cards.reject_card(db, _OWNER, card_id, user_id)
        return await _card_work(db, card_id)

    return await _write(db, current_user, "update", "reject", work)


@router.post("/{card_id}/remove", response_model=TermCardOut)
async def remove_shared_term(
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    user_id = current_user.id

    async def work():
        await cards.remove_card(db, _OWNER, card_id, user_id)
        return await _card_work(db, card_id)

    return await _write(db, current_user, "update", "remove", work)


@router.post("/{card_id}/replace", response_model=TermCardOut)
async def replace_shared_term(
    body: TermCardIn,
    card_id: int = CardId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    user_id = current_user.id

    async def work():
        _, approved = await cards.replace_card(db, _OWNER, card_id, user_id, body)
        return await _card_work(db, approved.card_id)

    return await _write(db, current_user, "create", "replace", work)
