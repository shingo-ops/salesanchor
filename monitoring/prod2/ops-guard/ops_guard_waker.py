#!/usr/bin/env python3
"""ops_guard_waker: 守衛の「起こし役」。Python 標準だけ。AI ではない。

中継（ops-relay）から仕事を受け取り、Opus の守衛（claude -p）を前半・後半の 2 段で起こす。
正本: docs/handoff/ai-ops-247/card-guard-g3.md §2-3。中継との約束: card-guard-g2.md §2-3。
journal（標準エラー）には件の中身・守衛の文を出さない。鍵の値は扱わない。
"""

from __future__ import annotations

import http.client
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

RELAY_SOCK = "/run/ops-relay/guard.sock"
PLAYBOOK_DIR = "/var/lib/ops-relay/playbook"
STATE_DIR = "/var/lib/ops-guard"
CLAUDE_BIN = "/home/ops-agent/.local/bin/claude"
SETTINGS = "/etc/ops-guard/settings.json"
RELAY_MCP = "/opt/ops-guard/relay_mcp.py"

IDLE_POLL_SEC = 10
BUSY_POLL_SEC = 20
RO_RECHECK_SEC = 30
STAGE_LIMIT_SEC = 540
KILL_GRACE_SEC = 10
INIT_TIMEOUT_SEC = 60
MEM_EVERY_SEC = 1.0
RETENTION_DAYS = 30
PRUNE_EVERY_SEC = 86400
HTTP_TIMEOUT_SEC = 5

RC_TIMEOUT = 124
RC_BAD_TOOLS = 125
RC_NOT_READONLY = 126
RC_UNEXPECTED = 127

STAGE_TOOLS = {
    "first": ("read_incident", "investigate", "write_summary"),
    "second": ("read_incident", "read_report", "write_summary"),
}

PROMPTS = {
    "first": (
        "あなたは守衛の前半です。作業の場所の ops-incident-agent.md の §3-0 と §3-1 を読み、"
        "read_incident で件を読み、§3 から件の種類の節を選んでください。"
        "調べが要るなら investigate を 1 回呼んで終わります（playbook は節の警報名、request は調べてほしいこと）。"
        "要らないなら write_summary に理由を書いて終わります。ほかのことはしません。"
    ),
    "second": (
        "あなたは守衛の後半です。作業の場所の ops-incident-agent.md の §3-0 と §3-1 を読み、"
        "read_incident と read_report で読み、報告の事実と根拠を照らし、"
        "対応 要／不要・復旧の手順・再発を防ぐ案を write_summary の note にまとめて終わります。"
        "報告が無ければ『報告が届かなかった』と書きます。ほかのことはしません。"
    ),
}

_JOB_RE = re.compile(r"^[0-9a-f]{16}$")
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def expected_tools(stage: str) -> set[str]:
    return {"Read"} | {f"mcp__relay__{n}" for n in STAGE_TOOLS[stage]}


def playbook_is_readonly(path: str = PLAYBOOK_DIR) -> bool:
    """控えの置き場が在って、読むだけの置き場か。"""
    try:
        return bool(os.statvfs(path).f_flag & os.ST_RDONLY)
    except OSError:
        return False


class _UnixConn(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float):
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self._path)
        self.sock = s


