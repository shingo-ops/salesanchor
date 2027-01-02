from __future__ import annotations

"""
リード管理API（CRUD＋案件変換）。

テナントスキーマの leads テーブルに対する操作を提供する。
見込度ランク（prospect_rank）は登録/更新時に温度感・規模・返信速度等から自動算出。

変更履歴:
  2026-04-16: 初版作成（Phase 1）
  2026-04-27: Phase 1-B-2 Step 5d — リード変換時の旧 customer_id 経路撤去
    （resolver / customer 経路廃止、company_id + contact_id を唯一の正に）
"""

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import NamedTuple, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    is_postgresql,
    require_permission,
    reset_tenant_context,
    tenant_table_ref,
)
from app.cache import invalidate_dashboard_cache
from app.database import get_db
from app.models import User
from app.schemas.lead import (
    LeadConvertRequest,
    LeadCreate,
    LeadMergePreview,
    LeadResponse,
    LeadStatsResponse,
    LeadStatus,
    LeadUpdate,
    SalesFormOptionResponse,
    SalesFormSelectionResponse,
)
from app.services import channel_masters, encryption, meta_graph
from app.services import messaging_window as mw
from app.services.attachment_file_serving import load_and_serve_lead_attachment
from app.services.audit import record_audit_log
from app.services.channel_masters import normalize_channel_type_value
from app.services.country_codes import parse_country_code
from app.services.customer_conversion import is_registration_completed, promote_lead_if_customer
from app.services.inbox_attachment_url import build_signed_attachment_path
from app.services.meta_graph import (
    MetaGraphAPIError,
    MetaGraphError,
    MetaGraphRateLimitError,
    MetaGraphTimeoutError,
    MetaGraphTransportError,
)
from app.services.tenant_users import ensure_user_in_tenant

logger = logging.getLogger(__name__)
router = APIRouter()

# ADR-072 Phase 1: ローカル helper を削除し、`tenant_table_ref` を import 使用。


_LEAD_COLUMNS = """
    id, lead_code, customer_name, company_name, email, phone,
    channel_type, initiative, type, status, temperature, estimated_scale, customer_type,
    response_speed, monthly_forecast, amount, currency, expected_close_date, prospect_rank, assigned_to,
    notes, created_at, updated_at,
    next_action, next_action_date, challenge, meeting_memo, meeting_impression,
    cs_memo, sales_form, competitor_check, per_order_amount, monthly_frequency,
    nickname, country, target_titles,
    messenger_link, discord_id,
    instagram_link, whatsapp_link,
    discord_user_id, discord_dm_channel_id,
    discord_role_sync_status, discord_role_sync_at,
    discord_guild_channel_id
"""

_UPDATABLE_COLUMNS = {
    "customer_name", "company_name", "email", "phone",
    "channel_type", "initiative", "type", "status", "temperature", "estimated_scale",
    "customer_type", "response_speed", "monthly_forecast",
    "prospect_rank", "assigned_to", "notes",
    # ADR-015 商談カルテフィールド
    "next_action", "next_action_date", "challenge", "meeting_memo",
    "meeting_impression", "cs_memo", "sales_form", "competitor_check",
    "per_order_amount", "monthly_frequency", "nickname", "country", "target_titles",
    # Migration 090: 連絡先リンク
    "messenger_link", "discord_id",
    # Migration 095: ソーシャルリンク
    "instagram_link", "whatsapp_link",
}


# 自社ディスク保管の添付の、受信時に保存した「印」の形（attachment-storage 便4以来）。
# attachment_url 列にはこの素の形がそのまま入っており、配信用の署名は読み出すたびに
# ここから導出する（DB には保存しない。design.md §2-1「SSOT を崩さない」）。
_SELF_HOSTED_ATTACHMENT_RE = re.compile(r"^/leads/(\d+)/attachments/(\d+)$")


def _resolve_attachment_url(raw_url: str | None, *, tenant_id: int, lead_id: int) -> str | None:
    """自社ディスク保管の添付なら署名付きの配信住所に変換し、それ以外（外部CDNや
    None）はそのまま返す（attachment-delivery 便・design.md §2-5）。
    """
    if not raw_url:
        return raw_url
    m = _SELF_HOSTED_ATTACHMENT_RE.match(raw_url)
    if not m:
        return raw_url
    attachment_id = int(m.group(2))
    return build_signed_attachment_path(
        tenant_id=tenant_id, lead_id=lead_id, attachment_id=attachment_id
    )


def compute_prospect_rank(
    temperature: str | None,
    estimated_scale: str | None,
    customer_type: str | None,
    response_speed: str | None,
    monthly_forecast: Decimal | None,
) -> str:
    """
    旧GAS版のアルゴリズムを踏襲した見込度ランク自動算出。

    ランク:
      A     = 信頼重視 + 大規模 + 24h以内返信
      B+    = 価格重視 + 大規模 + 24h以内返信
      B     = 価格重視 + 中小規模
      B-    = 上記B条件でやや反応鈍い
      仮C   = C判定要因1つ以上 + 顧客タイプ不明
      確定C = C判定要因4つ以上

    C判定要因はネガティブシグナルのみをカウントする。値が None（未設定）は
    ネガティブとはみなさず、カウントしない。これにより新規登録直後で情報
    が揃っていないリードが不当にCランク扱いされないようにしている。
    """
    c_factors = 0
    if response_speed == "3日超":
        c_factors += 1
    if estimated_scale == "Small":
        c_factors += 1
    if monthly_forecast is not None and monthly_forecast < Decimal("100000"):
        c_factors += 1
    # 温度感が明示的に Cold の場合のみペナルティ（Noneは未判定扱い）
    if customer_type == "価格重視" and temperature == "Cold":
        c_factors += 1

    if c_factors >= 4:
        return "確定C"

    if customer_type == "信頼重視" and estimated_scale == "Large" and response_speed == "24h以内":
        return "A"
    if customer_type == "価格重視" and estimated_scale == "Large" and response_speed == "24h以内":
        return "B+"
    if customer_type == "価格重視" and estimated_scale in ("Small", "Medium"):
        return "B-" if temperature == "Cold" else "B"

    if c_factors >= 1 and customer_type is None:
        return "仮C"

    return "B"


def _enum_to_str(value):
    """Enum型なら値を文字列化、そうでなければそのまま返す。"""
    if value is None:
        return None
    return value.value if hasattr(value, "value") else value


async def _ensure_country_code_in_master(db: AsyncSession, country_code: str | None) -> str | None:
    """public.countries に存在する alpha-2 だけを通す。

    schema 側の parse_country_code で alpha-2 化したうえで、SSOT の国台帳に
    実在するコードかを追加確認する。
    """
    if country_code is None:
        return None
    normalized = parse_country_code(country_code)
    if normalized is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="country は ISO 3166-1 alpha-2 または国名で指定してください",
        )
    result = await db.execute(
        text(
            "SELECT 1 FROM public.countries "
            "WHERE code = :code AND is_active = TRUE"
        ),
        {"code": normalized},
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="指定された country は国台帳に存在しません",
        )
    return normalized


async def _ensure_channel_type_in_master(
    db: AsyncSession,
    tenant_id: int,
    channel_type: str | None,
    *,
    existing_value: str | None = None,
) -> str | None:
    """channel_masters に存在する値だけを通す。

    既存値が legacy のまま残っている場合は、未変更の保存を壊さないため
    その値と同じなら通す。`whatsapp_personal` / `whatsapp_business` は
    canonical `whatsapp` に寄せる。
    """
    normalized = normalize_channel_type_value(channel_type)
    if normalized is None:
        return None
    if existing_value is not None and normalized == existing_value:
        return normalized

    if await channel_masters.get_channel(db, tenant_id, normalized) is not None:
        return normalized

    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail="channel_type はチャネル台帳に存在する値を指定してください",
    )


