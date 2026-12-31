"""app.log_redaction の試験（docs/handoff/httpx-webhook-log-redact/design.md §7 の K1〜K3）。"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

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


_SECRET_KEYS = ("access_token", "client_secret", "fb_exchange_token", "input_token", "appsecret_proof", "code")


@pytest.mark.parametrize("key", _SECRET_KEYS)
def test_k8_httpx_record_hides_secret_query_value(key, caplog) -> None:
    install_webhook_log_redaction()
    url = f"https://graph.facebook.com/v19.0/x?fields=id,name&{key}={_FAKE_TOKEN}&limit=5"
    with caplog.at_level(logging.INFO, logger="httpx"):
        logging.getLogger("httpx").info('HTTP Request: %s %s "%s"', "GET", url, "HTTP/1.1 200 OK")
    message = caplog.records[-1].getMessage()
    assert _FAKE_TOKEN not in message
    assert f"?fields=id,name&{key}=***&limit=5 " in message


def test_k8_first_query_field_and_other_fields_untouched(caplog) -> None:
    install_webhook_log_redaction()
    secret_first = f"https://graph.facebook.com/debug_token?input_token={_FAKE_TOKEN}&access_token=1%7Ctest-secret"
    plain = "https://example.invalid/a?postcode=1500001&error_code=190&my_access_token_id=7&grant_type=fb_exchange_token"
    with caplog.at_level(logging.INFO, logger="httpx"):
        logging.getLogger("httpx").info("HTTP Request: GET %s", secret_first)
        logging.getLogger("httpx").info("HTTP Request: GET %s", plain)
    first, second = [r.getMessage() for r in caplog.records[-2:]]
    assert first == "HTTP Request: GET https://graph.facebook.com/debug_token?input_token=***&access_token=***"
    assert second == f"HTTP Request: GET {plain}"
