"""
ADR-110: メッセージ翻訳サービスの単体テスト。

ADR-088 基盤 + ADR-110 拡張のカバー:
  - 原文不変（受け入れ条件 1）
  - DB キャッシュヒット時は Gemini 未呼び出し（冪等・受け入れ条件 7）
  - キャッシュミス時は Gemini → グロッサリ適用 → DB 保存
  - 予算超過時は BudgetExceededError
  - 送信は MODEL_SEND を使用（受け入れ条件 6）
  - グロッサリプロンプト注入（受け入れ条件 2）
  - 確信度スコアリング（受け入れ条件 5）
  - _parse_translation_response の JSON パース
  - テナント分離（table_ref がテナント固有）

Mock 戦略:
  - gemini_route.agenerate_content_routed を AsyncMock に差し替え（ADR-1062）
  - llm_budget.check_budget / record_cost を patch
  - translation_terms.load_terms_block を patch
  - DB 操作は AsyncMock で模擬
"""
from __future__ import annotations

import json
import struct
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import message_translator
from app.services.message_translator import (
    BudgetExceededError,
    detect_inbound_language,
    ensure_inbound_translations,
    LegacyTranslationResult,
    TranslationResult,
    FlaggedTerm,
    _parse_translation_response,
    inbound_translation_mark,
    load_flagged_terms,
    generate_outbound_draft,
    translate_inbound,
    translate_message,
)
from app.services.ai_assignment import AiAssignment
from app.services.llm_budget import BudgetStatus


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# 担当の表の代わり（仕事ごとのモデル）。試験で取り違えが分かるように3つとも違う名前にする
RECEIVE_MODEL = "gemini-3.5-flash-lite"
ESCALATION_MODEL = "gemini-2.5-pro"
SEND_MODEL = "gemini-2.5-flash"


async def fake_assignment(db, job_key, tenant_id=None):
    assert tenant_id is not None  # 翻訳は必ず会社の番号を渡して読む
    models = {
        "translation_inbound": RECEIVE_MODEL,
        "translation_inbound_escalation": ESCALATION_MODEL,
        "translation_outbound": SEND_MODEL,
    }
    return AiAssignment("gemini", models[job_key])


@pytest.fixture(autouse=True)
def assignments(monkeypatch):
    monkeypatch.setattr(message_translator, "get_ai_assignment", fake_assignment)


_FAKE_PATCHES: list = []


def stop_fake_genai() -> None:
    while _FAKE_PATCHES:
        _FAKE_PATCHES.pop().stop()


@pytest.fixture(autouse=True)
def no_company_key(monkeypatch):
    """会社の鍵は未登録（模擬の DB。鍵の読み取りは本物の PostgreSQL の試験で確かめる）。"""
    monkeypatch.setattr(message_translator.ai_credentials, "get_tenant_api_key", AsyncMock(return_value=None))


@pytest.fixture(autouse=True)
def reset_genai_cache():
    stop_fake_genai()
    yield
    stop_fake_genai()


def _make_gemini_json_response(
    translated_text: str = "Translated text",
    confidence: float = 0.92,
    original_language: str = "en",
    flagged_terms: list | None = None,
    prompt_tokens: int = 100,
    candidates_tokens: int = 50,
) -> MagicMock:
    """Gemini SDK response の MagicMock（ADR-110 JSON 形式）。"""
    payload = json.dumps({
        "translated_text": translated_text,
        "confidence": confidence,
        "original_language": original_language,
        "flagged_terms": flagged_terms or [],
    })
    response = MagicMock()
    response.text = payload
    # spec を絞ることで未設定フィールドは getattr(..., None) で None になる
    # （MagicMock() の自動属性生成で int(MagicMock()) == 1 になる事故を防ぐ。ADR-1003）。
    usage = MagicMock(spec=["prompt_token_count", "candidates_token_count"])
    usage.prompt_token_count = prompt_tokens
    usage.candidates_token_count = candidates_tokens
    response.usage_metadata = usage
    return response


def _install_fake_genai(response: MagicMock) -> AsyncMock:
    """gemini_route.agenerate_content_routed を AsyncMock に差し替えて返す（fixture が後で戻す）。"""
    routed = AsyncMock(return_value=response)
    patcher = patch("app.services.gemini_route.agenerate_content_routed", routed)
    patcher.start()
    _FAKE_PATCHES.append(patcher)
    return routed