@router.get(
    "/leads",
    response_model=list[LeadResponse],
    dependencies=[Depends(require_permission("leads.view"))],
)
async def list_leads(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    assigned_to: int | None = Query(default=None),
    search: str | None = Query(default=None, max_length=255),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """リード一覧を取得する"""
    offset = (page - 1) * per_page
    conditions = []
    params: dict = {"limit": per_page, "offset": offset}

    if status_filter:
        conditions.append("status = :status")
        params["status"] = status_filter
    if assigned_to:
        conditions.append("assigned_to = :assigned_to")
        params["assigned_to"] = assigned_to
    if search:
        conditions.append(
            "(customer_name ILIKE :search OR company_name ILIKE :search "
            "OR email ILIKE :search OR lead_code ILIKE :search)"
        )
        params["search"] = f"%{search}%"

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    leads_t = tenant_table_ref(db, tenant_id, "leads")
    result = await db.execute(
        text(f"""
            SELECT {_LEAD_COLUMNS}
            FROM {leads_t}
            {where_clause}
            ORDER BY updated_at DESC
            LIMIT :limit OFFSET :offset
        """),
        params,
    )
    rows = result.mappings().all()

    # ADR-107: 顧客優先度スコアをバッチ取得してマージ
    lead_ids = [r["id"] for r in rows]
    scores_map: dict = {}
    if lead_ids:
        scores_t = tenant_table_ref(db, tenant_id, "customer_scores")
        scores_q = await db.execute(
            text(
                f"""
                SELECT lead_id, score, confidence, tier, signal_summary,
                       sample_size, is_cold_start, override_score, override_note,
                       scored_at
                FROM {scores_t}
                WHERE lead_id = ANY(:ids)
                """
            ),
            {"ids": lead_ids},
        )
        for sr in scores_q.mappings().all():
            sig = sr["signal_summary"]
            scores_map[sr["lead_id"]] = {
                "lead_id": sr["lead_id"],
                "score": float(sr["score"]),
                "confidence": float(sr["confidence"]),
                "tier": sr["tier"],
                "signal_summary": sig if isinstance(sig, dict) else {},
                "sample_size": sr["sample_size"],
                "is_cold_start": sr["is_cold_start"],
                "override_score": float(sr["override_score"]) if sr["override_score"] is not None else None,
                "override_note": sr["override_note"],
                "scored_at": sr["scored_at"].isoformat() if sr["scored_at"] else None,
            }

    leads = []
    for row in rows:
        lead_data = dict(row)
        lead_data["priority_score"] = scores_map.get(row["id"])
        leads.append(LeadResponse(**lead_data))
    return leads


@router.get(
    "/leads/sales-form-options",
    response_model=list[SalesFormOptionResponse],
    dependencies=[Depends(require_permission("leads.view"))],
)
async def list_sales_form_options(
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
) -> list[SalesFormOptionResponse]:
    """テナント別 sales_form 選択肢マスタ一覧を取得する（is_active=True のみ）"""
    options_t = tenant_table_ref(db, tenant_id, "tenant_sales_form_options")
    result = await db.execute(
        text(f"""
            SELECT id, label, value, sort_order, is_active
            FROM {options_t}
            WHERE tenant_id = :tenant_id AND is_active = TRUE
            ORDER BY sort_order
        """),
        {"tenant_id": tenant_id},
    )
    return [SalesFormOptionResponse(**row) for row in result.mappings().all()]


async def _fetch_lead_selections(
    db: AsyncSession,
    tenant_id: int,
    lead_id: int,
) -> list[SalesFormSelectionResponse]:
    """指定リードの sales_form 選択状態を取得する内部ヘルパー。"""
    selections_t = tenant_table_ref(db, tenant_id, "lead_sales_form_selections")
    options_t = tenant_table_ref(db, tenant_id, "tenant_sales_form_options")
    result = await db.execute(
        text(f"""
            SELECT ls.option_id,
                   o.value  AS option_value,
                   o.label  AS option_label,
                   ls.other_text
            FROM {selections_t} ls
            JOIN {options_t} o ON o.id = ls.option_id
            WHERE ls.lead_id = :lead_id
            ORDER BY o.sort_order
        """),
        {"lead_id": lead_id},
    )
    return [SalesFormSelectionResponse(**row) for row in result.mappings().all()]


async def _fetch_sales_form_options(
    db: AsyncSession,
    tenant_id: int,
) -> list[SalesFormOptionResponse]:
    """テナント別選択肢マスタを取得する内部ヘルパー。"""
    options_t = tenant_table_ref(db, tenant_id, "tenant_sales_form_options")
    result = await db.execute(
        text(f"""
            SELECT id, label, value, sort_order, is_active
            FROM {options_t}
            WHERE tenant_id = :tenant_id AND is_active = TRUE
            ORDER BY sort_order
        """),
        {"tenant_id": tenant_id},
    )
    return [SalesFormOptionResponse(**row) for row in result.mappings().all()]


@router.get(
    "/leads/{lead_id}",
    response_model=LeadResponse,
    dependencies=[Depends(require_permission("leads.view"))],
)
async def get_lead(
    lead_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """リード詳細を取得する"""
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    result = await db.execute(
        text(f"SELECT {_LEAD_COLUMNS} FROM {leads_t} WHERE id = :id"),
        {"id": lead_id},
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:lead")

    # ADR-108 Phase B-1: 複数選択データ + 選択肢マスタを付加
    lead_dict = dict(row)
    lead_dict["sales_form_selections"] = await _fetch_lead_selections(db, tenant_id, lead_id)
    lead_dict["sales_form_options"] = await _fetch_sales_form_options(db, tenant_id)
    lead_dict["registration_completed"] = await is_registration_completed(db, tenant_id, lead_id)
    return LeadResponse(**lead_dict)


@router.post(
    "/leads",
    response_model=LeadResponse,
    status_code=201,
    dependencies=[Depends(require_permission("leads.create"))],
)
async def create_lead(
    data: LeadCreate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """リードを登録する（lead_codeは自動採番、prospect_rankは自動算出）"""
    if _enum_to_str(data.status) == LeadStatus.existing_customer.value:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="existing_customer_is_automatic",
        )
    await ensure_user_in_tenant(db, data.assigned_to, tenant_id)
    rank = compute_prospect_rank(
        _enum_to_str(data.temperature),
        _enum_to_str(data.estimated_scale),
        _enum_to_str(data.customer_type),
        _enum_to_str(data.response_speed),
        data.monthly_forecast,
    )
    country_code = await _ensure_country_code_in_master(db, data.country)
    channel_type = await _ensure_channel_type_in_master(db, tenant_id, data.channel_type)

    leads_t = tenant_table_ref(db, tenant_id, "leads")
    result = await db.execute(
        text(f"""
            INSERT INTO {leads_t} (
                tenant_id, customer_name, company_name, email, phone,
                channel_type, initiative, type, status, temperature, estimated_scale, customer_type,
                response_speed, monthly_forecast, prospect_rank, assigned_to, notes, country
            )
            VALUES (
                :tenant_id, :customer_name, :company_name, :email, :phone,
                :channel_type, :initiative, :type, :status, :temperature, :estimated_scale, :customer_type,
                :response_speed, :monthly_forecast, :prospect_rank, :assigned_to, :notes, :country
            )
            RETURNING id
        """),
        {
            "tenant_id": tenant_id,
            "customer_name": data.customer_name,
            "company_name": data.company_name,
            "email": data.email,
            "phone": data.phone,
            "channel_type": channel_type,
            "initiative": data.initiative,
            "type": _enum_to_str(data.type),
            "status": _enum_to_str(data.status),
            "temperature": _enum_to_str(data.temperature),
            "estimated_scale": _enum_to_str(data.estimated_scale),
            "customer_type": _enum_to_str(data.customer_type),
            "response_speed": _enum_to_str(data.response_speed),
            "monthly_forecast": data.monthly_forecast,
            "prospect_rank": rank,
            "assigned_to": data.assigned_to,
            "notes": data.notes,
            "country": country_code,
        },
    )
    new_id = result.scalar_one()

    # lead_code = LD-00001 形式で自動採番（Python側で生成してDB非依存）
    await db.execute(
        text(f"UPDATE {leads_t} SET lead_code = :code WHERE id = :id"),
        {"code": f"LD-{new_id:05d}", "id": new_id},
    )

    fetched = await db.execute(
        text(f"SELECT {_LEAD_COLUMNS} FROM {leads_t} WHERE id = :id"),
        {"id": new_id},
    )
    row = fetched.mappings().first()

    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="create", table_name="leads", record_id=new_id,
        new_data=data.model_dump(exclude_none=True, mode="json"),
    )
    # ADR-072: commit の後に db を使わないよう、返事に入れる値は commit の前に読む
    registration_completed = await is_registration_completed(db, tenant_id, new_id)
    await db.commit()
    await invalidate_dashboard_cache(tenant_id)
    try:
        from app.services.sse_pubsub import publish_leads_update
        await publish_leads_update(tenant_id)
    except Exception:
        logging.warning("[Leads] SSE publish 失敗（リード作成継続）: tenant_id=%s", tenant_id)

    return LeadResponse(**row, registration_completed=registration_completed)


@router.patch(
    "/leads/{lead_id}",
    response_model=LeadResponse,
    dependencies=[Depends(require_permission("leads.update"))],
)
async def update_lead(
    lead_id: int,
    data: LeadUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """リード情報を更新する（部分更新、prospect_rankは自動再計算）"""
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    old_result = await db.execute(
        text(f"SELECT {_LEAD_COLUMNS} FROM {leads_t} WHERE id = :id"),
        {"id": lead_id},
    )
    old_row = old_result.mappings().first()
    if not old_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:lead")

    update_data = data.model_dump(exclude_unset=True)
    if "assigned_to" in update_data:
        await ensure_user_in_tenant(db, update_data["assigned_to"], tenant_id)
    # ADR-108 Phase B-1: sales_form_selections は _UPDATABLE_COLUMNS 外で個別処理
    sales_form_selections_data = update_data.pop("sales_form_selections", None)
    close_reason_memo = update_data.pop("close_reason_memo", None)
    close_reasons_input = update_data.pop("close_reasons", None)
    update_data = {k: v for k, v in update_data.items() if k in _UPDATABLE_COLUMNS}
    if not update_data and sales_form_selections_data is None and close_reasons_input is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="no_fields_to_update")

    # Enum→文字列変換
    for key in ("type", "status", "temperature", "estimated_scale", "customer_type", "response_speed"):
        if key in update_data and update_data[key] is not None:
            update_data[key] = _enum_to_str(update_data[key])
    if "country" in update_data:
        update_data["country"] = await _ensure_country_code_in_master(db, update_data["country"])
    if "channel_type" in update_data:
        update_data["channel_type"] = await _ensure_channel_type_in_master(
            db,
            tenant_id,
            update_data["channel_type"],
            existing_value=old_row["channel_type"],
        )

    new_status_raw = update_data.get("status")
    new_status = _enum_to_str(new_status_raw)
    old_status = old_row["status"]
    # ADR-1091: 手で既存顧客にはできない（今が既存顧客で同じ値を送るのは通す）
    if (
        new_status == LeadStatus.existing_customer.value
        and old_status != LeadStatus.existing_customer.value
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="existing_customer_is_automatic",
        )
    is_lost_transition = new_status == LeadStatus.lost.value and old_status != LeadStatus.lost.value

    if is_lost_transition:
        if not close_reasons_input:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="失注遷移時は close_reasons（主因1件必須）が必要です",
            )
        primary_count = sum(1 for r in close_reasons_input if r.get("is_primary"))
        if primary_count != 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"主因（is_primary: true）はちょうど1件必要です（{primary_count}件指定）",
            )
        if not close_reason_memo:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="失注遷移時は close_reason_memo が必要です",
            )

    # prospect_rank再計算（リード属性のいずれかが変わった場合）
    rank_fields = {"temperature", "estimated_scale", "customer_type", "response_speed", "monthly_forecast"}
    if rank_fields & update_data.keys():
        merged = {
            "temperature": update_data.get("temperature", old_row["temperature"]),
            "estimated_scale": update_data.get("estimated_scale", old_row["estimated_scale"]),
            "customer_type": update_data.get("customer_type", old_row["customer_type"]),
            "response_speed": update_data.get("response_speed", old_row["response_speed"]),
            "monthly_forecast": update_data.get("monthly_forecast", old_row["monthly_forecast"]),
        }
        update_data["prospect_rank"] = compute_prospect_rank(
            merged["temperature"], merged["estimated_scale"], merged["customer_type"],
            merged["response_speed"], merged["monthly_forecast"],
        )

    # 受信箱「新規」バッジ: 担当が変わったら「開いた」記録を白紙に戻す（design.md §3-2）
    # 同じ人への再保存では戻さない（バッジが無駄に再出現しないため）
    reset_assignment_badge = (
        "assigned_to" in update_data
        and update_data["assigned_to"] != old_row["assigned_to"]
    )

    # leads テーブル更新（update_data が空の場合は selections のみ更新）
    if update_data:
        set_clauses = ", ".join(f"{k} = :{k}" for k in update_data)
        if reset_assignment_badge:
            set_clauses += ", assignment_opened_at = NULL"
        update_data["id"] = lead_id
        result = await db.execute(
            text(f"""
                UPDATE {leads_t} SET {set_clauses}, updated_at = NOW()
                WHERE id = :id
                RETURNING {_LEAD_COLUMNS}
            """),
            update_data,
        )
        row = result.mappings().first()
    else:
        # selections のみ更新: leads テーブルの updated_at だけ更新
        result = await db.execute(
            text(f"UPDATE {leads_t} SET updated_at = NOW() WHERE id = :id RETURNING {_LEAD_COLUMNS}"),
            {"id": lead_id},
        )
        row = result.mappings().first()
        update_data["id"] = lead_id

    if close_reasons_input and is_lost_transition:
        close_reasons_t = tenant_table_ref(db, tenant_id, "close_reasons")
        deal_close_reasons_t = tenant_table_ref(db, tenant_id, "deal_close_reasons")

        await db.execute(
            text(f"DELETE FROM {deal_close_reasons_t} WHERE lead_id = :lid"),
            {"lid": lead_id},
        )
        for reason in close_reasons_input:
            reason_check = await db.execute(
                text(f"SELECT id FROM {close_reasons_t} WHERE id = :rid AND is_active = true"),
                {"rid": reason["reason_id"]},
            )
            if not reason_check.first():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"close_reason id={reason['reason_id']} が見つかりません",
                )
            await db.execute(
                text(f"""
                    INSERT INTO {deal_close_reasons_t} (lead_id, reason_id, is_primary)
                    VALUES (:lid, :rid, :is_primary)
                """),
                {"lid": lead_id, "rid": reason["reason_id"], "is_primary": reason["is_primary"]},
            )

    # ADR-108 Phase B-1: sales_form_selections 更新
    if sales_form_selections_data is not None:
        selections_t = tenant_table_ref(db, tenant_id, "lead_sales_form_selections")
        options_t = tenant_table_ref(db, tenant_id, "tenant_sales_form_options")

        # 重複 option_id チェック: DB UNIQUE制約に当たる前に 400 を返す
        option_ids = [s["option_id"] for s in sales_form_selections_data]
        if len(option_ids) != len(set(option_ids)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="option_id が重複しています。同一の選択肢を複数回指定することはできません",
            )

        # テナント境界チェック: option_id が全て当該テナントの有効なオプションか確認
        if option_ids:
            # IN 句をパラメータ展開（PostgreSQL / SQLite 両対応）
            id_params = {f"id_{i}": oid for i, oid in enumerate(option_ids)}
            placeholders = ", ".join(f":id_{i}" for i in range(len(option_ids)))
            valid_result = await db.execute(
                text(f"""
                    SELECT id FROM {options_t}
                    WHERE id IN ({placeholders}) AND tenant_id = :tenant_id AND is_active = TRUE
                """),
                {"tenant_id": tenant_id, **id_params},
            )
            valid_ids = {r["id"] for r in valid_result.mappings().all()}
            invalid_ids = set(option_ids) - valid_ids
            if invalid_ids:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"無効または他テナントの option_id が含まれています: {sorted(invalid_ids)}",
                )

            # other_text は value='other' のオプション選択時のみ許可
            other_opt_result = await db.execute(
                text(f"SELECT id FROM {options_t} WHERE value = 'other' AND tenant_id = :tenant_id"),
                {"tenant_id": tenant_id},
            )
            other_opt_row = other_opt_result.mappings().first()
            other_option_id = other_opt_row["id"] if other_opt_row else None

            for sel in sales_form_selections_data:
                if sel.get("other_text") and sel["option_id"] != other_option_id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="other_text は 'その他' オプション選択時のみ有効です",
                    )

        # DELETE + INSERT（置き換え方式）
        await db.execute(
            text(f"DELETE FROM {selections_t} WHERE lead_id = :lead_id"),
            {"lead_id": lead_id},
        )
        for sel in sales_form_selections_data:
            await db.execute(
                text(f"""
                    INSERT INTO {selections_t} (lead_id, option_id, other_text)
                    VALUES (:lead_id, :option_id, :other_text)
                """),
                {
                    "lead_id": lead_id,
                    "option_id": sel["option_id"],
                    "other_text": sel.get("other_text"),
                },
            )

    # ADR-1091 What 9: 対象外から戻すときは 3 条件を確かめ直す（失注へは呼ばない）
    if old_status == LeadStatus.out_of_scope.value and new_status in (
        LeadStatus.lead.value,
        LeadStatus.negotiating.value,
        LeadStatus.follow_up_short.value,
        LeadStatus.follow_up_long.value,
    ):
        promoted = await promote_lead_if_customer(
            db, tenant_id, lead_id,
            actor_user_id=current_user.id, via="leave_out_of_scope",
        )
        if promoted:
            re_result = await db.execute(
                text(f"SELECT {_LEAD_COLUMNS} FROM {leads_t} WHERE id = :id"),
                {"id": lead_id},
            )
            row = re_result.mappings().first()

    audit_new_data = dict(update_data)
    if sales_form_selections_data is not None:
        audit_new_data["sales_form_selections"] = sales_form_selections_data
    if close_reason_memo is not None:
        audit_new_data["close_reason_memo"] = close_reason_memo
    if close_reasons_input is not None:
        audit_new_data["close_reasons"] = close_reasons_input
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="update", table_name="leads", record_id=lead_id,
        old_data=dict(old_row), new_data=audit_new_data,
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)
    await invalidate_dashboard_cache(tenant_id)
    try:
        from app.services.sse_pubsub import publish_leads_update
        await publish_leads_update(tenant_id)
    except Exception:
        logging.warning("[Leads] SSE publish 失敗（リード更新継続）: tenant_id=%s", tenant_id)

    # Discord ロール同期 (fire-and-forget, AC2.7)
    # estimated_scale が変更され、discord_user_id が設定されている場合のみ
    if "estimated_scale" in update_data:
        discord_user_id_val = str(row.get("discord_user_id") or "")
        new_scale_val = str(update_data.get("estimated_scale") or "")
        if discord_user_id_val and new_scale_val:
            try:
                from app.services.discord_role_sync import sync_lead_discord_role
                asyncio.create_task(
                    sync_lead_discord_role(
                        tenant_id=tenant_id,
                        lead_id=lead_id,
                        discord_user_id=discord_user_id_val,
                        new_scale=new_scale_val,
                    )
                )
            except Exception:
                logger.warning(
                    "[leads] Discord role sync task creation failed lead=%d", lead_id,
                )

    # 商談アサイン通知 (fire-and-forget)
    # 担当が「変わったとき」のみ。同じ担当への再保存では鳴らさない。
    new_assigned = update_data.get("assigned_to")
    if "assigned_to" in update_data and new_assigned and new_assigned != old_row["assigned_to"]:
        try:
            from app.services.lead_assign_notifier import notify_lead_assigned
            asyncio.create_task(
                notify_lead_assigned(
                    tenant_id=tenant_id,
                    lead_id=lead_id,
                    assigned_to_user_id=int(new_assigned),
                )
            )
        except Exception:
            logger.warning("[leads] assign notify task creation failed lead=%d", lead_id)

    # ADR-108 Phase B-1: 更新後のレスポンスに selections + options を付加
    lead_dict = dict(row)
    lead_dict["sales_form_selections"] = await _fetch_lead_selections(db, tenant_id, lead_id)
    lead_dict["sales_form_options"] = await _fetch_sales_form_options(db, tenant_id)
    lead_dict["registration_completed"] = await is_registration_completed(db, tenant_id, lead_id)
    return LeadResponse(**lead_dict)


@router.delete(
    "/leads/{lead_id}",
    status_code=204,
    dependencies=[Depends(require_permission("leads.delete"))],
)
async def delete_lead(
    lead_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """リードを削除する"""
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    old_result = await db.execute(
        text(f"SELECT {_LEAD_COLUMNS} FROM {leads_t} WHERE id = :id"),
        {"id": lead_id},
    )
    old_row = old_result.mappings().first()
    if not old_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:lead")

    await db.execute(text(f"DELETE FROM {leads_t} WHERE id = :id"), {"id": lead_id})
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="delete", table_name="leads", record_id=lead_id,
        old_data=dict(old_row),
    )
    await db.commit()
    await invalidate_dashboard_cache(tenant_id)
    try:
        from app.services.sse_pubsub import publish_leads_update
        await publish_leads_update(tenant_id)
    except Exception:
        logging.warning("[Leads] SSE publish 失敗（リード削除継続）: tenant_id=%s", tenant_id)


@router.post(
    "/leads/{lead_id}/convert",
    response_model=LeadResponse,
    dependencies=[Depends(require_permission("leads.convert"))],
)
async def convert_lead(
    lead_id: int,
    data: LeadConvertRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """
    リードを商談化する。deals は作成せず、lead に商談情報を直接保存する。

    同時実行対策:
      - `UPDATE leads ... WHERE status != 'negotiating'` でアトミックにクレーム。
        並行変換でクレームに失敗した場合は rollback して 409 を返す。
    """
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    lead_result = await db.execute(
        text(f"SELECT {_LEAD_COLUMNS} FROM {leads_t} WHERE id = :id"),
        {"id": lead_id},
    )
    lead_row = lead_result.mappings().first()
    if not lead_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:lead")
    if lead_row["status"] == "negotiating":
        # 早期409（UXのため）。完全な保証は下のUPDATEで行う。
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="このリードは既に商談中です")
    if lead_row["status"] == "existing_customer":
        # ADR-1091: 自動で既存顧客になった人を商談に戻さない
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="already_existing_customer")

    updated = await db.execute(
        text(f"""
            UPDATE {leads_t}
            SET status = 'negotiating', amount = :amount, currency = :currency,
                expected_close_date = :expected_close_date, updated_at = NOW()
            WHERE id = :id AND status != 'negotiating' AND status <> 'existing_customer'
            RETURNING {_LEAD_COLUMNS}
        """),
        {
            "id": lead_id,
            "amount": data.amount,
            "currency": data.currency,
            "expected_close_date": data.expected_close_date,
        },
    )
    row = updated.mappings().first()
    if not row:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="このリードは既に商談中です（並行リクエスト）",
        )

    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="convert", table_name="leads", record_id=lead_id,
        old_data=dict(lead_row),
        new_data={
            "status": "negotiating",
            "amount": data.amount,
            "currency": data.currency,
            "expected_close_date": data.expected_close_date,
        },
    )
    # ADR-072: commit の後に db を使わないよう、返事に入れる値は commit の前に読む
    registration_completed = await is_registration_completed(db, tenant_id, lead_id)
    await db.commit()
    await invalidate_dashboard_cache(tenant_id)

    return LeadResponse(**row, registration_completed=registration_completed)


