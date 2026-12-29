"""`lead_attachments` の実体ファイルを探して返す（attachment-storage 便4／
attachment-delivery 便の2経路で共有）。

design.md §4「従来どおり404と同じ検査を通す」・§8 判断1（独立審査の指摘 B1）。
`backend/app/routers/attachments_signed.py`（無認証・署名検査）と
`backend/app/routers/leads.py`（認証付き・後方互換）の両方から呼ばれるため、
どちらの router にも属さない services 層に置く。

署名のロジック（`app.services.inbox_attachment_url`）とはあえてファイルを分けている。
あちらは標準ライブラリのみで完結させ、fastapi/sqlalchemy 一式が無い環境でも
署名ロジック単体を import・実行できるようにするため。
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import FileResponse

logger = logging.getLogger(__name__)


async def load_and_serve_lead_attachment(
    db: AsyncSession, *, tenant_id: int, lead_id: int, attachment_id: int
):
    """`lead_attachments` の1行を探し、実体ファイルを返す。

    実体が無い／行が無い場合は 404。`Cache-Control: private` は維持する（design.md §2-4）。
    """
    from app.auth.dependencies import tenant_table_ref  # noqa: PLC0415 循環 import 回避

    attachments_t = tenant_table_ref(db, tenant_id, "lead_attachments")
    row_q = await db.execute(
        text(
            f"SELECT file_path, content_type, original_filename"
            f" FROM {attachments_t}"
            f" WHERE id = :id AND lead_id = :lead_id AND tenant_id = :tenant_id"
        ),
        {"id": attachment_id, "lead_id": lead_id, "tenant_id": tenant_id},
    )
    row = row_q.first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="attachment_not_found",
        )

    root = os.environ.get("ATTACHMENT_ROOT", "/data/attachments")
    abs_path = Path(root) / str(row[0])
    if not abs_path.is_file():
        logger.warning(
            "[attachment-serve] 実体が不在 tenant=%s lead=%s id=%s path=%s",
            tenant_id, lead_id, attachment_id, row[0],
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="attachment_file_missing",
        )

    return FileResponse(
        path=str(abs_path),
        media_type=row[1] or "application/octet-stream",
        filename=row[2] or abs_path.name,
        headers={"Cache-Control": "private, max-age=3600"},
    )
