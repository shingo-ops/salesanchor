"""署名付き添付住所の生成・検証ユニットテスト（attachment-delivery 便・design.md §5, §7）。

DB・ネットワークに触れない純粋なロジックの検査。
"""
from __future__ import annotations

import pytest

from app.services.inbox_attachment_url import (
    EXPIRY_SECONDS,
    SigningSecretMissing,
    build_signed_attachment_path,
    verify_signed_attachment_request,
)


@pytest.fixture(autouse=True)
def _secrets(monkeypatch):
    """design.md §7 判断2: 既存の AUTH_JWT_SECRET から導出する前提を再現する。"""
    monkeypatch.setenv("AUTH_JWT_SECRET", "a" * 32)
    monkeypatch.setenv("AUTH_JWT_SECRET_PREVIOUS", "")


def _parse(path: str) -> dict:
    """build_signed_attachment_path() が返す住所をテスト用にばらす。"""
    query = path.split("?", 1)[1]
    parts = dict(p.split("=", 1) for p in query.split("&"))
    return {
        "tenant_id": int(parts["tenant_id"]),
        "lead_id": int(parts["lead_id"]),
        "expires": int(parts["expires"]),
        "sig": parts["sig"],
    }


def test_build_signed_path_shape():
    """フロントが <img src> にそのまま渡せる絶対パス（/api/v1 を含む）を返す。"""
    path = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    assert path.startswith("/api/v1/attachments/signed/100?")
    parsed = _parse(path)
    assert parsed["tenant_id"] == 1
    assert parsed["lead_id"] == 10


def test_correct_signature_verifies():
    path = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    p = _parse(path)
    assert verify_signed_attachment_request(
        tenant_id=p["tenant_id"], lead_id=p["lead_id"], attachment_id=100,
        expires=p["expires"], sig=p["sig"],
    ) is True


def test_tampered_tenant_id_fails():
    """tenant_id を書き換えた署名は落ちる（design.md §4・§5）。"""
    path = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    p = _parse(path)
    assert verify_signed_attachment_request(
        tenant_id=999, lead_id=p["lead_id"], attachment_id=100,
        expires=p["expires"], sig=p["sig"],
    ) is False


def test_tampered_lead_id_fails():
    path = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    p = _parse(path)
    assert verify_signed_attachment_request(
        tenant_id=p["tenant_id"], lead_id=999, attachment_id=100,
        expires=p["expires"], sig=p["sig"],
    ) is False


def test_tampered_attachment_id_fails():
    path = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    p = _parse(path)
    assert verify_signed_attachment_request(
        tenant_id=p["tenant_id"], lead_id=p["lead_id"], attachment_id=999,
        expires=p["expires"], sig=p["sig"],
    ) is False


def test_tampered_expires_fails():
    path = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    p = _parse(path)
    assert verify_signed_attachment_request(
        tenant_id=p["tenant_id"], lead_id=p["lead_id"], attachment_id=100,
        expires=p["expires"] + EXPIRY_SECONDS, sig=p["sig"],
    ) is False


def test_expired_fails():
    """期限を過ぎた住所は配信されない（design.md §0 判定5）。"""
    path = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    p = _parse(path)
    assert verify_signed_attachment_request(
        tenant_id=p["tenant_id"], lead_id=p["lead_id"], attachment_id=100,
        expires=0, sig=p["sig"],
    ) is False


def test_previous_secret_still_verifies(monkeypatch):
    """鍵を入れ替えた直後でも、直前鍵由来の署名は通る（design.md §7 判断2）。"""
    monkeypatch.setenv("AUTH_JWT_SECRET", "a" * 32)
    path = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    p = _parse(path)

    # 鍵を入れ替える: 現在鍵は新しい値、直前鍵が元の値
    monkeypatch.setenv("AUTH_JWT_SECRET", "b" * 32)
    monkeypatch.setenv("AUTH_JWT_SECRET_PREVIOUS", "a" * 32)

    assert verify_signed_attachment_request(
        tenant_id=p["tenant_id"], lead_id=p["lead_id"], attachment_id=100,
        expires=p["expires"], sig=p["sig"],
    ) is True


def test_unset_previous_secret_is_not_a_backdoor(monkeypatch):
    """AUTH_JWT_SECRET_PREVIOUS が未設定（""）のとき、空文字列を鍵として
    偽造した署名を受け付けてはいけない（検証ロジックの穴ふさぎ）。"""
    monkeypatch.setenv("AUTH_JWT_SECRET", "a" * 32)
    monkeypatch.delenv("AUTH_JWT_SECRET_PREVIOUS", raising=False)

    import hashlib
    import hmac as hmac_mod

    forged_key = hmac_mod.new(b"", b"inbox-attachment-url-v1", hashlib.sha256).digest()
    expires = 99999999999
    forged_sig = hmac_mod.new(forged_key, b"1.10.100." + str(expires).encode(), hashlib.sha256).hexdigest()

    assert verify_signed_attachment_request(
        tenant_id=1, lead_id=10, attachment_id=100, expires=expires, sig=forged_sig,
    ) is False