# ---------------------------------------------------------------------------
# Phase 1-D Sprint 4: メッセージ取得 + 既読マーク
# ---------------------------------------------------------------------------
#
# spec §5-4 / §5-6 に従い、Inbox の右ペインで使う endpoints をここに定義する。
#
# 設計判断:
#   - meta_inbox.py（OAuth / Channels）と分離した本ファイルに置く理由は spec §8-2:
#     "leads.py の既存 CRUD を維持しつつメッセージ周りも leads ドメインに含める"。
#     URL も /leads/{id}/messages 系列で統一できる。
#   - SQLite テスト互換を保つため、SQLite に存在しない PostgreSQL 専用機能は
#     使わない（本 endpoint は単純な SELECT / UPDATE のみ）。
#   - tenant 分離は RLS（PostgreSQL）に加えて WHERE 句でも tenant_id を必須にし、
#     SQLite テストでも他テナント漏れを防ぐ。

# 24h / 7d は spec §3-3, §5-4 の messaging window
# Sprint 5 で `app.services.messaging_window` に切り出した。本ファイルでは
# `mw.compute_window(...)` を呼ぶラッパだけ残す（Sprint 4 Reviewer F5 対応）。


def _group_reactions(rows) -> dict[int, list[dict]]:
    """meta_message_reactions の行を meta_message_id → リアクション一覧へ集約する。

    返却形はフロント型 MessageReaction（frontend/src/lib/messages.ts）に合わせる。
    is_mine は「そのグループに Bot 自身の行がある」（Bot 名義送信・ADR-091）。
    """
    grouped: dict[int, dict[str, dict]] = {}
    for row in rows:
        by_emoji = grouped.setdefault(row["meta_message_id"], {})
        key = f"{row['emoji_name']}:{row['emoji_id'] or ''}"
        reaction = by_emoji.setdefault(
            key,
            {
                "emoji_name": row["emoji_name"],
                "emoji_id": row["emoji_id"],
                "emoji_animated": row["emoji_animated"],
                "count": 0,
                "is_mine": False,
                "reactors": [],
            },
        )
        reaction["count"] += 1
        reaction["reactors"].append(
            {
                "user_id": row["reactor_discord_user_id"],
                "display_name": row["reactor_display_name"],
            }
        )
        if row["is_bot_reaction"]:
            reaction["is_mine"] = True
    return {mid: list(by_emoji.values()) for mid, by_emoji in grouped.items()}


def _meta_msg_format_dt(value) -> Optional[str]:
    """meta_messages の datetime / 文字列 / None を ISO 文字列に正規化。

    meta_inbox.py._format_dt と同じ仕様だが、循環 import を避けるため別関数で持つ。
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _meta_msg_parse_aware(value) -> Optional[datetime]:
    """datetime / 文字列 / None → tz-aware datetime（UTC 仮定）。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value
    s = str(value).strip()
    if not s:
        return None
    s_iso = s.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(s_iso)
    except ValueError:
        try:
            dt = datetime.fromisoformat(s_iso + "+00:00")
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _compute_messaging_window(last_inbound_at: Optional[datetime]) -> dict:
    """spec §5-4 の messaging_window 構造体を組み立てる。

    Sprint 5 で `app.services.messaging_window.compute_window` に実装を移譲。
    本関数は後方互換のための薄いラッパ（既存呼び出し元の API は変えない）。
    """
    return mw.compute_window(last_inbound_at)


@router.get(
    "/leads/{lead_id}/messages",
    dependencies=[Depends(require_permission("messaging.view"))],
)
async def list_lead_messages(
    lead_id: int,
    before: Optional[int] = Query(default=None, description="この id より小さい meta_messages.id を取得"),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """指定 lead のメッセージ一覧 + lead 概要 + messaging_window を返す（spec §5-4）。

    並び順: 古い順（created_at ASC, id ASC）— Inbox UI で上から古い順表示するため。
    pagination: `before=<id>` で『その id より古い id』に絞る（無限スクロール用途）。

    エラー:
        - lead が同テナントに存在しない → 404
    """
    # lead 存在 + tenant 確認（RLS が PostgreSQL でテナント分離するが、SQLite では
    # WHERE で tenant_id を必須にする）
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    meta_messages_t = tenant_table_ref(db, tenant_id, "meta_messages")
    lead_result = await db.execute(
        text(f"SELECT {_LEAD_COLUMNS} FROM {leads_t} WHERE id = :id AND tenant_id = :tenant_id"),
        {"id": lead_id, "tenant_id": tenant_id},
    )
    lead_row = lead_result.mappings().first()
    if not lead_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:lead",
        )

    # messages 取得
    where = ["lead_id = :lead_id", "tenant_id = :tenant_id", "deleted_at IS NULL"]
    params: dict = {"lead_id": lead_id, "tenant_id": tenant_id, "limit": limit}
    if before is not None:
        where.append("id < :before")
        params["before"] = before
    where_sql = " AND ".join(where)

    # attachment_url/attachment_type は migration 097 以降のカラム。未適用環境は graceful fallback。
    try:
        msg_result = await db.execute(
            text(f"""
                SELECT
                    id, platform, sender_id, sender_name, message_text, direction,
                    message_id, recipient_id, messaging_type, message_tag,
                    sent_by_staff_id, error_code, error_message,
                    seen_at, seen_by_staff_id,
                    created_at, attachment_url, attachment_type
                FROM {meta_messages_t}
                WHERE {where_sql}
                ORDER BY created_at ASC, id ASC
                LIMIT :limit
            """),
            params,
        )
        msg_rows = msg_result.mappings().all()
        _has_attachment_cols = True
    except Exception:
        # attachment_url/attachment_type カラム未適用テナント / テスト環境
        msg_result = await db.execute(
            text(f"""
                SELECT
                    id, platform, sender_id, sender_name, message_text, direction,
                    message_id, recipient_id, messaging_type, message_tag,
                    sent_by_staff_id, error_code, error_message,
                    seen_at, seen_by_staff_id,
                    created_at
                FROM {meta_messages_t}
                WHERE {where_sql}
                ORDER BY created_at ASC, id ASC
                LIMIT :limit
            """),
            params,
        )
        msg_rows = msg_result.mappings().all()
        _has_attachment_cols = False

    messages = [
        {
            "id": r["id"],
            "platform": r["platform"],
            "sender_id": r["sender_id"],
            "sender_name": r["sender_name"],
            "message_text": r["message_text"],
            "direction": r["direction"],
            "message_id": r["message_id"],
            "recipient_id": r["recipient_id"],
            "messaging_type": r["messaging_type"],
            "message_tag": r["message_tag"],
            "sent_by_staff_id": r["sent_by_staff_id"],
            "error_code": r["error_code"],
            "error_message": r["error_message"],
            "seen_at": _meta_msg_format_dt(r["seen_at"]),
            "seen_by_staff_id": r["seen_by_staff_id"],
            "created_at": _meta_msg_format_dt(r["created_at"]),
            "attachment_url": (
                _resolve_attachment_url(r["attachment_url"], tenant_id=tenant_id, lead_id=lead_id)
                if _has_attachment_cols
                else None
            ),
            "attachment_type": r["attachment_type"] if _has_attachment_cols else None,
            "reactions": [],  # 後続クエリで上書き
            "translations": {},  # 後続クエリで上書き（言語 → 保存済みの訳）
            "translation_marks": {},  # 後続クエリで上書き（印が要る言語だけ）
            "source_text": None,  # 後続クエリで上書き（送る前に書いた文）
            "source_edited": False,
        }
        for r in msg_rows
    ]

    # リアクション取得（meta_message_reactions テーブルが存在する環境のみ）
    if messages:
        msg_id_list = [m["id"] for m in messages]
        reactions_schema = f"tenant_{tenant_id:03d}"
        try:
            reaction_result = await db.execute(
                text(f"""
                    SELECT meta_message_id, emoji_name, emoji_id, emoji_animated,
                           reactor_discord_user_id, reactor_display_name, is_bot_reaction
                    FROM {reactions_schema}.meta_message_reactions
                    WHERE meta_message_id = ANY(:ids)
                      AND tenant_id = :tenant_id
                """),
                {"ids": msg_id_list, "tenant_id": tenant_id},
            )
            reaction_rows = reaction_result.mappings().all()

            reaction_map = _group_reactions(reaction_rows)

            # messages に reactions をマージ
            for msg in messages:
                msg["reactions"] = reaction_map.get(msg["id"], [])
        except Exception:
            # meta_message_reactions テーブル未適用環境・テスト環境は graceful fallback
            logger.warning(
                "[leads] meta_message_reactions query failed tenant=%s — reactions=[]",
                tenant_id,
                exc_info=True,
            )

    # ログイン中の本人の「メッセージの表示」。ja / en の人は送った文の訳も読む。
    display_result = await db.execute(
        text("SELECT message_display FROM public.users WHERE id = :uid"),
        {"uid": current_user.id},
    )
    message_display = display_result.scalar_one_or_none()
    with_outbound = message_display in ("ja", "en")

    # 保存済みの訳を1回で読んで重ねる（ADR-110: 原文と和訳を併記。AI は呼ばない）。
    # 選んでいない人と原文のままの人は受信文だけ。
    # 失敗は握りつぶさない（PostgreSQL では1つの失敗で後ろの読み取りも止まる）。
    translatable_ids = [
        m["message_id"] for m in messages
        if (with_outbound or m["direction"] == "inbound") and m["message_id"]
    ]
    if translatable_ids:
        from app.services.message_translator import inbound_translation_mark, load_flagged_terms

        translations_t = tenant_table_ref(db, tenant_id, "message_translations")
        translation_result = await db.execute(
            text(
                f"SELECT message_id, target_language, translated_text, confidence, flagged_terms "
                f"FROM {translations_t} "
                "WHERE message_id IN :message_ids AND tenant_id = :tenant_id"
            ).bindparams(bindparam("message_ids", expanding=True)),
            {"message_ids": translatable_ids, "tenant_id": tenant_id},
        )
        translation_map: dict[str, dict[str, str]] = {}
        mark_map: dict[str, dict[str, dict]] = {}
        for row in translation_result.mappings().all():
            translation_map.setdefault(row["message_id"], {})[row["target_language"]] = row["translated_text"]
            mark = inbound_translation_mark(row["confidence"], load_flagged_terms(row["flagged_terms"]))
            if mark.needs_review:
                mark_map.setdefault(row["message_id"], {})[row["target_language"]] = mark._asdict()
        for msg in messages:
            if with_outbound or msg["direction"] == "inbound":
                msg["translations"] = translation_map.get(msg["message_id"], {})
                msg["translation_marks"] = mark_map.get(msg["message_id"], {})

    # 日本語を選んだ人には、送った文に「送る前に書いた文」を付ける（下書きを1回で読む。写しは作らない）。
    outbound_ids = [m["id"] for m in messages if m["direction"] == "outbound"]
    if message_display == "ja" and outbound_ids:
        drafts_t = tenant_table_ref(db, tenant_id, "outbound_translation_drafts")
        draft_result = await db.execute(
            text(
                f"SELECT meta_message_id, original_text, is_edited FROM {drafts_t} "
                "WHERE lead_id = :lead_id AND tenant_id = :tenant_id "
                "AND meta_message_id IN :meta_message_ids ORDER BY id"
            ).bindparams(bindparam("meta_message_ids", expanding=True)),
            {"lead_id": lead_id, "tenant_id": tenant_id, "meta_message_ids": outbound_ids},
        )
        # id の昇順に上書きするので、同じ文に2件以上あれば新しい方が残る
        drafts = {row["meta_message_id"]: row for row in draft_result.mappings().all()}
        for msg in messages:
            draft = drafts.get(msg["id"])
            if draft:
                msg["source_text"] = draft["original_text"]
                msg["source_edited"] = bool(draft["is_edited"])

    # platform は自動連携の行の最新値を採用（手の記録は除く。pagination 対象外）
    latest_platform: Optional[str] = None
    plat_q = await db.execute(
        text(
            f"SELECT platform FROM {meta_messages_t} "
            "WHERE lead_id = :lead_id AND tenant_id = :tenant_id "
            "AND is_manual IS NOT TRUE "
            "ORDER BY created_at DESC, id DESC LIMIT 1"
        ),
        {"lead_id": lead_id, "tenant_id": tenant_id},
    )
    plat_row = plat_q.first()
    if plat_row:
        latest_platform = plat_row[0]

    # last_inbound_at（messaging_window 用）— pagination の影響を受けないように
    # フィルタ無しで再クエリ
    inbound_q = await db.execute(
        text(
            f"SELECT MAX(created_at) FROM {meta_messages_t} "
            "WHERE lead_id = :lead_id AND tenant_id = :tenant_id "
            "AND direction = 'inbound' AND is_manual IS NOT TRUE"
        ),
        {"lead_id": lead_id, "tenant_id": tenant_id},
    )
    last_inbound_raw = inbound_q.scalar()
    last_inbound_at = _meta_msg_parse_aware(last_inbound_raw)

    # Discord は 24h 制限なし → 常に送信可能
    if latest_platform == "discord":
        messaging_window: dict = {
            "last_inbound_at": None,
            "expires_at": None,
            "can_send_response": True,
            "requires_human_agent_tag": False,
            "can_send_at_all": True,
        }
    else:
        messaging_window = _compute_messaging_window(last_inbound_at)

    return {
        "messages": messages,
        "lead": {
            "id": lead_row["id"],
            "lead_code": lead_row["lead_code"],
            "customer_name": lead_row["customer_name"],
            "platform": latest_platform,
            "channel_type": lead_row["channel_type"],
        },
        "messaging_window": messaging_window,
    }


class MarkReadRequest(BaseModel):
    """mark-read の任意パラメータ。

    opened=True は「会話を実際に開いた」ことを表す。受信箱の「新規」バッジを消すのは
    この場合のみ（一括既読では消さない。design.md §3-3 / KGI K5）。
    既定 False なので、フィールドを送らない既存の呼び出しは挙動が変わらない。
    """
    opened: bool = False


