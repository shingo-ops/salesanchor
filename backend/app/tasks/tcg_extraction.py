"""
MIG-04 Stage 2: Celery タスク — Gemini 抽出 + 照合。

1 つの source_message に対して:
  1. extraction_jobs から pending の job を取得
  2. status = 'running' に更新
  3. gemini_extraction_svc.extract_message(raw_text) を呼び出し
  4. items を extraction_items に INSERT
  5. extraction_jobs を 'done'/'empty'/'error' に更新
  6. TCG_AUTO_ANALYZE=1 の場合のみ analyze_extraction_job を呼び出して analysis_results を生成

注意:
  - Celery は Redis なしでは動作しない。タスクは「定義」のみ。
  - 検証時は extract_and_analyze_source_message() を直接呼び出すこと。
  - 同期 DB: psycopg2 (DATABASE_URL 環境変数)
  - 全 SQL は tenant_004 スキーマ修飾必須（ADR-154）
  - 解析発火: 環境変数 TCG_AUTO_ANALYZE=1 でのみ有効（既定 OFF）
"""
from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timezone
from typing import NamedTuple

from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.services.ai_assignment import read_line_extraction_model
from app.services.gemini_extraction_svc import extract_message
from app.services.line_analysis_v102_svc import (
    ENGINE_V102,
    get_engine,
    is_v102_prompt_version,
    run_v102_analysis,
    run_v102_extraction,
)
from app.services.tcg_analyzer_svc import analyze_extraction_job, resolve_work_evidence
from app.services.tcg_extraction_record_svc import AttemptRecorder, RecordError, schema_ready
from app.services.tcg_work_reference import (
    WORK_ID_PROMPT_VERSION,
    WORK_ID_PROMPT_VERSIONS,
    load_work_reference,
    reference_digest,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# エラー分類
# ---------------------------------------------------------------------------

_SYSTEM_ERROR_CATEGORIES = {
    "RECORD_WRITE_FAILED": "system_db_error",
    "INPUT_TOO_LARGE": "system_input_error",
    "RESPONSE_TOO_LARGE": "system_input_error",
    "PARSED_TOO_LARGE": "system_input_error",
    "CLAIM_CONFLICT": "system_db_error",
    "ATTEMPT_CONFLICT": "system_db_error",
    "INVALID_RESPONSE": "logic_parse_error",
    "WORK_ID_CONFLICT": "logic_conflict",
    "REFERENCE_CHANGED": "logic_conflict",
}


def _classify_system_error(code: str) -> str:
    return _SYSTEM_ERROR_CATEGORIES.get(code, "system_unknown")

# ---------------------------------------------------------------------------
# スキーマ定数
# Step 4/5: TCG テーブルは public スキーマに移行済み。
# テスト互換性のため TCG_SCHEMA 属性を維持する（monkeypatch.setattr 対象）。
# ---------------------------------------------------------------------------
TCG_SCHEMA = "public"

# ---------------------------------------------------------------------------
# 同期 DB エンジン
# ---------------------------------------------------------------------------

_DB_URL_RAW = os.environ.get(
    "TCG_DB_URL",
    os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg2://myapp_user:password@localhost:5432/myapp_db",
    ),
)
# asyncpg → psycopg2 に置換（async URL が渡された場合の安全策）
_DB_URL = _DB_URL_RAW.replace("postgresql+asyncpg", "postgresql+psycopg2").replace(
    "asyncpg://", "psycopg2://"
)

_engine = create_engine(_DB_URL, echo=False)


def _get_sync_session() -> Session:
    return Session(_engine)


# ---------------------------------------------------------------------------
# コアロジック（Celery 非依存）
# ---------------------------------------------------------------------------


def extract_and_analyze_source_message(source_message_id: str) -> dict:
    """
    1 通の source_message に対して Gemini 抽出 + 照合を実行する。

    Celery タスクからも直接 Python スクリプトからも呼べる同期関数。

    Returns:
      {
        "extraction_job_id": str | None,
        "status": str,
        "items_count": int,
        "analysis_stats": dict | None,
        "error_message": str | None,
      }
    """
    session = _get_sync_session()
    try:
        return _run_extraction(session, source_message_id)
    except Exception:
        logger.exception("[tcg_extraction] unexpected error for sm=%s", source_message_id)
        return {
            "extraction_job_id": None,
            "status": "error",
            "items_count": 0,
            "analysis_stats": None,
            "error_message": "EXTRACTION_FAILED",
        }
    finally:
        session.close()


