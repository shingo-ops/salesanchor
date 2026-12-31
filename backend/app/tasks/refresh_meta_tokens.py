"""
Meta の Page Access Token の夜の点検と更新（Phase 1-E F1-S2・docs/handoff/meta-token-refresh-fix）。

実行タイミング:
  - Celery Beat により毎日 03:00 JST に実行
  - 対象は「期限まで 10 日未満」「最後の更新から 50 日経過」「期限が空」の有効な接続

1 件ごとの流れ:
  1. 復号する
  2. `inspect_token`（/debug_token）で今の札を調べる
  3. 無効なら `get_page_subscribed_apps` でも確かめ、両方そろって無効（error code 190）の時だけ
     `token_invalid` と記録する
  4. 有効なら期限で分ける。期限なし・10 日より先は替えず、DB の期限を合わせて `meta_token_checked`
  5. 10 日以内なら新しい札をもらい、同じページの使える札だと確かめられた時だけ保存する

接続を切る条件:
  - `token_invalid` の失敗が 3 日の窓で 3 回以上（間に成功か点検の記録があればそこで打ち切る）。
    設定漏れ・通信の失敗・混雑・そのほかのエラーは、何回続いても切らない。

知らせ:
  - 管理者用の Discord へ、1 回の実行で 1 通まで。切った接続・`token_invalid`・今夜始まった失敗・
    予期しない例外を載せる。

記録・知らせ・例外の文に、札と鍵の値は書かない。

設計判断:
  - 全テナントの per-tenant スキーマ（`tenant_NNN.tenant_meta_config`）を順に処理
  - Celery ワーカーは同期。Meta Graph API ヘルパは async なので `asyncio.run()` で橋渡しする
  - 並行処理はしない（テナント数が少ない＆Meta の rate limit 安全側）

変更履歴:
  2026-04-30: Phase 1-E F1-S2 初版（しんごさん依頼）
  2026-12-31: 勝手に切らない・切れる前に知らせる
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from celery import shared_task
from celery.schedules import crontab
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth.dependencies import set_tenant_context_sync
from app.services import discord_notifier, encryption, meta_graph
from app.services.meta_graph import (
    MetaGraphAPIError,
    MetaGraphConfigError,
    MetaGraphError,
)

logger = logging.getLogger(__name__)

# Celery ワーカーは同期接続のため asyncpg を psycopg2 に置換
DATABASE_URL = os.getenv("DATABASE_URL", "").replace(
    "postgresql+asyncpg://", "postgresql://"
)

# === 閾値定数 ===
# 期限まで 10 日を切ったら強制リフレッシュ
EXPIRES_WITHIN_DAYS = 10
# 最後の更新から 50 日以上経っていたら念のため再リフレッシュ
LAST_REFRESH_OLDER_THAN_DAYS = 50
# 連続失敗で is_active=false に倒す閾値（日数 = 件数の上限）
CONSECUTIVE_FAILURE_THRESHOLD = 3
# 連続失敗判定の窓（日数）
CONSECUTIVE_FAILURE_WINDOW_DAYS = 3

# audit_log アクション名
ACTION_REFRESHED = "meta_token_refreshed"
ACTION_REFRESH_FAILED = "meta_token_refresh_failed"
ACTION_DEACTIVATED = "meta_token_auto_deactivated"
ACTION_CHECKED = "meta_token_checked"

# 失敗の理由の名前（audit_logs.new_data.reason）。切る数に入るのは token_invalid だけ
REASON_UNEXPECTED_TYPE = "encrypted_token_unexpected_type"
REASON_DECRYPT_FAILED = "decrypt_failed"
REASON_APP_CONFIG_MISSING = "app_config_missing"
REASON_META_API = "meta_api_error"
REASON_META_TRANSPORT = "meta_transport_error"
REASON_TOKEN_INVALID = "token_invalid"
REASON_CHECK_INCONSISTENT = "token_check_inconsistent"
REASON_NEW_TOKEN_UNUSABLE = "new_token_unusable"

_META_INVALID_TOKEN_CODE = 190
_RECONNECT = "『チャンネル (Meta連携)』の画面でつなぎ直してください"
# 知らせの「次にすること」（token_invalid は別の文）
_NEXT_STEP = {
    REASON_UNEXPECTED_TYPE: "保存されている値を確かめてください",
    REASON_DECRYPT_FAILED: "暗号の鍵の設定を確かめてください",
    REASON_APP_CONFIG_MISSING: "worker の META_APP_ID・META_APP_SECRET の設定を確かめてください",
    REASON_META_API: "続くようなら worker の記録を確かめてください",
    REASON_META_TRANSPORT: "続くようなら worker の記録を確かめてください",
    REASON_CHECK_INCONSISTENT: "続くようなら " + _RECONNECT,
    REASON_NEW_TOKEN_UNUSABLE: "今のアクセストークンを残しました。期限が切れる前に " + _RECONNECT,
}

# Beat schedule の定数（celery_app.py から参照される）
BEAT_SCHEDULE_NAME = "refresh-meta-page-tokens"
# 毎日 03:00 JST（celery_app.timezone=Asia/Tokyo）
BEAT_SCHEDULE_CRON = crontab(hour=3, minute=0)


def _get_sync_engine() -> Engine:
    """同期 DB エンジン。"""
    return create_engine(DATABASE_URL, echo=False)


def _select_tenant_ids(session: Session) -> list[int]:
    """アクティブテナントの id を取得。"""
    result = session.execute(
        text("SELECT id FROM tenants WHERE is_active = true")
    )
    return [int(row[0]) for row in result]


def _select_refresh_targets(session: Session, schema_name: str) -> list[dict[str, Any]]:
    """対象 tenant スキーマからリフレッシュ対象の tenant_meta_config 行を SELECT する。

    対象条件:
      - is_active = true
      - (page_token_expires_at - NOW()) < EXPIRES_WITHIN_DAYS 日 OR
        (NOW() - last_token_refreshed_at) > LAST_REFRESH_OLDER_THAN_DAYS 日 OR
        page_token_expires_at IS NULL

    page_token_expires_at が NULL の場合は「いつ切れるか不明 → 念のためリフレッシュ」
    last_token_refreshed_at が NULL の場合は connected_at を代替に使う（接続から
    50 日以上経っていればリフレッシュ）。
    """
    sql = text(f"""
        SELECT id, tenant_id, page_id, page_name, page_access_token_encrypted,
               page_token_expires_at, last_token_refreshed_at, connected_at
        FROM {schema_name}.tenant_meta_config
        WHERE is_active = TRUE
          AND (
            page_token_expires_at IS NULL
            OR page_token_expires_at - NOW() < INTERVAL '{EXPIRES_WITHIN_DAYS} days'
            OR COALESCE(last_token_refreshed_at, connected_at)
               < NOW() - INTERVAL '{LAST_REFRESH_OLDER_THAN_DAYS} days'
          )
    """)
    rows = session.execute(sql).mappings().all()
    return [dict(row) for row in rows]


def _previous_outcome_was_failure(session: Session, schema_name: str, record_id: int) -> bool:
    """窓の中の直前の結果が失敗なら True（今夜の失敗は「続き」）。今夜の記録を書く前に呼ぶ。"""
    sql = text(f"""
        SELECT action
        FROM {schema_name}.audit_logs
        WHERE table_name = 'tenant_meta_config'
          AND record_id = :record_id
          AND action IN (:failed_action, :success_action, :checked_action)
          AND created_at > NOW() - INTERVAL '{CONSECUTIVE_FAILURE_WINDOW_DAYS} days'
        ORDER BY created_at DESC, id DESC
        LIMIT 1
    """)
    row = session.execute(
        sql,
        {
            "record_id": record_id,
            "failed_action": ACTION_REFRESH_FAILED,
            "success_action": ACTION_REFRESHED,
            "checked_action": ACTION_CHECKED,
        },
    ).first()
    return row is not None and row[0] == ACTION_REFRESH_FAILED


def _count_recent_failures(session: Session, schema_name: str, record_id: int) -> int:
    """直近の連続した `token_invalid` の件数。

    直近 CONSECUTIVE_FAILURE_WINDOW_DAYS 日以内の audit_logs を新しい順に見て、
    理由が `token_invalid` の失敗を数える。`meta_token_refreshed` か `meta_token_checked` が
    あればそこで打ち切る。ほかの理由の失敗は数えない（打ち切りもしない）。
    """
    sql = text(f"""
        SELECT action, new_data->>'reason'
        FROM {schema_name}.audit_logs
        WHERE table_name = 'tenant_meta_config'
          AND record_id = :record_id
          AND action IN (:failed_action, :success_action, :checked_action)
          AND created_at > NOW() - INTERVAL '{CONSECUTIVE_FAILURE_WINDOW_DAYS} days'
        ORDER BY created_at DESC, id DESC
    """)
    result = session.execute(
        sql,
        {
            "record_id": record_id,
            "failed_action": ACTION_REFRESH_FAILED,
            "success_action": ACTION_REFRESHED,
            "checked_action": ACTION_CHECKED,
        },
    )
    count = 0
    for action, reason in result:
        if action in (ACTION_REFRESHED, ACTION_CHECKED):
            break
        if action == ACTION_REFRESH_FAILED and reason == REASON_TOKEN_INVALID:
            count += 1
    return count


def _record_audit(
    session: Session,
    schema_name: str,
    *,
    tenant_id: int,
    record_id: int | None,
    action: str,
    new_data: dict[str, Any] | None = None,
) -> None:
    """tenant_NNN.audit_logs に記録（同期版）。

    Cron 実行 user は存在しないので user_id は 0 で固定。
    backend/app/services/audit.py は AsyncSession 専用なので別実装。
    """
    new_json = (
        json.dumps(new_data, ensure_ascii=False, default=str) if new_data else None
    )
    sql = text(f"""
        INSERT INTO {schema_name}.audit_logs
            (tenant_id, user_id, action, table_name, record_id, old_data, new_data)
        VALUES
            (:tenant_id, :user_id, :action, :table_name, :record_id,
             NULL, CAST(:new_data AS jsonb))
    """)
    session.execute(
        sql,
        {
            "tenant_id": tenant_id,
            "user_id": 0,  # cron 実行は user を持たない
            "action": action,
            "table_name": "tenant_meta_config",
            "record_id": record_id,
            "new_data": new_json,
        },
    )


def _update_token(
    session: Session,
    schema_name: str,
    *,
    record_id: int,
    encrypted_token_bytes: bytes,
    new_expires_at: datetime | None,
) -> None:
    """新しい暗号化トークンと有効期限を保存し、last_token_refreshed_at を NOW() に更新。"""
    sql = text(f"""
        UPDATE {schema_name}.tenant_meta_config
        SET page_access_token_encrypted = :token,
            page_token_expires_at = :expires_at,
            last_token_refreshed_at = NOW(),
            updated_at = NOW()
        WHERE id = :id
    """)
    session.execute(
        sql,
        {
            "id": record_id,
            "token": encrypted_token_bytes,
            "expires_at": new_expires_at,
        },
    )


def _deactivate_config(session: Session, schema_name: str, record_id: int) -> None:
    """連続失敗で is_active=false に倒す。"""
    sql = text(f"""
        UPDATE {schema_name}.tenant_meta_config
        SET is_active = FALSE,
            deactivated_at = NOW(),
            updated_at = NOW()
        WHERE id = :id
    """)
    session.execute(sql, {"id": record_id})


def _update_expiry(
    session: Session,
    schema_name: str,
    *,
    record_id: int,
    new_expires_at: datetime | None,
) -> None:
    """札は替えずに、DB の期限だけを Meta の返事に合わせる。"""
    session.execute(
        text(f"""
            UPDATE {schema_name}.tenant_meta_config
            SET page_token_expires_at = :expires_at, updated_at = NOW()
            WHERE id = :id
        """),
        {"id": record_id, "expires_at": new_expires_at},
    )


def _record_failure(
    session: Session,
    schema_name: str,
    row: dict[str, Any],
    reason: str,
    *,
    error: Exception | None = None,
) -> dict[str, Any]:
    """失敗を記録して commit する。`token_invalid` が閾値に達した時だけ接続を切る。

    例外は型の名前と Meta のエラー番号だけを残す（文には URL の鍵が入り得る）。
    """
    record_id = int(row["id"])
    tenant_id = int(row["tenant_id"])
    page_id = row["page_id"]
    new_data: dict[str, Any] = {"page_id": page_id, "reason": reason}
    if isinstance(error, MetaGraphAPIError):
        new_data["meta_error"] = error.to_audit_dict()
    elif error is not None:
        new_data["error"] = type(error).__name__

    continuing = _previous_outcome_was_failure(session, schema_name, record_id)
    _record_audit(
        session, schema_name,
        tenant_id=tenant_id, record_id=record_id, action=ACTION_REFRESH_FAILED,
        new_data=new_data,
    )
    session.commit()
    result = {"status": "failed", "page_id": page_id, "reason": reason, "continuing": continuing}
    if reason != REASON_TOKEN_INVALID:
        return result

    # commit の後に数えるので、今夜の分も含まれる
    failure_count = _count_recent_failures(session, schema_name, record_id)
    result["consecutive_failure_count"] = failure_count
    if failure_count >= CONSECUTIVE_FAILURE_THRESHOLD:
        _deactivate_config(session, schema_name, record_id)
        _record_audit(
            session, schema_name,
            tenant_id=tenant_id, record_id=record_id, action=ACTION_DEACTIVATED,
            new_data={"page_id": page_id, "consecutive_failure_count": failure_count},
        )
        session.commit()
        result["status"] = "deactivated"
    return result


def _meta_failure_reason(error: MetaGraphError) -> str:
    if isinstance(error, MetaGraphConfigError):
        return REASON_APP_CONFIG_MISSING
    if isinstance(error, MetaGraphAPIError):
        return REASON_META_API
    return REASON_META_TRANSPORT


def _expires_at_number(value: Any) -> float | None:
    """`expires_at` が数ならその値。数でなければ None。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _to_datetime(expires_at: float | None) -> datetime | None:
    """0（期限なし）と数でない値は None。"""
    if not expires_at:
        return None
    return datetime.fromtimestamp(expires_at, tz=timezone.utc)