# ---------------------------------------------------------------------------
# _parse_translation_response
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "has_kana", "has_latin_word"),
    [
        ("こんにちは", True, False),
        ("在庫確認", False, False),
        ("こんにちは stock", True, True),
        ("Hello stock", False, True),
        ("¿Hay stock?", False, True),
        ("123 😊", False, False),
    ],
)
def test_detect_inbound_language(text: str, has_kana: bool, has_latin_word: bool):
    signals = detect_inbound_language(text)
    assert signals.has_kana is has_kana
    assert signals.has_latin_word is has_latin_word


def test_parse_valid_json():
    raw = json.dumps({
        "translated_text": "こんにちは",
        "confidence": 0.95,
        "original_language": "en",
        "flagged_terms": [{"term": "Hello", "reason": "ambiguous"}],
    })
    text, conf, lang, flags = _parse_translation_response(raw)
    assert text == "こんにちは"
    assert conf == pytest.approx(0.95)
    assert lang == "en"
    assert len(flags) == 1
    assert flags[0].term == "Hello"


def test_parse_invalid_json_falls_back_to_raw():
    """JSON パース失敗時はテキストをそのまま返し confidence=0.5。"""
    raw = "申し訳ありません、在庫切れです"
    text, conf, lang, flags = _parse_translation_response(raw)
    assert text == raw
    assert conf == pytest.approx(0.5)
    assert flags == []


def test_parse_confidence_clamped():
    """confidence は 0–1 にクランプ。"""
    raw = json.dumps({"translated_text": "x", "confidence": 1.5})
    _, conf, _, _ = _parse_translation_response(raw)
    assert conf == pytest.approx(1.0)


def test_parse_markdown_json_block():
    """```json ... ``` ブロックを正常にパース。"""
    raw = '```json\n{"translated_text": "test", "confidence": 0.9}\n```'
    text, conf, _, _ = _parse_translation_response(raw)
    assert text == "test"
    assert conf == pytest.approx(0.9)


# ---------------------------------------------------------------------------
# translate_inbound
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cache_hit_returns_cached_without_api_call():
    """DB キャッシュヒット時は Gemini を呼ばない（冪等性・受け入れ条件 7）。"""
    db = AsyncMock()

    with patch.object(
        message_translator,
        "_get_cached_translation",
        new_callable=AsyncMock,
        return_value=("キャッシュ済み翻訳", 0.9, "en", []),
    ) as mock_cache, patch.object(
        message_translator,
        "_call_gemini",
        new_callable=AsyncMock,
    ) as mock_gemini:
        result = await translate_inbound(
            db=db,
            tenant_id=1,
            table_ref="tenant_001.message_translations",
            message_id="mid_cached",
            message_text="Hello",
            target_language="ja",
        )

    assert result.translated_text == "キャッシュ済み翻訳"
    assert result.cached is True
    assert result.confidence == pytest.approx(0.9)
    assert result.original_language == "en"
    mock_gemini.assert_not_awaited()
    mock_cache.assert_awaited_once()


@pytest.mark.asyncio
async def test_cache_miss_calls_gemini_and_saves():
    """キャッシュミス時: Gemini → グロッサリ適用 → DB 保存。"""
    db = AsyncMock()
    fake_resp = _make_gemini_json_response("テスト翻訳", confidence=0.88, original_language="en")
    _install_fake_genai(fake_resp)

    call_order: list[str] = []

    with patch.object(
        message_translator,
        "_get_cached_translation",
        new_callable=AsyncMock,
        return_value=None,
    ), patch(
        "app.services.message_translator.load_terms_block",
        new_callable=AsyncMock,
        return_value="",
    ), patch(
        "app.services.message_translator.reset_monthly_if_needed",
        new_callable=AsyncMock,
        side_effect=lambda *a, **k: call_order.append("reset"),
    ) as mock_reset, patch(
        "app.services.message_translator.check_budget",
        new_callable=AsyncMock,
        side_effect=lambda *a, **k: call_order.append("check") or BudgetStatus.UNDER,
    ) as mock_check, patch(
        "app.services.message_translator.record_cost",
        new_callable=AsyncMock,
    ) as mock_cost, patch.object(
        message_translator,
        "_save_translation",
        new_callable=AsyncMock,
    ) as mock_save, patch(
        "app.services.message_translator._ensure_api_key",
        return_value="fake-key",
    ):
        result = await translate_inbound(
            db=db,
            tenant_id=1,
            table_ref="tenant_001.message_translations",
            message_id="mid_new",
            message_text="Good morning",
            target_language="ja",
        )

    assert result.translated_text == "テスト翻訳"
    assert result.cached is False
    assert result.confidence == pytest.approx(0.88)
    assert result.original_language == "en"
    mock_cost.assert_awaited_once()
    mock_save.assert_awaited_once()
    db.commit.assert_awaited_once()

    # reset_monthly_if_needed は check_budget より前に呼ばれる（月初リセット→予算チェックの順）
    mock_reset.assert_awaited_once_with(db, 1)
    assert mock_check.await_count >= 1
    assert call_order[0] == "reset"
    assert call_order[1] == "check"