@router.post(
    "/leads/{lead_id}/messages/mark-read",
    dependencies=[Depends(require_permission("messaging.view"))],
)
async def mark_lead_messages_read(
    lead_id: int,
    data: MarkReadRequest = MarkReadRequest(),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """指定 lead の inbound 未読メッセージに seen_at を設定（spec §5-6）。

    動作:
        - direction='inbound' AND seen_at IS NULL の行に seen_at=NOW(),
          seen_by_staff_id=<current> を UPDATE
        - 該当 lead が同テナントに無い場合は 404
        - 受信箱「新規」バッジ: data.opened=True のときだけ、自分が担当の
          未開封会話を「開いた済み」にする（design.md §3-3）

    返却: { "marked_count": N }

    Meta 側 mark_seen Send API は呼ばない（DB のみで管理）。Meta 既読同期は
    out of scope（spec §5-6 注記）。
    """
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    meta_messages_t = tenant_table_ref(db, tenant_id, "meta_messages")
    lead_q = await db.execute(
        text(f"SELECT id FROM {leads_t} WHERE id = :id AND tenant_id = :tenant_id"),
        {"id": lead_id, "tenant_id": tenant_id},
    )
    if lead_q.first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:lead",
        )

    # 既読者はログイン中の users.id（ADR-1008: seen_by_staff_id には users.id を入れる）
    staff_id: int = current_user.id

    upd = await db.execute(
        text(f"""
            UPDATE {meta_messages_t}
            SET seen_at = NOW(),
                seen_by_staff_id = :staff_id
            WHERE lead_id = :lead_id
              AND tenant_id = :tenant_id
              AND direction = 'inbound'
              AND seen_at IS NULL
        """),
        {"lead_id": lead_id, "tenant_id": tenant_id, "staff_id": staff_id},
    )
    marked = int(upd.rowcount or 0)

    # 受信箱「新規」バッジ: 自分が担当の会話を開いたときだけ消す（design.md §3-3）
    if data.opened:
        await db.execute(
            text(f"""
                UPDATE {leads_t}
                SET assignment_opened_at = NOW()
                WHERE id = :lead_id
                  AND tenant_id = :tenant_id
                  AND assigned_to = :me
                  AND assignment_opened_at IS NULL
            """),
            {"lead_id": lead_id, "tenant_id": tenant_id, "me": current_user.id},
        )

    # Phase 1-E F9-S4 (Sprint 4 Reviewer F2): mark-read アクションを audit_log に記録。
    # 既読化の事実を残す。失敗時はログのみ（ユーザー操作は中断しない）。
    # 記録するのは user_id (DB id) だけ。
    if marked > 0:
        try:
            await record_audit_log(
                db=db,
                tenant_id=tenant_id,
                user_id=current_user.id,
                action="mark_messages_read",
                table_name="meta_messages",
                record_id=lead_id,
                new_data={
                    "marked_count": marked,
                    "lead_id": lead_id,
                    "staff_id": staff_id,
                },
            )
        except Exception:
            # audit_logs テーブル不在 (テスト環境) や DB 障害でも機能を止めない
            logger.exception(
                "audit_log 記録失敗 (mark_messages_read), lead_id=%s",
                lead_id,
            )

    await db.commit()

    return {"marked_count": marked}


@router.post(
    "/leads/{lead_id}/messages/mark-unread",
    dependencies=[Depends(require_permission("messaging.view"))],
)
async def mark_lead_message_unread(
    lead_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """受信箱 第4便: 長押しメニュー「未読にする」。最新 inbound 1 件だけを未読に戻す。

    PO 決定（2026-10-14）: 戻す範囲は「一番新しい受信メッセージ1通だけ」
    （＝一覧の未読バッジが 1 になる）。過去の受信の既読記録は消さない。

    動作:
        - lead の direction='inbound' のうち、会話一覧 (meta_inbox.list_conversations)
          や mark-read の直近 inbound 取得と同じ並び順 `created_at DESC, id DESC`
          で先頭 1 件を選ぶ
        - その 1 件が既読 (seen_at IS NOT NULL) のときだけ
          seen_at=NULL, seen_by_staff_id=NULL に戻す
        - 既に未読、または inbound が 1 件も無ければ 0 件（エラーにしない）
        - 該当 lead が同テナントに無い場合は 404

    返却: { "unmarked_count": N }
    """
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    meta_messages_t = tenant_table_ref(db, tenant_id, "meta_messages")
    lead_q = await db.execute(
        text(f"SELECT id FROM {leads_t} WHERE id = :id AND tenant_id = :tenant_id"),
        {"id": lead_id, "tenant_id": tenant_id},
    )
    if lead_q.first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:lead",
        )

    latest_q = await db.execute(
        text(f"""
            SELECT id
            FROM {meta_messages_t}
            WHERE lead_id = :lead_id
              AND tenant_id = :tenant_id
              AND direction = 'inbound'
              AND is_manual IS NOT TRUE
            ORDER BY created_at DESC, id DESC
            LIMIT 1
        """),
        {"lead_id": lead_id, "tenant_id": tenant_id},
    )
    latest_row = latest_q.first()

    unmarked = 0
    if latest_row is not None:
        upd = await db.execute(
            text(f"""
                UPDATE {meta_messages_t}
                SET seen_at = NULL,
                    seen_by_staff_id = NULL
                WHERE id = :id
                  AND tenant_id = :tenant_id
                  AND seen_at IS NOT NULL
            """),
            {"id": latest_row[0], "tenant_id": tenant_id},
        )
        unmarked = int(upd.rowcount or 0)

    # mark-read と同じ作法: 未読化の事実を audit_log に残す。失敗時はログのみ。
    if unmarked > 0:
        try:
            await record_audit_log(
                db=db,
                tenant_id=tenant_id,
                user_id=current_user.id,
                action="mark_message_unread",
                table_name="meta_messages",
                record_id=lead_id,
                new_data={
                    "lead_id": lead_id,
                    "unmarked_count": unmarked,
                },
            )
        except Exception:
            # audit_logs テーブル不在 (テスト環境) や DB 障害でも機能を止めない
            logger.exception(
                "audit_log 記録失敗 (mark_message_unread), lead_id=%s",
                lead_id,
            )

    await db.commit()

    return {"unmarked_count": unmarked}


# ---------------------------------------------------------------------------
# ADR-088: メッセージ翻訳
# ---------------------------------------------------------------------------


class _TranslateRequest(BaseModel):
    """翻訳リクエスト body。"""
    target_language: str = Field(min_length=2, max_length=10)


@router.post(
    "/leads/{lead_id}/messages/{message_id}/translate",
    dependencies=[Depends(require_permission("messaging.view"))],
)
async def translate_message_endpoint(
    lead_id: int,
    message_id: str,
    body: _TranslateRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """指定メッセージを AI 翻訳する（ADR-088）。

    キャッシュヒット時は AI 未呼び出しで即返却。
    失敗は detail.code の合図で返す（番号との対応は services/translation_errors.py）。
    """
    from app.services import translation_errors
    from app.services.ai_assignment import AiAssignmentMissing
    from app.services.llm_budget import BudgetStatus
    from app.services.llm_errors import LLMConfigError, LLMParseError
    from app.services.message_translator import (
        BudgetExceededError,
        translate_message,
    )

    if not message_id or message_id.strip() == "":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="message_id is required",
        )

    # lead 存在確認
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    lead_q = await db.execute(
        text(f"SELECT id FROM {leads_t} WHERE id = :id AND tenant_id = :tenant_id"),
        {"id": lead_id, "tenant_id": tenant_id},
    )
    if lead_q.first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:lead",
        )

    # message 存在確認 & テキスト取得
    meta_messages_t = tenant_table_ref(db, tenant_id, "meta_messages")
    msg_q = await db.execute(
        text(
            f"SELECT message_text, direction FROM {meta_messages_t} "
            "WHERE message_id = :message_id AND lead_id = :lead_id AND tenant_id = :tenant_id"
        ),
        {"message_id": message_id, "lead_id": lead_id, "tenant_id": tenant_id},
    )
    msg_row = msg_q.first()
    if msg_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:message",
        )

    message_text = msg_row[0]
    if not message_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="メッセージ本文が空です",
        )

    translations_t = tenant_table_ref(db, tenant_id, "message_translations")

    try:
        result = await translate_message(
            db=db,
            tenant_id=tenant_id,
            table_ref=translations_t,
            message_id=message_id,
            message_text=message_text,
            target_language=body.target_language,
            direction=msg_row[1],
        )
    except BudgetExceededError as exc:
        # 予算の行が無い会社は「上限」ではなく「使えない」
        raise translation_errors.http_error(
            translation_errors.NOT_READY
            if exc.status == BudgetStatus.NO_BUDGET_ROW
            else translation_errors.BUDGET_EXCEEDED
        ) from None
    except translation_errors.TranslationFailure as exc:
        raise translation_errors.http_error(exc.code) from None
    except translation_errors.UnsupportedLanguage:
        raise translation_errors.unsupported_language_error() from None
    except (LLMConfigError, AiAssignmentMissing):
        raise translation_errors.http_error(translation_errors.NOT_READY) from None
    except LLMParseError:
        raise translation_errors.http_error(translation_errors.FAILED) from None

    # ADR-110: translate_message() は LegacyTranslationResult を返す（ADR-088 互換）
    return {
        "translated_text": result.translated_text,
        "cached": result.cached,
        "engine": result.engine,
        "needs_review": result.needs_review,
        "flagged_terms": result.flagged_terms,
    }


@router.get(
    "/leads/{lead_id}/attachments/{attachment_id}",
    dependencies=[Depends(require_permission("messaging.view"))],
)
async def serve_lead_attachment(
    lead_id: int,
    attachment_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
):
    """自社ディスクに保管した添付ファイルを返す（attachment-storage 便4）。

    Discord CDN の署名付きURLはブラウザから読めず約24時間で失効するため、
    受信時に自社へ保存した実体をこのAPI経由で配信する。

    RLS により他テナントの行は見えない。
    実体が存在しない場合は 404。

    Authorization が要るため `<img src>` に直接は渡せない口（旧経路）。
    一覧 API が返す画像の住所は、署名付きの無認証口（`app.routers.attachments_signed`）
    を使う（attachment-delivery 便・design.md §2-5・§8 判断1）。本口は後方互換のため残す。
    """
    return await load_and_serve_lead_attachment(
        db, tenant_id=tenant_id, lead_id=lead_id, attachment_id=attachment_id
    )


@router.get(
    "/leads/{lead_id}/messages/{message_id}/attachment-url",
    dependencies=[Depends(require_permission("messaging.view"))],
)
async def get_message_attachment_url(
    lead_id: int,
    message_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """受信メッセージの添付画像 URL を取り直す（Meta CDN URL 期限切れ対応）。

    フロントが <img onError> で呼ぶ。
    成功時: {"url": "..."} を返し、meta_messages.attachment_url を最新値で UPDATE する。
    失敗時: 404 + {"reason": "expired_or_unavailable"}。
    IG の場合は直近 20 件/スレッド制限により古いメッセージは取れない場合がある。
    """
    if not message_id or message_id.strip() == "":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="message_id is required",
        )

    # lead 存在確認
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    lead_q = await db.execute(
        text(f"SELECT id FROM {leads_t} WHERE id = :id AND tenant_id = :tenant_id"),
        {"id": lead_id, "tenant_id": tenant_id},
    )
    if lead_q.first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:lead",
        )

    # message 存在確認 + platform 取得
    meta_messages_t = tenant_table_ref(db, tenant_id, "meta_messages")
    msg_q = await db.execute(
        text(
            f"SELECT platform FROM {meta_messages_t} "
            "WHERE message_id = :message_id AND lead_id = :lead_id AND tenant_id = :tenant_id"
        ),
        {"message_id": message_id, "lead_id": lead_id, "tenant_id": tenant_id},
    )
    msg_row = msg_q.first()
    if msg_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:message",
        )
    platform = msg_row[0]

    # Discord は Bot Token でメッセージを取り直す（CDN URL 期限切れ対応）。
    # Meta と認証方式・エンドポイントが異なるため、入口を共有したまま処理を分岐する。
    if platform == "discord":
        import os as _os

        from app.services.discord_rest import DiscordAPIError, discord_api_request

        bot_token = _os.environ.get("DISCORD_BOT_TOKEN") or None
        if not bot_token:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Discord Bot Token が設定されていません",
            )

        ch_q = await db.execute(
            text(
                f"SELECT discord_guild_channel_id FROM {leads_t} "
                "WHERE id = :id AND tenant_id = :tenant_id"
            ),
            {"id": lead_id, "tenant_id": tenant_id},
        )
        ch_row = ch_q.first()
        if ch_row is None or not ch_row[0]:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="expired_or_unavailable",
            )
        channel_id = str(ch_row[0])

        try:
            dc_msg = await discord_api_request(
                method="GET",
                path=f"/channels/{channel_id}/messages/{message_id}",
                bot_token=bot_token,
                expected_statuses=(200,),
            )
        except DiscordAPIError as exc:
            logger.warning("[attachment-url] Discord 取得失敗 msg=%s: %s", message_id, exc)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="expired_or_unavailable",
            )

        attachments = (dc_msg or {}).get("attachments") or []
        fresh_discord_url = attachments[0].get("url") if attachments else None
        if not fresh_discord_url:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="expired_or_unavailable",
            )

        await db.execute(
            text(
                f"UPDATE {meta_messages_t} SET attachment_url = :url "
                "WHERE message_id = :message_id AND lead_id = :lead_id AND tenant_id = :tenant_id"
            ),
            {
                "url": fresh_discord_url,
                "message_id": message_id,
                "lead_id": lead_id,
                "tenant_id": tenant_id,
            },
        )
        await db.commit()
        from app.auth.dependencies import reset_tenant_context as _reset_ctx
        await _reset_ctx(db, tenant_id)

        return {"url": fresh_discord_url}

    # tenant_meta_config から page_access_token を取得・復号
    tenant_meta_config_t = tenant_table_ref(db, tenant_id, "tenant_meta_config")
    if platform == "messenger":
        token_q = await db.execute(
            text(f"""
                SELECT page_access_token_encrypted
                FROM {tenant_meta_config_t}
                WHERE tenant_id = :tenant_id AND is_active = TRUE
                ORDER BY connected_at DESC, id DESC
                LIMIT 1
            """),
            {"tenant_id": tenant_id},
        )
    else:
        token_q = await db.execute(
            text(f"""
                SELECT page_access_token_encrypted
                FROM {tenant_meta_config_t}
                WHERE tenant_id = :tenant_id
                  AND is_active = TRUE
                  AND instagram_business_account_id IS NOT NULL
                ORDER BY connected_at DESC, id DESC
                LIMIT 1
            """),
            {"tenant_id": tenant_id},
        )
    token_row = token_q.first()
    if token_row is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Meta 接続が見つかりません（Channels 設定で接続してください）",
        )

    try:
        page_access_token = encryption.decrypt(_decode_token_blob(token_row[0]))
    except Exception as exc:
        logger.error("[attachment-url] page_access_token 復号失敗: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="保存トークンの復号に失敗しました",
        ) from exc

    # Meta Graph API で URL を取り直す
    fresh_url = await meta_graph.fetch_attachment_url(
        page_access_token=page_access_token,
        message_id=message_id,
    )

    if not fresh_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="expired_or_unavailable",
        )

    # DB の attachment_url を最新値で UPDATE（次回即時表示用）
    await db.execute(
        text(
            f"UPDATE {meta_messages_t} SET attachment_url = :url "
            "WHERE message_id = :message_id AND lead_id = :lead_id AND tenant_id = :tenant_id"
        ),
        {"url": fresh_url, "message_id": message_id, "lead_id": lead_id, "tenant_id": tenant_id},
    )
    await db.commit()
    from app.auth.dependencies import reset_tenant_context
    await reset_tenant_context(db, tenant_id)

    return {"url": fresh_url}