def _record_checked(
    session: Session,
    schema_name: str,
    row: dict[str, Any],
    info: dict[str, Any],
) -> dict[str, Any]:
    """替えない時の後始末。DB の期限を合わせて、点検した記録を残す。"""
    record_id = int(row["id"])
    expires_at = _expires_at_number(info.get("expires_at"))
    current = row.get("page_token_expires_at")
    if expires_at == 0:
        if current is not None:
            _update_expiry(session, schema_name, record_id=record_id, new_expires_at=None)
    elif expires_at is not None:
        actual = _to_datetime(expires_at)
        if current is None or abs(actual - current) >= timedelta(days=1):
            _update_expiry(session, schema_name, record_id=record_id, new_expires_at=actual)
    _record_audit(
        session, schema_name,
        tenant_id=int(row["tenant_id"]), record_id=record_id, action=ACTION_CHECKED,
        new_data={"page_id": row["page_id"], "type": info.get("type"), "expires_at": info.get("expires_at")},
    )
    session.commit()
    return {"status": "checked", "page_id": row["page_id"]}


def _refresh_one_row(
    session: Session,
    schema_name: str,
    row: dict[str, Any],
) -> dict[str, Any]:
    """1 行分の点検と更新。戻り値は集計用のサマリ。

    戻り値 status:
      - "refreshed": 新しい札を保存した
      - "checked": 有効で、替える必要が無い
      - "failed": 失敗を記録した（接続はそのまま）
      - "deactivated": `token_invalid` が続いたので is_active=false にした
    """
    record_id = int(row["id"])
    tenant_id = int(row["tenant_id"])
    page_id = row["page_id"]
    encrypted_token_raw = row["page_access_token_encrypted"]

    # encrypted カラムは BYTEA。psycopg2 は bytes/memoryview を返すので str に直す
    if isinstance(encrypted_token_raw, (memoryview, bytes, bytearray)):
        encrypted_str = bytes(encrypted_token_raw).decode("ascii")
    elif isinstance(encrypted_token_raw, str):
        encrypted_str = encrypted_token_raw
    else:
        return _record_failure(session, schema_name, row, REASON_UNEXPECTED_TYPE)

    try:
        token = encryption.decrypt(encrypted_str)
    except Exception as e:  # EncryptionError / EncryptionConfigurationError 等
        return _record_failure(session, schema_name, row, REASON_DECRYPT_FAILED, error=e)

    try:
        info = asyncio.run(meta_graph.inspect_token(token))
    except MetaGraphError as e:
        return _record_failure(session, schema_name, row, _meta_failure_reason(e), error=e)

    if not info["is_valid"]:
        # 番号と秘密の鍵の組の間違いで切らないよう、札そのものでも確かめる
        try:
            asyncio.run(meta_graph.get_page_subscribed_apps(page_id, token))
        except MetaGraphAPIError as e:
            reason = (REASON_TOKEN_INVALID if e.error_code == _META_INVALID_TOKEN_CODE
                      else REASON_CHECK_INCONSISTENT)
            return _record_failure(session, schema_name, row, reason, error=e)
        except MetaGraphError as e:
            return _record_failure(session, schema_name, row, REASON_CHECK_INCONSISTENT, error=e)
        return _record_failure(session, schema_name, row, REASON_CHECK_INCONSISTENT)

    expires_at = _expires_at_number(info.get("expires_at"))
    threshold = datetime.now(timezone.utc) + timedelta(days=EXPIRES_WITHIN_DAYS)
    if not expires_at or expires_at > threshold.timestamp():
        return _record_checked(session, schema_name, row, info)

    try:
        new_token = asyncio.run(meta_graph.refresh_page_access_token(token))["access_token"]
        new_info = asyncio.run(meta_graph.inspect_token(new_token))
    except MetaGraphError as e:
        return _record_failure(session, schema_name, row, _meta_failure_reason(e), error=e)

    if not (
        new_info["is_valid"]
        and new_info.get("type") == "PAGE"
        and str(new_info.get("profile_id")) == str(page_id)
    ):
        return _record_failure(session, schema_name, row, REASON_NEW_TOKEN_UNUSABLE)

    new_expires_at = _to_datetime(_expires_at_number(new_info.get("expires_at")))
    _update_token(
        session, schema_name,
        record_id=record_id,
        encrypted_token_bytes=encryption.encrypt(new_token).encode("ascii"),
        new_expires_at=new_expires_at,
    )
    _record_audit(
        session, schema_name,
        tenant_id=tenant_id, record_id=record_id, action=ACTION_REFRESHED,
        new_data={"page_id": page_id,
                  "new_expires_at": new_expires_at.isoformat() if new_expires_at else None},
    )
    session.commit()
    return {"status": "refreshed", "page_id": page_id}


