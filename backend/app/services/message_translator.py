from __future__ import annotations

"""
ADR-110: 会話ログ翻訳サブシステム — コアサービス。

ADR-088 基盤を拡張:
  - グロッサリ適用（専門用語・商品名・スラング の正確な訳 / 原語保持）
  - 確信度スコアリング（0–1）
  - AI の担当（ADR-1058）: 担当の表を会社の番号で読み、Gemini の会社は Gemini、ChatGPT の会社は容器に頼み、
    OpenAI の会社は会社の鍵で OpenAI の API に頼む（ADR-1096）
      受信の和訳 = translation_inbound
                   低確信度 / 長文 → translation_inbound_escalation の担当が違えば取り直す（Gemini の会社だけ）
      送信の英訳 = translation_outbound
  - 送信下訳の生成（保存・表示のみ。送信はしない）
  - 冪等: DB キャッシュヒットで API 呼ばない
"""

import json
import logging
import os
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import AsyncIterator, NamedTuple, Sequence

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import ai_credentials, codex_agent, gemini_route, openai_translate
from app.services.ai_assignment import AiAssignment, get_ai_assignment
from app.services.gemini_extraction_svc import _safe_error_message
from app.services.llm_budget import (
    BILLED_TO_PLATFORM,
    BILLED_TO_TENANT,
    BudgetStatus,
    UsageCounts,
    check_budget,
    record_cost,
    record_usage_event,
    record_usage_isolated,
    reset_monthly_if_needed,
    usage_counts_from,
)
from app.services.llm_errors import (
    LLMConfigError,
    LLMParseError,
)
from app.services.translation_errors import (
    TranslationFailure,
    UnsupportedLanguage,
    ledger_error_code,
    openai_failure,
)
from app.services.translation_glossary import GlossaryEntry, format_glossary_for_prompt, load_glossary
from app.services.translation_prompts import compose

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config (env override 可能。モデルは担当の表から読む。ADR-1058)
# ---------------------------------------------------------------------------

CONF_THRESHOLD_RECEIVE: float = float(
    os.getenv("TRANSLATION_CONFIDENCE_THRESHOLD_RECEIVE", "0.70")
)
CONF_THRESHOLD_SEND: float = float(
    os.getenv("TRANSLATION_CONFIDENCE_THRESHOLD_SEND", "0.85")
)
# 長文エスカレート閾値（受信のみ）
_LONG_TEXT_CHARS: int = int(os.getenv("TRANSLATION_LONG_TEXT_CHARS", "800"))


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FlaggedTerm:
    """低確信度の語句。"""
    term: str
    reason: str


@dataclass(frozen=True)
class TranslationResult:
    """translate_inbound() / generate_outbound_draft() の戻り値。"""

    translated_text: str
    cached: bool
    engine: str
    confidence: float             # 0.0–1.0
    original_language: str | None  # 判定言語 "en", "zh", etc.
    flagged_terms: list[FlaggedTerm]


@dataclass(frozen=True)
class InboundLanguageSignals:
    """受信文の簡易言語シグナル。"""

    has_kana: bool
    has_latin_word: bool


_KANA_RE = re.compile(r"[\u3040-\u309F\u30A0-\u30FF]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]{2,}")


def _ensure_api_key() -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise LLMConfigError("GEMINI_API_KEY が未設定です。翻訳機能は無効化されます。")
    return key


def detect_inbound_language(text: str) -> InboundLanguageSignals:
    """受信文の簡易シグナルを返す。

    - has_kana: ひらがな / カタカナを含む
    - has_latin_word: 2文字以上のラテン単語を含む
    """
    normalized = text or ""
    return InboundLanguageSignals(
        has_kana=bool(_KANA_RE.search(normalized)),
        has_latin_word=bool(_LATIN_WORD_RE.search(normalized)),
    )


def infer_original_language(text: str) -> str | None:
    """受信文の原文言語コードを推定して返す。

    ensure_inbound_translations の判定と一致させる:
      - ひらがな/カタカナ含む → 'ja'
      - ラテン単語含む（かな無し） → 'en'（ヒューリスティック）
      - どちらも不明 → None（多数決で「不明」扱い）

    INSERT 時点で呼ぶためだけの純粋関数。DB アクセスなし。
    """
    sig = detect_inbound_language(text)
    if sig.has_kana:
        return "ja"
    if sig.has_latin_word:
        return "en"
    return None


# ---------------------------------------------------------------------------
# あやしい語の読み書きと、受信の訳に印を出すかの判定
# ---------------------------------------------------------------------------


def _dump_flagged_terms(flagged_terms: Sequence[FlaggedTerm]) -> str:
    """あやしい語の並びを DB に入れる文字にする。語が無ければ空の並び。"""
    return json.dumps([{"term": f.term, "reason": f.reason} for f in flagged_terms])


def load_flagged_terms(value: object) -> list[FlaggedTerm]:
    """DB の flagged_terms を読む。文字でも並びでも受ける。空・壊れた形は語なし。"""
    if isinstance(value, (str, bytes)):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    if not isinstance(value, list):
        return []
    terms: list[FlaggedTerm] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        term, reason = item.get("term"), item.get("reason")
        if isinstance(term, str) and term:
            terms.append(FlaggedTerm(term=term, reason=reason if isinstance(reason, str) else ""))
    return terms


class InboundTranslationMark(NamedTuple):
    needs_review: bool
    flagged_terms: list[dict[str, str]]


