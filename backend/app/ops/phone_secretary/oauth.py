#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
phone-secretary-mcp: OAuth 2.1 の実装モジュール（ADR-1094: VPS 版）。

/root/phone-secretary-mcp/oauth.py からの移植。server.py からロジックを分離
するために作った。server.py は HTTP の配線（パスの振り分け・レスポンス送信）
だけを担当し、認可サーバー / 保護対象リソースとしての判断（合言葉の検証・
鍵の発行や検証・PKCE・凍結・記録・二段構えの承認待ち）はすべてここに置く。

対応範囲（渡された仕様どおり）:
  - RFC 9728 (Protected Resource Metadata) のデータ定義は server.py 側
    （公開URLを知っているのが server.py のため）。ここでは計算しない。
  - RFC 8414 (Authorization Server Metadata) も同様。
  - RFC 7591 (Dynamic Client Registration): register_client
  - 認可コードグラント + PKCE(S256のみ): create_auth_code /
    exchange_authorization_code
  - リフレッシュトークンのローテーション + 再利用検知:
    exchange_refresh_token
  - RFC 7009 (Revocation): revoke_token
  - 合言葉の検証（PBKDF2-HMAC-SHA256, 60万回以上, 定数時間比較）
  - 合言葉の総当たり対策（連続失敗で凍結・倍々）
  - 攻撃の痕跡を残す記録（auth.jsonl）。鍵・合言葉・ハッシュは書かない。
  - ADR-1094 の二段構え: 合言葉が合ってもすぐに code を出さず、承認待ち
    （pending/allowed/denied/expired）を作る。code は端末が「許可」した
    ときに初めて発行する（create_pending_approval / get_approval /
    decide_approval）。

鍵の保管方針: 利用の鍵・更新の鍵・認可コードは、どれも「持っていたら本人」
という単純な秘密値なので、ファイルが漏れても照合に使えないよう SHA-256
のハッシュだけを保存する（平文は一切保存しない）。

状態の置き場所: 環境変数 SECRETARY_DATA_DIR（既定 /data）配下の1か所に
集約する（容器が read_only: true のため、コード側のディレクトリには書けない）。
承認待ち（pending approval）はファイルに保存しない（有効期限が短い・
再起動後に消えても実害が無いため、プロセス内のメモリだけで持つ）。

標準ライブラリのみで動作する（pip 禁止）。
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

JST = timezone(timedelta(hours=9))

# ADR-1094: 状態の置き場所を1か所に集約する（既定 /data。容器の bind mount 先）。
DATA_DIR = Path(os.environ.get("SECRETARY_DATA_DIR", "/data"))

PASSPHRASE_FILE = Path(
    os.environ.get("SECRETARY_PASSPHRASE_FILE", str(DATA_DIR / "passphrase.hash"))
)
TOKENS_FILE = Path(
    os.environ.get("SECRETARY_TOKENS_FILE", str(DATA_DIR / "tokens.json"))
)
LOCKOUT_FILE = Path(
    os.environ.get("SECRETARY_LOCKOUT_FILE", str(DATA_DIR / "authz-lockout.json"))
)
AUTH_LOG_FILE = Path(
    os.environ.get("SECRETARY_AUTH_LOG", str(DATA_DIR / "auth.jsonl"))
)

# ---------------------------------------------------------------------------
# スコープ
# ---------------------------------------------------------------------------
#
# 2026-11-28 PO判断: 権限は細分化せず1区分に統合する。理由は、ChatGPTの
# カスタムコネクタが最初に接続したときの401のWWW-Authenticateのscopeを
# 覚えてしまい、再接続や「ツールを更新」では覚え直さないため（実機で確認
# 済み）。細分化したままだと、ユーザーに再登録（コネクタの削除→再作成）を
# 強いることになる。安全性の本体は個々のスコープの有無ではなく、
# call_back が ACTION_CALL を持たず発信画面を出すまでしかしないこと／
# 生の電話番号を返さないことなので、1区分化してもそこは変わらない。
#
# スコープ不足の仕組み（required_scope_for_tool・403+insufficient_scope）
# 自体は削除しない。将来区分を増やすときに、そのまま効く状態で残しておく。

SCOPES = ["calls:read"]

# スコープごとの短い日本語ラベル（将来区分が増えた際のフォールバック表示用）。
SCOPE_JA = {
    "calls:read": "不在着信の確認・かけ直しの準備・札付けに関する操作",
}

