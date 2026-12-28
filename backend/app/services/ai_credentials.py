"""会社ごとの AI の API の鍵（public.tenant_ai_credentials）を読む・書く所はここ1か所（docs/handoff/ai-tenant-accounts/design.md §4-1）。

決まり:
- 会社の登録があればそれだけを使う。暗号が解けない・形が違う時は AiCredentialUnusable（共通の鍵に逃げない）。
- 会社の文脈（RLS）が合っていないと登録があっても0件に見えるので、読む関数は同じ SQL で文脈を確かめ、違えば RuntimeError。
- 鍵も、外の応答の本文も、例外の文・ログ・戻り値に入れない。
確定（commit）は呼び手がする。
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime
from typing import NamedTuple

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import encryption, gemini_route
from app.services.ai_assignment import get_ai_assignment, lock_tenant_ai, tenant_uses_provider

logger = logging.getLogger(__name__)

PROVIDER_GEMINI = "gemini"
PROVIDER_OPENAI = "openai"
# 表の CHECK の写し。
PROVIDERS: frozenset[str] = frozenset({PROVIDER_GEMINI, PROVIDER_OPENAI})

OPENAI_MODELS_URL = "https://api.openai.com/v1/models/"

# 確かめの時間の上限（秒）。画面の待ち25秒より短くする。
VERIFY_TOTAL_SECONDS = 20
VERIFY_ROUTE_SECONDS = 8

VERIFY_OK = "ok"
VERIFY_KEY_REJECTED = "key_rejected"
VERIFY_MODEL_UNAVAILABLE = "model_unavailable"
VERIFY_UNREACHABLE = "verify_unreachable"

# 空白を含まない印字可の ASCII（0x21〜0x7E）。合わない値を HTTP の見出しに入れると道具の例外の文に鍵が出る。
_KEY_RE = re.compile(r"[\x21-\x7E]{20,512}")

_TRANSLATION_JOB_KEY = "translation_inbound"


class InvalidKeyFormat(ValueError):
    """鍵の形が違う。文に入力値は入れない。"""


class AiCredentialUnusable(Exception):
    """登録はあるが使えない（暗号が解けない・形が違う）。"""


class AiCredentialInUse(Exception):
    """今の担当が使っている鍵は消せない（openai は共通の鍵が無い）。"""


class AiCredentialStatus(NamedTuple):
    hint: str | None  # 末尾4字。読めない登録は None
    verified_at: datetime
    updated_at: datetime


def normalize_key(raw: str) -> str:
    """前後の空白と改行を除いて、形が合う時だけ返す。"""
    key = raw.strip()
    if _KEY_RE.fullmatch(key) is None:
        raise InvalidKeyFormat("invalid key format")
    return key


def _decrypt_key(ciphertext: str) -> str:
    try:
        key = encryption.decrypt(ciphertext)
    except Exception as exc:  # noqa: BLE001 - 復号の失敗の理由は種類だけ残す
        logger.warning("[ai_credentials] stored key unusable: kind=%s", type(exc).__name__)
        key = None
    if key is None or _KEY_RE.fullmatch(key) is None:
        raise AiCredentialUnusable()
    return key


# 文脈の確かめと読み取りを同じ SQL にする。行が無くても context_ok の1行は必ず返る。
_SELECT_KEYS_SQL = """
    SELECT COALESCE(current_setting('app.tenant_id', true) = CAST(:tenant_text AS TEXT), FALSE) AS context_ok,
           c.provider, c.api_key_encrypted, c.verified_at, c.updated_at
      FROM (SELECT 1) AS one
      LEFT JOIN public.tenant_ai_credentials c ON c.tenant_id = :tenant_id
"""


async def _rows_of(db: AsyncSession, tenant_id: int) -> list:
    safe_id = int(tenant_id)
    rows = (await db.execute(text(_SELECT_KEYS_SQL), {"tenant_id": safe_id, "tenant_text": str(safe_id)})).all()
    if not rows or rows[0][0] is not True:
        raise RuntimeError("tenant context is not set for tenant_ai_credentials")
    return [row for row in rows if row[1] is not None]


_SELECT_TENANTS_SQL = """
    SELECT COALESCE(current_setting('app.is_operator', true) = 'true', FALSE) AS context_ok,
           c.tenant_id, c.provider
      FROM (SELECT 1) AS one
      LEFT JOIN public.tenant_ai_credentials c ON TRUE