def inbound_translation_mark(
    confidence: float | None, flagged_terms: Sequence[FlaggedTerm]
) -> InboundTranslationMark:
    """受信の訳に印を出すかを決める。自信が受信の基準値より低いか、あやしい語があれば出す。"""
    # 列は real なので、保存した 0.70 は 0.69999999 で返る。丸めてから比べる（基準値と同じ数は印を出さない）
    score = round(confidence, 6) if confidence is not None else 1.0
    return InboundTranslationMark(
        needs_review=score < CONF_THRESHOLD_RECEIVE or bool(flagged_terms),
        flagged_terms=[{"term": f.term, "reason": f.reason} for f in flagged_terms],
    )


# ---------------------------------------------------------------------------
# DB cache (inbound translations)
# ---------------------------------------------------------------------------


async def _get_cached_translation(
    db: AsyncSession,
    table_ref: str,
    message_id: str,
    target_language: str,
) -> tuple[str, float | None, str | None, list[FlaggedTerm]] | None:
    """キャッシュ済み翻訳を返す。(translated_text, confidence, original_language, flagged_terms) or None."""
    result = await db.execute(
        text(
            f"SELECT translated_text, confidence, original_language, flagged_terms "
            f"FROM {table_ref} "
            "WHERE message_id = :message_id AND target_language = :target_language"
        ),
        {"message_id": message_id, "target_language": target_language},
    )
    row = result.first()
    if row:
        return str(row[0]), row[1], row[2], load_flagged_terms(row[3])
    return None


async def _save_translation(
    db: AsyncSession,
    table_ref: str,
    tenant_id: int,
    message_id: str,
    target_language: str,
    translated_text: str,
    engine: str,
    confidence: float,
    original_language: str | None,
    flagged_terms: Sequence[FlaggedTerm],
) -> None:
    """翻訳結果を DB キャッシュに保存 (ON CONFLICT で冪等)。"""
    await db.execute(
        text(
            f"INSERT INTO {table_ref} "
            "(tenant_id, message_id, target_language, translated_text, engine, confidence, original_language, "
            " flagged_terms) "
            "VALUES (:tenant_id, :message_id, :target_language, :translated_text, :engine, :confidence, "
            "        :original_language, :flagged_terms) "
            "ON CONFLICT (message_id, target_language) DO UPDATE "
            "SET tenant_id = :tenant_id, translated_text = :translated_text, engine = :engine, "
            "    confidence = :confidence, original_language = :original_language, flagged_terms = :flagged_terms"
        ),
        {
            "tenant_id": tenant_id,
            "message_id": message_id,
            "target_language": target_language,
            "translated_text": translated_text,
            "engine": engine,
            "confidence": confidence,
            "original_language": original_language,
            "flagged_terms": _dump_flagged_terms(flagged_terms),
        },
    )


# ---------------------------------------------------------------------------
# Outbound draft DB ops
# ---------------------------------------------------------------------------


async def save_outbound_draft(
    db: AsyncSession,
    drafts_table_ref: str,
    tenant_id: int,
    lead_id: int | None,
    original_text: str,
    draft_text: str,
    confidence: float,
    flagged_terms: list[FlaggedTerm],
    model: str,
) -> int:
    """送信下訳を DB に保存して draft_id を返す。"""
    result = await db.execute(
        text(
            f"INSERT INTO {drafts_table_ref} "
            "(tenant_id, lead_id, original_text, draft_text, confidence, flagged_terms, model) "
            "VALUES (:tenant_id, :lead_id, :original_text, :draft_text, "
            "        :confidence, :flagged_terms, :model) "
            "RETURNING id"
        ),
        {
            "tenant_id": tenant_id,
            "lead_id": lead_id,
            "original_text": original_text,
            "draft_text": draft_text,
            "confidence": confidence,
            "flagged_terms": _dump_flagged_terms(flagged_terms),
            "model": model,
        },
    )
    row = result.first()
    if row is None:
        raise RuntimeError("INSERT ... RETURNING が行を返しませんでした（DB 障害の可能性）")
    return int(row[0])


async def confirm_outbound_draft(
    db: AsyncSession,
    drafts_table_ref: str,
    draft_id: int,
    tenant_id: int,
    final_text: str,
) -> bool:
    """送信下訳を「人が確認済み」にマーク。

    Returns True if updated, False if not found.
    確認済みの draft は再確認不可（confirmed_at IS NULL チェック）。
    """
    result = await db.execute(
        text(
            f"UPDATE {drafts_table_ref} "
            "SET confirmed_at = NOW(), final_text = :final_text "
            "WHERE id = :draft_id AND tenant_id = :tenant_id AND confirmed_at IS NULL "
            "RETURNING id"
        ),
        {"draft_id": draft_id, "tenant_id": tenant_id, "final_text": final_text},
    )
    return result.first() is not None


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------


def _build_inbound_prompt(
    message_text: str,
    target_language: str,
    glossary_entries: Sequence[GlossaryEntry],
) -> str:
    """受信メッセージ翻訳プロンプト。グロッサリ注入 + structured JSON 出力。"""
    glossary_block = format_glossary_for_prompt(glossary_entries)
    lang_label = "Japanese" if target_language == "ja" else target_language

    parts = [
        "You are a professional translator specializing in e-commerce and trading card games (TCG).",
        f"Translate the following message to {lang_label}.",
        "Preserve the tone and nuance of the original.",
    ]
    if glossary_block:
        parts.append("")
        parts.append(glossary_block)

    parts += [
        "",
        "Respond ONLY with a JSON object in exactly this format (no markdown, no extra text):",
        '{"translated_text": "...", "confidence": 0.95, "original_language": "en", "flagged_terms": []}',
        "",
        "Rules:",
        '- "confidence": float 0.0-1.0 (how confident you are in the translation accuracy)',
        '- "original_language": ISO 639-1 code of the detected source language (e.g. "en", "zh", "ko")',
        '- "flagged_terms": list of {"term": "...", "reason": "..."} for terms you are uncertain about',
        "",
        "Message to translate:",
        message_text,
    ]
    return "\n".join(parts)


