"""ADR-1012 守衛 便G1: 守衛（監視のサーバーの Opus）と中継が使う保守 API の口 5 つ。

  POST /api/v1/ops/guard/take                                        件を 1 件だけ受け取る（下限・上限・全停止を見る）
  GET  /api/v1/ops/guard/incidents/{incident_id}                     渡した件の中身
  POST /api/v1/ops/guard/incidents/{incident_id}/investigate         調べ係を起こす（/fire）
  GET  /api/v1/ops/guard/incidents/{incident_id}/report              調べ係の報告（investigation）
  POST /api/v1/ops/guard/incidents/{incident_id}/summary             守衛のまとめを出来事に残す

認証: 専用の鍵 OPS_GUARD_TOKEN（呼ぶたびに環境変数から読む）。空なら全員 401。
ほかの鍵（OPS_API_TOKEN・OPS_INGEST_TOKEN・CASE_AGENT_TOKEN・CASE_ADMIN_TOKEN・ERROR_REPORT_AGENT_TOKEN）と
同じ値なら全員 401（値は記録に出さない）。守衛の鍵はこの 5 つの口だけが受ける。
札（相談係の札）は /fire に送る文の中だけに置き、応答・記録・例外の文には入れない。
DB の失敗は ops_case と同じ 503 だけを返し、記録には口の名前と SQLSTATE だけを出す。
"""

from __future__ import annotations

import json
import logging
import os
import re
import uuid
from datetime import datetime
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import set_operator_context
from app.database import get_db
from app.routers.ops import _INSERT_EVENT_SQL, _token_matches
from app.routers.ops_case import _clear_operator, _safe_clear, _sqlstate, _unavailable, issue_ticket

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ops-guard"])

_bearer = HTTPBearer(auto_error=False)

# 指示書 docs/ai-agents/ops-incident-agent.md §3-2〜§3-13 の見出し（試験で見出しの一覧と同じことを確かめる）
PLAYBOOKS: tuple[str, ...] = (
    "ContainerUnhealthy",
    "HighMemoryUsage",
    "KumaMonitorDown",
    "ServiceDown",
    "BackendHighLatency",
    "ViewerInventoryStale",
    "RecoveryCheckFailed",
    "CeleryHeartbeatStale",
    "ContainerStateStale",
    "BackendWorkerSaturated",
    "CeleryQueueBacklog",
    "BackupTimestampAbsent",
)

_LOCK_KEY = 1012003  # take を同時に 2 本走らせない（試験側の 1012002 とは別の番号）
_LIMIT_HOUR = 20
_LIMIT_DAY = 20
_REHAND_MINUTES = 15
_DETAIL_LIMIT_BYTES = 8000  # 表の制約は 8192（octet_length(detail::text)）。余白を残して入口で止める
_FIRE_TIMEOUT_SECONDS = 30
_FIRE_TEXT_MAX = 8000
_FIRE_URL = "https://api.anthropic.com/v1/claude_code/routines/{routine_id}/fire"
_ROUTINE_ID_RE = re.compile(r"^trig_[A-Za-z0-9]+$")

# 同じ値なら守衛の口を止める鍵（READ_WINDOW_TOKEN は backend に渡らないので比べない）
_OTHER_TOKEN_NAMES = (
    "OPS_API_TOKEN",
    "OPS_INGEST_TOKEN",
    "CASE_AGENT_TOKEN",
    "CASE_ADMIN_TOKEN",
    "ERROR_REPORT_AGENT_TOKEN",
)

# 日本時間の今日 0:00・9:00（どちらも timestamptz）。:now は呼び出し側が 1 回だけ読んだ値
_NOW = "CAST(:now AS timestamptz)"
_TODAY0 = "(date_trunc('day', CAST(:now AS timestamptz) AT TIME ZONE 'Asia/Tokyo') AT TIME ZONE 'Asia/Tokyo')"
_TODAY9 = f"({_TODAY0} + interval '9 hours')"

_TIER_ORDER = "CASE labels->>'tier' WHEN 'page' THEN 0 WHEN 'auto' THEN 1 WHEN 'ticket' THEN 2 ELSE 3 END"

_INCIDENT_COLUMNS = (
    "id::text AS id, alertname, severity, status, labels, annotations, "
    "first_notified_at, resolved_at, first_aid_result"
)


# ---------------------------------------------------------------------------
# 認証
# ---------------------------------------------------------------------------


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail="OPS_GUARD_UNAUTHORIZED", headers={"WWW-Authenticate": "Bearer"})


