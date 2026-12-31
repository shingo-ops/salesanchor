from __future__ import annotations

"""
spec.md v1.1 F4 / Sprint 4: 中央 admin への Discord webhook 通知サービス。

LLM 予算超過 (`tenant_llm_budgets.hard_stop` 発火) 時に Jarvis 運用 admin
(しんごさん / ひとしさん) へ Discord webhook 経由で通知する薄い service。

設計:
  - **webhook URL は env (`ADMIN_NOTIFICATION_DISCORD_WEBHOOK`)** (Generator 判断 2)
    既存の `DISCORD_WEBHOOK_PLAN_REVIEW` / `DISCORD_WEBHOOK_PR` は claude-pipeline
    用で、admin 通知とは性質が違う。専用 env を追加し別 channel に分離する設計。
  - **未設定なら no-op + warning ログ**: AC4.5 と同じ思想で、通知 chain が壊れても
    LLM 解析自体は止めない。
  - **httpx で POST**: 既存サービスで httpx 使用しており、追加依存なし。
  - **冪等性**: 同一 tenant に対し短時間に何度も発火しないよう、
    呼び出し側 (parse_inventory_message) が「初めて hard_stop 状態になった呼び出し
    1 回だけ」呼ぶ責務を持つ。本サービス内では rate limit を入れない。

参照:
  - spec F4 AC4.3
  - memory: project_jarvis_llm_gemini.md (Gemini 2.5 Flash 確定)
"""

import logging
import os
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# Discord webhook の payload size 制限 (Discord 仕様: 6000 chars / embed total)
_MAX_MESSAGE_CHARS = 1800


def _get_webhook_url() -> str | None:
    url = os.getenv("ADMIN_NOTIFICATION_DISCORD_WEBHOOK", "").strip()
    return url or None


async def _post_discord_webhook(url: str, content: str) -> bool:
    """Discord webhook へ POST。成否を返すだけ、例外は握り潰す。"""
    payload: dict[str, Any] = {
        "content": content[:_MAX_MESSAGE_CHARS],
        # Discord 側で username override したい場合に使う
        "username": "Sales Anchor 在庫管理 LLM 予算アラート",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload)
        if resp.status_code >= 400:
            logger.warning(
                "[discord_notifier] webhook returned %s: %s",
                resp.status_code,
                resp.text[:200],
            )
            return False
        return True
    except Exception as exc:  # noqa: BLE001 - 通知失敗で本処理を止めない
        logger.warning("[discord_notifier] webhook POST failed: %s", exc)
        return False


# field_name → 表示名の固定表（誤り報告の通知で共通・ここ 1 か所だけ）
_FIELD_LABELS = {
    "product_id": "商品",
    "quantity": "数量",
    "price": "価格",
    "unit": "単位",
    "condition": "状態",
    "status": "販売状態",
    "note": "メモ",
}


def _get_error_report_webhook_url() -> str | None:
    url = os.getenv("ANALYSIS_ERROR_REPORT_DISCORD_WEBHOOK", "").strip()
    return url or None


async def notify_analysis_error_report(report_code: str, field_names: list[str]) -> tuple[str | None, str | None]:
    """ADR-1025: 解析の誤り報告を Discord へ送る。本文は「報告番号と項目名」だけ（値・文面は入れない）。

    戻り値は (message_id, 失敗の理由)。成功は (id, None)、未設定・失敗は (None, 理由)。例外は握る。
    """
    url = _get_error_report_webhook_url()
    if url is None:
        return None, "webhook_not_configured"
    content = f"誤り報告 {report_code} 項目: " + ", ".join(_FIELD_LABELS.get(name, name) for name in field_names)
    wait_url = url + ("&" if "?" in url else "?") + "wait=true"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                wait_url,
                json={"content": content[:_MAX_MESSAGE_CHARS], "username": "Sales Anchor 解析の誤り報告"},
            )
        if resp.status_code >= 400:
            logger.warning("[discord_notifier] error-report webhook returned %s", resp.status_code)
            return None, f"http_{resp.status_code}"
        message_id = resp.json().get("id")
        if not message_id:
            return None, "no_message_id"
        return str(message_id), None
    except Exception as exc:  # noqa: BLE001 - 通知失敗で報告を消さない
        logger.warning("[discord_notifier] error-report webhook POST failed: %s", type(exc).__name__)
        return None, f"exception_{type(exc).__name__}"