def _build_outbound_prompt(
    draft_text: str,
    target_language: str,
    glossary_entries: Sequence[GlossaryEntry],
) -> str:
    """送信英訳プロンプト（担当者の日本語下書き → 相手言語）。"""
    glossary_block = format_glossary_for_prompt(glossary_entries)
    lang_label = "English" if target_language == "en" else target_language

    parts = [
        "You are a professional business translator for a Japanese TCG (trading card game) exporter.",
        f"Translate the following Japanese message to {lang_label} for sending to an overseas buyer.",
        "Maintain professional business tone. Be precise with product names and technical terms.",
    ]
    if glossary_block:
        parts.append("")
        parts.append(glossary_block)

    parts += [
        "",
        "Respond ONLY with a JSON object in exactly this format (no markdown, no extra text):",
        '{"translated_text": "...", "confidence": 0.95, "flagged_terms": []}',
        "",
        "Rules:",
        '- "confidence": float 0.0-1.0 (how confident you are in the translation quality)',
        '- "flagged_terms": list of {"term": "...", "reason": "..."} for ambiguous or uncertain terms',
        "  (include any terms where you had to make a judgment call or are unsure of context)",
        "",
        "Japanese message to translate:",
        draft_text,
    ]
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Gemini API call
# ---------------------------------------------------------------------------


def _company_key_failure(exc: BaseException) -> TranslationFailure:
    """会社の鍵の Gemini の失敗を、画面への合図と使用の記録の値にする（例外の文は持ち出さない）。"""
    reason = ai_credentials.classify_gemini_error(exc)
    if reason in (ai_credentials.GEMINI_KEY_REJECTED, ai_credentials.GEMINI_QUOTA):
        return TranslationFailure(reason)
    ledger_code = "timeout" if reason == ai_credentials.GEMINI_TIMEOUT else "http_error"
    return TranslationFailure("failed", ledger_code=ledger_code)


async def _call_gemini(
    prompt: str,
    model_name: str,
    api_key: str | None = None,
) -> tuple[str, int, int, UsageCounts]:
    """Gemini API を呼び出してテキストと token 使用量を返す。

    api_key は会社の鍵。渡した時は共通の鍵を見ず、失敗は TranslationFailure にする
    （ログは例外の種類と状態の番号だけ。文にも例外の連なりにも応答の本文と鍵を残さない）。

    Returns:
        (response_text, input_tokens, output_tokens, usage_counts)
    """
    if api_key is None:
        _ensure_api_key()
    from google.genai import types as genai_types

    failure: TranslationFailure | None = None
    try:
        response = await gemini_route.agenerate_content_routed(
            model=model_name,
            contents=prompt,
            config=genai_types.GenerateContentConfig(temperature=0.1),
            **({} if api_key is None else {"api_key": api_key}),
        )
        text_payload = getattr(response, "text", "") or ""
    except Exception as exc:
        if api_key is None:
            logger.exception(
                "[message_translator] Gemini call failed (model=%s): %s", model_name, _safe_error_message(exc)
            )
            raise LLMParseError(f"Gemini API 呼び出し失敗: {exc}") from exc
        logger.warning(
            "[message_translator] Gemini call failed with company key (model=%s): kind=%s code=%s",
            model_name, type(exc).__name__, getattr(exc, "code", None),
        )
        failure = _company_key_failure(exc)
    # except の外で上げる（例外の連なりに応答の文を残さない）
    if failure is not None:
        raise failure

    if not text_payload:
        if api_key is not None:
            raise TranslationFailure("failed", ledger_code="unreadable")
        raise LLMParseError("Gemini 応答が空でした")

    usage = getattr(response, "usage_metadata", None)
    counts = usage_counts_from(usage)
    input_tokens = counts.prompt_tokens or 0
    output_tokens = (counts.candidates_tokens or 0) + (counts.thoughts_tokens or 0)
    return text_payload.strip(), input_tokens, output_tokens, counts


def _parse_translation_response(
    response_text: str,
    *,
    log_raw: bool = True,
) -> tuple[str, float, str | None, list[FlaggedTerm]]:
    """Gemini JSON レスポンスをパース。

    Returns: (translated_text, confidence, original_language, flagged_terms)
    log_raw は会社の鍵の時 False（応答の本文をログに書かない）。
    """
    try:
        raw = response_text.strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError) as exc:
        if log_raw:
            logger.warning("[message_translator] JSON parse failed: %s / raw=%r", exc, response_text[:200])
        else:
            logger.warning("[message_translator] JSON parse failed: %s", type(exc).__name__)
        return response_text.strip(), 0.5, None, []

    translated_text = str(data.get("translated_text", "")).strip()
    if not translated_text:
        raise LLMParseError("翻訳結果が空でした")

    confidence_raw = data.get("confidence", 0.8)
    try:
        confidence = float(confidence_raw)
        confidence = max(0.0, min(1.0, confidence))
    except (TypeError, ValueError):
        confidence = 0.8

    original_language = data.get("original_language")
    if original_language:
        original_language = str(original_language).strip().lower()[:10]

    flagged_raw = data.get("flagged_terms", [])
    flagged_terms: list[FlaggedTerm] = []
    if isinstance(flagged_raw, list):
        for item in flagged_raw:
            if isinstance(item, dict):
                term = str(item.get("term", "")).strip()
                reason = str(item.get("reason", "")).strip()
                if term:
                    flagged_terms.append(FlaggedTerm(term=term, reason=reason))

    return translated_text, confidence, original_language, flagged_terms