async def require_guard(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
    expected = os.getenv("OPS_GUARD_TOKEN", "")
    presented = cred.credentials if cred else None
    if not presented or not expected:
        raise _unauthorized()
    for name in _OTHER_TOKEN_NAMES:
        other = os.getenv(name, "")
        if other and _token_matches(expected, other):
            # 同じ値の鍵では口の取り違えを防げない。全部止める（値は出さない）
            logger.error("ops_guard key identical to another key")
            raise _unauthorized()
    if not _token_matches(presented, expected):
        raise _unauthorized()


# ---------------------------------------------------------------------------
# 入力
# ---------------------------------------------------------------------------


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _detail_too_big(detail: dict[str, Any]) -> bool:
    return len(_dumps(detail).encode("utf-8")) > _DETAIL_LIMIT_BYTES


class InvestigateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    playbook: str
    request: str = Field(min_length=1, max_length=2000)

    @field_validator("playbook")
    @classmethod
    def _playbook_is_known(cls, value: str) -> str:
        if value not in PLAYBOOKS:
            raise ValueError("unknown playbook")
        return value

    @model_validator(mode="after")
    def _detail_fits(self) -> "InvestigateBody":
        if _detail_too_big({"guard_step": "investigate", "playbook": self.playbook, "request": self.request}):
            raise ValueError("detail too large")
        return self


class SummaryBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str = Field(min_length=1, max_length=2000)
    detail: dict[str, Any]

    @model_validator(mode="after")
    def _detail_fits(self) -> "SummaryBody":
        if _detail_too_big({"guard_step": "summary", "note": self.note, "detail": self.detail}):
            raise ValueError("detail too large")
        return self


# ---------------------------------------------------------------------------
# 部品
# ---------------------------------------------------------------------------


def _conflict(code: str) -> HTTPException:
    return HTTPException(status_code=409, detail=code)


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="OPS_GUARD_INCIDENT_NOT_HANDED")


async def _db_now(db: AsyncSession) -> datetime:
    """DB の今の時刻（時差つき）。本番では DB の時計のまま。試験はこの関数を差し替える。"""
    return (await db.execute(text("SELECT now()"))).scalar_one()


def _parse_floor() -> datetime | None:
    """下限 OPS_GUARD_FLOOR。空・読めない・時差が無いなら None。"""
    raw = os.getenv("OPS_GUARD_FLOOR", "").strip()
    if not raw:
        return None
    try:
        floor = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if floor.tzinfo is None:
        return None
    return floor


async def _is_halted(db: AsyncSession) -> bool:
    row = (await db.execute(text("SELECT halt_all FROM public.ops_control WHERE id = 1"))).first()
    return bool(row[0]) if row is not None else False