# ---------------------------------------------------------------------------
# Phase 1-D Sprint 5: メッセージ送信
# ---------------------------------------------------------------------------
#
# spec §5-5 / §3-3 に従い、Inbox の右ペインから返信を Meta に送る endpoint を実装する。
#
# フロー:
#   1. lead_id が同テナントに存在するか確認（404）
#   2. text のバリデーション（空 / 長すぎ → 400）
#   3. last_inbound_at 取得 → messaging_window.compute_state で 24h/7d 判定
#      - EXPIRED / NO_INBOUND → 400
#      - WITHIN_24H or WITHIN_HUMAN_AGENT → (messaging_type, tag) 決定
#      - force_human_agent_tag=True で 24h 以内でも HUMAN_AGENT に上書き（spec §5-5）
#   4. tenant_meta_config から該当 Page の access_token を Fernet 復号
#      - platform=messenger → page_id ベースで解決
#      - platform=instagram → ig_business_account_id ベースで解決
#   5. Meta Send API 呼び出し（Messenger: /me/messages, Instagram: /{ig_user_id}/messages）
#      - エラー → meta_messages に書かず 502 返却 + audit_log
#      - 成功 → meta_messages に direction='outbound' で INSERT
#   6. 返却: {id, message_id, messaging_type, message_tag, sent_at}

# Meta テキストメッセージの最大長（Send API 制約）。spec で明記なし、Meta Docs ベース。
_MESSAGE_TEXT_MAX_LEN = 2000


class _SendMessageRequest(BaseModel):
    """spec §5-5 リクエスト body。"""
    text: str = Field(min_length=1, max_length=_MESSAGE_TEXT_MAX_LEN)
    draft_id: int | None = None


def _extract_recipient_id(inbound_sender_id: Optional[str]) -> Optional[str]:
    """送信先 PSID / IGSID を決める。直近 inbound メッセージの sender_id を使用。"""
    return inbound_sender_id or None


def _decode_token_blob(value) -> str:
    """tenant_meta_config.page_access_token_encrypted を str に変換。

    BYTEA / memoryview / bytes / str いずれにも対応。
    """
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).decode("ascii")
    return str(value)


@router.post(
    "/leads/{lead_id}/messages",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("messaging.send"))],
)
async def send_lead_message(
    lead_id: int,
    payload: _SendMessageRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """指定 lead に Meta 経由でメッセージを送信する（spec §5-5）。

    `messaging_window` を再評価し、24h/7d ルールに沿って `messaging_type` /
    `message_tag` を自動セット。送信成功時は meta_messages に
    `direction='outbound'` で記録、失敗時は記録しない（リトライは MVP 範囲外）。

    エラー:
        400: text 不正 / 7d 超過 / inbound 履歴なし / platform が messenger/instagram でない
        404: lead が同テナントに存在しない
        409: 同 Page の `tenant_meta_config` が見つからない（OAuth 未接続）
        502: Meta Send API がエラー / タイムアウト
    """
    # ----- (1) lead 存在 + tenant 確認 -----
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    meta_messages_t = tenant_table_ref(db, tenant_id, "meta_messages")
    tenant_meta_config_t = tenant_table_ref(db, tenant_id, "tenant_meta_config")
    outbound_translation_drafts_t = tenant_table_ref(db, tenant_id, "outbound_translation_drafts")
    lead_q = await db.execute(
        text(f"SELECT {_LEAD_COLUMNS} FROM {leads_t} "
             "WHERE id = :id AND tenant_id = :tenant_id"),
        {"id": lead_id, "tenant_id": tenant_id},
    )
    lead_row = lead_q.mappings().first()
    if not lead_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:lead",
        )

    text_body = payload.text.strip()
    if not text_body:
        # 空白のみは拒否（max_length は Pydantic で済み）
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="本文が空です",
        )

    # --- 段階A: draft_id があれば確認済み英訳で本文を差し替え（なければ従来どおり） ---
    if payload.draft_id is not None:
        draft_row = (
            await db.execute(
                text(
                    f"SELECT lead_id, draft_text, final_text, confirmed_at "
                    f"FROM {outbound_translation_drafts_t} "
                    "WHERE id = :draft_id AND tenant_id = :tenant_id"
                ),
                {"draft_id": payload.draft_id, "tenant_id": tenant_id},
            )
        ).first()
        if draft_row is None:
            raise HTTPException(status_code=400, detail="翻訳下書きが見つかりません")
        if draft_row[3] is None:  # confirmed_at
            raise HTTPException(status_code=400, detail="翻訳が未確認です")
        if draft_row[0] is not None and int(draft_row[0]) != lead_id:  # lead_id
            raise HTTPException(status_code=400, detail="別リードの翻訳下書きです")
        text_body = (draft_row[2] or draft_row[1]).strip()  # final_text or draft_text

    # ----- (2) 直近 inbound 取得 + platform 推論 -----
    inbound_q = await db.execute(
        text(f"""
            SELECT created_at, sender_id, platform
            FROM {meta_messages_t}
            WHERE lead_id = :lead_id
              AND tenant_id = :tenant_id
              AND direction = 'inbound'
              AND is_manual IS NOT TRUE
            ORDER BY created_at DESC, id DESC
            LIMIT 1
        """),
        {"lead_id": lead_id, "tenant_id": tenant_id},
    )
    inbound_row = inbound_q.first()
    if inbound_row is None:
        last_inbound_at = None
        inbound_sender_id = None
        inbound_platform = None
    else:
        last_inbound_at = _meta_msg_parse_aware(inbound_row[0])
        inbound_sender_id = inbound_row[1]
        inbound_platform = inbound_row[2]

    # platform 推論: 直近 inbound > leads.channel_type > エラー
    platform = inbound_platform
    channel_type_str = lead_row.get("channel_type") if hasattr(lead_row, "get") else lead_row["channel_type"]
    if not platform and channel_type_str and channel_type_str in ("messenger", "instagram", "discord"):
        platform = channel_type_str
    if platform not in ("messenger", "instagram", "discord"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="このリードはメッセージング連携されていないため送信できません",
        )

    # ----- (2b) Discord 送信経路（messaging_window 不要）-----
    if platform == "discord":
        return await _send_discord_message(
            db=db,
            tenant_id=tenant_id,
            lead_id=lead_id,
            lead_row=lead_row,
            text_body=text_body,
            current_user=current_user,
        )

    # ----- (3) messaging window 判定（Meta のみ）-----
    state = mw.compute_state(last_inbound_at)
    messaging_type, message_tag = mw.messaging_type_for_state(state)
    if messaging_type is None:
        # EXPIRED or NO_INBOUND → 送信不可
        if state == mw.WindowState.EXPIRED:
            detail = "メッセージウィンドウを超過しています（受信から 7 日以上経過）"
        else:
            detail = "受信履歴がないため送信できません（最初のメッセージは顧客側からの必要があります）"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail,
        )

    # ----- (4) recipient_id 解決 -----
    recipient_id = _extract_recipient_id(inbound_sender_id)
    if not recipient_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="送信先 ID が解決できません（受信履歴がありません）",
        )

    # ----- (5) tenant_meta_config から Page Access Token を復号 -----
    if platform == "messenger":
        token_q = await db.execute(
            text(f"""
                SELECT id, page_id, page_access_token_encrypted, instagram_business_account_id
                FROM {tenant_meta_config_t}
                WHERE tenant_id = :tenant_id AND is_active = TRUE
                ORDER BY connected_at DESC, id DESC
                LIMIT 1
            """),
            {"tenant_id": tenant_id},
        )
    else:
        # instagram: ig_business_account_id がセットされている行を優先
        token_q = await db.execute(
            text(f"""
                SELECT id, page_id, page_access_token_encrypted, instagram_business_account_id
                FROM {tenant_meta_config_t}
                WHERE tenant_id = :tenant_id
                  AND is_active = TRUE
                  AND instagram_business_account_id IS NOT NULL
                ORDER BY connected_at DESC, id DESC
                LIMIT 1
            """),
            {"tenant_id": tenant_id},
        )
    config_row = token_q.first()
    if config_row is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="送信に使う Meta 接続が見つかりません（Channels 設定で接続してください）",
        )
    config_id, page_id_for_send, encrypted_token_blob, ig_business_id = (
        int(config_row[0]),
        config_row[1],
        config_row[2],
        config_row[3],
    )
    try:
        page_access_token = encryption.decrypt(_decode_token_blob(encrypted_token_blob))
    except encryption.EncryptionError as e:
        logger.error("Page Access Token 復号失敗: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="保存トークンの復号に失敗しました（鍵不一致の可能性）",
        )

    # ----- (6) Meta Send API 呼び出し -----
    meta_error_payload: Optional[dict] = None
    try:
        if platform == "messenger":
            send_result = await meta_graph.send_messenger_message(
                page_access_token=page_access_token,
                recipient_id=recipient_id,
                text=text_body,
                messaging_type=messaging_type,
                tag=message_tag,
                # Send API は /me/messages でも可だが、複数 Page 接続時の安全性のため page_id 明示
                page_id=str(page_id_for_send) if page_id_for_send else "me",
            )
        else:  # instagram
            if not ig_business_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Instagram Business Account が紐づいていません",
                )
            send_result = await meta_graph.send_instagram_message(
                page_access_token=page_access_token,
                page_id=str(page_id_for_send) if page_id_for_send else "me",
                recipient_id=recipient_id,
                text=text_body,
                messaging_type=messaging_type,
                tag=message_tag,
            )
    except MetaGraphRateLimitError as e:
        logger.warning("Meta Send API rate limit for lead %s: retry_after=%s", lead_id, e.retry_after)
        await _record_send_audit_safely(
            db, tenant_id=tenant_id, user_id=current_user.id,
            action="meta_message_send_failed", record_id=config_id,
            new_data={
                "lead_id": lead_id,
                "platform": platform,
                "messaging_type": messaging_type,
                "message_tag": message_tag,
                "meta_error": e.to_audit_dict(),
            },
        )
        rate_detail: dict = {"message": "Meta APIのレート制限に達しました", "reason": "rate_limited"}
        if e.retry_after:
            rate_detail["retry_after"] = e.retry_after
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=rate_detail)
    except MetaGraphTimeoutError as e:
        logger.warning("Meta Send API timeout for lead %s: %s", lead_id, e)
        await _record_send_audit_safely(
            db, tenant_id=tenant_id, user_id=current_user.id,
            action="meta_message_send_failed", record_id=config_id,
            new_data={
                "lead_id": lead_id,
                "platform": platform,
                "messaging_type": messaging_type,
                "message_tag": message_tag,
                "transport_error": str(e),
            },
        )
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Meta Send API がタイムアウトしました",
        )
    except MetaGraphAPIError as e:
        meta_error_payload = e.to_audit_dict()
        logger.warning(
            "Meta Send API error for lead %s: type=%s code=%s subcode=%s msg=%s trace=%s",
            lead_id, e.error_type, e.error_code, e.error_subcode,
            (e.message or "")[:150], e.fbtrace_id,
        )
        if e.error_code == 10 and e.error_subcode in (2018278, 2534022):
            send_error_reason = "window_closed"
        elif e.error_code == 10 and e.error_subcode == 2534044:
            send_error_reason = "permission_denied"
        elif e.error_code in (4, 32, 613, 17):
            send_error_reason = "rate_limited"
        else:
            send_error_reason = "generic"
        await _record_send_audit_safely(
            db, tenant_id=tenant_id, user_id=current_user.id,
            action="meta_message_send_failed", record_id=config_id,
            new_data={
                "lead_id": lead_id,
                "platform": platform,
                "messaging_type": messaging_type,
                "message_tag": message_tag,
                "meta_error": meta_error_payload,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "detail": "Meta Send API がエラーを返しました",
                "error_code": e.error_code,
                "error_type": e.error_type,
                "reason": send_error_reason,
            },
        )
    except MetaGraphError as e:
        logger.warning("Meta Send transport error for lead %s: %s", lead_id, e)
        await _record_send_audit_safely(
            db, tenant_id=tenant_id, user_id=current_user.id,
            action="meta_message_send_failed", record_id=config_id,
            new_data={
                "lead_id": lead_id,
                "platform": platform,
                "messaging_type": messaging_type,
                "message_tag": message_tag,
                "transport_error": str(e),
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Meta Send API への接続に失敗しました",
        )

    # ----- (7) sent_by_staff_id（ADR-1008: ログイン中の users.id） -----
    sent_by_staff_id: int = current_user.id

    # ----- (8) meta_messages に outbound 行 INSERT -----
    sender_id = page_id_for_send if platform == "messenger" else (ig_business_id or page_id_for_send)
    # Phase 1-E F14-S5: outbound 行も page_id を埋める（Page フィルタ適用時に
    # 送信直後の会話が一覧から消えないようにする）
    # Messenger: tenant_meta_config 由来の page_id_for_send を保存
    # Instagram: 当面 NULL（inbound IG と整合、F14-FU1 で対応）
    page_id_for_message = page_id_for_send if platform == "messenger" else None
    insert_params = {
        "tenant_id": tenant_id,
        "lead_id": lead_id,
        "platform": platform,
        "sender_id": str(sender_id) if sender_id is not None else None,
        "text": text_body,
        "message_id": send_result.get("message_id"),
        "recipient_id": recipient_id,
        "messaging_type": messaging_type,
        "message_tag": message_tag,
        "sent_by_staff_id": sent_by_staff_id,
        "page_id": page_id_for_message,
    }
    insert_result = await db.execute(
        text(f"""
            INSERT INTO {meta_messages_t} (
                tenant_id, lead_id, platform, sender_id, message_text,
                direction, message_id, recipient_id,
                messaging_type, message_tag, sent_by_staff_id, page_id, created_at
            )
            VALUES (
                :tenant_id, :lead_id, :platform, :sender_id, :text,
                'outbound', :message_id, :recipient_id,
                :messaging_type, :message_tag, :sent_by_staff_id, :page_id, NOW()
            )
            ON CONFLICT (message_id) WHERE message_id IS NOT NULL
            DO UPDATE SET sent_by_staff_id = EXCLUDED.sent_by_staff_id,
                          lead_id = EXCLUDED.lead_id,
                          messaging_type = EXCLUDED.messaging_type,
                          message_tag = EXCLUDED.message_tag
            RETURNING id, created_at
        """),
        insert_params,
    )
    new_row = insert_result.first()
    if new_row is None:
        # RETURNING 非対応の SQLite 古バージョンへの保険
        await db.execute(
            text(f"""
                INSERT INTO {meta_messages_t} (
                    tenant_id, lead_id, platform, sender_id, message_text,
                    direction, message_id, recipient_id,
                    messaging_type, message_tag, sent_by_staff_id, page_id, created_at
                )
                VALUES (
                    :tenant_id, :lead_id, :platform, :sender_id, :text,
                    'outbound', :message_id, :recipient_id,
                    :messaging_type, :message_tag, :sent_by_staff_id, :page_id, NOW()
                )
            """),
            insert_params,
        )
        # last_insert_rowid で id を取得
        last_id_row = await db.execute(text("SELECT last_insert_rowid(), CURRENT_TIMESTAMP"))
        new_id_row = last_id_row.first()
        new_id = int(new_id_row[0]) if new_id_row else 0
        new_created_at = new_id_row[1] if new_id_row else None
    else:
        new_id = int(new_row[0])
        new_created_at = new_row[1]

    await _record_send_audit_safely(
        db, tenant_id=tenant_id, user_id=current_user.id,
        action="meta_message_sent", record_id=new_id,
        new_data={
            "lead_id": lead_id,
            "platform": platform,
            "messaging_type": messaging_type,
            "message_tag": message_tag,
            "message_id": send_result.get("message_id"),
        },
    )

    # --- 段階A: 送信成功後に翻訳下書きと紐付け＋is_edited 確定 ---
    if payload.draft_id is not None:
        await db.execute(
            text(
                f"UPDATE {outbound_translation_drafts_t} "
                "SET meta_message_id = :mid, "
                "    is_edited = (final_text IS NOT NULL "
                "                 AND final_text IS DISTINCT FROM draft_text) "
                "WHERE id = :draft_id AND tenant_id = :tenant_id"
            ),
            {"mid": new_id, "draft_id": payload.draft_id, "tenant_id": tenant_id},
        )

    await db.commit()

    return {
        "id": new_id,
        "message_id": send_result.get("message_id"),
        "messaging_type": messaging_type,
        "message_tag": message_tag,
        "sent_at": _meta_msg_format_dt(new_created_at),
        "lead_id": lead_id,
        "platform": platform,
    }


async def _record_send_audit_safely(
    db: AsyncSession,
    *,
    tenant_id: int,
    user_id: int,
    action: str,
    record_id: int,
    new_data: dict,
) -> None:
    """Send 経路の audit_log 記録の例外を握りつぶす（送信本体を守る）。"""
    try:
        await record_audit_log(
            db=db, tenant_id=tenant_id, user_id=user_id,
            action=action, table_name="meta_messages", record_id=record_id,
            new_data=new_data,
        )
    except Exception:
        logger.warning("audit_log 記録に失敗（無視して継続）", exc_info=True)


# ---------------------------------------------------------------------------
# Discord 担当者名義送信ヘルパ（ADR-159 便B）
# ---------------------------------------------------------------------------

# フロントが reason を見て文言と行動ボタン（CTA）に変換する安定コード
DISCORD_ERR_EN_NAME_REQUIRED = "STAFF_EN_NAME_REQUIRED"
DISCORD_ERR_EN_NAME_INVALID = "STAFF_EN_NAME_INVALID"
DISCORD_ERR_WEBHOOK_PERMISSION = "DISCORD_WEBHOOK_PERMISSION"
DISCORD_ERR_SEND_FAILED = "DISCORD_SEND_FAILED"


@dataclass(frozen=True)
class _StaffIdentity:
    staff_id: int
    username: str
    avatar_url: Optional[str]


def _discord_send_http_error(http_status: int, code: str, message: str) -> HTTPException:
    """code は reason と code の両方に入れる（既存の送信エラーは reason、ADR-159 は code）。"""
    return HTTPException(
        status_code=http_status,
        detail={"message": message, "reason": code, "code": code},
    )


async def _resolve_staff_identity(
    db: AsyncSession, tenant_id: int, user_id: Optional[int],
) -> _StaffIdentity:
    """送信前に担当者（英語名の「名」・アイコン）を解決する。使えなければ送らず 422。"""
    from app.services.discord_webhook_sender import StaffNameInvalidError, validate_username
    from app.services.staff_avatar import build_avatar_url

    staff_t = tenant_table_ref(db, tenant_id, "staff")
    row = None
    if user_id is not None:
        result = await db.execute(
            text(
                f"SELECT id, given_name_en, avatar_token FROM {staff_t} "
                "WHERE user_id = :uid LIMIT 1"
            ),
            {"uid": user_id},
        )
        row = result.first()
    if row is None or not (row[1] or "").strip():
        raise _discord_send_http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY, DISCORD_ERR_EN_NAME_REQUIRED,
            "Discord で返信するには英語の名前の登録が必要です",
        )
    try:
        username = validate_username(row[1])
    except StaffNameInvalidError:
        raise _discord_send_http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY, DISCORD_ERR_EN_NAME_INVALID,
            "英語の名前に使えない言葉が含まれています",
        ) from None
    return _StaffIdentity(
        staff_id=int(row[0]), username=username, avatar_url=build_avatar_url(row[2]),
    )


