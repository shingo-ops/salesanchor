"""ops-guard の試験（カード card-guard-g3.md §5 の G3-1〜G3-12）。

偽の中継（unix ソケットの http.server）と偽の claude（小さな Python の台本）で試す。
本物の claude・網・root は使わない。Linux で回る。
"""

from __future__ import annotations

import http.server
import json
import os
import re
import socketserver
import stat
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "ops-relay"))

import ops_guard_waker as W  # noqa: E402
import ops_relay  # noqa: E402
import relay_mcp as M  # noqa: E402

IID = "11111111-2222-3333-4444-555555555555"
JOB1 = "0123456789abcdef"
JOB2 = "fedcba9876543210"


def job(job_id=JOB1, stage="first", iid=IID):
    return {"job_id": job_id, "incident_id": iid, "stage": stage, "playbook_version": "a" * 40}


# ---------- 偽の中継 ----------


class FakeRelay:
    def __init__(self, path: str):
        self.path = path
        self.jobs: list[dict] = []
        self.gets = 0
        self.get_times: list[float] = []
        self.dones: list[tuple[str, dict, int]] = []
        self.tools: list[tuple[str, dict]] = []
        self.tool_status = 200
        self.done_status = 200
        self.lock = threading.Lock()
        relay = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n) or b"null") if n else None

            def _send(self, status, obj=None):
                raw = b"" if obj is None else json.dumps(obj).encode()
                self.send_response(status)
                self.send_header("Connection", "close")
                if status != 204:
                    self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                if status != 204:
                    self.wfile.write(raw)
                self.close_connection = True

            def do_GET(self):
                if self.path == "/job":
                    with relay.lock:
                        relay.gets += 1
                        relay.get_times.append(time.monotonic())
                        j = relay.jobs.pop(0) if relay.jobs else None
                    return self._send(204) if j is None else self._send(200, j)
                self._send(404, {})

            def do_POST(self):
                body = self._body()
                m = re.match(r"^/job/([0-9a-f]{16})/done$", self.path)
                if m:
                    with relay.lock:
                        relay.dones.append((m.group(1), body, relay.done_status))
                    return self._send(relay.done_status, {"ok": True})
                m = re.match(r"^/tool/([A-Za-z0-9_]+)$", self.path)
                if m:
                    with relay.lock:
                        relay.tools.append((m.group(1), body))
                    return self._send(relay.tool_status, {"ok": True})
                self._send(404, {})

        class S(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
            daemon_threads = True

        self.server = S(path, H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass


@pytest.fixture
def sockdir():
    d = tempfile.mkdtemp(dir="/tmp")
    yield d
    for f in os.listdir(d):
        try:
            os.unlink(os.path.join(d, f))
        except OSError:
            pass
    os.rmdir(d)


@pytest.fixture
def relay(sockdir):
    r = FakeRelay(os.path.join(sockdir, "r.sock"))
    yield r
    try:
        r.stop()
    except Exception:  # noqa: BLE001
        pass


# ---------- 偽の claude ----------

FAKE = textwrap.dedent(
    """\
    #!{py}
    import json, os, subprocess, sys, time
    cfg = json.load(open(os.environ["FAKE_CLAUDE_CFG"]))
    argv = sys.argv[1:]
    rec = {{"argv": argv, "cwd": os.getcwd()}}
    if "--mcp-config" in argv:
        p = argv[argv.index("--mcp-config") + 1]
        try:
            rec["mcp_text"] = open(p).read()
            rec["mcp_mode"] = oct(os.stat(p).st_mode & 0o777)
        except OSError:
            pass
    with open(cfg["record"], "a") as f:
        f.write(json.dumps(rec) + "\\n")
    def out(o):
        sys.stdout.write(json.dumps(o) + "\\n"); sys.stdout.flush()
    mode = cfg.get("mode", "ok")
    if mode != "noinit":
        out({{"type": "system", "subtype": "init", "tools": cfg["tools"]}})
    if cfg.get("child"):
        c = subprocess.Popen(["sleep", "600"])
        open(cfg["child"], "w").write(str(c.pid))
    if mode in ("sleep", "noinit"):
        time.sleep(600)
    out({{"type": "assistant", "message": {{"content": [{{"type": "text", "text": "SECRETTEXT"}},
        {{"type": "tool_use", "name": "mcp__relay__read_incident"}}]}}}})
    time.sleep(cfg.get("hold", 0))
    out({{"type": "result", "subtype": "success"}})
    if cfg.get("finished"):
        open(cfg["finished"], "w").write("1")
    sys.exit(cfg.get("rc", 0))
    """
)


class Fixture:
    def __init__(self, tmp: Path, monkeypatch, relay_path: str):
        self.tmp = tmp
        self.playbook = tmp / "playbook"
        self.playbook.mkdir()
        self.state = tmp / "state"
        self.record = tmp / "record.jsonl"
        self.cfg_path = tmp / "cfg.json"
        self.child = tmp / "child.pid"
        self.finished = tmp / "finished"
        self.claude = tmp / "claude"
        self.claude.write_text(FAKE.format(py=sys.executable))
        self.claude.chmod(0o755)
        self.relay_path = relay_path
        self.cfg = {"record": str(self.record), "tools": self.tools("first"), "child": str(self.child)}
        self.cfg["finished"] = str(self.finished)
        self.write_cfg()
        monkeypatch.setenv("FAKE_CLAUDE_CFG", str(self.cfg_path))

    @staticmethod
    def tools(stage):
        return sorted(W.expected_tools(stage))

    def write_cfg(self, **kw):
        self.cfg.update(kw)
        self.cfg_path.write_text(json.dumps(self.cfg))

    def runs(self):
        return self.record.read_text().splitlines() if self.record.exists() else []

    def waker(self, **kw):
        args = dict(
            relay_sock=self.relay_path,
            playbook_dir=str(self.playbook),
            state_dir=str(self.state),
            claude_bin=str(self.claude),
            settings="/etc/ops-guard/settings.json",
            relay_mcp="/opt/ops-guard/relay_mcp.py",
            idle_poll=0.05,
            busy_poll=0.1,
            ro_recheck=0.05,
            stage_limit=20,
            kill_grace=2,
            init_timeout=20,
            mem_every=0.05,
            tick=0.02,
            readonly_check=lambda: True,
            cgroup_dir=None,
        )
        args.update(kw)
        w = W.Waker(**args)
        w.startup()
        return w


@pytest.fixture
def fx(tmp_path, monkeypatch, relay):
    return Fixture(tmp_path, monkeypatch, relay.path)


def alive(pid: int) -> bool:
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


# ---------- G3-1 起こし方 ----------


def test_g3_1_launch(fx, relay):
    w = fx.waker()
    assert w.step() == w.idle_poll  # 204
    assert fx.runs() == []
    relay.jobs.append(job())
    w.step()
    runs = fx.runs()
    assert len(runs) == 1
    rec = json.loads(runs[0])
    mcp = str(fx.state / "mcp" / f"{JOB1}.json")
    argv = rec["argv"]
    assert argv[:-1] == [
        "-p", "--model", "opus", "--permission-mode", "dontAsk", "--tools", "Read", "--strict-mcp-config",
        "--mcp-config", mcp, "--settings", "/etc/ops-guard/settings.json", "--restricted",
        "--output-format", "stream-json", "--verbose",
    ]  # fmt: skip
    assert "前半" in argv[-1] and "write_summary" in argv[-1]
    assert os.path.realpath(rec["cwd"]) == os.path.realpath(fx.playbook)
    assert rec["mcp_mode"] == "0o600"
    assert json.loads(rec["mcp_text"]) == {
        "mcpServers": {"relay": {"command": "/usr/bin/python3", "args": ["-I", "/opt/ops-guard/relay_mcp.py", JOB1, "first"]}}
    }
    assert relay.dones == [(JOB1, {"exit_code": 0}, 200)]
    assert not os.path.exists(mcp)


def test_g3_1_second_stage_prompt(fx, relay):
    fx.write_cfg(tools=fx.tools("second"))
    w = fx.waker()
    relay.jobs.append(job(stage="second"))
    w.step()
    rec = json.loads(fx.runs()[0])
    assert "後半" in rec["argv"][-1]
    assert json.loads(rec["mcp_text"])["mcpServers"]["relay"]["args"][-1] == "second"
    assert relay.dones[0][1] == {"exit_code": 0}


# ---------- G3-2 道具の一覧の確かめ ----------


def test_g3_2_extra_tool_stops(fx, relay):
    fx.write_cfg(tools=fx.tools("first") + ["Bash"], mode="sleep")
    w = fx.waker()
    relay.jobs.append(job())
    t0 = time.monotonic()
    w.step()
    assert time.monotonic() - t0 < 5
    assert relay.dones[0][1] == {"exit_code": 125}


def test_g3_2_fast_exit_with_extra_tool_is_125(fx, relay):
    fx.write_cfg(tools=fx.tools("first") + ["Bash"])
    w = fx.waker()
    relay.jobs.append(job())
    w.step()
    assert relay.dones[0][1] == {"exit_code": 125}


def test_g3_2_no_init_stops(fx, relay):
    fx.write_cfg(mode="noinit")
    w = fx.waker(init_timeout=0.5)
    relay.jobs.append(job())
    t0 = time.monotonic()
    w.step()
    assert time.monotonic() - t0 < 5
    assert relay.dones[0][1] == {"exit_code": 125}


def test_g3_2_exact_tools_not_stopped(fx, relay):
    fx.write_cfg(hold=0.3)
    w = fx.waker()
    relay.jobs.append(job())
    w.step()
    assert relay.dones[0][1] == {"exit_code": 0}


def test_g3_2_real_exit_code_is_forwarded(fx, relay):
    fx.write_cfg(rc=3)
    w = fx.waker()
    relay.jobs.append(job())
    w.step()
    assert relay.dones[0][1] == {"exit_code": 3}


# ---------- G3-3 時間で止める ----------


def test_g3_3_timeout_kills_group(fx, relay):
    fx.write_cfg(mode="sleep")
    w = fx.waker(stage_limit=0.6)
    relay.jobs.append(job())
    w.step()
    assert relay.dones[0][1] == {"exit_code": 124}
    pid = int(fx.child.read_text())
    deadline = time.monotonic() + 3
    while alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not alive(pid)


def test_g3_3_limits_match_relay():
    assert W.STAGE_LIMIT_SEC == 540 < ops_relay.STAGE_LIMIT_SEC
    assert W.BUSY_POLL_SEC <= 30 and W.IDLE_POLL_SEC == 10


# ---------- G3-4 流している間も来る ----------


def test_g3_4_polls_while_busy_and_runs_pending(fx, relay):
    fx.write_cfg(hold=1.0)
    w = fx.waker()
    relay.jobs.append(job(JOB1))
    gets_before = relay.gets
    t = threading.Thread(target=lambda: (time.sleep(0.15), relay.jobs.append(job(JOB2))))
    t.start()
    w.step()
    t.join()
    assert relay.gets - gets_before >= 4
    gaps = [b - a for a, b in zip(relay.get_times, relay.get_times[1:])]
    assert max(gaps) < 0.1 * 3 + 0.3
    assert w.pending is not None and w.pending["job_id"] == JOB2
    w.step()  # 今の段の後に流れる
    assert [d[0] for d in relay.dones] == [JOB1, JOB2]
    assert len(fx.runs()) == 2


# ---------- G3-5 形の検査 ----------


@pytest.mark.parametrize(
    "bad",
    [
        job(iid="../x"),
        job(stage="third"),
        job(job_id="0123456789abcde"),
        {"job_id": JOB1},
    ],
)
def test_g3_5_shape(fx, relay, bad):
    w = fx.waker()
    relay.jobs.append(bad)
    assert w.step() == w.idle_poll
    assert fx.runs() == []
    assert relay.dones == []
    assert os.listdir(fx.state / "runs") == []
    assert os.listdir(fx.state / "mcp") == []


# ---------- G3-6 控えが読むだけでないとき ----------


def test_g3_6_not_readonly(fx, relay):
    flag = {"ro": False}
    w = fx.waker(readonly_check=lambda: flag["ro"])
    relay.jobs.append(job())
    for _ in range(3):
        assert w.step() == w.ro_recheck
    assert relay.gets == 0
    flag["ro"] = True
    w.step()
    assert relay.gets >= 1 and len(fx.runs()) == 1


def test_g3_6_not_readonly_right_before_stage(fx, relay):
    answers = iter([True, False])
    w = fx.waker(readonly_check=lambda: next(answers, False))
    relay.jobs.append(job())
    assert w.step() == w.ro_recheck
    assert fx.runs() == []
    assert relay.dones == [(JOB1, {"exit_code": 126}, 200)]


def test_g3_6_playbook_is_readonly_helper(tmp_path):
    assert W.playbook_is_readonly(str(tmp_path / "nope")) is False


# ---------- G3-12 中継に届かないとき ----------


def test_g3_12_relay_down_does_not_exit(fx, relay, capsys):
    relay.stop()
    w = fx.waker()
    capsys.readouterr()
    for _ in range(3):
        assert w.step() == w.idle_poll
    err = capsys.readouterr().err
    assert err.count("get_job failed type=") == 1


def test_g3_12_permission_error_and_recovery(fx, relay, monkeypatch, capsys):
    w = fx.waker()
    real = w._request

    def deny(*a, **k):
        raise PermissionError("x")

    monkeypatch.setattr(w, "_request", deny)
    capsys.readouterr()
    assert w.step() == w.idle_poll
    assert w.step() == w.idle_poll
    assert capsys.readouterr().err.count("get_job failed type=PermissionError") == 1
    monkeypatch.setattr(w, "_request", real)
    relay.jobs.append(job())
    w.step()
    assert len(relay.dones) == 1


def test_g3_12_bad_status_and_body(fx, relay, monkeypatch):
    w = fx.waker()
    monkeypatch.setattr(w, "_request", lambda *a, **k: (500, b""))
    assert w.step() == w.idle_poll
    monkeypatch.setattr(w, "_request", lambda *a, **k: (200, b"[1]"))
    assert w.step() == w.idle_poll
    monkeypatch.setattr(w, "_request", lambda *a, **k: (200, b"\xff\xfe"))
    assert w.step() == w.idle_poll


def test_g3_12_cannot_spawn_is_127(fx, relay):
    w = fx.waker(claude_bin=str(fx.tmp / "no-such-claude"))
    relay.jobs.append(job())
    w.step()
    assert relay.dones[0][1] == {"exit_code": 127}
    assert not os.path.exists(fx.state / "mcp" / f"{JOB1}.json")


def test_g3_12_relay_stops_mid_stage(fx, relay, capsys):
    fx.write_cfg(hold=0.8)
    w = fx.waker()
    relay.jobs.append(job())
    t = threading.Thread(target=lambda: (time.sleep(0.2), relay.stop()))
    t.start()
    capsys.readouterr()
    w.step()
    t.join()
    assert fx.finished.exists()  # claude は止まらず終わりまで動いた
    err = capsys.readouterr().err
    assert "done failed type=" in err
    assert not os.path.exists(fx.state / "mcp" / f"{JOB1}.json")


def test_g3_12_done_conflict_is_logged_not_retried(fx, relay, capsys):
    relay.done_status = 409
    w = fx.waker()
    relay.jobs.append(job())
    capsys.readouterr()
    w.step()
    assert len(relay.dones) == 1
    assert "done status=409" in capsys.readouterr().err


# ---------- G3-7 記録 ----------


def test_g3_7_records_and_journal(fx, relay, capsys):
    fx.write_cfg(hold=0.1)
    w = fx.waker()
    relay.jobs.append(job())
    capsys.readouterr()
    w.step()
    jsonl = fx.state / "runs" / f"{IID}-first.jsonl"
    assert stat.S_IMODE(os.stat(jsonl).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(fx.state / "runs" / f"{IID}-first.err").st_mode) == 0o600
    lines = [json.loads(x) for x in jsonl.read_text().splitlines()]
    assert [x["type"] for x in lines] == ["system", "assistant", "result"]
    err = capsys.readouterr().err
    end = [x for x in err.splitlines() if x.startswith("stage_end ")]
    assert len(end) == 1
    assert re.fullmatch(
        r"stage_end stage=first iid8=11111111 rc=0 sec=\d+ tool_calls=1 mem_max_mb=\d+ leftover=0", end[0]
    )
    assert "SECRETTEXT" not in err and IID not in err


def test_g3_7_prune(fx):
    w = fx.waker()
    runs = fx.state / "runs"
    old, fresh = runs / "old.jsonl", runs / "fresh.jsonl"
    old.write_text("x")
    fresh.write_text("x")
    now = time.time()
    os.utime(old, (now - 31 * 86400,) * 2)
    os.utime(fresh, (now - 29 * 86400,) * 2)
    w.prune()
    assert not old.exists() and fresh.exists()


def test_g3_7_prune_error_does_not_raise(fx, monkeypatch):
    w = fx.waker()

    real = os.listdir

    def boom(p):
        if str(p) == w.runs_dir:
            raise OSError("x")
        return real(p)

    monkeypatch.setattr(os, "listdir", boom)
    w.prune()
    w.prune()


def test_g3_7_prune_runs_every_24h(fx, relay):
    t = {"now": 1_000_000.0}
    w = fx.waker(clock=lambda: t["now"])
    calls = []
    w.prune = lambda: (calls.append(1), setattr(w, "_last_prune", t["now"]))
    w.step()
    assert calls == []
    t["now"] += 86401
    w.step()
    assert calls == [1]


def test_g3_7_startup_dir_modes(fx):
    fx.waker()
    for d in ("runs", "mcp"):
        assert stat.S_IMODE(os.stat(fx.state / d).st_mode) == 0o700


# ---------- 残りの処理（cgroup） ----------


def test_leftover_processes_are_killed(fx, relay, tmp_path, capsys):
    cg = tmp_path / "cg"
    cg.mkdir()
    sleeper = subprocess.Popen(["sleep", "600"], start_new_session=True)
    try:
        (cg / "cgroup.procs").write_text(f"{os.getpid()}\n{sleeper.pid}\n")
        (cg / "memory.current").write_text("52428800\n")
        w = fx.waker(cgroup_dir=str(cg))
        relay.jobs.append(job())
        capsys.readouterr()
        w.step()
        sleeper.wait(timeout=3)
        err = capsys.readouterr().err
        assert "leftover=1" in err and "mem_max_mb=50" in err
    finally:
        if sleeper.poll() is None:
            sleeper.kill()
            sleeper.wait()


# ---------- G3-8 中継の道具 ----------


def rpc(method, params=None, rid=1):
    m = {"jsonrpc": "2.0", "id": rid, "method": method}
    if params is not None:
        m["params"] = params
    return m


def test_g3_8_tool_lists_and_relay_table():
    for stage in ("first", "second"):
        names = {n for n, (stages, *_r) in ops_relay.TOOLS.items() if stage in stages}
        assert set(M.STAGE_TOOLS[stage]) == names
        assert set(W.STAGE_TOOLS[stage]) == names
    r = M.handle(rpc("tools/list"), JOB1, "first", "/nonexistent")
    assert [t["name"] for t in r["result"]["tools"]] == ["read_incident", "investigate", "write_summary"]
    r = M.handle(rpc("tools/list"), JOB1, "second", "/nonexistent")
    assert [t["name"] for t in r["result"]["tools"]] == ["read_incident", "read_report", "write_summary"]
    for t in r["result"]["tools"]:
        assert t["inputSchema"]["additionalProperties"] is False
    first = {t["name"]: t for t in M.handle(rpc("tools/list"), JOB1, "first", "/x")["result"]["tools"]}
    assert first["investigate"]["inputSchema"]["required"] == ["playbook", "request"]
    assert first["write_summary"]["inputSchema"]["required"] == ["note", "detail"]
    assert first["investigate"]["inputSchema"]["properties"]["request"]["maxLength"] == 2000
    assert first["write_summary"]["inputSchema"]["properties"]["note"]["minLength"] == 1


def test_g3_8_call_goes_to_relay(relay):
    args = {"playbook": "p", "request": "r"}
    r = M.handle(rpc("tools/call", {"name": "investigate", "arguments": args}), JOB1, "first", relay.path)
    assert r["result"]["isError"] is False
    assert relay.tools == [("investigate", {"job_id": JOB1, "args": args})]
    r = M.handle(rpc("tools/call", {"name": "read_incident"}), JOB1, "first", relay.path)
    assert relay.tools[-1] == ("read_incident", {"job_id": JOB1, "args": {}})


def test_g3_8_403_is_error_and_unknown_not_sent(relay):
    relay.tool_status = 403
    r = M.handle(rpc("tools/call", {"name": "read_incident", "arguments": {}}), JOB1, "first", relay.path)
    assert r["result"]["isError"] is True
    n = len(relay.tools)
    r = M.handle(rpc("tools/call", {"name": "investigate", "arguments": {}}), JOB1, "second", relay.path)
    assert "error" in r and len(relay.tools) == n
    r = M.handle(rpc("tools/call", {"name": "nope", "arguments": {}}), JOB1, "first", relay.path)
    assert "error" in r and len(relay.tools) == n


def test_g3_8_unreachable_relay_gives_type_name_only():
    r = M.handle(rpc("tools/call", {"name": "read_incident", "arguments": {}}), JOB1, "first", "/nonexistent.sock")
    assert r["result"]["isError"] is True
    assert r["result"]["content"][0]["text"] == "FileNotFoundError"


def test_g3_8_stdio_all_lines_json(relay):
    lines = [
        json.dumps(rpc("initialize", {}, 1)),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps(rpc("ping", None, 2)),
        json.dumps(rpc("tools/list", None, 3)),
        "not json",
        json.dumps(rpc("nope", None, 4)),
    ]
    p = subprocess.run(
        [sys.executable, "-I", str(HERE / "relay_mcp.py"), JOB1, "first"],
        input="\n".join(lines) + "\n",
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert p.returncode == 0
    out = [json.loads(x) for x in p.stdout.splitlines()]
    assert len(out) == 5  # 通知には答えない
    assert out[0]["result"]["capabilities"] == {"tools": {}}
    assert out[3]["error"]["code"] == -32700


@pytest.mark.parametrize("argv", [[], ["x"], [JOB1], [JOB1, "third"], ["0123456789abcde", "first"]])
def test_g3_8_bad_args_exit(argv):
    p = subprocess.run(
        [sys.executable, "-I", str(HERE / "relay_mcp.py"), *argv], input="", capture_output=True, text=True, timeout=20
    )
    assert p.returncode != 0 and p.stdout == "" and p.stderr.strip()


# ---------- G3-9 設定と unit の形 ----------

EXPECTED_SETTINGS = {
    "permissions": {
        "defaultMode": "dontAsk",
        "blockReadsOutsideWorkingDirectories": True,
        "allow": [
            "mcp__relay__read_incident",
            "mcp__relay__investigate",
            "mcp__relay__read_report",
            "mcp__relay__write_summary",
        ],
        "deny": [
            "Read(//home/ops-agent/.claude/.credentials.json)",
            "Read(//home/ops-agent/.claude/channels/**)",
            "Read(//home/ops-relay/**)",
        ],
    }
}


def parse_unit(text: str) -> dict[str, list[str]]:
    d: dict[str, list[str]] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("["):
            continue
        k, _, v = line.partition("=")
        d.setdefault(k, []).append(v)
    return d


def agent_unit() -> dict[str, list[str]]:
    src = (REPO / "docs/handoff/ai-ops-247/trial-install/01-prepare.sh").read_text()
    m = re.search(r"\[Service\].*?\nEOF\n", src, re.S)
    assert m
    return parse_unit(m.group(0))


def test_g3_9_settings_exact():
    assert json.loads((HERE / "settings.json").read_text()) == EXPECTED_SETTINGS


def test_g3_9_unit_lines():
    u = parse_unit((HERE / "ops-guard.service").read_text())
    assert u["Description"] == ["ops guard waker (G3)"]
    assert u["After"] == ["network-online.target ops-relay.service"]
    assert u["Wants"] == ["network-online.target"]
    assert u["StartLimitIntervalSec"] == ["600"] and u["StartLimitBurst"] == ["5"]
    assert u["User"] == ["ops-agent"] and u["Group"] == ["ops-agent"]
    assert u["SupplementaryGroups"] == ["ops-guard-sock"]
    assert u["ExecStart"] == ["/usr/bin/python3 -I /opt/ops-guard/ops_guard_waker.py"]
    assert u["Restart"] == ["on-failure"] and u["RestartSec"] == ["30"]
    assert "HOME=/home/ops-agent" in u["Environment"]
    assert "PATH=/home/ops-agent/.local/bin:/usr/local/bin:/usr/bin:/bin" in u["Environment"]
    assert u["StateDirectory"] == ["ops-guard"] and u["StateDirectoryMode"] == ["0700"]
    assert u["WorkingDirectory"] == ["/var/lib/ops-guard"]
    assert u["ReadOnlyPaths"] == ["-/var/lib/ops-relay/playbook"]
    assert u["WantedBy"] == ["multi-user.target"]


def test_g3_9_unit_vs_ops_agent():
    g, a = parse_unit((HERE / "ops-guard.service").read_text()), agent_unit()
    for k in (
        "MemoryHigh", "MemoryMax", "MemorySwapMax", "OOMScoreAdjust", "IPAddressAllow", "ProtectSystem",
        "ReadWritePaths", "PrivateTmp", "NoNewPrivileges",
    ):  # fmt: skip
        assert g[k] == a[k], k
    expand = {
        "localhost": ["127.0.0.0/8", "::1/128"],
        "link-local": ["169.254.0.0/16", "fe80::/64"],
        "multicast": ["224.0.0.0/4", "ff00::/8"],
    }
    want = set()
    for tok in a["IPAddressDeny"][0].split():
        want.update(expand.get(tok, [tok]))
    assert set(g["IPAddressDeny"][0].split()) == want
    ours = g["InaccessiblePaths"][0].split()
    for p in a["InaccessiblePaths"][0].split():
        assert p in ours
    assert "/home/ops-relay" in ours
    assert "-/home/ops-agent/.claude/channels/discord/.env" in ours


def test_g3_9_install_scripts_do_not_enable():
    for name in ("install.sh", "g3-install-and-verify.sh"):
        text = (HERE / name).read_text()
        assert not re.search(r"systemctl\s+(enable|start)\b", text)
    verify = (HERE / "g3-verify.sh").read_text()
    assert "systemctl enable" not in verify


# ---------- G3-10 中継の直し ----------


def test_g3_10_r5_no_literal_key_shape():
    text = (HERE.parent / "ops-relay" / "test_ops_relay.py").read_text()
    assert text.count("sk-" + "ant-api") == 0


def test_g3_10_r3_put_keys_trims_only_edges():
    text = (HERE.parent / "ops-relay" / "put-keys.sh").read_text()
    assert "//[[:space:]]/" not in text
    assert "値の中に空白があります" in text


# ---------- G3-11 CI ----------


def test_g3_11_workflow_paths():
    text = (REPO / ".github/workflows/ops-guard-test.yml").read_text()
    assert "monitoring/prod2/ops-guard/**" in text
    assert "monitoring/prod2/ops-relay/**" in text
    assert ".github/workflows/ops-guard-test.yml" in text
    assert "pytest" in text


# ---------- 起動の引数 ----------


def test_main_usage(capsys):
    assert W.main(["--bogus"]) == 2