def work_schema_ready(session: Session) -> bool:
    count = session.execute(text(f"""
        SELECT count(*) FROM pg_attribute
        WHERE NOT attisdropped AND (
            (attrelid = '{TCG_SCHEMA}.extraction_items'::regclass AND attname IN ('resolved_work_id', 'resolved_product_code'))
            OR (attrelid = '{TCG_SCHEMA}.extraction_jobs'::regclass
                AND attname IN ('work_reference_snapshot', 'work_reference_sha256')))
    """)).scalar_one()
    return count == 4


def _match_rule(pattern: str, pattern_type: str, text: str) -> bool:
    """
    knowledge_rules の pattern_type に従って text にパターンがマッチするか判定する。

    - exact: 完全一致（strip比較）
    - substring: 部分一致
    - prefix: 前方一致
    - regex: 正規表現
    """
    if pattern_type == "exact":
        return text.strip() == pattern.strip()
    if pattern_type == "substring":
        return pattern in text
    if pattern_type == "prefix":
        return text.startswith(pattern)
    if pattern_type == "regex":
        try:
            return re.search(pattern, text) is not None
        except re.error:
            logger.warning("[pre_filter] invalid regex pattern: %r", pattern)
            return False
    return False


def _apply_pre_extraction_filter(session: Session, raw_text: str) -> str | None:
    """
    Gemini 呼び出し前事前フィルタ。

    knowledge_rules テーブルから message_exclude / message_exclude_no_digit カテゴリの
    アクティブなルールを取得し、2層でフィルタリングする。

    層1 (message_exclude):
      パターンにマッチ → 無条件で 'filtered'。

    層2 (message_exclude_no_digit):
      パターンにマッチ かつ raw_text に数字が含まれない → 'filtered'。
      数字が含まれる場合はフィルタしない（在庫情報の可能性）。

    Returns:
      フィルタ判定理由文字列（マッチしたカテゴリ+パターン）、または None（フィルタしない）。
    """
    try:
        filter_rows = session.execute(
            text(
                """
                SELECT category, pattern_type, pattern
                FROM public.knowledge_rules
                WHERE category IN ('message_exclude', 'message_exclude_no_digit')
                  AND is_active = TRUE
                ORDER BY category, pattern
                """
            )
        ).fetchall()
    except Exception as exc:
        # knowledge_rules テーブルが存在しない環境（テスト等）ではスキップ
        logger.debug("[pre_filter] knowledge_rules table not available — skipping filter: %s", exc)
        session.rollback()
        return None

    if not filter_rows:
        return None

    has_digit = re.search(r"\d", raw_text) is not None

    for row in filter_rows:
        category = row[0]
        pattern_type = row[1]
        pattern = row[2]

        if not _match_rule(pattern, pattern_type, raw_text):
            continue

        if category == "message_exclude":
            return f"message_exclude:{pattern!r}"

        if category == "message_exclude_no_digit":
            if not has_digit:
                return f"message_exclude_no_digit:{pattern!r}"
            # 数字ありなら在庫情報の可能性があるのでフィルタしない

    return None


def _context_select_sql() -> str:
    """原文・仕入元ルールを読む SELECT（WHERE 句は呼び出し側が足す）。

    TCG_SCHEMA は呼び出し時に埋め込む（試験が実行時に差し替えるため、import 時に固定しない）。
    """
    return f"""
            SELECT ej.id, sm.raw_text,
                   s.extraction_price_format,
                   s.extraction_qty_format,
                   s.extraction_order_pattern,
                   s.extraction_default_unit,
                   s.extraction_notes,
                   s.extraction_state_format,
                   s.extraction_example_text,
                   s.extraction_ship_format,
                   sc.supplier_id,
                   s.extraction_layout_rules,
                   s.extraction_hard_cases
            FROM {TCG_SCHEMA}.extraction_jobs ej
            JOIN {TCG_SCHEMA}.source_messages sm ON sm.id = ej.source_message_id
            LEFT JOIN public.supplier_channels sc ON sc.id = sm.supplier_channel_id
            LEFT JOIN public.suppliers s ON s.id = sc.supplier_id
"""


class ExtractionContext(NamedTuple):
    """ジョブの原文・仕入元ルール・knowledge リンク・仕入元 ID。"""

    raw_text: str
    supplier_context: dict | None
    knowledge_links: list[dict] | None
    supplier_id: int | None
    # 新しい仕組み（v8 系）だけが読む仕入元ルール。本番 v7 の supplier_context には入れない。
    new_system_rules: dict | None = None


