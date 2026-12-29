"""GET /api/v1/attachments/signed/{attachment_id} のユニット・結合テスト
（attachment-delivery 便・design.md §5・§8「独立審査の指摘を受けた追補」）。

`serve_lead_attachment`（旧・認証付き経路）とファイル探索ロジックを共有するため、
ここでは署名の検査・テナント分離・ヘッダーだけを確かめる
（実体探索の404パターンは test_attachment_serve.py でカバー済み）。

独立審査の指摘 B1（design.md §8 判断1）: 共通の `client` フィクスチャは
`get_current_user`/`get_current_tenant` を override するため、万一この口に認証
dependency が掛かっていても気づけない（override が常に通してしまう）。
そのため `unauthenticated_client` という、認証系を一切 override しない別の
クライアントを本ファイルに用意し、「Authorization ヘッダー無しで実際に 200 が
返る」ことをこちらで確かめる。
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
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


@pytest_asyncio.fixture
async def unauthenticated_client(db_session):
    """`get_current_user`/`get_current_tenant` を一切 override しない、生の app に
    対するクライアント（design.md §8 判断1の裏取り用）。`get_db` だけは SQLite の
    db_session に差し替える（実 DB には繋がない）。

    `app.dependency_overrides` はテスト間で共有されるモジュールレベルの状態のため、
    ここで足した分は必ず finally で剥がす（他ファイルの `client` フィクスチャの
    override と衝突させないため）。
    """
    from app.database import get_db
    from app.main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.mark.asyncio
async def test_signed_endpoint_requires_no_authorization_header(
    unauthenticated_client, db_session, tmp_path, monkeypatch
):
    """`<img src>` は Authorization ヘッダーを付けられないため、この口は
    Authorization ヘッダーが無くても 200 を返さなければならない
    （独立審査の指摘 B1。`leads.router` に乗せたままだと
    `dependencies=[Depends(get_current_tenant)]` が掛かり必ず 401 になっていた）。
    """
    monkeypatch.setenv("ATTACHMENT_ROOT", str(tmp_path))
    file_dir = tmp_path / "tenant_999" / "lead_23"
    file_dir.mkdir(parents=True)
    file_content = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
    (file_dir / "msg-noauth.png").write_bytes(file_content)

    attachment_id = await _insert_attachment(
        db_session, tenant_id=TENANT_A, lead_id=23,
        message_id="msg-noauth", file_path="tenant_999/lead_23/msg-noauth.png",
    )
    path = build_signed_attachment_path(tenant_id=TENANT_A, lead_id=23, attachment_id=attachment_id)

    # headers を明示的に空にし、Authorization を一切付けずに叩く。
    resp = await unauthenticated_client.get(path, headers={})
    assert resp.status_code == 200
    assert resp.content == file_content


@pytest.mark.asyncio
async def test_signed_success_returns_file(client, db_session, tmp_path, monkeypatch):
    """正しい署名・期限内なら 200 が返り、private キャッシュが維持されること
    （design.md §2-4・§4）。"""
    monkeypatch.setenv("ATTACHMENT_ROOT", str(tmp_path))
    file_dir = tmp_path / "tenant_999" / "lead_20"
    file_dir.mkdir(parents=True)
    file_content = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
    (file_dir / "msg-ok.png").write_bytes(file_content)

    attachment_id = await _insert_attachment(
        db_session, tenant_id=TENANT_A, lead_id=20,
        message_id="msg-ok-signed", file_path="tenant_999/lead_20/msg-ok.png",
    )
    # build_signed_attachment_path は /api/v1 を含む絶対パスを返す（二重 prefix 禁止。
    # 独立審査の指摘 B4）。
    path = build_signed_attachment_path(tenant_id=TENANT_A, lead_id=20, attachment_id=attachment_id)

    resp = await client.get(path, headers={})
    assert resp.status_code == 200
    assert resp.content == file_content
    assert resp.headers["cache-control"] == "private, max-age=3600"
    assert "public" not in resp.headers["cache-control"]


@pytest.mark.asyncio
async def test_signed_invalid_signature_returns_403(client, db_session):
    resp = await client.get(
        "/api/v1/attachments/signed/1?tenant_id=999&lead_id=20&expires=99999999999&sig=" + "0" * 64,
    )
    assert resp.status_code == 403
    assert resp.json()["detail"] == "invalid_signature"


@pytest.mark.asyncio
async def test_signed_non_hex_signature_returns_403_not_500(client, db_session):
    """sig が hex 64桁の形でない（非ASCII含む）場合でも 500 にならず 403 になること
    （独立審査の指摘 M2。hmac.compare_digest は非ASCII文字列で TypeError を投げる）。"""
    resp = await client.get(
        "/api/v1/attachments/signed/1?tenant_id=999&lead_id=20&expires=99999999999&sig=%E3%81%82",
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

    resp = await client.get(expired_path)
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
    resp = await client.get(path)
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
    resp = await client.get(path)
    assert resp.status_code == 404
    assert resp.json()["detail"] == "attachment_file_missing"