async def _handled_incident(db: AsyncSession, iid: str) -> Any:
    """守衛に渡した件の行（無ければ 404）。"""
    row = (
        (
            await db.execute(
                text(
                    "SELECT id::text AS id, alertname FROM public.ops_incidents "
                    "WHERE id = CAST(:iid AS uuid) AND guard_handed_at IS NOT NULL"
                ),
                {"iid": iid},
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise _not_found()
    return row


def _is_unique_violation(exc: DBAPIError) -> bool:
    return _sqlstate(exc) == "23505"


async def _fail_db(db: AsyncSession, route: str, exc: DBAPIError) -> HTTPException:
    """DB の失敗を 409（一意の索引）か 503 にする。rollback してから返す。"""
    await _safe_clear(db)
    if _is_unique_violation(exc):
        return _conflict("OPS_GUARD_ALREADY")
    return _unavailable(route, exc)


# ---------------------------------------------------------------------------
# /fire
# ---------------------------------------------------------------------------


def _fire_config() -> tuple[str, str]:
    """（/fire の鍵・routine の id）。空か形違いなら 503（DB に触る前）。"""
    token = os.getenv("OPS_GUARD_FIRE_TOKEN", "")
    routine_id = os.getenv("OPS_GUARD_ROUTINE_ID", "")
    if not token or not routine_id or not _ROUTINE_ID_RE.fullmatch(routine_id):
        raise HTTPException(status_code=503, detail="OPS_GUARD_FIRE_UNCONFIGURED")
    return token, routine_id


async def _send_fire(routine_id: str, fire_token: str, message: str) -> int:
    """routine の /fire を呼んで HTTP の状態コードを返す。試験はこの関数を差し替える。"""
    async with httpx.AsyncClient(timeout=_FIRE_TIMEOUT_SECONDS) as client:
        resp = await client.post(
            _FIRE_URL.format(routine_id=routine_id),
            headers={
                "Authorization": f"Bearer {fire_token}",
                "anthropic-beta": "experimental-cc-routine-2026-04-01",
                "anthropic-version": "2023-06-01",
            },
            json={"text": message},
        )
    return resp.status_code


def _fire_text(iid: str, ticket: str, alertname: str, body: InvestigateBody) -> str:
    message = (
        "【守衛からの調べの依頼】\n"
        f"件の id: {iid}\n"
        f"札: {ticket}\n"
        f"アラートの名前: {alertname}\n"
        f"指示書の種類: {body.playbook}\n"
        f"依頼:\n{body.request}"
    )
    return message[:_FIRE_TEXT_MAX]


# ---------------------------------------------------------------------------
# 口
# ---------------------------------------------------------------------------


def _none(reason: str) -> dict[str, Any]:
    return {"incident": None, "reason": reason}


async def _fetch_incident(db: AsyncSession, iid: str) -> dict[str, Any]:
    row = (
        (
            await db.execute(
                text(f"SELECT {_INCIDENT_COLUMNS} FROM public.ops_incidents WHERE id = CAST(:iid AS uuid)"),
                {"iid": iid},
            )
        )
        .mappings()
        .one()
    )
    return _plain(dict(row))


def _plain(row: dict[str, Any]) -> dict[str, Any]:
    # jsonb が文字列で届く接続でも、応答は JSON の形にそろえる
    for key in ("labels", "annotations"):
        if isinstance(row.get(key), str):
            row[key] = json.loads(row[key])
    return row


async def _take(db: AsyncSession) -> dict[str, Any]:
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
    now = await _db_now(db)

    if await _is_halted(db):
        return _none("halted")
    floor = _parse_floor()
    if floor is None:
        return _none("no_floor")

    counts = (
        (
            await db.execute(
                text(
                    "SELECT "
                    f"coalesce(sum(guard_handed_count) FILTER (WHERE guard_handed_at >= {_NOW} - interval '60 minutes'), 0) AS hour_count, "
                    f"coalesce(sum(guard_handed_count) FILTER (WHERE guard_handed_at >= {_TODAY0}), 0) AS day_count "
                    "FROM public.ops_incidents WHERE guard_handed_at IS NOT NULL"
                ),
                {"now": now},
            )
        )
        .mappings()
        .one()
    )
    if int(counts["day_count"]) >= _LIMIT_DAY:
        return _none("limit_day")
    if int(counts["hour_count"]) >= _LIMIT_HOUR:
        return _none("limit_hour")

    # 渡し直しを先に探す（1 回目から 15 分たっても調べ係が動いていない件）
    picked = (
        await db.execute(
            text(
                "SELECT id::text FROM public.ops_incidents "
                "WHERE guard_handed_count = 1 AND ai_started_at IS NULL "
                f"AND guard_handed_at < {_NOW} - make_interval(mins => :rehand) "
                "AND first_notified_at >= CAST(:floor AS timestamptz) "
                f"ORDER BY {_TIER_ORDER}, first_notified_at, id LIMIT 1 FOR UPDATE"
            ),
            {"now": now, "floor": floor, "rehand": _REHAND_MINUTES},
        )
    ).scalar_one_or_none()
    reason = "rehanded"

    if picked is None:
        picked = (
            await db.execute(
                text(
                    "SELECT id::text FROM public.ops_incidents "
                    "WHERE guard_handed_count = 0 AND first_notified_at >= CAST(:floor AS timestamptz) "
                    "AND coalesce(labels->>'source', '') <> 'discord' "
                    "AND alertname = ANY(CAST(:names AS text[])) "
                    "AND ("
                    "labels->>'tier' = 'page' "
                    "OR (labels->>'tier' = 'auto' AND first_aid_result IN ('not_recovered', 'escalated')) "
                    f"OR (labels->>'tier' = 'ticket' AND {_NOW} >= {_TODAY9} AND first_notified_at < {_TODAY0})"
                    ") "
                    f"ORDER BY {_TIER_ORDER}, first_notified_at, id LIMIT 1 FOR UPDATE"
                ),
                {"now": now, "floor": floor, "names": list(PLAYBOOKS)},
            )
        ).scalar_one_or_none()
        reason = "handed"

    if picked is None:
        return _none("none")

    await db.execute(
        text(
            "UPDATE public.ops_incidents SET guard_handed_count = guard_handed_count + 1, "
            f"guard_handed_at = {_NOW} WHERE id = CAST(:iid AS uuid)"
        ),
        {"iid": picked, "now": now},
    )
    return {"incident": await _fetch_incident(db, picked), "reason": reason}


@router.post("/ops/guard/take", dependencies=[Depends(require_guard)])
async def take(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """件を 1 件だけ受け取る。全停止・下限なし・上限なら 0 件（reason に理由）。"""
    try:
        await set_operator_context(db)
        result = await _take(db)
        await db.commit()
    except DBAPIError as exc:
        raise await _fail_db(db, "take", exc) from None
    except BaseException:
        await _safe_clear(db)
        raise
    await _clear_operator(db)
    return result


@router.get("/ops/guard/incidents/{incident_id}", dependencies=[Depends(require_guard)])
async def get_incident(incident_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    iid = str(incident_id)
    try:
        await set_operator_context(db)
        await _handled_incident(db, iid)
        now = await _db_now(db)
        await db.execute(
            text(
                "UPDATE public.ops_incidents SET ai_started_at = CAST(:now AS timestamptz) "
                "WHERE id = CAST(:iid AS uuid) AND ai_started_at IS NULL"
            ),
            {"iid": iid, "now": now},
        )
        incident = await _fetch_incident(db, iid)
        investigate = (
            await db.execute(
                text(
                    "SELECT detail FROM public.ops_incident_events "
                    "WHERE incident_id = CAST(:iid AS uuid) AND actor = 'ops_guard' "
                    "AND detail->>'guard_step' = 'investigate'"
                ),
                {"iid": iid},
            )
        ).scalar_one_or_none()
        if isinstance(investigate, str):
            investigate = json.loads(investigate)
        await db.commit()
    except DBAPIError as exc:
        raise await _fail_db(db, "get_incident", exc) from None
    except BaseException:
        await _safe_clear(db)
        raise
    await _clear_operator(db)
    return {**incident, "investigate": investigate}


@router.post("/ops/guard/incidents/{incident_id}/investigate", dependencies=[Depends(require_guard)])
async def investigate(
    incident_id: uuid.UUID, body: InvestigateBody, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """調べ係を起こす。出来事と札を作って commit した後に /fire を呼ぶ（DB を持ったまま待たない）。"""
    fire_token, routine_id = _fire_config()
    iid = str(incident_id)
    try:
        await set_operator_context(db)
        row = await _handled_incident(db, iid)
        if await _is_halted(db):
            raise _conflict("OPS_GUARD_HALTED")
        await db.execute(
            _INSERT_EVENT_SQL,
            {
                "incident_id": iid,
                "kind": "ai",
                "actor": "ops_guard",
                "detail": _dumps({"guard_step": "investigate", "playbook": body.playbook, "request": body.request}),
            },
        )
        now = await _db_now(db)
        await db.execute(
            text(
                "UPDATE public.ops_incidents SET ai_started_at = CAST(:now AS timestamptz) "
                "WHERE id = CAST(:iid AS uuid) AND ai_started_at IS NULL"
            ),
            {"iid": iid, "now": now},
        )
        ticket, _expires_at = await issue_ticket(db, iid)
        await db.commit()
    except DBAPIError as exc:
        raise await _fail_db(db, "investigate", exc) from None
    except BaseException:
        await _safe_clear(db)
        raise
    await _clear_operator(db)

    message = _fire_text(iid, ticket, row["alertname"], body)
    try:
        status = await _send_fire(routine_id, fire_token, message)
    except Exception:  # noqa: BLE001 - 例外の文に鍵や札が入らないよう、記録には種類だけを出す
        logger.error("ops_guard fire failed status=error")
        raise HTTPException(status_code=502, detail="OPS_GUARD_FIRE_FAILED") from None
    if not 200 <= status < 300:
        logger.error("ops_guard fire failed status=%s", status)
        raise HTTPException(status_code=502, detail="OPS_GUARD_FIRE_FAILED")
    return {"incident_id": iid, "fired": True}


@router.get("/ops/guard/incidents/{incident_id}/report", dependencies=[Depends(require_guard)])
async def get_report(incident_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    iid = str(incident_id)
    try:
        await set_operator_context(db)
        await _handled_incident(db, iid)
        row = (
            (
                await db.execute(
                    text(
                        "SELECT id::text AS id, incident_id::text AS incident_id, kind, status, summary, cause, "
                        "evidence, proposal, risk, needs_decision, received_at "
                        "FROM ops_case.reports WHERE incident_id = CAST(:iid AS uuid) AND kind = 'investigation'"
                    ),
                    {"iid": iid},
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="OPS_GUARD_REPORT_NOT_FOUND")
    except DBAPIError as exc:
        raise await _fail_db(db, "get_report", exc) from None
    except BaseException:
        await _safe_clear(db)
        raise
    await _clear_operator(db)
    return dict(row)


@router.post("/ops/guard/incidents/{incident_id}/summary", dependencies=[Depends(require_guard)])
async def post_summary(
    incident_id: uuid.UUID, body: SummaryBody, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    iid = str(incident_id)
    try:
        await set_operator_context(db)
        await _handled_incident(db, iid)
        await db.execute(
            _INSERT_EVENT_SQL,
            {
                "incident_id": iid,
                "kind": "ai",
                "actor": "ops_guard",
                "detail": _dumps({"guard_step": "summary", "note": body.note, "detail": body.detail}),
            },
        )
        await db.commit()
    except DBAPIError as exc:
        raise await _fail_db(db, "summary", exc) from None
    except BaseException:
        await _safe_clear(db)
        raise
    await _clear_operator(db)
    return {"incident_id": iid, "recorded": True}
