#!/usr/bin/env python3
"""ops-relay: 監視のサーバー（prod2）の「中継」。

保守 API から件を 1 件ずつ受け取り、守衛（便 G3）を前半・後半の 2 段で起こし、
結果を Discord に出す。AI ではない。Python 標準のものだけで動く（カード D1）。

正本の設計: docs/handoff/ai-ops-247/guard-placement-design.md §3
カード: docs/handoff/ai-ops-247/card-guard-g2.md §2
鍵（守衛の鍵・webhook）の値は、記録にも Discord にもつなぎ口の返事にも出さない。
"""

from __future__ import annotations

import http.server
import json
import os
import pwd
import re
import secrets
import socket
import socketserver
import struct
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid

API_BASE = "https://api.salesanchor.jp/api/v1/ops/guard"
KEY_DIR = "/home/ops-relay"
TOKEN_FILE = "guard-token"
WEBHOOK_FILE = "discord-webhook"
STATE_DIR = "/var/lib/ops-relay"
SOCK = "/run/ops-relay/guard.sock"
SOCK_GROUP = "ops-guard-sock"
ALLOWED_USER = "ops-agent"

POLL_SEC = 30
STAGE_LIMIT_SEC = 600
REPORT_WAIT_SEC = 600
WAKER_FRESH_SEC = 120
PLAYBOOK_EVERY_SEC = 86400
HTTP_TIMEOUT_SEC = 15

REPO = "shingo-ops/salesanchor"
PLAYBOOK_PATH = "docs/ai-agents/ops-incident-agent.md"
GITHUB_API = "https://api.github.com"
RAW_BASE = "https://raw.githubusercontent.com"

MAX_BODY = 65536
DISCORD_MAX = 1900

# 道具の名 -> (許す段, method, 取り次ぎ先の道（{id} は手持ちの件）, args の種類)
TOOLS: dict[str, tuple[frozenset[str], str, str, str]] = {
    "read_incident": (frozenset({"first", "second"}), "GET", "/incidents/{id}", "empty"),
    "investigate": (frozenset({"first"}), "POST", "/incidents/{id}/investigate", "body"),
    "read_report": (frozenset({"second"}), "GET", "/incidents/{id}/report", "empty"),
    "write_summary": (frozenset({"first", "second"}), "POST", "/incidents/{id}/summary", "body"),
}

_SK_ANT = re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}")
_BOT_KEY = re.compile(r"[A-Za-z0-9_-]{24,}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,}")
_SHA = re.compile(r"^[0-9a-f]{40}$")
_JOB_DONE = re.compile(r"^/job/([0-9a-f]{16})/done$")
_TOOL = re.compile(r"^/tool/([A-Za-z0-9_]{1,40})$")


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D401
        return None


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def default_http(method, url, headers, body, timeout=HTTP_TIMEOUT_SEC):
    """(状態コード, 本文のバイト列) を返す。4xx・5xx も返す。届かない時は例外（文は記録しない）。"""
    hdrs = {"User-Agent": "ops-relay"}
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=body, method=method, headers=hdrs)
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            return resp.status, resp.read(1 << 20)
    except urllib.error.HTTPError as exc:
        try:
            data = exc.read(1 << 20)
        except Exception:  # noqa: BLE001
            data = b""
        return exc.code, data