def _build_extraction_context(session: Session, row) -> ExtractionContext:
    """_context_select_sql() の1行から、原文・仕入元ルール・knowledge リンクを組み立てる。"""
    raw_text = row[1] or ""

    # 仕入元抽出ルールを取得して supplier_context を構築
    supplier_context: dict | None = None
    extraction_rules = {
        "extraction_price_format": row[2],
        "extraction_qty_format": row[3],
        "extraction_order_pattern": row[4],
        "extraction_default_unit": row[5],
        "extraction_notes": row[6],
        "extraction_state_format": row[7],
        "extraction_example_text": row[8],
        "extraction_ship_format": row[9],
    }
    if any(v for v in extraction_rules.values()):
        supplier_context = extraction_rules

    # 新しい仕組み専用の2列。supplier_context を作る判定には含めない（本番 v7 に渡る dict を変えない）。
    new_system_rules: dict | None = None
    new_rules = {
        "extraction_layout_rules": row[11],
        "extraction_hard_cases": row[12],
    }
    if any(v for v in new_rules.values()):
        new_system_rules = new_rules

    # Knowledge リンクを取得（supplier_id がある場合のみ）
    knowledge_links: list[dict] | None = None
    supplier_id = row[10]
    if supplier_id is not None:
        kl_rows = session.execute(
            text(
                """
                SELECT kr.category, kr.pattern, kr.normalized_to
                FROM public.supplier_knowledge_links skl
                JOIN public.knowledge_rules kr ON kr.id = skl.knowledge_rule_id
                WHERE skl.supplier_id = :sid AND skl.is_active = TRUE AND kr.is_active = TRUE
                """
            ),
            {"sid": supplier_id},
        ).fetchall()
        if kl_rows:
            knowledge_links = [
                {"category": r[0], "pattern": r[1], "normalized_to": r[2]}
                for r in kl_rows
            ]
    return ExtractionContext(raw_text, supplier_context, knowledge_links, supplier_id, new_system_rules)


def load_extraction_context(session: Session, extraction_job_id: str) -> ExtractionContext | None:
    """extraction_job_id のジョブの原文・仕入元ルール・knowledge リンク・仕入元 ID を読む。

    _run_extraction（本番）と prompt_ab（試験の道具）が共有する。
    ジョブが無ければ None。
    """
    row = session.execute(
        text(_context_select_sql() + "            WHERE ej.id = :ejid\n"),
        {"ejid": extraction_job_id},
    ).fetchone()
    if row is None:
        return None
    return _build_extraction_context(session, row)


def _run_extraction(session: Session, source_message_id: str) -> dict:
    """実際の抽出ロジック。source_message_id に対応する pending job を処理する。"""

    # --- 1. pending job を取得（仕入元抽出ルールも同時取得）---
    row = session.execute(
        text(
            _context_select_sql()
            + """            WHERE ej.source_message_id = :smid
              AND ej.status = 'pending'
            ORDER BY ej.created_at DESC
            LIMIT 1
            """
        ),
        {"smid": source_message_id},
    ).fetchone()

    if row is None:
        logger.warning(
            "[tcg_extraction] no pending job for sm=%s", source_message_id
        )
        return {
            "extraction_job_id": None,
            "status": "no_pending_job",
            "items_count": 0,
            "analysis_stats": None,
            "error_message": "pending extraction_job が見つかりません",
        }

    if not work_schema_ready(session) or not schema_ready(session):
        return {"extraction_job_id": str(row[0]), "status": "pending", "items_count": 0,
                "analysis_stats": None, "error_message": "Extraction record / Work-ID schema migration is not ready"}
    reference = load_work_reference(session, "public")
    extraction_job_id = str(row[0])
    ctx = _build_extraction_context(session, row)
    raw_text, supplier_context = ctx.raw_text, ctx.supplier_context
    knowledge_links, supplier_id = ctx.knowledge_links, ctx.supplier_id

    # C94: 空テキストチェック — strip後0文字なら Gemini スキップ
    # 設計根拠: sold-out-rules-design.md §14.1.2
    if len(raw_text.strip()) == 0:
        session.execute(
            text(
                f"UPDATE {TCG_SCHEMA}.extraction_jobs "
                "SET status = 'empty', extracted_at = NOW(), error_message = NULL "
                "WHERE id = :ej_id"
            ),
            {"ej_id": extraction_job_id},
        )
        session.commit()
        return {
            "extraction_job_id": extraction_job_id,
            "status": "empty",
            "items_count": 0,
            "analysis_stats": None,
            "error_message": None,
        }

    # C95: 事前フィルタ — knowledge_rules の message_exclude / message_exclude_no_digit カテゴリで判定
    # 設計根拠: pre-extraction-filter design
    filtered_reason = _apply_pre_extraction_filter(session, raw_text)
    if filtered_reason is not None:
        session.execute(
            text(
                f"UPDATE {TCG_SCHEMA}.extraction_jobs "
                "SET status = 'filtered', extracted_at = NOW(), error_message = NULL "
                "WHERE id = :ej_id"
            ),
            {"ej_id": extraction_job_id},
        )
        session.commit()
        logger.info(
            "[tcg_extraction] pre-filter matched: ej=%s reason=%s",
            extraction_job_id,
            filtered_reason,
        )
        return {
            "extraction_job_id": extraction_job_id,
            "status": "filtered",
            "items_count": 0,
            "analysis_stats": None,
            "error_message": None,
        }

    recorder = AttemptRecorder(session, extraction_job_id, source_message_id, reference, WORK_ID_PROMPT_VERSION)
    try:
        return _run_recorded_extraction(session, extraction_job_id, raw_text, reference, recorder, supplier_context=supplier_context, knowledge_links=knowledge_links, supplier_id=supplier_id)
    except SoftTimeLimitExceeded:
        code = "SOFT_TIME_LIMIT"
        if recorder is not None:
            recorder.record_error_detail({"category": "system_timeout", "raw": "Celery soft time limit exceeded"})
    except RecordError as exc:
        code = str(exc)
        if recorder is not None:
            recorder.record_error_detail({"category": _classify_system_error(code), "raw": code})
    except Exception:
        logger.exception("[tcg_extraction] record write failed for ej=%s", extraction_job_id)
        code = "RECORD_WRITE_FAILED"
        if recorder is not None:
            recorder.record_error_detail({"category": "system_db_error", "raw": code})
    recorder.fail(code)
    message = "Work ID contradicts explicit source evidence" if code == "WORK_ID_CONFLICT" else code
    return {"extraction_job_id": extraction_job_id, "status": "error", "items_count": 0,
            "analysis_stats": None, "error_message": message}


