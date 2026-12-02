#!/usr/bin/env python3
"""relay_mcp: 守衛に中継の道具を渡す MCP（標準入出力・1 行 1 つの JSON-RPC）。Python 標準だけ。

起動: python3 -I relay_mcp.py <job_id> <first|second>
道具の名と段の正本: docs/handoff/ai-ops-247/card-guard-g2.md §2-3（中継 ops_relay.py の TOOLS と同じ）。
件の番号は持たない・受けない（中継が手持ちの件を使う）。
"""

from __future__ import annotations

import http.client
import json
import re
import socket
import sys

SOCK = "/run/ops-relay/guard.sock"
CALL_TIMEOUT_SEC = 30
PROTOCOL_VERSION = "2024-11-05"

_STR = {"type": "string", "minLength": 1}
_EMPTY = {"type": "object", "properties": {}, "additionalProperties": False}

TOOL_DEFS = {
    "read_incident": {
        "description": "手持ちの件を読む。",
        "inputSchema": _EMPTY,
    },
    "investigate": {
        "description": "調べを 1 回頼む（playbook は節の警報名、request は調べてほしいこと）。",
        "inputSchema": {
            "type": "object",
            "properties": {"playbook": _STR, "request": {"type": "string", "minLength": 1, "maxLength": 2000}},
            "required": ["playbook", "request"],
            "additionalProperties": False,
        },
    },
    "read_report": {
        "description": "調べの報告を読む。",
        "inputSchema": _EMPTY,
    },
    "write_summary": {
        "description": "まとめを書く。",
        "inputSchema": {
            "type": "object",
            "properties": {"note": {"type": "string", "minLength": 1, "maxLength": 2000}, "detail": {"type": "object"}},
            "required": ["note", "detail"],
            "additionalProperties": False,
        },
    },
}

STAGE_TOOLS = {
    "first": ("read_incident", "investigate", "write_summary"),
    "second": ("read_incident", "read_report", "write_summary"),
}

_JOB_RE = re.compile(r"^[0-9a-f]{16}$")


class _UnixConn(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float):
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self._path)
        self.sock = s


def _call_relay(sock_path: str, name: str, job_id: str, args) -> tuple[int, str]:
    conn = _UnixConn(sock_path, CALL_TIMEOUT_SEC)
    try:
        body = json.dumps({"job_id": job_id, "args": args}, ensure_ascii=False).encode()
        conn.request("POST", f"/tool/{name}", body=body, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8", errors="replace")
    finally:
        conn.close()


def handle(msg, job_id: str, stage: str, sock_path: str = SOCK):
    """1 つの JSON-RPC を処理して返事（辞書）か None（通知）を返す。"""
    if not isinstance(msg, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
    if "id" not in msg:
        return None
    rid = msg["id"]
    method = msg.get("method")
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "relay", "version": "1"},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        tools = [{"name": n, **TOOL_DEFS[n]} for n in STAGE_TOOLS[stage]]
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": tools}}
    if method == "tools/call":
        params = msg.get("params")
        params = params if isinstance(params, dict) else {}
        name = params.get("name")
        if name not in STAGE_TOOLS[stage]:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": "unknown tool"}}
        args = params.get("arguments")
        if args is None:
            args = {}
        try:
            status, text = _call_relay(sock_path, name, job_id, args)
        except Exception as exc:  # noqa: BLE001 - 種類の名だけ
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"content": [{"type": "text", "text": type(exc).__name__}], "isError": True},
            }
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"content": [{"type": "text", "text": text}], "isError": not (200 <= status < 300)},
        }
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "method not found"}}


def main(argv=None, stdin=None, stdout=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    if len(argv) != 2 or not _JOB_RE.match(argv[0]) or argv[1] not in STAGE_TOOLS:
        print("usage: relay_mcp.py <job_id 16hex> <first|second>", file=sys.stderr)
        return 2
    job_id, stage = argv
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = handle(msg, job_id, stage)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
