#!/usr/bin/env python3
"""ADR-1012 段階4 便4b: 起こす係（実行係だけ）。

prod1 の ubuntu の cron で毎分 1 回（flock -n で二重起動を防ぐ）。
保守 API の記録から「PO が許可した（approve）のに、まだ起こしていない件」を 1 回に 1 件だけ読み、
クラウドの実行係の routine を /fire で起こす。起こす前に wake の行を書き（予約。これが数えの 1 回）、
上限（1 時間 20 回・1 日 20 回）を超えるときは起こさず wake_skipped を書く。
動いた印と、起こさなかった・起こせなかった印を node_exporter の textfile に書き、
見張り AIWakeStale・AIWakeSkipped が Discord に知らせる。
python3 の標準ライブラリだけを使う。鍵は prod1 の .env から読み、画面にもログにも出さない。
設計: docs/handoff/ai-ops-247/card-stage4-bin4.md（§2 4b）
"""
from __future__ import annotations

import http.client
import json
import os
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone


def _int_env(name: str, default: int) -> int:
    return int(os.environ.get(name, str(default)))


API_BASE = os.environ.get("AI_WAKE_API_BASE", "https://app.salesanchor.jp/api/v1")
CONNECT_IP = os.environ.get("AI_WAKE_CONNECT_IP", "127.0.0.1")
ENV_FILE = os.environ.get("AI_WAKE_ENV_FILE", "/home/ubuntu/salesanchor/.env")
REPO_DIR = os.environ.get("AI_WAKE_REPO_DIR", "/home/ubuntu/salesanchor")
TEXTFILE_DIR = os.environ.get("AI_WAKE_TEXTFILE_DIR", "/home/ubuntu/node_exporter_textfile")
FIRE_BASE = os.environ.get("AI_WAKE_FIRE_BASE", "https://api.anthropic.com")
RUN_PROM = "ai_wake_run.prom"
SKIPPED_PROM = "ai_wake_skipped.prom"

HTTP_TIMEOUT = 15
FIRE_TIMEOUT = 30
LIMIT_PER_HOUR = _int_env("AI_WAKE_LIMIT_PER_HOUR", 20)
LIMIT_PER_DAY = _int_env("AI_WAKE_LIMIT_PER_DAY", 20)
MAX_TEXT = 8000
ROLE_NOTE = "role=execute"

OPS_KEY = "OPS_API_TOKEN"
CASE_KEY = "CASE_ADMIN_TOKEN"
FIRE_KEY = "AI_WAKE_EXECUTE_FIRE_TOKEN"
ROUTINE_KEY = "AI_WAKE_EXECUTE_ROUTINE_ID"

STEPS = ("approve", "wake", "wake_skipped", "wake_failed")
HANDLED_STEPS = ("wake", "wake_skipped", "wake_failed")