async def _send_discord_as_staff(
    db: AsyncSession,
    *,
    tenant_id: int,
    lead_id: int,
    channel_id: str,
    identity: _StaffIdentity,
    content: Optional[str] = None,
    file=None,
) -> str:
    """webhook で担当者名義送信して Discord メッセージ ID を返す。Bot 名義へのフォールバックはしない。"""
    from app.services.discord_webhook_sender import (
        DiscordWebhookError,
        StaffNameInvalidError,
        WebhookPermissionError,
        send_as_staff,
    )

    try:
        return await send_as_staff(
            db, tenant_id=tenant_id, channel_id=channel_id,
            username=identity.username, avatar_url=identity.avatar_url,
            content=content, file=file,
        )
    except StaffNameInvalidError:
        raise _discord_send_http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY, DISCORD_ERR_EN_NAME_INVALID,
            "英語の名前に使えない言葉が含まれています",
        ) from None
    except WebhookPermissionError:
        raise _discord_send_http_error(
            status.HTTP_409_CONFLICT, DISCORD_ERR_WEBHOOK_PERMISSION,
            "Discord の設定（Bot の Manage Webhooks 権限）が足りないため送れません",
        ) from None
    except DiscordWebhookError as exc:
        logger.warning("Discord 担当者名義送信失敗 lead=%s: %s", lead_id, type(exc).__name__)
        raise _discord_send_http_error(
            status.HTTP_502_BAD_GATEWAY, DISCORD_ERR_SEND_FAILED,
            "Discord への送信に失敗しました",
        ) from None


# ---------------------------------------------------------------------------
# Discord DM 送信ヘルパ
# ---------------------------------------------------------------------------


async def _send_discord_message(
    *,
    db: AsyncSession,
    tenant_id: int,
    lead_id: int,
    lead_row,
    text_body: str,
    current_user,
) -> dict:
    """Discord のチケット専用チャンネルへ送信し、meta_messages に outbound 行を INSERT して返す。

    messaging_window 制約なし（Discord は 24h 制限を持たない）。
    discord_guild_channel_id が未設定（顧客がチケットを開く前）の場合は 409。
    英語名未登録・不正は 422、webhook 権限不足は 409、送信失敗は 502（Bot 名義では送らない）。

    DM 経路は廃止方針のため discord_dm_channel_id は参照しない。
    """
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    meta_messages_t = tenant_table_ref(db, tenant_id, "meta_messages")

    # 送信先はチケット専用チャンネル（discord_guild_channel_id）のみ。
    # Discord API は /channels/{id}/messages で送信できる。
    ch_q = await db.execute(
        text(
            f"SELECT discord_user_id,"
            f" discord_guild_channel_id FROM {leads_t}"
            f" WHERE id = :id AND tenant_id = :tenant_id"
        ),
        {"id": lead_id, "tenant_id": tenant_id},
    )
    ch_row = ch_q.first()
    if ch_row is None or not ch_row[1]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Discord の送信先チャンネルが設定されていません。"
                "顧客がチケットを開くと自動設定されます。"
            ),
        )
    discord_user_id = ch_row[0]
    dm_channel_id = str(ch_row[1])

    # 担当者名義で送信する（ADR-159）。staff は送信前に解決し、未登録・不正なら送らない。
    identity = await _resolve_staff_identity(db, tenant_id, current_user.id)
    discord_msg_id = await _send_discord_as_staff(
        db, tenant_id=tenant_id, lead_id=lead_id, channel_id=dm_channel_id,
        identity=identity, content=text_body,
    )
    sent_by_staff_id = current_user.id  # ADR-1008: users.id（identity.staff_id は使わない）

    # meta_messages に outbound 行 INSERT
    insert_result = await db.execute(
        text(f"""
            INSERT INTO {meta_messages_t}
                (tenant_id, lead_id, platform, sender_id, message_text,
                 direction, message_id, recipient_id,
                 sent_by_staff_id, created_at)
            VALUES
                (:tenant_id, :lead_id, 'discord', :sender_id, :text,
                 'outbound', :message_id, :recipient_id,
                 :sent_by_staff_id, NOW())
            ON CONFLICT (message_id) WHERE message_id IS NOT NULL
            DO UPDATE SET sent_by_staff_id = EXCLUDED.sent_by_staff_id,
                          lead_id = EXCLUDED.lead_id
            RETURNING id, created_at
        """),
        {
            "tenant_id": tenant_id,
            "lead_id": lead_id,
            "sender_id": f"bot:{tenant_id}",
            "text": text_body,
            "message_id": discord_msg_id,
            "recipient_id": discord_user_id,
            "sent_by_staff_id": sent_by_staff_id,
        },
    )
    new_row = insert_result.first()
    new_id = int(new_row[0]) if new_row else 0
    new_created_at = new_row[1] if new_row else None

    await _record_send_audit_safely(
        db, tenant_id=tenant_id, user_id=current_user.id,
        action="discord_message_sent", record_id=new_id,
        new_data={"lead_id": lead_id, "platform": "discord", "message_id": discord_msg_id},
    )
    await db.commit()

    return {
        "id": new_id,
        "message_id": discord_msg_id,
        "messaging_type": None,
        "message_tag": None,
        "sent_at": _meta_msg_format_dt(new_created_at),
        "lead_id": lead_id,
        "platform": "discord",
    }


# ---------------------------------------------------------------------------
# POST /leads/{lead_id}/messages/image — 画像メッセージ送信
# ---------------------------------------------------------------------------

# 許可する画像 MIME タイプ（Meta Messenger 対応形式）
_ALLOWED_IMAGE_TYPES = frozenset({
    "image/jpeg", "image/png", "image/gif", "image/webp",
})
# ファイルサイズ上限: 8MB（Meta 制限は 25MB だが運用バッファを考慮）
_MAX_IMAGE_BYTES = 8 * 1024 * 1024