# スコープごとの、承認画面に出す「具体的に何ができるか」の説明（複数可）。
# calls:read は1つで3つの道具すべてを許可するので、3つとも書く。
SCOPE_CAPABILITIES_JA = {
    "calls:read": [
        "不在着信の一覧を見る",
        "かけ直しの準備をする（電話アプリの確認画面を開きます）",
        "相手に札（例: 広告）を付ける",
    ],
}

def required_scope_for_tool(name) -> str | None:
    """道具（name）に必要なスコープ。

    便A（ADR-1094 道具一覧カタログ化）: 道具の一覧の正本は端末側に移った
    ため、受付は道具名を並べた表を持たない。いまは SCOPES が1つしか無い
    ので、申告された道具が何であれ（名前を見ずに）その1つに対応させる。
    SCOPES が空（設定ミス）なら None を返す。

    name 引数は将来区分を増やして道具ごとに割り振りが分かれたときのために
    残している（いまは使わない）。
    """
    return SCOPES[0] if SCOPES else None

# ---------------------------------------------------------------------------
# 有効期限
# ---------------------------------------------------------------------------

ACCESS_TOKEN_TTL = 3600
REFRESH_TOKEN_TTL = 30 * 24 * 3600
AUTH_CODE_TTL = 600
CSRF_TTL = 600
# ADR-1094 二段構え: 承認待ち（合言葉は合ったが端末がまだ許可していない状態）
# の期限。試験から縮められるよう環境変数で可変にする。
APPROVAL_TTL = int(os.environ.get("SECRETARY_APPROVAL_TTL", "120"))

PBKDF2_ITERATIONS = 600_000
PBKDF2_ALGO_NAME = "pbkdf2_sha256"

LOCKOUT_THRESHOLD = 5
LOCKOUT_BASE_MINUTES = 15
LOCKOUT_MAX_MINUTES = 24 * 60

_tokens_lock = threading.Lock()
_lockout_lock = threading.Lock()
_log_lock = threading.Lock()
_approval_lock = threading.Lock()

# 承認待ち。ファイルに保存しない（プロセス内メモリのみ）。
_approvals: dict = {}


def iso_jst() -> str:
    return datetime.now(JST).isoformat()


