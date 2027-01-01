"""
ADR-1004: llm_usage_events 台帳への記録 — message_translator の3経路。

purpose の内訳:
  - translation_inbound: translate_inbound() の初回呼び出し
  - translation_inbound_escalation: 低確信度/長文でのエスカレート呼び出し
  - translation_outbound: generate_outbound_draft()

record_cost（tenant_llm_budgets 加算、既存動作は変えない）の隣で
record_usage_event を1回ずつ呼ぶことを検証する。
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.services import message_translator
from app.services.llm_budget import BudgetStatus
from app.services.message_translator import (
    generate_outbound_draft,
    translate_inbound,
)
from tests.test_message_translator import (
    ESCALATION_MODEL,
    RECEIVE_MODEL,
    SEND_MODEL,
    _install_fake_genai,
    _make_gemini_json_response,
    fake_assignment,
    stop_fake_genai,
)


@pytest.fixture(autouse=True)
def assignments(monkeypatch):
    monkeypatch.setattr(message_translator, "get_ai_assignment", fake_assignment)


@pytest.fixture(autouse=True)
def no_company_key(monkeypatch):
    """会社の鍵は未登録（模擬の DB。鍵の読み取りは本物の PostgreSQL の試験で確かめる）。"""
    monkeypatch.setattr(message_translator.ai_credentials, "get_tenant_api_key", AsyncMock(return_value=None))


@pytest.fixture(autouse=True)
def reset_genai_cache():
    stop_fake_genai()
    yield
    stop_fake_genai()


@pytest.mark.asyncio
async def test_translate_inbound_records_usage_event_with_message_id():
    db = AsyncMock()
    fake_resp = _make_gemini_json_response("テスト翻訳", confidence=0.95, original_language="en")
    _install_fake_genai(fake_resp)

    with patch.object(
        message_translator, "_get_cached_translation", new_callable=AsyncMock, return_value=None,
    ), patch(
        "app.services.message_translator.load_terms_block", new_callable=AsyncMock, return_value="",
    ), patch(
        "app.services.message_translator.reset_monthly_if_needed", new_callable=AsyncMock,
    ), patch(
        "app.services.message_translator.check_budget",
        new_callable=AsyncMock, return_value=BudgetStatus.UNDER,
    ), patch(
        "app.services.message_translator.record_cost", new_callable=AsyncMock,
    ), patch(
        "app.services.message_translator.record_usage_event", new_callable=AsyncMock,
    ) as mock_usage_event, patch.object(
        message_translator, "_save_translation", new_callable=AsyncMock,
    ), patch(
        "app.services.message_translator._ensure_api_key", return_value="fake-key",
    ):
        await translate_inbound(
            db=db, tenant_id=1, table_ref="tenant_001.message_translations",
            message_id="mid_ledger_1", message_text="Good morning", target_language="ja",
        )

    # 高確信度 (0.95) & 短文 → エスカレートなし → translation_inbound のみ1回
    mock_usage_event.assert_awaited_once()
    _, kwargs = mock_usage_event.call_args
    assert kwargs["purpose"] == "translation_inbound"
    assert kwargs["model"] == RECEIVE_MODEL
    assert kwargs["sdk"] == "google-genai"
    assert kwargs["tenant_id"] == 1
    assert kwargs["source_ref"] == "mid_ledger_1"
    assert kwargs["counts"].prompt_tokens == 100


@pytest.mark.asyncio
async def test_translate_inbound_escalation_records_second_usage_event():
    db = AsyncMock()
    # 取り直しは、担当の表の取り直しのモデルが受信と違う時だけ起きる
    # 低確信度で1回目 → エスカレート判定発火
    low_conf_resp = _make_gemini_json_response("下訳", confidence=0.10, original_language="en")
    escalated_resp = _make_gemini_json_response("上訳", confidence=0.95, original_language="en")
    genai = _install_fake_genai(low_conf_resp)
    genai.side_effect = [low_conf_resp, escalated_resp]

    with patch.object(
        message_translator, "_get_cached_translation", new_callable=AsyncMock, return_value=None,
    ), patch(
        "app.services.message_translator.load_terms_block", new_callable=AsyncMock, return_value="",
    ), patch(
        "app.services.message_translator.reset_monthly_if_needed", new_callable=AsyncMock,
    ), patch(
        "app.services.message_translator.check_budget",
        new_callable=AsyncMock, return_value=BudgetStatus.UNDER,
    ), patch(
        "app.services.message_translator.record_cost", new_callable=AsyncMock,
    ), patch(
        "app.services.message_translator.record_usage_event", new_callable=AsyncMock,
    ) as mock_usage_event, patch.object(
        message_translator, "_save_translation", new_callable=AsyncMock,
    ), patch(
        "app.services.message_translator._ensure_api_key", return_value="fake-key",
    ):
        await translate_inbound(
            db=db, tenant_id=1, table_ref="tenant_001.message_translations",
            message_id="mid_ledger_2", message_text="Good morning", target_language="ja",
        )

    assert mock_usage_event.await_count == 2
    purposes = [call.kwargs["purpose"] for call in mock_usage_event.await_args_list]
    assert purposes == ["translation_inbound", "translation_inbound_escalation"]
    assert mock_usage_event.await_args_list[1].kwargs["model"] == ESCALATION_MODEL


@pytest.mark.asyncio
async def test_generate_outbound_draft_records_usage_event_with_lead_id():
    db = AsyncMock()
    fake_resp = _make_gemini_json_response("Draft EN text", confidence=0.91)
    _install_fake_genai(fake_resp)

    with patch(
        "app.services.message_translator.load_terms_block", new_callable=AsyncMock, return_value="",
    ), patch(
        "app.services.message_translator.reset_monthly_if_needed", new_callable=AsyncMock,
    ), patch(
        "app.services.message_translator.check_budget",
        new_callable=AsyncMock, return_value=BudgetStatus.UNDER,
    ), patch(
        "app.services.message_translator.record_cost", new_callable=AsyncMock,
    ), patch(
        "app.services.message_translator.record_usage_event", new_callable=AsyncMock,
    ) as mock_usage_event, patch.object(
        message_translator, "save_outbound_draft", new_callable=AsyncMock, return_value=42,
    ), patch(
        "app.services.message_translator._ensure_api_key", return_value="fake-key",
    ):
        await generate_outbound_draft(
            db=db, tenant_id=1, drafts_table_ref="tenant_001.outbound_translation_drafts",
            lead_id=777, draft_text="こんにちは",
        )

    mock_usage_event.assert_awaited_once()
    _, kwargs = mock_usage_event.call_args
    assert kwargs["purpose"] == "translation_outbound"
    assert kwargs["model"] == SEND_MODEL
    assert kwargs["source_ref"] == "777"