@pytest.mark.asyncio
async def test_budget_exceeded_raises_error():
    """予算超過時は BudgetExceededError を raise。"""
    db = AsyncMock()

    with patch.object(
        message_translator, "_get_cached_translation",
        new_callable=AsyncMock, return_value=None,
    ), patch(
        "app.services.message_translator.load_terms_block",
        new_callable=AsyncMock, return_value="",
    ), patch(
        "app.services.message_translator.reset_monthly_if_needed",
        new_callable=AsyncMock,
    ) as mock_reset, patch(
        "app.services.message_translator.check_budget",
        new_callable=AsyncMock, return_value=BudgetStatus.HARD_STOP,
    ):
        with pytest.raises(BudgetExceededError) as exc_info:
            await translate_inbound(
                db=db, tenant_id=1,
                table_ref="tenant_001.message_translations",
                message_id="mid_budget", message_text="hi", target_language="ja",
            )

    assert exc_info.value.status == BudgetStatus.HARD_STOP
    mock_reset.assert_awaited_once_with(db, 1)


@pytest.mark.asyncio
async def test_no_budget_row_raises_error():
    db = AsyncMock()

    with patch.object(
        message_translator, "_get_cached_translation",
        new_callable=AsyncMock, return_value=None,
    ), patch(
        "app.services.message_translator.load_terms_block",
        new_callable=AsyncMock, return_value="",
    ), patch(
        "app.services.message_translator.reset_monthly_if_needed",
        new_callable=AsyncMock,
    ) as mock_reset, patch(
        "app.services.message_translator.check_budget",
        new_callable=AsyncMock, return_value=BudgetStatus.NO_BUDGET_ROW,
    ):
        with pytest.raises(BudgetExceededError) as exc_info:
            await translate_inbound(
                db=db, tenant_id=1,
                table_ref="tenant_001.message_translations",
                message_id="mid_no_row", message_text="hi", target_language="en",
            )

    assert exc_info.value.status == BudgetStatus.NO_BUDGET_ROW
    mock_reset.assert_awaited_once_with(db, 1)


@pytest.mark.asyncio
async def test_translate_inbound_override_persists_to_save():
    db = AsyncMock()
    fake_resp = _make_gemini_json_response("テスト翻訳", confidence=0.88, original_language="en")
    _install_fake_genai(fake_resp)

    with patch.object(
        message_translator,
        "_get_cached_translation",
        new_callable=AsyncMock,
        return_value=None,
    ), patch(
        "app.services.message_translator.load_terms_block",
        new_callable=AsyncMock,
        return_value="",
    ), patch(
        "app.services.message_translator.reset_monthly_if_needed",
        new_callable=AsyncMock,
    ), patch(
        "app.services.message_translator.check_budget",
        new_callable=AsyncMock,
        return_value=BudgetStatus.UNDER,
    ), patch(
        "app.services.message_translator.record_cost",
        new_callable=AsyncMock,
    ), patch.object(
        message_translator,
        "_save_translation",
        new_callable=AsyncMock,
    ) as mock_save, patch(
        "app.services.message_translator._ensure_api_key",
        return_value="fake-key",
    ):
        result = await translate_inbound(
            db=db,
            tenant_id=1,
            table_ref="tenant_001.message_translations",
            message_id="mid_override",
            message_text="こんにちは stock",
            target_language="en",
            original_language_override="ja",
    )

    assert result.original_language == "ja"
    save_args = mock_save.await_args.args
    assert save_args[8] == "ja"


