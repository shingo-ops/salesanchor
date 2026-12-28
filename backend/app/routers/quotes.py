from __future__ import annotations

"""
見積もり管理API。

見積ヘッダー + 明細（quote_items）の一括管理。
ステータス遷移: draft → sent → approved/rejected → expired
承認済み見積もりは POST /invoices/from-quote/{id} で請求書に変換可能。

変更履歴:
  2026-04-17: 初版作成（Phase 2）
  2026-04-27: Phase 1-B-2 Step 5d — 旧 customer_id 系統撤去
    （resolver / customer 経路廃止、company_id + contact_id を唯一の正に）
"""

from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

_JST = ZoneInfo("Asia/Tokyo")

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_permission,
    reset_tenant_context,
)
from app.cache import invalidate_dashboard_cache
from app.database import get_db
from app.models import User
from app.schemas.quote import (
    QuoteCreate,
    QuoteDetailResponse,
    QuoteItemResponse,
    QuoteNoteResponse,
    QuoteResponse,
    QuoteUpdate,
)
from app.services import item_sources
from app.services.audit import record_audit_log

router = APIRouter()

_QUOTE_COLUMNS = """
    id, quote_code, lead_id, company_id, contact_id, currency,
    subtotal, shipping_fee, tax_amount, total_amount,
    status, validity_date, shipping_country, shipping_carrier,
    delivery_info, pdf_url, notes, created_by,
    created_at, updated_at
"""

_UPDATABLE_COLUMNS = {
    "currency", "shipping_fee", "tax_amount",
    "shipping_country", "shipping_carrier", "delivery_info", "notes", "internal_note",
}

# 社内用の備考は詳細と更新の応答だけに付ける（一覧・監査の本文には入れない）
_QUOTE_DETAIL_COLUMNS = f"{_QUOTE_COLUMNS}, internal_note"


def _audit_values(values) -> dict:
    """監査の本文には社内用の備考を書かない。"""
    return {k: v for k, v in dict(values).items() if k != "internal_note"}


async def _get_quote_items(db: AsyncSession, quote_id: int) -> list[dict]:
    result = await db.execute(
        text("""
            SELECT id, product_id, product_name, name_en, condition, unit,
                   quantity, unit_price, weight, subtotal, sort_order, bundle_size
            FROM quote_items WHERE quote_id = :qid ORDER BY sort_order, id
        """),
        {"qid": quote_id},
    )
    return [dict(row) for row in result.mappings().all()]


async def _quote_detail(db: AsyncSession, tenant_id: int, quote_id: int) -> QuoteDetailResponse | None:
    result = await db.execute(
        text(f"SELECT {_QUOTE_DETAIL_COLUMNS} FROM quotes WHERE id = :id"),
        {"id": quote_id},
    )
    row = result.mappings().first()
    if not row:
        return None
    items = await item_sources.attach_sources(db, tenant_id, "quote", await _get_quote_items(db, quote_id))
    return QuoteDetailResponse(**dict(row), items=[QuoteItemResponse(**i) for i in items])