def test_rounded_expiry_is_stable_within_the_hour(monkeypatch):
    """同じ1時間枠内なら毎回同じ住所になる（丸めないとキャッシュが効かない。design.md §2-1）。"""
    import time

    base = 10_000 * EXPIRY_SECONDS  # ちょうど境界
    monkeypatch.setattr(time, "time", lambda: base + 10)
    path1 = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    monkeypatch.setattr(time, "time", lambda: base + 3000)
    path2 = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    assert path1 == path2


def test_expiry_lifetime_is_between_one_and_two_hours(monkeypatch):
    """独立審査の指摘 H2（design.md §8 判断4）: 発行直後がちょうど1時間境界と重なると、
    旧実装（((now//3600)+1)*3600）では寿命が最短1秒になり、
    Cache-Control: max-age=3600 より先に住所が死ぬ逆転が起きていた。
    +2 に直したことで、寿命は必ず1時間以上・2時間以内になることを確かめる。"""
    import time

    boundary = 10_000 * EXPIRY_SECONDS
    monkeypatch.setattr(time, "time", lambda: float(boundary))  # 境界ぴったり
    path = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    p = _parse(path)
    lifetime = p["expires"] - boundary
    assert EXPIRY_SECONDS <= lifetime <= 2 * EXPIRY_SECONDS


def test_expiry_lifetime_worst_case_still_over_one_hour(monkeypatch):
    """独立審査2巡目の指摘 N3: 上のテスト（境界ぴったり＝ now が1時間の切れ目その
    もの）だけでは `_EXPIRY_ROUND_OFFSET` を 2→1 に戻す退行を検知できない。
    境界ぴったりの寿命は旧実装（offset=1）でも ((k+1)*3600) - k*3600 = 3600秒
    ＝ちょうど `EXPIRY_SECONDS` になり、`EXPIRY_SECONDS <= lifetime` を満たして
    しまうため（実測で確認済み。measurement.md に生の出力あり）。

    1時間の枠の中で寿命が最も短くなるのは「次の境界の1秒前」に発行したとき
    （= now // EXPIRY_SECONDS が据え置かれたまま、次の境界までの残りが最小になる）。
    このケースなら、旧実装（offset=1）は寿命1秒まで落ちて確実に赤くなる。"""
    import time

    boundary = 10_000 * EXPIRY_SECONDS
    worst_case_now = boundary + EXPIRY_SECONDS - 1  # 次の境界の1秒前
    monkeypatch.setattr(time, "time", lambda: float(worst_case_now))
    path = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    p = _parse(path)
    lifetime = p["expires"] - worst_case_now
    assert EXPIRY_SECONDS <= lifetime <= 2 * EXPIRY_SECONDS


def test_empty_current_secret_fails_closed_on_build(monkeypatch):
    """独立審査の指摘 M1（design.md §8 判断5）: AUTH_JWT_SECRET が空のまま
    発行しようとしたら、黙って空鍵で署名せず例外で止まる。"""
    monkeypatch.setenv("AUTH_JWT_SECRET", "")
    monkeypatch.setenv("AUTH_JWT_SECRET_PREVIOUS", "")
    with pytest.raises(SigningSecretMissing):
        build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)


def test_empty_current_secret_fails_closed_on_verify(monkeypatch):
    """現在鍵・直前鍵がどちらも空のときは、どんな sig を渡しても検証に通らない
    （design.md §8 判断5。空文字列を鍵として受けてしまうと誰でも偽造できるため）。"""
    monkeypatch.setenv("AUTH_JWT_SECRET", "a" * 32)
    path = build_signed_attachment_path(tenant_id=1, lead_id=10, attachment_id=100)
    p = _parse(path)

    monkeypatch.setenv("AUTH_JWT_SECRET", "")
    monkeypatch.setenv("AUTH_JWT_SECRET_PREVIOUS", "")
    assert verify_signed_attachment_request(
        tenant_id=p["tenant_id"], lead_id=p["lead_id"], attachment_id=100,
        expires=p["expires"], sig=p["sig"],
    ) is False


@pytest.mark.parametrize(
    "bad_sig",
    [
        "not-a-real-signature",  # 短すぎる・hex以外の文字を含む
        "あ" * 64,  # 非ASCII（hmac.compare_digest が TypeError を投げる形）
        "g" * 64,  # 長さは合うが hex 範囲外の文字
        "0" * 63,  # 1文字短い
    ],
)
def test_non_hex_signature_is_rejected_without_raising(bad_sig):
    """独立審査の指摘 M2（design.md §8 判断6）: hex 64桁の形でない sig は、
    hmac.compare_digest に渡す前に弾き、例外を投げずに False を返す。"""
    assert verify_signed_attachment_request(
        tenant_id=1, lead_id=10, attachment_id=100, expires=99999999999, sig=bad_sig,
    ) is False