ANALYSIS_FAILED = "ANALYSIS_FAILED"
ANALYSIS_FAILED_RETRIED = "ANALYSIS_FAILED_RETRIED"


def _record_analysis_failed(session, extraction_job_id) -> None:
    """解析段の失敗を extraction_jobs.error_message に残す（status は 'done' のまま・例外の中身は書かない）。

    この書き込み自体が失敗しても例外は外へ出さない（今の動きを壊さない）。
    """
    try:
        session.execute(
            text(
                f"UPDATE {TCG_SCHEMA}.extraction_jobs SET error_message = :code "
                "WHERE id = :ej AND status = 'done'"
            ),
            {"code": ANALYSIS_FAILED, "ej": extraction_job_id},
        )
        session.commit()
    except Exception:  # noqa: BLE001
        try:
            session.rollback()
        except Exception:  # noqa: BLE001
            pass
        logger.error("[tcg_extraction] ANALYSIS_FAILED の記録に失敗: ej=%s", extraction_job_id)


def _run_v102_extraction(session, extraction_job_id, recorder) -> dict:
    """LINE_ANALYSIS_ENGINE=v102 の抽出。Gemini 段（run_v102_extraction）→ TCG_AUTO_ANALYZE=1 ならシステム段 → 自動配信。

    status（done/empty）・試行の記録・自動配信・停滞回収は v6 と同じ流れに乗せる。Gemini の失敗は例外のまま送出し、
    呼び出し元（_run_extraction）が recorder.fail で status='error' にする。
    """
    extracted = run_v102_extraction(session, extraction_job_id, recorder=recorder)
    analysis_stats = None
    if extracted["status"] in ("done", "empty"):  # 件 0 でも走らせ、投稿の理由 no_items を残す（黙って消える件は最悪）
        if os.environ.get("TCG_AUTO_ANALYZE", "").strip() == "1":
            logger.info("[tcg_extraction] starting v102 analysis for ej=%s", extraction_job_id)
            try:
                analysis_stats = run_v102_analysis(session, extraction_job_id)
            except Exception:
                session.rollback()
                logger.error("extraction_attempt=%s code=ANALYSIS_FAILED", recorder.id)
                _record_analysis_failed(session, extraction_job_id)
                analysis_stats = {"status": "error", "error_code": "ANALYSIS_FAILED"}
            auto_distribute = os.environ.get("TCG_AUTO_DISTRIBUTE", "").strip() == "1"
            if auto_distribute and analysis_stats.get("status") != "error":
                _enqueue_auto_distribute()
        else:
            logger.info("[tcg_extraction] 解析はスキップ（フラグ未設定）: ej=%s", extraction_job_id)
    return {
        "extraction_job_id": extraction_job_id,
        "status": extracted["status"],
        "items_count": extracted["items_count"],
        "analysis_stats": analysis_stats,
        "error_message": None,
    }