@pytest.mark.asyncio
async def test_ensure_inbound_translations_kana_only_en():
    db = AsyncMock()
    result = TranslationResult(
        translated_text="translated",
        cached=False,
        engine="gemini-1.5-flash",
        confidence=0.9,
        original_language="ja",
        flagged_terms=[],
    )
    with patch(
        "app.services.message_translator.translate_inbound",
        AsyncMock(return_value=result),
    ) as translate_mock:
        results = await ensure_inbound_translations(
            db=db,
            tenant_id=1,
            table_ref="tenant_001.message_translations",
            message_id="mid_kana",
            message_text="こんにちは",
        )

    assert list(results.keys()) == ["en"]
    translate_mock.assert_awaited_once()
    kwargs = translate_mock.await_args.kwargs
    assert kwargs["target_language"] == "en"
    assert kwargs["original_language_override"] == "ja"


@pytest.mark.asyncio
async def test_ensure_inbound_translations_mixed_text_both_targets():
    db = AsyncMock()
    ja_result = TranslationResult(
        translated_text="ja text",
        cached=False,
        engine="gemini-1.5-flash",
        confidence=0.9,
        original_language="ja",
        flagged_terms=[],
    )
    en_result = TranslationResult(
        translated_text="en text",
        cached=False,
        engine="gemini-1.5-flash",
        confidence=0.9,
        original_language="ja",
        flagged_terms=[],
    )
    with patch(
        "app.services.message_translator.translate_inbound",
        AsyncMock(side_effect=[ja_result, en_result]),
    ) as translate_mock:
        results = await ensure_inbound_translations(
            db=db,
            tenant_id=1,
            table_ref="tenant_001.message_translations",
            message_id="mid_mixed",
            message_text="こんにちは stock",
        )

    assert list(results.keys()) == ["ja", "en"]
    assert translate_mock.await_count == 2
    first = translate_mock.await_args_list[0].kwargs
    second = translate_mock.await_args_list[1].kwargs
    assert first["target_language"] == "ja"
    assert first["original_language_override"] == "ja"
    assert second["target_language"] == "en"
    assert second["original_language_override"] == "ja"


@pytest.mark.asyncio
async def test_ensure_inbound_translations_no_kana_en_original_skips_en():
    db = AsyncMock()
    ja_result = TranslationResult(
        translated_text="translated ja",
        cached=False,
        engine="gemini-1.5-flash",
        confidence=0.9,
        original_language="en",
        flagged_terms=[],
    )
    with patch(
        "app.services.message_translator.translate_inbound",
        AsyncMock(return_value=ja_result),
    ) as translate_mock:
        results = await ensure_inbound_translations(
            db=db,
            tenant_id=1,
            table_ref="tenant_001.message_translations",
            message_id="mid_en",
            message_text="Hello stock",
        )

    assert list(results.keys()) == ["ja"]
    translate_mock.assert_awaited_once()
    assert translate_mock.await_args.kwargs["target_language"] == "ja"


@pytest.mark.asyncio
async def test_ensure_inbound_translations_no_kana_non_en_requires_both():
    db = AsyncMock()
    ja_result = TranslationResult(
        translated_text="translated ja",
        cached=False,
        engine="gemini-1.5-flash",
        confidence=0.9,
        original_language="es",
        flagged_terms=[],
    )
    en_result = TranslationResult(
        translated_text="translated en",
        cached=False,
        engine="gemini-1.5-flash",
        confidence=0.9,
        original_language="es",
        flagged_terms=[],
    )
    with patch(
        "app.services.message_translator.translate_inbound",
        AsyncMock(side_effect=[ja_result, en_result]),
    ) as translate_mock:
        results = await ensure_inbound_translations(
            db=db,
            tenant_id=1,
            table_ref="tenant_001.message_translations",
            message_id="mid_es",
            message_text="Hola stock",
        )

    assert list(results.keys()) == ["ja", "en"]
    assert translate_mock.await_count == 2
    assert translate_mock.await_args_list[0].kwargs["target_language"] == "ja"
    assert translate_mock.await_args_list[1].kwargs["target_language"] == "en"


# ---------------------------------------------------------------------------
# translate_message（ADR-088 互換）
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_translate_message_compat_returns_legacy_result():
    """translate_message() は LegacyTranslationResult を返す（ADR-088 互換）。"""
    db = AsyncMock()

    with patch.object(
        message_translator, "_get_cached_translation",
        new_callable=AsyncMock, return_value=("cached", 0.85, "en", []),
    ):
        result = await translate_message(
            db=db, tenant_id=1,
            table_ref="tenant_001.message_translations",
            message_id="mid_compat", message_text="hi", target_language="ja",
        )

    assert isinstance(result, LegacyTranslationResult)
    assert result.translated_text == "cached"
    assert result.cached is True


