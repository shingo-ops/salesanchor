from __future__ import annotations

"""
ADR-110: 翻訳サブシステム API ルーター。

エンドポイント:
  POST   /translation/outbound-preview           送信下訳生成（送信しない）
  POST   /translation/outbound-confirm/{draft_id} 送信下訳を「確認済み」にマーク
  GET    /translation/outbound-stats              送った訳の手直しを月ごとに返す（ADR-1101）
"""

import asyncio
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_permission,
    reset_tenant_context,
    tenant_table_ref,
)
from app.database import get_db
from app.models import User
from app.schemas.translation_terms import OutboundMonthOut, OutboundStatsOut
from app.services import translation_errors
from app.services import translation_outbound_stats as outbound_stats_service
from app.services.ai_assignment import AiAssignmentMissing
from app.services.llm_budget import BudgetStatus
from app.services.llm_errors import LLMConfigError, LLMParseError
from app.services.message_translator import (
    BudgetExceededError,
    confirm_outbound_draft,
    generate_outbound_draft,
)
from app.services.translation_number_check import find_number_mismatch

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/translation", tags=["translation"])


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class OutboundPreviewRequest(BaseModel):
    draft_text: str = Field(min_length=1, max_length=5000)
    lead_id: int | None = None
    target_language: str = Field(default="en", min_length=2, max_length=10)


class FlaggedTermOut(BaseModel):
    term: str
    reason: str


class NumberMismatchOut(BaseModel):
    missing: list[str] = Field(description="元の文にあって訳に無い数")
    extra: list[str] = Field(description="訳にあって元の文に無い数")


class OutboundPreviewResponse(BaseModel):
    draft_id: int
    draft_text: str
    confidence: float
    flagged_terms: list[FlaggedTermOut]
    model: str
    is_low_confidence: bool
    number_mismatch: NumberMismatchOut = Field(
        description="元の文と訳の数の食い違い。無い時は空の一覧2つ。送信は止めない"
    )


class ConfirmOutboundRequest(BaseModel):
    final_text: str = Field(min_length=1, max_length=5000)


# ---------------------------------------------------------------------------
# Outbound translation endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/outbound-preview",
    response_model=OutboundPreviewResponse,
    dependencies=[Depends(require_permission("messaging.send"))],
)
async def outbound_preview(
    body: OutboundPreviewRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> OutboundPreviewResponse:
    """担当者の日本語下書きを英訳して下訳を返す。

    送信はしない。返却された draft_id を /outbound-confirm/{draft_id} に渡して
    人が確認した上で送信する（確認ステップを飛ばした送信経路は存在しない）。
    """
    from app.services.message_translator import CONF_THRESHOLD_SEND

    drafts_t = tenant_table_ref(db, tenant_id, "outbound_translation_drafts")

    try:
        draft_id, result = await generate_outbound_draft(
            db=db,
            tenant_id=tenant_id,
            drafts_table_ref=drafts_t,
            lead_id=body.lead_id,
            draft_text=body.draft_text,
            target_language=body.target_language,
        )
    except BudgetExceededError as exc:
        # 予算の行が無い会社は「上限」ではなく「使えない」
        raise translation_errors.http_error(
            translation_errors.NOT_READY
            if exc.status == BudgetStatus.NO_BUDGET_ROW
            else translation_errors.BUDGET_EXCEEDED
        ) from None
    except translation_errors.TranslationFailure as exc:
        raise translation_errors.http_error(exc.code) from None
    except translation_errors.UnsupportedLanguage:
        raise translation_errors.unsupported_language_error() from None
    except (LLMConfigError, AiAssignmentMissing):
        raise translation_errors.http_error(translation_errors.NOT_READY) from None
    except LLMParseError:
        raise translation_errors.http_error(translation_errors.FAILED) from None

    await reset_tenant_context(db, tenant_id)
    mismatch = find_number_mismatch(body.draft_text, result.translated_text)
    return OutboundPreviewResponse(
        draft_id=draft_id,
        draft_text=result.translated_text,
        confidence=result.confidence,
        flagged_terms=[
            FlaggedTermOut(term=f.term, reason=f.reason)
            for f in result.flagged_terms
        ],
        model=result.engine,
        is_low_confidence=result.confidence < CONF_THRESHOLD_SEND,
        number_mismatch=NumberMismatchOut(missing=mismatch.missing, extra=mismatch.extra),
    )


@router.post(
    "/outbound-confirm/{draft_id}",
    dependencies=[Depends(require_permission("messaging.send"))],
)
async def outbound_confirm(
    draft_id: int,
    body: ConfirmOutboundRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> dict:
    """送信下訳を「人が確認済み」にマーク。

    このエンドポイントは送信操作ではない。
    送信は既存の /leads/{lead_id}/messages POST を使う。
    confirmed_at を設定することで「確認済み」状態を記録する。
    """
    drafts_t = tenant_table_ref(db, tenant_id, "outbound_translation_drafts")
    updated = await confirm_outbound_draft(
        db=db,
        drafts_table_ref=drafts_t,
        draft_id=draft_id,
        tenant_id=tenant_id,
        final_text=body.final_text,
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="下訳が見つからないか、既に確認済みです",
        )
    await db.commit()
    await reset_tenant_context(db, tenant_id)
    return {"confirmed": True, "final_text": body.final_text}


@router.get(
    "/outbound-stats",
    response_model=OutboundStatsOut,
    dependencies=[Depends(require_permission("messaging.view"))],
)
async def outbound_stats(
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
) -> OutboundStatsOut:
    """送った訳の数と手直しを月ごとに返す。文・お客様の名前・下書きの番号は返さない。"""
    rows = await outbound_stats_service.fetch_sent_rows(
        db,
        tenant_id=tenant_id,
        drafts_table_ref=tenant_table_ref(db, tenant_id, "outbound_translation_drafts"),
        now=datetime.now(timezone.utc),
    )
    # 長い文の比べが、ほかの人の操作を待たせないように別のスレッドで計算する
    months = await asyncio.to_thread(outbound_stats_service.summarize_months, rows)
    return OutboundStatsOut(
        min_count=outbound_stats_service.MIN_COUNT,
        months=[OutboundMonthOut(**month._asdict()) for month in months],
    )