def _run_recorded_extraction(session, extraction_job_id, raw_text, reference, recorder, *, supplier_context=None, knowledge_links=None, supplier_id=None):
    if get_engine() == ENGINE_V102:
        return _run_v102_extraction(session, extraction_job_id, recorder)
    model = read_line_extraction_model(session)  # 旧エンジン。v102 は run_v102_extraction が読む
    result = extract_message(raw_text, model=model, work_reference=reference, recorder=recorder, supplier_context=supplier_context, knowledge_links=knowledge_links)
    if result["status"] == "error":
        raise RecordError(result.get("error_code", "INVALID_RESPONSE"))
    digest = reference_digest(reference)
    # Never retain a DB transaction across the external call.
    if result["status"] in ("done", "empty"):
        try:
            current = load_work_reference(session, "public")
            if reference_digest(current) != digest:
                raise RecordError("REFERENCE_CHANGED")
            if result["prompt_version"] in WORK_ID_PROMPT_VERSIONS:
                for item in result["items"]:
                    explicit = resolve_work_evidence(
                        item["raw_product_name"], raw_text, item["line_start"], item["line_end"],
                        None, None, reference["works"],
                    )
                    if explicit and item.get("resolved_work_id") not in (None, int(explicit)):
                        logger.warning(
                            "[tcg_extraction] WORK_ID_CONFLICT for ej=%s: gemini=%s evidence=%s, setting to None",
                            extraction_job_id, item.get("resolved_work_id"), explicit,
                        )
                        item["resolved_work_id"] = None
        except SoftTimeLimitExceeded:
            raise
        except Exception as exc:
            session.rollback()
            result = {**result, "status": "error", "items": [],
                      "error_message": str(exc) if isinstance(exc, RecordError) else "INVALID_RESPONSE"}

    if result["status"] == "error":
        raise RecordError(result["error_message"])
    items = recorder.prepare_items(result["items"])
    final_status = result["status"]  # done / empty / error
    prompt_version = result["prompt_version"]
    error_message = result["error_message"]

    # --- 4. items を extraction_items に INSERT ---
    # リトライ時に前回の stale items を削除（冪等化）
    # FK CASCADE (analysis_results → extraction_items) により紐づく analysis_results も自動削除される
    session.execute(
        text(
            f"DELETE FROM {TCG_SCHEMA}.extraction_items"
            " WHERE extraction_job_id = :ej_id"
        ),
        {"ej_id": extraction_job_id},
    )
    items_inserted = 0
    if items:
        for item in items:
            item_id = item["extraction_item_id"]
            session.execute(
                text(
                    f"""
                    INSERT INTO {TCG_SCHEMA}.extraction_items (
                        id, extraction_job_id,
                        line_start, line_end,
                        raw_product_name, raw_quantity, raw_price,
                        raw_unit, raw_state, raw_memo,
                        raw_work_name, raw_work_source_line_span, resolved_work_id,
                        resolved_product_code, raw_product_code,
                        created_at
                    )
                    VALUES (
                        :id, :ej_id,
                        :line_start, :line_end,
                        :raw_product_name, :raw_quantity, :raw_price,
                        :raw_unit, :raw_state, :raw_memo,
                        :raw_work_name, :raw_work_source_line_span, :resolved_work_id,
                        :resolved_product_code, :raw_product_code,
                        now()
                    )
                    """
                ),
                {
                    "id": item_id,
                    "ej_id": extraction_job_id,
                    "line_start": item["line_start"],
                    "line_end": item["line_end"],
                    "raw_product_name": item["raw_product_name"] or None,
                    "raw_quantity": item["raw_quantity"] or None,
                    "raw_price": item["raw_price"] or None,
                    "raw_unit": item["raw_unit"] or None,
                    "raw_state": item["raw_state"] or None,
                    "raw_memo": item["raw_memo"] or None,
                    "resolved_work_id": item.get("resolved_work_id"),
                    "raw_work_name": item.get("raw_work_name"),
                    "raw_work_source_line_span": item.get("raw_work_source_line_span"),
                    "resolved_product_code": item.get("resolved_product_code"),
                    "raw_product_code": item.get("raw_product_code"),
                },
            )
            items_inserted += 1

    recorder.complete(items)

    # --- 5. extraction_jobs を更新 ---
    now = datetime.now(timezone.utc)
    session.execute(
        text(
            f"""
            UPDATE {TCG_SCHEMA}.extraction_jobs
            SET status         = :status,
                extracted_at   = :extracted_at,
                prompt_version = :prompt_version,
                error_message  = :error_message
            WHERE id = :ej_id
            """
        ),
        {
            "status": final_status,
            "extracted_at": now if final_status != "error" else None,
            "prompt_version": prompt_version,
            "error_message": error_message,
            "ej_id": extraction_job_id,
        },
    )
    session.commit()

    # --- 6. TCG_AUTO_ANALYZE=1 のときのみ照合実行 ---
    analysis_stats = None
    auto_analyze = os.environ.get("TCG_AUTO_ANALYZE", "").strip() == "1"
    if final_status == "done":
        if auto_analyze:
            logger.info(
                "[tcg_extraction] starting analysis for ej=%s", extraction_job_id
            )
            try:
                analysis_stats = analyze_extraction_job(session, extraction_job_id)
            except Exception:
                session.rollback()
                logger.error("extraction_attempt=%s code=ANALYSIS_FAILED", recorder.id)
                _record_analysis_failed(session, extraction_job_id)
                analysis_stats = {"status": "error", "error_code": "ANALYSIS_FAILED"}

            # 解析完了後に自動配信をトリガー（TCG_AUTO_DISTRIBUTE=1 のときのみ）
            auto_distribute = os.environ.get("TCG_AUTO_DISTRIBUTE", "").strip() == "1"
            if auto_distribute and (analysis_stats is None or analysis_stats.get("status") != "error"):
                _enqueue_auto_distribute()
        else:
            logger.info(
                "[tcg_extraction] 解析はスキップ（フラグ未設定）: ej=%s", extraction_job_id
            )

    return {
        "extraction_job_id": extraction_job_id,
        "status": final_status,
        "items_count": items_inserted,
        "analysis_stats": analysis_stats,
        "error_message": error_message,
    }