# ---------------------------------------------------------------------------
# 受信の訳の印（translation-growth card-2）
# ---------------------------------------------------------------------------

_TERM = FlaggedTerm(term="slab", reason="作り物の理由")
_TERM_DICT = {"term": "slab", "reason": "作り物の理由"}
_LOW = message_translator.CONF_THRESHOLD_RECEIVE - 0.01


@pytest.mark.parametrize(
    "confidence,terms,needs_review",
    [
        (0.99, [], False),
        (_LOW, [], True),
        (0.99, [_TERM], True),
        (_LOW, [_TERM], True),
        (None, [], False),
        (None, [_TERM], True),
        (message_translator.CONF_THRESHOLD_RECEIVE, [], False),
        # real の列から読み戻した基準値
        (struct.unpack("f", struct.pack("f", message_translator.CONF_THRESHOLD_RECEIVE))[0], [], False),
    ],
)
def test_inbound_translation_mark(confidence, terms, needs_review):
    mark = inbound_translation_mark(confidence, terms)
    assert mark.needs_review is needs_review
    assert mark.flagged_terms == ([_TERM_DICT] if terms else [])


@pytest.mark.parametrize("value", [json.dumps([_TERM_DICT]), [_TERM_DICT]])
def test_load_flagged_terms_accepts_text_and_list(value):
    assert load_flagged_terms(value) == [_TERM]


@pytest.mark.parametrize(
    "value",
    [None, "", "not json", "{}", '"slab"', {}, 1, ["slab"], [{"reason": "x"}], [{"term": 1}], [{"term": ""}]],
)
def test_load_flagged_terms_treats_broken_value_as_none(value):
    assert load_flagged_terms(value) == []


@pytest.mark.asyncio
async def test_translate_message_keeps_cached_terms():
    """保存済みの訳を返す時も、あやしい語と印が残る。"""
    with patch.object(
        message_translator, "_get_cached_translation",
        new_callable=AsyncMock, return_value=("cached", 0.99, "en", [_TERM]),
    ):
        result = await translate_message(
            db=AsyncMock(), tenant_id=1,
            table_ref="tenant_001.message_translations",
            message_id="mid_terms", message_text="hi", target_language="ja",
        )

    assert result.cached is True
    assert result.needs_review is True
    assert result.flagged_terms == [_TERM_DICT]


@pytest.mark.asyncio
async def test_gemini_path_saves_flagged_terms():
    _install_fake_genai(_make_gemini_json_response("訳", confidence=0.95, flagged_terms=[_TERM_DICT]))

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
    ), patch.object(
        message_translator, "_save_translation", new_callable=AsyncMock,
    ) as mock_save, patch(
        "app.services.message_translator._ensure_api_key", return_value="fake-key",
    ):
        await translate_inbound(
            db=AsyncMock(), tenant_id=1, table_ref="tenant_001.message_translations",
            message_id="mid_terms_gemini", message_text="Good morning", target_language="ja",
        )

    assert mock_save.await_args.args[9] == [_TERM]


@pytest.mark.asyncio
async def test_external_path_saves_flagged_terms(monkeypatch):
    async def external_assignment(db, job_key, tenant_id=None):
        return AiAssignment(message_translator._CODEX, "external-model")

    monkeypatch.setattr(message_translator, "get_ai_assignment", external_assignment)
    with patch.object(
        message_translator, "_get_cached_translation", new_callable=AsyncMock, return_value=None,
    ), patch(
        "app.services.message_translator.load_terms_block", new_callable=AsyncMock, return_value="",
    ), patch.object(
        message_translator, "_external_translate",
        new_callable=AsyncMock, return_value=("訳", 0.95, "en", [_TERM]),
    ), patch.object(
        message_translator, "_save_translation", new_callable=AsyncMock,
    ) as mock_save:
        result = await translate_message(
            db=AsyncMock(), tenant_id=1, table_ref="tenant_001.message_translations",
            message_id="mid_terms_external", message_text="Good morning", target_language="ja",
        )

    assert mock_save.await_args.args[9] == [_TERM]
    assert (result.needs_review, result.flagged_terms) == (True, [_TERM_DICT])