def notify_analysis_error_report_verified(
    report_code: str, result: str, fields: list[dict[str, Any]],
) -> tuple[str | None, str | None]:
    """ADR-1025 便2: 照合結果を Discord へ送る（同期。Celery タスクから呼ぶ）。

    本文は「報告番号・正答/未解決・項目ごとの○×」だけ（値は入れない）。
    戻り値は (message_id, 失敗の理由)。成功は (id, None)、未設定・失敗は (None, 理由)。例外は握る。
    """
    url = _get_error_report_webhook_url()
    if url is None:
        return None, "webhook_not_configured"
    verdict = {"resolved": "正答", "reanalyze_failed": "再解析できず（未解決）"}.get(result, "未解決")
    marks = " ".join(f"{_FIELD_LABELS.get(f['field'], f['field'])}{'○' if f['match'] else '×'}" for f in fields)
    content = f"誤り報告 {report_code} 照合: {verdict}" + (f"\n{marks}" if marks else "")
    wait_url = url + ("&" if "?" in url else "?") + "wait=true"
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                wait_url,
                json={"content": content[:_MAX_MESSAGE_CHARS], "username": "Sales Anchor 解析の誤り報告"},
            )
        if resp.status_code >= 400:
            logger.warning("[discord_notifier] error-report verified webhook returned %s", resp.status_code)
            return None, f"http_{resp.status_code}"
        message_id = resp.json().get("id")
        if not message_id:
            return None, "no_message_id"
        return str(message_id), None
    except Exception as exc:  # noqa: BLE001 - 通知失敗で照合結果を消さない
        logger.warning("[discord_notifier] error-report verified webhook POST failed: %s", type(exc).__name__)
        return None, f"exception_{type(exc).__name__}"


def notify_meta_token_events(lines: list[str]) -> bool:
    """Meta の接続の知らせを、管理者用の Discord へ 1 通で送る（同期。Celery タスクから呼ぶ）。

    長すぎる分は行の単位で省いて「ほか N 件」と書く。未設定・失敗は False。例外は握る。
    """
    url = _get_webhook_url()
    if url is None or not lines:
        if url is None:
            logger.warning("[discord_notifier] 管理者用の webhook が未設定。Meta の接続の知らせ %d 件を送れない", len(lines))
        return False
    content = "**Meta 接続の知らせ**"
    for index, line in enumerate(lines):
        rest = len(lines) - index
        # 末尾の「ほか N 件」の分を残して詰める
        if len(content) + len(line) + 3 > _MAX_MESSAGE_CHARS - 20:
            content += f"\nほか {rest} 件"
            break
        content += f"\n- {line}"
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(url, json={"content": content, "username": "Sales Anchor Meta 接続の見張り"})
        if resp.status_code >= 400:
            logger.warning("[discord_notifier] meta-token webhook returned %s", resp.status_code)
            return False
        return True
    except Exception as exc:  # noqa: BLE001 - 通知失敗で夜の仕事を止めない
        logger.warning("[discord_notifier] meta-token webhook POST failed: %s", type(exc).__name__)
        return False


# Sprint 5 (F5) で追加: 連投抑止の de-bounce ウィンドウ (1 時間)。
# migration 066 で追加した `last_hard_stop_notified_at` を参照。
_HARD_STOP_NOTIFY_DEBOUNCE_SECONDS = 60 * 60  # 1h