# ---------------------------------------------------------------------------
# 会社の鍵の Gemini（docs/handoff/ai-tenant-accounts/design.md §4-2）
# 予算を見ない・足さない。成功も失敗も使用の記録に1行（別の取引・billed_to=tenant・費用は空）。
# ---------------------------------------------------------------------------


async def _record_company_usage(
    tenant_id: int,
    *,
    purpose: str,
    model: str,
    source_ref: str | None,
    counts: UsageCounts,
    error_code: str | None,
) -> None:
    await record_usage_isolated(
        purpose=purpose,
        model=model,
        sdk="google-genai",
        counts=counts,
        outcome="ok" if error_code is None else "failed",
        error_code=error_code,
        tenant_id=tenant_id,
        source_ref=source_ref,
        billed_to=BILLED_TO_TENANT,
    )


async def _load_company_key(
    db: AsyncSession, tenant_id: int, *, purpose: str, model: str, source_ref: str | None
) -> str | None:
    """会社の Gemini の鍵を1回だけ読む（commit の後は会社の文脈が外れるので、値を持って回す）。

    登録が無ければ None。使えない登録は失敗にする（共通の鍵に逃げない）。
    """
    try:
        return await ai_credentials.get_tenant_api_key(db, tenant_id, ai_credentials.PROVIDER_GEMINI)
    except ai_credentials.AiCredentialUnusable:
        failure = TranslationFailure("key_rejected")
    await _record_company_usage(
        tenant_id, purpose=purpose, model=model, source_ref=source_ref,
        counts=UsageCounts(), error_code=ledger_error_code(failure.reason),
    )
    raise failure


@asynccontextmanager
async def _outside_transaction(db: AsyncSession, tenant_id: int) -> AsyncIterator[None]:
    """取引を閉じてから外を呼ぶ。出る時は（失敗でも）会社の文脈を張り直す。"""
    from app.auth.dependencies import reset_tenant_context  # noqa: PLC0415

    try:
        await db.commit()
        yield
    finally:
        await reset_tenant_context(db, tenant_id)


def _should_escalate(message_text: str, confidence: float, escalation: AiAssignment, model: str) -> bool:
    """受信の和訳を取り直すか（低確信度か長文で、取り直しの担当が別の Gemini のモデル）。"""
    return (
        (confidence < CONF_THRESHOLD_RECEIVE or len(message_text) > _LONG_TEXT_CHARS)
        and escalation.provider == _GEMINI
        and escalation.model != model
    )


async def _company_translate(
    tenant_id: int,
    api_key: str,
    prompt: str,
    model: str,
    *,
    purpose: str,
    source_ref: str | None,
) -> tuple[str, float, str | None, list[FlaggedTerm]]:
    counts = UsageCounts()
    try:
        response_text, _, _, counts = await _call_gemini(prompt, model, api_key)
        try:
            parsed = _parse_translation_response(response_text, log_raw=False)
        except (LLMParseError, AttributeError, TypeError, ValueError):
            parsed = None
        if parsed is None:
            raise TranslationFailure("failed", ledger_code="unreadable")
    except TranslationFailure as exc:
        await _record_company_usage(
            tenant_id, purpose=purpose, model=model, source_ref=source_ref,
            counts=counts, error_code=exc.ledger_code,
        )
        raise
    await _record_company_usage(
        tenant_id, purpose=purpose, model=model, source_ref=source_ref, counts=counts, error_code=None
    )
    return parsed


# ---------------------------------------------------------------------------
# 外の AI に頼む道: ChatGPT の容器（design.md §3-3）と、会社の鍵の OpenAI の API（ai-tenant-accounts §4-3）
# ---------------------------------------------------------------------------

_GEMINI = "gemini"
_CODEX = "codex"
_OPENAI = "openai"
_CODEX_SDK = "codex-cli"
_OPENAI_SDK = "openai-rest"
# 容器に渡す順番待ちの上限（秒）と、こちらの待ち（秒）。画面からと裏の和訳で違う。
_SCREEN_WAIT = (20, 70.0)
_BACKGROUND_WAIT = (5, 55.0)
_MAX_AGENT_BODY_BYTES = 64 * 1024
# 英訳の時に渡す相手の直近の文
_CUSTOMER_MESSAGE_LIMIT = 3
_CUSTOMER_MESSAGE_MAX_CHARS = 2000


def _codex_language(target_language: str) -> str:
    """"ja-JP" のような形は前の部分で見る。日本語・英語以外は容器を呼ばずに断る。"""
    primary = re.split(r"[-_]", target_language.strip().lower(), maxsplit=1)[0]
    if primary not in ("ja", "en"):
        raise UnsupportedLanguage(target_language)
    return primary


def _require_known_provider(assignment: AiAssignment) -> None:
    if assignment.provider not in (_GEMINI, _CODEX, _OPENAI):
        raise TranslationFailure("not_ready")