# ---------------------------------------------------------------------------
# generate_outbound_draft（送信英訳=最上位モデル必須 — 受け入れ条件 6）
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_outbound_uses_send_model():
    """送信英訳は担当の表の translation_outbound のモデルを使う。受け入れ条件 6。"""
    db = AsyncMock()
    fake_resp = _make_gemini_json_response("Draft EN text", confidence=0.91)
    genai_mock = _install_fake_genai(fake_resp)

    call_order: list[str] = []

    with patch(
        "app.services.message_translator.load_terms_block",
        new_callable=AsyncMock, return_value="",
    ), patch(
        "app.services.message_translator.reset_monthly_if_needed",
        new_callable=AsyncMock,
        side_effect=lambda *a, **k: call_order.append("reset"),
    ) as mock_reset, patch(
        "app.services.message_translator.check_budget",
        new_callable=AsyncMock,
        side_effect=lambda *a, **k: call_order.append("check") or BudgetStatus.UNDER,
    ) as mock_check, patch(
        "app.services.message_translator.record_cost",
        new_callable=AsyncMock,
    ), patch.object(
        message_translator, "save_outbound_draft",
        new_callable=AsyncMock, return_value=42,
    ) as mock_save_draft, patch(
        "app.services.message_translator._ensure_api_key",
        return_value="fake-key",
    ):
        draft_id, result = await generate_outbound_draft(
            db=db, tenant_id=1,
            drafts_table_ref="tenant_001.outbound_translation_drafts",
            lead_id=5,
            draft_text="在庫の確認が取れました。",
            target_language="en",
        )

    assert draft_id == 42
    assert result.translated_text == "Draft EN text"
    assert result.engine == SEND_MODEL

    # agenerate_content_routed が担当のモデルで呼ばれたことを確認
    genai_mock.assert_awaited_once()
    assert genai_mock.await_args.kwargs["model"] == SEND_MODEL
    mock_save_draft.assert_awaited_once()

    # reset_monthly_if_needed は check_budget より前に呼ばれる（月初リセット→予算チェックの順）
    mock_reset.assert_awaited_once_with(db, 1)
    assert mock_check.await_count >= 1
    assert call_order[0] == "reset"
    assert call_order[1] == "check"


@pytest.mark.asyncio
async def test_outbound_budget_exceeded_raises():
    """送信でも予算超過時は BudgetExceededError。"""
    db = AsyncMock()

    with patch(
        "app.services.message_translator.load_terms_block",
        new_callable=AsyncMock, return_value="",
    ), patch(
        "app.services.message_translator.reset_monthly_if_needed",
        new_callable=AsyncMock,
    ) as mock_reset, patch(
        "app.services.message_translator.check_budget",
        new_callable=AsyncMock, return_value=BudgetStatus.HARD_STOP,
    ):
        with pytest.raises(BudgetExceededError):
            await generate_outbound_draft(
                db=db, tenant_id=1,
                drafts_table_ref="tenant_001.outbound_translation_drafts",
                lead_id=None,
                draft_text="テスト",
                target_language="en",
            )

    mock_reset.assert_awaited_once_with(db, 1)


# ---------------------------------------------------------------------------
# 送信ガード: 確認ステップテスト（受け入れ条件 3）
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_confirm_outbound_marks_confirmed():
    """confirm_outbound_draft() が confirmed_at を設定し True を返す。"""
    db = AsyncMock()
    # DB が 1 行を返す → 更新成功
    mock_result = MagicMock()
    mock_result.first.return_value = (1,)
    db.execute.return_value = mock_result

    from app.services.message_translator import confirm_outbound_draft

    result = await confirm_outbound_draft(
        db=db,
        drafts_table_ref="tenant_001.outbound_translation_drafts",
        draft_id=42,
        tenant_id=1,
        final_text="Confirmed English text",
    )

    assert result is True


@pytest.mark.asyncio
async def test_confirm_outbound_already_confirmed_returns_false():
    """既に confirmed_at が設定済みの draft は False を返す。"""
    db = AsyncMock()
    # DB が 0 行を返す → 更新なし（既に確認済み）
    mock_result = MagicMock()
    mock_result.first.return_value = None
    db.execute.return_value = mock_result

    from app.services.message_translator import confirm_outbound_draft

    result = await confirm_outbound_draft(
        db=db,
        drafts_table_ref="tenant_001.outbound_translation_drafts",
        draft_id=42,
        tenant_id=1,
        final_text="Should not update",
    )

    assert result is False