async def notify_budget_exhausted(
    db: AsyncSession,
    tenant_id: int,
    *,
    monthly_budget_usd: Decimal,
    current_month_usd: Decimal,
) -> bool:
    """LLM 月次予算超過時に admin へ通知。

    Returns:
        True : webhook が正常に POST された
        False: webhook 未設定 / 1h de-bounce で skip / POST 失敗 (log のみ)

    AC4.3: budget 超過後の 1 件目で 1 回通知。
    Sprint 5 申し送り対応: 1h 以内の再通知は skip (PR #517 Reviewer 指摘)。
        migration 066 で `last_hard_stop_notified_at` 列を追加し、
        UPDATE ... WHERE last_hard_stop_notified_at IS NULL
                       OR last_hard_stop_notified_at < NOW() - INTERVAL '1 hour'
        RETURNING tenant_id で「row が返ったら今回が通知タイミング」と判定。
        並列実行されても DB レベルで 1 行だけ RETURNING されるため race-free。
    """
    url = _get_webhook_url()
    if not url:
        logger.info(
            "[discord_notifier] ADMIN_NOTIFICATION_DISCORD_WEBHOOK 未設定、"
            "tenant_id=%s の予算超過通知を skip",
            tenant_id,
        )
        return False

    # 1h de-bounce: 行を UPDATE して RETURNING で「今回通知すべきか」を判定
    debounce_ok = await _try_debounce_acquire(db, tenant_id)
    if not debounce_ok:
        logger.info(
            "[discord_notifier] tenant_id=%s の予算超過通知は de-bounce 内 (1h) で skip",
            tenant_id,
        )
        return False

    tenant_code = await _resolve_tenant_code(db, tenant_id)
    msg = (
        f":warning: **LLM 月次予算超過** :warning:\n"
        f"- テナント: `{tenant_code}` (tenant_id={tenant_id})\n"
        f"- 月次予算: ${monthly_budget_usd:.2f}\n"
        f"- 現在使用量: ${current_month_usd:.4f}\n"
        f"- 状態: hard_stop=true により以降の LLM 呼び出しは "
        f"`parse_status=budget_exhausted` で抑止されます。\n"
        f"- 必要なら `/super-admin/masters` → LLM 設定で予算を引き上げてください。"
    )
    ok = await _post_discord_webhook(url, msg)
    if ok:
        logger.info(
            "[discord_notifier] budget exhausted notification sent for tenant_id=%s",
            tenant_id,
        )
    else:
        # POST 失敗時は de-bounce ロックを解除（次回再試行可能にする）
        await _release_debounce(db, tenant_id)
    return ok


async def _try_debounce_acquire(db: AsyncSession, tenant_id: int) -> bool:
    """1h de-bounce の lock 取得を atomic に試みる。

    成功すると `last_hard_stop_notified_at = NOW()` で UPDATE され True を返す。
    1h 以内に既に通知済の場合は WHERE 条件で更新されず False を返す。
    """
    try:
        result = await db.execute(
            text(
                """
                UPDATE public.tenant_llm_budgets
                   SET last_hard_stop_notified_at = NOW()
                 WHERE tenant_id = :tid
                   AND (last_hard_stop_notified_at IS NULL
                        OR last_hard_stop_notified_at <
                           NOW() - make_interval(secs => :secs))
                RETURNING tenant_id
                """
            ),
            {"tid": tenant_id, "secs": _HARD_STOP_NOTIFY_DEBOUNCE_SECONDS},
        )
        row = result.first()
        await db.commit()
        return row is not None
    except Exception as exc:  # noqa: BLE001
        # 列未マイグレーション (migration 066 適用前) は素通しにして従来動作維持
        logger.warning(
            "[discord_notifier] de-bounce lookup failed, fallthrough: %s", exc
        )
        try:
            await db.rollback()
        except Exception:  # noqa: BLE001
            pass
        return True