"""


async def credential_tenants(db: AsyncSession) -> dict[int, frozenset[str]]:
    """スーパー管理の画面用。会社ごとに登録がある AI の名前だけ（鍵も末尾4字も読まない）。運営の文脈が要る。"""
    rows = (await db.execute(text(_SELECT_TENANTS_SQL))).all()
    if not rows or rows[0][0] is not True:
        raise RuntimeError("operator context is not set for tenant_ai_credentials")
    out: dict[int, set[str]] = {}
    for row in rows:
        if row[1] is not None:
            out.setdefault(row[1], set()).add(row[2])
    return {tenant_id: frozenset(providers) for tenant_id, providers in out.items()}


_IS_REGISTERED_SQL = """
    SELECT COALESCE(current_setting('app.is_operator', true) = 'true'
                    OR current_setting('app.tenant_id', true) = CAST(:tenant_text AS TEXT), FALSE) AS context_ok,
           EXISTS (SELECT 1 FROM public.tenant_ai_credentials
                    WHERE tenant_id = :tenant_id AND provider = :provider) AS registered
"""


async def is_registered(db: AsyncSession, tenant_id: int, provider: str) -> bool:
    """会社の鍵の登録があるか（鍵の列は読まない）。運営の文脈か、その会社の文脈が要る。違えば RuntimeError。"""
    safe_id = int(tenant_id)
    params = {"tenant_id": safe_id, "tenant_text": str(safe_id), "provider": provider}
    row = (await db.execute(text(_IS_REGISTERED_SQL), params)).first()
    if row is None or row[0] is not True:
        raise RuntimeError("tenant or operator context is not set for tenant_ai_credentials")
    return bool(row[1])


async def get_tenant_api_key(db: AsyncSession, tenant_id: int, provider: str) -> str | None:
    """会社の鍵。登録が無ければ None。文脈が違えば RuntimeError。使えなければ AiCredentialUnusable。"""
    for row in await _rows_of(db, tenant_id):
        if row[1] == provider:
            return _decrypt_key(row[2])
    return None


async def list_status(db: AsyncSession, tenant_id: int) -> dict[str, AiCredentialStatus]:
    """登録がある AI ごとの末尾4字・確かめた時刻・更新日時。鍵の値は返さない。"""
    out: dict[str, AiCredentialStatus] = {}
    for row in await _rows_of(db, tenant_id):
        try:
            hint: str | None = _decrypt_key(row[2])[-4:]
        except AiCredentialUnusable:
            hint = None
        out[row[1]] = AiCredentialStatus(hint=hint, verified_at=row[3], updated_at=row[4])
    return out


_UPSERT_SQL = """
    INSERT INTO public.tenant_ai_credentials
        (tenant_id, provider, api_key_encrypted, verified_at, updated_by)
    VALUES (:tenant_id, :provider, :encrypted, now(), :user_id)
    ON CONFLICT (tenant_id, provider) DO UPDATE
       SET api_key_encrypted = EXCLUDED.api_key_encrypted,
           verified_at = now(),
           updated_by = EXCLUDED.updated_by,
           updated_at = now()
"""


async def save_key(db: AsyncSession, tenant_id: int, provider: str, key: str, user_id: int | None) -> None:
    """確かめの通った鍵を暗号化して保存する（呼び手が先に verify_key する）。"""
    encrypted = encryption.encrypt(normalize_key(key))
    await db.execute(
        text(_UPSERT_SQL),
        {"tenant_id": int(tenant_id), "provider": provider, "encrypted": encrypted, "user_id": user_id},
    )


_LOCK_KEY_SQL = """
    SELECT api_key_encrypted FROM public.tenant_ai_credentials
     WHERE tenant_id = :tenant_id AND provider = :provider
       FOR UPDATE