# ---------------------------------------------------------------------------
# endpoint level validation
# ---------------------------------------------------------------------------


def test_translate_request_validation():
    """_TranslateRequest: target_language が空の場合 ValidationError。"""
    from app.routers.leads import _TranslateRequest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        _TranslateRequest(target_language="")

    req = _TranslateRequest(target_language="ja")
    assert req.target_language == "ja"


# ---------------------------------------------------------------------------
# テナント分離: table_ref がテナント固有であることを確認（受け入れ条件 8）
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_tenant_isolation_via_table_ref():
    """translate_inbound は渡された table_ref を使用してテナント分離を保証。

    tenant_001 の table_ref を渡したら tenant_001 の table にアクセスする。
    """
    db = AsyncMock()
    tenant_001_table = "tenant_001.message_translations"

    with patch.object(
        message_translator, "_get_cached_translation",
        new_callable=AsyncMock, return_value=("cached_data", 0.9, "en", []),
    ) as mock_cache:
        await translate_inbound(
            db=db, tenant_id=1,
            table_ref=tenant_001_table,
            message_id="mid_1", message_text="test", target_language="ja",
        )

    mock_cache.assert_awaited_once_with(db, tenant_001_table, "mid_1", "ja")


# ---------------------------------------------------------------------------
# 3つの道（Gemini・OpenAI の API・ChatGPT）に同じ用語の文字が渡る（ADR-1101）
# ---------------------------------------------------------------------------

_TERMS_BLOCK = "## 必ず守る用語（左の語は、必ず右の語で訳す）\n- 架空の語 → Imaginary Word"


async def _glossary_passed(monkeypatch, provider: str, kind: str) -> str:
    """その道で1回訳し、AI へ渡した用語の文字を返す。用語の読み込みは1回だけ。"""
    seen: list[str] = []

    async def assignment(db, job_key, tenant_id=None):
        return AiAssignment(provider, "test-model")

    async def call_gemini(prompt, model, api_key=None):
        seen.append(prompt)
        return '{"translated_text": "x", "confidence": 0.99, "flagged_terms": []}', 1, 1, MagicMock()

    async def request_agent(assignment, payload, *, background, billed):
        seen.append(payload["glossary"])
        return "x", 0.99, "en", [], MagicMock()

    async def request_openai(api_key, model, payload):
        seen.append(payload["glossary"])
        return "x", 0.99, "en", [], MagicMock()

    load = AsyncMock(return_value=_TERMS_BLOCK)
    fakes = {
        "get_ai_assignment": assignment,
        "load_terms_block": load,
        "_call_gemini": call_gemini,
        "_request_agent": request_agent,
        "_request_openai": request_openai,
        "_get_cached_translation": AsyncMock(return_value=None),
        "_save_translation": AsyncMock(),
        "save_outbound_draft": AsyncMock(return_value=1),
        "_load_company_key": AsyncMock(return_value=None),
        "_load_openai_key": AsyncMock(return_value="test-key"),
        "reset_monthly_if_needed": AsyncMock(),
        "check_budget": AsyncMock(return_value=BudgetStatus.UNDER),
        "record_cost": AsyncMock(),
        "record_usage_event": AsyncMock(),
        "record_usage_isolated": AsyncMock(),
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(message_translator, name, fake)
    monkeypatch.setattr("app.auth.dependencies.reset_tenant_context", AsyncMock())
    if kind == "inbound":
        await translate_inbound(AsyncMock(), 1, "tenant_001.message_translations", "m1", "hello", "ja")
        assert load.await_args.args[2:] == ("hello", "ja")
    else:
        await generate_outbound_draft(AsyncMock(), 1, "tenant_001.outbound_translation_drafts", None, "こんにちは", "en")
        assert load.await_args.args[2:] == ("こんにちは", "en")
    load.assert_awaited_once()
    return seen[0]


@pytest.mark.parametrize("kind", ["inbound", "outbound"])
async def test_three_paths_get_the_same_terms(monkeypatch, kind):
    codex = await _glossary_passed(monkeypatch, message_translator._CODEX, kind)
    openai = await _glossary_passed(monkeypatch, message_translator._OPENAI, kind)
    gemini_prompt = await _glossary_passed(monkeypatch, message_translator._GEMINI, kind)
    assert codex == openai == _TERMS_BLOCK
    assert f"\n{_TERMS_BLOCK}\n" in gemini_prompt