def _parse_agent_translation(body: object) -> tuple[str, float, str | None, list[FlaggedTerm], UsageCounts]:
    """容器の 200 の答えを読む。形が違えば unreadable（生の文を訳として返さない）。"""
    try:
        if not isinstance(body, dict):
            raise TranslationFailure("unreadable")
        answer = body["translation"]
        translated_text = answer["translated_text"]
        if not isinstance(translated_text, str) or not translated_text.strip():
            raise TranslationFailure("unreadable")
        confidence = max(0.0, min(1.0, float(answer["confidence"])))
        original_language = answer["original_language"]
        if not isinstance(original_language, str):
            raise TranslationFailure("unreadable")
        flagged_terms = [
            FlaggedTerm(term=str(item["term"]).strip(), reason=str(item["reason"]).strip())
            for item in answer["flagged_terms"]
            if str(item["term"]).strip()
        ]
        usage = body.get("usage") or {}
        counts = UsageCounts(
            prompt_tokens=usage.get("input_tokens"),
            cached_content_tokens=usage.get("cached_input_tokens"),
            candidates_tokens=usage.get("output_tokens"),
            thoughts_tokens=usage.get("reasoning_output_tokens"),
        )
    except (AttributeError, KeyError, TypeError, ValueError):
        raise TranslationFailure("unreadable") from None
    return (
        translated_text.strip(),
        confidence,
        original_language.strip().lower()[:10] or None,
        flagged_terms,
        counts,
    )


async def _request_agent(
    assignment: AiAssignment, payload: dict, *, background: bool, billed: dict[str, str]
) -> tuple[str, float, str | None, list[FlaggedTerm], UsageCounts]:
    """容器に頼む。billed["to"] に、この1回を誰のアカウントで動かしたかを入れる（頼む前は platform のまま）。"""
    max_wait_seconds, timeout_seconds = _BACKGROUND_WAIT if background else _SCREEN_WAIT
    body = json.dumps({**payload, "max_wait_seconds": max_wait_seconds}, ensure_ascii=False).encode("utf-8")
    if len(body) > _MAX_AGENT_BODY_BYTES:
        raise TranslationFailure("too_long")
    url = codex_agent.agent_url(assignment.provider)
    if url is None:
        raise TranslationFailure("not_ready")
    try:
        answer = await codex_agent.post_to_agent(url, "/translate", body, timeout_seconds)
    except codex_agent.AgentCallError as exc:
        billed["to"] = codex_agent.billed_to_for(exc.account)
        raise TranslationFailure(exc.reason) from None
    account = codex_agent.account_of(answer)
    billed["to"] = codex_agent.billed_to_for(account)
    if account is None:
        # 会社の番号を付けて頼んだのに、どのアカウントで動いたか分からない答えは使わない
        raise TranslationFailure("not_ready")
    return _parse_agent_translation(answer)


async def _request_openai(
    api_key: str, model: str, payload: dict
) -> tuple[str, float, str | None, list[FlaggedTerm], UsageCounts]:
    if len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) > _MAX_AGENT_BODY_BYTES:
        raise TranslationFailure("too_long")
    prompt = compose.compose_translation(
        direction=payload["direction"],
        target_language=payload["target_language"],
        text=payload["text"],
        glossary=payload["glossary"],
        customer_messages=payload["customer_messages"],
    )
    answer = await openai_translate.translate(api_key, model, prompt)
    try:
        return _parse_agent_translation(answer)
    except TranslationFailure:
        pass
    # except の外で上げる（例外の連なりに答えを残さない）
    raise openai_failure("unreadable")


async def _load_openai_key(
    db: AsyncSession, tenant_id: int, *, purpose: str, model: str, source_ref: str | None
) -> str:
    """会社の OpenAI の鍵を commit の前に1回だけ読む。無い・使えない時は記録して失敗（共通の鍵は無い）。"""
    try:
        key = await ai_credentials.get_tenant_api_key(db, tenant_id, ai_credentials.PROVIDER_OPENAI)
        failure = openai_failure("no_key") if key is None else None
    except ai_credentials.AiCredentialUnusable:
        key, failure = None, openai_failure("unusable_key")
    if failure is None:
        return key
    await record_usage_isolated(
        purpose=purpose, model=model, sdk=_OPENAI_SDK, counts=UsageCounts(), outcome="failed",
        error_code=failure.ledger_code, tenant_id=tenant_id, source_ref=source_ref,
        billed_to=BILLED_TO_TENANT,
    )
    raise failure


async def _external_translate(
    db: AsyncSession,
    tenant_id: int,
    assignment: AiAssignment,
    *,
    purpose: str,
    source_ref: str | None,
    text_in: str,
    target_language: str,
    direction: str,
    glossary: Sequence[GlossaryEntry],
    customer_messages: list[str],
    background: bool,
) -> tuple[str, float, str | None, list[FlaggedTerm]]:
    """容器（codex）か OpenAI の API に1回頼む。読むものは呼び手が先に全部読んでおく（ここで取引を閉じ、待つ間は開かない）。

    成功も失敗も使用の記録に1行（別の取引・費用は空）。返る時は会社の文脈を張り直してある。
    """
    from app.auth.dependencies import reset_tenant_context  # noqa: PLC0415

    api_key: str | None = None
    if assignment.provider == _OPENAI:
        api_key = await _load_openai_key(
            db, tenant_id, purpose=purpose, model=assignment.model, source_ref=source_ref
        )
    payload = {
        "text": text_in,
        "target_language": target_language,
        "direction": direction,
        "model": assignment.model,
        "glossary": format_glossary_for_prompt(glossary),
        "customer_messages": customer_messages,
    }
    if api_key is None:
        # 会社の番号はログイン中の会社（呼び手が受け取った tenant_id）だけ。容器が会社のログインか共通かを選ぶ
        payload["tenant_id"] = tenant_id
    await db.commit()
    failure: TranslationFailure | None = None
    billed = {"to": BILLED_TO_PLATFORM if api_key is None else BILLED_TO_TENANT}
    try:
        if api_key is None:
            answer = await _request_agent(assignment, payload, background=background, billed=billed)
        else:
            answer = await _request_openai(api_key, assignment.model, payload)
        translated_text, confidence, original_language, flagged_terms, counts = answer
    except TranslationFailure as exc:
        failure, counts = exc, UsageCounts()
    await record_usage_isolated(
        purpose=purpose,
        model=assignment.model,
        sdk=_CODEX_SDK if api_key is None else _OPENAI_SDK,
        counts=counts,
        outcome="ok" if failure is None else "failed",
        error_code=None if failure is None else failure.ledger_code,
        tenant_id=tenant_id,
        source_ref=source_ref,
        billed_to=billed["to"],
    )
    await reset_tenant_context(db, tenant_id)
    if failure is not None:
        raise failure
    return translated_text, confidence, original_language, flagged_terms