class Relay:
    def __init__(
        self,
        api_base,
        token,
        webhook,
        state_dir,
        clock=time.monotonic,
        http=default_http,
        github_api=GITHUB_API,
        raw_base=RAW_BASE,
        repo=REPO,
    ):
        self.api_base = api_base.rstrip("/")
        self.token = token
        self.webhook = webhook
        self.state_dir = state_dir
        self.clock = clock
        self.http = http
        self.github_api = github_api.rstrip("/")
        self.raw_base = raw_base.rstrip("/")
        self.repo = repo
        self.lock = threading.Lock()
        # 手持ちの件
        self.current: dict | None = None
        self.phase = "idle"  # idle | first | waiting | second
        self.stage: dict | None = None
        self.investigated = False
        self.summary_note: str | None = None
        self.wait_start = 0.0
        # 理由の記憶・起こし役・指示書
        self.last_reason = "none"
        self.waker_at: float | None = None
        self.playbook_at: float | None = None
        self.playbook_failed = False

    # ---------- 外への呼び出し ----------

    def discord(self, text: str) -> None:
        body = json.dumps(
            {"content": text[:DISCORD_MAX], "allowed_mentions": {"parse": []}}, ensure_ascii=False
        ).encode()
        try:
            status, _ = self.http("POST", self.webhook, {"Content-Type": "application/json"}, body)
        except Exception as exc:  # noqa: BLE001 - 種類の名だけ（文に URL が入るため）
            log(f"discord post failed type={type(exc).__name__}")
            return
        if not 200 <= status < 300:
            log(f"discord post failed status={status}")

    def api(self, method: str, path: str, body=None):
        """(状態コード, 本文のバイト列)。届かないときは (None, None)。"""
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode()
            headers["Content-Type"] = "application/json"
        try:
            return self.http(method, self.api_base + path, headers, data)
        except Exception as exc:  # noqa: BLE001
            log(f"api call failed type={type(exc).__name__}")
            return None, None

    @staticmethod
    def _json(raw):
        try:
            return json.loads(raw) if raw else None
        except (ValueError, TypeError):
            return None

    # ---------- 状態の小道具 ----------

    def _current_path(self) -> str:
        return os.path.join(self.state_dir, "current")

    def _write_atomic(self, path: str, data: bytes, mode: int) -> None:
        d = os.path.dirname(path)
        fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp.")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.chmod(tmp, mode)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def _new_stage(self, kind: str) -> None:
        self.stage = {
            "job_id": secrets.token_hex(8),
            "stage": kind,
            "started": self.clock(),
            "served": False,
            "done": False,
        }
        self.phase = kind

    def _release(self) -> None:
        self.current = None
        self.phase = "idle"
        self.stage = None
        self.investigated = False
        self.summary_note = None
        try:
            os.unlink(self._current_path())
        except FileNotFoundError:
            pass
        except OSError as exc:
            log(f"current unlink failed type={type(exc).__name__}")

    def _iid8(self) -> str:
        return str((self.current or {}).get("id", ""))[:8]

    def _no_summary_text(self, suffix: str = "") -> str:
        return f"守衛がまとめを書かずに終わった件{suffix}（件 {self._iid8()}）"

    def _summary_text(self) -> str:
        inc = self.current or {}
        head = f"【守衛のまとめ】{inc.get('alertname', '?')}（{inc.get('severity', '?')}・件 {self._iid8()}）"
        return f"{head}\n{self.summary_note}"

    def _no_summary_notice(self, suffix: str = "") -> None:
        self.discord(self._no_summary_text(suffix))

    def _post_summary(self) -> None:
        self.discord(self._summary_text())

    def _reason(self, reason: str) -> None:
        if reason == "none":
            self.last_reason = "none"
            return
        if reason != self.last_reason:
            self.last_reason = reason
            self.discord(f"【守衛】件を受け取れていません（理由: {reason}）")

    # ---------- 起動・指示書 ----------

    def startup(self) -> None:
        try:
            with open(self._current_path(), encoding="utf-8") as f:
                left = f.read().strip()
        except FileNotFoundError:
            left = None
        except OSError as exc:
            log(f"current read failed type={type(exc).__name__}")
            left = None
        if left is not None:
            self.current = {"id": left}
            self._no_summary_notice("（中継の再起動）")
            self._release()
        self.refresh_playbook()

    def refresh_playbook(self) -> None:
        self.playbook_at = self.clock()
        try:
            status, raw = self.http(
                "GET",
                f"{self.github_api}/repos/{self.repo}/commits/main",
                {"Accept": "application/vnd.github+json"},
                None,
            )
            if status != 200:
                raise ValueError("commit status")
            sha = (self._json(raw) or {}).get("sha")
            if not isinstance(sha, str) or not _SHA.match(sha):
                raise ValueError("sha shape")
            status, body = self.http("GET", f"{self.raw_base}/{self.repo}/{sha}/{PLAYBOOK_PATH}", {}, None)
            if status != 200 or not body:
                raise ValueError("raw status")
            d = os.path.join(self.state_dir, "playbook")
            os.makedirs(d, mode=0o755, exist_ok=True)
            os.chmod(d, 0o755)
            self._write_atomic(os.path.join(d, "ops-incident-agent.md"), body, 0o644)
            self._write_atomic(os.path.join(d, "VERSION"), (sha + "\n").encode(), 0o644)
            self.playbook_failed = False
        except Exception as exc:  # noqa: BLE001
            log(f"playbook refresh failed type={type(exc).__name__}")
            if not self.playbook_failed:
                self.playbook_failed = True
                self.discord("指示書を新しくできなかった（前の控えのまま）")

    def _playbook_version(self) -> str:
        try:
            with open(os.path.join(self.state_dir, "playbook", "VERSION"), encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return ""

    # ---------- 30 秒ごとの本体 ----------

    def tick(self) -> None:
        now = self.clock()
        if self.playbook_at is not None and now - self.playbook_at >= PLAYBOOK_EVERY_SEC:
            self.refresh_playbook()
        with self.lock:
            phase = self.phase
        if phase == "idle":
            self._tick_idle(now)
        elif phase == "first":
            self._tick_first(now)
        elif phase == "waiting":
            self._tick_waiting(now)
        elif phase == "second":
            self._tick_second(now)

    def _stage_over(self, now: float) -> bool:
        with self.lock:
            st = self.stage
            return bool(st) and (st["done"] or now - st["started"] >= STAGE_LIMIT_SEC)

    def _tick_idle(self, now: float) -> None:
        with self.lock:
            fresh = self.waker_at is not None and now - self.waker_at <= WAKER_FRESH_SEC
        if not fresh:
            self._reason("no_waker")
            return
        status, raw = self.api("POST", "/take")
        if status in (401, 403):
            self._reason("auth")
            return
        data = self._json(raw) if status == 200 else None
        if not isinstance(data, dict):
            self._reason("api_error")
            return
        inc = data.get("incident")
        if isinstance(inc, dict):
            try:
                iid = str(uuid.UUID(str(inc.get("id"))))
            except ValueError:
                self._reason("api_error")
                return
            inc = dict(inc, id=iid)
            try:
                self._write_atomic(self._current_path(), (iid + "\n").encode(), 0o644)
            except Exception as exc:  # noqa: BLE001 - 件は手持ちにして続ける（再起動の知らせだけが出ない）
                log(f"current write failed type={type(exc).__name__}")
            with self.lock:
                self.current = inc
                self.investigated = False
                self.summary_note = None
                self._new_stage("first")
            self.last_reason = "none"
            return
        reason = data.get("reason")
        if isinstance(reason, str) and re.fullmatch(r"[a-z_]{1,40}", reason):
            self._reason(reason)
        else:
            self._reason("api_error")

    def _tick_first(self, now: float) -> None:
        if not self._stage_over(now):
            return
        text = None
        with self.lock:
            if self.summary_note is not None:
                text = self._summary_text()
                self._release()
            elif self.investigated:
                self.phase = "waiting"
                self.stage = None
                self.wait_start = now
            else:
                text = self._no_summary_text()
                self._release()
        if text is not None:
            self.discord(text)

    def _tick_waiting(self, now: float) -> None:
        with self.lock:
            iid = self.current["id"]
            wait_start = self.wait_start
        status, _ = self.api("GET", f"/incidents/{iid}/report")
        if status == 200:
            self.last_reason = "none"
            with self.lock:
                self._new_stage("second")
            return
        if status in (401, 403):
            self._reason("auth")
        elif status != 404:
            self._reason("api_error")
        if now - wait_start >= REPORT_WAIT_SEC:
            with self.lock:
                self._new_stage("second")

    def _tick_second(self, now: float) -> None:
        if not self._stage_over(now):
            return
        with self.lock:
            text = self._summary_text() if self.summary_note is not None else self._no_summary_text()
            self._release()
        self.discord(text)

    # ---------- つなぎ口の口 ----------

    def touch_waker(self) -> None:
        with self.lock:
            self.waker_at = self.clock()

    def job(self):
        self.touch_waker()
        with self.lock:
            st = self.stage
            if not st or st["served"] or st["done"]:
                return 204, None
            st["served"] = True
            payload = {
                "job_id": st["job_id"],
                "incident_id": self.current["id"],
                "stage": st["stage"],
                "playbook_version": self._playbook_version(),
            }
        return 200, payload

    def done(self, job_id: str, exit_code) -> tuple[int, dict]:
        self.touch_waker()
        if isinstance(exit_code, bool) or not isinstance(exit_code, int):
            return 400, {"error": "bad_body"}
        with self.lock:
            st = self.stage
            if st and not st["done"] and st["job_id"] == job_id:
                st["done"] = True
                return 200, {"ok": True}
        return 409, {"error": "stale_job"}

    def _leaks(self, args) -> bool:
        text = json.dumps(args, ensure_ascii=False)
        if _SK_ANT.search(text) or _BOT_KEY.search(text):
            return True
        return any(v and v in text for v in (self.token, self.webhook))

    def tool(self, name: str, body) -> tuple[int, bytes]:
        self.touch_waker()

        def out(status, obj):
            return status, json.dumps(obj, ensure_ascii=False).encode()

        spec = TOOLS.get(name)
        job_id = body.get("job_id") if isinstance(body, dict) else None
        with self.lock:
            st = self.stage
            ok = bool(
                spec
                and st
                and not st["done"]
                and isinstance(job_id, str)
                and st["job_id"] == job_id
                and st["stage"] in spec[0]
                and self.current
            )
            iid = self.current["id"] if ok else None
            sid = st["job_id"] if ok else None
        if not ok:
            return out(403, {"error": "not_allowed"})
        _, method, path, kind = spec
        args = body.get("args", {})
        if kind == "empty":
            if args != {}:
                return out(400, {"error": "bad_args"})
            send = None
        else:
            if not isinstance(args, dict):
                return out(400, {"error": "bad_args"})
            if self._leaks(args):
                self.discord(f"鍵の形の文を止めた（件 {iid[:8]}）")
                return out(422, {"error": "secret_shape"})
            send = args
        status, raw = self.api(method, path.format(id=iid), send)
        if status is None:
            return out(502, {"error": "api_error"})
        if status == 200:
            with self.lock:
                if self.stage and self.stage["job_id"] == sid:
                    if name == "investigate":
                        self.investigated = True
                    elif name == "write_summary":
                        note = args.get("note")
                        self.summary_note = note if isinstance(note, str) else ""
        return status, raw or b"{}"


# ---------- つなぎ口（unix ソケット） ----------


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 10

    def log_message(self, format, *args):  # noqa: A002
        # 標準の記録は出さない。unix ソケットでは相手の番地が空の文字で、標準の記録が IndexError で落ちる（審査 v1 R2）。
        return

    def _peer_uid(self):
        try:
            _pid, uid, _gid = struct.unpack(
                "3i", self.connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
            )
            return uid
        except (OSError, struct.error):
            return None

    def _send(self, status: int, raw: bytes | None, kind: str, uid) -> None:
        self.send_response(status)
        self.send_header("Connection", "close")
        if status != 204:
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw or b"")))
        self.end_headers()
        if status != 204 and raw:
            self.wfile.write(raw)
        self.close_connection = True
        log(f"relay {self.command} {kind} {status} uid={uid}")

    def _send_obj(self, status, obj, kind, uid):
        self._send(status, None if obj is None else json.dumps(obj).encode(), kind, uid)

    def _read_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if n < 0 or n > MAX_BODY:
            return None
        try:
            return json.loads(self.rfile.read(n) or b"null")
        except ValueError:
            return None

    def _dispatch(self):
        relay: Relay = self.server.relay
        uid = self._peer_uid()
        if uid is None or uid != self.server.allowed_uid:
            self._send_obj(403, {"error": "forbidden"}, "-", uid)
            return
        path = self.path.split("?", 1)[0]
        m = self.command
        if m == "GET" and path == "/job":
            status, payload = relay.job()
            self._send_obj(status, payload, "/job", uid)
            return
        if m == "POST":
            dm = _JOB_DONE.match(path)
            if dm:
                body = self._read_json()
                if not isinstance(body, dict):
                    relay.touch_waker()
                    self._send_obj(400, {"error": "bad_body"}, "/job/done", uid)
                    return
                status, payload = relay.done(dm.group(1), body.get("exit_code"))
                self._send_obj(status, payload, "/job/done", uid)
                return
            tm = _TOOL.match(path)
            if tm:
                body = self._read_json()
                if not isinstance(body, dict):
                    relay.touch_waker()
                    self._send_obj(400, {"error": "bad_body"}, "/tool/?", uid)
                    return
                name = tm.group(1)
                status, raw = relay.tool(name, body)
                self._send(status, raw, f"/tool/{name if name in TOOLS else '?'}", uid)
                return
        self._send_obj(404, {"error": "not_found"}, "-", uid)

    def _other_method(self):
        uid = self._peer_uid()
        if uid is None or uid != self.server.allowed_uid:
            self._send_obj(403, {"error": "forbidden"}, "-", uid)
            return
        if self.command == "HEAD":
            self.send_response(404)
            self.send_header("Connection", "close")
            self.send_header("Content-Length", "0")
            self.end_headers()
            self.close_connection = True
            log(f"relay HEAD - 404 uid={uid}")
            return
        self._send_obj(404, {"error": "not_found"}, "-", uid)

    do_GET = do_POST = _dispatch
    do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _other_method


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def __init__(self, path, relay, allowed_uid, sock_group=None):
        self.relay = relay
        self.allowed_uid = allowed_uid
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        old = os.umask(0o117)
        try:
            super().__init__(path, Handler)
        finally:
            os.umask(old)
        if sock_group:
            import grp

            os.chown(path, -1, grp.getgrnam(sock_group).gr_gid)
        os.chmod(path, 0o660)


# ---------- 入口 ----------


def _read_key(name: str) -> str:
    with open(os.path.join(KEY_DIR, name), encoding="utf-8") as f:
        value = f.read().strip()
    if not value:
        raise SystemExit(f"key file empty: {name}")
    return value


def main() -> int:
    token = _read_key(TOKEN_FILE)
    webhook = _read_key(WEBHOOK_FILE)
    allowed_uid = pwd.getpwnam(ALLOWED_USER).pw_uid
    relay = Relay(API_BASE, token, webhook, STATE_DIR)
    server = Server(SOCK, relay, allowed_uid, SOCK_GROUP)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    relay.startup()
    stop = threading.Event()
    while not stop.wait(POLL_SEC):
        try:
            relay.tick()
        except Exception as exc:  # noqa: BLE001
            log(f"tick failed type={type(exc).__name__}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
