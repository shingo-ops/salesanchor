"""OpenAI の API（Responses）で訳す（docs/handoff/ai-tenant-accounts/design.md §4-3）。会社の鍵でだけ動く。

決まり:
- 必ず store=false を送る（既定は保存あり）。道具は渡さない。リダイレクトは追わない。
- 鍵・本文・応答の本文は、ログにも例外の文にも出さない。外の失敗は種類と状態の番号だけで読み分ける。
- DB には触らない。呼び手が取引を閉じてから呼ぶ。
"""

from __future__ import annotations

import asyncio
import json
import logging

import httpx

from app.services.translation_errors import TranslationFailure, openai_failure
from app.services.translation_prompts import compose

logger = logging.getLogger(__name__)

RESPONSES_URL = "https://api.openai.com/v1/responses"
# 月額 ChatGPT の訳す時間（secretary-codex の TRANSLATE_TIMEOUT_MS）と同じ
TIMEOUT_SECONDS = 40
# 考える分を含む。足りずに途切れた答えは失敗にする
MAX_OUTPUT_TOKENS = 16_000
_SCHEMA_NAME = "translation"


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _usage(body: dict) -> dict:
    """使用量を容器の答えと同じ欄の名前にする。OpenAI の output_tokens は考える分を含むので引く。"""
    usage = body.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    in_details = usage.get("input_tokens_details")
    out_details = usage.get("output_tokens_details")
    cached = _count(in_details.get("cached_tokens")) if isinstance(in_details, dict) else None
    reasoning = _count(out_details.get("reasoning_tokens")) if isinstance(out_details, dict) else None
    output = _count(usage.get("output_tokens"))
    if output is not None and reasoning is not None:
        output = max(0, output - reasoning)
    return {
        "input_tokens": _count(usage.get("input_tokens")),
        "cached_input_tokens": cached,
        "output_tokens": output,
        "reasoning_output_tokens": reasoning,
    }


def _output_text(body: object) -> str:
    """答えの文。途切れ（completed でない）・断り（refusal）・文が無い答えは ValueError。"""
    if not isinstance(body, dict) or body.get("status") != "completed":
        raise ValueError("not completed")
    parts: list[str] = []
    for item in body["output"]:
        if item.get("type") != "message":
            continue
        for content in item["content"]:
            if content.get("type") == "refusal":
                raise ValueError("refusal")
            if content.get("type") == "output_text":
                parts.append(content["text"])
    if not parts:
        raise ValueError("no output text")
    return "".join(parts)


def _is_insufficient_quota(response: httpx.Response) -> bool:
    try:
        error = response.json()["error"]
        return "insufficient_quota" in (error.get("code"), error.get("type"))
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def _status_failure(response: httpx.Response) -> str:
    status = response.status_code
    if status in (401, 403):
        return "auth"
    if status == 429:
        return "insufficient_quota" if _is_insufficient_quota(response) else "rate_limited"
    if status >= 500:
        return "unreachable"
    return "client_error"  # そのほかの 4xx と、追わないリダイレクト


async def _post(api_key: str, body: dict) -> httpx.Response:
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False) as client:
        return await client.post(RESPONSES_URL, json=body, headers={"Authorization": f"Bearer {api_key}"})


async def translate(api_key: str, model: str, prompt: str) -> dict:
    """1回だけ頼む。戻りは容器の答えと同じ形 {"translation": {...}, "usage": {...}}。失敗は TranslationFailure。"""
    body = {
        "model": model,
        "input": prompt,
        "store": False,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "text": {
            "format": {
                "type": "json_schema",
                "name": _SCHEMA_NAME,
                "strict": True,
                "schema": compose.answer_schema(),
            }
        },
    }
    kind: str | None = None
    response: httpx.Response | None = None
    try:
        response = await asyncio.wait_for(_post(api_key, body), TIMEOUT_SECONDS)
    except (httpx.ConnectError, httpx.ConnectTimeout):
        kind = "unreachable"
    except (httpx.TimeoutException, TimeoutError, asyncio.TimeoutError):
        kind = "timeout"
    except Exception as exc:  # noqa: BLE001 - 道具の例外の文には鍵が出ることがある。種類だけ残す
        logger.warning("[openai_translate] request failed: kind=%s", type(exc).__name__)
        kind = "unreachable"
    if response is not None and response.status_code != 200:
        kind = _status_failure(response)
    # except の外で上げる（例外の連なりに鍵と応答の文を残さない）
    if kind is not None:
        logger.warning(
            "[openai_translate] failed: kind=%s status=%s",
            kind, None if response is None else response.status_code,
        )
        raise openai_failure(kind)

    failure: TranslationFailure | None = None
    answer: dict | None = None
    try:
        payload = response.json()
        translation = json.loads(_output_text(payload))
        answer = {"translation": translation, "usage": _usage(payload)}
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        logger.warning("[openai_translate] unreadable answer: kind=%s", type(exc).__name__)
        failure = openai_failure("unreadable")
    if failure is not None:
        raise failure
    return answer


__all__ = ["MAX_OUTPUT_TOKENS", "RESPONSES_URL", "TIMEOUT_SECONDS", "translate"]
