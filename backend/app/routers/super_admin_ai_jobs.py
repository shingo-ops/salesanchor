"""ADR-1058 段2: AI の担当の画面の API（スーパー管理だけ）。design.md §6・§6-1。

担当表の読み書きは app.services.ai_assignment の1か所（design.md §4-3）。ここは使用の記録
（public.llm_usage_events）からログインの○×と回数を足して返すだけ。鍵の値・メールは返さない（K4）。
会社ごとの翻訳（翻訳の3つをまとめて切り替える）は inbox-translation-chatgpt の design.md §3-4。
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_super_admin
from app.database import get_db
from app.models import User
from app.services.ai_assignment import (
    SWITCHABLE_JOB_KEYS,
    TENANT_TRANSLATION_JOB_KEYS,
    AiChoiceMismatch,
    AiJobNotFound,
    AiJobNotWired,
    AiJobRow,
    TenantTranslationRow,
    change_ai_assignment,
    change_tenant_translation,
    list_ai_job_history,
    list_ai_jobs,
    list_tenant_translations,
)
from app.services.codex_agent import agent_url
from app.services.llm_budget import USAGE_SDKS_BY_PROVIDER

router = APIRouter()

# 秘書の容器の /health を待つ上限（design.md §6-1。GET 全体が容器を待って遅くならないように）
HEALTH_TIMEOUT_SECONDS = 2.0
_SECRETARY_JOB_KEY = "secretary_intent"

# 1つの仕事の使用の記録の集計（purpose＝job_key・今の provider の sdk の集合。design.md §6 の①・§6-1 の数え方）
# 会社の鍵の行は数えない（1社の鍵が断られただけで全社の担当に「ログイン切れ」が付くため。ai-tenant-accounts §4-5）
_USAGE_STATS_SQL = """
    SELECT
        (SELECT max(e.occurred_at) FROM public.llm_usage_events e
          WHERE e.purpose = :job_key AND e.sdk = ANY(:sdks) AND e.billed_to <> 'tenant' AND e.outcome = 'ok') AS last_ok_at,
        (SELECT count(*) FROM public.llm_usage_events e
          WHERE e.purpose = :job_key AND e.sdk = ANY(:sdks) AND e.billed_to <> 'tenant' AND e.outcome = 'ok'
            AND e.occurred_at >= now() - interval '24 hours') AS count_24h,
        (SELECT count(*) FROM public.llm_usage_events e
          WHERE e.purpose = :job_key AND e.sdk = ANY(:sdks) AND e.billed_to <> 'tenant' AND e.outcome = 'failed'
            AND e.occurred_at >= now() - interval '24 hours') AS failed_24h,
        (SELECT e.error_code FROM public.llm_usage_events e
          WHERE e.purpose = :job_key AND e.sdk = ANY(:sdks) AND e.billed_to <> 'tenant'
          ORDER BY e.occurred_at DESC, e.id DESC LIMIT 1) AS newest_error_code,
        (SELECT e.error_code FROM public.llm_usage_events e
          WHERE e.purpose = :job_key AND e.sdk = ANY(:sdks) AND e.billed_to <> 'tenant' AND e.outcome = 'failed'
          ORDER BY e.occurred_at DESC, e.id DESC LIMIT 1) AS last_error_code,
        (SELECT max(e.occurred_at) FROM public.llm_usage_events e
          WHERE e.purpose = :job_key AND e.sdk = ANY(:sdks) AND e.billed_to <> 'tenant' AND e.outcome = 'failed') AS last_error_at