async def _recent_customer_messages(db: AsyncSession, tenant_id: int, lead_id: int) -> list[str]:
    """同じ相手の受信から新しい順に3通（手の記録・消した文・本文の無い文を除く）を、古い順で返す。

    合計 2,000 字に収まらない時は古い文から外す。
    """
    from app.auth.dependencies import tenant_table_ref  # noqa: PLC0415

    meta_t = tenant_table_ref(db, tenant_id, "meta_messages")
    result = await db.execute(
        text(
            f"SELECT message_text FROM {meta_t} "
            "WHERE lead_id = :lead_id AND tenant_id = :tenant_id AND direction = 'inbound' "
            "  AND is_manual IS NOT TRUE AND deleted_at IS NULL "
            "  AND message_text IS NOT NULL AND btrim(message_text) <> '' "
            "ORDER BY created_at DESC, id DESC LIMIT :limit"
        ),
        {"lead_id": lead_id, "tenant_id": tenant_id, "limit": _CUSTOMER_MESSAGE_LIMIT},
    )
    messages = [str(row[0]) for row in result.fetchall()]  # 新しい順
    while messages and sum(len(m) for m in messages) > _CUSTOMER_MESSAGE_MAX_CHARS:
        messages.pop()
    return list(reversed(messages))


# ---------------------------------------------------------------------------
# Main entry points
# ---------------------------------------------------------------------------


def _cached_result(
    cached: tuple[str, float | None, str | None, list[FlaggedTerm]],
    original_language_override: str | None,
) -> TranslationResult:
    translated_text, confidence, original_language, flagged_terms = cached
    if original_language_override is not None:
        original_language = original_language_override
    return TranslationResult(
        translated_text=translated_text,
        cached=True,
        engine="cached",
        confidence=confidence if confidence is not None else 1.0,
        original_language=original_language,
        flagged_terms=flagged_terms,
    )