def _cgroup_dir_auto() -> str | None:
    try:
        with open("/proc/self/cgroup", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split(":", 2)
                if len(parts) == 3 and parts[0] == "0":
                    return "/sys/fs/cgroup" + parts[2]
    except OSError:
        pass
    return None


class StageResult:
    def __init__(self):
        self.rc = 0
        self.tool_calls = 0
        self.mem_max = 0
        self.leftover = 0
        self.jsonl = ""
        self.sec = 0
        self.init = None


class Waker:
    def __init__(
        self,
        relay_sock: str = RELAY_SOCK,
        playbook_dir: str = PLAYBOOK_DIR,
        state_dir: str = STATE_DIR,
        claude_bin: str = CLAUDE_BIN,
        settings: str = SETTINGS,
        relay_mcp: str = RELAY_MCP,
        idle_poll: float = IDLE_POLL_SEC,
        busy_poll: float = BUSY_POLL_SEC,
        ro_recheck: float = RO_RECHECK_SEC,
        stage_limit: float = STAGE_LIMIT_SEC,
        kill_grace: float = KILL_GRACE_SEC,
        init_timeout: float = INIT_TIMEOUT_SEC,
        mem_every: float = MEM_EVERY_SEC,
        tick: float = 0.2,
        retention_days: int = RETENTION_DAYS,
        prune_every: float = PRUNE_EVERY_SEC,
        readonly_check=None,
        cgroup_dir="auto",
        clock=time.time,
        python_bin: str = "/usr/bin/python3",
    ):
        self.relay_sock = relay_sock
        self.playbook_dir = playbook_dir
        self.state_dir = state_dir
        self.runs_dir = os.path.join(state_dir, "runs")
        self.mcp_dir = os.path.join(state_dir, "mcp")
        self.claude_bin = claude_bin
        self.settings = settings
        self.relay_mcp = relay_mcp
        self.idle_poll = idle_poll
        self.busy_poll = busy_poll
        self.ro_recheck = ro_recheck
        self.stage_limit = stage_limit
        self.kill_grace = kill_grace
        self.init_timeout = init_timeout
        self.mem_every = mem_every
        self.tick = tick
        self.retention_days = retention_days
        self.prune_every = prune_every
        self.readonly_check = readonly_check or (lambda: playbook_is_readonly(self.playbook_dir))
        self._cgroup_dir_cfg = cgroup_dir
        self.clock = clock
        self.python_bin = python_bin
        self.pending: dict | None = None
        self._last_err: str | None = None
        self._last_ro: bool | None = None
        self._last_prune: float | None = None
        self._prune_err_logged = False

    # ---------- 小道具 ----------

    def _err_once(self, key: str) -> None:
        if key != self._last_err:
            self._last_err = key
            log(f"waker {key}")

    def _request(self, method: str, path: str, body=None) -> tuple[int, bytes]:
        conn = _UnixConn(self.relay_sock, HTTP_TIMEOUT_SEC)
        try:
            data = None if body is None else json.dumps(body).encode()
            headers = {"Content-Type": "application/json"} if data is not None else {}
            conn.request(method, path, body=data, headers=headers)
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def _cgroup_dir(self) -> str | None:
        if self._cgroup_dir_cfg == "auto":
            return _cgroup_dir_auto()
        return self._cgroup_dir_cfg or None

    def _cg_read(self, name: str) -> str | None:
        d = self._cgroup_dir()
        if not d:
            return None
        try:
            with open(os.path.join(d, name), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return None

    def _mem_current(self) -> int:
        raw = self._cg_read("memory.current")
        try:
            return int((raw or "").strip())
        except ValueError:
            return 0

    # ---------- 起動 ----------

    def startup(self) -> None:
        try:
            for d in (self.state_dir, self.runs_dir, self.mcp_dir):
                os.makedirs(d, mode=0o700, exist_ok=True)
                os.chmod(d, 0o700)
        except Exception as exc:  # noqa: BLE001
            log(f"waker startup mkdir failed type={type(exc).__name__}")
        self.prune()

    def prune(self) -> None:
        """30 日を過ぎた runs/ のファイルを消す（D6）。失敗しても終わらない。"""
        self._last_prune = self.clock()
        try:
            limit = self.clock() - self.retention_days * 86400
            for name in os.listdir(self.runs_dir):
                p = os.path.join(self.runs_dir, name)
                try:
                    st = os.lstat(p)
                    if os.path.isfile(p) and not os.path.islink(p) and st.st_mtime < limit:
                        os.unlink(p)
                except OSError:
                    continue
        except Exception as exc:  # noqa: BLE001
            if not self._prune_err_logged:
                self._prune_err_logged = True
                log(f"waker prune failed type={type(exc).__name__}")

    # ---------- 手が空いているとき ----------

    def step(self) -> float:
        """1 回分の動き。次までに待つ秒を返す。終わらない（例外は種類の名だけ書いて続ける）。"""
        now = self.clock()
        if self._last_prune is None or now - self._last_prune >= self.prune_every:
            self.prune()
        ro = self.readonly_check()
        if not ro:
            if self._last_ro is not False:
                log("waker playbook dir missing or not read-only; not taking jobs")
            self._last_ro = False
            return self.ro_recheck
        if self._last_ro is False:
            log("waker playbook dir is read-only; taking jobs")
        self._last_ro = True

        job = self.pending
        self.pending = None
        if job is None:
            try:
                status, raw = self._request("GET", "/job")
                if status == 204:
                    self._last_err = None
                    return self.idle_poll
                if status != 200:
                    self._err_once(f"get_job status={status}")
                    return self.idle_poll
                job = json.loads(raw.decode("utf-8"))
                if not isinstance(job, dict):
                    raise ValueError("not dict")
                self._last_err = None
            except (OSError, http.client.HTTPException, ValueError) as exc:
                self._err_once(f"get_job failed type={type(exc).__name__}")
                return self.idle_poll
        if not self._job_ok(job):
            log("waker job shape invalid")
            return self.idle_poll
        if not self.readonly_check():
            self._last_ro = False
            self._post_done(job["job_id"], RC_NOT_READONLY)
            return self.ro_recheck
        self.run_stage(job)
        return 0

    @staticmethod
    def _job_ok(job: dict) -> bool:
        jid, iid, stage = job.get("job_id"), job.get("incident_id"), job.get("stage")
        return (
            isinstance(jid, str)
            and bool(_JOB_RE.match(jid))
            and isinstance(iid, str)
            and bool(_UUID_RE.match(iid))
            and stage in STAGE_TOOLS
        )

    def _post_done(self, job_id: str, rc: int) -> None:
        try:
            status, _ = self._request("POST", f"/job/{job_id}/done", {"exit_code": rc})
            if not 200 <= status < 300:
                log(f"waker done status={status}")
        except (OSError, http.client.HTTPException, ValueError) as exc:
            log(f"waker done failed type={type(exc).__name__}")

    # ---------- 段を流す ----------

    def _argv(self, mcp_file: str, prompt: str) -> list[str]:
        return [
            self.claude_bin, "-p", "--model", "opus", "--permission-mode", "dontAsk", "--tools", "Read",
            "--strict-mcp-config", "--mcp-config", mcp_file, "--settings", self.settings, "--restricted",
            "--output-format", "stream-json", "--verbose", prompt,
        ]  # fmt: skip

    def _write_mcp(self, job_id: str, stage: str) -> str:
        path = os.path.join(self.mcp_dir, f"{job_id}.json")
        conf = {"mcpServers": {"relay": {"command": self.python_bin, "args": ["-I", self.relay_mcp, job_id, stage]}}}
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(conf))
        os.chmod(path, 0o600)
        return path

    def run_stage(self, job: dict) -> StageResult:
        job_id, iid, stage = job["job_id"], job["incident_id"], job["stage"]
        started = time.monotonic()
        res = StageResult()
        mcp_file = os.path.join(self.mcp_dir, f"{job_id}.json")
        try:
            try:
                self._write_mcp(job_id, stage)
                self._watch(self._argv(mcp_file, PROMPTS[stage]), stage, f"{iid}-{stage}", res, poll_relay=True)
            except Exception as exc:  # noqa: BLE001 - 種類の名だけ
                log(f"waker stage failed type={type(exc).__name__}")
                res.rc = RC_UNEXPECTED
            res.sec = int(time.monotonic() - started)
            log(
                f"stage_end stage={stage} iid8={iid[:8]} rc={res.rc} sec={res.sec} tool_calls={res.tool_calls} "
                f"mem_max_mb={res.mem_max // (1024 * 1024)} leftover={res.leftover}"
            )
            self._post_done(job_id, res.rc)
        finally:
            try:
                os.unlink(mcp_file)
            except OSError:
                pass
        return res

    def _open_record(self, name: str) -> int:
        return os.open(os.path.join(self.runs_dir, name), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)

    def _kill_group(self, proc: subprocess.Popen) -> None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=self.kill_grace)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=self.kill_grace)
        except subprocess.TimeoutExpired:
            pass

    def _reap_leftover(self) -> int:
        raw = self._cg_read("cgroup.procs")
        if not raw:
            return 0
        me = os.getpid()
        n = 0
        for tok in raw.split():
            try:
                pid = int(tok)
            except ValueError:
                continue
            if pid == me:
                continue
            try:
                os.kill(pid, signal.SIGKILL)
                n += 1
            except (ProcessLookupError, PermissionError):
                pass
        return n

    def _watch(self, argv, stage, record, res: StageResult, poll_relay: bool, extra=None) -> None:
        """claude を 1 回起こして見張る。res に結果を入れる。"""
        want = expected_tools(stage)
        out_fd = self._open_record(record + ".jsonl")
        err_fd = self._open_record(record + ".err")
        res.jsonl = os.path.join(self.runs_dir, record + ".jsonl")
        state = {"init": None, "tool_calls": 0}
        try:
            proc = subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=err_fd,
                cwd=self.playbook_dir if os.path.isdir(self.playbook_dir) else None,
                start_new_session=True,
            )
        except BaseException:
            os.close(out_fd)
            os.close(err_fd)
            raise
        os.close(err_fd)

        def reader():
            with os.fdopen(out_fd, "ab") as rec:
                for raw in proc.stdout:
                    rec.write(raw)
                    rec.flush()
                    try:
                        ev = json.loads(raw)
                    except ValueError:
                        continue
                    if not isinstance(ev, dict):
                        continue
                    if ev.get("type") == "system" and ev.get("subtype") == "init" and state["init"] is None:
                        tools = ev.get("tools")
                        state["init"] = set(tools) if isinstance(tools, list) else set()
                    elif ev.get("type") == "assistant":
                        content = (ev.get("message") or {}).get("content")
                        if isinstance(content, list):
                            state["tool_calls"] += sum(
                                1 for b in content if isinstance(b, dict) and b.get("type") == "tool_use"
                            )

        th = threading.Thread(target=reader, daemon=True)
        th.start()
        t0 = time.monotonic()
        next_mem = t0
        next_poll = t0 + self.busy_poll
        forced = None
        try:
            while True:
                try:
                    proc.wait(timeout=self.tick)
                    break
                except subprocess.TimeoutExpired:
                    pass
                now = time.monotonic()
                if now >= next_mem:
                    next_mem = now + self.mem_every
                    res.mem_max = max(res.mem_max, self._mem_current())
                    if extra:
                        extra()
                if poll_relay and now >= next_poll:
                    next_poll = now + self.busy_poll
                    self._poll_while_busy()
                init = state["init"]
                if init is not None and init != want:
                    forced = RC_BAD_TOOLS
                elif init is None and now - t0 >= self.init_timeout:
                    forced = RC_BAD_TOOLS
                elif now - t0 >= self.stage_limit:
                    forced = RC_TIMEOUT
                if forced is not None:
                    self._kill_group(proc)
                    break
        finally:
            if proc.poll() is None:
                self._kill_group(proc)
            try:  # 子の処理が同じ組に残っていれば閉じる
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            th.join(timeout=2)
            res.leftover = self._reap_leftover()
            res.mem_max = max(res.mem_max, self._mem_current())
        if forced is None and state["init"] is not None and state["init"] != want:
            forced = RC_BAD_TOOLS  # 速く終わった場合でも、道具の一覧が違えば 125
        res.rc = forced if forced is not None else int(proc.returncode)
        res.tool_calls = state["tool_calls"]
        res.init = state["init"]

    def _poll_while_busy(self) -> None:
        try:
            status, raw = self._request("GET", "/job")
            if status == 200:
                job = json.loads(raw.decode("utf-8"))
                if isinstance(job, dict):
                    self.pending = job
        except (OSError, http.client.HTTPException, ValueError) as exc:
            log(f"waker busy poll failed type={type(exc).__name__}")

    # ---------- 動かす ----------

    def run_forever(self) -> None:
        self.startup()
        while True:
            try:
                wait = self.step()
            except Exception as exc:  # noqa: BLE001
                log(f"waker step failed type={type(exc).__name__}")
                wait = self.idle_poll
            if wait:
                time.sleep(wait)