"""


# 1社の翻訳の使用の記録（翻訳の3つをまとめて。今の担当の sdk の行だけ）
_TENANT_USAGE_STATS_SQL = """
    SELECT
        (SELECT max(e.occurred_at) FROM public.llm_usage_events e
          WHERE e.tenant_id = :tenant_id AND e.purpose = ANY(:purposes) AND e.sdk = ANY(:sdks)
            AND e.outcome = 'ok') AS last_ok_at,
        (SELECT e.error_code FROM public.llm_usage_events e
          WHERE e.tenant_id = :tenant_id AND e.purpose = ANY(:purposes) AND e.sdk = ANY(:sdks)
          ORDER BY e.occurred_at DESC, e.id DESC LIMIT 1) AS newest_error_code,
        (SELECT e.error_code FROM public.llm_usage_events e
          WHERE e.tenant_id = :tenant_id AND e.purpose = ANY(:purposes) AND e.sdk = ANY(:sdks)
            AND e.outcome = 'failed'
          ORDER BY e.occurred_at DESC, e.id DESC LIMIT 1) AS last_error_code,
        (SELECT max(e.occurred_at) FROM public.llm_usage_events e
          WHERE e.tenant_id = :tenant_id AND e.purpose = ANY(:purposes) AND e.sdk = ANY(:sdks)
            AND e.outcome = 'failed') AS last_error_at
