"""app.log_redaction の試験（docs/handoff/httpx-webhook-log-redact/design.md §7 の K1〜K3）。"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

from app.log_redaction import install_webhook_log_redaction, redact_webhook_token

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_FAKE_TOKEN = "fake-token-abcdefghijklmnopqrstuvwxyz0123"

_CELERY_SCRIPT = f"""
import logging
import sys

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(message)s")

import app.celery_app

assert "app.services.discord_webhook_sender" not in sys.modules
logging.getLogger("httpx").info("HTTP Request: POST %s", "https://discord.com/api/webhooks/123/" + "{_FAKE_TOKEN}")
"""


def test_celery_entrypoint_redacts_webhook_token() -> None:
    result = subprocess.run(
        [sys.executable, "-c", _CELERY_SCRIPT],
        cwd=_BACKEND_DIR,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    output = result.stdout + result.stderr
    assert _FAKE_TOKEN not in output
    assert output.count("/webhooks/123/***") == 1


def test_redact_webhook_token_both_url_forms() -> None:
    plain = redact_webhook_token(f"https://discord.com/api/webhooks/123/{_FAKE_TOKEN}")
    versioned = redact_webhook_token(f"https://discord.com/api/v10/webhooks/123/{_FAKE_TOKEN}?wait=true")

    assert plain == "https://discord.com/api/webhooks/123/***"
    assert versioned == "https://discord.com/api/v10/webhooks/123/***?wait=true"


def test_install_twice_keeps_same_factory() -> None:
    install_webhook_log_redaction()
    first = logging.getLogRecordFactory()
    install_webhook_log_redaction()

    assert logging.getLogRecordFactory() is first