"""


async def mark_verified(db: AsyncSession, tenant_id: int, provider: str, verified_key: str) -> None:
    """保存済みの鍵の確かめが通った時刻を書く。

    今の鍵が確かめた鍵と同じ時だけ書く（確かめの間に差し替わった鍵には書かない）。
    """
    params = {"tenant_id": int(tenant_id), "provider": provider}
    row = (await db.execute(text(_LOCK_KEY_SQL), params)).first()
    if row is None:
        return
    try:
        current = _decrypt_key(row[0])
    except AiCredentialUnusable:
        return
    if current != verified_key:
        return
    await db.execute(
        text(
            "UPDATE public.tenant_ai_credentials SET verified_at = now()"
            " WHERE tenant_id = :tenant_id AND provider = :provider"
        ),
        {"tenant_id": int(tenant_id), "provider": provider},
    )


async def delete_key(db: AsyncSession, tenant_id: int, provider: str) -> bool:
    """消した時 True。openai を使用中の会社の openai の鍵は AiCredentialInUse。"""
    # 担当の切り替えと同じ錠を最初に取る（「openai なのに鍵が無い」を作らない）
    await lock_tenant_ai(db, tenant_id)
    if provider == PROVIDER_OPENAI and await tenant_uses_provider(db, tenant_id, PROVIDER_OPENAI):
        raise AiCredentialInUse()
    result = await db.execute(
        text(
            "DELETE FROM public.tenant_ai_credentials"
            " WHERE tenant_id = :tenant_id AND provider = :provider RETURNING provider"
        ),
        {"tenant_id": int(tenant_id), "provider": provider},
    )
    return result.first() is not None


_FIRST_GEMINI_CHOICE_SQL = """
    SELECT model FROM public.ai_job_choices
     WHERE job_key = :job_key AND provider = 'gemini'
     ORDER BY id LIMIT 1
"""


_FIRST_OPENAI_CHOICE_SQL = """
    SELECT model FROM public.ai_job_choices
     WHERE job_key = :job_key AND provider = 'openai'
     ORDER BY id LIMIT 1
