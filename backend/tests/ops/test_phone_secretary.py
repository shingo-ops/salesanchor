"""ADR-1094: 電話秘書の受付 app.ops.phone_secretary の単体テスト。

受付を実際にサブプロセスで起動して（空きポート・一時ディレクトリの
SECRETARY_DATA_DIR）、標準ライブラリの urllib だけで HTTP を叩く。本物の
ネットワークや端末には依存しない（device/* は本テストのコードが「端末の
代わり」を演じる）。

確かめること（渡された仕様の6項目）:
  1. 端末が取りに来ていないとき、道具は30秒待たずにすぐ「端末が取りに
     来ていません」を返す（test_tool_fails_fast_when_device_not_pulling）
  2. device/pull が仕事票を受け取り、device/result の答えが道具の返り値に
     なる（test_tool_call_round_trips_through_queue）
  3. 合言葉が合っても、device/approve で allow が来るまで code が出ない
     （authorize/status が pending のまま）
     （test_two_step_approval_blocks_code_until_allowed）
  4. deny と期限切れで access_denied になる
     （test_approval_denied・test_approval_expired）
  5. 端末の鍵が違う pull は 401、未設定なら 503
     （test_device_pull_wrong_token_401・test_device_pull_missing_token_503）
  6. 承認は同時に1件（新しい要求で古い待ちが expired になる）
     （test_only_one_pending_approval_at_a_time）
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]
SERVER_PY = BACKEND_DIR / "app" / "ops" / "phone_secretary" / "server.py"

PASSPHRASE = "test-abcd-efgh-ijkl"
DEVICE_TOKEN = "test-device-token-0123456789"


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _http(method, url, body=None, headers=None):
    """urllib の薄いラッパ。戻り値: (status, dict|bytes)。"""
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode("utf-8") if isinstance(body, (dict, list)) else body
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        raw = e.read()
        status = e.code
    try:
        parsed = json.loads(raw.decode("utf-8")) if raw else {}
    except (ValueError, UnicodeDecodeError):
        parsed = raw
    return status, parsed


def _http_raw(method, url, body=None, headers=None):
    """JSON にせず本文（str）をそのまま返す（HTML ページの確認用）。"""
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        data = body if isinstance(body, bytes) else body.encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


class Server:
    def __init__(self, proc, port, data_dir, env):
        self.proc = proc
        self.port = port
        self.base_url = f"http://127.0.0.1:{port}"
        self.data_dir = data_dir
        self.env = env
        self.prefix = (data_dir / "path.txt").read_text(encoding="utf-8").strip()

    @property
    def mcp_url(self):
        return f"{self.base_url}/{self.prefix}/mcp"

    @property
    def canonical_resource(self):
        return self.mcp_url

    def pull(self, token=DEVICE_TOKEN):
        headers = {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        return _http("POST", f"{self.base_url}/{self.prefix}/device/pull", body={}, headers=headers)

    def result(self, job_id, ok, data=None, error=None, token=DEVICE_TOKEN):
        headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
        payload = {"id": job_id, "ok": ok, "data": data, "error": error}
        return _http(
            "POST", f"{self.base_url}/{self.prefix}/device/result", body=payload, headers=headers
        )

    def approve(self, approval_id, decision, token=DEVICE_TOKEN):
        headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
        payload = {"id": approval_id, "decision": decision}
        return _http(
            "POST", f"{self.base_url}/{self.prefix}/device/approve", body=payload, headers=headers
        )

    def hello(self, catalog_hash, tools, token=DEVICE_TOKEN):
        headers = {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        payload = {"catalog_hash": catalog_hash, "tools": tools}
        return _http(
            "POST", f"{self.base_url}/{self.prefix}/device/hello", body=payload, headers=headers
        )

    def status(self, approval_id):
        return _http(
            "GET",
            f"{self.base_url}/{self.prefix}/authorize/status?id={urllib.parse.quote(approval_id)}",
        )

    def health(self):
        return _http("GET", f"{self.base_url}/health")

    def mcp_call(self, method, params=None, token=None):
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return _http("POST", self.mcp_url, body=payload, headers=headers)

    def register_client(self, redirect_uri="http://127.0.0.1/cb", client_name="test-client"):
        status, resp = _http(
            "POST",
            f"{self.base_url}/oauth/register",
            body={"redirect_uris": [redirect_uri], "client_name": client_name},
        )
        assert status == 201, resp
        return resp

    def get_authorize_page(self, **params):
        qs = urllib.parse.urlencode(params)
        return _http_raw("GET", f"{self.base_url}/oauth/authorize?{qs}")

    def post_authorize(self, csrf_token, passphrase, **params):
        form = dict(params)
        form["csrf_token"] = csrf_token
        form["passphrase"] = passphrase
        body = urllib.parse.urlencode(form).encode("utf-8")
        return _http_raw(
            "POST",
            f"{self.base_url}/oauth/authorize",
            body=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    def token(self, **params):
        body = urllib.parse.urlencode(params).encode("utf-8")
        return _http(
            "POST",
            f"{self.base_url}/oauth/token",
            body=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    def mint_access_token(self, scope="calls:read"):
        """合言葉・端末の承認を介さず、直接 auth code を発行して access
        token を手に入れる（道具・キューのテストで毎回二段構えを演じないため
        のショートカット。二段構え自体は test_two_step_approval_* が見る）。
        """
        client = self.register_client()
        redirect_uri = client["redirect_uris"][0]
        verifier = secrets.token_urlsafe(40)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
            .rstrip(b"=")
            .decode("ascii")
        )
        code = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import sys; from app.ops.phone_secretary import oauth; "
                    "print(oauth.create_auth_code(sys.argv[1], sys.argv[2], sys.argv[3], "
                    "sys.argv[4], sys.argv[5]))"
                ),
                client["client_id"],
                redirect_uri,
                scope,
                self.canonical_resource,
                challenge,
            ],
            cwd=BACKEND_DIR,
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        status, resp = self.token(
            grant_type="authorization_code",
            code=code,
            redirect_uri=redirect_uri,
            client_id=client["client_id"],
            code_verifier=verifier,
            resource=self.canonical_resource,
        )
        assert status == 200, resp
        return resp["access_token"]

    def start_two_step_approval(self, scope="calls:read"):
        """register_client -> GET /oauth/authorize -> POST(合言葉) までを行い、
        待ち画面を返した直後の approval_id を device/pull で受け取って返す。
        """
        client = self.register_client()
        redirect_uri = client["redirect_uris"][0]
        verifier = secrets.token_urlsafe(40)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
            .rstrip(b"=")
            .decode("ascii")
        )
        params = {
            "response_type": "code",
            "client_id": client["client_id"],
            "redirect_uri": redirect_uri,
            "scope": scope,
            "state": "xyz-state",
            "resource": self.canonical_resource,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        status, page = self.get_authorize_page(**params)
        assert status == 200, page
        csrf = page.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]

        status, waiting_page = self.post_authorize(csrf, PASSPHRASE, **params)
        assert status == 200, waiting_page

        # 「端末」として仕事票を取りに行く（kind=="approval" の仕事票が来る）。
        status, pulled = self.pull()
        assert status == 200, pulled
        assert len(pulled["jobs"]) == 1
        job = pulled["jobs"][0]
        assert job["kind"] == "approval"
        return job["id"], client, redirect_uri, verifier


def _make_server(tmp_path: Path, **env_overrides) -> Server:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    port = _free_port()

    env = dict(os.environ)
    for key in list(env):
        if key.startswith("SECRETARY_"):
            del env[key]
    env.update(
        {
            "SECRETARY_DATA_DIR": str(data_dir),
            "SECRETARY_HOST": "127.0.0.1",
            "SECRETARY_PORT": str(port),
            "SECRETARY_PUBLIC_BASE": f"http://127.0.0.1:{port}",
            "SECRETARY_PULL_WAIT": "1",
            "SECRETARY_TOOL_WAIT": "2",
            "SECRETARY_APPROVAL_TTL": "120",
            "SECRETARY_DEVICE_STALE": "60",
            "SECRETARY_DEVICE_TOKEN": DEVICE_TOKEN,
        }
    )
    env.update(env_overrides)

    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from app.ops.phone_secretary import oauth; oauth.set_passphrase(sys.argv[1])",
            PASSPHRASE,
        ],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )

    proc = subprocess.Popen(
        [sys.executable, "-m", "app.ops.phone_secretary.server"],
        cwd=BACKEND_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 10
    last_err = None
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            out = proc.stdout.read() if proc.stdout else ""
            raise RuntimeError(f"server exited early (rc={proc.returncode}):\n{out}")
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=1):
                break
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(0.1)
    else:
        proc.terminate()
        raise RuntimeError(f"server did not come up: {last_err}")

    return Server(proc, port, data_dir, env)


@pytest.fixture
def server(tmp_path):
    srv = _make_server(tmp_path)
    try:
        yield srv
    finally:
        srv.proc.terminate()
        try:
            srv.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            srv.proc.kill()
            srv.proc.wait(timeout=5)


def _missed_calls_params():
    return {"name": "missed_calls", "arguments": {}}


# ---------------------------------------------------------------------------
# 1. 端末が取りに来ていないとき、道具はすぐエラーを返す
# ---------------------------------------------------------------------------


def test_tool_fails_fast_when_device_not_pulling(server: Server):
    token = server.mint_access_token()
    started = time.monotonic()
    status, resp = server.mcp_call("tools/call", _missed_calls_params(), token=token)
    elapsed = time.monotonic() - started
    assert status == 200, resp
    result = resp["result"]
    assert result["isError"] is True
    assert "端末が取りに来ていません" in result["content"][0]["text"]
    # TOOL_WAIT は2秒。待たずに即返っていることを確かめる。
    assert elapsed < 1.0, f"elapsed={elapsed}"


# ---------------------------------------------------------------------------
# 2. device/pull が仕事票を受け取り、device/result の答えが道具の返り値になる
# ---------------------------------------------------------------------------


def test_tool_call_round_trips_through_queue(server: Server):
    token = server.mint_access_token()

    # 端末がまず1回取りに行く（空振り）。これで last_pull_at が記録される。
    status, pulled = server.pull()
    assert status == 200, pulled
    assert pulled["jobs"] == []

    outcome: dict[str, Any] = {}

    def call_tool():
        outcome["status"], outcome["resp"] = server.mcp_call(
            "tools/call", _missed_calls_params(), token=token
        )

    th = threading.Thread(target=call_tool)
    th.start()

    # 道具呼び出しが積んだ仕事票を端末として取りに行く。
    deadline = time.monotonic() + 5
    job = None
    while time.monotonic() < deadline:
        status, pulled = server.pull()
        assert status == 200, pulled
        if pulled["jobs"]:
            job = pulled["jobs"][0]
            break
    assert job is not None, "job was not queued in time"
    assert job["kind"] == "tool"
    assert job["name"] == "missed_calls"
    assert job["arguments"] == {}

    device_data = {
        "total_calls": 2,
        "known": [{"id": "c_1", "name": "山田さん", "count": 2, "last_at": "2026-11-28T10:00:00+09:00"}],
        "check": [],
        "ad_likely": [],
        "noise": {"calls": 0, "numbers": 0},
        "by_day": [],
    }
    status, result = server.result(job["id"], ok=True, data=device_data)
    assert status == 200, result

    th.join(timeout=5)
    assert outcome["status"] == 200
    tool_result = outcome["resp"]["result"]
    assert tool_result["isError"] is False
    text = tool_result["content"][0]["text"]
    assert "合計 2件" in text
    assert "山田さん" in text


def test_tool_call_times_out_and_drops_job(server: Server):
    token = server.mint_access_token()
    status, pulled = server.pull()
    assert status == 200 and pulled["jobs"] == []

    status, resp = server.mcp_call("tools/call", _missed_calls_params(), token=token)
    assert status == 200, resp
    result = resp["result"]
    assert result["isError"] is True
    assert "端末が時間内に答えませんでした" in result["content"][0]["text"]

    # 捨てられた仕事票は、もう端末に見えない。
    status, h = server.health()
    assert status == 200
    assert h["queue_depth"] == 0


# ---------------------------------------------------------------------------
# 3. 合言葉が合っても、device/approve で allow が来るまで code が出ない
# ---------------------------------------------------------------------------


def test_two_step_approval_blocks_code_until_allowed(server: Server):
    approval_id, client, redirect_uri, verifier = server.start_two_step_approval()

    status, st = server.status(approval_id)
    assert status == 200, st
    assert st["state"] == "pending"
    assert "redirect" not in st

    status, approve_resp = server.approve(approval_id, "allow")
    assert status == 200, approve_resp

    status, st = server.status(approval_id)
    assert status == 200, st
    assert st["state"] == "allowed"
    redirect = st["redirect"]
    parsed = urllib.parse.urlparse(redirect)
    assert parsed.scheme + "://" + parsed.netloc + parsed.path == redirect_uri
    qs = urllib.parse.parse_qs(parsed.query)
    assert qs["state"] == ["xyz-state"]
    code = qs["code"][0]

    status, token_resp = server.token(
        grant_type="authorization_code",
        code=code,
        redirect_uri=redirect_uri,
        client_id=client["client_id"],
        code_verifier=verifier,
        resource=server.canonical_resource,
    )
    assert status == 200, token_resp
    assert token_resp["access_token"]


# ---------------------------------------------------------------------------
# 4. deny と期限切れで access_denied になる
# ---------------------------------------------------------------------------


def test_approval_denied(server: Server):
    approval_id, _client, redirect_uri, _verifier = server.start_two_step_approval()

    status, approve_resp = server.approve(approval_id, "deny")
    assert status == 200, approve_resp

    status, st = server.status(approval_id)
    assert status == 200, st
    assert st["state"] == "denied"
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(st["redirect"]).query)
    assert qs["error"] == ["access_denied"]


def test_approval_expired(tmp_path):
    srv = _make_server(tmp_path, SECRETARY_APPROVAL_TTL="1")
    try:
        approval_id, _client, _redirect_uri, _verifier = srv.start_two_step_approval()
        time.sleep(1.5)

        status, st = srv.status(approval_id)
        assert status == 200, st
        assert st["state"] == "expired"
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(st["redirect"]).query)
        assert qs["error"] == ["access_denied"]

        # 期限切れの後に device/approve が来ても 410。
        status, resp = srv.approve(approval_id, "allow")
        assert status == 410, resp
    finally:
        srv.proc.terminate()
        srv.proc.wait(timeout=5)


def test_approval_job_expires_in_seconds_matches_ttl_env(tmp_path):
    """期限の正本は受付の SECRETARY_APPROVAL_TTL だけ。仕事票の
    arguments.expires_in_seconds が設定値の近傍になり、内部項目 expires_at
    （受付の絶対時刻）は端末に渡る線に出ないことを確かめる。
    """
    srv = _make_server(tmp_path, SECRETARY_APPROVAL_TTL="45")
    try:
        client = srv.register_client()
        redirect_uri = client["redirect_uris"][0]
        verifier = secrets.token_urlsafe(40)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
            .rstrip(b"=")
            .decode("ascii")
        )
        params = {
            "response_type": "code",
            "client_id": client["client_id"],
            "redirect_uri": redirect_uri,
            "scope": "calls:read",
            "state": "xyz-state",
            "resource": srv.canonical_resource,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        status, page = srv.get_authorize_page(**params)
        assert status == 200, page
        csrf = page.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]

        status, waiting_page = srv.post_authorize(csrf, PASSPHRASE, **params)
        assert status == 200, waiting_page

        status, pulled = srv.pull()
        assert status == 200, pulled
        assert len(pulled["jobs"]) == 1
        job = pulled["jobs"][0]
        assert job["kind"] == "approval"
        assert "expires_at" not in job, job
        expires_in = job["arguments"]["expires_in_seconds"]
        assert 43 <= expires_in <= 45, job
    finally:
        srv.proc.terminate()
        srv.proc.wait(timeout=5)


# ---------------------------------------------------------------------------
# 5. 端末の鍵が違う pull は 401、未設定なら 503
# ---------------------------------------------------------------------------


def test_device_pull_wrong_token_401(server: Server):
    status, resp = server.pull(token="not-the-right-token")
    assert status == 401, resp


def test_device_pull_missing_token_401(server: Server):
    status, resp = server.pull(token=None)
    assert status == 401, resp


def test_device_pull_missing_device_token_config_503(tmp_path):
    srv = _make_server(tmp_path, SECRETARY_DEVICE_TOKEN="")
    try:
        status, resp = srv.pull(token=DEVICE_TOKEN)
        assert status == 503, resp

        # 道具側も「端末の鍵が未設定」と答える。
        token = srv.mint_access_token()
        status, mcp_resp = srv.mcp_call("tools/call", _missed_calls_params(), token=token)
        assert status == 200, mcp_resp
        result = mcp_resp["result"]
        assert result["isError"] is True
        assert "端末の鍵が未設定です" in result["content"][0]["text"]
    finally:
        srv.proc.terminate()
        srv.proc.wait(timeout=5)


# ---------------------------------------------------------------------------
# 6. 承認は同時に1件（新しい要求で古い待ちが expired になる）
# ---------------------------------------------------------------------------


def test_only_one_pending_approval_at_a_time(server: Server):
    approval_a, _client_a, _redirect_a, _verifier_a = server.start_two_step_approval()

    status, st = server.status(approval_a)
    assert status == 200, st
    assert st["state"] == "pending"

    approval_b, _client_b, _redirect_b, _verifier_b = server.start_two_step_approval()

    status, st_a = server.status(approval_a)
    assert status == 200, st_a
    assert st_a["state"] == "expired"

    status, st_b = server.status(approval_b)
    assert status == 200, st_b
    assert st_b["state"] == "pending"

def test_unwritable_data_dir_fails_fast_with_a_readable_reason(tmp_path):
    """ADR-1094: 置き場に書けないときは、理由が分かる1行を出して終了コード1で止まる。

    容器は appuser で動くので、bind mount 先の所有者がずれていると1文字も
    書けない。黙って落ちると原因が追えないため、文面と終了コードを固定する。
    """
    blocker = tmp_path / "afile"
    blocker.write_text("", encoding="utf-8")
    env = dict(os.environ)
    env["SECRETARY_DATA_DIR"] = str(blocker / "data")  # ファイルの下は作れない
    env["SECRETARY_DEVICE_TOKEN"] = DEVICE_TOKEN
    env["PYTHONPATH"] = str(BACKEND_DIR)
    proc = subprocess.run(
        [sys.executable, "-m", "app.ops.phone_secretary.server"],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 1
    assert "置き場" in proc.stderr
    assert "appuser" in proc.stderr


# ---------------------------------------------------------------------------
# 7. 便A（ADR-1094 道具一覧カタログ化）: 端末が申告した一覧が正本
#
#   - device/hello で申告した通りの中身が tools/list に出る（写しの往復）
#   - 申告が一度も無いときは tools/list が空
#   - 写しに無い名前の tools/call は、端末に投げずに拒否する
# ---------------------------------------------------------------------------


def _sample_tool_decl(name="missed_calls", **overrides):
    decl = {
        "name": name,
        "title": "Missed calls (last 7 days)",
        "description": "Returns a voice-friendly Japanese summary of missed calls.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {
            "title": "Missed calls (last 7 days)",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "requires_human": False,
    }
    decl.update(overrides)
    return decl


def test_device_hello_wrong_token_401(server: Server):
    status, resp = server.hello("hash-1", [_sample_tool_decl()], token="not-the-right-token")
    assert status == 401, resp


def test_device_hello_saves_catalog_file(server: Server):
    """写し: device/hello の中身が SECRETARY_DATA_DIR 配下の1ファイルに
    そのまま保存される（受け取った時刻・指紋も残る）。"""
    tools = [_sample_tool_decl("missed_calls")]
    status, resp = server.hello("hash-xyz", tools)
    assert status == 200, resp
    assert resp == {"ok": True}

    catalog_path = server.data_dir / "device-tools.json"
    assert catalog_path.exists()
    saved = json.loads(catalog_path.read_text(encoding="utf-8"))
    assert saved["catalog_hash"] == "hash-xyz"
    assert saved["tools"] == tools
    assert saved["received_at"]


def test_tools_list_reflects_device_hello_exactly(server: Server):
    """D12: tools/list は端末の申告（名前・説明・引数の形）をそのまま返す。"""
    tools = [
        _sample_tool_decl("missed_calls"),
        _sample_tool_decl(
            "call_back",
            title="Open dialer for a missed caller",
            description="Opens the phone app's dial screen for a missed caller.",
            inputSchema={
                "type": "object",
                "properties": {"id": {"type": "string", "description": "caller id"}},
                "required": ["id"],
                "additionalProperties": False,
            },
            annotations={
                "title": "Open dialer for a missed caller",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": False,
            },
        ),
    ]
    status, resp = server.hello("hash-abc123", tools)
    assert status == 200, resp

    token = server.mint_access_token()
    status, mcp_resp = server.mcp_call("tools/list", token=token)
    assert status == 200, mcp_resp
    # MCP で決まっている項目は申告そのまま。受付の内部で使う印（requires_human）は
    # 線に出さない（標準に無い項目で相手の道具の検査に弾かれるのを避ける）。
    expected = [{k: v for k, v in t.items() if k != "requires_human"} for t in tools]
    assert mcp_resp["result"]["tools"] == expected
    assert all("requires_human" not in t for t in mcp_resp["result"]["tools"])

    # 一方で写しには印が残っている（便Bで承認を要求するのに使う）。
    saved = json.loads((server.data_dir / "device-tools.json").read_text(encoding="utf-8"))
    assert saved["tools"] == tools


def test_tools_list_empty_when_device_never_said_hello(server: Server):
    """D14前半: 一度も申告が無いときは tools/list が空（嘘の一覧を作らない）。"""
    token = server.mint_access_token()
    status, resp = server.mcp_call("tools/list", token=token)
    assert status == 200, resp
    assert resp["result"]["tools"] == []


def test_tools_call_rejects_name_not_in_device_catalog(server: Server):
    """D15: 写しに無い名前の tools/call は、端末の行列に積む前に拒否する。

    device/hello では missed_calls と call_back しか申告していない状態で
    label_caller（受付側には実行コードがある既知の名前）を呼び、それでも
    「写しに無い」として拒否されること・端末に一切投げていないこと
    （queue_depth が増えない）を確かめる。
    """
    tools = [
        _sample_tool_decl("missed_calls"),
        _sample_tool_decl("call_back", title="Open dialer", description="opens dialer"),
    ]
    status, resp = server.hello("hash-partial", tools)
    assert status == 200, resp

    token = server.mint_access_token()
    status, mcp_resp = server.mcp_call(
        "tools/call", {"name": "label_caller", "arguments": {}}, token=token
    )
    assert status == 200, mcp_resp
    result = mcp_resp["result"]
    assert result["isError"] is True
    assert "端末が申告していません" in result["content"][0]["text"]

    status, h = server.health()
    assert status == 200, h
    assert h["queue_depth"] == 0


# ---------------------------------------------------------------------------
# 8. 便D追記（2026-11-30、PO指示「やれることを増やしても変わらず使える
#    状態に」）: handle_tool_call の汎用の振り分け（tool_generic）。
#
#   - 写しにある名前なら、missed_calls/call_back/label_caller 以外でも
#     受付を直さずにそのまま端末へ渡り、答えが返る（G9・G12 の土台）
#   - 端末の答えに text があればそれをそのまま答えにする
#   - text が無ければ受け取った中身をそのまま文字にする
#   - 写しに無い名前は D15 のまま拒否される（G10。上の既存試験がそのまま
#     この確認を兼ねる＝今回の変更で壊れていないことも意味する）
# ---------------------------------------------------------------------------


def test_tool_call_generic_dispatch_uses_device_text(server: Server):
    """写しにある未知の名前（recent_sms）でもそのまま端末へ渡り、端末が
    返した text がそのまま答えになる（missed_calls 式の整形はしない）。"""
    tools = [_sample_tool_decl("recent_sms", title="Recent SMS", description="recent sms")]
    status, resp = server.hello("hash-generic-1", tools)
    assert status == 200, resp

    token = server.mint_access_token()

    # 端末がまず1回取りに行く（空振り）。これで last_pull_at が記録される。
    # これが無いと、受付が「端末が取りに来ていない」と判断して仕事を積まないため、
    # 道具の呼び出しと最初の取りに行きの競争に負けたときだけ落ちる
    # （手元では通り、混み合った CI で落ちる＝2026-11-30 に #5865 で実際に踏んだ）。
    status, pulled = server.pull()
    assert status == 200, pulled
    assert pulled["jobs"] == []
    outcome: dict[str, Any] = {}

    def call_tool():
        outcome["status"], outcome["resp"] = server.mcp_call(
            "tools/call", {"name": "recent_sms", "arguments": {"days": 7}}, token=token
        )

    th = threading.Thread(target=call_tool)
    th.start()

    deadline = time.monotonic() + 5
    job = None
    while time.monotonic() < deadline:
        status, pulled = server.pull()
        assert status == 200, pulled
        if pulled["jobs"]:
            job = pulled["jobs"][0]
            break
    assert job is not None, "job was not queued in time"
    assert job["kind"] == "tool"
    assert job["name"] == "recent_sms"
    assert job["arguments"] == {"days": 7}

    device_data = {"total": 3, "known": [], "check": [], "notice": [], "text": "直近7日の受信SMS: 合計3件"}
    status, result = server.result(job["id"], ok=True, data=device_data)
    assert status == 200, result

    th.join(timeout=5)
    assert outcome["status"] == 200
    tool_result = outcome["resp"]["result"]
    assert tool_result["isError"] is False
    assert tool_result["content"][0]["text"] == "直近7日の受信SMS: 合計3件"


def test_tool_call_generic_dispatch_falls_back_to_raw_json_without_text(server: Server):
    """端末の答えに text が無ければ、受け取った中身をそのまま文字にして
    答える（表示が崩れても黙って握りつぶさない＝正直さを優先する）。"""
    tools = [_sample_tool_decl("recent_sms", title="Recent SMS", description="recent sms")]
    status, resp = server.hello("hash-generic-2", tools)
    assert status == 200, resp

    token = server.mint_access_token()

    # 端末がまず1回取りに行く（空振り）。これで last_pull_at が記録される。
    # これが無いと、受付が「端末が取りに来ていない」と判断して仕事を積まないため、
    # 道具の呼び出しと最初の取りに行きの競争に負けたときだけ落ちる
    # （手元では通り、混み合った CI で落ちる＝2026-11-30 に #5865 で実際に踏んだ）。
    status, pulled = server.pull()
    assert status == 200, pulled
    assert pulled["jobs"] == []
    outcome: dict[str, Any] = {}

    def call_tool():
        outcome["status"], outcome["resp"] = server.mcp_call(
            "tools/call", {"name": "recent_sms", "arguments": {}}, token=token
        )

    th = threading.Thread(target=call_tool)
    th.start()

    deadline = time.monotonic() + 5
    job = None
    while time.monotonic() < deadline:
        status, pulled = server.pull()
        assert status == 200, pulled
        if pulled["jobs"]:
            job = pulled["jobs"][0]
            break
    assert job is not None, "job was not queued in time"

    device_data = {"total": 0, "known": [], "check": [], "notice": []}
    status, result = server.result(job["id"], ok=True, data=device_data)
    assert status == 200, result

    th.join(timeout=5)
    assert outcome["status"] == 200
    tool_result = outcome["resp"]["result"]
    assert tool_result["isError"] is False
    assert tool_result["content"][0]["text"] == json.dumps(device_data, ensure_ascii=False)


def test_tool_call_generic_dispatch_still_rejects_unknown_name(server: Server):
    """G10: 汎用の振り分けを足しても、写しに無い名前は従来どおり拒否され、
    端末の行列には一切積まれない（D15が壊れていないことの直接確認）。"""
    tools = [_sample_tool_decl("recent_sms", title="Recent SMS", description="recent sms")]
    status, resp = server.hello("hash-generic-3", tools)
    assert status == 200, resp

    token = server.mint_access_token()
    status, mcp_resp = server.mcp_call(
        "tools/call", {"name": "send_sms", "arguments": {}}, token=token
    )
    assert status == 200, mcp_resp
    result = mcp_resp["result"]
    assert result["isError"] is True
    assert "端末が申告していません" in result["content"][0]["text"]

    status, h = server.health()
    assert status == 200, h
    assert h["queue_depth"] == 0


def test_set_passphrase_from_env_sets_and_verifies(tmp_path):
    """配備が人の手を借りずに合言葉を設定できる（ADR-1094）。

    環境変数 SECRETARY_PASSPHRASE から設定し、置き場にはハッシュだけが
    600 で置かれ、同じ値で照合が通り、違う値では通らないことを見る。
    """
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    env = dict(os.environ)
    env["SECRETARY_DATA_DIR"] = str(data_dir)
    env["SECRETARY_PASSPHRASE"] = "pass-for-test-1234"
    env["PYTHONPATH"] = str(BACKEND_DIR)
    proc = subprocess.run(
        [sys.executable, "-m", "app.ops.phone_secretary.oauth", "set-passphrase", "--from-env"],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    # 値そのものは出力に出さない
    assert "pass-for-test-1234" not in proc.stdout
    assert "pass-for-test-1234" not in proc.stderr

    hash_file = data_dir / "passphrase.hash"
    assert hash_file.exists()
    assert oct(hash_file.stat().st_mode & 0o777) == "0o600"
    saved = hash_file.read_text(encoding="utf-8")
    assert "pass-for-test-1234" not in saved  # 平文は保存しない

    verify = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.ops.phone_secretary import oauth;"
            "print(oauth.has_passphrase(),"
            "oauth.verify_passphrase('pass-for-test-1234'),"
            "oauth.verify_passphrase('wrong-value'))",
        ],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert verify.returncode == 0, verify.stderr
    assert verify.stdout.strip() == "True True False"


def test_set_passphrase_from_env_refuses_empty(tmp_path):
    """秘密が未登録（空）のときは設定せずに終了コード1で止まる。

    配備側はこの段を continue-on-error で囲んでおり、ここで黙って
    空の合言葉を置くと「誰でも通る認可画面」になるため、必ず拒否する。
    """
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    env = dict(os.environ)
    env["SECRETARY_DATA_DIR"] = str(data_dir)
    env["SECRETARY_PASSPHRASE"] = ""
    env["PYTHONPATH"] = str(BACKEND_DIR)
    proc = subprocess.run(
        [sys.executable, "-m", "app.ops.phone_secretary.oauth", "set-passphrase", "--from-env"],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 1
    assert "SECRETARY_PASSPHRASE" in proc.stderr
    assert not (data_dir / "passphrase.hash").exists()


def test_prefix_from_env_is_used_and_persisted(tmp_path):
    """経路名を環境変数から渡せる（ADR-1094）。

    経路名は秘密の通り道なので、容器の中で自動生成すると値を知るために VPS に
    入る必要が生じる（端末の接続設定に同じ値が要る）。配備が GitHub の秘密から
    渡せることと、置き場にも書かれて容器を作り直しても同じ経路名で復帰できることを見る。
    """
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    env = dict(os.environ)
    env["SECRETARY_DATA_DIR"] = str(data_dir)
    env["SECRETARY_PUBLIC_BASE"] = "https://example.test"
    env["SECRETARY_PREFIX"] = "abcdefghij1234567890"
    env["PYTHONPATH"] = str(BACKEND_DIR)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.ops.phone_secretary import server;"
            "print(server.PREFIX);"
            "print(server.PATH_FILE.read_text(encoding='utf-8').strip())",
        ],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    used, persisted = proc.stdout.strip().splitlines()[:2]
    assert used == "abcdefghij1234567890"
    assert persisted == "abcdefghij1234567890"


def test_prefix_from_env_rejects_bad_shape(tmp_path):
    """形が不正な経路名は使わない（経路が壊れて全部 404 になるのを防ぐ）。"""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    env = dict(os.environ)
    env["SECRETARY_DATA_DIR"] = str(data_dir)
    env["SECRETARY_PUBLIC_BASE"] = "https://example.test"
    env["SECRETARY_PREFIX"] = "bad/one"
    env["PYTHONPATH"] = str(BACKEND_DIR)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.ops.phone_secretary import server; print(server.PREFIX)",
        ],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() != "bad/one"
    assert "SECRETARY_PREFIX" in proc.stderr


# ---------------------------------------------------------------------------
# 8. 便B（ADR-1094 危ない操作だけ人が端末で許可を押すまで実行しない）
#
# 強制そのもの（印を見て実行を止める）は端末（Java）側の実装なので、ここで
# 確かめるのは受付側の二重の防壁の挙動だけ:
#   - requires_human な道具の仕事票に「残り秒数」「誰の依頼か」が入ること
#   - SECRETARY_HUMAN_WAIT の時間内に答えが来なければ、脳に正直に
#     「人が許可しませんでした」と返すこと（実行された記録は無い）
#   - 「拒否」の答えは待たずに即座に返ること
#   - requires_human=false の道具は従来通り（SECRETARY_TOOL_WAIT・印無し）
#   - SECRETARY_HUMAN_WAIT が未設定なら、待たずに理由が分かるエラーを返すこと
# ---------------------------------------------------------------------------


def test_human_required_tool_job_carries_expiry_and_client_name(tmp_path):
    """F: 印の付いた仕事票の受け渡し。expires_in_seconds と client_name が

    仕事票の arguments に入り、内部項目 expires_at は線に出ない（便Aの期限の
    一本化と同じ作法）。client_name は tools/call に使われた OAuth クライアント
    の名乗り（register_client の既定 "test-client"）。
    """
    srv = _make_server(tmp_path, SECRETARY_HUMAN_WAIT="5")
    try:
        tools = [_sample_tool_decl("label_caller", requires_human=True)]
        status, resp = srv.hello("hash-human", tools)
        assert status == 200, resp

        token = srv.mint_access_token()
        status, pulled = srv.pull()
        assert status == 200 and pulled["jobs"] == []

        outcome: dict[str, Any] = {}

        def call_tool():
            outcome["status"], outcome["resp"] = srv.mcp_call(
                "tools/call",
                {"name": "label_caller", "arguments": {"id": "c_1", "label": "important"}},
                token=token,
            )

        th = threading.Thread(target=call_tool)
        th.start()

        deadline = time.monotonic() + 5
        job = None
        while time.monotonic() < deadline:
            status, pulled = srv.pull()
            assert status == 200, pulled
            if pulled["jobs"]:
                job = pulled["jobs"][0]
                break
        assert job is not None, "job was not queued in time"
        assert job["kind"] == "tool"
        assert job["name"] == "label_caller"
        assert "expires_at" not in job, job
        expires_in = job["arguments"]["expires_in_seconds"]
        assert 3 <= expires_in <= 5, job
        assert job["arguments"]["client_name"] == "test-client", job

        status, result = srv.result(job["id"], ok=True, data={})
        assert status == 200, result
        th.join(timeout=5)
        assert outcome["status"] == 200
        tool_result = outcome["resp"]["result"]
        assert tool_result["isError"] is False
        assert "ラベルを更新しました" in tool_result["content"][0]["text"]
    finally:
        srv.proc.terminate()
        srv.proc.wait(timeout=5)


def test_human_required_tool_times_out_without_approval(tmp_path):
    """F7: 待ち時間が設定どおり。SECRETARY_HUMAN_WAIT の秒数で、実行された

    記録を残さず「人が許可しませんでした」が脳に返る（黙って実行しない・
    成功と答えない）。
    """
    srv = _make_server(tmp_path, SECRETARY_HUMAN_WAIT="1")
    try:
        tools = [_sample_tool_decl("label_caller", requires_human=True)]
        status, resp = srv.hello("hash-human-timeout", tools)
        assert status == 200, resp

        token = srv.mint_access_token()
        # 端末が生きている体にする（_device_stale 判定）。この仕事票自体は
        # 誰も取りに来ない＝人待ちが時間切れになる状況を作る。
        status, pulled = srv.pull()
        assert status == 200 and pulled["jobs"] == []

        started = time.monotonic()
        status, resp = srv.mcp_call(
            "tools/call",
            {"name": "label_caller", "arguments": {"id": "c_1", "label": "important"}},
            token=token,
        )
        elapsed = time.monotonic() - started
        assert status == 200, resp
        result = resp["result"]
        assert result["isError"] is True
        assert "人が許可しませんでした" in result["content"][0]["text"]
        # SECRETARY_HUMAN_WAIT=1秒の近傍で返ること（SECRETARY_TOOL_WAIT=2秒
        # を使っていないこと）。
        assert 0.9 <= elapsed <= 3.0, f"elapsed={elapsed}"

        status, h = srv.health()
        assert status == 200, h
        assert h["queue_depth"] == 0
    finally:
        srv.proc.terminate()
        srv.proc.wait(timeout=5)


def test_human_required_tool_deny_returns_immediately(tmp_path):
    """F3: 拒否は待たずに返る。SECRETARY_HUMAN_WAIT を長く設定しても、

    device/result に ok=false（拒否）が届いた時点で即座に脳へ返る
    （端末のToolApprovalActivityが拒否ボタンでdevice/resultへ直接送る形を
    受付側から演じる）。
    """
    srv = _make_server(tmp_path, SECRETARY_HUMAN_WAIT="30")
    try:
        tools = [_sample_tool_decl("label_caller", requires_human=True)]
        status, resp = srv.hello("hash-human-deny", tools)
        assert status == 200, resp

        token = srv.mint_access_token()
        status, pulled = srv.pull()
        assert status == 200 and pulled["jobs"] == []

        outcome: dict[str, Any] = {}

        def call_tool():
            outcome["status"], outcome["resp"] = srv.mcp_call(
                "tools/call",
                {"name": "label_caller", "arguments": {"id": "c_1", "label": "important"}},
                token=token,
            )

        th = threading.Thread(target=call_tool)
        started = time.monotonic()
        th.start()

        deadline = time.monotonic() + 5
        job = None
        while time.monotonic() < deadline:
            status, pulled = srv.pull()
            assert status == 200, pulled
            if pulled["jobs"]:
                job = pulled["jobs"][0]
                break
        assert job is not None, "job was not queued in time"

        status, result = srv.result(job["id"], ok=False, error="人が許可しませんでした（拒否）。")
        assert status == 200, result

        th.join(timeout=5)
        elapsed = time.monotonic() - started
        assert outcome["status"] == 200
        tool_result = outcome["resp"]["result"]
        assert tool_result["isError"] is True
        assert "拒否" in tool_result["content"][0]["text"]
        # SECRETARY_HUMAN_WAIT=30秒を待たずに返っていること。
        assert elapsed < 5.0, f"elapsed={elapsed}"
    finally:
        srv.proc.terminate()
        srv.proc.wait(timeout=5)


def test_non_dangerous_tool_bypasses_human_wait(tmp_path):
    """F5: 危なくない道具（requires_human=false）は素通り。SECRETARY_HUMAN_WAIT

    を長く設定しても使われず、仕事票に expires_in_seconds・client_name が
    入らない（従来どおり SECRETARY_TOOL_WAIT・印無しのまま）。
    """
    srv = _make_server(tmp_path, SECRETARY_HUMAN_WAIT="30")
    try:
        tools = [_sample_tool_decl("label_caller", requires_human=False)]
        status, resp = srv.hello("hash-human-bypass", tools)
        assert status == 200, resp

        token = srv.mint_access_token()
        status, pulled = srv.pull()
        assert status == 200 and pulled["jobs"] == []

        outcome: dict[str, Any] = {}

        def call_tool():
            outcome["status"], outcome["resp"] = srv.mcp_call(
                "tools/call",
                {"name": "label_caller", "arguments": {"id": "c_1", "label": "important"}},
                token=token,
            )

        th = threading.Thread(target=call_tool)
        started = time.monotonic()
        th.start()

        deadline = time.monotonic() + 5
        job = None
        while time.monotonic() < deadline:
            status, pulled = srv.pull()
            assert status == 200, pulled
            if pulled["jobs"]:
                job = pulled["jobs"][0]
                break
        assert job is not None, "job was not queued in time"
        assert "expires_in_seconds" not in job["arguments"], job
        assert "client_name" not in job["arguments"], job

        status, result = srv.result(job["id"], ok=True, data={})
        assert status == 200, result
        th.join(timeout=5)
        elapsed = time.monotonic() - started
        assert outcome["status"] == 200
        assert outcome["resp"]["result"]["isError"] is False
        # SECRETARY_HUMAN_WAIT=30秒どころかSECRETARY_TOOL_WAIT=2秒も待たない
        # （道具を取りに行った直後に答えている）こと。
        assert elapsed < 5.0, f"elapsed={elapsed}"
    finally:
        srv.proc.terminate()
        srv.proc.wait(timeout=5)


def test_human_wait_unset_returns_clear_error_without_waiting(server: Server):
    """SECRETARY_HUMAN_WAIT が未設定（既定値で埋めない＝PO の決まり

    「ハードコード禁止」）なら、待たずに理由が分かるエラーを返す。既存の
    `server` fixture は SECRETARY_HUMAN_WAIT を設定しない（_make_server が
    SECRETARY_* を一度全部消してから明示した項目だけ入れるため）。
    """
    tools = [_sample_tool_decl("label_caller", requires_human=True)]
    status, resp = server.hello("hash-human-unset", tools)
    assert status == 200, resp

    token = server.mint_access_token()
    status, pulled = server.pull()
    assert status == 200 and pulled["jobs"] == []

    started = time.monotonic()
    status, resp = server.mcp_call(
        "tools/call",
        {"name": "label_caller", "arguments": {"id": "c_1", "label": "important"}},
        token=token,
    )
    elapsed = time.monotonic() - started
    assert status == 200, resp
    result = resp["result"]
    assert result["isError"] is True
    assert "SECRETARY_HUMAN_WAIT" in result["content"][0]["text"]
    assert "未設定" in result["content"][0]["text"]
    assert elapsed < 1.0, f"elapsed={elapsed}"

    status, h = server.health()
    assert status == 200, h
    assert h["queue_depth"] == 0