# ---------------------------------------------------------------------------
# 自動配信エンキュー（Redis 未起動時は no-op）
# ---------------------------------------------------------------------------


def _enqueue_auto_distribute() -> None:
    """
    auto_distribute_after_analysis_task を非同期でエンキューする。

    Redis が起動していない場合は握りつぶしてスキップする。
    """
    try:
        if auto_distribute_after_analysis_task is not None:
            auto_distribute_after_analysis_task.delay()
    except Exception as exc:  # noqa: BLE001
        logger.warning("[tcg_extraction] auto_distribute enqueue skipped: %s", exc)


# ---------------------------------------------------------------------------
# 人が直した後のやり直し → 配信の予約（v102 の投稿だけ。設計 docs/handoff/v102-prod-switch/design.md §13-4）
# ---------------------------------------------------------------------------

DISTRIBUTION_SCHEDULE_KEY = "tcg:distribution:scheduled"  # この間に直した分は、予約済みの1回の配信にまとめる
# 配信が止まってキーが消えなかったときの保険。通常は配信の開始時に消す
DISTRIBUTION_SCHEDULE_KEY_TTL_SECONDS = 600
DISTRIBUTION_DELAY_SECONDS = 60
REDIS_TIMEOUT_SECONDS = 2
_DEFAULT_REDIS_URL = "redis://redis:6379/0"


def _get_redis_client():
    import redis  # noqa: PLC0415

    return redis.from_url(
        os.environ.get("REDIS_URL", _DEFAULT_REDIS_URL), decode_responses=True,
        socket_timeout=REDIS_TIMEOUT_SECONDS, socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
    )


def _release_distribution_schedule(client=None) -> None:
    """予約のキーを消す。Redis が使えなくても止めない（TTL で消える）。"""
    try:
        (client or _get_redis_client()).delete(DISTRIBUTION_SCHEDULE_KEY)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[tcg_extraction] distribution schedule key release failed: %s", exc)


def schedule_distribution() -> bool:
    """TCG_AUTO_DISTRIBUTE=1 のとき、60秒後に自動配信を1回だけ積む。予約済み（Redis のキーが取れない）なら積まない。

    Redis が使えないときは警告だけ出して積まない（_enqueue_auto_distribute と同じ扱い）。積んだら True。
    """
    if os.environ.get("TCG_AUTO_DISTRIBUTE", "").strip() != "1":
        return False
    try:
        client = _get_redis_client()
        if not client.set(DISTRIBUTION_SCHEDULE_KEY, "1", nx=True, ex=DISTRIBUTION_SCHEDULE_KEY_TTL_SECONDS):
            logger.info("[tcg_extraction] 配信は予約済みのため積みません")
            return False
    except Exception as exc:  # noqa: BLE001
        logger.warning("[tcg_extraction] distribution schedule skipped: %s", exc)
        return False
    try:
        if scheduled_distribution_task is None:
            raise RuntimeError("配信タスクが未登録です")
        scheduled_distribution_task.apply_async(countdown=DISTRIBUTION_DELAY_SECONDS)
    except Exception as exc:  # noqa: BLE001
        _release_distribution_schedule(client)  # 積めなかったのにキーだけ残ると、次の直しも積まれなくなる
        logger.warning("[tcg_extraction] distribution schedule enqueue failed: %s", exc)
        return False
    return True


