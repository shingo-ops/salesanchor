"""ops_relay の試験（カード card-guard-g2.md §5）。

偽の保守 API・偽の Discord・偽の GitHub は 127.0.0.1 の空いた番号で起こす。
つなぎ口は本物の unix ソケット。網の外へは出ない。Linux だけで回る（SO_PEERCRED）。
"""

from __future__ import annotations

import http.client
import http.server
import json
import os
import socket
import stat
import tempfile
import threading
from pathlib import Path

import pytest

import ops_relay as R

IID = "11111111-2222-3333-4444-555555555555"
TOKEN = "guardtoken-0123456789abcdefghij"
SECRET_SEG = "WEBHOOKSECRETSEGMENT9876"
SHA = "a" * 40
INCIDENT = {"id": IID, "alertname": "HighCPU", "severity": "critical"}
TAKE_OK = (200, json.dumps({"incident": INCIDENT, "reason": "handed"}).encode())


def take_none(reason: str):
    return 200, json.dumps({"incident": None, "reason": reason}).encode()


# ---------- 偽の外の世界 ----------


class World:
    def __init__(self):
        self.requests: list[tuple[str, str, bytes, dict]] = []
        self.routes: dict[tuple[str, str], tuple[int, bytes]] = {}
        self.lock = threading.Lock()
        world = self

        class H(http.server.BaseHTTPRequestHandler):
            def _do(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                with world.lock:
                    world.requests.append((self.command, self.path, body, dict(self.headers)))
                    key = (self.command, self.path)
                    if key not in world.routes and self.path.startswith("/discord"):
                        key = ("POST", "/discord")
                    status, data = world.routes.get(key, (404, b'{"error":"none"}'))
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = _do

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.routes[("POST", "/discord")] = (204, b"")

    def set(self, method, path, status, body=b""):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        self.routes[(method, path)] = (status, body)

    def set_take(self, resp):
        self.routes[("POST", "/api/take")] = resp

    def hits(self, method, path):
        return sum(1 for r in self.requests if r[0] == method and r[1] == path)

    def discord(self):
        return [json.loads(r[2]) for r in self.requests if r[1].startswith("/discord")]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += s


@pytest.fixture
def world():
    w = World()
    yield w
    w.close()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def relay(world, clock, tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    return R.Relay(
        world.base + "/api",
        TOKEN,
        world.base + "/discord/" + SECRET_SEG,
        str(state),
        clock=clock,
        github_api=world.base + "/gh",
        raw_base=world.base + "/raw",
    )


def start_incident(world, relay, clock):
    """起こし役が来ている状態で件を受け取り、前半の段を作る。"""
    world.set_take(TAKE_OK)
    relay.touch_waker()
    relay.tick()
    assert relay.phase == "first"
    st, job = relay.job()
    assert st == 200
    return job["job_id"]


def to_second(world, relay, clock):
    jid = start_incident(world, relay, clock)
    world.set("POST", f"/api/incidents/{IID}/investigate", 200, {"incident_id": IID, "fired": True})
    st, _ = relay.tool("investigate", {"job_id": jid, "args": {"playbook": "p", "request": "r"}})
    assert st == 200
    assert relay.done(jid, 0)[0] == 200
    relay.tick()
    assert relay.phase == "waiting"
    world.set("GET", f"/api/incidents/{IID}/report", 200, {"id": "x"})
    relay.tick()
    assert relay.phase == "second"
    st, job = relay.job()
    assert st == 200 and job["stage"] == "second"
    return job["job_id"]


def assert_mentions_empty(world):
    msgs = world.discord()
    assert msgs
    for m in msgs:
        assert m["allowed_mentions"] == {"parse": []}


# ---------- KG2 段ごとの道具 ----------


def test_kg2_first_stage_tools(world, relay, clock):
    jid = start_incident(world, relay, clock)
    base = f"/api/incidents/{IID}"
    world.set("GET", base, 200, {"id": IID})
    world.set("POST", base + "/investigate", 200, {"incident_id": IID, "fired": True})
    world.set("POST", base + "/summary", 200, {"incident_id": IID, "recorded": True})
    world.set("GET", base + "/report", 200, {"id": "r"})

    assert relay.tool("read_incident", {"job_id": jid, "args": {}})[0] == 200
    assert relay.tool("investigate", {"job_id": jid, "args": {"playbook": "p", "request": "r"}})[0] == 200
    assert relay.tool("write_summary", {"job_id": jid, "args": {"note": "n", "detail": {}}})[0] == 200
    # 前半の read_report は拒む
    assert relay.tool("read_report", {"job_id": jid, "args": {}})[0] == 403
    assert world.hits("GET", base + "/report") == 0
    # 表に無い名・古い job_id
    assert relay.tool("rm_rf", {"job_id": jid, "args": {}})[0] == 403
    assert relay.tool("read_incident", {"job_id": "0" * 16, "args": {}})[0] == 403
    assert relay.tool("read_incident", {"args": {}})[0] == 403
    assert world.hits("GET", base) == 1


def test_kg2_second_stage_tools(world, relay, clock):
    jid = to_second(world, relay, clock)
    base = f"/api/incidents/{IID}"
    world.set("GET", base, 200, {"id": IID})
    world.set("POST", base + "/summary", 200, {"incident_id": IID, "recorded": True})
    before = world.hits("POST", base + "/investigate")
    assert relay.tool("investigate", {"job_id": jid, "args": {"playbook": "p", "request": "r"}})[0] == 403
    assert world.hits("POST", base + "/investigate") == before
    assert relay.tool("read_incident", {"job_id": jid, "args": {}})[0] == 200
    assert relay.tool("read_report", {"job_id": jid, "args": {}})[0] == 200
    assert relay.tool("write_summary", {"job_id": jid, "args": {"note": "n", "detail": {}}})[0] == 200
    # 前半の job_id はもう使えない
    assert relay.tool("read_incident", {"job_id": "f" * 16, "args": {}})[0] == 403


def test_tool_args_rules(world, relay, clock):
    jid = start_incident(world, relay, clock)
    assert relay.tool("read_incident", {"job_id": jid, "args": {"x": 1}})[0] == 400
    assert relay.tool("investigate", {"job_id": jid, "args": "str"})[0] == 400


def test_tool_passes_api_status_and_body(world, relay, clock):
    jid = start_incident(world, relay, clock)
    world.set("POST", f"/api/incidents/{IID}/investigate", 409, {"detail": "OPS_GUARD_HALTED"})
    st, raw = relay.tool("investigate", {"job_id": jid, "args": {"playbook": "p", "request": "r"}})
    assert st == 409 and json.loads(raw) == {"detail": "OPS_GUARD_HALTED"}
    assert relay.investigated is False


# ---------- KG5 中継の項目 ----------


def test_kg5_no_take_while_busy(world, relay, clock):
    start_incident(world, relay, clock)
    for _ in range(5):
        clock.advance(30)
        relay.touch_waker()
        relay.tick()
    assert world.hits("POST", "/api/take") == 1


def test_kg5_reason_notice_once_and_reset(world, relay, clock):
    relay.touch_waker()
    world.set_take(take_none("limit_day"))
    for _ in range(3):
        relay.tick()
    assert len(world.discord()) == 1
    world.set_take(take_none("none"))
    relay.tick()
    assert len(world.discord()) == 1
    world.set_take(take_none("limit_day"))
    relay.tick()
    assert len(world.discord()) == 2
    assert_mentions_empty(world)


def test_kg5_no_floor_notice_once(world, relay, clock):
    relay.touch_waker()
    world.set_take(take_none("no_floor"))
    relay.tick()
    relay.tick()
    assert len(world.discord()) == 1


def test_kg5_investigate_goes_to_waiting_then_second(world, relay, clock):
    jid = start_incident(world, relay, clock)
    world.set("POST", f"/api/incidents/{IID}/investigate", 200, {"incident_id": IID, "fired": True})
    relay.tool("investigate", {"job_id": jid, "args": {"playbook": "p", "request": "r"}})
    relay.done(jid, 0)
    relay.tick()
    assert relay.phase == "waiting"
    assert world.discord() == []
    world.set("GET", f"/api/incidents/{IID}/report", 404, b"{}")
    clock.advance(30)
    relay.tick()
    assert relay.phase == "waiting"
    world.set("GET", f"/api/incidents/{IID}/report", 200, {"id": "r"})
    clock.advance(30)
    relay.tick()
    assert relay.phase == "second"
    st, job = relay.job()
    assert st == 200 and job["stage"] == "second" and job["incident_id"] == IID
    assert world.hits("POST", "/api/take") == 1


def test_kg5_report_404_for_10_minutes_goes_second(world, relay, clock):
    jid = start_incident(world, relay, clock)
    world.set("POST", f"/api/incidents/{IID}/investigate", 200, {"fired": True})
    relay.tool("investigate", {"job_id": jid, "args": {"playbook": "p", "request": "r"}})
    relay.done(jid, 0)
    relay.tick()
    world.set("GET", f"/api/incidents/{IID}/report", 404, b"{}")
    for _ in range(19):
        clock.advance(30)
        relay.tick()
        assert relay.phase == "waiting"
    clock.advance(30)
    relay.tick()
    assert relay.phase == "second"


def test_kg5_report_error_notice_once_then_second(world, relay, clock):
    jid = start_incident(world, relay, clock)
    world.set("POST", f"/api/incidents/{IID}/investigate", 200, {"fired": True})
    relay.tool("investigate", {"job_id": jid, "args": {"playbook": "p", "request": "r"}})
    relay.done(jid, 0)
    relay.tick()
    world.set("GET", f"/api/incidents/{IID}/report", 500, b"{}")
    for _ in range(3):
        clock.advance(30)
        relay.tick()
    assert len(world.discord()) == 1
    clock.advance(600)
    relay.tick()
    assert relay.phase == "second"


def test_kg5_first_done_without_calls_notice_once(world, relay, clock):
    jid = start_incident(world, relay, clock)
    relay.done(jid, 0)
    relay.tick()
    msgs = world.discord()
    assert len(msgs) == 1 and "まとめを書かずに終わった" in msgs[0]["content"]
    assert relay.current is None and not os.path.exists(relay._current_path())
    assert_mentions_empty(world)


def test_kg5_first_stage_timeout(world, relay, clock):
    start_incident(world, relay, clock)
    clock.advance(599)
    relay.tick()
    assert relay.phase == "first"
    clock.advance(1)
    relay.tick()
    assert len(world.discord()) == 1 and relay.phase == "idle"


def test_kg5_second_without_done_notice_once(world, relay, clock):
    to_second(world, relay, clock)
    clock.advance(599)
    relay.tick()
    assert world.discord() == []
    clock.advance(1)
    relay.tick()
    msgs = world.discord()
    assert len(msgs) == 1 and "まとめを書かずに終わった" in msgs[0]["content"]
    assert relay.current is None


def test_kg5_summary_posted_once(world, relay, clock):
    jid = start_incident(world, relay, clock)
    world.set("POST", f"/api/incidents/{IID}/summary", 200, {"recorded": True})
    relay.tool("write_summary", {"job_id": jid, "args": {"note": "原因は X。対応不要", "detail": {}}})
    relay.done(jid, 0)
    relay.tick()
    msgs = world.discord()
    assert len(msgs) == 1
    assert msgs[0]["content"].startswith("【守衛のまとめ】HighCPU（critical・件 11111111）\n原因は X")
    assert relay.current is None
    assert_mentions_empty(world)


def test_kg5_startup_leftover_current(world, relay, clock):
    Path(relay._current_path()).write_text(IID + "\n")
    relay.startup()
    msgs = world.discord()
    notices = [m for m in msgs if "中継の再起動" in m["content"]]
    assert len(notices) == 1
    assert not os.path.exists(relay._current_path())


def test_kg5_source_has_no_counting():
    src = Path(R.__file__).read_text(encoding="utf-8")
    for word in ("limit_day", "limit_hour", "halted"):
        assert word not in src


def test_job_served_once_and_playbook_version(world, relay, clock):
    d = Path(relay.state_dir) / "playbook"
    d.mkdir()
    (d / "VERSION").write_text(SHA + "\n")
    jid = start_incident(world, relay, clock)
    assert relay.job() == (204, None)
    relay.touch_waker()
    assert relay.done("0" * 16, 0)[0] == 409
    assert relay.done(jid, True)[0] == 400
    assert relay.done(jid, 0)[0] == 200
    assert relay.tool("read_incident", {"job_id": jid, "args": {}})[0] == 403


def test_current_file_written(world, relay, clock):
    start_incident(world, relay, clock)
    p = Path(relay._current_path())
    assert p.read_text().strip() == IID
    assert stat.S_IMODE(p.stat().st_mode) == 0o644


# ---------- G2-1 起こし役が来ないと受け取らない ----------


def test_g21_no_waker_no_take(world, relay, clock):
    world.set_take(TAKE_OK)
    relay.tick()
    relay.tick()
    assert world.hits("POST", "/api/take") == 0
    msgs = world.discord()
    assert len(msgs) == 1 and "no_waker" in msgs[0]["content"]
    relay.touch_waker()
    clock.advance(120)
    relay.tick()
    assert world.hits("POST", "/api/take") == 1
    assert relay.phase == "first"


def test_g21_waker_goes_stale(world, relay, clock):
    relay.touch_waker()
    clock.advance(121)
    world.set_take(TAKE_OK)
    relay.tick()
    assert world.hits("POST", "/api/take") == 0


def test_auth_and_api_error_reasons(world, relay, clock):
    relay.touch_waker()
    world.set_take((401, b"{}"))
    relay.tick()
    relay.tick()
    world.set_take((503, b"{}"))
    relay.tick()
    texts = [m["content"] for m in world.discord()]
    assert len(texts) == 2 and "auth" in texts[0] and "api_error" in texts[1]


# ---------- G2-2 鍵が出ない ----------


def test_g22_no_secret_in_outputs(world, relay, clock, capsys):
    relay.touch_waker()
    world.set_take((500, b"Traceback boom"))
    relay.tick()
    world.set_take(TAKE_OK)
    relay.tick()
    jid = relay.job()[1]["job_id"]
    world.set("POST", f"/api/incidents/{IID}/summary", 500, b'{"detail":"boom"}')
    st, raw = relay.tool("write_summary", {"job_id": jid, "args": {"note": "n", "detail": {}}})
    assert st == 500
    seen = capsys.readouterr()
    blob = seen.out + seen.err + raw.decode() + json.dumps(world.discord())
    assert TOKEN not in blob and SECRET_SEG not in blob


@pytest.mark.parametrize("status", [400, 429, 500])
def test_g22_discord_error_status_only(world, relay, capsys, status):
    world.routes[("POST", "/discord/" + SECRET_SEG)] = (status, b"x")
    relay.discord("hello")
    err = capsys.readouterr().err
    assert f"status={status}" in err
    assert SECRET_SEG not in err and TOKEN not in err


def test_g22_discord_unreachable_type_only(world, tmp_path, clock, capsys):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    r = R.Relay(
        world.base + "/api",
        TOKEN,
        f"http://127.0.0.1:{port}/discord/{SECRET_SEG}",
        str(tmp_path),
        clock=clock,
    )
    r.discord("hello")
    err = capsys.readouterr().err
    assert "type=" in err and SECRET_SEG not in err and TOKEN not in err


def test_discord_body_shape(world, relay):
    relay.discord("x" * 5000)
    m = world.discord()[0]
    assert len(m["content"]) == 1900
    assert m["allowed_mentions"] == {"parse": []}
    auth = [r for r in world.requests if r[1].startswith("/discord")][0][3]
    assert "Authorization" not in auth


def test_api_sends_bearer(world, relay, clock):
    relay.touch_waker()
    world.set_take(take_none("none"))
    relay.tick()
    hdrs = [r for r in world.requests if r[1] == "/api/take"][0][3]
    assert hdrs["Authorization"] == f"Bearer {TOKEN}"


# ---------- G2-3 指示書の控え ----------


def _gh(world, sha=SHA, body=b"# playbook\n"):
    world.set("GET", "/gh/repos/shingo-ops/salesanchor/commits/main", 200, {"sha": sha})
    world.set("GET", f"/raw/shingo-ops/salesanchor/{SHA}/docs/ai-agents/ops-incident-agent.md", 200, body)


def test_g23_playbook_saved(world, relay):
    _gh(world)
    relay.refresh_playbook()
    d = Path(relay.state_dir) / "playbook"
    md = d / "ops-incident-agent.md"
    assert md.read_bytes() == b"# playbook\n"
    assert stat.S_IMODE(md.stat().st_mode) == 0o644
    assert (d / "VERSION").read_text() == SHA + "\n"
    assert stat.S_IMODE((d / "VERSION").stat().st_mode) == 0o644
    assert stat.S_IMODE(d.stat().st_mode) == 0o755
    assert world.discord() == []


def test_g23_bad_sha_keeps_previous(world, relay):
    _gh(world)
    relay.refresh_playbook()
    world.set("GET", "/gh/repos/shingo-ops/salesanchor/commits/main", 200, {"sha": "zzz"})
    relay.refresh_playbook()
    relay.refresh_playbook()
    d = Path(relay.state_dir) / "playbook"
    assert (d / "VERSION").read_text() == SHA + "\n"
    assert (d / "ops-incident-agent.md").read_bytes() == b"# playbook\n"
    assert len(world.discord()) == 1


def test_g23_unreachable_keeps_previous(world, relay):
    _gh(world)
    relay.refresh_playbook()
    world.routes.pop(("GET", "/gh/repos/shingo-ops/salesanchor/commits/main"))
    relay.refresh_playbook()
    assert (Path(relay.state_dir) / "playbook" / "VERSION").read_text() == SHA + "\n"
    assert len(world.discord()) == 1


def test_g23_playbook_refreshed_daily(world, relay, clock):
    _gh(world)
    relay.startup()
    n = world.hits("GET", "/gh/repos/shingo-ops/salesanchor/commits/main")
    clock.advance(86399)
    relay.tick()
    assert world.hits("GET", "/gh/repos/shingo-ops/salesanchor/commits/main") == n
    clock.advance(1)
    relay.tick()
    assert world.hits("GET", "/gh/repos/shingo-ops/salesanchor/commits/main") == n + 1


# ---------- KG9 漏れ止め ----------

BOT_KEY = "A" * 24 + "." + "b" * 6 + "." + "C" * 27


@pytest.mark.parametrize("tool_name", ["write_summary", "investigate"])
@pytest.mark.parametrize(
    "secret",
    ["sk-" + "ant-" + "api03-" + "A" * 14, BOT_KEY, TOKEN, "SECRET_WEBHOOK"],
)
def test_kg9_leak_blocked(world, relay, clock, tool_name, secret):
    if secret == "SECRET_WEBHOOK":
        secret = relay.webhook
    jid = start_incident(world, relay, clock)
    args = {"note": f"leak {secret}", "detail": {}} if tool_name == "write_summary" else {
        "playbook": "p",
        "request": f"leak {secret}",
    }
    st, raw = relay.tool(tool_name, {"job_id": jid, "args": args})
    assert st == 422 and json.loads(raw) == {"error": "secret_shape"}
    assert world.hits("POST", f"/api/incidents/{IID}/summary") == 0
    assert world.hits("POST", f"/api/incidents/{IID}/investigate") == 0
    msgs = world.discord()
    assert len(msgs) == 1 and "止めた" in msgs[0]["content"]
    assert secret not in json.dumps(msgs, ensure_ascii=False)
    assert_mentions_empty(world)
    assert relay.summary_note is None and relay.investigated is False


# ---------- KG6 つなぎ口（本物の unix ソケット） ----------


class UConn(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=5)
        self.path_ = path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect(self.path_)
        self.sock = s


@pytest.fixture
def sock_dir():
    d = tempfile.mkdtemp(dir="/tmp")
    yield d
    for f in os.listdir(d):
        os.unlink(os.path.join(d, f))
    os.rmdir(d)


def serve(relay, sock_dir, uid):
    path = os.path.join(sock_dir, "g.sock")
    srv = R.Server(path, relay, uid)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, path


def call(path, method, url, body=None):
    c = UConn(path)
    try:
        data = None if body is None else json.dumps(body)
        c.request(method, url, body=data, headers={"Content-Type": "application/json"})
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


def test_kg6_socket_204_perm_and_no_exception(world, relay, sock_dir, capsys):
    srv, path = serve(relay, sock_dir, os.getuid())
    try:
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o660
        st, _ = call(path, "GET", "/job")
        assert st == 204
        err = capsys.readouterr().err
        assert "Traceback" not in err and "Error" not in err
        assert "uid=" in err
        assert relay.waker_at is not None
    finally:
        srv.shutdown()
        srv.server_close()


def test_kg6_other_uid_403(world, relay, sock_dir):
    srv, path = serve(relay, sock_dir, os.getuid() + 1)
    try:
        st, _ = call(path, "GET", "/job")
        assert st == 403
        assert relay.waker_at is None
        st, _ = call(path, "POST", "/tool/read_incident", {"job_id": "x", "args": {}})
        assert st == 403 and relay.waker_at is None
    finally:
        srv.shutdown()
        srv.server_close()


def test_kg6_tool_alone_touches_waker(world, relay, sock_dir):
    srv, path = serve(relay, sock_dir, os.getuid())
    try:
        assert relay.waker_at is None
        st, raw = call(path, "POST", "/tool/read_incident", {"job_id": "x", "args": {}})
        assert st == 403 and json.loads(raw) == {"error": "not_allowed"}
        assert relay.waker_at is not None
    finally:
        srv.shutdown()
        srv.server_close()


def test_kg6_routes_and_methods(world, relay, clock, sock_dir):
    srv, path = serve(relay, sock_dir, os.getuid())
    try:
        assert call(path, "GET", "/nope")[0] == 404
        assert call(path, "PUT", "/job")[0] == 404
        assert call(path, "DELETE", "/job")[0] == 404
        assert call(path, "POST", "/job")[0] == 404
        world.set_take(TAKE_OK)
        relay.touch_waker()
        relay.tick()
        st, raw = call(path, "GET", "/job")
        job = json.loads(raw)
        assert st == 200 and job["stage"] == "first" and job["incident_id"] == IID
        assert call(path, "GET", "/job")[0] == 204
        assert call(path, "POST", "/job/" + "0" * 16 + "/done", {"exit_code": 0})[0] == 409
        world.set("GET", f"/api/incidents/{IID}", 200, {"id": IID})
        st, raw = call(path, "POST", "/tool/read_incident", {"job_id": job["job_id"], "args": {}})
        assert st == 200 and json.loads(raw) == {"id": IID}
        assert call(path, "POST", f"/job/{job['job_id']}/done", {"exit_code": 0})[0] == 200
    finally:
        srv.shutdown()
        srv.server_close()


def test_server_replaces_stale_socket_file(relay, sock_dir):
    path = os.path.join(sock_dir, "g.sock")
    Path(path).write_text("stale")
    srv = R.Server(path, relay, os.getuid())
    try:
        assert stat.S_ISSOCK(os.stat(path).st_mode)
    finally:
        srv.server_close()


# ---------- 便 G3 §2-6 中継の直し（G3-10） ----------


def test_g3_r1_discord_sent_outside_lock(world, relay, clock):
    jid = start_incident(world, relay, clock)
    base = f"/api/incidents/{IID}"
    world.set("POST", base + "/summary", 200, {"incident_id": IID, "recorded": True})
    assert relay.tool("write_summary", {"job_id": jid, "args": {"note": "n", "detail": {}}})[0] == 200
    clock.advance(R.STAGE_LIMIT_SEC + 1)
    entered = threading.Event()
    release = threading.Event()
    sent = []

    def slow_discord(text):
        sent.append(text)
        entered.set()
        release.wait(5)

    relay.discord = slow_discord
    t = threading.Thread(target=relay.tick)
    t.start()
    try:
        assert entered.wait(5)
        got = relay.lock.acquire(timeout=1)
        assert got, "Discord を送っている間 lock が取れない"
        relay.lock.release()
    finally:
        release.set()
        t.join(5)
    assert len(sent) == 1 and "守衛のまとめ" in sent[0]
    assert relay.phase == "idle"


def test_g3_r2_current_write_failure_keeps_incident(world, relay, clock, monkeypatch):
    def boom(*a, **k):
        raise OSError("disk")

    monkeypatch.setattr(relay, "_write_atomic", boom)
    world.set_take(TAKE_OK)
    relay.touch_waker()
    relay.tick()
    assert relay.phase == "first"
    assert relay.current["id"] == IID
    st, job = relay.job()
    assert st == 200 and job["stage"] == "first"


def test_g3_r4_other_methods(world, relay, sock_dir):
    srv, path = serve(relay, sock_dir, os.getuid())
    try:
        c = UConn(path)
        try:
            c.request("HEAD", "/job")
            r = c.getresponse()
            assert r.status == 404
            assert r.getheader("Content-Length") == "0"
            assert r.read() == b""
        finally:
            c.close()
        assert relay.waker_at is None
        for m in ("PUT", "DELETE", "PATCH", "OPTIONS"):
            assert call(path, m, "/job")[0] == 404
        assert relay.waker_at is None
    finally:
        srv.shutdown()
        srv.server_close()
    srv, path = serve(relay, sock_dir, os.getuid() + 1)
    try:
        c = UConn(path)
        try:
            c.request("HEAD", "/job")
            assert c.getresponse().status == 403
        finally:
            c.close()
        assert call(path, "PUT", "/job")[0] == 403
    finally:
        srv.shutdown()
        srv.server_close()