async def _release_debounce(db: AsyncSession, tenant_id: int) -> None:
    """POST 失敗時に de-bounce ロックを解除（次回再試行可能にする）。"""
    try:
        await db.execute(
            text(
                """
                UPDATE public.tenant_llm_budgets
                   SET last_hard_stop_notified_at = NULL
                 WHERE tenant_id = :tid
                """
            ),
            {"tid": tenant_id},
        )
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("[discord_notifier] de-bounce release failed: %s", exc)
        try:
            await db.rollback()
        except Exception:  # noqa: BLE001
            pass


async def _resolve_tenant_code(db: AsyncSession, tenant_id: int) -> str:
    """tenant_id から tenant_code を取得（log 用）。"""
    try:
        result = await db.execute(
            text("SELECT tenant_code FROM public.tenants WHERE id = :id"),
            {"id": tenant_id},
        )
        row = result.first()
        if row:
            return str(row[0])
    except Exception as exc:  # noqa: BLE001
        logger.debug("[discord_notifier] tenant_code lookup failed: %s", exc)
    return f"tenant_{tenant_id:03d}"


__all__ = ["notify_budget_exhausted"]


# ============================================================================
# ADR-107 (ADR-SA-14): 分析エージェント(A) 顧客優先度付け — 監視通知
# ============================================================================

async def notify_priority_data_insufficient(
    tenant_id: int,
    *,
    message_count: int,
    deal_count: int,
) -> bool:
    """データ不足通知（メッセージ数<20 or 成約/失注件数<5）。"""
    url = _get_webhook_url()
    if not url:
        return False
    msg = (
        f":bar_chart: **顧客優先度スコア — データ不足**\n"
        f"- テナント: tenant_id={tenant_id}\n"
        f"- メッセージ数: {message_count}件（閾値: 20件）\n"
        f"- 成約/失注件数: {deal_count}件（閾値: 5件）\n"
        f"- 状態: 暫定スコア（cold start）で動作中。会話・案件データが蓄積されると精度が向上します。"
    )
    return await _post_discord_webhook(url, msg)


async def notify_priority_score_sudden_change(
    tenant_id: int,
    lead_id: int,
    *,
    old_tier: str,
    new_tier: str,
) -> bool:
    """スコア急変通知（ティアが1段以上変動した場合）。"""
    url = _get_webhook_url()
    if not url:
        return False
    msg = (
        f":arrows_counterclockwise: **顧客優先度スコア急変**\n"
        f"- テナント: tenant_id={tenant_id}\n"
        f"- リードID: {lead_id}\n"
        f"- 変化: {old_tier} → {new_tier}\n"
        f"- 原因: 人手上書きまたは再較正。根拠シグナルを確認してください。"
    )
    return await _post_discord_webhook(url, msg)


async def notify_priority_calibration_failed(
    tenant_id: int,
    error_message: str,
) -> bool:
    """テナント較正失敗通知。"""
    url = _get_webhook_url()
    if not url:
        return False
    msg = (
        f":x: **顧客優先度スコア — 較正失敗**\n"
        f"- テナント: tenant_id={tenant_id}\n"
        f"- エラー: {error_message[:300]}\n"
        f"- 対応: 暫定（cold start）重みで継続動作中。ログを確認してください。"
    )
    return await _post_discord_webhook(url, msg)


async def notify_priority_drift_detected(
    tenant_id: int,
    *,
    period_days: int,
    tier_shift_pp: float,
    tier_name: str,
) -> bool:
    """ドリフト閾値超過通知（前期比 ±20pp 超）。"""
    url = _get_webhook_url()
    if not url:
        return False
    direction = "増加" if tier_shift_pp > 0 else "減少"
    msg = (
        f":warning: **顧客優先度スコア — ドリフト検知**\n"
        f"- テナント: tenant_id={tenant_id}\n"
        f"- ティア「{tier_name}」の割合が直近{period_days}日で{abs(tier_shift_pp):.1f}pp {direction}\n"
        f"- 閾値: ±20pp\n"
        f"- 対応: 較正の鮮度と入力データを確認してください。自己成就の兆候がある場合は較正リセットを検討。"
    )
    return await _post_discord_webhook(url, msg)
