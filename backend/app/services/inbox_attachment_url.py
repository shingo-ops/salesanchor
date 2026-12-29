"""受信箱の添付画像を配る、署名付き・期限付きの住所（attachment-delivery 便。design.md §2-1, §7）。

DB には保存しない。正本は `lead_attachments` の行のままで、住所はリクエストのたびに
ここで計算する（SSOT を崩さない）。

鍵は新しい秘密を増やさず、既存の `AUTH_JWT_SECRET` から用途別に導出する
（design.md §7 判断2。用途ごとに鍵を分け、JWT の鍵をそのまま使い回さない）。
検証は `AUTH_JWT_SECRET_PREVIOUS` 由来の鍵でも受ける。鍵を入れ替えた瞬間に、
開きっぱなしの画面の写真が割れないようにするため（既存の JWT の kid 切替と同じ考え方）。

環境変数は呼び出し時に毎回読む（self_tokens.py と同じ流儀。テストの setenv を効かせるため）。
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time

# 鍵導出のラベル（design.md §7 判断2）。JWT 署名鍵をそのまま使い回さないための分離。
_DERIVE_LABEL = b"inbox-attachment-url-v1"

# 期限は1時間・1時間単位に丸める（design.md §2-1・§7 判断3）。
# 丸めないと毎回違う署名＝毎回違う URL になり、ブラウザのキャッシュが効かない。
EXPIRY_SECONDS = 3600

# フロントが直接 <img src> に渡せるよう、/api/v1 を含む絶対パスで返す
# （既存の attachment_url は client 側が API_BASE を足す前提だが、
#  <img src> はブラウザが直接取りに行くため client 側のひと手間を挟めない）。
_SIGNED_PATH_PREFIX = "/api/v1/attachments/signed"


def _secret() -> str:
    return os.getenv("AUTH_JWT_SECRET", "")


def _secret_previous() -> str:
    return os.getenv("AUTH_JWT_SECRET_PREVIOUS", "")


def _derive_key(secret: str) -> bytes:
    """用途ごとに鍵を分ける（design.md §7 判断2）。"""
    return hmac.new(secret.encode(), _DERIVE_LABEL, hashlib.sha256).digest()


def _sign(key: bytes, *, tenant_id: int, lead_id: int, attachment_id: int, expires: int) -> str:
    payload = f"{tenant_id}.{lead_id}.{attachment_id}.{expires}".encode()
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def _rounded_expiry(now: float | None = None) -> int:
    """現在時刻から、1時間単位に切り上げた期限（Epoch 秒）を返す（design.md §2-1）。"""
    now_i = int(now if now is not None else time.time())
    return ((now_i // EXPIRY_SECONDS) + 1) * EXPIRY_SECONDS


def build_signed_attachment_path(*, tenant_id: int, lead_id: int, attachment_id: int) -> str:
    """メッセージ一覧 API が返す、署名付き・期限付きの配信住所を返す。

    DB には保存しない。毎回呼び出し時に導出する。
    """
    expires = _rounded_expiry()
    sig = _sign(
        _derive_key(_secret()),
        tenant_id=tenant_id,
        lead_id=lead_id,
        attachment_id=attachment_id,
        expires=expires,
    )
    return (
        f"{_SIGNED_PATH_PREFIX}/{attachment_id}"
        f"?tenant_id={tenant_id}&lead_id={lead_id}&expires={expires}&sig={sig}"
    )


def verify_signed_attachment_request(
    *, tenant_id: int, lead_id: int, attachment_id: int, expires: int, sig: str
) -> bool:
    """配信時の検査。署名が合っていて、かつ期限内なら True。

    現在鍵（AUTH_JWT_SECRET）・直前鍵（AUTH_JWT_SECRET_PREVIOUS）のどちらから
    導出した鍵でも受ける（design.md §7 判断2）。
    """
    if int(time.time()) > expires:
        return False
    current, previous = _secret(), _secret_previous()
    # previous は未設定（鍵の入れ替え直後でない）時は "" になる。"" を鍵として
    # 受けてしまうと、誰でも空文字列から導出した鍵で署名を偽造できてしまうため、
    # 設定されているときだけ確認する（self_tokens.decode_access_token と同じ考え方）。
    candidates = [current] + ([previous] if previous else [])
    for secret in candidates:
        expected = _sign(
            _derive_key(secret),
            tenant_id=tenant_id,
            lead_id=lead_id,
            attachment_id=attachment_id,
            expires=expires,
        )
        if hmac.compare_digest(expected, sig):
            return True
    return False
