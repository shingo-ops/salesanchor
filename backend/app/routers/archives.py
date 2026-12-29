from __future__ import annotations

"""
アーカイブ・復元API。

顧客/案件/注文等の古いデータをアーカイブし、必要時に復元する。

変更履歴:
  2026-04-17: 初版作成（Phase 4）
"""

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_permission,
    reset_tenant_context,
)
from app.database import get_db
from app.models import User
from app.services.audit import record_audit_log

router = APIRouter()

ARCHIVABLE_TABLES = {"leads", "quotes"}
# 復元は番号を捨てて入れ直すので、結び付きが切れる。注文と請求書は保管も復元もしない（invoice-order-link D26）
_UNSUPPORTED_TABLES = {"orders", "invoices"}


def _not_supported() -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail="archive_not_supported")


async def _quote_has_sources(db: AsyncSession, quote_id: int) -> bool:
    result = await db.execute(
        text(
            "SELECT 1 FROM quote_item_sources s JOIN quote_items i ON i.id = s.quote_item_id "
            "WHERE i.quote_id = :id LIMIT 1"
        ),
        {"id": quote_id},
    )
    return result.first() is not None


async def _quote_has_invoice(db: AsyncSession, quote_id: int) -> bool:
    result = await db.execute(text("SELECT 1 FROM invoices WHERE quote_id = :id LIMIT 1"), {"id": quote_id})
    return result.first() is not None


async def _insert_copy(db: AsyncSession, table: str, data: dict) -> None:
    """控えの1行を元の表へ入れる。値の型は PostgreSQL が読み、列の名前は今の表にある物だけを使う。"""
    result = await db.execute(
        text(
            "SELECT attname FROM pg_attribute WHERE attrelid = to_regclass(CAST(:table AS TEXT)) "
            "AND attnum > 0 AND NOT attisdropped ORDER BY attnum"
        ),
        {"table": table},
    )
    cols = ", ".join(f'"{name}"' for name in result.scalars().all() if name in data)
    await db.execute(
        text(f"INSERT INTO {table} ({cols}) SELECT {cols} FROM jsonb_populate_record(NULL::{table}, CAST(:data AS JSONB))"),
        {"data": json.dumps(data, ensure_ascii=False)},
    )


def _is_foreign_key_violation(exc: IntegrityError) -> bool:
    orig = getattr(exc, "orig", None)
    return (getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)) == "23503"


class ArchiveRequest(BaseModel):
    source_table: str = Field(min_length=1, max_length=100)
    source_id: int = Field(ge=1)


class ArchiveResponse(BaseModel):
    id: int
    source_table: str
    source_id: int
    archived_by: int | None
    archived_at: datetime
    restored_at: datetime | None
    model_config = {"from_attributes": True}


@router.get("/archives", response_model=list[ArchiveResponse],
            dependencies=[Depends(require_permission("archive.view"))])
async def list_archives(
    source_table: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    offset = (page - 1) * per_page
    conditions = []
    params: dict = {"limit": per_page, "offset": offset}
    if source_table:
        conditions.append("source_table = :st")
        params["st"] = source_table
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    result = await db.execute(
        text(f"SELECT id, source_table, source_id, archived_by, archived_at, restored_at FROM archives {where} ORDER BY archived_at DESC LIMIT :limit OFFSET :offset"),
        params,
    )
    return [ArchiveResponse(**row) for row in result.mappings().all()]


@router.post("/archives", response_model=ArchiveResponse, status_code=201,
             dependencies=[Depends(require_permission("archive.manage"))])
async def archive_record(
    data: ArchiveRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """レコードをアーカイブする（元データをJSONB保存後、元テーブルから削除）"""
    if data.source_table in _UNSUPPORTED_TABLES:
        raise _not_supported()
    if data.source_table not in ARCHIVABLE_TABLES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"アーカイブ対象外のテーブルです。対象: {', '.join(sorted(ARCHIVABLE_TABLES))}")

    # 元データ取得（保管の間に変わらないように行へ鍵を付ける）
    result = await db.execute(
        text(f"SELECT * FROM {data.source_table} WHERE id = :id FOR UPDATE"),
        {"id": data.source_id},
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:archive_target")
    copy = dict(row)
    if data.source_table == "quotes":
        # 仕入元の控えを持つ見積は保管しない（保管すると控えが消える）。請求書が指す見積も同じ（取り消し済みも含む）
        if await _quote_has_sources(db, data.source_id) or await _quote_has_invoice(db, data.source_id):
            raise _not_supported()
        items = await db.execute(
            text("SELECT * FROM quote_items WHERE quote_id = :id ORDER BY id"), {"id": data.source_id}
        )
        copy["_items"] = [dict(item) for item in items.mappings().all()]

    archived_data = json.dumps(copy, ensure_ascii=False, default=str)

    # アーカイブに保存
    arch_result = await db.execute(
        text("""
            INSERT INTO archives (tenant_id, source_table, source_id, archived_data, archived_by)
            VALUES (:tid, :table, :sid, CAST(:data AS JSONB), :by)
            RETURNING id, source_table, source_id, archived_by, archived_at, restored_at
        """),
        {"tid": tenant_id, "table": data.source_table, "sid": data.source_id,
         "data": archived_data, "by": current_user.id},
    )
    arch_row = arch_result.mappings().first()

    # 元テーブルから削除
    await db.execute(text(f"DELETE FROM {data.source_table} WHERE id = :id"), {"id": data.source_id})

    await record_audit_log(db=db, tenant_id=tenant_id, user_id=current_user.id,
                           action="archive", table_name=data.source_table, record_id=data.source_id,
                           old_data={k: v for k, v in dict(row).items() if k != "internal_note"})
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5
    return ArchiveResponse(**dict(arch_row))


@router.post("/archives/{archive_id}/restore", response_model=ArchiveResponse,
             dependencies=[Depends(require_permission("archive.manage"))])
async def restore_record(
    archive_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    """アーカイブから元テーブルにレコードを復元する"""
    # 控えの行に鍵を付ける（同時に押されても復元は1回だけ）
    result = await db.execute(
        text("SELECT id, source_table, source_id, archived_data, restored_at FROM archives WHERE id = :id FOR UPDATE"),
        {"id": archive_id},
    )
    arch = result.mappings().first()
    if not arch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:archive")
    if arch["source_table"] not in ARCHIVABLE_TABLES:
        raise _not_supported()
    if arch["restored_at"] is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="既に復元済みです")

    table = arch["source_table"]
    data = json.loads(arch["archived_data"]) if isinstance(arch["archived_data"], str) else arch["archived_data"]

    # 見積の商品の行は控えの _items にある。元の番号のまま戻す
    items = data.pop("_items", [])
    try:
        await _insert_copy(db, table, data)
        for item in items:
            await _insert_copy(db, "quote_items", item)
    except IntegrityError as exc:
        if not _is_foreign_key_violation(exc):
            raise
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="archive_parent_missing") from exc

    # アーカイブに復元マーク
    updated = await db.execute(
        text("""
            UPDATE archives SET restored_at = NOW(), restored_by = :by
            WHERE id = :id
            RETURNING id, source_table, source_id, archived_by, archived_at, restored_at
        """),
        {"by": current_user.id, "id": archive_id},
    )
    row = updated.mappings().first()

    await record_audit_log(db=db, tenant_id=tenant_id, user_id=current_user.id,
                           action="restore", table_name=table, record_id=arch["source_id"],
                           new_data={"archive_id": archive_id})
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5
    return ArchiveResponse(**dict(row))