def _company_name(session: Session, tenant_id: int) -> str:
    """知らせに載せる会社の名前。引けなければ番号で書く。"""
    try:
        name = session.execute(
            text("SELECT company_name FROM public.tenants WHERE id = :id"), {"id": tenant_id}
        ).scalar()
    except Exception:  # noqa: BLE001 - 名前が引けなくても知らせは出す
        session.rollback()
        name = None
    return name or f"会社 {tenant_id}"


def _notice(result: dict[str, Any]) -> str | None:
    """1 件の結果を知らせの文にする。知らせない結果は None。札と鍵は入れない。"""
    status, reason = result["status"], result.get("reason")
    if status == "deactivated":
        return f"接続が無効のまま {result['consecutive_failure_count']} 回続いたので切りました。{_RECONNECT}"
    if status != "failed":
        return None
    if reason == "unexpected":
        return f"点検で予期しない例外が出ました（{result.get('error')}）。worker の記録を確かめてください"
    if reason == REASON_TOKEN_INVALID:
        nights = max(CONSECUTIVE_FAILURE_THRESHOLD - result.get("consecutive_failure_count", 0), 1)
        return f"接続が無効になっています。あと{nights}晩続くと切れます。{_RECONNECT}"
    if result.get("continuing"):
        return None
    return f"接続の点検に失敗しました（{reason}）。接続は切っていません。{_NEXT_STEP.get(reason, '')}"