@router.post(
    "/leads/{lead_id}/messages/image",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("messaging.send"))],
)
async def send_lead_image_message(
    lead_id: int,
    image: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """指定 lead に Meta 経由で画像メッセージを送信する（Sprint 2）。

    1. バリデーション: MIME タイプ (image/*) + サイズ (≤8MB)
    2. lead 存在確認 + platform 推論（text 送信と同じロジック）
    3. messaging window 判定（Meta のみ）
    4. Meta Attachment Upload API でアップロード → attachment_id 取得
    5. Meta Send API で attachment_id を使って送信
    6. meta_messages に direction='outbound', attachment_type='image' で INSERT

    Discord は画像送信未対応（400）。
    """
    # ----- (1) バリデーション -----
    content_type = image.content_type or ""
    if content_type not in _ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"サポートされていない画像形式です（{content_type}）。JPEG/PNG/GIF/WebP を使用してください",
        )
    file_bytes = await image.read()
    if len(file_bytes) > _MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"ファイルサイズが上限（8MB）を超えています（{len(file_bytes) // 1024 // 1024}MB）",
        )
    if not file_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="空のファイルです")

    # ----- (2) lead 存在 + tenant 確認 -----
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    meta_messages_t = tenant_table_ref(db, tenant_id, "meta_messages")
    tenant_meta_config_t = tenant_table_ref(db, tenant_id, "tenant_meta_config")

    lead_q = await db.execute(
        text(f"SELECT {_LEAD_COLUMNS} FROM {leads_t} "
             "WHERE id = :id AND tenant_id = :tenant_id"),
        {"id": lead_id, "tenant_id": tenant_id},
    )
    lead_row = lead_q.mappings().first()
    if not lead_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:lead")

    # ----- (3) 直近 inbound 取得 + platform 推論 -----
    inbound_q = await db.execute(
        text(f"""
            SELECT created_at, sender_id, platform
            FROM {meta_messages_t}
            WHERE lead_id = :lead_id AND tenant_id = :tenant_id AND direction = 'inbound'
              AND is_manual IS NOT TRUE
            ORDER BY created_at DESC, id DESC LIMIT 1
        """),
        {"lead_id": lead_id, "tenant_id": tenant_id},
    )
    inbound_row = inbound_q.first()
    if inbound_row is None:
        last_inbound_at = None
        inbound_sender_id = None
        inbound_platform = None
    else:
        last_inbound_at = _meta_msg_parse_aware(inbound_row[0])
        inbound_sender_id = inbound_row[1]
        inbound_platform = inbound_row[2]

    channel_type_str = lead_row.get("channel_type") if hasattr(lead_row, "get") else lead_row["channel_type"]
    platform = inbound_platform
    if not platform and channel_type_str and channel_type_str in ("messenger", "instagram", "discord"):
        platform = channel_type_str

    if platform == "discord":
        import os as _os

        from app.services.discord_webhook_sender import OutboundFile

        if not _os.environ.get("DISCORD_BOT_TOKEN"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Discord Bot Token が設定されていません",
            )

        ch_q = await db.execute(
            text(
                f"SELECT discord_guild_channel_id FROM {leads_t} "
                "WHERE id = :id AND tenant_id = :tenant_id"
            ),
            {"id": lead_id, "tenant_id": tenant_id},
        )
        ch_row = ch_q.first()
        if ch_row is None or not ch_row[0]:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Discord チャンネルが設定されていません",
            )
        channel_id = str(ch_row[0])

        dc_filename = image.filename or f"image.{content_type.split('/')[-1]}"

        # 担当者名義で送信する（ADR-159）。staff は送信前に解決し、未登録・不正なら送らない。
        identity = await _resolve_staff_identity(db, tenant_id, current_user.id)
        dc_msg_id = await _send_discord_as_staff(
            db, tenant_id=tenant_id, lead_id=lead_id, channel_id=channel_id,
            identity=identity,
            file=OutboundFile(filename=dc_filename, data=file_bytes, content_type=content_type),
        )
        dc_sent_by_staff_id: int = current_user.id  # ADR-1008: users.id

        dc_insert_params = {
            "tenant_id": tenant_id,
            "lead_id": lead_id,
            "platform": "discord",
            # meta_messages.sender_id は NOT NULL である。
            # 既存のテキスト送信と同じ値を入れる（2026-09-04 に None で 500 を実測）。
            "sender_id": f"bot:{tenant_id}",
            "message_id": dc_msg_id,
            "recipient_id": channel_id,
            "messaging_type": None,
            "message_tag": None,
            "sent_by_staff_id": dc_sent_by_staff_id,
            "page_id": None,
            "attachment_type": "image",
        }
        dc_insert_result = await db.execute(
            text(f"""
                INSERT INTO {meta_messages_t} (
                    tenant_id, lead_id, platform, sender_id, message_text,
                    direction, message_id, recipient_id,
                    messaging_type, message_tag, sent_by_staff_id, page_id,
                    attachment_type, created_at
                )
                VALUES (
                    :tenant_id, :lead_id, :platform, :sender_id, '',
                    'outbound', :message_id, :recipient_id,
                    :messaging_type, :message_tag, :sent_by_staff_id, :page_id,
                    :attachment_type, NOW()
                )
                ON CONFLICT (message_id) WHERE message_id IS NOT NULL
                DO UPDATE SET sent_by_staff_id = EXCLUDED.sent_by_staff_id,
                              lead_id = EXCLUDED.lead_id
                RETURNING id, created_at
            """),
            dc_insert_params,
        )
        dc_new_row = dc_insert_result.first()
        if dc_new_row is None:
            await db.execute(
                text(f"""
                    INSERT INTO {meta_messages_t} (
                        tenant_id, lead_id, platform, sender_id, message_text,
                        direction, message_id, recipient_id,
                        messaging_type, message_tag, sent_by_staff_id, page_id,
                        attachment_type, created_at
                    )
                    VALUES (
                        :tenant_id, :lead_id, :platform, :sender_id, '',
                        'outbound', :message_id, :recipient_id,
                        :messaging_type, :message_tag, :sent_by_staff_id, :page_id,
                        :attachment_type, NOW()
                    )
                """),
                dc_insert_params,
            )
            last_id_row = await db.execute(text("SELECT last_insert_rowid(), CURRENT_TIMESTAMP"))
            new_id_row = last_id_row.first()
            dc_new_id = int(new_id_row[0]) if new_id_row else 0
            dc_new_created_at = new_id_row[1] if new_id_row else None
        else:
            dc_new_id = int(dc_new_row[0])
            dc_new_created_at = dc_new_row[1]

        # 送信画像も自社ディスクへ保存する（attachment-storage 便6・PO決定 2026-09-03）。
        # 受信と同じ形式で置き、lead_attachments に記録する。
        # 保存に失敗しても送信は成功として扱う。受信側と同じ設計。
        dc_attachment_saved = False
        if dc_msg_id:
            try:
                from pathlib import Path
                _att_root = _os.environ.get("ATTACHMENT_ROOT", "/data/attachments")
                _ext = ""
                if dc_filename and "." in dc_filename:
                    _ext = "." + dc_filename.rsplit(".", 1)[1][:10]
                _rel_path = f"tenant_{tenant_id:03d}/lead_{lead_id}/{dc_msg_id}{_ext}"
                _abs_path = Path(_att_root) / _rel_path
                await asyncio.to_thread(_abs_path.parent.mkdir, parents=True, exist_ok=True)
                await asyncio.to_thread(_abs_path.write_bytes, file_bytes)

                attachments_t = tenant_table_ref(db, tenant_id, "lead_attachments")
                await db.execute(
                    text(f"""
                        INSERT INTO {attachments_t}
                            (tenant_id, lead_id, message_id, platform,
                             file_path, file_size, content_type, original_filename)
                        VALUES
                            (:tenant_id, :lead_id, :message_id, 'discord',
                             :file_path, :file_size, :content_type, :original_filename)
                        ON CONFLICT (message_id) DO NOTHING
                    """),
                    {
                        "tenant_id": tenant_id,
                        "lead_id": lead_id,
                        "message_id": str(dc_msg_id),
                        "file_path": _rel_path,
                        "file_size": len(file_bytes),
                        "content_type": content_type,
                        "original_filename": dc_filename,
                    },
                )
                dc_attachment_saved = True

                # 保存した画像を受信箱に表示するため、配信URLを設定する。
                # 受信時と同じ形式（API_BASE はクライアント側が付ける）。
                _att_row = await db.execute(
                    text(f"""
                        SELECT id FROM {attachments_t}
                         WHERE message_id = :message_id
                           AND tenant_id = :tenant_id
                    """),
                    {"message_id": str(dc_msg_id), "tenant_id": tenant_id},
                )
                _att_first = _att_row.first()
                if _att_first is not None:
                    _serve_url = (
                        f"/leads/{lead_id}/attachments/{int(_att_first[0])}"
                    )
                    await db.execute(
                        text(f"""
                            UPDATE {meta_messages_t}
                               SET attachment_url = :url
                             WHERE message_id = :message_id
                               AND tenant_id = :tenant_id
                        """),
                        {
                            "url": _serve_url,
                            "message_id": str(dc_msg_id),
                            "tenant_id": tenant_id,
                        },
                    )
                    logger.info(
                        "[attachment-save] 送信画像の配信URL設定 tenant=%s lead=%s url=%s",
                        tenant_id, lead_id, _serve_url,
                    )
                logger.info(
                    "[attachment-save] 送信画像を保存 tenant=%s lead=%s msg=%s bytes=%s path=%s",
                    tenant_id, lead_id, dc_msg_id, len(file_bytes), _rel_path,
                )
            except Exception:
                logger.warning(
                    "[attachment-save] 送信画像の保存失敗 tenant=%s lead=%s msg=%s",
                    tenant_id, lead_id, dc_msg_id, exc_info=True,
                )

        await _record_send_audit_safely(
            db, tenant_id=tenant_id, user_id=current_user.id,
            action="discord_image_sent", record_id=dc_new_id,
            new_data={
                "lead_id": lead_id,
                "platform": "discord",
                "message_id": dc_msg_id,
                "attachment_type": "image",
            },
        )
        await db.commit()
        from app.auth.dependencies import reset_tenant_context as _reset_ctx
        await _reset_ctx(db, tenant_id)

        return {
            "id": dc_new_id,
            "message_id": dc_msg_id,
            "messaging_type": None,
            "message_tag": None,
            "sent_at": _meta_msg_format_dt(dc_new_created_at),
            "lead_id": lead_id,
            "platform": "discord",
            "attachment_type": "image",
            "attachment_saved": dc_attachment_saved,
        }

    if platform not in ("messenger", "instagram"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="このリードはメッセージング連携されていないため送信できません",
        )

    # ----- (4) messaging window 判定 -----
    state = mw.compute_state(last_inbound_at)
    messaging_type, message_tag = mw.messaging_type_for_state(state)
    if messaging_type is None:
        if state == mw.WindowState.EXPIRED:
            detail = "メッセージウィンドウを超過しています（受信から 7 日以上経過）"
        else:
            detail = "受信履歴がないため送信できません"
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)

    # ----- (5) recipient_id 解決 -----
    recipient_id = _extract_recipient_id(inbound_sender_id)
    if not recipient_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="送信先 ID が解決できません",
        )

    # ----- (6) Page Access Token 取得 -----
    if platform == "messenger":
        token_q = await db.execute(
            text(f"""
                SELECT id, page_id, page_access_token_encrypted, instagram_business_account_id
                FROM {tenant_meta_config_t}
                WHERE tenant_id = :tenant_id AND is_active = TRUE
                ORDER BY connected_at DESC, id DESC LIMIT 1
            """),
            {"tenant_id": tenant_id},
        )
    else:
        token_q = await db.execute(
            text(f"""
                SELECT id, page_id, page_access_token_encrypted, instagram_business_account_id
                FROM {tenant_meta_config_t}
                WHERE tenant_id = :tenant_id AND is_active = TRUE
                  AND instagram_business_account_id IS NOT NULL
                ORDER BY connected_at DESC, id DESC LIMIT 1
            """),
            {"tenant_id": tenant_id},
        )
    config_row = token_q.first()
    if config_row is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="送信に使う Meta 接続が見つかりません（Channels 設定で接続してください）",
        )
    config_id, page_id_for_send, encrypted_token_blob, ig_business_id = (
        int(config_row[0]),
        config_row[1],
        config_row[2],
        config_row[3],
    )
    try:
        page_access_token = encryption.decrypt(_decode_token_blob(encrypted_token_blob))
    except encryption.EncryptionError as e:
        logger.error("Page Access Token 復号失敗: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="保存トークンの復号に失敗しました",
        )

    # ----- (7) Attachment Upload → attachment_id -----
    pid_str = str(page_id_for_send) if page_id_for_send else "me"
    filename = image.filename or f"image.{content_type.split('/')[-1]}"
    try:
        attachment_id = await meta_graph.upload_attachment(
            page_id=pid_str,
            page_access_token=page_access_token,
            file_bytes=file_bytes,
            content_type=content_type,
            filename=filename,
        )
    except MetaGraphAPIError as e:
        logger.warning("Attachment Upload API error for lead %s: %s", lead_id, e.error_type)
        await _record_send_audit_safely(
            db, tenant_id=tenant_id, user_id=current_user.id,
            action="meta_image_upload_failed", record_id=config_id,
            new_data={"lead_id": lead_id, "meta_error": e.to_audit_dict()},
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"detail": "画像アップロードに失敗しました", "error_code": e.error_code},
        )
    except MetaGraphTimeoutError:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="画像アップロードがタイムアウトしました")
    except MetaGraphTransportError as e:
        logger.warning("Attachment Upload transport error for lead %s: %s", lead_id, e)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="画像アップロードへの接続に失敗しました")

    # ----- (8) Meta Send API で attachment_id 送信 -----
    try:
        if platform == "messenger":
            send_result = await meta_graph.send_messenger_attachment(
                page_access_token=page_access_token,
                recipient_id=recipient_id,
                attachment_id=attachment_id,
                messaging_type=messaging_type,
                tag=message_tag,
                page_id=pid_str,
            )
        else:  # instagram
            if not ig_business_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Instagram Business Account が紐づいていません",
                )
            send_result = await meta_graph.send_instagram_attachment(
                page_access_token=page_access_token,
                page_id=pid_str,
                recipient_id=recipient_id,
                attachment_id=attachment_id,
                messaging_type=messaging_type,
                tag=message_tag,
            )
    except MetaGraphRateLimitError:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail={"message": "Meta APIのレート制限に達しました"})
    except MetaGraphTimeoutError:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="Meta Send API がタイムアウトしました")
    except MetaGraphAPIError as e:
        logger.warning("Meta Send API error (image) for lead %s: %s", lead_id, e.error_type)
        await _record_send_audit_safely(
            db, tenant_id=tenant_id, user_id=current_user.id,
            action="meta_image_send_failed", record_id=config_id,
            new_data={"lead_id": lead_id, "meta_error": e.to_audit_dict()},
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"detail": "Meta Send API がエラーを返しました", "error_code": e.error_code},
        )
    except MetaGraphError as e:
        logger.warning("Meta Send transport error (image) for lead %s: %s", lead_id, e)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Meta Send API への接続に失敗しました")

    # ----- (9) sent_by_staff_id（ADR-1008: ログイン中の users.id） -----
    sent_by_staff_id: int = current_user.id

    # ----- (10) meta_messages に outbound 行 INSERT -----
    sender_id = page_id_for_send if platform == "messenger" else (ig_business_id or page_id_for_send)
    page_id_for_message = page_id_for_send if platform == "messenger" else None
    insert_params = {
        "tenant_id": tenant_id,
        "lead_id": lead_id,
        "platform": platform,
        "sender_id": str(sender_id) if sender_id is not None else None,
        "message_id": send_result.get("message_id"),
        "recipient_id": recipient_id,
        "messaging_type": messaging_type,
        "message_tag": message_tag,
        "sent_by_staff_id": sent_by_staff_id,
        "page_id": page_id_for_message,
        "attachment_type": "image",
    }
    insert_result = await db.execute(
        text(f"""
            INSERT INTO {meta_messages_t} (
                tenant_id, lead_id, platform, sender_id, message_text,
                direction, message_id, recipient_id,
                messaging_type, message_tag, sent_by_staff_id, page_id,
                attachment_type, created_at
            )
            VALUES (
                :tenant_id, :lead_id, :platform, :sender_id, '',
                'outbound', :message_id, :recipient_id,
                :messaging_type, :message_tag, :sent_by_staff_id, :page_id,
                :attachment_type, NOW()
            )
            ON CONFLICT (message_id) WHERE message_id IS NOT NULL
            DO UPDATE SET sent_by_staff_id = EXCLUDED.sent_by_staff_id,
                          lead_id = EXCLUDED.lead_id,
                          messaging_type = EXCLUDED.messaging_type,
                          message_tag = EXCLUDED.message_tag
            RETURNING id, created_at
        """),
        insert_params,
    )
    new_row = insert_result.first()
    if new_row is None:
        await db.execute(
            text(f"""
                INSERT INTO {meta_messages_t} (
                    tenant_id, lead_id, platform, sender_id, message_text,
                    direction, message_id, recipient_id,
                    messaging_type, message_tag, sent_by_staff_id, page_id,
                    attachment_type, created_at
                )
                VALUES (
                    :tenant_id, :lead_id, :platform, :sender_id, '',
                    'outbound', :message_id, :recipient_id,
                    :messaging_type, :message_tag, :sent_by_staff_id, :page_id,
                    :attachment_type, NOW()
                )
            """),
            insert_params,
        )
        last_id_row = await db.execute(text("SELECT last_insert_rowid(), CURRENT_TIMESTAMP"))
        new_id_row = last_id_row.first()
        new_id = int(new_id_row[0]) if new_id_row else 0
        new_created_at = new_id_row[1] if new_id_row else None
    else:
        new_id = int(new_row[0])
        new_created_at = new_row[1]

    await _record_send_audit_safely(
        db, tenant_id=tenant_id, user_id=current_user.id,
        action="meta_image_sent", record_id=new_id,
        new_data={
            "lead_id": lead_id,
            "platform": platform,
            "messaging_type": messaging_type,
            "message_tag": message_tag,
            "message_id": send_result.get("message_id"),
            "attachment_type": "image",
        },
    )
    await db.commit()

    return {
        "id": new_id,
        "message_id": send_result.get("message_id"),
        "messaging_type": messaging_type,
        "message_tag": message_tag,
        "sent_at": _meta_msg_format_dt(new_created_at),
        "lead_id": lead_id,
        "platform": platform,
        "attachment_type": "image",
    }


# ---------------------------------------------------------------------------
# GET /leads/stream — SSE リアルタイム通知（Phase 3）
# ---------------------------------------------------------------------------
from starlette.requests import Request
from starlette.responses import StreamingResponse

_SSE_HEARTBEAT_SEC = 30


@router.get(
    "/leads/stream",
    dependencies=[Depends(require_permission("leads.view"))],
)
async def stream_leads_updates(
    request: Request,
    tenant_id: int = Depends(get_current_tenant),
) -> StreamingResponse:
    """
    SSE でリード一覧の更新を通知する。
    リード作成・更新・削除時に "event: update" を送信。
    30 秒ごとにハートビート ping。
    """
    from app.services.sse_pubsub import (
        decrement_connection,
        increment_connection,
        subscribe_leads,
    )

    if not await increment_connection("leads", tenant_id):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SSE接続数が上限に達しています",
        )

    async def event_generator():
        gen = subscribe_leads(tenant_id)
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    await asyncio.wait_for(gen.__anext__(), timeout=_SSE_HEARTBEAT_SEC)
                    yield "event: update\ndata: {}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                except StopAsyncIteration:
                    break
                except Exception:
                    logger.warning(
                        "SSE leads generator 予期しないエラー: tenant_id=%s", tenant_id, exc_info=True
                    )
                    break
        finally:
            await gen.aclose()
            await decrement_connection("leads", tenant_id)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


# ---------------------------------------------------------------------------
# ADR-119 / ADR-1049: リード統合（merge）エンドポイント
# ---------------------------------------------------------------------------


class LeadMergeRequest(BaseModel):
    loser_id: int = Field(..., description="吸収されて削除される側のリード ID")
    reason: Optional[str] = Field(None, description="統合の理由（audit_logs に記録）")


class _MergeTable(NamedTuple):
    """統合で lead_id を付け替える表 1 つ分の定義。

    schema: "tenant"（テナントスキーマ）か "public"
    unique: 一意の決まりの種類（None / "channel" / "pair" / "single"）
    dup_sql: 一意の決まりで loser 側を消す条件（loser 行 = l、master 行 = m の別名）
    tenant_scoped: public の表で tenant_id も条件に入れるか
    """

    name: str
    schema: str
    unique: Optional[str] = None
    dup_sql: Optional[str] = None
    tenant_scoped: bool = False