async def translate_inbound(
    db: AsyncSession,
    tenant_id: int,
    table_ref: str,
    message_id: str,
    message_text: str,
    target_language: str = "ja",
    original_language_override: str | None = None,
    *,
    direction: str = "inbound",
    background: bool = False,
) -> TranslationResult:
    """受信メッセージを和訳する。

    キャッシュヒットなら AI を呼ばない（冪等）。
    Gemini の会社は、低確信度または長文なら取り直しの担当にエスカレート。

    Args:
        table_ref: tenant-prefixed message_translations table
        message_id: meta_messages.message_id（キャッシュキー）
        direction: 保存済みの行の向き（inbound / outbound）。容器の指示文を選ぶ（ChatGPT の会社だけ）
        background: 裏の和訳なら True（容器の待ちが短い。ChatGPT の会社だけ）
    """
    # 1. DB キャッシュ確認
    cached = await _get_cached_translation(db, table_ref, message_id, target_language)
    if cached is not None:
        logger.info("[translator] cache hit: message_id=%s lang=%s", message_id, target_language)
        return _cached_result(cached, original_language_override)

    assignment = await get_ai_assignment(db, "translation_inbound", tenant_id)
    _require_known_provider(assignment)

    if assignment.provider in (_CODEX, _OPENAI):
        return await _translate_inbound_external(
            db, tenant_id, assignment, table_ref, message_id, message_text, target_language,
            original_language_override, direction=direction, background=background,
        )

    escalation = await get_ai_assignment(db, "translation_inbound_escalation", tenant_id)

    # 2. グロッサリロード
    glossary = await load_glossary(db, tenant_id, language_pair="en->ja")

    # 3. 初回呼び出し: 安いモデル
    model = assignment.model
    company_key = await _load_company_key(
        db, tenant_id, purpose="translation_inbound", model=model, source_ref=message_id
    )
    prompt = _build_inbound_prompt(message_text, target_language, glossary)
    if company_key is not None:
        # 読むものは全部読んだ。取引を閉じてから呼び、返ったら会社の文脈を張り直す（取り直しも同じ）
        async with _outside_transaction(db, tenant_id):
            translated_text, confidence, original_language, flagged_terms = await _company_translate(
                tenant_id, company_key, prompt, model, purpose="translation_inbound", source_ref=message_id
            )
            if _should_escalate(message_text, confidence, escalation, model):
                logger.info(
                    "[translator] escalate to %s (conf=%.2f): message_id=%s",
                    escalation.model, confidence, message_id,
                )
                t2, c2, ol2, ft2 = await _company_translate(
                    tenant_id, company_key,
                    _build_inbound_prompt(message_text, target_language, glossary), escalation.model,
                    purpose="translation_inbound_escalation", source_ref=message_id,
                )
                if c2 > confidence:
                    translated_text, confidence, original_language, flagged_terms = t2, c2, ol2, ft2
                    model = escalation.model
    else:
        await reset_monthly_if_needed(db, tenant_id)
        budget_status = await check_budget(db, tenant_id)
        if budget_status in (BudgetStatus.HARD_STOP, BudgetStatus.NO_BUDGET_ROW):
            raise BudgetExceededError(budget_status)

        response_text, in_tokens, out_tokens, counts = await _call_gemini(prompt, model)
        await record_cost(db, tenant_id, in_tokens, out_tokens, model=model)
        await record_usage_event(
            db, purpose="translation_inbound", model=model, sdk="google-genai",
            counts=counts, tenant_id=tenant_id, source_ref=message_id,
        )

        translated_text, confidence, original_language, flagged_terms = _parse_translation_response(
            response_text
        )

    # 4. エスカレート: 低確信度 or 長文（会社の鍵の取り直しは上で済んでいる）
    if company_key is None and _should_escalate(message_text, confidence, escalation, model):
        logger.info(
            "[translator] escalate to %s (conf=%.2f): message_id=%s",
            escalation.model, confidence, message_id,
        )
        if await check_budget(db, tenant_id) not in (BudgetStatus.HARD_STOP, BudgetStatus.NO_BUDGET_ROW):
            prompt2 = _build_inbound_prompt(message_text, target_language, glossary)
            resp2, in2, out2, counts2 = await _call_gemini(prompt2, escalation.model)
            await record_cost(db, tenant_id, in2, out2, model=escalation.model)
            await record_usage_event(
                db, purpose="translation_inbound_escalation", model=escalation.model,
                sdk="google-genai", counts=counts2, tenant_id=tenant_id,
                source_ref=message_id,
            )
            t2, c2, ol2, ft2 = _parse_translation_response(resp2)
            if c2 > confidence:
                translated_text, confidence, original_language, flagged_terms = t2, c2, ol2, ft2
                model = escalation.model

    # 5. DB キャッシュ保存
    effective_original_language = original_language_override or original_language
    await _save_translation(
        db, table_ref, tenant_id, message_id, target_language,
        translated_text, model, confidence, effective_original_language, flagged_terms,
    )
    from app.auth.dependencies import reset_tenant_context  # noqa: PLC0415
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5

    logger.info(
        "[translator] inbound done: message_id=%s conf=%.2f model=%s",
        message_id, confidence, model,
    )
    return TranslationResult(
        translated_text=translated_text,
        cached=False,
        engine=model,
        confidence=confidence,
        original_language=effective_original_language,
        flagged_terms=flagged_terms,
    )


async def _translate_inbound_external(
    db: AsyncSession,
    tenant_id: int,
    assignment: AiAssignment,
    table_ref: str,
    message_id: str,
    message_text: str,
    target_language: str,
    original_language_override: str | None,
    *,
    direction: str,
    background: bool,
) -> TranslationResult:
    language = _codex_language(target_language)
    if language != target_language:
        cached = await _get_cached_translation(db, table_ref, message_id, language)
        if cached is not None:
            return _cached_result(cached, original_language_override)
    glossary = await load_glossary(db, tenant_id, language_pair="en->ja")
    translated_text, confidence, original_language, flagged_terms = await _external_translate(
        db,
        tenant_id,
        assignment,
        purpose="translation_inbound",
        source_ref=f"{message_id}:{language}",
        text_in=message_text,
        target_language=language,
        direction="outbound" if direction == "outbound" else "inbound",
        glossary=glossary,
        customer_messages=[],
        background=background,
    )
    effective_original_language = original_language_override or original_language
    await _save_translation(
        db, table_ref, tenant_id, message_id, language,
        translated_text, assignment.model, confidence, effective_original_language, flagged_terms,
    )
    from app.auth.dependencies import reset_tenant_context  # noqa: PLC0415
    await db.commit()
    await reset_tenant_context(db, tenant_id)
    logger.info(
        "[translator] inbound done: message_id=%s conf=%.2f model=%s",
        message_id, confidence, assignment.model,
    )
    return TranslationResult(
        translated_text=translated_text,
        cached=False,
        engine=assignment.model,
        confidence=confidence,
        original_language=effective_original_language,
        flagged_terms=flagged_terms,
    )


async def ensure_inbound_translations(
    db: AsyncSession,
    tenant_id: int,
    table_ref: str,
    message_id: str,
    message_text: str,
) -> dict[str, TranslationResult]:
    """受信文の必要翻訳を確実に揃える。

    ルール:
      - かなあり / 英単語なし: ja 原文扱いで en を作る
      - かなあり / 英単語あり: ja 扱いで ja + en を作る
      - かななし: まず ja を翻訳し、Gemini 判定が en でなければ en も作る
    """
    signals = detect_inbound_language(message_text)
    results: dict[str, TranslationResult] = {}

    async def _translate(target_language: str, override: str | None) -> TranslationResult:
        try:
            result = await translate_inbound(
                db=db,
                tenant_id=tenant_id,
                table_ref=table_ref,
                message_id=message_id,
                message_text=message_text,
                target_language=target_language,
                original_language_override=override,
                background=True,
            )
        except TranslationFailure as exc:
            exc.saved_count = len(results)
            raise
        results[target_language] = result
        return result

    if signals.has_kana and not signals.has_latin_word:
        await _translate("en", "ja")
        return results

    if signals.has_kana and signals.has_latin_word:
        await _translate("ja", "ja")
        await _translate("en", "ja")
        return results

    ja_result = await _translate("ja", None)
    if (ja_result.original_language or "").strip().lower() != "en":
        await _translate("en", None)

    return results