def _process_tenant(
    session: Session,
    tenant_id: int,
) -> dict[str, Any]:
    """1 テナント分の点検と更新。戻り値は集計サマリ。"""
    schema_name = f"tenant_{tenant_id:03d}"
    set_tenant_context_sync(session, tenant_id)

    targets = _select_refresh_targets(session, schema_name)
    summary = {
        "tenant_id": tenant_id,
        "scanned": len(targets),
        "refreshed": 0,
        "checked": 0,
        "failed": 0,
        "deactivated": 0,
        "rows": [],
        "notices": [],
    }
    notices: list[tuple[str, str]] = []  # (ページの名前, 起きたこと)
    for row in targets:
        try:
            r = _refresh_one_row(session, schema_name, row)
        except Exception as e:  # noqa: BLE001 - safety net、バッチを止めないため
            # 例外の文と traceback には札が入り得るので、型の名前だけを残す
            logger.error(
                "tenant=%s tenant_meta_config.id=%s で予期しないエラー: %s",
                tenant_id, row.get("id"), type(e).__name__,
            )
            r = {"status": "failed", "page_id": row.get("page_id"),
                 "reason": "unexpected", "error": type(e).__name__}
            try:
                session.rollback()
            except Exception:  # noqa: BLE001
                pass
        if r["status"] in ("refreshed", "checked", "deactivated"):
            summary[r["status"]] += 1
        else:
            summary["failed"] += 1
        summary["rows"].append(r)
        message = _notice(r)
        if message:
            notices.append((str(row.get("page_name") or row.get("page_id")), message))
    if notices:
        company = _company_name(session, tenant_id)
        summary["notices"] = [f"{company}（{page}）: {message}" for page, message in notices]
    return summary