"""


class AiChoiceOut(BaseModel):
    choice_id: int
    provider: str
    model: str


class AiJobOut(BaseModel):
    job_key: str
    provider: str
    model: str
    choice_id: int
    choices: list[AiChoiceOut]
    login_ok: bool
    login_reason: str | None
    last_ok_at: datetime | None
    count_24h: int
    failed_24h: int
    last_error_code: str | None
    last_error_at: datetime | None
    login_refreshed_at: datetime | None
    switchable: bool


class AiProviderModel(BaseModel):
    provider: str
    model: str


class AiTenantTranslationOut(BaseModel):
    tenant_id: int
    tenant_name: str
    provider: str
    models: list[AiProviderModel]
    # 容器のログインは ChatGPT の会社だけ（Gemini の会社は None）
    login_ok: bool | None
    login_reason: str | None
    login_refreshed_at: datetime | None
    last_ok_at: datetime | None
    last_error_code: str | None
    last_error_at: datetime | None


class AiJobsOut(BaseModel):
    jobs: list[AiJobOut]
    tenants: list[AiTenantTranslationOut]


class AiJobChangeIn(BaseModel):
    choice_id: int


class AiTenantTranslationChangeIn(BaseModel):
    provider: Literal["codex", "gemini"]


class AiJobHistoryItem(BaseModel):
    job_key: str
    tenant_id: int | None
    tenant_name: str | None
    old: AiProviderModel | None
    new: AiProviderModel
    changed_by_name: str | None
    changed_by_id: int | None
    changed_at: datetime


class AiJobHistoryOut(BaseModel):
    items: list[AiJobHistoryItem]


def _login_state(
    provider: str,
    newest_error_code: str | None,
    gemini_key_present: bool,
    agent_ready: bool | None,
) -> tuple[bool, str | None]:
    """ログインの○×と理由（design.md §6 の①②③。どれかで ×。理由の優先は auth_failed > key_missing > not_ready）。

    agent_ready は秘書の行だけ真偽、ほかの行は None（容器を見ない）。
    """
    if newest_error_code == "auth_failed":
        return False, "auth_failed"
    if provider == "gemini" and not gemini_key_present:
        return False, "key_missing"
    if agent_ready is False:
        return False, "not_ready"
    return True, None


def _gemini_key_present() -> bool:
    """Gemini の鍵が環境にあるかどうかだけを見る（値は読まない・返さない。K4）。"""
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


# codex の auth.json の last_refresh（例 2026-11-11T00:00:00.123456789Z）。秒の下は6桁に切ってから読む。
_REFRESHED_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:\d{2})$")


async def _secretary_health(url: str) -> dict | None:
    """秘書の容器の /health を 2 秒で読む。200 で JSON の dict なら返す。返らない・届かない・形が違えば None。"""
    try:
        async with httpx.AsyncClient(timeout=HEALTH_TIMEOUT_SECONDS) as client:
            res = await client.get(f"{url}/health")
        body = res.json() if res.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None
    return body if isinstance(body, dict) else None


def _parse_refreshed(value: object) -> datetime | None:
    """codex のログインの更新日時を読む。読めなければ None（推測で埋めない）。"""
    if not isinstance(value, str):
        return None
    m = _REFRESHED_RE.match(value)
    if m is None:
        return None
    frac = f".{m.group(2)[:6]}" if m.group(2) else ""
    zone = "+00:00" if m.group(3) == "Z" else m.group(3)
    try:
        return datetime.fromisoformat(f"{m.group(1)}{frac}{zone}")
    except ValueError:
        return None


async def _container_state(provider: str, seen: dict[str, dict | None]) -> tuple[bool, datetime | None]:
    """容器の ready と、codex の時だけログインの更新日時。seen は1回の応答の中の覚え（容器は1度しか見ない）。

    宛先は codex_agent.agent_url（配線の正本）。容器の無い provider は not_ready。
    """
    url = agent_url(provider)
    if url is None:
        return False, None
    if url not in seen:
        seen[url] = await _secretary_health(url)
    health = seen[url]
    if health is None or health.get("ready") is not True:
        return False, None
    refreshed = _parse_refreshed(health.get("last_refresh")) if provider == "codex" else None
    return True, refreshed


async def _agent_state_for(job: AiJobRow, seen: dict[str, dict | None]) -> tuple[bool | None, datetime | None]:
    """仕事の行では秘書の行だけ容器を見る。ほかの行は (None, None)。"""
    if job.job_key != _SECRETARY_JOB_KEY:
        return None, None
    return await _container_state(job.provider, seen)


async def _usage_stats(db: AsyncSession, job_key: str, provider: str) -> dict:
    sdks = sorted(USAGE_SDKS_BY_PROVIDER.get(provider, frozenset()))
    row = (await db.execute(text(_USAGE_STATS_SQL), {"job_key": job_key, "sdks": sdks})).mappings().one()
    return dict(row)


async def _tenant_usage_stats(db: AsyncSession, tenant_id: int, provider: str) -> dict:
    params = {
        "tenant_id": tenant_id,
        "purposes": list(TENANT_TRANSLATION_JOB_KEYS),
        "sdks": sorted(USAGE_SDKS_BY_PROVIDER.get(provider, frozenset())),
    }
    row = (await db.execute(text(_TENANT_USAGE_STATS_SQL), params)).mappings().one()
    return dict(row)


async def _tenant_out(
    db: AsyncSession, row: TenantTranslationRow, gemini_key_present: bool, seen: dict[str, dict | None]
) -> AiTenantTranslationOut:
    provider = row.provider
    stats = await _tenant_usage_stats(db, row.tenant_id, provider)
    login_ok: bool | None = None
    login_reason: str | None = None
    refreshed_at: datetime | None = None
    if provider == "codex":
        ready, refreshed_at = await _container_state(provider, seen)
        login_ok, login_reason = _login_state(provider, stats["newest_error_code"], gemini_key_present, ready)
    models = list(dict.fromkeys((j.provider, j.model) for j in row.jobs))
    return AiTenantTranslationOut(
        tenant_id=row.tenant_id,
        tenant_name=row.tenant_name,
        provider=provider,
        models=[AiProviderModel(provider=p, model=m) for p, m in models],
        login_ok=login_ok,
        login_reason=login_reason,
        login_refreshed_at=refreshed_at,
        last_ok_at=stats["last_ok_at"],
        last_error_code=stats["last_error_code"],
        last_error_at=stats["last_error_at"],
    )


async def _job_out(
    db: AsyncSession, job: AiJobRow, gemini_key_present: bool, seen: dict[str, dict | None]
) -> AiJobOut:
    stats = await _usage_stats(db, job.job_key, job.provider)
    agent_ready, refreshed_at = await _agent_state_for(job, seen)
    login_ok, login_reason = _login_state(job.provider, stats["newest_error_code"], gemini_key_present, agent_ready)
    return AiJobOut(
        job_key=job.job_key,
        provider=job.provider,
        model=job.model,
        choice_id=job.choice_id,
        choices=[AiChoiceOut(choice_id=c.choice_id, provider=c.provider, model=c.model) for c in job.choices],
        login_ok=login_ok,
        login_reason=login_reason,
        last_ok_at=stats["last_ok_at"],
        count_24h=int(stats["count_24h"] or 0),
        failed_24h=int(stats["failed_24h"] or 0),
        last_error_code=stats["last_error_code"],
        last_error_at=stats["last_error_at"],
        # secretary_intent で provider=codex の時だけ値（design.md §6-1）
        login_refreshed_at=refreshed_at,
        switchable=job.job_key in SWITCHABLE_JOB_KEYS,
    )


@router.get("/super-admin/ai-jobs", response_model=AiJobsOut)
async def get_ai_jobs(
    current_user: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> AiJobsOut:
    gemini_key_present = _gemini_key_present()
    seen: dict[str, dict | None] = {}
    jobs = await list_ai_jobs(db)
    tenants = await list_tenant_translations(db)
    return AiJobsOut(
        jobs=[await _job_out(db, job, gemini_key_present, seen) for job in jobs],
        tenants=[await _tenant_out(db, row, gemini_key_present, seen) for row in tenants],
    )


@router.get("/super-admin/ai-jobs/history", response_model=AiJobHistoryOut)
async def get_ai_job_history(
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> AiJobHistoryOut:
    rows = await list_ai_job_history(db, limit)
    return AiJobHistoryOut(
        items=[
            AiJobHistoryItem(
                job_key=r.job_key,
                tenant_id=r.tenant_id,
                tenant_name=r.tenant_name,
                old=(
                    AiProviderModel(provider=r.old_provider, model=r.old_model)
                    if r.old_provider is not None and r.old_model is not None
                    else None
                ),
                new=AiProviderModel(provider=r.new_provider, model=r.new_model),
                changed_by_name=r.changed_by_name,
                changed_by_id=r.changed_by_id,
                changed_at=r.changed_at,
            )
            for r in rows
        ]
    )


@router.put("/super-admin/ai-jobs/tenants/{tenant_id}", response_model=AiTenantTranslationOut)
async def put_ai_tenant_translation(
    tenant_id: int,
    body: AiTenantTranslationChangeIn,
    current_user: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> AiTenantTranslationOut:
    """1社の翻訳の3つをまとめて切り替える。1つでも失敗したら確定せず、全部戻る。"""
    try:
        await change_tenant_translation(db, tenant_id, body.provider, int(current_user.id))
    except AiJobNotFound:
        await db.rollback()
        raise HTTPException(status_code=404, detail={"code": "not_found"}) from None
    except AiChoiceMismatch:
        await db.rollback()
        raise HTTPException(status_code=422, detail={"code": "choice_mismatch"}) from None
    await db.commit()
    for row in await list_tenant_translations(db):
        if row.tenant_id == tenant_id:
            return await _tenant_out(db, row, _gemini_key_present(), {})
    raise HTTPException(status_code=404, detail={"code": "not_found"})


@router.put("/super-admin/ai-jobs/{job_key}", response_model=AiJobOut)
async def put_ai_job(
    job_key: str,
    body: AiJobChangeIn,
    current_user: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> AiJobOut:
    try:
        await change_ai_assignment(db, job_key, body.choice_id, current_user.id)
    except AiJobNotFound:
        raise HTTPException(status_code=404, detail={"code": "not_found"}) from None
    except AiJobNotWired:
        raise HTTPException(status_code=409, detail={"code": "not_wired"}) from None
    except AiChoiceMismatch:
        raise HTTPException(status_code=422, detail={"code": "choice_mismatch"}) from None
    await db.commit()
    gemini_key_present = _gemini_key_present()
    for job in await list_ai_jobs(db):
        if job.job_key == job_key:
            return await _job_out(db, job, gemini_key_present, {})
    raise HTTPException(status_code=404, detail={"code": "not_found"})