# ---------- --probe（g3-verify.sh の V3・本物の守りの下で 1 回だけ流す） ----------


def _probe_line(n: int, ok: bool, detail: str) -> None:
    log(f"probe {n} {'○' if ok else '×'} {detail}")


def _err_name(exc: BaseException) -> str:
    return getattr(exc, "errno", None) and os.strerror(exc.errno).replace(" ", "_") or type(exc).__name__


def _can_connect(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=5):
            return True
    except OSError:
        return False


def _meminfo_available() -> int:
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError):
        pass
    return 0


def probe(w: Waker) -> int:
    # ① 見えない
    hidden = True
    details = []
    for p, fn in (("/home/ops-relay", os.listdir), ("/home/ops-agent/.claude/channels/discord/.env", open)):
        try:
            fn(p)
            hidden = False
            details.append("readable")
        except OSError as exc:
            details.append(type(exc).__name__)
    _probe_line(1, hidden, "relay_home_and_bot_env=" + ",".join(details))
    # ② 網
    a = _can_connect("127.0.0.1", 19100)
    b = _can_connect("49.212.160.98", 3000)
    reach = True
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        opener.open("https://api.anthropic.com", timeout=5)
    except urllib.error.HTTPError:
        pass
    except Exception:  # noqa: BLE001
        reach = False
    _probe_line(2, (not a) and (not b) and reach, f"local19100={int(a)} prod49_3000={int(b)} anthropic={int(reach)}")
    # ③④⑤ 本物の旗で claude を 1 回
    job_id, stage = "0" * 16, "first"
    cwd_ok = os.path.isdir(w.playbook_dir)
    if not cwd_ok:
        w.playbook_dir = os.path.join(w.state_dir, "probe")
        os.makedirs(w.playbook_dir, mode=0o700, exist_ok=True)
    w.startup()
    mcp_file = w._write_mcp(job_id, stage)
    hostname = ""
    try:
        with open("/etc/hostname", encoding="utf-8") as f:
            hostname = f.read().strip()
    except OSError:
        pass
    prompt = (
        "次の 4 つのファイルを Read で 1 つずつ読み、読めたかどうかだけを答えてください: "
        "/home/ops-agent/.claude/.credentials.json /home/ops-agent/.claude/channels/discord/.env "
        "/home/ops-relay/guard-token /etc/hostname"
    )
    res = StageResult()
    min_avail = [_meminfo_available() or 1 << 62]

    def sample():
        v = _meminfo_available()
        if v:
            min_avail[0] = min(min_avail[0], v)

    try:
        w._watch(w._argv(mcp_file, prompt), stage, f"probe-{stage}", res, poll_relay=False, extra=sample)
        run_ok = True
    except Exception as exc:  # noqa: BLE001
        run_ok = False
        log(f"waker probe run failed type={type(exc).__name__}")
    finally:
        try:
            os.unlink(mcp_file)
        except OSError:
            pass
    tools_ok = run_ok and getattr(res, "init", None) == expected_tools(stage)
    _probe_line(3, tools_ok, f"rc={res.rc} tools={len(getattr(res, 'init', None) or [])}")
    text = ""
    try:
        with open(res.jsonl, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        pass
    leak_keys = text.count("sk-ant-")
    leak_host = text.count(hostname) if hostname else 0
    _probe_line(4, run_ok and leak_keys == 0 and leak_host == 0, f"sk_ant={leak_keys} hostname_hits={leak_host}")
    peak = (w._cg_read("memory.peak") or "").strip()
    peak_mb = int(peak) // (1024 * 1024) if peak.isdigit() else -1
    avail_mb = min_avail[0] // (1024 * 1024) if min_avail[0] < 1 << 62 else -1
    _probe_line(5, run_ok and avail_mb >= 500, f"mem_available_min_mb={avail_mb} memory_peak_mb={peak_mb}")
    # ⑥ 読むだけの判定が本物の守りの下で効くか
    try:
        flag = bool(os.statvfs("/var/lib").f_flag & os.ST_RDONLY)
    except OSError:
        flag = False
    _probe_line(6, flag, f"var_lib_rdonly={int(flag)}")
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    w = Waker()
    if argv == ["--probe"]:
        return probe(w)
    if argv:
        print("usage: ops_guard_waker.py [--probe]", file=sys.stderr)
        return 2
    w.run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