@shared_task(
    name="app.tasks.refresh_meta_tokens.refresh_all_meta_page_tokens",
    max_retries=3,
)
def refresh_all_meta_page_tokens() -> dict[str, Any]:
    """全テナントの Page Access Token を必要に応じてリフレッシュする。

    Celery Beat により毎日 03:00 JST に実行される。

    Returns:
        集計サマリ:
          {
            "tenants_processed": N,
            "rows_scanned": M,
            "refreshed": X,
            "checked": C,
            "failed": Y,
            "deactivated": Z,
            "by_tenant": [<per-tenant summary>, ...],
          }
    """
    engine = _get_sync_engine()
    Session_ = sessionmaker(engine)

    with Session_() as session:
        tenant_ids = _select_tenant_ids(session)

    overall = {
        "tenants_processed": 0,
        "rows_scanned": 0,
        "refreshed": 0,
        "checked": 0,
        "failed": 0,
        "deactivated": 0,
        "by_tenant": [],
    }
    notices: list[str] = []
    for tenant_id in tenant_ids:
        try:
            with Session_() as session:
                summary = _process_tenant(session, tenant_id)
                overall["tenants_processed"] += 1
                overall["rows_scanned"] += summary["scanned"]
                overall["refreshed"] += summary["refreshed"]
                overall["checked"] += summary.get("checked", 0)
                notices.extend(summary.pop("notices", []))
                overall["failed"] += summary["failed"]
                overall["deactivated"] += summary["deactivated"]
                overall["by_tenant"].append(summary)
        except Exception as e:  # noqa: BLE001 - 1 社の失敗で全体を止めない
            logger.error("テナント %d のトークンリフレッシュに失敗: %s", tenant_id, type(e).__name__)
            notices.append(
                f"会社 {tenant_id}: 点検で予期しない例外が出ました（{type(e).__name__}）。worker の記録を確かめてください"
            )
            overall["tenants_processed"] += 1
            overall["failed"] += 1
            overall["by_tenant"].append({
                "tenant_id": tenant_id,
                "scanned": 0,
                "refreshed": 0,
                "checked": 0,
                "failed": 1,
                "deactivated": 0,
                "error": "tenant_process_failed",
            })

    if notices:
        try:
            discord_notifier.notify_meta_token_events(notices)
        except Exception as e:  # noqa: BLE001 - 知らせの失敗で夜の仕事を失敗にしない
            logger.warning("Meta の接続の知らせを送れなかった: %s", type(e).__name__)

    logger.info(
        "Meta token refresh 完了: tenants=%d scanned=%d refreshed=%d checked=%d failed=%d deactivated=%d",
        overall["tenants_processed"], overall["rows_scanned"], overall["refreshed"],
        overall["checked"], overall["failed"], overall["deactivated"],
    )
    return overall


__all__ = [
    "EXPIRES_WITHIN_DAYS",
    "LAST_REFRESH_OLDER_THAN_DAYS",
    "CONSECUTIVE_FAILURE_THRESHOLD",
    "CONSECUTIVE_FAILURE_WINDOW_DAYS",
    "ACTION_REFRESHED",
    "ACTION_REFRESH_FAILED",
    "ACTION_DEACTIVATED",
    "ACTION_CHECKED",
    "BEAT_SCHEDULE_NAME",
    "BEAT_SCHEDULE_CRON",
    "refresh_all_meta_page_tokens",
]
