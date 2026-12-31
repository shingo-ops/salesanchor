"""記録（logging）に出る URL の鍵を伏せる（ADR-159・ADR-1095）。

httpx / httpcore は送った URL を INFO で記録する。Webhook の URL は後ろ半分が鍵なので、
記録を作る時点（LogRecordFactory）で `/webhooks/<番号>/***` に置き換える。
Meta の呼び出しのように問い合わせ欄に鍵が入る URL は、決まった欄の値だけを `***` にする。
各係の入口（API・ゲートウェイ・celery）で install_webhook_log_redaction() を呼ぶ。何度呼んでも 1 回だけ入る。
"""
from __future__ import annotations

import logging
import re
from typing import Any

_WEBHOOK_URL_TOKEN = re.compile(r"(/webhooks/[^/\s]+/)[^/?\s\"]+")
# 欄の名前が一致するものだけ（`?` か `&` の直後）
_SECRET_QUERY_VALUE = re.compile(
    r"([?&](?:access_token|client_secret|fb_exchange_token|input_token|appsecret_proof|code)=)[^&#\s\"']+"
)
_REDACTED_LOGGER_PREFIXES = ("httpx", "httpcore")


def redact_webhook_token(message: str) -> str:
    return _WEBHOOK_URL_TOKEN.sub(r"\1***", message)


def redact_secret_query(message: str) -> str:
    return _SECRET_QUERY_VALUE.sub(r"\1***", message)


def install_webhook_log_redaction() -> None:
    """httpx / httpcore（子 logger を含む）の記録に出る URL の鍵（webhook の token・問い合わせ欄）を伏せる。

    logger に付けた Filter は子 logger の記録に効かないため、記録の生成時（LogRecordFactory）に処理する。
    二重に装着しないよう目印属性で判定する。
    """
    previous = logging.getLogRecordFactory()
    if getattr(previous, "_redacts_webhook_token", False):
        return

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        if record.name.startswith(_REDACTED_LOGGER_PREFIXES):
            # 不正な log 呼び出し（引数の個数違い等）で呼び出し元に例外を投げない。失敗時は記録を変えない
            try:
                message = record.getMessage()
                redacted = redact_secret_query(redact_webhook_token(message))
                if redacted != message:
                    record.msg = redacted
                    record.args = ()
            except Exception:
                pass
        return record

    factory._redacts_webhook_token = True  # type: ignore[attr-defined]
    logging.setLogRecordFactory(factory)