@router.get(
    "/quotes",
    response_model=list[QuoteResponse],
    dependencies=[Depends(require_permission("quotes.view"))],
)
async def list_quotes(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    company_id: int | None = Query(default=None),
    contact_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    offset = (page - 1) * per_page
    conditions = []
    params: dict = {"limit": per_page, "offset": offset}

    if status_filter:
        conditions.append("q.status = :status")
        params["status"] = status_filter
    if company_id:
        conditions.append("q.company_id = :company_id")
        params["company_id"] = company_id
    if contact_id:
        conditions.append("q.contact_id = :contact_id")
        params["contact_id"] = contact_id
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    # 見積履歴の「顧客」「営業担当」表示用に会社名 / 担当者名 / 起票ユーザー名を JOIN で付与する。
    # companies / contacts はテナントスキーマ（search_path 解決）、users は public 固定。
    # いずれも LEFT JOIN なので欠損行は NULL（QuoteResponse 側で Optional）。
    quote_cols = ", ".join(f"q.{c.strip()}" for c in _QUOTE_COLUMNS.split(",") if c.strip())
    result = await db.execute(
        text(
            f"SELECT {quote_cols}, "
            "co.name AS company_name, "
            "ct.display_name AS contact_name, "
            "u.username AS created_by_name "
            "FROM quotes q "
            "LEFT JOIN companies co ON co.id = q.company_id "
            "LEFT JOIN contacts ct ON ct.id = q.contact_id "
            "LEFT JOIN public.users u ON u.id = q.created_by "
            f"{where} "
            "ORDER BY q.updated_at DESC LIMIT :limit OFFSET :offset"
        ),
        params,
    )
    return [QuoteResponse(**row) for row in result.mappings().all()]


@router.get(
    "/quotes/{quote_id}",
    response_model=QuoteDetailResponse,
    dependencies=[Depends(require_permission("quotes.view"))],
)
async def get_quote(
    quote_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    detail = await _quote_detail(db, tenant_id, quote_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:quote")
    return detail


@router.post(
    "/quotes",
    response_model=QuoteDetailResponse,
    status_code=201,
    dependencies=[Depends(require_permission("quotes.create"))],
)
async def create_quote(
    data: QuoteCreate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """見積もりを作成する（明細を含む一括登録）"""
    company_check = await db.execute(
        text("SELECT lead_id FROM companies WHERE id = :id"),
        {"id": data.company_id},
    )
    company_row = company_check.first()
    if not company_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:company")
    company_lead_id = company_row[0]

    # Step 5d: contact / company の存在 + 所属一致確認のみ
    contact_check = await db.execute(
        text("SELECT company_id FROM contacts WHERE id = :id"),
        {"id": data.contact_id},
    )
    contact_row = contact_check.first()
    if not contact_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:contact")
    if contact_row[0] != data.company_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="指定された担当者は指定会社に所属していません",
        )

    quote_lead_id = company_lead_id
    if quote_lead_id is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="見積もりには lead_id が必要です")

    # 小計計算
    subtotal = sum(item.quantity * item.unit_price for item in data.items)
    shipping = data.shipping_fee or Decimal(0)
    tax = data.tax_amount or Decimal(0)
    total = subtotal + shipping + tax
    validity = datetime.now(_JST).date() + timedelta(days=data.validity_days)

    # 仕入元は、何も保存する前に全部確かめる（1つでも外れたら全部断る）
    stock = await item_sources.Stock.load(db, tenant_id, inputs=[s for item in data.items for s in item.sources])
    resolved = [
        item_sources.resolve_sources(
            item_sources.Item(item.product_id, item.condition, item.unit, item.bundle_size, item.quantity, item.unit_price),
            item.sources, stock, creating=True,
        )
        for item in data.items
    ]

    # ヘッダー作成
    header_result = await db.execute(
        text("""
            INSERT INTO quotes (
                tenant_id, lead_id, company_id, contact_id, currency,
                subtotal, shipping_fee, tax_amount, total_amount,
                status, validity_date, shipping_country, shipping_carrier,
                delivery_info, notes, internal_note, created_by
            ) VALUES (
                :tid, :lid, :company_id, :contact_id, :currency,
                :subtotal, :shipping, :tax, :total,
                'draft', :validity, :country, :carrier,
                :delivery, :notes, :internal_note, :created_by
            ) RETURNING id
        """),
        {
            "tid": tenant_id, "lid": quote_lead_id,
            "company_id": data.company_id, "contact_id": data.contact_id,
            "currency": data.currency, "subtotal": subtotal, "shipping": shipping,
            "tax": tax, "total": total, "validity": validity,
            "country": data.shipping_country, "carrier": data.shipping_carrier,
            "delivery": data.delivery_info, "notes": data.notes, "internal_note": data.internal_note,
            "created_by": current_user.id,
        },
    )
    quote_id = header_result.scalar_one()

    # quote_code 自動採番
    await db.execute(
        text("UPDATE quotes SET quote_code = :code WHERE id = :id"),
        {"code": f"QT-{quote_id:05d}", "id": quote_id},
    )

    # 明細行の作成
    for i, (item, (sources, target)) in enumerate(zip(data.items, resolved)):
        line_subtotal = item.quantity * item.unit_price
        item_result = await db.execute(
            text("""
                INSERT INTO quote_items (quote_id, product_id, product_name, name_en, condition, unit, quantity, unit_price, weight, subtotal, sort_order, bundle_size)
                VALUES (:qid, :pid, :pname, :name_en, :condition, :unit, :qty, :price, :weight, :sub, :sort, :bundle_size)
                RETURNING id
            """),
            {
                "qid": quote_id, "pid": item.product_id, "pname": item.product_name,
                "name_en": item.name_en, "condition": item.condition, "unit": target.unit,
                "qty": item.quantity, "price": item.unit_price, "weight": item.weight,
                "sub": line_subtotal, "sort": i, "bundle_size": target.bundle_size,
            },
        )
        await item_sources.insert_sources(db, "quote", item_result.scalar_one(), sources)

    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="create", table_name="quotes", record_id=quote_id,
        new_data={
            "lead_id": quote_lead_id,
            "company_id": data.company_id,
            "contact_id": data.contact_id,
            "items_count": len(data.items),
            "total": str(total),
        },
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5
    await invalidate_dashboard_cache(tenant_id)

    # 結果取得
    return await _quote_detail(db, tenant_id, quote_id)


@router.patch(
    "/quotes/{quote_id}",
    response_model=QuoteNoteResponse,
    dependencies=[Depends(require_permission("quotes.update"))],
)
async def update_quote(
    quote_id: int,
    data: QuoteUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """見積もりヘッダーを更新する（draft/sent のみ編集可）"""
    old_result = await db.execute(text(f"SELECT {_QUOTE_COLUMNS} FROM quotes WHERE id = :id"), {"id": quote_id})
    old_row = old_result.mappings().first()
    if not old_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:quote")
    if old_row["status"] in ("approved", "rejected", "expired"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"ステータス「{old_row['status']}」の見積もりは編集できません")

    update_data = data.model_dump(exclude_unset=True)
    update_data = {k: v for k, v in update_data.items() if k in _UPDATABLE_COLUMNS}
    if not update_data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="no_fields_to_update")

    # shipping_fee/tax_amount が変わった場合は total を再計算
    new_shipping = update_data.get("shipping_fee", old_row["shipping_fee"]) or Decimal(0)
    new_tax = update_data.get("tax_amount", old_row["tax_amount"]) or Decimal(0)
    update_data["total_amount"] = (old_row["subtotal"] or Decimal(0)) + new_shipping + new_tax

    set_clauses = ", ".join(f"{k} = :{k}" for k in update_data)
    update_data["id"] = quote_id

    result = await db.execute(
        text(f"UPDATE quotes SET {set_clauses}, updated_at = NOW() WHERE id = :id RETURNING {_QUOTE_DETAIL_COLUMNS}"),
        update_data,
    )
    row = result.mappings().first()

    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="update", table_name="quotes", record_id=quote_id,
        old_data=_audit_values(old_row), new_data=_audit_values(update_data),
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5
    await invalidate_dashboard_cache(tenant_id)
    return QuoteNoteResponse(**dict(row))


@router.post(
    "/quotes/{quote_id}/send",
    response_model=QuoteResponse,
    dependencies=[Depends(require_permission("quotes.update"))],
)
async def send_quote(
    quote_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """見積もりを送付済みにする（draft → sent）"""
    result = await db.execute(
        text(f"UPDATE quotes SET status = 'sent', updated_at = NOW() WHERE id = :id AND status = 'draft' RETURNING {_QUOTE_COLUMNS}"),
        {"id": quote_id},
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="draft状態の見積もりのみ送付できます")

    await record_audit_log(db=db, tenant_id=tenant_id, user_id=current_user.id,
                           action="send", table_name="quotes", record_id=quote_id,
                           new_data={"status": "sent"})
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5
    return QuoteResponse(**dict(row))


@router.post(
    "/quotes/{quote_id}/approve",
    response_model=QuoteResponse,
    dependencies=[Depends(require_permission("quotes.approve"))],
)
async def approve_quote(
    quote_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """見積もりを承認する（sent → approved）"""
    result = await db.execute(
        text(f"UPDATE quotes SET status = 'approved', updated_at = NOW() WHERE id = :id AND status = 'sent' RETURNING {_QUOTE_COLUMNS}"),
        {"id": quote_id},
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="sent状態の見積もりのみ承認できます")

    await record_audit_log(db=db, tenant_id=tenant_id, user_id=current_user.id,
                           action="approve", table_name="quotes", record_id=quote_id,
                           new_data={"status": "approved"})
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5
    await invalidate_dashboard_cache(tenant_id)
    return QuoteResponse(**dict(row))


@router.post(
    "/quotes/{quote_id}/reject",
    response_model=QuoteResponse,
    dependencies=[Depends(require_permission("quotes.approve"))],
)
async def reject_quote(
    quote_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """見積もりを却下する（sent → rejected）"""
    result = await db.execute(
        text(f"UPDATE quotes SET status = 'rejected', updated_at = NOW() WHERE id = :id AND status = 'sent' RETURNING {_QUOTE_COLUMNS}"),
        {"id": quote_id},
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="sent状態の見積もりのみ却下できます")

    await record_audit_log(db=db, tenant_id=tenant_id, user_id=current_user.id,
                           action="reject", table_name="quotes", record_id=quote_id,
                           new_data={"status": "rejected"})
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5
    return QuoteResponse(**dict(row))


@router.delete(
    "/quotes/{quote_id}",
    status_code=204,
    dependencies=[Depends(require_permission("quotes.delete"))],
)
async def delete_quote(
    quote_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """見積もりを削除する（draft のみ削除可、それ以外は 400）"""
    old = await db.execute(text(f"SELECT {_QUOTE_COLUMNS} FROM quotes WHERE id = :id"), {"id": quote_id})
    old_row = old.mappings().first()
    if not old_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:quote")
    if old_row["status"] != "draft":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="draft状態の見積もりのみ削除できます")

    await db.execute(text("DELETE FROM quotes WHERE id = :id"), {"id": quote_id})
    await record_audit_log(db=db, tenant_id=tenant_id, user_id=current_user.id,
                           action="delete", table_name="quotes", record_id=quote_id,
                           old_data=dict(old_row))
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5
    await invalidate_dashboard_cache(tenant_id)
