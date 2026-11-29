#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
phone-secretary-mcp: ChatGPT から「不在着信の確認」「かけ直しの準備」「相手のラベル付け」
を呼べるようにする MCP サーバー（ADR-1094: 端末内 Termux から VPS の容器へ移植）。

移植元: /root/phone-secretary-mcp/server.py（/root/mcp-live-probe/server.py の作り
= MCP のやり取り・CORS・エラー処理・記録・ランダム経路・起動時の出力 をそのまま
踏襲し、端末アプリへの連携を追加したもの）。

便A（ADR-1094 道具一覧カタログ化）以降、道具の名乗り（name・title・
description・inputSchema・annotations・requires_human）の正本は端末側
（tools/phone-secretary-app の Tool 実装・ToolCatalog）に移した。受付は
ここに表を持たない。端末が POST /<PREFIX>/device/hello で申告した一覧を
「写し」として保存し（save_device_catalog）、tools/list はその写しから
返す（写しが無ければ空）。tools/call は写しに無い名前を端末に投げる前に
拒否する（_tool_call_rejection_reason）。実行本体（道具が実際にすること）
は依然 端末側にある。

便D追記（2026-11-30）: 実行の振り分け（handle_tool_call）も汎用にした
（tool_generic）。missed_calls・call_back・label_caller の3本だけ読み上げ
向けの整形コードを受付に残し、それ以外の名前（写しにあるもの）は端末の
答え（data.text があればそれ、無ければ中身をそのまま文字にしたもの）を
返す。道具を1本足すだけで受付を触らずに使えるのはこのため。

ADR-1094 の肝（移植元との違い）:
  VPS からは端末に届かない（端末に穴を開けないのが本設計の価値）。だから
  向きを逆にする。端末は受付へ取りに行く（外向き通信のみ）。道具の呼び出しは
  受付で「仕事票」にして行列（キュー）に積み、端末が /<PREFIX>/device/pull で
  取りに来て、/<PREFIX>/device/result で答えを返す。承認（OAuth authorize）
  も同じ行列を通して端末に出し、/<PREFIX>/device/approve で端末が「許可」を
  押すまで code を出さない（二段構え。詳しくは oauth.py）。

  端末の認証は ChatGPT 向け OAuth とは別系統。環境変数 SECRETARY_DEVICE_TOKEN
  の値を Authorization: Bearer <token> で照合する（hmac.compare_digest）。
  未設定なら端末向け経路は 503 を返し、道具は「端末の鍵が未設定」と答える。