class ApiError(Exception):
    """保守 API が 200 以外を返した。文面に鍵と本文を入れない。"""


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """ホスト名（証明書の確かめと Host）は保ち、つなぐ先だけ connect_ip に固定する。"""

    def __init__(self, host: str, connect_ip: str, port: int, timeout: float):
        super().__init__(host, port=port, timeout=timeout, context=ssl.create_default_context())
        self._connect_ip = connect_ip
        self._ssl_ctx = ssl.create_default_context()

    def connect(self) -> None:
        sock = socket.create_connection((self._connect_ip, self.port), self.timeout)
        self.sock = self._ssl_ctx.wrap_socket(sock, server_hostname=self.host)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def parse_api_time(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def read_env_value(name: str, path: str | None = None, required: bool = True) -> str:
    """.env から name の値を読む。値は返すだけで、例外にも出さない。"""
    prefix = name + "="
    with open(path or ENV_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.startswith(prefix):
                continue
            value = line[len(prefix):].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            if value:
                return value
    if required:
        raise ValueError(f"{name} not found in env file")
    return ""


def api(method: str, path: str, token: str, body: dict | None = None) -> dict:
    u = urllib.parse.urlsplit(API_BASE)
    if u.scheme == "https":
        conn: http.client.HTTPConnection = PinnedHTTPSConnection(
            u.hostname or "", CONNECT_IP, u.port or 443, HTTP_TIMEOUT
        )
    elif u.scheme == "http":  # 試験場の代わりの API だけ
        conn = http.client.HTTPConnection(u.hostname or "", u.port or 80, timeout=HTTP_TIMEOUT)
    else:
        raise ValueError(f"unsupported scheme: {u.scheme}")
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    try:
        conn.request(method, u.path.rstrip("/") + path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
    finally:
        conn.close()
    if resp.status != 200:
        raise ApiError(f"{method} {path.split('?')[0]} -> HTTP {resp.status}")
    return json.loads(raw.decode("utf-8"))


def query(path: str, params: dict) -> str:
    return path + "?" + urllib.parse.urlencode(params)


def is_halted(token: str) -> bool:
    return bool(api("GET", "/ops/control", token).get("halt_all"))


def fire(token: str, routine_id: str, text: str) -> str:
    """/fire に送る。返すのは HTTP の数（文字）か "timeout"。証明書を確かめる普通の HTTPS。"""
    url = f"{FIRE_BASE}/v1/claude_code/routines/{urllib.parse.quote(routine_id, safe='')}/fire"
    req = urllib.request.Request(
        url,
        data=json.dumps({"text": text}).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": "Bearer " + token,
            "anthropic-beta": "experimental-cc-routine-2026-04-01",
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=FIRE_TIMEOUT) as resp:
            return str(resp.status)
    except urllib.error.HTTPError as e:
        return str(e.code)
    except (TimeoutError, socket.timeout):
        return "timeout"
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            return "timeout"
        return "0"
    except (OSError, ValueError, http.client.HTTPException):
        return "0"


def code_version() -> str:
    try:
        out = subprocess.run(
            ["git", "-C", REPO_DIR, "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "main"
    return out if out and all(c in "0123456789abcdef" for c in out) else "main"


def write_atomic(name: str, body: str) -> None:
    fd, tmp = tempfile.mkstemp(prefix=".ai_wake.", dir=TEXTFILE_DIR)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(body)
        os.chmod(tmp, 0o644)
        os.replace(tmp, os.path.join(TEXTFILE_DIR, name))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_run(halted: bool) -> None:
    write_atomic(
        RUN_PROM,
        "# HELP salesanchor_ai_wake_last_run_timestamp_seconds Last time ai_wake.py made progress.\n"
        "# TYPE salesanchor_ai_wake_last_run_timestamp_seconds gauge\n"
        f"salesanchor_ai_wake_last_run_timestamp_seconds {time.time():.0f}\n"
        "# HELP salesanchor_ai_wake_halted 1 when ops_control.halt_all stopped ai_wake.\n"
        "# TYPE salesanchor_ai_wake_halted gauge\n"
        f"salesanchor_ai_wake_halted {1 if halted else 0}\n",
    )


def write_skipped() -> None:
    write_atomic(
        SKIPPED_PROM,
        "# HELP salesanchor_ai_wake_skipped_timestamp_seconds Last time ai_wake.py did not wake (wake_skipped or wake_failed).\n"
        "# TYPE salesanchor_ai_wake_skipped_timestamp_seconds gauge\n"
        f"salesanchor_ai_wake_skipped_timestamp_seconds {time.time():.0f}\n",
    )


def detail_of(event: dict) -> dict:
    detail = event.get("detail") or {}
    if isinstance(detail, str):
        detail = json.loads(detail)
    return detail if isinstance(detail, dict) else {}


def round_of(event: dict) -> dict:
    r = detail_of(event).get("round")
    return r if isinstance(r, dict) else {}


def read_events(token: str, since: datetime) -> dict[str, list[dict]]:
    """同じ since で approve・wake・wake_skipped・wake_failed を 4 回読む。"""
    out: dict[str, list[dict]] = {}
    for step in STEPS:
        path = query(
            "/ops/events",
            {"kind": "ai", "round_step": step, "since": iso(since), "limit": 100},
        )
        out[step] = list(api("GET", path, token)["items"])
    return out


def count_wakes(wakes: list[dict], now: datetime) -> tuple[int, int]:
    """(1 日の数, 1 時間の数)。wake の行だけを数える。"""
    hour_ago = now - timedelta(hours=1)
    per_hour = sum(1 for e in wakes if parse_api_time(e["occurred_at"]) >= hour_ago)
    return len(wakes), per_hour


def pick_candidate(events: dict[str, list[dict]]) -> dict | None:
    """approve のうち、同じ件・同じ n の wake・wake_skipped・wake_failed が無いもの。古いものを 1 件。"""
    handled = set()
    for step in HANDLED_STEPS:
        for e in events[step]:
            handled.add((str(e.get("incident_id")), round_of(e).get("n")))
    pending = [
        e for e in events["approve"]
        if (str(e.get("incident_id")), round_of(e).get("n")) not in handled
    ]
    pending.sort(key=lambda e: (e.get("occurred_at") or "", str(e.get("id"))))
    return pending[0] if pending else None


def note_round(token: str, incident_id: str, step: str, n: int, note: str, reason: str | None = None) -> None:
    rnd: dict = {"step": step, "n": n, "at": iso(now_utc())}
    if reason:
        rnd["reason"] = reason
    api("POST", f"/ops/incidents/{incident_id}/events", token, {"kind": "ai", "note": note, "round": rnd})


def has_content(proposal) -> bool:
    if proposal is None:
        return False
    if isinstance(proposal, str):
        return proposal.strip() != ""
    if isinstance(proposal, (list, dict)):
        return len(proposal) > 0
    return True


def usable_proposal(reports: list[dict]):
    for r in reports:
        if r.get("kind") == "investigation" and r.get("status") == "reported" and has_content(r.get("proposal")):
            return r["proposal"]
    return None


def proposal_text(proposal) -> str:
    if isinstance(proposal, str):
        return proposal
    return json.dumps(proposal, ensure_ascii=False, indent=2)


def build_text(incident_id: str, po_note: str, proposal, version: str) -> str:
    return (
        f"件番号: {incident_id}\n"
        f"許可した PO の言葉: {po_note}\n"
        f"報告の proposal:\n{proposal_text(proposal)}\n"
        f"読むコードの版: {version}"
    )


def handle(token: str, cand: dict, events: dict[str, list[dict]], now: datetime, version: str) -> str:
    incident_id = str(cand["incident_id"])
    n = int(round_of(cand)["n"])
    day, hour = count_wakes(events["wake"], now)
    if hour >= LIMIT_PER_HOUR or day >= LIMIT_PER_DAY:
        note_round(token, incident_id, "wake_skipped", n, ROLE_NOTE, "limit")
        write_skipped()
        return "skipped_limit"
    case_token = read_env_value(CASE_KEY)
    reports = api("GET", f"/ops/case/{incident_id}/reports", case_token).get("items") or []
    proposal = usable_proposal(reports)
    if proposal is None:
        note_round(token, incident_id, "wake_skipped", n, ROLE_NOTE, "no_report")
        write_skipped()
        return "skipped_no_report"
    text = build_text(incident_id, str(detail_of(cand).get("note") or ""), proposal, version)
    if len(text) > MAX_TEXT:
        note_round(token, incident_id, "wake_skipped", n, ROLE_NOTE, "full")
        write_skipped()
        return "skipped_full"
    note_round(token, incident_id, "wake", n, ROLE_NOTE + " http=-")  # 失敗したらここで抜け、/fire は送らない
    code = fire(read_env_value(FIRE_KEY), read_env_value(ROUTINE_KEY), text)
    if code.isdigit() and 200 <= int(code) < 300:
        return "woke"
    try:
        note_round(token, incident_id, "wake_failed", n, f"{ROLE_NOTE} http={code}")
    except (ApiError, OSError, ValueError, http.client.HTTPException) as e:
        # wake の行があるので、次の回に同じ approve を起こさない。注記の失敗は型名だけ出す
        print(f"ai_wake note wake_failed failed: {type(e).__name__}", file=sys.stderr)
    write_skipped()
    return "wake_failed"


def fire_configured() -> bool:
    return bool(read_env_value(FIRE_KEY, required=False)) and bool(read_env_value(ROUTINE_KEY, required=False))


def main() -> int:
    version = code_version()
    stamp = now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        token = read_env_value(OPS_KEY)
        if is_halted(token):
            write_run(True)
            print(f"{stamp} ai_wake result=halted version={version}")
            return 0
        now = now_utc()
        events = read_events(token, now - timedelta(hours=24))
        cand = pick_candidate(events)
        if cand is None:
            result = "idle"
        elif not fire_configured():
            print(f"{stamp} ai_wake failed: fire not configured version={version}", file=sys.stderr)
            return 1
        else:
            result = handle(token, cand, events, now, version)
        write_run(False)
        print(f"{stamp} ai_wake result={result} version={version}")
        return 0
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, ApiError, http.client.HTTPException) as e:
        print(f"{stamp} ai_wake failed: {type(e).__name__}: {e} version={version}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