def _publish_review_changed() -> None:
    """ADR-1016: 要確認の一覧と在庫表が変わったことを合図する。失敗しても仕事は失敗させない。"""
    try:
        from app.realtime.publisher import publish_change_sync
        from app.realtime.topics import TASK_TOPICS, TOPIC_TCG_INVENTORY

        publish_change_sync("tcg.review", "global")
        publish_change_sync(TOPIC_TCG_INVENTORY, TASK_TOPICS[TOPIC_TCG_INVENTORY])
    except Exception as exc:  # noqa: BLE001
        logger.warning("[tcg_extraction] realtime publish skipped: %s", exc)


def reanalyze_v102_job(extraction_job_id: str) -> dict:
    """v102 の投稿のシステム段をやり直し（Gemini は呼ばない）、配信を予約する。v6 の投稿・投稿なしは何もしない。"""
    session = _get_sync_session()
    try:
        row = session.execute(
            text(f"SELECT prompt_version FROM {TCG_SCHEMA}.extraction_jobs WHERE id = :ej"), {"ej": extraction_job_id}
        ).first()
        if row is None or not is_v102_prompt_version(row[0]):
            logger.info("[tcg_extraction] v102 以外の投稿のためやり直しません: ej=%s", extraction_job_id)
            return {"extraction_job_id": extraction_job_id, "status": "skipped", "analysis_stats": None, "scheduled": False}
        stats = run_v102_analysis(session, extraction_job_id)
        # 解析が通ったので、解析失敗の印（ANALYSIS_FAILED / _RETRIED）だけを消す。ほかの error_message は消さない
        session.execute(
            text(
                f"UPDATE {TCG_SCHEMA}.extraction_jobs SET error_message = NULL "
                "WHERE id = :ej AND error_message IN ('ANALYSIS_FAILED', 'ANALYSIS_FAILED_RETRIED')"
            ),
            {"ej": extraction_job_id},
        )
        session.commit()
    finally:
        session.close()
    _publish_review_changed()
    return {
        "extraction_job_id": extraction_job_id, "status": "reanalyzed", "analysis_stats": stats,
        "scheduled": schedule_distribution(),
    }