このサーバー自体（ChatGPT との間）は mcp-live-probe と同じくランダムな
経路のみで保護する（/<PREFIX>/mcp・/<PREFIX>/device/*・/<PREFIX>/authorize/status）。

生の電話番号は一切記録・ログしない。アプリが返す masked 表記のみを使う。

状態の置き場所は環境変数 SECRETARY_DATA_DIR（既定 /data）配下の1か所に
集約する（容器は read_only: true のため、コードのあるディレクトリには書けない）。

標準ライブラリのみで動作（pip 不可）。app.* の他モジュールは import しない
（DB・redis に触らないことが検査対象）。
"""

import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

from app.ops.phone_secretary import oauth

# ---------------------------------------------------------------------------
# 定数・初期化
# ---------------------------------------------------------------------------

JST = timezone(timedelta(hours=9))

# ADR-1094: 状態の置き場所を1か所に集約する（既定 /data。容器の bind mount 先）。
DATA_DIR = Path(os.environ.get("SECRETARY_DATA_DIR", "/data"))
PATH_FILE = DATA_DIR / "path.txt"
# 疎通確認（smoke.sh）が本番の記録に試験の行を混ぜないよう、場所を差し替えられる。
# 「本当に ChatGPT が呼んだか」を判定する記録なので、試験の行が混ざると濁る。
CALLS_LOG = Path(os.environ.get("SECRETARY_CALLS_LOG", str(DATA_DIR / "calls.jsonl")))
ACCESS_LOG = Path(os.environ.get("SECRETARY_ACCESS_LOG", str(DATA_DIR / "access.jsonl")))
# 便A（ADR-1094 道具一覧カタログ化）: 端末が device/hello で申告した道具の一覧の
# 写し。書き換えられる場所は端末だけ（受付はここを読むだけ）なので、正本は
# 端末の実装のまま1つで、ここは派生物。
DEVICE_CATALOG_FILE = Path(
    os.environ.get("SECRETARY_DEVICE_CATALOG_FILE", str(DATA_DIR / "device-tools.json"))
)

HOST = os.environ.get("SECRETARY_HOST", "127.0.0.1")
PORT = int(os.environ.get("SECRETARY_PORT", "8766"))

# 端末が取りに来る・結果を返す・承認するまでの待ち時間（試験から縮められるよう
# 環境変数で可変にする）。
PULL_WAIT = float(os.environ.get("SECRETARY_PULL_WAIT", "25"))
TOOL_WAIT = float(os.environ.get("SECRETARY_TOOL_WAIT", "30"))
# これより古い（または一度も無い) last_pull_at なら「端末が取りに来ていない」
# とみなし、道具は待たずに即エラーを返す。
DEVICE_STALE_SECONDS = float(os.environ.get("SECRETARY_DEVICE_STALE", "60"))

# 便B（ADR-1094 危ない操作だけ人が端末で許可を押すまで実行しない）: 人が通知に
# 気づいて押すための待ち時間。SECRETARY_TOOL_WAIT（既定30秒）とは別の設定にする
# （人には短すぎる）。PO の決まり「ハードコード禁止」に従い、既定値はコードに
# 埋め込まない（os.environ.get の第二引数を使わない）。requires_human な道具を
# 実際に呼ぶまでは使われないため、未設定でも既存3本の道具（すべて false）は
# 今まで通り動く。値は _human_wait_seconds() で都度読む（起動時に固定しない＝
# 試験・運用で変えたら次の呼び出しから効く）。
SECRETARY_HUMAN_WAIT_ENV = "SECRETARY_HUMAN_WAIT"

MAX_BODY_BYTES = 1024 * 1024  # 1 MiB

PROTOCOL_VERSION_DEFAULT = "2025-06-18"

# ---------------------------------------------------------------------------
# 端末向けエラーメッセージ（原因別。利用者が次に何をすべきか分かる形）
# ---------------------------------------------------------------------------

ERROR_DEVICE_TOKEN_UNSET = (
    "端末の鍵が未設定です。管理者に SECRETARY_DEVICE_TOKEN の設定を依頼してください。"
)
ERROR_DEVICE_NOT_PULLING = (
    "端末が取りに来ていません。端末で「SA Phone Secretary」を開いてください。"
)
ERROR_DEVICE_TIMEOUT = "端末が時間内に答えませんでした。しばらくしてからもう一度試してください。"
ERROR_INTERNAL = "内部エラーが発生しました。しばらくしてからもう一度お試しください。"
# 便B: requires_human な道具が時間内に押されなかったときの正直な答え（黙って
# 実行しない・成功と答えない）。F7 の基準文。
ERROR_HUMAN_NOT_APPROVED = "人が許可しませんでした（時間切れ）。"
# 便B: SECRETARY_HUMAN_WAIT が未設定・不正な値のときの答え。既定値で埋めない
# （PO の決まり「ハードコード禁止」）。
ERROR_HUMAN_WAIT_UNSET = (
    f"人の許可を待つ時間（{SECRETARY_HUMAN_WAIT_ENV}）が未設定です。管理者に設定を依頼してください。"
)
ERROR_ID_REQUIRED = (
    "id を指定してください。missed_calls の結果にある [id: ...] を渡して"
    "ください。"
)
ERROR_LABEL_INVALID = (
    "label は important（重要） / noise（雑音） / clear（ラベル解除） の"
    "いずれかで指定してください。"
)
# 便A: 写し（DEVICE_CATALOG_FILE）に名前が無い道具を呼ばれたときの拒否理由。
# D15。端末には絶対に投げない（call_device_tool を呼ぶ前に弾く）。
ERROR_UNKNOWN_TOOL = (
    "その道具は端末が申告していません。端末のアプリを確認するか、"
    "最新の一覧を取得し直してください。"
)
LABEL_JA = {"important": "重要", "noise": "雑音", "clear": "ラベル解除"}

# アプリ側 NumberKind.java の種別値 -> 読み上げ用の日本語名。
KIND_JA = {
    "tollfree": "フリーダイヤル",
    "navidial": "ナビダイヤル",
    "ip": "IP電話",
    "mobile": "携帯",
    "landline": "固定電話",
    "unknown": "不明",
}

AD_LIKELY_NOTE = (
    "（フリーダイヤルやナビダイヤルは会社の発信専用番号で、お客様からの連絡では"
    "まず使われません）"
)

# ---------------------------------------------------------------------------
# 道具の一覧（カタログ）
#
# 便A（ADR-1094 道具一覧カタログ化）: 道具の名乗り（name・title・description・
# inputSchema・annotations・requires_human）の正本は端末側に移した
# （tools/phone-secretary-app の Tool 実装・ToolCatalog）。受付はここに表を
# 持たない。端末が POST /<prefix>/device/hello で申告した一覧を、受け取った
# ときにそのまま「読み取り専用の写し」として保存し（save_device_catalog）、
# tools/list はその写しから返す（device_catalog_tools）。申告が一度も無い
# ときは空を返す（嘘の一覧を作らない）。
# ---------------------------------------------------------------------------

# MCP の instructions。先頭512字が重視されるという公式記述に合わせ、
# 何のサーバーで何ができるかを最初に短く書く。
SERVER_INSTRUCTIONS = (
    "This server lets the assistant check missed phone calls and prepare a "
    "callback on the user's Android phone. missed_calls (no parameters) "
    "returns a Japanese summary of missed calls from the last 7 days, each "
    "caller tagged with an id. call_back(id) opens the phone app's dialer for "
    "that caller but does NOT place the call. label_caller(id, label) marks a "
    "caller as important, noise, or clear. Raw phone numbers are never "
    "exposed; always use the id returned by missed_calls."
)

_log_lock = threading.Lock()


_PREFIX_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


def _prefix_from_env() -> str | None:
    """環境変数 SECRETARY_PREFIX から経路名を受け取る（ADR-1094）。

    経路名は「秘密の通り道」なので、容器の中で自動生成すると**その値を知るために
    VPS に入る必要が生じる**（端末の接続設定に同じ値が必要）。配備が GitHub の秘密から
    渡せるようにして、人が VPS に入らずに済ませる。

    形が不正なときは使わない（経路が壊れて全部 404 になるのを防ぐ）。
    未設定・不正なら従来どおり置き場のファイル（または新規生成）を使う。
    """
    value = (os.environ.get("SECRETARY_PREFIX", "") or "").strip()
    if not value:
        return None
    if not _PREFIX_RE.match(value):
        sys.stderr.write(
            "SECRETARY_PREFIX の形が不正です（英数字と - _ のみ・16〜64文字）。"
            "この値は使わず、置き場の経路名を使います。\n"
        )
        return None
    return value


def _load_or_create_prefix() -> str:
    from_env = _prefix_from_env()
    if from_env:
        # 置き場にも書いておく（容器を作り直しても同じ経路名で復帰できるように。
        # 書けなくても環境変数が正本なので止めない）。
        try:
            PATH_FILE.parent.mkdir(parents=True, exist_ok=True)
            if not PATH_FILE.exists() or PATH_FILE.read_text(encoding="utf-8").strip() != from_env:
                PATH_FILE.write_text(from_env, encoding="utf-8")
                os.chmod(PATH_FILE, 0o600)
        except OSError:
            pass
        return from_env
    if PATH_FILE.exists():
        try:
            value = PATH_FILE.read_text(encoding="utf-8").strip()
            if value:
                return value
        except OSError:
            pass
    value = secrets.token_urlsafe(16)
    try:
        PATH_FILE.parent.mkdir(parents=True, exist_ok=True)
        PATH_FILE.write_text(value, encoding="utf-8")
    except OSError as exc:
        # ADR-1094: 置き場は容器の bind mount 先。所有者が容器の実行利用者
        # （appuser）でないと1文字も書けず、ここで落ち続けることになる。
        # 原因が分かる形で止める（deploy.yml の起動ステップが所有者を直す）。
        sys.stderr.write(
            f"置き場（{DATA_DIR}）に書けません: {exc}\n"
            "容器の実行利用者（appuser）が所有しているか確かめてください。\n"
        )
        sys.exit(1)
    try:
        os.chmod(PATH_FILE, 0o600)
    except OSError:
        pass
    return value


PREFIX = _load_or_create_prefix()
MCP_PATH = f"/{PREFIX}/mcp"
DEVICE_PULL_PATH = f"/{PREFIX}/device/pull"
DEVICE_RESULT_PATH = f"/{PREFIX}/device/result"
DEVICE_APPROVE_PATH = f"/{PREFIX}/device/approve"
# 便A（ADR-1094 道具一覧カタログ化）: 端末が道具の一覧を申告する経路。
DEVICE_HELLO_PATH = f"/{PREFIX}/device/hello"
AUTHORIZE_STATUS_PATH = f"/{PREFIX}/authorize/status"

# ---------------------------------------------------------------------------
# OAuth 2.1: 公開URL（nginx の向こう側の住所）
#
# サーバー自身は自分が公開されているURLを知れないので、環境変数で受け取る。
# 未設定のまま起動すると、間違った住所でメタデータを配ってしまい認証全体が
# 壊れるため、起動時エラーで止める。
# ---------------------------------------------------------------------------

PUBLIC_BASE = os.environ.get("SECRETARY_PUBLIC_BASE", "").rstrip("/")
if not PUBLIC_BASE:
    print(
        "エラー: 環境変数 SECRETARY_PUBLIC_BASE が設定されていません"
        "（例: https://secretary.salesanchor.jp）。公開URLが分からないと"
        "OAuthのメタデータを正しく配れないため、起動を中止します。",
        file=sys.stderr,
    )
    sys.exit(1)

# 正規の資源識別子（canonical resource URI）。末尾スラッシュなしで統一する。
CANONICAL_RESOURCE = f"{PUBLIC_BASE}{MCP_PATH}"

PROTECTED_RESOURCE_METADATA = {
    "resource": CANONICAL_RESOURCE,
    "authorization_servers": [PUBLIC_BASE],
    "scopes_supported": list(oauth.SCOPES),
    "bearer_methods_supported": ["header"],
}

AUTHORIZATION_SERVER_METADATA = {
    "issuer": PUBLIC_BASE,
    "authorization_endpoint": f"{PUBLIC_BASE}/oauth/authorize",
    "token_endpoint": f"{PUBLIC_BASE}/oauth/token",
    "registration_endpoint": f"{PUBLIC_BASE}/oauth/register",
    "revocation_endpoint": f"{PUBLIC_BASE}/oauth/revoke",
    "response_types_supported": ["code"],
    "grant_types_supported": ["authorization_code", "refresh_token"],
    "code_challenge_methods_supported": ["S256"],
    "token_endpoint_auth_methods_supported": ["none"],
    "scopes_supported": list(oauth.SCOPES),
    "authorization_response_iss_parameter_supported": True,
}

PROTECTED_RESOURCE_WELLKNOWN_PATH = "/.well-known/oauth-protected-resource"
PROTECTED_RESOURCE_WELLKNOWN_PATH_WITH_MCP = f"{PROTECTED_RESOURCE_WELLKNOWN_PATH}{MCP_PATH}"
AUTHORIZATION_SERVER_WELLKNOWN_PATH = "/.well-known/oauth-authorization-server"


# ---------------------------------------------------------------------------
# 時刻・ログ ユーティリティ
# ---------------------------------------------------------------------------


def now_jst() -> datetime:
    return datetime.now(JST)


def iso_jst() -> str:
    return now_jst().isoformat()


# 合言葉のような「4文字をハイフンでつないだ並び」を記録から隠すための型。
# URL 欄に合言葉を貼り付けてしまう事故が実際に起きたため（2026-11-28）、
# 道の記録にそのまま残さない。
_SECRETISH_IN_PATH = re.compile(r"[0-9a-z]{4}(?:-[0-9a-z]{4}){3,}", re.IGNORECASE)
_MASK_PATH_MAX = 120


def mask_path(path: str) -> str:
    if PREFIX and PREFIX in path:
        path = path.replace(PREFIX, "<PREFIX>")
    path = _SECRETISH_IN_PATH.sub("<秘密らしき文字列>", path)
    if len(path) > _MASK_PATH_MAX:
        path = f"{path[:_MASK_PATH_MAX]}<…{len(path) - _MASK_PATH_MAX}文字省略>"
    return path


def _append_jsonl(path: Path, record: dict) -> None:
    line = json.dumps(record, ensure_ascii=False)
    with _log_lock:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
        except OSError:
            # ログ書き込みの失敗でサーバーを落とさない
            pass


def record_call(method, tool, rpc_id, ua, remote, proto):
    _append_jsonl(
        CALLS_LOG,
        {
            "ts": iso_jst(),
            "method": method,
            "tool": tool,
            "rpc_id": rpc_id,
            "ua": ua,
            "remote": remote,
            "proto": proto,
        },
    )


def record_access(method, path, status, ua, remote, length):
    _append_jsonl(
        ACCESS_LOG,
        {
            "ts": iso_jst(),
            "method": method,
            "path": mask_path(path),
            "status": status,
            "ua": ua,
            "remote": remote,
            "len": length,
        },
    )


def print_access_line(http_method, masked_path, status, rpc_method=None, tool=None, ua=None):
    time_str = now_jst().strftime("%H:%M:%S")
    parts = [time_str, http_method, masked_path, str(status)]
    if rpc_method:
        parts.append(rpc_method)
    if tool:
        parts.append(tool)
    if ua is not None:
        parts.append(f"ua={ua}")
    print(" ".join(parts), flush=True)


# ---------------------------------------------------------------------------
# 便A（ADR-1094 道具一覧カタログ化）: 端末の申告の写し
#
# 端末が POST /device/hello で送ってきた一覧を、そのまま1ファイルに保存する
# （書き換えるのは端末だけ・受付はここを読むだけの派生物）。tools/list・
# tools/call はこの写しを見て答える。写しが無い（一度も申告が無い）ときは
# 空の一覧として扱う（嘘の一覧を作らない）。
# ---------------------------------------------------------------------------

_catalog_lock = threading.Lock()


def save_device_catalog(catalog_hash: str, tools: list) -> None:
    """端末の申告をそのまま写しに保存する（受け取った時刻・指紋も残す）。

    壊れた書き込み（プロセスが途中で落ちる等）で既存の写しを失わないよう、
    一時ファイルに書いてから置き換える（os.replace はアトミック）。
    """
    record = {
        "catalog_hash": catalog_hash,
        "tools": tools,
        "received_at": iso_jst(),
    }
    with _catalog_lock:
        try:
            DEVICE_CATALOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = DEVICE_CATALOG_FILE.with_name(DEVICE_CATALOG_FILE.name + ".tmp")
            tmp_path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_path, DEVICE_CATALOG_FILE)
        except OSError:
            # 書き込み失敗でサーバーを落とさない（次の hello でまた上書きされる）。
            pass


def load_device_catalog() -> dict | None:
    """写しをそのまま読む。無い・壊れている・形が崩れているときは None。"""
    try:
        raw = DEVICE_CATALOG_FILE.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        record = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(record, dict) or not isinstance(record.get("tools"), list):
        return None
    return record


def device_catalog_tools() -> list:
    """写しの道具の一覧（名乗りの配列）。写しが無ければ空リスト。"""
    record = load_device_catalog()
    if record is None:
        return []
    return record.get("tools") or []


# MCP の道具の形で決まっている項目だけ（modelcontextprotocol.io の Tool）。
# 端末の申告には受付の内部で使う印（requires_human など）も入るが、脳に見せる
# 一覧には出さない: ①標準に無い項目を足すと相手側の道具の検査で弾かれる恐れが
# ある（ChatGPT で形が原因の不受理が過去にあった）②requires_human は受付が承認を
# 要求するかどうかを決めるための印で、脳に知らせる必要がない。
# 「どの項目を線に出すか」は約束（プロトコル）の話なので受付の持ち分。名乗りの
# 中身の正本は端末のまま。
_MCP_TOOL_FIELDS = ("name", "title", "description", "inputSchema", "outputSchema", "annotations")


def _tool_for_protocol(tool: dict) -> dict:
    """申告から、脳に見せてよい項目だけを取り出す。"""
    return {k: tool[k] for k in _MCP_TOOL_FIELDS if k in tool}


def _device_catalog_tool_names() -> set:
    return {
        t.get("name")
        for t in device_catalog_tools()
        if isinstance(t, dict) and isinstance(t.get("name"), str)
    }


def _tool_requires_human(name) -> bool:
    """写し（device_catalog_tools）の requires_human を見る（便Bの二重の防壁の

    受付側）。強制そのものは端末（ToolCatalog/Tool.requiresHuman）が行うので、
    ここが false を返しても端末は印が立っていれば止まる。写しに名前が無ければ
    false（D15 の _tool_call_rejection_reason が既に拒否しているはずの状況）。
    """
    for t in device_catalog_tools():
        if isinstance(t, dict) and t.get("name") == name:
            return bool(t.get("requires_human"))
    return False


def _human_wait_seconds() -> float | None:
    """SECRETARY_HUMAN_WAIT を都度読む。未設定・不正な値・0以下なら None

    （既定値で埋めない。PO の決まり「ハードコード禁止」）。
    """
    raw = os.environ.get(SECRETARY_HUMAN_WAIT_ENV)
    if raw is None or not raw.strip():
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if value > 0 else None


def _tool_call_rejection_reason(name) -> str | None:
    """tools/call の名前チェック（D15）。拒否なら理由文、通すなら None。

    写しが完全に空（一度も申告が無い）ときはここでは拒否しない。D14（一度も
    申告が無いと tools/call が「端末が取りに来ていません」になる）は、
    call_device_tool 側の端末 stale 判定が既に担っている（起動直後・申告前は
    device_catalog_tools() が空になるのは一瞬で、ここで早期に拒否すると
    申告前に既存3本の道具が一律「知らない道具」になってしまう）。
    写しがあって name がその中に無いときだけ拒否する。
    """
    names = _device_catalog_tool_names()
    if names and name not in names:
        return ERROR_UNKNOWN_TOOL
    return None


# ---------------------------------------------------------------------------
# 端末との行列（キュー）
#
# 道具の呼び出し・承認待ちは、どちらも「仕事票」として _job_queue に積む。
# 端末は /device/pull で1件取りに来て、
#   - kind == "tool"     なら /device/result で答えを返す
#   - kind == "approval" なら /device/approve で allow/deny を返す
# のどちらかで応答する。キューは極小（同時に数件程度）なので list + lock で足りる。
# ---------------------------------------------------------------------------

_queue_cond = threading.Condition()
_job_queue: list = []

_results_lock = threading.Lock()
_pending_results: dict = {}  # job_id -> {"event": threading.Event(), "result": dict|None}

_pull_lock = threading.Lock()
_last_pull_at: dict = {"ts": None}


def _mark_pull() -> None:
    with _pull_lock:
        _last_pull_at["ts"] = time.time()


def _device_stale() -> bool:
    with _pull_lock:
        ts = _last_pull_at["ts"]
    if ts is None:
        return True
    return (time.time() - ts) > DEVICE_STALE_SECONDS


def _device_last_pull_iso():
    with _pull_lock:
        ts = _last_pull_at["ts"]
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, JST).isoformat()


def _queue_depth() -> int:
    with _queue_cond:
        return len(_job_queue)


def _enqueue_job(kind, name, arguments, expires_at=None) -> str:
    """expires_at（受付の絶対時刻・epoch秒）を渡すと、_prepare_job_for_device が

    端末に渡す直前に残り秒数へ変換する（便Bで kind=="tool" にも使う。便Aの
    承認と同じ作法＝端末に決め打ちを持たせない）。省略時（None）は従来通り。
    """
    job_id = secrets.token_urlsafe(12)
    job = {
        "id": job_id,
        "kind": kind,
        "name": name,
        "arguments": arguments,
        "created_at": iso_jst(),
    }
    if expires_at is not None:
        job["expires_at"] = expires_at
    with _queue_cond:
        _job_queue.append(job)
        _queue_cond.notify_all()
    return job_id


def _enqueue_approval_job(approval_id, client_name, scope, expires_at) -> None:
    job = {
        "id": approval_id,
        "kind": "approval",
        "name": "authorize",
        "arguments": {"client_name": client_name, "scope": scope},
        "created_at": iso_jst(),
        # 内部項目: 線に出さない（端末には _do_device_pull で残り秒数に
        # 変換してから渡す。受付の絶対時刻そのものは端末に見せない）。
        "expires_at": expires_at,
    }
    with _queue_cond:
        # 承認待ちは同時に1件まで: 古い承認の仕事票が残っていれば取り除く。
        _job_queue[:] = [j for j in _job_queue if j["kind"] != "approval"]
        _job_queue.append(job)
        _queue_cond.notify_all()


def _dequeue_job(job_id) -> bool:
    with _queue_cond:
        for i, j in enumerate(_job_queue):
            if j["id"] == job_id:
                del _job_queue[i]
                return True
    return False


def _wait_for_job(timeout):
    with _queue_cond:
        if not _job_queue:
            _queue_cond.wait(timeout)
        if _job_queue:
            return _job_queue.pop(0)
        return None


def _prepare_job_for_device(job):
    """端末に送る直前に仕事票を仕上げる。

    内部項目 expires_at（受付の絶対時刻・epoch 秒）を持つ仕事票だけ、残り秒数
    expires_in_seconds に変換して arguments に入れる。expires_at 自体は線に
    出さない（受付の時計を端末に見せない・時計のずれを比較する作りを設計から
    消す）。便A（kind=="approval"）・便B（kind=="tool" で requires_human）の
    どちらも expires_at を持つときだけ変換される同じ経路を通る（期限の一本化
    の作法を1か所にする）。expires_at を持たない仕事票はそのまま返す。
    """
    if job is None or "expires_at" not in job:
        return job
    device_job = dict(job)
    expires_at = device_job.pop("expires_at", None)
    arguments = dict(device_job.get("arguments") or {})
    if expires_at is not None:
        arguments["expires_in_seconds"] = max(0, int(round(expires_at - time.time())))
    device_job["arguments"] = arguments
    return device_job


def _deliver_result(job_id, payload) -> bool:
    with _results_lock:
        entry = _pending_results.get(job_id)
        if entry is None:
            return False
        entry["result"] = {
            "ok": bool(payload.get("ok")),
            "data": payload.get("data"),
            "error": payload.get("error"),
        }
    entry["event"].set()
    return True


def call_device_tool(name, arguments, client_name=None):
    """道具の仕事票を積んで、端末からの結果を待つ。

    戻り値: (data, error_message_or_None)。error が None なら成功で、
    data が端末の返した "data" フィールド。

    便B: 写し（requires_human）が立っている道具は、待ち時間を
    SECRETARY_TOOL_WAIT ではなく SECRETARY_HUMAN_WAIT にし、仕事票の
    arguments に「残り秒数（expires_in_seconds）」と「誰の依頼か
    （client_name）」を入れる（便Aの期限の一本化と同じ作法）。実行するか
    どうかの最後の判断は端末（ToolCatalog/Tool.requiresHuman）が行うので、
    ここでの requires_human 判定は二重の防壁の受付側に過ぎない（受付が印を
    落としても端末が止まる）。時間内に答えが来なければ、脳には正直に
    「人が許可しませんでした」と答える（黙って実行しない・成功と答えない）。
    """
    if not os.environ.get("SECRETARY_DEVICE_TOKEN", ""):
        return None, ERROR_DEVICE_TOKEN_UNSET
    if _device_stale():
        return None, ERROR_DEVICE_NOT_PULLING

    human_required = _tool_requires_human(name)
    job_arguments = dict(arguments or {})
    wait_seconds = TOOL_WAIT
    expires_at = None
    if human_required:
        human_wait = _human_wait_seconds()
        if human_wait is None:
            return None, ERROR_HUMAN_WAIT_UNSET
        wait_seconds = human_wait
        expires_at = time.time() + human_wait
        job_arguments["client_name"] = client_name or ""

    job_id = _enqueue_job("tool", name, job_arguments, expires_at=expires_at)
    event = threading.Event()
    with _results_lock:
        _pending_results[job_id] = {"event": event, "result": None}

    got = event.wait(wait_seconds)
    with _results_lock:
        entry = _pending_results.pop(job_id, None)

    if not got:
        _dequeue_job(job_id)
        return None, ERROR_HUMAN_NOT_APPROVED if human_required else ERROR_DEVICE_TIMEOUT

    result = entry["result"] if entry else None
    if not isinstance(result, dict):
        return None, ERROR_INTERNAL
    if not result.get("ok"):
        err = result.get("error")
        return None, err if isinstance(err, str) and err else ERROR_INTERNAL
    return result.get("data"), None


# ---------------------------------------------------------------------------
# 承認(二段構え)の redirect URL 組み立て
# PUBLIC_BASE を知っているのはこのモジュールなので、oauth.get_approval /
# oauth.decide_approval に渡す callback としてここで定義する。
# ---------------------------------------------------------------------------


def _oauth_redirect_url(redirect_uri, state, extra_params) -> str:
    params = dict(extra_params)
    params["iss"] = PUBLIC_BASE
    if state:
        params["state"] = state
    separator = "&" if "?" in redirect_uri else "?"
    return redirect_uri + separator + urlencode(params)


def _build_approval_redirect(record: dict) -> str:
    if record["status"] == "allowed":
        code = oauth.create_auth_code(
            record["client_id"],
            record["redirect_uri"],
            record["scope"],
            record["resource"],
            record["code_challenge"],
        )
        return _oauth_redirect_url(record["redirect_uri"], record["oauth_state"], {"code": code})
    # denied または expired
    return _oauth_redirect_url(
        record["redirect_uri"],
        record["oauth_state"],
        {"error": "access_denied", "error_description": "approval was denied or expired"},
    )


# ---------------------------------------------------------------------------
# 不在着信などの読み上げ文の組み立て（移植元のまま）
# ---------------------------------------------------------------------------


def _format_last_at(iso_str):
    if not iso_str:
        return "不明"
    try:
        dt = datetime.fromisoformat(iso_str)
    except ValueError:
        return str(iso_str)
    try:
        dt = dt.astimezone(JST)
    except ValueError:
        pass
    return dt.strftime("%m/%d %H:%M")


def _kind_ja(item: dict) -> str:
    return KIND_JA.get(str(item.get("kind") or ""), KIND_JA["unknown"])


def _month_day(date_str: str) -> str:
    """'2026-11-28' -> '11/28'（ゼロ埋めなし）。"""
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
    except (ValueError, TypeError):
        return str(date_str)
    return f"{dt.month}/{dt.day}"


def _by_day_map(by_day) -> dict:
    """by_day（[{"date": "...", "calls": N}, ...]）を {date: calls} に変換する。

    形が崩れている項目（date が文字列でない等）は無視する。アプリ側が古く
    by_day を返さない場合は空の dict になる（呼び出し側で0件扱いにする）。
    """
    result: dict = {}
    if not isinstance(by_day, list):
        return result
    for item in by_day:
        if not isinstance(item, dict):
            continue
        date_str = item.get("date")
        calls = item.get("calls")
        if isinstance(date_str, str) and isinstance(calls, int):
            result[date_str] = calls
    return result


def format_missed_calls_text(data: dict) -> str:
    known = data.get("known") or []
    check = data.get("check") or []
    ad_likely = data.get("ad_likely") or []
    noise = data.get("noise") or {}
    noise_calls = noise.get("calls", 0)
    noise_numbers = noise.get("numbers", 0)

    # total_calls: アプリ側が未対応（古いバージョン）で欠けている場合は、
    # 4区分の件数から合算して代用する（道具が返す文を短く要約されても件数が
    # 残るようにするための数値なので、ここで欠落させない）。
    total_calls = data.get("total_calls")
    if not isinstance(total_calls, int):
        total_calls = (
            sum(item.get("count", 0) for item in known)
            + sum(item.get("count", 0) for item in check)
            + sum(item.get("count", 0) for item in ad_likely)
            + noise_calls
        )

    by_day_raw = data.get("by_day")
    by_day_map = _by_day_map(by_day_raw)
    today_key = now_jst().strftime("%Y-%m-%d")
    yesterday_key = (now_jst() - timedelta(days=1)).strftime("%Y-%m-%d")
    today_calls = by_day_map.get(today_key, 0)
    yesterday_calls = by_day_map.get(yesterday_key, 0)
    earlier_calls = total_calls - today_calls - yesterday_calls
    if earlier_calls < 0:
        earlier_calls = 0

    lines = [
        f"直近7日の不在着信: 合計 {total_calls}件",
        (
            f"内訳 → 心当たりのある相手 {len(known)}件 / 要確認 {len(check)}件 / "
            f"広告・営業の可能性 {len(ad_likely)}件 / いつもの番号 {noise_calls}件"
        ),
        (
            f"日別 → 今日({_month_day(today_key)}) {today_calls}件 / "
            f"昨日({_month_day(yesterday_key)}) {yesterday_calls}件 / "
            f"それ以前 {earlier_calls}件"
        ),
        "",
    ]

    lines.append(f"■ 心当たりのある相手: {len(known)}件")
    for i, item in enumerate(known, 1):
        name = item.get("name") or "(名前不明)"
        count = item.get("count", 0)
        total_90d = item.get("total_90d")
        last_at = _format_last_at(item.get("last_at"))
        call_id = item.get("id", "")
        extra = ""
        if isinstance(total_90d, int) and total_90d > count:
            extra = f"（90日では{total_90d}回）"
        lines.append(
            f"  {i}. {name} / {count}回 / 最後は {last_at}{extra} [id: {call_id}]"
        )
    lines.append("")

    lines.append(f"■ 要確認（初めての番号・携帯や固定電話から）: {len(check)}件")
    for i, item in enumerate(check, 1):
        masked = item.get("masked", "不明")
        kind_ja = _kind_ja(item)
        last_at = _format_last_at(item.get("last_at"))
        call_id = item.get("id", "")
        lines.append(f"  {i}. {kind_ja} {masked} / {last_at} [id: {call_id}]")
    lines.append("")

    lines.append(f"■ 広告・営業の可能性が高い: {len(ad_likely)}件")
    for i, item in enumerate(ad_likely, 1):
        masked = item.get("masked", "不明")
        kind_ja = _kind_ja(item)
        last_at = _format_last_at(item.get("last_at"))
        call_id = item.get("id", "")
        lines.append(f"  {i}. {kind_ja} {masked} / {last_at} [id: {call_id}]")
    if ad_likely:
        lines.append(f"  {AD_LIKELY_NOTE}")
    lines.append("")

    lines.append(f"■ いつもの番号: {noise_calls}件（{noise_numbers}個の番号）")
    lines.append("")

    if by_day_map:
        # 区分を問わず、日付を聞かれても答えられるように明細を1行で載せる。
        day_parts = []
        for item in by_day_raw or []:
            if not isinstance(item, dict):
                continue
            date_str = item.get("date")
            calls = item.get("calls")
            if not isinstance(date_str, str) or not isinstance(calls, int):
                continue
            label = _month_day(date_str)
            if date_str == today_key:
                label += "(今日)"
            day_parts.append(f"{label} {calls}件")
        if day_parts:
            lines.append("■ 日別の合計（区分を問わず）")
            lines.append("  " + " / ".join(day_parts))
            lines.append("")

    lines.append("かけ直すときは call_back に上の [id] を渡してください。番号は扱いません。")
    lines.append(
        "【伝え方】利用者に伝えるときは、4区分すべての件数と、今日の件数を"
        "必ず含めてください。件数を省略したり、一部の区分だけを伝えたりしない"
        "でください。"
    )

    return "\n".join(lines)


def _tool_result(text, is_error=False):
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def tool_missed_calls(client_name=None):
    data, err = call_device_tool("missed_calls", {}, client_name=client_name)
    if err:
        return _tool_result(err, True)
    try:
        text = format_missed_calls_text(data)
    except Exception:
        return _tool_result(ERROR_INTERNAL, True)
    return _tool_result(text, False)


def tool_call_back(arguments, client_name=None):
    args = arguments or {}
    call_id = args.get("id")
    if not isinstance(call_id, str) or not call_id.strip():
        return _tool_result(ERROR_ID_REQUIRED, True)

    data, err = call_device_tool("call_back", {"id": call_id}, client_name=client_name)
    if err:
        return _tool_result(err, True)

    name = data.get("name") if isinstance(data, dict) else None
    masked = data.get("masked", "") if isinstance(data, dict) else ""
    if name:
        text = (
            f"{name}（{masked}）の電話アプリを番号入りで開きました。"
            "発信はしていません。ご自身で発信ボタンをタップしてください。"
        )
    else:
        text = (
            f"{masked} の電話アプリを番号入りで開きました。発信はしていません。"
            "ご自身で発信ボタンをタップしてください。"
        )
    return _tool_result(text, False)


def tool_label_caller(arguments, client_name=None):
    args = arguments or {}
    call_id = args.get("id")
    label = args.get("label")

    if not isinstance(call_id, str) or not call_id.strip():
        return _tool_result(ERROR_ID_REQUIRED, True)
    if label not in LABEL_JA:
        return _tool_result(ERROR_LABEL_INVALID, True)

    data, err = call_device_tool(
        "label_caller", {"id": call_id, "label": label}, client_name=client_name
    )
    if err:
        return _tool_result(err, True)

    text = f"ラベルを更新しました（{LABEL_JA.get(label, label)}）。"
    return _tool_result(text, False)


def handle_tool_call(name, arguments, client_name=None):
    """写しに名前がある（_tool_call_rejection_reason が通した）道具の実行。

    便Aでは3本（missed_calls/call_back/label_caller）だけ受付側に読み上げ
    向けの整形コードがあり、それ以外の名前は「受付側に実行の対応がまだ
    ありません」を返していた＝一覧の正本は端末に移ったのに、実行の振り分け
    表が受付に残っていた（便Aのやり残し）。

    追記（2026-11-30、PO指示「やれることを増やしても変わらず使える状態に」）:
    既存3本の整形はそのまま残し（いまの振る舞いを変えない）、それ以外の
    名前はすべて汎用の経路（tool_generic）へ渡す。道具を1本足すだけで
    受付を触らずに使えるようにするのが狙い（design.md「追記」参照）。

    client_name は便B用（呼び出しに使われた OAuth クライアントの名乗り）。
    requires_human な道具のときだけ call_device_tool が仕事票に入れて端末の
    承認画面「誰の依頼か」に渡す（写し（requires_human）を見るのは
    call_device_tool 自身なので、ここで道具名を見分ける必要はない）。
    """
    if name == "missed_calls":
        return tool_missed_calls(client_name=client_name)
    if name == "call_back":
        return tool_call_back(arguments, client_name=client_name)
    if name == "label_caller":
        return tool_label_caller(arguments, client_name=client_name)
    return tool_generic(name, arguments, client_name=client_name)


def tool_generic(name, arguments, client_name=None):
    """便D追記: 専用の整形コードを持たない道具向けの汎用実行。

    端末の答え（data の text）があればそれをそのまま答えにする。無ければ
    受け取った中身をそのまま文字にして答える（答えの作り方の正本を端末側に
    寄せる＝道具を1本足すとき、受付のこの関数は一切変えずに済む）。
    """
    data, err = call_device_tool(name, arguments or {}, client_name=client_name)
    if err:
        return _tool_result(err, True)
    if isinstance(data, dict):
        text = data.get("text")
        if isinstance(text, str) and text:
            return _tool_result(text, False)
    return _tool_result(json.dumps(data, ensure_ascii=False), False)


# ---------------------------------------------------------------------------
# HTTP ハンドラ
# ---------------------------------------------------------------------------


class Handler(BaseHTTPRequestHandler):
    server_version = "phone-secretary-mcp/0.2"

    # http.server の既定ログ（標準エラー）は抑止する
    def log_message(self, fmt, *args):
        pass

    # -- 共通送信ヘルパ ----------------------------------------------------

    def _send(self, status, body_bytes=b"", content_type=None, extra_headers=None):
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS, DELETE")
        self.send_header(
            "Access-Control-Allow-Headers",
            "content-type, authorization, mcp-session-id, mcp-protocol-version",
        )
        self.send_header("Access-Control-Expose-Headers", "mcp-session-id")
        if content_type:
            self.send_header("Content-Type", content_type)
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.end_headers()
        if body_bytes:
            try:
                self.wfile.write(body_bytes)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_json(self, status, obj, extra_headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(status, body, content_type="application/json", extra_headers=extra_headers)

    def _ua(self):
        return self.headers.get("User-Agent", "")

    def _remote(self):
        try:
            return self.client_address[0]
        except Exception:
            return ""

    def _req_path(self):
        return urlparse(self.path).path

    def _send_html(self, status, html_body, extra_headers=None):
        self._send(
            status,
            html_body.encode("utf-8"),
            content_type="text/html; charset=utf-8",
            extra_headers=extra_headers,
        )

    def _read_body(self):
        """Content-Length を見て本文を読む。大きすぎる場合は 413 を返して
        None を返す（呼び出し側はそのまま return すればよい）。"""
        try:
            content_length = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            content_length = 0

        if content_length > MAX_BODY_BYTES:
            path = self._req_path()
            self._send_json(413, {"error": "payload too large"})
            record_access(self.command, path, 413, self._ua(), self._remote(), content_length)
            print_access_line(self.command, mask_path(path), 413, ua=self._ua())
            return None

        return self.rfile.read(content_length) if content_length > 0 else b""

    def _bearer_token(self):
        """Authorization: Bearer <token> からトークンを取り出す。無ければ None。"""
        header = self.headers.get("Authorization", "")
        if not header:
            return None
        parts = header.split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return None
        token = parts[1].strip()
        return token or None

    def _device_auth_error(self):
        """端末向け経路の鍵を確認する。戻り値: (status, body)|(None, None)。

        SECRETARY_DEVICE_TOKEN が未設定なら 503（道具側のエラー文言と対で
        「端末の鍵が未設定」を伝える）。鍵が無い・違うなら 401。
        """
        expected = os.environ.get("SECRETARY_DEVICE_TOKEN", "")
        if not expected:
            return 503, {
                "error": "device_token_not_configured",
                "error_description": "SECRETARY_DEVICE_TOKEN is not set",
            }
        token = self._bearer_token()
        if token is None or not hmac.compare_digest(token, expected):
            return 401, {"error": "unauthorized"}
        return None, None

    # -- 例外に落ちないための共通ラッパ -------------------------------------

    def _guarded(self, fn):
        try:
            fn()
        except Exception:
            try:
                masked = mask_path(self._req_path())
                self._send_json(500, {"error": "internal error"})
                record_access(self.command, self._req_path(), 500, self._ua(), self._remote(), 0)
                print_access_line(self.command, masked, 500, ua=self._ua())
            except Exception:
                pass

    # -- MCP JSON-RPC 本体 --------------------------------------------------

    def _send_insufficient_scope(self, required_scope):
        www = f'Bearer error="insufficient_scope", scope="{required_scope}"'
        body = {
            "error": "insufficient_scope",
            "error_description": f"scope '{required_scope}' is required",
        }
        self._send_json(403, body, extra_headers={"WWW-Authenticate": www})
        return 403

    def _handle_mcp_rpc(self, raw_body: bytes, scopes, client_name=None):
        """戻り値: (http_status, rpc_method_for_log, tool_for_log)

        scopes: この要求の利用の鍵が持つスコープのリスト（認証済みのもの）。
        client_name: 使われた OAuth クライアントの名乗り（便B。tools/call の
        中で requires_human な道具を呼ぶときだけ使われる）。
        """
        ua = self._ua()
        remote = self._remote()

        try:
            data = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except (ValueError, UnicodeDecodeError):
            resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }
            record_call(None, None, None, ua, remote, None)
            self._send_json(200, resp)
            return 200, None, None

        if not isinstance(data, dict):
            resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32601, "message": "Method not found"},
            }
            record_call(None, None, None, ua, remote, None)
            self._send_json(200, resp)
            return 200, None, None

        method = data.get("method")
        rpc_id = data.get("id")

        if isinstance(method, str) and method.startswith("notifications/"):
            record_call(method, None, rpc_id, ua, remote, None)
            self._send(202)
            return 202, method, None

        if method == "initialize":
            if "calls:read" not in scopes:
                status = self._send_insufficient_scope("calls:read")
                oauth.log_auth_event(
                    "denied_insufficient_scope", scope="calls:read", ua=ua, remote=remote
                )
                return status, method, None
            params = data.get("params") or {}
            proto = params.get("protocolVersion")
            if not isinstance(proto, str) or not proto:
                proto = PROTOCOL_VERSION_DEFAULT
            result = {
                "protocolVersion": proto,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "phone-secretary-mcp", "version": "0.2.0"},
                "instructions": SERVER_INSTRUCTIONS,
            }
            resp = {"jsonrpc": "2.0", "id": rpc_id, "result": result}
            record_call(method, None, rpc_id, ua, remote, proto)
            self._send_json(200, resp)
            return 200, method, None

        if method == "ping":
            if "calls:read" not in scopes:
                status = self._send_insufficient_scope("calls:read")
                oauth.log_auth_event(
                    "denied_insufficient_scope", scope="calls:read", ua=ua, remote=remote
                )
                return status, method, None
            resp = {"jsonrpc": "2.0", "id": rpc_id, "result": {}}
            record_call(method, None, rpc_id, ua, remote, None)
            self._send_json(200, resp)
            return 200, method, None

        if method == "tools/list":
            # 便A: 一覧の正本は端末の申告の写し（device_catalog_tools）。写しが
            # 無ければ空（嘘の一覧を作らない）。
            allowed_tools = [
                _tool_for_protocol(t) for t in device_catalog_tools()
                if isinstance(t, dict) and oauth.required_scope_for_tool(t.get("name")) in scopes
            ]
            resp = {"jsonrpc": "2.0", "id": rpc_id, "result": {"tools": allowed_tools}}
            record_call(method, None, rpc_id, ua, remote, None)
            self._send_json(200, resp)
            return 200, method, None

        if method == "tools/call":
            params = data.get("params") or {}
            name = params.get("name")
            required_scope = oauth.required_scope_for_tool(name)
            if required_scope is not None and required_scope not in scopes:
                status = self._send_insufficient_scope(required_scope)
                oauth.log_auth_event(
                    "denied_insufficient_scope", scope=required_scope, ua=ua, remote=remote
                )
                return status, method, name
            arguments = params.get("arguments") or {}
            # 便A D15: 写しに無い名前は端末に投げる前に拒否する。
            rejection = _tool_call_rejection_reason(name)
            result = (
                _tool_result(rejection, True)
                if rejection
                else handle_tool_call(name, arguments, client_name=client_name)
            )
            resp = {"jsonrpc": "2.0", "id": rpc_id, "result": result}
            record_call(method, name, rpc_id, ua, remote, None)
            self._send_json(200, resp)
            return 200, method, name

        # 上記以外の method
        resp = {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "error": {"code": -32601, "message": "Method not found"},
        }
        record_call(method, None, rpc_id, ua, remote, None)
        self._send_json(200, resp)
        return 200, method, None

    # -- HTTP メソッド別ハンドラ --------------------------------------------

    def do_GET(self):
        self._guarded(self._do_GET)

    def _do_GET(self):
        path = self._req_path()
        ua = self._ua()
        remote = self._remote()
        masked = mask_path(path)

        if path == "/health":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "device_last_pull_at": _device_last_pull_iso(),
                    "queue_depth": _queue_depth(),
                },
            )
            status = 200
        elif path == MCP_PATH:
            self._send(405, extra_headers={"Allow": "POST"})
            status = 405
        elif path == PROTECTED_RESOURCE_WELLKNOWN_PATH:
            self._send_json(200, PROTECTED_RESOURCE_METADATA)
            status = 200
        elif path == PROTECTED_RESOURCE_WELLKNOWN_PATH_WITH_MCP:
            self._send_json(200, PROTECTED_RESOURCE_METADATA)
            status = 200
        elif path == AUTHORIZATION_SERVER_WELLKNOWN_PATH:
            self._send_json(200, AUTHORIZATION_SERVER_METADATA)
            status = 200
        elif path == "/oauth/authorize":
            status = self._do_oauth_authorize_get()
        elif path == AUTHORIZE_STATUS_PATH:
            qs = parse_qs(urlparse(self.path).query)
            status = self._do_oauth_authorize_status(qs)
        else:
            self._send_json(404, {"error": "not found"})
            status = 404

        record_access("GET", path, status, ua, remote, 0)
        print_access_line("GET", masked, status, ua=ua)

    def do_DELETE(self):
        self._guarded(self._do_DELETE)

    def _do_DELETE(self):
        path = self._req_path()
        ua = self._ua()
        remote = self._remote()
        masked = mask_path(path)

        if path == MCP_PATH:
            self._send(204)
            status = 204
        else:
            self._send_json(404, {"error": "not found"})
            status = 404

        record_access("DELETE", path, status, ua, remote, 0)
        print_access_line("DELETE", masked, status, ua=ua)

    def do_OPTIONS(self):
        self._guarded(self._do_OPTIONS)

    def _do_OPTIONS(self):
        path = self._req_path()
        ua = self._ua()
        remote = self._remote()
        masked = mask_path(path)

        self._send(204)
        status = 204

        record_access("OPTIONS", path, status, ua, remote, 0)
        print_access_line("OPTIONS", masked, status, ua=ua)

    def do_POST(self):
        self._guarded(self._do_POST)

    def _do_POST(self):
        path = self._req_path()
        ua = self._ua()
        remote = self._remote()
        masked = mask_path(path)

        if path == MCP_PATH:
            self._do_mcp_post(path, masked, ua, remote)
            return

        if path == "/oauth/register":
            body = self._read_body()
            if body is None:
                return
            status = self._do_oauth_register(body)
        elif path == "/oauth/authorize":
            body = self._read_body()
            if body is None:
                return
            status = self._do_oauth_authorize_post(body)
        elif path == "/oauth/token":
            body = self._read_body()
            if body is None:
                return
            status = self._do_oauth_token(body)
        elif path == "/oauth/revoke":
            body = self._read_body()
            if body is None:
                return
            status = self._do_oauth_revoke(body)
        elif path == DEVICE_PULL_PATH:
            body = self._read_body()
            if body is None:
                return
            status = self._do_device_pull()
        elif path == DEVICE_RESULT_PATH:
            body = self._read_body()
            if body is None:
                return
            status = self._do_device_result(body)
        elif path == DEVICE_APPROVE_PATH:
            body = self._read_body()
            if body is None:
                return
            status = self._do_device_approve(body)
        elif path == DEVICE_HELLO_PATH:
            body = self._read_body()
            if body is None:
                return
            status = self._do_device_hello(body)
        else:
            self._send_json(404, {"error": "not found"})
            status = 404

        record_access("POST", path, status, ua, remote, 0)
        print_access_line("POST", masked, status, ua=ua)

    # -- MCP 本体（鍵の検証をしてから _handle_mcp_rpc に渡す） ----------------

    def _do_mcp_post(self, path, masked, ua, remote):
        # MUST: クエリ文字列に鍵が乗っていたら拒否する（ヘッダのみで受け付ける）。
        query = parse_qs(urlparse(self.path).query)
        if "access_token" in query:
            self._send_json(
                400,
                {
                    "error": "invalid_request",
                    "error_description": (
                        "access token must be sent in the Authorization header, "
                        "not the query string"
                    ),
                },
            )
            oauth.log_auth_event("denied_token_in_query", ua=ua, remote=remote)
            record_access("POST", path, 400, ua, remote, 0)
            print_access_line("POST", masked, 400, ua=ua)
            return

        token = self._bearer_token()
        if token is None:
            # ここで名乗った権限を、相手（ChatGPT など）はそのまま要求してくる。
            # 「読む」だけを名乗っていたせいで、かけ直しの準備と札付けが
            # 使えない鍵が発行された（2026-11-28 に実機で確認）。3つ名乗る。
            www = (
                f'Bearer resource_metadata="{PUBLIC_BASE}{PROTECTED_RESOURCE_WELLKNOWN_PATH}", '
                f'scope="{" ".join(oauth.SCOPES)}"'
            )
            self._send_json(
                401,
                {"error": "invalid_token", "error_description": "missing bearer token"},
                extra_headers={"WWW-Authenticate": www},
            )
            oauth.log_auth_event("denied_no_token", ua=ua, remote=remote)
            record_access("POST", path, 401, ua, remote, 0)
            print_access_line("POST", masked, 401, ua=ua)
            return

        ok, scopes, reason, client_id = oauth.validate_access_token(token, CANONICAL_RESOURCE)
        if not ok:
            event = {
                "expired": "denied_expired",
                "wrong_audience": "denied_wrong_audience",
            }.get(reason, "denied_bad_token")
            www = (
                f'Bearer error="invalid_token", '
                f'resource_metadata="{PUBLIC_BASE}{PROTECTED_RESOURCE_WELLKNOWN_PATH}"'
            )
            self._send_json(
                401,
                {"error": "invalid_token"},
                extra_headers={"WWW-Authenticate": www},
            )
            oauth.log_auth_event(event, ua=ua, remote=remote)
            record_access("POST", path, 401, ua, remote, 0)
            print_access_line("POST", masked, 401, ua=ua)
            return

        body = self._read_body()
        if body is None:
            return

        # 便B: requires_human な道具の承認画面「誰の依頼か」に使う。鍵に
        # client_id が紐づいていなければ None（名乗りなし扱い。端末側が
        # 「(名乗りなし)」を出す）。
        client_name = None
        if client_id:
            client = oauth.get_client(client_id)
            client_name = (client or {}).get("client_name") or None

        status, rpc_method, tool = self._handle_mcp_rpc(body, scopes, client_name=client_name)

        record_access("POST", path, status, ua, remote, len(body))
        print_access_line("POST", masked, status, rpc_method=rpc_method, tool=tool, ua=ua)

    # -- 端末向けの行列（デバイスキュー） ------------------------------------

    def _do_device_pull(self):
        err_status, err_body = self._device_auth_error()
        if err_status:
            self._send_json(err_status, err_body)
            return err_status
        _mark_pull()
        job = _wait_for_job(PULL_WAIT)
        self._send_json(200, {"jobs": [_prepare_job_for_device(job)] if job else []})
        return 200

    def _do_device_result(self, body):
        err_status, err_body = self._device_auth_error()
        if err_status:
            self._send_json(err_status, err_body)
            return err_status
        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "invalid_request"})
            return 400
        if not isinstance(payload, dict):
            self._send_json(400, {"error": "invalid_request"})
            return 400
        job_id = payload.get("id")
        if not isinstance(job_id, str) or not job_id:
            self._send_json(
                400, {"error": "invalid_request", "error_description": "id is required"}
            )
            return 400
        if _deliver_result(job_id, payload):
            self._send_json(200, {"ok": True})
            return 200
        self._send_json(404, {"error": "not found"})
        return 404

    def _do_device_approve(self, body):
        err_status, err_body = self._device_auth_error()
        if err_status:
            self._send_json(err_status, err_body)
            return err_status
        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "invalid_request"})
            return 400
        if not isinstance(payload, dict):
            self._send_json(400, {"error": "invalid_request"})
            return 400
        approval_id = payload.get("id")
        decision = payload.get("decision")
        if not isinstance(approval_id, str) or not approval_id:
            self._send_json(
                400, {"error": "invalid_request", "error_description": "id is required"}
            )
            return 400

        ok, record, error = oauth.decide_approval(approval_id, decision, _build_approval_redirect)
        # 結果が付いた仕事票はもう端末に見せる必要が無い（残っていれば取り除く）。
        _dequeue_job(approval_id)

        if error == "not_found":
            self._send_json(404, {"error": "not found"})
            return 404
        if error == "expired":
            self._send_json(410, {"error": "expired"})
            return 410
        if error == "invalid_decision":
            self._send_json(
                400,
                {
                    "error": "invalid_request",
                    "error_description": "decision must be 'allow' or 'deny'",
                },
            )
            return 400
        # "already_resolved" も含め、成功は 200（端末の再送が事故にならないよう
        # 冪等に扱う）。
        self._send_json(200, {"ok": True})
        return 200

    def _do_device_hello(self, body):
        """便A（ADR-1094 道具一覧カタログ化）: 端末が道具の一覧を申告する。

        見張りの開始時と、端末側の一覧の指紋（catalog_hash）が変わったときに
        端末から呼ばれる。受け取ったものをそのまま写しに保存するだけ（受付は
        内容を検証・加工しない。道具の名乗りの正本は端末側）。
        """
        err_status, err_body = self._device_auth_error()
        if err_status:
            self._send_json(err_status, err_body)
            return err_status
        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "invalid_request"})
            return 400
        if not isinstance(payload, dict):
            self._send_json(400, {"error": "invalid_request"})
            return 400

        catalog_hash = payload.get("catalog_hash")
        tools = payload.get("tools")
        if not isinstance(catalog_hash, str) or not catalog_hash:
            self._send_json(
                400,
                {"error": "invalid_request", "error_description": "catalog_hash is required"},
            )
            return 400
        if not isinstance(tools, list) or not all(
            isinstance(t, dict) and isinstance(t.get("name"), str) and t.get("name") for t in tools
        ):
            self._send_json(
                400,
                {
                    "error": "invalid_request",
                    "error_description": "tools must be an array of tool objects with a name",
                },
            )
            return 400

        save_device_catalog(catalog_hash, tools)
        self._send_json(200, {"ok": True})
        return 200

    def _do_oauth_authorize_status(self, qs):
        approval_id = (qs.get("id") or [""])[0]
        if not approval_id:
            self._send_json(
                400, {"error": "invalid_request", "error_description": "id is required"}
            )
            return 400
        record = oauth.get_approval(approval_id, _build_approval_redirect)
        if record is None:
            self._send_json(404, {"error": "not found"})
            return 404
        body = {"state": record["status"]}
        if record.get("redirect"):
            body["redirect"] = record["redirect"]
        self._send_json(200, body)
        return 200

    # -- OAuth エンドポイント ------------------------------------------------

    def _do_oauth_register(self, body):
        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except (ValueError, UnicodeDecodeError):
            self._send_json(
                400, {"error": "invalid_client_metadata", "error_description": "invalid JSON"}
            )
            return 400
        if not isinstance(payload, dict):
            self._send_json(
                400, {"error": "invalid_client_metadata", "error_description": "invalid JSON"}
            )
            return 400

        redirect_uris = payload.get("redirect_uris")
        if (
            not isinstance(redirect_uris, list)
            or not redirect_uris
            or not all(isinstance(u, str) for u in redirect_uris)
        ):
            self._send_json(
                400,
                {
                    "error": "invalid_redirect_uri",
                    "error_description": "redirect_uris must be a non-empty array of strings",
                },
            )
            return 400

        for uri in redirect_uris:
            if not oauth.is_allowed_redirect_scheme(uri):
                self._send_json(
                    400,
                    {
                        "error": "invalid_redirect_uri",
                        "error_description": f"scheme not allowed: {uri}",
                    },
                )
                return 400

        client_name = payload.get("client_name")
        if not isinstance(client_name, str):
            client_name = None

        record = oauth.register_client(redirect_uris, client_name)
        resp = {
            "client_id": record["client_id"],
            "client_id_issued_at": int(time.time()),
            "redirect_uris": record["redirect_uris"],
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "scope": " ".join(oauth.SCOPES),
            "client_name": record["client_name"],
        }
        self._send_json(201, resp)
        oauth.log_auth_event(
            "register",
            client_id=record["client_id"],
            scope=resp["scope"],
            ua=self._ua(),
            remote=self._remote(),
        )
        return 201

    def _do_oauth_authorize_get(self):
        qs = parse_qs(urlparse(self.path).query)
        params = {k: v[0] for k, v in qs.items()}
        client, normalized, error = oauth.parse_authorize_request(params, CANONICAL_RESOURCE)
        if error:
            return self._reply_oauth_authorize_error(error)

        csrf_token = oauth.new_csrf_token()
        page = oauth.render_authorize_page(csrf_token, client, normalized)
        self._send_html(200, page)
        oauth.log_auth_event(
            "authorize_shown",
            client_id=normalized["client_id"],
            scope=normalized["scope"],
            ua=self._ua(),
            remote=self._remote(),
        )
        return 200

    def _do_oauth_authorize_post(self, body):
        form = parse_qs(body.decode("utf-8")) if body else {}
        params = {k: v[0] for k, v in form.items()}
        passphrase = params.pop("passphrase", "")
        csrf_token = params.pop("csrf_token", "")

        # POST でも隠しフィールドを信用せず、GET と同じ検証をもう一度行う
        # （フォームの隠しフィールドが改ざんされていても安全にするため）。
        client, normalized, error = oauth.parse_authorize_request(params, CANONICAL_RESOURCE)
        if error:
            return self._reply_oauth_authorize_error(error)

        ua = self._ua()
        remote = self._remote()

        if not oauth.consume_csrf_token(csrf_token):
            self._send_html(
                400, oauth.render_plain_error("invalid_request", "CSRF token invalid or expired")
            )
            return 400

        locked, retry_after = oauth.lockout_status()
        if locked:
            oauth.log_auth_event(
                "authorize_locked",
                client_id=normalized["client_id"],
                scope=normalized["scope"],
                ua=ua,
                remote=remote,
            )
            self._send_html(429, oauth.render_locked_page(retry_after))
            return 429

        if not oauth.verify_passphrase(passphrase):
            oauth.record_passphrase_failure()
            oauth.log_auth_event(
                "authorize_bad_passphrase",
                client_id=normalized["client_id"],
                scope=normalized["scope"],
                ua=ua,
                remote=remote,
            )
            new_csrf = oauth.new_csrf_token()
            page = oauth.render_authorize_page(
                new_csrf, client, normalized, error="合言葉が正しくありません。"
            )
            self._send_html(401, page)
            return 401

        oauth.record_passphrase_success()

        # ADR-1094 二段構え: 合言葉が合っても、まだ code は出さない。承認待ちを
        # 作り、端末向けの行列に積んで、待ち画面を返す。
        approval_id = oauth.create_pending_approval(client, normalized)
        _enqueue_approval_job(
            approval_id,
            (client or {}).get("client_name") or "",
            normalized["scope"],
            oauth.approval_expires_at(approval_id),
        )
        oauth.log_auth_event(
            "authorize_ok",
            client_id=normalized["client_id"],
            scope=normalized["scope"],
            ua=ua,
            remote=remote,
        )
        page = oauth.render_waiting_page(approval_id, AUTHORIZE_STATUS_PATH)
        self._send_html(200, page)
        return 200

    def _reply_oauth_authorize_error(self, error: "oauth.AuthorizeError"):
        if error.redirect_uri:
            return self._redirect_oauth(
                error.redirect_uri,
                error.state,
                {"error": error.code, "error_description": error.description},
            )
        self._send_html(400, oauth.render_plain_error(error.code, error.description))
        return 400

    def _redirect_oauth(self, redirect_uri, state, extra_params):
        location = _oauth_redirect_url(redirect_uri, state, extra_params)
        self._send(302, extra_headers={"Location": location})
        return 302

    def _do_oauth_token(self, body):
        form = parse_qs(body.decode("utf-8")) if body else {}
        params = {k: v[0] for k, v in form.items()}
        grant_type = params.get("grant_type")
        ua = self._ua()
        remote = self._remote()

        try:
            if grant_type == "authorization_code":
                code = params.get("code")
                redirect_uri = params.get("redirect_uri")
                client_id = params.get("client_id")
                code_verifier = params.get("code_verifier")
                resource = params.get("resource")
                if not code or not redirect_uri or not client_id or not code_verifier:
                    raise oauth.OAuthError("invalid_request", "missing required parameter")
                if resource != CANONICAL_RESOURCE:
                    raise oauth.OAuthError("invalid_target", "resource mismatch")
                access_token, refresh_token, scope = oauth.exchange_authorization_code(
                    code, redirect_uri, client_id, code_verifier, resource
                )
            elif grant_type == "refresh_token":
                refresh_token_in = params.get("refresh_token")
                client_id = params.get("client_id")
                resource = params.get("resource")
                if not refresh_token_in or not client_id:
                    raise oauth.OAuthError("invalid_request", "missing required parameter")
                if resource != CANONICAL_RESOURCE:
                    raise oauth.OAuthError("invalid_target", "resource mismatch")
                access_token, refresh_token, scope = oauth.exchange_refresh_token(
                    refresh_token_in, client_id, resource
                )
            else:
                raise oauth.OAuthError(
                    "unsupported_grant_type",
                    "grant_type must be authorization_code or refresh_token",
                )
        except oauth.OAuthError as e:
            self._send_json(400, {"error": e.error, "error_description": e.description})
            return 400

        resp = {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": oauth.ACCESS_TOKEN_TTL,
            "refresh_token": refresh_token,
            "scope": scope,
        }
        self._send_json(200, resp)
        event = "token_refreshed" if grant_type == "refresh_token" else "token_issued"
        oauth.log_auth_event(
            event, client_id=params.get("client_id"), scope=scope, ua=ua, remote=remote
        )
        return 200

    def _do_oauth_revoke(self, body):
        form = parse_qs(body.decode("utf-8")) if body else {}
        params = {k: v[0] for k, v in form.items()}
        token = params.get("token", "")
        if token:
            found = oauth.revoke_token(token)
            if found:
                oauth.log_auth_event("revoked", ua=self._ua(), remote=self._remote())
        # RFC 7009: 不明・失効済みの鍵でも 200 を返す（存在を漏らさない）。
        self._send(200)
        return 200


# ---------------------------------------------------------------------------
# 起動
# ---------------------------------------------------------------------------


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"listening on {HOST}:{PORT}")
    print(f"PREFIX: {PREFIX}")
    print(f"MCP URL: http://{HOST}:{PORT}{MCP_PATH}")
    print(f"device pull path: {DEVICE_PULL_PATH}")
    print(f"data dir: {DATA_DIR}")
    print(f"calls log: {CALLS_LOG}")
    print(f"access log: {ACCESS_LOG}")
    print(f"public base: {PUBLIC_BASE}")
    print(f"canonical resource: {CANONICAL_RESOURCE}")
    if not oauth.has_passphrase():
        print(
            "警告: 合言葉が未設定です。認可画面は常に拒否されます。"
            "`python -m app.ops.phone_secretary.oauth set-passphrase` を実行してください。"
        )
    if not os.environ.get("SECRETARY_DEVICE_TOKEN", ""):
        print(
            "警告: SECRETARY_DEVICE_TOKEN が未設定です。端末向け経路は 503 を返します。"
        )
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
