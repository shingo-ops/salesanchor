"""受信箱の添付画像を配る、署名付き・期限付きの住所（attachment-delivery 便。
design.md §2-1, §7, §8（独立審査の指摘を受けた追補）。

DB には保存しない。正本は `lead_attachments` の行のままで、住所はリクエストのたびに
ここで計算する（SSOT を崩さない）。

鍵は新しい秘密を増やさず、既存の `AUTH_JWT_SECRET` から用途別に導出する
（design.md §7 判断2。用途ごとに鍵を分け、JWT の鍵をそのまま使い回さない）。
検証は `AUTH_JWT_SECRET_PREVIOUS` 由来の鍵でも受ける。鍵を入れ替えた瞬間に、
開きっぱなしの画面の写真が割れないようにするため（既存の JWT の kid 切替と同じ考え方）。

**fail-closed（design.md §8 判断5）**: `AUTH_JWT_SECRET` が空のときは、検証候補に
入れない（＝その状態では何を渡しても検証に通らない）。発行側も明確な例外で落とす。
「黙って偽造可能」より「見えないと分かる」方を選ぶ。

環境変数は呼び出し時に毎回読む（self_tokens.py と同じ流儀。テストの setenv を効かせるため）。

ファイル実体を探して返す処理（DB・FastAPI に依存する部分）は
`app.services.attachment_file_serving` に分けてある。ここは署名のロジックだけに
留め、標準ライブラリのみに依存させる（fastapi/sqlalchemy 一式が無い手元環境でも
署名ロジック単体は import・実行できるようにするため）。
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import time

# 鍵導出のラベル（design.md §7 判断2）。JWT 署名鍵をそのまま使い回さないための分離。
_DERIVE_LABEL = b"inbox-attachment-url-v1"

# 期限は1時間単位に丸める（design.md §2-1・§7 判断3・§8 判断4）。
# 丸めないと毎回違う署名＝毎回違う URL になり、ブラウザのキャッシュが効かない。
EXPIRY_SECONDS = 3600

# 住所の寿命は「次の1時間境界 + もう1枠」（§8 判断4）。
# 旧実装（((now//3600)+1)*3600）だと発行直後が境界と一致した場合に寿命が最短1秒になり、
# Cache-Control: max-age=3600 より住所が先に死ぬ逆転が起き得た。+2 にすることで
# 寿命は最短1時間・最長2時間になり、Cache-Control の有効期間を必ず上回る。
_EXPIRY_ROUND_OFFSET = 2

# フロントが直接 <img src> に渡せるよう、/api/v1 を含む絶対パスで返す
# （既存の attachment_url は client 側が API_BASE を足す前提だが、
#  <img src> はブラウザが直接取りに行くため client 側のひと手間を挟めない）。
_SIGNED_PATH_PREFIX = "/api/v1/attachments/signed"

# sha256 の hexdigest は小文字16進64桁に固定される。hmac.compare_digest は
# 非ASCII文字列を渡すと TypeError を投げるため、比較の前に形を確認する
# （design.md §8 判断6）。
_SIG_RE = re.compile(r"^[0-9a-f]{64}$")


class SigningSecretMissing(RuntimeError):
    """AUTH_JWT_SECRET が空のまま署名付き住所を発行しようとしたときの例外（fail-closed）。"""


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
    """現在時刻から、1時間単位に丸めた期限（Epoch 秒）を返す（design.md §2-1・§8 判断4）。"""
    now_i = int(now if now is not None else time.time())
    return ((now_i // EXPIRY_SECONDS) + _EXPIRY_ROUND_OFFSET) * EXPIRY_SECONDS


def build_signed_attachment_path(*, tenant_id: int, lead_id: int, attachment_id: int) -> str:
    """メッセージ一覧 API が返す、署名付き・期限付きの配信住所を返す。

    DB には保存しない。毎回呼び出し時に導出する。
    鍵が無い（`AUTH_JWT_SECRET` 未設定）ときは `SigningSecretMissing` を投げて止める
    （design.md §8 判断5。空の鍵で署名した住所を出してしまうと、後で誰にも検証できない
    ＝事実上偽造可能な住所を配ることになるため、黙って続けない）。
    """
    secret = _secret()
    if not secret:
        raise SigningSecretMissing("AUTH_JWT_SECRET が未設定のため、署名付き添付住所を発行できません")
    expires = _rounded_expiry()
    sig = _sign(
        _derive_key(secret),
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
    導出した鍵でも受ける（design.md §7 判断2）。どちらも未設定（空文字列）のときは
    候補が無い扱いにして必ず False を返す（fail-closed・design.md §8 判断5。
    空文字列を鍵として受けてしまうと誰でも偽造署名を作れてしまうため）。
    """
    if not _SIG_RE.match(sig):
        # hex 64桁の形でなければ、以降の hmac.compare_digest に渡さず即座に拒否する
        # （design.md §8 判断6。非ASCII文字列を渡すと TypeError で 500 になり得るため）。
        return False
    if int(time.time()) > expires:
        return False
    current, previous = _secret(), _secret_previous()
    candidates = [s for s in (current, previous) if s]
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