def enqueue_v102_reanalyze(extraction_job_id: str) -> None:
    """人の判断を保存した後に呼ぶ。やり直しのタスクを積む。Redis が使えなくても保存は成功させる（警告のみ）。"""
    try:
        if v102_reanalyze_after_correction_task is not None:
            v102_reanalyze_after_correction_task.delay(extraction_job_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[tcg_extraction] v102 reanalyze enqueue skipped: %s", exc)


def _run_auto_distribution() -> dict:
    """run_distribution を1回、ワンショットのエンジンで実行する（自動配信と予約配信で共通）。"""
    import asyncio  # noqa: PLC0415

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: PLC0415

    from app.database import DATABASE_URL  # noqa: PLC0415
    from app.services.tcg_distribution_svc import run_distribution  # noqa: PLC0415

    async def _run() -> dict:
        # asyncio.run() は新規イベントループを作成するため、
        # モジュールレベルの AsyncSessionLocal（エンジンが旧ループに紐付き）を
        # そのまま使うと RuntimeError: attached to a different loop が発生する。
        # 回避策: ワンショット用エンジン＋セッションをここで生成し、finally で確実に破棄する。
        _connect_args: dict = {
            "prepared_statement_cache_size": 0,
            "server_settings": {"application_name": "salesanchor_celery_distribute"},
        }
        _engine = create_async_engine(
            DATABASE_URL,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=0,
            connect_args=_connect_args,
        )
        _Session = async_sessionmaker(_engine, expire_on_commit=False)
        try:
            async with _Session() as db:
                return await run_distribution(db)
        finally:
            await _engine.dispose()

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# Celery タスク定義 (Redis 未起動時は登録のみ)
# ---------------------------------------------------------------------------

try:
    from app.celery_app import celery_app

    @celery_app.task(
        name="tcg.extract_source_message",
        bind=True,
        max_retries=2,
        default_retry_delay=30,
        time_limit=330,
        soft_time_limit=300,
    )
    def extract_source_message_task(self, source_message_id: str) -> dict:
        """
        Celery タスク: 1 通の source_message を Gemini 抽出 + 照合する。

        Redis 起動時のみ .delay() で非同期実行可能。
        """
        try:
            result = extract_and_analyze_source_message(source_message_id)
            _publish_review_changed()
            return result
        except Exception as exc:
            logger.exception(
                "[tcg_extraction] task failed for sm=%s: %s", source_message_id, exc
            )
            raise self.retry(exc=exc) from exc

    @celery_app.task(
        name="tcg.v102_reanalyze_after_correction",
        bind=True,
        max_retries=2,
        default_retry_delay=30,
        time_limit=330,
        soft_time_limit=300,
    )
    def v102_reanalyze_after_correction_task(self, extraction_job_id: str) -> dict:
        """
        Celery タスク: 人が直した v102 の投稿のシステム段をやり直し、is_current を付け直し、配信を予約する。
        """
        try:
            return reanalyze_v102_job(extraction_job_id)
        except Exception as exc:
            logger.exception("[tcg_extraction] v102 reanalyze failed for ej=%s: %s", extraction_job_id, exc)
            raise self.retry(exc=exc) from exc

    @celery_app.task(
        name="tcg.error_report_reanalyze_and_verify",
        bind=True,
        max_retries=0,
        time_limit=330,
        soft_time_limit=300,
    )
    def error_report_reanalyze_and_verify_task(self, report_id: str) -> dict:
        """
        Celery タスク（ADR-1025 便2）: 誤り報告の行を v102 で再解析し、報告の項目ごとに照合して
        events・status に残し、Discord へ結果を送る。再試行はしない（失敗は unresolved として残る）。
        """
        from app.services.analysis_error_report_verify import run_reanalyze_and_verify  # noqa: PLC0415

        return run_reanalyze_and_verify(
            report_id, reanalyze=reanalyze_v102_job, session_factory=_get_sync_session,
        )

    @celery_app.task(
        name="tcg.auto_distribute_after_analysis",
        bind=True,
        max_retries=1,
        default_retry_delay=60,
        time_limit=600,
        soft_time_limit=540,
    )
    def auto_distribute_after_analysis_task(self) -> dict:
        """
        Celery タスク: 解析完了後の自動配信。

        run_distribution() の安全装置（#8/#8b/#8c）が pending job の残存を検知した場合は
        スキップ扱いとなり、次の extraction 完了時に再トリガーされる。
        Redis 起動時のみ .delay() で非同期実行可能。
        """
        try:
            result = _run_auto_distribution()
            logger.info("[tcg_extraction] auto_distribute result: %s", result)
            return result
        except Exception as exc:
            logger.exception("[tcg_extraction] auto_distribute failed: %s", exc)
            raise self.retry(exc=exc) from exc

    @celery_app.task(
        name="tcg.scheduled_distribution",
        bind=True,
        max_retries=1,
        default_retry_delay=60,
        time_limit=600,
        soft_time_limit=540,
    )
    def scheduled_distribution_task(self) -> dict:
        """
        Celery タスク: 人が直した後に予約された配信（schedule_distribution が積む）。

        開始の直前に予約のキーを消す。これ以降の直しは新しい予約になり、この配信が読み始めた後の直しも取りこぼさない。
        """
        _release_distribution_schedule()
        try:
            result = _run_auto_distribution()
            logger.info("[tcg_extraction] scheduled_distribution result: %s", result)
            return result
        except Exception as exc:
            logger.exception("[tcg_extraction] scheduled_distribution failed: %s", exc)
            raise self.retry(exc=exc) from exc

except Exception as _celery_init_err:  # noqa: BLE001
    # Redis 未起動 / Celery 初期化失敗時はタスクなしでモジュールのみ提供
    logger.warning(
        "[tcg_extraction] Celery task registration skipped: %s", _celery_init_err
    )
    extract_source_message_task = None  # type: ignore[assignment]
    auto_distribute_after_analysis_task = None  # type: ignore[assignment]
    v102_reanalyze_after_correction_task = None  # type: ignore[assignment]
    scheduled_distribution_task = None  # type: ignore[assignment]
    error_report_reanalyze_and_verify_task = None  # type: ignore[assignment]


__all__ = [
    "extract_and_analyze_source_message",
    "extract_source_message_task",
    "auto_distribute_after_analysis_task",
    "v102_reanalyze_after_correction_task",
    "scheduled_distribution_task",
    "error_report_reanalyze_and_verify_task",
    "enqueue_v102_reanalyze",
    "schedule_distribution",
]
