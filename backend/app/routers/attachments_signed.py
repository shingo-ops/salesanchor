"""受信箱の添付画像を、署名付き・期限付きの住所から無認証で配る（attachment-delivery 便。
design.md §2-2 判断1=2b・§7 判断1・§8 判断1）。

独立審査の指摘（B1）: `backend/app/main.py` は `leads.router` を
`dependencies=[Depends(get_current_tenant)]` 付きで include している。この依存は
router 内の**全ルート**に掛かるため、`leads.router` にこの口を置く限り
`<img src>`（Authorization を付けない）からは必ず 401 になり、本番では1枚も
画像が出ない状態だった。無認証の口は**別 router に切り出し、認証 dependencies
を付けずに include する**（前例: `app/main.py` の `registration_tokens.public_router`・
`public_staff_avatars.public_router`）。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import set_tenant_context
from app.database import get_db
from app.services.attachment_file_serving import load_and_serve_lead_attachment
from app.services.inbox_attachment_url import verify_signed_attachment_request

public_router = APIRouter()


@public_router.get("/attachments/signed/{attachment_id}")
async def serve_lead_attachment_signed(
    attachment_id: int,
    tenant_id: int = Query(...),
    lead_id: int = Query(...),
    expires: int = Query(...),
    sig: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """署名付き・期限付きの住所から添付ファイルを配る。

    `Authorization` ヘッダーは要らない（`<img src>` から直接読ませるため）。
    安全は HMAC-SHA256 の署名＋期限が担う。署名が合わない／期限切れ／
    他テナント・他リードの組み合わせはすべて 403。削除済み・実体が無い添付は
    従来の配信口と同じ 404（`load_and_serve_lead_attachment` を共有）。

    認証を経由しないため RLS 用のテナント文脈は `set_tenant_context`（正本・
    `app/auth/dependencies.py`）で設定する。生の `SET search_path` はここでは
    書かない（design.md §8 判断2。CI の grep チェックが生書きを検出する）。
    tenant_id は署名で検証済みの値のみを使う（URL 直書きの値をそのまま使うのではない）。
    """
    if not verify_signed_attachment_request(
        tenant_id=tenant_id,
        lead_id=lead_id,
        attachment_id=attachment_id,
        expires=expires,
        sig=sig,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="invalid_signature",
        )

    await set_tenant_context(db, tenant_id)

    return await load_and_serve_lead_attachment(
        db, tenant_id=tenant_id, lead_id=lead_id, attachment_id=attachment_id
    )
