"""GET /api/v1/attachments/signed/{attachment_id} のユニット・結合テスト
（attachment-delivery 便・design.md §5）。

serve_lead_attachment（旧・認証付き経路）とファイル探索ロジックを共有するため、
ここでは署名の検査・テナント分離・ヘッダーだけを確かめる
（実体探索の404パターンは test_attachment_serve.py でカバー済み）。
"""
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.inbox_attachment_url import build_signed_attachment_path

TENANT_A = 999
TENANT_B = 998


async def _insert_attachment(
    db: AsyncSession,
    *,
    tenant_id: int,
    lead_id: int,
    message_id: str,
    file_path: str,
) -> int:
    result = await db.execute(
        text("""
            INSERT INTO lead_attachments
                (tenant_id, lead_id, message_id, platform,
                 file_path, file_size, content_type, original_filename)
            VALUES
                (:tenant_id, :lead_id, :message_id, 'discord',
                 :file_path, 1024, 'image/png', 'test.png')
            RETURNING id
        """),
        {
            "tenant_id": tenant_id,
            "lead_id": lead_id,
            "message_id": message_id,
            "file_path": file_path,
        },
    )
    row = result.first()
    await db.commit()
    return int(row[0])


@pytest.fixture(autouse=True)
def _secret(monkeypatch):
    monkeypatch.setenv("AUTH_JWT_SECRET", "a" * 32)
    monkeypatch.setenv("AUTH_JWT_SECRET_PREVIOUS", "")


@pytest.mark.asyncio
async def test_signed_success_returns_file(client, db_session, tmp_path, monkeypatch):
    """正しい署名・期限内なら Authorization なしで 200 が返り、
    private キャッシュが維持されること（design.md §2-4・§4）。"""
    monkeypatch.setenv("ATTACHMENT_ROOT", str(tmp_path))
    file_dir = tmp_path / "tenant_999" / "lead_20"
    file_dir.mkdir(parents=True)
    file_content = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
    (file_dir / "msg-ok.png").write_bytes(file_content)

    attachment_id = await _insert_attachment(
        db_session, tenant_id=TENANT_A, lead_id=20,
        message_id="msg-ok-signed", file_path="tenant_999/lead_20/msg-ok.png",
    )
    path = build_signed_attachment_path(tenant_id=TENANT_A, lead_id=20, attachment_id=attachment_id)

    resp = await client.get(f"/api/v1{path}", headers={})
    assert resp.status_code == 200
    assert resp.content == file_content
    assert resp.headers["cache-control"] == "private, max-age=3600"
    assert "public" not in resp.headers["cache-control"]


@pytest.mark.asyncio
async def test_signed_invalid_signature_returns_403(client, db_session):
    resp = await client.get(
        "/api/v1/attachments/signed/1?tenant_id=999&lead_id=20&expires=99999999999&sig=not-a-real-signature",
    )
    assert resp.status_code == 403
    assert resp.json()["detail"] == "invalid_signature"


@pytest.mark.asyncio
async def test_signed_expired_returns_403(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("ATTACHMENT_ROOT", str(tmp_path))
    attachment_id = await _insert_attachment(
        db_session, tenant_id=TENANT_A, lead_id=21,
        message_id="msg-expired", file_path="tenant_999/lead_21/msg-expired.png",
    )
    path = build_signed_attachment_path(tenant_id=TENANT_A, lead_id=21, attachment_id=attachment_id)
    # expires を過去に書き換える（署名もその値で作り直す＝正しい署名だが期限切れ）
    import re as _re

    from app.services.inbox_attachment_url import _derive_key, _secret, _sign  # noqa: PLC0415

    past_expires = 1
    forged_sig = _sign(
        _derive_key(_secret()), tenant_id=TENANT_A, lead_id=21,
        attachment_id=attachment_id, expires=past_expires,
    )
    expired_path = _re.sub(r"expires=\d+", f"expires={past_expires}", path)
    expired_path = _re.sub(r"sig=[0-9a-f]+", f"sig={forged_sig}", expired_path)

    resp = await client.get(f"/api/v1{expired_path}")
    assert resp.status_code == 403
    assert resp.json()["detail"] == "invalid_signature"


@pytest.mark.asyncio
async def test_signed_other_tenant_attachment_id_returns_404(client, db_session, tmp_path, monkeypatch):
    """TENANT_B の attachment_id に対して TENANT_A 向けに発行した住所は
    （署名自体は検査用に作れても）DB の WHERE tenant_id 一致検査で 404 になる
    （design.md §4「署名の中身と DB の行を突き合わせる」）。"""
    monkeypatch.setenv("ATTACHMENT_ROOT", str(tmp_path))
    other_attachment_id = await _insert_attachment(
        db_session, tenant_id=TENANT_B, lead_id=30,
        message_id="msg-other-tenant-signed", file_path="tenant_998/lead_30/msg.png",
    )
    # TENANT_A 向けの正しい署名を、TENANT_B の実在 attachment_id に対して作る
    path = build_signed_attachment_path(
        tenant_id=TENANT_A, lead_id=30, attachment_id=other_attachment_id,
    )
    resp = await client.get(f"/api/v1{path}")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "attachment_not_found"


@pytest.mark.asyncio
async def test_signed_missing_file_returns_404(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("ATTACHMENT_ROOT", str(tmp_path))
    attachment_id = await _insert_attachment(
        db_session, tenant_id=TENANT_A, lead_id=22,
        message_id="msg-no-file-signed", file_path="tenant_999/lead_22/missing.png",
    )
    path = build_signed_attachment_path(tenant_id=TENANT_A, lead_id=22, attachment_id=attachment_id)
    resp = await client.get(f"/api/v1{path}")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "attachment_file_missing"