"""


async def gemini_verify_model(db: AsyncSession, tenant_id: int) -> str:
    """確かめに使う Gemini のモデル1つ。会社の受信の和訳の担当、gemini でなければ全社の担当。

    全社の担当も gemini でない時は、選択肢の表の受信の和訳の Gemini の1つ。
    """
    for scope in (tenant_id, None):
        assignment = await get_ai_assignment(db, _TRANSLATION_JOB_KEY, scope)
        if assignment.provider == PROVIDER_GEMINI:
            return assignment.model
    row = (await db.execute(text(_FIRST_GEMINI_CHOICE_SQL), {"job_key": _TRANSLATION_JOB_KEY})).first()
    if row is None:
        raise LookupError("no gemini choice for translation_inbound")
    return str(row[0])


# ---------------------------------------------------------------------------
# 外の失敗の読み分け（例外の種類と状態の番号・理由の名前だけを見る）
# ---------------------------------------------------------------------------

GEMINI_KEY_REJECTED = "key_rejected"
GEMINI_QUOTA = "quota"
GEMINI_MODEL_NOT_FOUND = "model_not_found"
GEMINI_TIMEOUT = "timeout"
GEMINI_OTHER = "other"


def classify_gemini_error(exc: BaseException) -> str:
    """Gemini の呼び出しの失敗を決まった理由にする。呼び手は例外の文を外へ出さない。"""
    from google.genai import errors as genai_errors

    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        if code in (401, 403):
            return GEMINI_KEY_REJECTED
        if code == 400:
            detail = f"{getattr(exc, 'message', '')} {getattr(exc, 'details', '')}"
            if "API_KEY_INVALID" in detail or "API key not valid" in detail:
                return GEMINI_KEY_REJECTED
        if code == 404:
            return GEMINI_MODEL_NOT_FOUND
        if code == 429:
            return GEMINI_QUOTA
        return GEMINI_OTHER
    # つながらない（接続の時間切れを含む）は時間切れに数えない
    if gemini_route.is_route_unreachable(exc):
        return GEMINI_OTHER
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException)):
        return GEMINI_TIMEOUT
    return GEMINI_OTHER


# ---------------------------------------------------------------------------
# 鍵の確かめ（文を作らない。費用も使用の記録も出ない）
# ---------------------------------------------------------------------------


async def _get_model(route: str, key: str, model: str) -> None:
    # Client は消えると接続を閉じる（google-genai）。呼び出しが終わるまで変数に持つ
    client = gemini_route.build_client(route, key)
    await asyncio.wait_for(client.aio.models.get(model=model), VERIFY_ROUTE_SECONDS)


async def _verify_gemini(key: str, model: str) -> str:
    route = gemini_route.first_route()
    for attempt in (1, 2):
        try:
            await _get_model(route, key, model)
            return VERIFY_OK
        except Exception as exc:  # noqa: BLE001 - 理由は種類と状態の番号だけにする
            logger.warning(
                "[ai_credentials] verify failed: kind=%s code=%s", type(exc).__name__, getattr(exc, "code", None)
            )
            if attempt == 1 and gemini_route.should_switch(exc):
                route = gemini_route.other_route(route)
                continue
            reason = classify_gemini_error(exc)
        if reason == GEMINI_KEY_REJECTED:
            return VERIFY_KEY_REJECTED
        if reason == GEMINI_MODEL_NOT_FOUND:
            return VERIFY_MODEL_UNAVAILABLE
        return VERIFY_UNREACHABLE
    return VERIFY_UNREACHABLE


async def openai_verify_model(db: AsyncSession, tenant_id: int) -> str:
    """確かめに使う OpenAI のモデル1つ。会社の受信の和訳の担当が openai ならそれ、違えば選択肢の表の1つ。"""
    assignment = await get_ai_assignment(db, _TRANSLATION_JOB_KEY, tenant_id)
    if assignment.provider == PROVIDER_OPENAI:
        return assignment.model
    params = {"job_key": _TRANSLATION_JOB_KEY}
    row = (await db.execute(text(_FIRST_OPENAI_CHOICE_SQL), params)).first()
    if row is None:
        raise LookupError("no openai choice for translation_inbound")
    return str(row[0])


async def verify_model(db: AsyncSession, tenant_id: int, provider: str) -> str:
    if provider == PROVIDER_OPENAI:
        return await openai_verify_model(db, tenant_id)
    return await gemini_verify_model(db, tenant_id)


async def _verify_openai(key: str, model: str) -> str:
    """モデルが見えるかだけを見る（文を作らない）。リダイレクトは追わない。"""
    try:
        async with httpx.AsyncClient(timeout=VERIFY_ROUTE_SECONDS, follow_redirects=False) as client:
            response = await asyncio.wait_for(
                client.get(f"{OPENAI_MODELS_URL}{model}", headers={"Authorization": f"Bearer {key}"}),
                VERIFY_ROUTE_SECONDS,
            )
    except Exception as exc:  # noqa: BLE001 - 理由は種類だけにする（例外の文に鍵が出ることがある）
        logger.warning("[ai_credentials] verify failed: kind=%s", type(exc).__name__)
        return VERIFY_UNREACHABLE
    if response.status_code == 200:
        return VERIFY_OK
    logger.warning("[ai_credentials] verify failed: status=%s", response.status_code)
    if response.status_code == 401:
        return VERIFY_KEY_REJECTED
    if response.status_code in (403, 404):
        return VERIFY_MODEL_UNAVAILABLE
    return VERIFY_UNREACHABLE


async def verify_key(provider: str, key: str, model: str) -> str:
    """鍵でモデルが見えるかを確かめる。戻りは ok・key_rejected・model_unavailable・verify_unreachable の4つ。

    モデル名は呼び手が verify_model で先に読む（確かめの間は取引を閉じておくため）。
    """
    if provider not in PROVIDERS:
        raise ValueError("unsupported provider")
    verify = _verify_openai if provider == PROVIDER_OPENAI else _verify_gemini
    try:
        return await asyncio.wait_for(verify(key, model), VERIFY_TOTAL_SECONDS)
    except (TimeoutError, asyncio.TimeoutError):
        return VERIFY_UNREACHABLE


__all__ = [
    "AiCredentialInUse",
    "PROVIDER_OPENAI",
    "credential_tenants",
    "openai_verify_model",
    "verify_model",
    "AiCredentialStatus",
    "AiCredentialUnusable",
    "InvalidKeyFormat",
    "PROVIDERS",
    "PROVIDER_GEMINI",
    "classify_gemini_error",
    "delete_key",
    "gemini_verify_model",
    "get_tenant_api_key",
    "is_registered",
    "list_status",
    "mark_verified",
    "normalize_key",
    "save_key",
    "verify_key",
]