def _sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _b64url_nopad(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


# ---------------------------------------------------------------------------
# tokens.json の読み書き（クライアント登録・認可コード・利用/更新の鍵）
# ---------------------------------------------------------------------------


def _default_tokens() -> dict:
    return {
        "clients": {},
        "auth_codes": {},
        "access_tokens": {},
        "refresh_tokens": {},
        "csrf_tokens": {},
    }


def _prune_expired(data: dict) -> None:
    now = time.time()
    data["auth_codes"] = {
        k: v for k, v in data.get("auth_codes", {}).items()
        if v.get("expires_at", 0) > now - 3600
    }
    data["access_tokens"] = {
        k: v for k, v in data.get("access_tokens", {}).items()
        if v.get("expires_at", 0) > now
    }
    data["refresh_tokens"] = {
        k: v for k, v in data.get("refresh_tokens", {}).items()
        if v.get("expires_at", 0) > now
    }
    data["csrf_tokens"] = {
        k: v for k, v in data.get("csrf_tokens", {}).items() if v > now
    }


def _load_tokens_raw() -> dict:
    """期限切れでも間引かない生の読み込み。期限切れを『不明な鍵』と区別する
    ために validate_access_token はこちらを使う（_load_tokens で間引くと、
    期限切れの鍵が消えてしまい『不明』と『期限切れ』を区別できなくなる）。"""
    try:
        with open(TOKENS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = _default_tokens()
    if not isinstance(data, dict):
        data = _default_tokens()
    for key in ("clients", "auth_codes", "access_tokens", "refresh_tokens", "csrf_tokens"):
        data.setdefault(key, {})
    return data


def _load_tokens() -> dict:
    data = _load_tokens_raw()
    _prune_expired(data)
    return data


def _save_tokens(data: dict) -> None:
    TOKENS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = str(TOKENS_FILE) + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    os.replace(tmp_path, TOKENS_FILE)


# ---------------------------------------------------------------------------
# 記録（auth.jsonl）
# ---------------------------------------------------------------------------


def log_auth_event(event, client_id=None, scope=None, ua=None, remote=None, reason=None):
    """auth.jsonl に1行追記する。鍵・合言葉・ハッシュは絶対に書かない。"""
    record = {
        "ts": iso_jst(),
        "event": event,
        "client_id": client_id,
        "scope": scope,
        "ua": ua,
        "remote": remote,
        "reason": reason,
    }
    line = json.dumps(record, ensure_ascii=False)
    with _log_lock:
        try:
            AUTH_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(AUTH_LOG_FILE, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass


# ---------------------------------------------------------------------------
# 合言葉（本人確認。ここだけが防壁）
# ---------------------------------------------------------------------------


def _compute_pbkdf2(passphrase: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, iterations)


def _parse_passphrase_line(line: str):
    parts = line.strip().split("$")
    if len(parts) != 4:
        return None
    algo, iterations_s, salt_hex, hash_hex = parts
    try:
        iterations = int(iterations_s)
    except ValueError:
        return None
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except ValueError:
        return None
    return algo, iterations, salt, expected


def set_passphrase(passphrase: str) -> None:
    """合言葉のハッシュを PASSPHRASE_FILE に保存する。平文は保存しない。"""
    salt = secrets.token_bytes(16)
    digest = _compute_pbkdf2(passphrase, salt, PBKDF2_ITERATIONS)
    line = f"{PBKDF2_ALGO_NAME}${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}\n"
    PASSPHRASE_FILE.parent.mkdir(parents=True, exist_ok=True)
    PASSPHRASE_FILE.write_text(line, encoding="utf-8")
    try:
        os.chmod(PASSPHRASE_FILE, 0o600)
    except OSError:
        pass


def has_passphrase() -> bool:
    return PASSPHRASE_FILE.exists()


def verify_passphrase(passphrase: str) -> bool:
    """定数時間比較で合言葉を検証する。ファイルが無い/壊れていれば常に False。"""
    try:
        line = PASSPHRASE_FILE.read_text(encoding="utf-8")
    except OSError:
        return False
    parsed = _parse_passphrase_line(line)
    if parsed is None:
        return False
    algo, iterations, salt, expected = parsed
    if algo != PBKDF2_ALGO_NAME:
        return False
    computed = _compute_pbkdf2(passphrase or "", salt, iterations)
    return hmac.compare_digest(computed, expected)


# ---------------------------------------------------------------------------
# 合言葉の総当たり対策（凍結。再起動後も維持するためファイルに保存）
# ---------------------------------------------------------------------------


def _load_lockout() -> dict:
    try:
        with open(LOCKOUT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("failures", 0)
    data.setdefault("locked_until", 0)
    return data


def _save_lockout(data: dict) -> None:
    LOCKOUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = str(LOCKOUT_FILE) + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    os.replace(tmp_path, LOCKOUT_FILE)


def lockout_status():
    """戻り値: (locked: bool, retry_after_seconds: int)"""
    with _lockout_lock:
        data = _load_lockout()
        now = time.time()
        locked_until = data.get("locked_until", 0)
        if locked_until > now:
            return True, int(locked_until - now) + 1
        return False, 0


def record_passphrase_failure() -> None:
    with _lockout_lock:
        data = _load_lockout()
        now = time.time()
        data["failures"] = int(data.get("failures", 0)) + 1
        failures = data["failures"]
        if failures >= LOCKOUT_THRESHOLD:
            exponent = failures - LOCKOUT_THRESHOLD
            minutes = LOCKOUT_BASE_MINUTES * (2 ** exponent)
            minutes = min(minutes, LOCKOUT_MAX_MINUTES)
            data["locked_until"] = now + minutes * 60
        _save_lockout(data)


def record_passphrase_success() -> None:
    with _lockout_lock:
        _save_lockout({"failures": 0, "locked_until": 0})


# ---------------------------------------------------------------------------
# CSRF トークン（承認画面）
# ---------------------------------------------------------------------------


def new_csrf_token() -> str:
    token = secrets.token_urlsafe(24)
    with _tokens_lock:
        data = _load_tokens()
        data["csrf_tokens"][token] = time.time() + CSRF_TTL
        _save_tokens(data)
    return token


def consume_csrf_token(token: str) -> bool:
    if not token:
        return False
    with _tokens_lock:
        data = _load_tokens()
        expires_at = data["csrf_tokens"].pop(token, None)
        _save_tokens(data)
    if expires_at is None:
        return False
    return expires_at > time.time()


# ---------------------------------------------------------------------------
# リダイレクトURIのスキーム制限
# ---------------------------------------------------------------------------


def is_allowed_redirect_scheme(uri: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(uri)
    except ValueError:
        return False
    if parsed.scheme == "https":
        return True
    if parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1"):
        return True
    return False


# ---------------------------------------------------------------------------
# 動的クライアント登録 (RFC 7591)
# ---------------------------------------------------------------------------


def register_client(redirect_uris, client_name=None) -> dict:
    client_id = secrets.token_urlsafe(16)
    record = {
        "client_id": client_id,
        "client_name": client_name or "",
        "redirect_uris": list(redirect_uris),
        "created_at": iso_jst(),
    }
    with _tokens_lock:
        data = _load_tokens()
        data["clients"][client_id] = record
        _save_tokens(data)
    return record


def get_client(client_id):
    if not client_id:
        return None
    with _tokens_lock:
        data = _load_tokens()
    return data["clients"].get(client_id)


# ---------------------------------------------------------------------------
# PKCE (S256 のみ)
# ---------------------------------------------------------------------------


def verify_pkce(code_verifier, code_challenge) -> bool:
    if not code_verifier or not code_challenge:
        return False
    try:
        digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    except (UnicodeEncodeError, AttributeError):
        return False
    computed = _b64url_nopad(digest)
    return hmac.compare_digest(computed, code_challenge)


# ---------------------------------------------------------------------------
# /oauth/authorize のパラメータ検証
# （GET・POST の両方から呼ぶ。POST でも隠しフィールドを信用せず必ず再検証する）
# ---------------------------------------------------------------------------


class AuthorizeError:
    def __init__(self, code, description, redirect_uri=None, state=None):
        self.code = code
        self.description = description
        self.redirect_uri = redirect_uri  # None なら安全にリダイレクトできない
        self.state = state


def parse_authorize_request(params: dict, canonical_resource: str):
    """戻り値: (client, normalized_params, error)

    client または normalized_params は、検証に失敗した時点までで分かって
    いる情報（エラー表示用）。error が None なら正常。
    """
    response_type = params.get("response_type")
    client_id = params.get("client_id")
    redirect_uri = params.get("redirect_uri")
    scope = params.get("scope") or " ".join(SCOPES)
    state = params.get("state")
    resource = params.get("resource")
    code_challenge = params.get("code_challenge")
    code_challenge_method = params.get("code_challenge_method")

    client = get_client(client_id) if client_id else None
    if not client_id or client is None:
        return None, None, AuthorizeError("invalid_client", "unknown client_id")

    if not redirect_uri or redirect_uri not in client.get("redirect_uris", []):
        return client, None, AuthorizeError(
            "invalid_request", "redirect_uri does not match registration"
        )

    if not is_allowed_redirect_scheme(redirect_uri):
        return client, None, AuthorizeError(
            "invalid_request", "redirect_uri scheme is not allowed"
        )

    # ここより先は redirect_uri を信用してよい（登録済み・スキーム許可済み）。
    if response_type != "code":
        return client, None, AuthorizeError(
            "unsupported_response_type", "response_type must be 'code'",
            redirect_uri=redirect_uri, state=state,
        )

    if resource != canonical_resource:
        return client, None, AuthorizeError(
            "invalid_target", "resource must equal the canonical resource URI",
            redirect_uri=redirect_uri, state=state,
        )

    if not code_challenge or code_challenge_method != "S256":
        return client, None, AuthorizeError(
            "invalid_request", "PKCE code_challenge with S256 is required",
            redirect_uri=redirect_uri, state=state,
        )

    requested_scopes = scope.split()
    if not requested_scopes or any(s not in SCOPES for s in requested_scopes):
        return client, None, AuthorizeError(
            "invalid_scope", "unknown scope requested",
            redirect_uri=redirect_uri, state=state,
        )

    normalized = {
        "response_type": response_type,
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": scope,
        "state": state or "",
        "resource": resource,
        "code_challenge": code_challenge,
        "code_challenge_method": code_challenge_method,
    }
    return client, normalized, None


# ---------------------------------------------------------------------------
# 認可コードの発行・交換
# ---------------------------------------------------------------------------


class OAuthError(Exception):
    def __init__(self, error, description=""):
        self.error = error
        self.description = description
        super().__init__(error)


def create_auth_code(client_id, redirect_uri, scope, resource, code_challenge) -> str:
    code = secrets.token_urlsafe(32)
    family_id = secrets.token_hex(16)
    record = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": scope,
        "resource": resource,
        "code_challenge": code_challenge,
        "expires_at": time.time() + AUTH_CODE_TTL,
        "used": False,
        "family_id": family_id,
    }
    code_hash = _sha256_hex(code)
    with _tokens_lock:
        data = _load_tokens()
        data["auth_codes"][code_hash] = record
        _save_tokens(data)
    return code


def _revoke_family(data: dict, family_id: str) -> None:
    for h in [h for h, v in data["access_tokens"].items() if v.get("family_id") == family_id]:
        del data["access_tokens"][h]
    for h in [h for h, v in data["refresh_tokens"].items() if v.get("family_id") == family_id]:
        del data["refresh_tokens"][h]


def _issue_token_pair(data: dict, client_id, scope, resource, family_id):
    now = time.time()
    access_token = secrets.token_urlsafe(32)
    refresh_token = secrets.token_urlsafe(32)
    data["access_tokens"][_sha256_hex(access_token)] = {
        "client_id": client_id,
        "scope": scope,
        "audience": resource,
        "expires_at": now + ACCESS_TOKEN_TTL,
        "family_id": family_id,
    }
    data["refresh_tokens"][_sha256_hex(refresh_token)] = {
        "client_id": client_id,
        "scope": scope,
        "audience": resource,
        "expires_at": now + REFRESH_TOKEN_TTL,
        "family_id": family_id,
        "revoked": False,
    }
    return access_token, refresh_token


def exchange_authorization_code(code, redirect_uri, client_id, code_verifier, resource):
    """戻り値: (access_token, refresh_token, scope)。失敗時は OAuthError。"""
    code_hash = _sha256_hex(code)
    with _tokens_lock:
        data = _load_tokens()
        record = data["auth_codes"].get(code_hash)
        if record is None:
            raise OAuthError("invalid_grant", "unknown authorization code")

        if record.get("used"):
            # 再利用攻撃: この認可で出した鍵も含めて全部失効させる。
            _revoke_family(data, record["family_id"])
            _save_tokens(data)
            log_auth_event(
                "token_reuse_detected",
                client_id=record.get("client_id"),
                scope=record.get("scope"),
                reason="auth_code_reuse",
            )
            raise OAuthError("invalid_grant", "authorization code already used")

        if time.time() > record["expires_at"]:
            raise OAuthError("invalid_grant", "authorization code expired")

        if record["client_id"] != client_id:
            raise OAuthError("invalid_grant", "client_id mismatch")

        if record["redirect_uri"] != redirect_uri:
            raise OAuthError("invalid_grant", "redirect_uri mismatch")

        if record["resource"] != resource:
            raise OAuthError("invalid_target", "resource mismatch")

        if not verify_pkce(code_verifier, record["code_challenge"]):
            raise OAuthError("invalid_grant", "code_verifier does not match")

        record["used"] = True
        access_token, refresh_token = _issue_token_pair(
            data, client_id, record["scope"], resource, record["family_id"]
        )
        _save_tokens(data)
        return access_token, refresh_token, record["scope"]


def exchange_refresh_token(refresh_token, client_id, resource):
    """戻り値: (access_token, refresh_token, scope)。失敗時は OAuthError。

    使うたびに新しい更新の鍵を発行し、古いものは『失効済みマーカー』として
    しばらく残す（即削除すると、古い鍵が再提示されたときに『不明な鍵』と
    『再利用』を区別できなくなるため）。
    """
    token_hash = _sha256_hex(refresh_token)
    with _tokens_lock:
        data = _load_tokens()
        record = data["refresh_tokens"].get(token_hash)
        if record is None:
            raise OAuthError("invalid_grant", "unknown refresh token")

        if record.get("revoked"):
            _revoke_family(data, record["family_id"])
            _save_tokens(data)
            log_auth_event(
                "token_reuse_detected",
                client_id=record.get("client_id"),
                scope=record.get("scope"),
                reason="refresh_token_reuse",
            )
            raise OAuthError("invalid_grant", "refresh token already rotated")

        if time.time() > record["expires_at"]:
            del data["refresh_tokens"][token_hash]
            _save_tokens(data)
            raise OAuthError("invalid_grant", "refresh token expired")

        if record["client_id"] != client_id:
            raise OAuthError("invalid_grant", "client_id mismatch")

        if record["audience"] != resource:
            raise OAuthError("invalid_target", "resource mismatch")

        record["revoked"] = True
        access_token, new_refresh_token = _issue_token_pair(
            data, client_id, record["scope"], resource, record["family_id"]
        )
        _save_tokens(data)
        return access_token, new_refresh_token, record["scope"]


# ---------------------------------------------------------------------------
# 失効 (RFC 7009)
# ---------------------------------------------------------------------------


def revoke_token(token: str) -> bool:
    """存在しても不明でも常に成功として扱う（戻り値は内部ログ用）。"""
    if not token:
        return False
    token_hash = _sha256_hex(token)
    found = False
    with _tokens_lock:
        data = _load_tokens()
        if token_hash in data["access_tokens"]:
            del data["access_tokens"][token_hash]
            found = True
        if token_hash in data["refresh_tokens"]:
            del data["refresh_tokens"][token_hash]
            found = True
        if found:
            _save_tokens(data)
    return found


def revoke_all() -> None:
    with _tokens_lock:
        data = _load_tokens()
        data["access_tokens"] = {}
        data["refresh_tokens"] = {}
        data["auth_codes"] = {}
        _save_tokens(data)
    log_auth_event("revoked", reason="revoke_all_cli")


# ---------------------------------------------------------------------------
# リソースサーバー側: 利用の鍵の検証
# ---------------------------------------------------------------------------


def validate_access_token(token: str, expected_audience: str):
    """戻り値: (ok: bool, scopes: list[str] | None, reason: str | None, client_id: str | None)

    client_id は便B（人の許可が要る道具の承認画面）が「誰の依頼か」を表示する
    ために足した。server.py が get_client(client_id) で client_name を引く。
    """
    if not token:
        return False, None, "not_found", None
    token_hash = _sha256_hex(token)
    with _tokens_lock:
        # 間引き前の生データを見る（期限切れを「不明な鍵」と区別するため）。
        data = _load_tokens_raw()
        record = data["access_tokens"].get(token_hash)
    if record is None:
        return False, None, "not_found", None
    if time.time() > record.get("expires_at", 0):
        return False, None, "expired", None
    if record.get("audience") != expected_audience:
        return False, None, "wrong_audience", None
    scopes = (record.get("scope") or "").split()
    return True, scopes, None, record.get("client_id")


# ---------------------------------------------------------------------------
# ADR-1094 二段構え: 承認待ち（pending approval）
#
# 合言葉が合った直後に create_pending_approval を呼ぶ（まだ code は出さない）。
# 端末が /device/approve で allow/deny を返すまで、get_approval は
# "pending" を返す。code が要る瞬間（allowed になった瞬間）にだけ
# build_redirect(record) を呼び、そこで初めて server.py が
# create_auth_code を呼んで redirect URL を組み立てる（PUBLIC_BASE を知って
# いるのは server.py のため、作り方はそちらから callback で渡してもらう）。
#
# ファイルに保存しない: 有効期限が2分と短く、再起動で消えても実害が無い
# （端末はもう一度合言葉を入力すればよいだけ）ため、プロセス内メモリのみ。
# 同時に1件まで（新しい承認要求が来たら古い pending は expired にする）。
# ---------------------------------------------------------------------------


def _prune_approvals(now: float) -> None:
    stale_cutoff = now - 3600
    for approval_id in [a for a, r in _approvals.items() if r["expires_at"] < stale_cutoff]:
        del _approvals[approval_id]


def create_pending_approval(client, normalized: dict) -> str:
    """合言葉が合った直後に呼ぶ。承認待ちを1件作り、その id を返す。

    既存の pending が残っていれば（同時に1件までのため）expired にする。
    """
    now = time.time()
    approval_id = secrets.token_urlsafe(16)
    record = {
        "id": approval_id,
        "client_id": normalized["client_id"],
        "client_name": (client or {}).get("client_name") or "",
        "redirect_uri": normalized["redirect_uri"],
        "scope": normalized["scope"],
        "resource": normalized["resource"],
        "code_challenge": normalized["code_challenge"],
        "oauth_state": normalized.get("state") or "",
        "created_at": iso_jst(),
        "expires_at": now + APPROVAL_TTL,
        "status": "pending",
        "redirect": None,
    }
    with _approval_lock:
        for existing in _approvals.values():
            if existing["status"] == "pending":
                existing["status"] = "expired"
                log_auth_event(
                    "approval_superseded",
                    client_id=existing["client_id"],
                    scope=existing["scope"],
                )
        _prune_approvals(now)
        _approvals[approval_id] = record
    log_auth_event("approval_created", client_id=record["client_id"], scope=record["scope"])
    return approval_id


def _maybe_expire(record: dict) -> bool:
    """期限切れを検知したら expired に遷移させる。遷移が起きたら True。"""
    if record["status"] == "pending" and time.time() > record["expires_at"]:
        record["status"] = "expired"
        log_auth_event("approval_expired", client_id=record["client_id"], scope=record["scope"])
        return True
    return False


def approval_expires_at(approval_id: str) -> float | None:
    """承認待ちの絶対期限（epoch 秒）を返す。無ければ None。

    期限の正本はここ（`_approvals[...]["expires_at"]`）だけ。端末へ渡す
    仕事票（server.py）はこの値から残り秒数を計算するために呼ぶ。
    """
    with _approval_lock:
        record = _approvals.get(approval_id)
        if record is None:
            return None
        return record["expires_at"]


def get_approval(approval_id: str, build_redirect):
    """承認待ちの現在の状態を返す（dict のコピー）。無ければ None。

    期限切れを検知したらその場で確定させ、まだ redirect が無ければ
    build_redirect(record) で作って保存する（expired への遷移はここでしか
    検知されないことがあるため: 端末がそもそも /device/approve を呼ばずに
    待ち画面だけがポーリングしているケース）。
    """
    with _approval_lock:
        record = _approvals.get(approval_id)
        if record is None:
            return None
        _maybe_expire(record)
        if record["status"] != "pending" and not record.get("redirect"):
            record["redirect"] = build_redirect(record)
        return dict(record)


def decide_approval(approval_id: str, decision: str, build_redirect):
    """端末の /device/approve の判断（allow/deny）を記録する。

    戻り値: (ok: bool, record: dict|None, error: str|None)
    error は None（成功）/ "not_found" / "expired" / "already_resolved" /
    "invalid_decision" のいずれか。
    """
    if decision not in ("allow", "deny"):
        return False, None, "invalid_decision"
    with _approval_lock:
        record = _approvals.get(approval_id)
        if record is None:
            return False, None, "not_found"
        if _maybe_expire(record) and not record.get("redirect"):
            record["redirect"] = build_redirect(record)
        if record["status"] == "expired":
            return False, dict(record), "expired"
        if record["status"] != "pending":
            return False, dict(record), "already_resolved"
        record["status"] = "allowed" if decision == "allow" else "denied"
        record["redirect"] = build_redirect(record)
        log_auth_event(
            f"approval_{record['status']}",
            client_id=record["client_id"],
            scope=record["scope"],
        )
        return True, dict(record), None


# ---------------------------------------------------------------------------
# 承認画面などの HTML
# ---------------------------------------------------------------------------


def _escape(text) -> str:
    text = "" if text is None else str(text)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def render_authorize_page(csrf_token, client, params, error=None) -> str:
    client_name = (client or {}).get("client_name") or "(名称未設定のクライアント)"
    scopes = (params.get("scope") or "").split()
    # 1つの区分で複数の具体的な操作を許可するので、SCOPE_CAPABILITIES_JA が
    # あればそれを列挙する（無いスコープ＝将来追加分はSCOPE_JAの短い説明に
    # フォールバック）。
    capability_items = []
    for s in scopes:
        caps = SCOPE_CAPABILITIES_JA.get(s)
        if caps:
            capability_items.extend(caps)
        else:
            capability_items.append(SCOPE_JA.get(s, s))
    scope_items = "".join(f"<li>{_escape(c)}</li>" for c in capability_items)
    error_html = f'<p style="color:#b00020">{_escape(error)}</p>' if error else ""

    hidden_fields = "".join(
        f'<input type="hidden" name="{_escape(k)}" value="{_escape(v)}">'
        for k, v in params.items()
    )

    return f"""<!doctype html>
<html lang="ja">
<head><meta charset="utf-8"><title>秘書アプリ連携の確認</title></head>
<body>
<h1>アクセスを許可しますか？</h1>
<p>要求元のクライアント: {_escape(client_name)}</p>
<p>リダイレクト先: {_escape(params.get("redirect_uri", ""))}</p>
<p>この許可で、次のことができるようになります:</p>
<ul>{scope_items}</ul>
<p>※ 発信そのものは行いません。電話アプリの確認画面を開くだけで、実際に
電話をかけるかどうかはご自身がその画面でボタンを押して決めます。</p>
<p>※ 合言葉が合っても、この場ではまだ許可が成立しません。続けて
スマホの秘書アプリに通知が届くので、そちらで「許可」を押してください。</p>
{error_html}
<form method="post" action="/oauth/authorize">
{hidden_fields}
<input type="hidden" name="csrf_token" value="{_escape(csrf_token)}">
<label>合言葉: <input type="password" name="passphrase" autocomplete="off"></label>
<button type="submit">許可する</button>
</form>
</body>
</html>"""


def render_waiting_page(approval_id: str, status_path: str, poll_interval_ms: int = 2000) -> str:
    """合言葉が合った直後に返す待ち画面。status_path を2秒おきにポーリングし、
    allowed/denied/expired になった時点で redirect 先へ移動する。
    """
    id_js = json.dumps(approval_id)
    status_path_js = json.dumps(status_path)
    return f"""<!doctype html>
<html lang="ja">
<head><meta charset="utf-8"><title>端末の確認待ち</title></head>
<body>
<h1>スマホで「許可」を押してください</h1>
<p>合言葉を確認しました。スマホの秘書アプリに通知が届きます。
そちらで「許可」を押すと、この画面は自動的に進みます。</p>
<p id="secretary-status">確認中…</p>
<script>
(function () {{
  var approvalId = {id_js};
  var statusPath = {status_path_js};
  var statusEl = document.getElementById("secretary-status");
  function poll() {{
    fetch(statusPath + "?id=" + encodeURIComponent(approvalId))
      .then(function (r) {{ return r.json(); }})
      .then(function (data) {{
        if (data.state === "pending") {{
          setTimeout(poll, {poll_interval_ms});
          return;
        }}
        if (data.state === "allowed" && data.redirect) {{
          statusEl.textContent = "許可されました。移動します…";
          window.location.href = data.redirect;
          return;
        }}
        if (data.redirect) {{
          statusEl.textContent = "拒否または期限切れです。移動します…";
          window.location.href = data.redirect;
          return;
        }}
        statusEl.textContent = "確認できませんでした。";
      }})
      .catch(function () {{ setTimeout(poll, {poll_interval_ms}); }});
  }}
  poll();
}})();
</script>
</body>
</html>"""


def render_plain_error(code, description) -> str:
    return f"""<!doctype html>
<html lang="ja">
<head><meta charset="utf-8"><title>エラー</title></head>
<body>
<h1>リクエストを処理できません</h1>
<p>{_escape(code)}: {_escape(description)}</p>
</body>
</html>"""


def render_locked_page(retry_after_seconds) -> str:
    minutes = max(1, (int(retry_after_seconds) + 59) // 60)
    return f"""<!doctype html>
<html lang="ja">
<head><meta charset="utf-8"><title>一時的に凍結中</title></head>
<body>
<h1>しばらくお待ちください</h1>
<p>合言葉の入力に続けて失敗したため、承認画面を一時的に凍結しています。
約{minutes}分後にもう一度お試しください。</p>
</body>
</html>"""


# ---------------------------------------------------------------------------
# CLI: python3 oauth.py set-passphrase / revoke-all
# ---------------------------------------------------------------------------


def _cli_set_passphrase_from_env() -> None:
    """対話せずに、環境変数 SECRETARY_PASSPHRASE から合言葉を設定する。

    配備（deploy.yml）が GitHub の秘密から渡すために使う。人が VPS に入って
    対話で打つ道を残さないための入口。平文は保存せず、ハッシュだけを置く
    （set_passphrase と同じ）。値は画面に出さない。
    """
    value = os.environ.get("SECRETARY_PASSPHRASE", "")
    if not value:
        print(
            "環境変数 SECRETARY_PASSPHRASE が空です（合言葉は設定しません）。",
            file=sys.stderr,
        )
        sys.exit(1)
    set_passphrase(value)
    print("合言葉を設定しました（値は出しません）")


def _cli_set_passphrase() -> None:
    import getpass

    p1 = getpass.getpass("合言葉を入力してください（画面には表示されません）: ")
    p2 = getpass.getpass("確認のため、もう一度入力してください: ")
    if p1 != p2:
        print("入力が一致しませんでした。やり直してください。", file=sys.stderr)
        sys.exit(1)
    if not p1:
        print("空の合言葉は設定できません。", file=sys.stderr)
        sys.exit(1)
    set_passphrase(p1)
    print(f"合言葉を設定しました: {PASSPHRASE_FILE}")


def _cli_revoke_all() -> None:
    revoke_all()
    print("すべての利用の鍵・更新の鍵・未使用の認可コードを失効させました。")


def main() -> None:
    if len(sys.argv) < 2:
        print(
            "使い方: python3 oauth.py [set-passphrase [--from-env]|revoke-all]",
            file=sys.stderr,
        )
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "set-passphrase":
        if len(sys.argv) > 2 and sys.argv[2] == "--from-env":
            _cli_set_passphrase_from_env()
        else:
            _cli_set_passphrase()
    elif cmd == "revoke-all":
        _cli_revoke_all()
    else:
        print(f"不明なコマンド: {cmd}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