async def generate_outbound_draft(
    db: AsyncSession,
    tenant_id: int,
    drafts_table_ref: str,
    lead_id: int | None,
    draft_text: str,
    target_language: str = "en",
) -> tuple[int, TranslationResult]:
    """担当者の日本語下書きを相手言語の下訳に変換して保存。

    送信はしない。draft_id と TranslationResult を返す。
    モデルは担当の表の translation_outbound。

    Returns:
        (draft_id, TranslationResult)
    """
    assignment = await get_ai_assignment(db, "translation_outbound", tenant_id)
    _require_known_provider(assignment)
    model = assignment.model
    source_ref = str(lead_id) if lead_id is not None else None

    if assignment.provider in (_CODEX, _OPENAI):
        language = _codex_language(target_language)
        glossary = await load_glossary(db, tenant_id, language_pair="ja->en")
        # 相手の文を渡すのは英訳の時だけ。読むものは commit の前に全部読む
        customer_messages: list[str] = []
        if language == "en" and lead_id is not None:
            customer_messages = await _recent_customer_messages(db, tenant_id, lead_id)
        translated_text, confidence, _, flagged_terms = await _external_translate(
            db,
            tenant_id,
            assignment,
            purpose="translation_outbound",
            source_ref=source_ref,
            text_in=draft_text,
            target_language=language,
            direction="outbound",
            glossary=glossary,
            customer_messages=customer_messages,
            background=False,
        )
    else:
        glossary = await load_glossary(db, tenant_id, language_pair="ja->en")
        company_key = await _load_company_key(
            db, tenant_id, purpose="translation_outbound", model=model, source_ref=source_ref
        )
        prompt = _build_outbound_prompt(draft_text, target_language, glossary)
        if company_key is not None:
            async with _outside_transaction(db, tenant_id):
                translated_text, confidence, _, flagged_terms = await _company_translate(
                    tenant_id, company_key, prompt, model,
                    purpose="translation_outbound", source_ref=source_ref,
                )
        else:
            await reset_monthly_if_needed(db, tenant_id)
            budget_status = await check_budget(db, tenant_id)
            if budget_status in (BudgetStatus.HARD_STOP, BudgetStatus.NO_BUDGET_ROW):
                raise BudgetExceededError(budget_status)

            response_text, in_tokens, out_tokens, counts = await _call_gemini(prompt, model)
            await record_cost(db, tenant_id, in_tokens, out_tokens, model=model)
            await record_usage_event(
                db, purpose="translation_outbound", model=model, sdk="google-genai",
                counts=counts, tenant_id=tenant_id, source_ref=source_ref,
            )

            translated_text, confidence, _, flagged_terms = _parse_translation_response(
                response_text
            )

    draft_id = await save_outbound_draft(
        db=db,
        drafts_table_ref=drafts_table_ref,
        tenant_id=tenant_id,
        lead_id=lead_id,
        original_text=draft_text,
        draft_text=translated_text,
        confidence=confidence,
        flagged_terms=flagged_terms,
        model=model,
    )
    from app.auth.dependencies import reset_tenant_context  # noqa: PLC0415
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072

    logger.info(
        "[translator] outbound draft: draft_id=%s conf=%.2f model=%s",
        draft_id, confidence, model,
    )
    return draft_id, TranslationResult(
        translated_text=translated_text,
        cached=False,
        engine=model,
        confidence=confidence,
        original_language="ja",
        flagged_terms=flagged_terms,
    )


# ---------------------------------------------------------------------------
# ADR-088 互換: translate_message（既存呼び出し元向け）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LegacyTranslationResult:
    """ADR-088 互換戻り値。"""
    translated_text: str
    cached: bool
    engine: str
    needs_review: bool
    flagged_terms: list[dict[str, str]]


async def translate_message(
    db: AsyncSession,
    tenant_id: int,
    table_ref: str,
    message_id: str,
    message_text: str,
    target_language: str,
    direction: str = "inbound",
) -> LegacyTranslationResult:
    """ADR-088 互換エントリポイント。leads.py から呼ばれる。translate_inbound() に委譲。"""
    result = await translate_inbound(
        db=db,
        tenant_id=tenant_id,
        table_ref=table_ref,
        message_id=message_id,
        message_text=message_text,
        target_language=target_language,
        direction=direction,
    )
    mark = inbound_translation_mark(result.confidence, result.flagged_terms)
    return LegacyTranslationResult(
        translated_text=result.translated_text,
        cached=result.cached,
        engine=result.engine,
        needs_review=mark.needs_review,
        flagged_terms=mark.flagged_terms,
    )


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------


class BudgetExceededError(Exception):
    def __init__(self, status: BudgetStatus) -> None:
        self.status = status
        super().__init__(f"LLM budget exceeded: {status.value}")


__all__ = [
    "BudgetExceededError",
    "CONF_THRESHOLD_RECEIVE",
    "CONF_THRESHOLD_SEND",
    "FlaggedTerm",
    "InboundTranslationMark",
    "LegacyTranslationResult",
    "TranslationResult",
    "confirm_outbound_draft",
    "generate_outbound_draft",
    "inbound_translation_mark",
    "load_flagged_terms",
    "translate_inbound",
    "translate_message",
]