# 13 表の一覧（計画・実行・試験が同じ定数を読む。ADR-1049）
LEAD_MERGE_TABLES: tuple[_MergeTable, ...] = (
    _MergeTable("companies", "tenant"),
    _MergeTable("contacts", "tenant"),
    _MergeTable("meta_messages", "tenant"),
    _MergeTable(
        "lead_channels", "tenant", "channel",
        "m.platform = l.platform AND m.external_id = l.external_id",
    ),
    _MergeTable("conversation_logs", "tenant"),
    _MergeTable("quotes", "tenant"),
    _MergeTable("deal_close_reasons", "tenant", "pair", "m.reason_id = l.reason_id"),
    _MergeTable("lead_attachments", "tenant"),
    _MergeTable("lead_sales_form_selections", "tenant", "pair", "m.option_id = l.option_id"),
    _MergeTable("message_labels", "tenant"),
    _MergeTable("customer_scores", "tenant", "single", "TRUE"),
    _MergeTable("outbound_translation_drafts", "tenant"),
    _MergeTable("registration_tokens", "public", tenant_scoped=True),
)

# 空欄埋めの対象外（状態と見込度ランクは統合で変えない）
_MERGE_FILL_EXCLUDED = {"status", "prospect_rank"}
# 獲得者（報酬）は人が直せる列ではないが、統合では残す側が空なら引き継ぐ
_MERGE_FILL_ONLY = {"acquired_by_user_id"}
_MERGE_FILL_COLUMNS = tuple(sorted((_UPDATABLE_COLUMNS - _MERGE_FILL_EXCLUDED) | _MERGE_FILL_ONLY))


def _merge_is_blank(value) -> bool:
    """NULL・空文字（空白のみを含む）・空の配列を「空欄」とみなす。"""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def _merge_table_ref(db: AsyncSession, tenant_id: int, spec: _MergeTable) -> str:
    if spec.schema == "public":
        return f"public.{spec.name}" if is_postgresql(db) else spec.name
    return tenant_table_ref(db, tenant_id, spec.name)


def _merge_scope_sql(spec: _MergeTable, alias: str) -> str:
    return f" AND {alias}.tenant_id = :tenant_id" if spec.tenant_scoped else ""


def _merge_dup_where(spec: _MergeTable, table_ref: str) -> str:
    """一意の決まりで消す loser 行の条件（"l" が loser 行）。無ければ空文字。"""
    if not spec.unique:
        return ""
    return (
        " AND EXISTS (SELECT 1 FROM " + table_ref + " m WHERE m.lead_id = :master"
        + _merge_scope_sql(spec, "m") + " AND " + str(spec.dup_sql) + ")"
    )


async def _load_merge_pair(
    db: AsyncSession, tenant_id: int, master_id: int, loser_id: int, *, lock: bool
):
    """master / loser を読み、入力の検査を行う（自分自身・無い番号・loser が lead でない）。"""
    if master_id == loser_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="master_id と loser_id が同じです。自己マージはできません。",
        )
    leads_t = tenant_table_ref(db, tenant_id, "leads")
    low_id, high_id = min(master_id, loser_id), max(master_id, loser_id)
    suffix = "FOR UPDATE" if lock else ""
    res = await db.execute(
        text(f"""
            SELECT {_LEAD_COLUMNS}, acquired_by_user_id
            FROM {leads_t}
            WHERE id IN (:id1, :id2) AND tenant_id = :tenant_id
            ORDER BY id
            {suffix}
        """),
        {"id1": low_id, "id2": high_id, "tenant_id": tenant_id},
    )
    rows_by_id = {r["id"]: r for r in res.mappings().all()}
    master_row = rows_by_id.get(master_id)
    loser_row = rows_by_id.get(loser_id)
    if not master_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"master リード (id={master_id}) が見つかりません",
        )
    if not loser_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"loser リード (id={loser_id}) が見つかりません",
        )
    if loser_row["status"] != "lead":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"loser リード (id={loser_id}) は統合できない状態です（status={loser_row['status']}）。"
                "lead 状態以外のリードを loser にすることはサポートしていません。"
            ),
        )
    return master_row, loser_row


async def _plan_lead_merge(
    db: AsyncSession, tenant_id: int, master_row, loser_row
) -> dict:
    """統合の計画（書き込まない）。

    返す形:
      tables: [{table, moved, deleted}]  moved = 付け替わる件数、deleted = 一意の決まりで消える loser 側の件数
      fills:  [{field, current, new}]    master が空欄で loser に値がある項目
    """
    params = {"master": master_row["id"], "loser": loser_row["id"], "tenant_id": tenant_id}
    tables = []
    for spec in LEAD_MERGE_TABLES:
        ref = _merge_table_ref(db, tenant_id, spec)
        total = (await db.execute(
            text(f"SELECT count(*) FROM {ref} l WHERE l.lead_id = :loser" + _merge_scope_sql(spec, "l")),
            params,
        )).scalar_one()
        deleted = 0
        if spec.unique:
            deleted = (await db.execute(
                text(
                    f"SELECT count(*) FROM {ref} l WHERE l.lead_id = :loser"
                    + _merge_scope_sql(spec, "l") + _merge_dup_where(spec, ref)
                ),
                params,
            )).scalar_one()
        tables.append({"table": spec.name, "moved": int(total) - int(deleted), "deleted": int(deleted)})

    fills = []
    for col in _MERGE_FILL_COLUMNS:
        if _merge_is_blank(master_row[col]) and not _merge_is_blank(loser_row[col]):
            fills.append({"field": col, "current": master_row[col], "new": loser_row[col]})
    return {"tables": tables, "fills": fills}


async def _execute_lead_merge(
    db: AsyncSession, tenant_id: int, master_row, loser_row, plan: dict
) -> dict:
    """計画を実行する。順番: 重複を消す → 13 表を付け替える → 空欄を埋める → loser を消す。"""
    params = {"master": master_row["id"], "loser": loser_row["id"], "tenant_id": tenant_id}
    moved: dict[str, int] = {}
    deleted: dict[str, int] = {}
    deleted_rows: dict[str, list[dict]] = {}

    for spec in LEAD_MERGE_TABLES:
        if not spec.unique:
            deleted[spec.name] = 0
            continue
        ref = _merge_table_ref(db, tenant_id, spec)
        where = " WHERE l.lead_id = :loser" + _merge_scope_sql(spec, "l") + _merge_dup_where(spec, ref)
        # 手で戻すときの材料: 消す前に行の全項目を取る（監査ログへ入れる）
        rows = (await db.execute(text(f"SELECT l.* FROM {ref} AS l{where}"), params)).mappings().all()
        if rows:
            deleted_rows[spec.name] = [jsonable_encoder(dict(r)) for r in rows]
        deleted[spec.name] = (await db.execute(
            text(f"DELETE FROM {ref} AS l{where}"),
            params,
        )).rowcount or 0

    for spec in LEAD_MERGE_TABLES:
        ref = _merge_table_ref(db, tenant_id, spec)
        scope = " AND tenant_id = :tenant_id" if spec.tenant_scoped else ""
        moved[spec.name] = (await db.execute(
            text(f"UPDATE {ref} SET lead_id = :master WHERE lead_id = :loser{scope}"),
            params,
        )).rowcount or 0

    leads_t = tenant_table_ref(db, tenant_id, "leads")
    filled_fields = [f["field"] for f in plan["fills"]]
    if filled_fields:
        sets = ", ".join(f"{c} = :fill_{c}" for c in filled_fields)
        fill_params = {f"fill_{f['field']}": f["new"] for f in plan["fills"]}
        await db.execute(
            text(
                f"UPDATE {leads_t} SET {sets}, updated_at = NOW() "
                "WHERE id = :master AND tenant_id = :tenant_id"
            ),
            {**fill_params, "master": master_row["id"], "tenant_id": tenant_id},
        )

    await db.execute(
        text(f"DELETE FROM {leads_t} WHERE id = :loser AND tenant_id = :tenant_id"),
        {"loser": loser_row["id"], "tenant_id": tenant_id},
    )
    return {
        "moved": moved,
        "deleted": deleted,
        "deleted_rows": deleted_rows,
        "filled_fields": filled_fields,
    }


@router.post(
    "/leads/{master_id}/merge/preview",
    response_model=LeadMergePreview,
    dependencies=[Depends(require_permission("leads.delete"))],
)
async def preview_merge_leads(
    master_id: int,
    body: LeadMergeRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """統合の下見（書き込まない）。統合と同じ計画の関数を使い、件数と埋まる項目を返す。"""
    master_row, loser_row = await _load_merge_pair(
        db, tenant_id, master_id, body.loser_id, lock=False
    )
    plan = await _plan_lead_merge(db, tenant_id, master_row, loser_row)
    return LeadMergePreview(**jsonable_encoder(plan))


@router.post(
    "/leads/{master_id}/merge",
    response_model=LeadResponse,
    dependencies=[Depends(require_permission("leads.delete"))],
)
async def merge_leads(
    master_id: int,
    body: LeadMergeRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """リードの重複統合（loser → master へ 13 表を付け替え、空欄を埋め、loser を削除）。

    認可: `leads.delete` 権限が必要（統合は実質 loser の DELETE を含むため）。

    guard: loser.status != 'lead' → 400。master の状態は許可。

    処理順序（同一トランザクション。ADR-1049）:
      1. master / loser を FOR UPDATE ロック（昇順 ID・デッドロック防止）と guard
      2. 計画を作る（付け替え件数・一意の決まりで消す件数・埋まる項目）
      3. 一意の決まりがある表の loser 側の重複を消す
      4. 13 表の lead_id を master へ付け替える
      5. master の空欄を loser の値で埋める（master に値があれば変えない）
      6. loser 削除
      7. 監査ログ 2 件 → commit → 知らせ
    """
    loser_id = body.loser_id
    master_row, loser_row = await _load_merge_pair(db, tenant_id, master_id, loser_id, lock=True)
    plan = await _plan_lead_merge(db, tenant_id, master_row, loser_row)
    result = await _execute_lead_merge(db, tenant_id, master_row, loser_row, plan)
    moved = result["moved"]

    # ADR-1091: 会社・請求先・支払いが残る側へ移るので、3 つがそろうことがある（読み直しの前に）
    await promote_lead_if_customer(
        db, tenant_id, master_id,
        actor_user_id=current_user.id, via="lead_merge",
    )

    leads_t = tenant_table_ref(db, tenant_id, "leads")
    updated_res = await db.execute(
        text(f"SELECT {_LEAD_COLUMNS} FROM {leads_t} WHERE id = :id AND tenant_id = :tid"),
        {"id": master_id, "tid": tenant_id},
    )
    master_updated = updated_res.mappings().first()
    registration_completed = await is_registration_completed(db, tenant_id, master_id)

    merge_summary = {
        "loser_id": loser_id,
        "loser_customer_name": loser_row["customer_name"],
        "reassigned_companies": moved["companies"],
        "reassigned_contacts": moved["contacts"],
        "reassigned_messages": moved["meta_messages"],
        "reassigned_channels": moved["lead_channels"],
        "reassigned_tables": moved,
        "deleted_duplicates": result["deleted"],
        "deleted_rows": result["deleted_rows"],
        "filled_fields": result["filled_fields"],
        "reason": body.reason,
    }
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="merge_absorb", table_name="leads", record_id=master_id,
        old_data=dict(master_row),
        new_data=merge_summary,
    )
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="merge_delete", table_name="leads", record_id=loser_id,
        old_data=dict(loser_row),
        new_data={"merged_into": master_id, "reason": body.reason},
    )

    await db.commit()
    await reset_tenant_context(db, tenant_id)
    await invalidate_dashboard_cache(tenant_id)
    try:
        from app.services.sse_pubsub import publish_leads_update
        await publish_leads_update(tenant_id)
    except Exception:
        logging.warning("[Leads] SSE publish 失敗（リード統合継続）: tenant_id=%s", tenant_id)

    logger.info(
        "[merge_leads] tenant=%d master=%d ← loser=%d moved=%s deleted=%s filled=%s",
        tenant_id, master_id, loser_id, moved, result["deleted"], result["filled_fields"],
    )

    return LeadResponse(
        **master_updated,
        registration_completed=registration_completed,
    )


# ---------------------------------------------------------------------------
# ADR-136: リードの取引実績サマリー（v_company_stats 経由）
# ---------------------------------------------------------------------------

@router.get(
    "/leads/{lead_id}/stats",
    response_model=LeadStatsResponse,
    dependencies=[Depends(require_permission("leads.view"))],
)
async def get_lead_stats(
    lead_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """v_company_stats 経由でリードに紐づく会社の取引実績を返す（ADR-136）。

    companies.lead_id でリードから会社を逆引きし、v_company_stats の定義値を返す。
    公式定義: paid_at IS NOT NULL AND voided_at IS NULL の請求書合計（ADR-108）。
    会社が未登録またはビューが存在しない場合はゼロ値を返す。
    """
    companies_t = tenant_table_ref(db, tenant_id, "companies")

    co_res = await db.execute(
        text(f"SELECT id FROM {companies_t} WHERE lead_id = :lid LIMIT 1"),
        {"lid": lead_id},
    )
    co_row = co_res.mappings().first()

    if co_row is None:
        return LeadStatsResponse(
            total_deal_amount=Decimal("0"),
            paid_invoice_count=0,
            last_paid_at=None,
            conversation_count=0,
            last_conversation_at=None,
        )

    company_id = co_row["id"]

    try:
        stats_res = await db.execute(
            text("""
                SELECT total_deal_amount, paid_invoice_count, last_paid_at,
                       conversation_count, last_conversation_at
                FROM v_company_stats
                WHERE company_id = :cid
            """),
            {"cid": company_id},
        )
        stats_row = stats_res.mappings().first()
    except Exception:
        stats_row = None

    if stats_row is None:
        return LeadStatsResponse(
            total_deal_amount=Decimal("0"),
            paid_invoice_count=0,
            last_paid_at=None,
            conversation_count=0,
            last_conversation_at=None,
        )

    return LeadStatsResponse(
        total_deal_amount=Decimal(str(stats_row["total_deal_amount"] or 0)),
        paid_invoice_count=int(stats_row["paid_invoice_count"] or 0),
        last_paid_at=stats_row["last_paid_at"],
        conversation_count=int(stats_row["conversation_count"] or 0),
        last_conversation_at=stats_row["last_conversation_at"],
    )


# ---------------------------------------------------------------------------
# ADR-143 Phase B: 相手言語の多数決自動判定
# ---------------------------------------------------------------------------

class RecipientLanguageResponse(BaseModel):
    """GET /leads/{lead_id}/recipient-language のレスポンス。"""

    language: str | None
    total_records: int
    confident: bool


@router.get(
    "/leads/{lead_id}/recipient-language",
    response_model=RecipientLanguageResponse,
    dependencies=[Depends(require_permission("leads.view"))],
)
async def get_recipient_language(
    lead_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """リードの inbound 受信履歴から相手言語を多数決で判定する（ADR-143 Phase B）。

    lang_judge.judge_recipient_language に委譲。
    RLS: lang_judge 内クエリはスキーマ修飾済みのため set_tenant_context 不要。
    """
    from app.services.lang_judge import judge_recipient_language

    result = await judge_recipient_language(db=db, tenant_id=tenant_id, lead_id=lead_id)
    return RecipientLanguageResponse(
        language=result.language,
        total_records=result.total_records,
        confident=result.confident,
    )
