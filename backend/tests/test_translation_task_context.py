"""
ADR-110 翻訳バッチの tenant context 付与テスト。

目的:
  - translate_inbound の commit 後に reset_tenant_context を再適用する
  - tenant 処理後に clear_tenant_context で払い落とす
  - translate_inbound_message（単発 webhook）も context を設定・解除する (③-b(5))
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_translate_inbound_message_sets_and_clears_tenant_context():
    """_run_translate_inbound_message が set_tenant_context → ensure → clear_tenant_context を呼ぶ。

    ③-b(5) の前提: RLS 有効化後も単発 webhook 翻訳が正しく号室を名乗り、
    完了後にコンテキストを払い落とすことを保証する。
    """

    from app.tasks.translation import _run_translate_inbound_message

    db = AsyncMock()

    fake_result = {"ja": MagicMock(cached=False, engine="gemini-2.5-flash", confidence=0.95, translated_text="テスト")}

    with (
        patch("app.database.AsyncSessionLocal") as mock_session_cls,
        patch(
            "app.services.message_translator.ensure_inbound_translations",
            new=AsyncMock(return_value=fake_result),
        ) as mock_ensure,
        patch("app.tasks.translation.set_tenant_context", new=AsyncMock()) as mock_set,
        patch("app.tasks.translation.clear_tenant_context", new=AsyncMock()) as mock_clear,
        patch("app.services.sse_pubsub.publish_inbox_update", new=AsyncMock()),
    ):
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=db)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        mock_session_cls.return_value = mock_cm

        result = await _run_translate_inbound_message(
            tenant_id=4,
            table_ref="meta_messages",
            message_id="msg-001",
            message_text="Good morning",
            target_language="ja",
        )

    # tenant context が ensure_inbound_translations より先に設定される
    mock_set.assert_awaited_once_with(db, 4)
    # ensure_inbound_translations が正しい table_ref（message_translations）で呼ばれる
    mock_ensure.assert_awaited_once_with(
        db=db,
        tenant_id=4,
        table_ref="tenant_004.message_translations",
        message_id="msg-001",
        message_text="Good morning",
    )
    # clear_tenant_context が finally で必ず呼ばれる
    mock_clear.assert_awaited_once_with(db)
    assert result["status"] == "ok"
    assert result["tenant_id"] == 4


@pytest.mark.asyncio
@pytest.mark.parametrize(("saved_count", "published"), [(1, 1), (0, 0)])
async def test_failure_publishes_only_when_something_was_saved(saved_count, published):
    """片方だけ済んだ時も画面に更新を知らせ、失敗はそのまま上へ返す。"""
    from app.services.translation_errors import TranslationFailure
    from app.tasks.translation import _run_translate_inbound_message

    failure = TranslationFailure("busy")
    failure.saved_count = saved_count
    db = AsyncMock()
    with (
        patch("app.database.AsyncSessionLocal") as mock_session_cls,
        patch("app.services.message_translator.ensure_inbound_translations", new=AsyncMock(side_effect=failure)),
        patch("app.tasks.translation.set_tenant_context", new=AsyncMock()),
        patch("app.tasks.translation.clear_tenant_context", new=AsyncMock()) as mock_clear,
        patch("app.services.sse_pubsub.publish_inbox_update", new=AsyncMock()) as mock_publish,
    ):
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=db)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        mock_session_cls.return_value = mock_cm
        with pytest.raises(TranslationFailure):
            await _run_translate_inbound_message(
                tenant_id=4, table_ref="meta_messages", message_id="m", message_text="hi", target_language="ja"
            )

    assert mock_publish.await_count == published
    mock_clear.assert_awaited_once_with(db)


@pytest.mark.parametrize(
    ("reason", "retried"),
    [("busy", True), ("timeout", True), ("not_ready", True), ("auth_failed", False), ("unreadable", False),
     ("tool_used", False), ("too_long", False), ("cli_failed", False)],
)
def test_retry_only_busy_timeout_not_ready(reason, retried):
    """送り直すのは混み合い・時間切れ・準備前だけ。60秒おきに3回まで（sleep では待たない）。"""
    from app.services.translation_errors import TranslationFailure
    from app.tasks.translation import translate_inbound_message

    class _Retry(Exception):
        pass

    failure = TranslationFailure(reason)
    with (
        patch("app.tasks.translation._run_translate_inbound_message", new=AsyncMock(side_effect=failure)),
        patch("app.database.engine") as engine,
        patch.object(translate_inbound_message, "retry", side_effect=_Retry()) as retry,
    ):
        engine.dispose = AsyncMock()
        with pytest.raises(_Retry if retried else TranslationFailure):
            translate_inbound_message(tenant_id=4, message_id="m", message_text="hi")

    if retried:
        retry.assert_called_once_with(exc=failure, countdown=60, max_retries=3)
    else:
        retry.assert_not_called()
    engine.dispose.assert_awaited_once()
