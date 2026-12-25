"""受信箱の翻訳の失敗を画面へ返す合図と番号の正本（design.md §3-3 の表）。

画面の対応表（frontend/src/pages/inbox/translationError.ts）と、この下の合図の文字列を試験が突き合わせる。
合図でない文字列をこのファイルに `translation_` で始めて書かないこと。
"""

from __future__ import annotations

from fastapi import HTTPException

BUSY = "translation_busy"
TIMEOUT = "translation_timeout"
NOT_READY = "translation_not_ready"
TOO_LONG = "translation_too_long"
FAILED = "translation_failed"
BUDGET_EXCEEDED = "translation_budget_exceeded"
# 会社が登録した鍵の失敗（docs/handoff/ai-tenant-accounts/design.md §4-3）
KEY_REJECTED = "translation_key_rejected"
QUOTA = "translation_quota"

STATUS_BY_CODE: dict[str, int] = {
    BUSY: 503,
    TIMEOUT: 504,
    NOT_READY: 503,
    TOO_LONG: 413,
    FAILED: 502,
    BUDGET_EXCEEDED: 429,
    KEY_REJECTED: 503,
    QUOTA: 503,
}

# 容器の失敗の理由 → 合図。ここに無い理由は FAILED。
_CODE_BY_REASON: dict[str, str] = {
    "busy": BUSY,
    "timeout": TIMEOUT,
    "auth_failed": NOT_READY,
    "not_ready": NOT_READY,
    "too_long": TOO_LONG,
    "key_rejected": KEY_REJECTED,
    "quota": QUOTA,
}

# 使用の記録の error_code にそのまま使う理由。ほかは "other"（値は増やさない）。
_LEDGER_REASONS = frozenset({"busy", "timeout", "auth_failed", "not_ready", "unreadable", "tool_used"})
# 理由の名前が記録の値と違うもの（表の値は増やさない）
_LEDGER_CODE_BY_REASON = {"key_rejected": "auth_failed", "quota": "rate_limited"}

# 裏の和訳を送り直す理由（混み合い・時間切れ・準備前だけ。ログイン切れは送り直さない）
RETRYABLE_REASONS = frozenset({"busy", "timeout", "not_ready"})


class TranslationFailure(Exception):
    """翻訳の失敗。reason は容器の失敗の理由（too_long を含む）。code は画面への合図。"""

    def __init__(self, reason: str, *, ledger_code: str | None = None) -> None:
        self.reason = reason
        self.code = _CODE_BY_REASON.get(reason, FAILED)
        # 使用の記録の error_code。渡さなければ理由から決める
        self.ledger_code = ledger_code or ledger_error_code(reason)
        # 裏の和訳で、この失敗の前に保存できた訳の数（message_translator が入れる）
        self.saved_count = 0
        super().__init__(reason)

    @property
    def retryable(self) -> bool:
        return self.reason in RETRYABLE_REASONS


# 会社の鍵の OpenAI の API の失敗（docs/handoff/ai-tenant-accounts/design.md §4-3 の表）
# 起きたこと: (理由, 使用の記録の error_code)
_OPENAI_FAILURES: dict[str, tuple[str, str]] = {
    "no_key": ("not_ready", "not_ready"),
    "unusable_key": ("key_rejected", "auth_failed"),
    "auth": ("key_rejected", "auth_failed"),  # 401・403
    "insufficient_quota": ("quota", "rate_limited"),  # 429（残高不足）
    "rate_limited": ("busy", "rate_limited"),  # 429（それ以外）
    "timeout": ("timeout", "timeout"),
    "unreachable": ("not_ready", "http_error"),  # つながらない・5xx
    "unreadable": ("failed", "unreadable"),  # 断り・途切れ・読めない答え
    "client_error": ("failed", "http_error"),  # そのほかの 4xx
}


def openai_failure(kind: str) -> TranslationFailure:
    reason, ledger_code = _OPENAI_FAILURES[kind]
    return TranslationFailure(reason, ledger_code=ledger_code)


class UnsupportedLanguage(ValueError):
    """担当が ChatGPT の会社で、日本語・英語以外の訳す先が来た。容器を呼ばずに 400。"""


def ledger_error_code(reason: str) -> str:
    if reason in _LEDGER_CODE_BY_REASON:
        return _LEDGER_CODE_BY_REASON[reason]
    return reason if reason in _LEDGER_REASONS else "other"


def http_error(code: str) -> HTTPException:
    return HTTPException(status_code=STATUS_BY_CODE[code], detail={"code": code})


def unsupported_language_error() -> HTTPException:
    return HTTPException(status_code=400, detail={"code": "unsupported_language"})


__all__ = [
    "BUDGET_EXCEEDED",
    "BUSY",
    "FAILED",
    "KEY_REJECTED",
    "NOT_READY",
    "QUOTA",
    "RETRYABLE_REASONS",
    "STATUS_BY_CODE",
    "TIMEOUT",
    "TOO_LONG",
    "TranslationFailure",
    "UnsupportedLanguage",
    "http_error",
    "ledger_error_code",
    "openai_failure",
    "unsupported_language_error",
]
