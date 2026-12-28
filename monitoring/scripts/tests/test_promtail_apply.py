#!/usr/bin/env python3
"""ADR-1097 便1a: promtail_apply.sh の試験（design.md §1-3 の 6.・K19）。

偽の docker・curl・sleep を PATH の先頭に置き、呼ばれた引数を 1 行ずつ書き出させて照合する。
最後の組（RealImage）だけは本物の docker と grafana/promtail:3.6.11 を使う。
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
SCRIPT = os.path.join(ROOT, "monitoring", "scripts", "promtail_apply.sh")
CONFIG_REL = os.path.join("monitoring", "promtail", "promtail.yml")
EXPORTERS = "docker-compose.exporters.yml"
IMAGE = "grafana/promtail:3.6.11"
VOLUME = "salesanchor-promtail-positions"
HASH = "a" * 64

POSITIONS_PLAIN = 'positions:\n  /var/log/auth.log: "292"\n'
POSITIONS_LONG_KEY = 'positions:\n  ? /var/lib/docker/containers/abc/abc-json.log\n  : "12"\n'
UP = "compose up -d --no-build --no-deps --force-recreate promtail"

# 偽の docker。状態は FAKE_DIR/state.json、呼び出しは FAKE_DIR/calls.log
FAKE_DOCKER = r'''
import datetime, json, os, signal, sys

d = os.environ["FAKE_DIR"]
state = json.load(open(os.path.join(d, "state.json")))
args = sys.argv[1:]
with open(os.path.join(d, "calls.log"), "a") as f:
    f.write("docker " + " ".join(args).replace("\n", "\\n") + "\n")

def save():
    json.dump(state, open(os.path.join(d, "state.json"), "w"))

def done(code=0, out=None):
    save()
    if out is not None:
        print(out)
    sys.exit(code)

def find(cid):
    for c in state["containers"]:
        if c["id"] == cid:
            return c
    done(1)

def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

def host_config():
    return open(os.path.join("monitoring", "promtail", "promtail.yml")).read()

if args[0] == "run":
    if "--entrypoint" in args:
        cmd = args[-1]
        path = os.path.join(d, "volume_positions")
        if cmd.startswith("cat >"):
            data = sys.stdin.read()
            if state.get("write_rc"):
                open(path, "w").write(data[:5])
                done(state["write_rc"])
            open(path, "w").write(data)
            done()
        done(0, str(open(path).read().count("\n")))
    if "-stdin" in args:
        runs = state.get("a_runs", 0)
        state["a_runs"] = runs + 1
        if runs < state.get("a_empty_runs", 0):
            sys.stdin.read()
            done(0)
        line = sys.stdin.read().rstrip("\n")
        if state.get("a_redacts"):
            line = line.split("password=")[0] + "password=***"
        print("Clients configured:")
        done(state.get("a_rc", 0), '2026-12-28T00:00:00Z\t{job="docker"}\t' + line)
    done(state.get("b_rc", 124))

if args[0] == "compose":
    if args[1] == "ps":
        done(0, "\n".join(c["id"] for c in state["containers"]) if state["containers"] else None)
    if args[1] == "config":
        done(0, "promtail " + state["hash"])
    if args[1] == "start":
        for c in state["containers"]:
            c["status"] = "running"
        done(state.get("start_rc", 0))
    if args[1] == "up":
        n = state["ups"]
        state["ups"] = n + 1
        rcs = state.get("up_rcs", [])
        base = {"restarts": 0, "started": now(), "config": host_config(),
                "image": "grafana/promtail:3.6.11", "hash": state["hash"],
                "mounts": ["salesanchor-promtail-positions"]}
        if n < len(rcs) and rcs[n]:
            state["containers"] = [dict(base, id="new%d" % n, status="created")]
            done(rcs[n])
        statuses = state.get("new_status", [])
        status = statuses[n] if n < len(statuses) else "running"
        state["containers"] = [dict(base, id="new%d" % n, status=status)]
        done()

if args[0] == "inspect":
    fmt, c = args[2], find(args[3])
    if ".Mounts" in fmt:
        done(0, "\n".join(c["mounts"]))
    if ".State.Status" in fmt:
        done(0, c["status"])
    if ".State.Running" in fmt:
        done(0, "true" if c["status"] in ("running", "restarting") else "false")
    if ".RestartCount" in fmt:
        done(0, str(c["restarts"]))
    if ".State.StartedAt" in fmt:
        done(0, c["started"])
    if "config-hash" in fmt:
        done(0, c["hash"])
    if ".Config.Image" in fmt:
        done(0, c["image"])
    done(1)

if args[0] == "stop":
    find(args[1])["status"] = "exited"
    done()

if args[0] == "start":
    c = find(args[1])
    if state.get("start_rc"):
        done(state["start_rc"])
    c["status"] = "running"
    done()

if args[0] == "exec" and args[2] == "cat":
    c = find(args[1])
    if state.get("exec_rc"):
        done(state["exec_rc"])
    sys.stdout.write(c["config"])
    done()

if args[0] == "cp":
    cid, path = args[1].split(":", 1)
    find(cid)
    if path == "/tmp/positions.yaml":
        if state.get("kill_on_positions_cp"):
            os.kill(os.getppid(), signal.SIGTERM)
        open(args[2], "w").write(state["positions"])
    else:
        # 本物と同じ: 1 つのファイルの取り付けで手元が置き換わると、cp は手元の中身を返す
        open(args[2], "w").write(host_config())
    done()

if args[0] == "volume":
    if args[1] == "inspect":
        done(0 if state["volume"] else 1)
    state["volume"] = True
    done()

done(99)
'''

FAKE_CURL = r'''
import json, os, sys

d = os.environ["FAKE_DIR"]
with open(os.path.join(d, "calls.log"), "a") as f:
    f.write("curl " + " ".join(sys.argv[1:]) + "\n")
state = json.load(open(os.path.join(d, "state.json")))
replies = state.get("loki", [5])
i = state.get("loki_i", 0)
state["loki_i"] = i + 1
json.dump(state, open(os.path.join(d, "state.json"), "w"))
reply = replies[min(i, len(replies) - 1)]
if reply == "fail":
    sys.exit(28)
result = [] if reply == 0 else [{"metric": {}, "value": [0, str(reply)]}]
print(json.dumps({"status": "success", "data": {"resultType": "vector", "result": result}}))
'''

FAKE_SLEEP = r'''
import json, os, sys

d = os.environ["FAKE_DIR"]
with open(os.path.join(d, "calls.log"), "a") as f:
    f.write("sleep " + " ".join(sys.argv[1:]) + "\n")
path = os.path.join(d, "state.json")
state = json.load(open(path))
for c in state["containers"]:
    c["restarts"] += state.get("restarts_on_sleep", 0)
json.dump(state, open(path, "w"))
'''


def promtail_config(replaces=None, filename="/var/lib/promtail/positions.yaml"):
    """係ごとの replace の段の数を指定して、試験用の設定を作る。"""
    text = "positions:\n  filename: %s\n\nscrape_configs:\n" % filename
    for job, count in (replaces or {"docker": 0, "containers": 0}).items():
        text += "  - job_name: %s\n    pipeline_stages:\n      # - replace: 注釈は数えない\n" % job
        for _ in range(count):
            text += "      - replace:\n          expression: 'x=(y)'\n          replace: '***'\n"
    return text


def container(config, **kw):
    base = {"id": "old", "status": "running", "restarts": 0,
            "started": "2026-12-01T00:00:00.000000Z", "config": config,
            "image": IMAGE, "hash": HASH, "mounts": [VOLUME]}
    base.update(kw)
    return base


class ScriptCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="promtail-apply-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = os.path.join(self.tmp, "repo")
        self.bin = os.path.join(self.tmp, "bin")
        self.work = os.path.join(self.tmp, "work")
        os.makedirs(os.path.join(self.repo, "monitoring", "promtail"))
        os.makedirs(self.bin)
        os.makedirs(self.work)
        shutil.copy(os.path.join(ROOT, EXPORTERS), self.repo)
        self.good = os.path.join(self.tmp, "good.yml")
        for name, body in (("docker", FAKE_DOCKER), ("curl", FAKE_CURL), ("sleep", FAKE_SLEEP)):
            path = os.path.join(self.bin, name)
            with open(path, "w") as f:
                f.write("#!%s\n%s" % (sys.executable, body))
            os.chmod(path, 0o755)
        self.config = promtail_config()
        self.write_config(self.config)

    def write_config(self, text):
        self.config = text
        with open(os.path.join(self.repo, CONFIG_REL), "w") as f:
            f.write(text)

    def write_good(self, text):
        with open(self.good, "w") as f:
            f.write(text)

    def read(self, path):
        with open(path) as f:
            return f.read()

    def old(self, **kw):
        return container(kw.pop("config", self.config), **kw)

    def unmigrated(self, **kw):
        return self.old(mounts=[], **kw)

    def run_script(self, containers, env_extra=None, **kw):
        state = {"containers": containers, "hash": HASH, "ups": 0, "volume": False,
                 "positions": POSITIONS_PLAIN}
        state.update(kw)
        with open(os.path.join(self.tmp, "state.json"), "w") as f:
            json.dump(state, f)
        env = dict(os.environ)
        env.update({
            "PATH": self.bin + os.pathsep + env["PATH"],
            "FAKE_DIR": self.tmp,
            "TMPDIR": self.work,
            "PROMTAIL_APPLY_WAIT_SECONDS": "0",
            "PROMTAIL_APPLY_RETRY_SECONDS": "0",
            "PROMTAIL_APPLY_GOOD_FILE": self.good,
        })
        env.pop("PROMTAIL_APPLY_LOKI_URL", None)
        if env_extra:
            env.update(env_extra)
        proc = subprocess.run(["bash", SCRIPT], cwd=self.repo, env=env, capture_output=True,
                              text=True, timeout=60)
        self.out = proc.stdout + proc.stderr
        log = os.path.join(self.tmp, "calls.log")
        self.calls = self.read(log).splitlines() if os.path.exists(log) else []
        with open(os.path.join(self.tmp, "state.json")) as f:
            self.state = json.load(f)
        return proc.returncode

    def find(self, text):
        return [c for c in self.calls if text in c]

    def index(self, text):
        for i, c in enumerate(self.calls):
            if text in c:
                return i
        self.fail("呼ばれていない: %s\n%s" % (text, "\n".join(self.calls)))

    def ups(self):
        return self.find(UP)

    def result(self):
        return self.out.strip().splitlines()[-1]


class MigrationTests(ScriptCase):
    def test_first_run_order(self):
        rc = self.run_script([self.unmigrated()])
        self.assertEqual(rc, 0, self.out)
        order = [self.index("docker stop old"), self.index("docker cp old:/tmp/positions.yaml"),
                 self.index("docker volume create " + VOLUME),
                 self.index("cat > /var/lib/promtail/positions.yaml"),
                 self.index("wc -l < /var/lib/promtail/positions.yaml"), self.index(UP)]
        self.assertEqual(order, sorted(order))
        self.assertEqual(self.read(os.path.join(self.tmp, "volume_positions")), POSITIONS_PLAIN)
        self.assertEqual(self.result(),
                         "PROMTAIL_APPLY_RESULT=ok recreated=1 migrated=1 restored=0")

    def test_long_key_positions_only(self):
        rc = self.run_script([self.unmigrated()], positions=POSITIONS_LONG_KEY)
        self.assertEqual(rc, 0, self.out)
        self.assertIn("migrated=1", self.result())
        self.assertEqual(len(self.ups()), 1)

    def test_write_failure_starts_old_and_no_up(self):
        rc = self.run_script([self.unmigrated()], write_rc=1)
        self.assertNotEqual(rc, 0)
        self.assertTrue(self.find("docker start old"), self.out)
        self.assertEqual(self.ups(), [])
        self.assertIn("RESULT=failed", self.result())

    def test_interrupted_starts_old(self):
        rc = self.run_script([self.unmigrated()], kill_on_positions_cp=True)
        self.assertNotEqual(rc, 0)
        self.assertTrue(self.find("docker start old"), self.out)
        self.assertEqual(self.ups(), [])
        self.assertIn("RESULT=failed", self.result())

    def test_stopped_container_is_migrated_without_stop(self):
        rc = self.run_script([self.unmigrated(status="exited")])
        self.assertEqual(rc, 0, self.out)
        self.assertTrue(self.find("compose ps -aq promtail"))
        self.assertTrue(self.find("docker cp old:/tmp/positions.yaml"))
        self.assertEqual(self.find("docker stop"), [])
        self.assertEqual(len(self.ups()), 1)

    def test_no_container_creates_volume_then_up(self):
        rc = self.run_script([])
        self.assertEqual(rc, 0, self.out)
        self.assertLess(self.index("docker volume create " + VOLUME), self.index(UP))
        self.assertEqual(self.find("docker cp old:"), [])


class RecreateDecisionTests(ScriptCase):
    def test_config_only_change(self):
        rc = self.run_script([self.old(config=self.config + "# old\n")])
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(len(self.ups()), 1)
        self.assertEqual(self.find("docker stop"), [])

    def test_inner_config_is_read_with_exec_not_cp(self):
        # 入れ物の中は古いまま、cp なら手元と同じ中身が返る場合
        rc = self.run_script([self.old(config=self.config + "# old\n")])
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(len(self.ups()), 1, self.out)
        self.assertTrue(self.find("docker exec old cat /etc/promtail/config.yml"), self.out)
        self.assertEqual([c for c in self.calls
                          if c.startswith("docker cp ") and ":/etc/promtail/config.yml" in c], [])

    def test_exec_failure_recreates(self):
        rc = self.run_script([self.old()], exec_rc=1)
        self.assertEqual(len(self.ups()), 1, self.out)
        self.assertIn("入れ物の中の設定を読めない", self.out)
        # 作り直した後の確かめも読めないので失敗で終わる
        self.assertNotEqual(rc, 0)

    def test_nothing_changed(self):
        rc = self.run_script([self.old()])
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(self.ups(), [])
        self.assertIn("recreated=0", self.result())

    def test_compose_definition_only_change(self):
        rc = self.run_script([self.old(hash="b" * 64)])
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(len(self.ups()), 1)

    def test_two_word_hash_compares_second_word(self):
        rc = self.run_script([self.old()])
        self.assertEqual(rc, 0, self.out)
        self.assertTrue(self.find("compose config --hash promtail"))
        self.assertEqual(self.ups(), [])

    def test_restarting_is_not_running(self):
        rc = self.run_script([self.old(status="restarting")])
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(len(self.ups()), 1)

    def test_two_containers_skip_migration_and_recreate(self):
        rc = self.run_script([self.old(), self.old(id="half", status="created")])
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(self.find("docker stop"), [])
        self.assertEqual(self.find("docker cp old:/tmp"), [])
        self.assertEqual(len(self.ups()), 1)

    def test_two_containers_trap_uses_compose_start(self):
        two = [self.old(), self.old(id="half", status="created")]
        # up が作りかけを残して失敗し、古い入れ物も残る形
        fake = os.path.join(self.bin, "docker")
        body = self.read(fake).replace(
            'state["containers"] = [dict(base, id="new%d" % n, status="created")]',
            'state["containers"].append(dict(base, id="new%d" % n, status="created"))')
        with open(fake, "w") as f:
            f.write(body)
        rc = self.run_script(two, up_rcs=[1])
        self.assertNotEqual(rc, 0)
        self.assertTrue(self.find("compose start promtail"), self.out)
        self.assertEqual(self.find("docker start "), [])


class VerifyTests(ScriptCase):
    def test_b_124_passes(self):
        self.assertEqual(self.run_script([self.old()], b_rc=124), 0, self.out)

    def test_b_0_passes(self):
        self.assertEqual(self.run_script([self.old()], b_rc=0), 0, self.out)

    def test_b_1_fails_before_touching(self):
        rc = self.run_script([self.unmigrated()], b_rc=1)
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.find("docker stop"), [])
        self.assertEqual(self.ups(), [])

    def test_docker_run_has_loki_url(self):
        self.run_script([self.old()])
        runs = self.find("-dry-run")
        self.assertEqual(len(runs), 2)
        for line in runs:
            self.assertIn("-e PROMTAIL_LOKI_URL=http://127.0.0.1:1/x", line)
            self.assertIn("-config.expand-env=true", line)

    def test_replace_present_and_redacted_passes(self):
        self.write_config(promtail_config({"docker": 1}))
        self.assertEqual(self.run_script([self.old()], a_redacts=True), 0, self.out)

    def test_replace_present_and_not_redacted_fails(self):
        self.write_config(promtail_config({"docker": 1}))
        rc = self.run_script([self.old()])
        self.assertNotEqual(rc, 0)
        self.assertIn("伏せ字が効いていない", self.out)
        self.assertNotIn("FAKEVALUE", self.out)
        self.assertEqual(self.ups(), [])

    def test_a_empty_once_then_passes(self):
        rc = self.run_script([self.old()], a_empty_runs=1)
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(len(self.find("-stdin")), 2)
        self.assertIn("確かめ(a) 1回目: 番号=0 結果の行=0", self.out)
        self.assertIn("確かめ(a) 2回目: 番号=0 結果の行=1", self.out)
        self.assertEqual(self.calls.count("sleep 10"), 1)
        self.assertNotIn("FAKEVALUE", self.out)

    def test_a_empty_three_times_fails_before_touching(self):
        rc = self.run_script([self.unmigrated()], a_empty_runs=5)
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.find("-stdin")), 3)
        self.assertIn("確かめ(a)が3回とも不合格", self.out)
        self.assertEqual(self.find("docker stop"), [])
        self.assertEqual(self.ups(), [])
        self.assertEqual(self.result(),
                         "PROMTAIL_APPLY_RESULT=failed recreated=0 migrated=0 restored=0")
        self.assertNotIn("FAKEVALUE", self.out)

    def test_a_tries_env_is_used(self):
        rc = self.run_script([self.old()], env_extra={"PROMTAIL_APPLY_A_TRIES": "1"},
                             a_empty_runs=5)
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.find("-stdin")), 1)
        self.assertNotIn("sleep 10", self.calls)
        self.assertNotIn("FAKEVALUE", self.out)


class RunningCheckTests(ScriptCase):
    def changed(self, **kw):
        """設定だけが違う今の入れ物（作り直しに進む）。"""
        return self.old(config="old\n", **kw)

    def test_restart_loop_restores_good(self):
        good = promtail_config() + "# good\n"
        self.write_good(good)
        rc = self.run_script([self.changed()], new_status=["restarting"])
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.ups()), 2, self.out)
        self.assertEqual(self.read(os.path.join(self.repo, CONFIG_REL)), good)
        self.assertEqual(self.result(),
                         "PROMTAIL_APPLY_RESULT=failed recreated=1 migrated=0 restored=1")

    def test_restart_loop_without_good_does_not_restore(self):
        rc = self.run_script([self.changed()], new_status=["restarting"])
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.ups()), 1, self.out)
        self.assertIn("restored=0", self.result())

    def test_restart_loop_with_tmp_good_does_not_restore(self):
        self.write_good(promtail_config(filename="/tmp/positions.yaml"))
        rc = self.run_script([self.changed()], new_status=["restarting"])
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.ups()), 1, self.out)
        self.assertEqual(self.read(os.path.join(self.repo, CONFIG_REL)), self.config)

    def test_loki_unreachable_no_restore(self):
        self.write_good(promtail_config() + "# good\n")
        rc = self.run_script([self.changed()], loki=[0])
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.ups()), 1, self.out)

    def test_loki_query_failure_no_restore(self):
        self.write_good(promtail_config() + "# good\n")
        rc = self.run_script([self.changed()], loki=["fail"])
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.ups()), 1, self.out)
        self.assertIn("RESULT=failed", self.result())

    def test_query_has_30s_limit(self):
        rc = self.run_script([self.old()], loki=["fail"])
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.find("curl ")), 1)
        self.assertIn("--max-time 30", self.find("curl ")[0])

    def test_all_passed_writes_good(self):
        rc = self.run_script([self.changed()])
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(self.read(self.good), self.config)

    def test_unchanged_queries_last_60_minutes(self):
        rc = self.run_script([self.old(started="2026-10-29T00:00:00.000000Z")])
        self.assertEqual(rc, 0, self.out)
        self.assertIn("[3600s]", self.find("curl ")[0])

    def test_past_restart_without_increase_passes(self):
        rc = self.run_script([self.old(restarts=1)])
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(self.ups(), [])

    def test_restart_increase_fails_without_restore(self):
        self.write_good(promtail_config() + "# good\n")
        rc = self.run_script([self.old(restarts=1)], restarts_on_sleep=1)
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.ups(), [])

    def test_empty_result_is_zero_and_retried_until_arrives(self):
        rc = self.run_script([self.changed()], loki=[0, 0, 7])
        self.assertEqual(rc, 0, self.out)
        self.assertEqual(len(self.find("curl ")), 3)
        self.assertIn("行の数=0", self.out)

    def test_empty_result_retried_4_times_then_fails(self):
        rc = self.run_script([self.changed()], loki=[0])
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.find("curl ")), 5)

    def test_up_failure_restores_when_good_is_enough(self):
        self.write_good(promtail_config() + "# good\n")
        rc = self.run_script([self.changed()], up_rcs=[1])
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.ups()), 2, self.out)
        self.assertIn("restored=1", self.result())

    def test_up_failure_without_good_trap_starts_refetched(self):
        rc = self.run_script([self.changed()], up_rcs=[1])
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.ups()), 1, self.out)
        self.assertTrue(self.find("docker start new0"), self.out)
        self.assertEqual(self.find("docker start old"), [])

    def test_good_with_fewer_replaces_is_not_restored(self):
        self.write_good(promtail_config({"docker": 2, "containers": 0}))
        self.write_config(promtail_config({"docker": 2, "containers": 1}))
        rc = self.run_script([self.changed()], new_status=["restarting"], a_redacts=True)
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.ups()), 1, self.out)
        self.assertIn("伏せ字の段が今の設定より少ない", self.out)

    def test_good_missing_a_job_counts_as_zero(self):
        self.write_good(promtail_config({"docker": 3}))
        self.write_config(promtail_config({"docker": 1, "containers": 1}))
        rc = self.run_script([self.changed()], new_status=["restarting"], a_redacts=True)
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.ups()), 1, self.out)

    def test_good_with_more_replaces_is_restored(self):
        self.write_good(promtail_config({"docker": 2, "containers": 1}))
        self.write_config(promtail_config({"docker": 1, "containers": 1}))
        rc = self.run_script([self.changed()], new_status=["restarting"], a_redacts=True)
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.ups()), 2, self.out)

    def test_migrated_up_failure_and_start_failure_still_cleans_up(self):
        self.write_good(promtail_config({"docker": 0}))
        self.write_config(promtail_config({"docker": 1}))
        rc = self.run_script([self.changed()], up_rcs=[1], start_rc=1, a_redacts=True)
        self.assertNotEqual(rc, 0)
        self.assertTrue(self.find("docker start new0"), self.out)
        self.assertIn("promtail が止まったまま", self.out)
        self.assertIn("RESULT=failed", self.result())
        self.assertEqual(os.listdir(self.work), [])


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, ".github", "workflows", "deploy.yml")) as f:
            cls.deploy_text = f.read()
        with open(os.path.join(ROOT, ".github", "workflows", "monitoring-check.yml")) as f:
            cls.check_text = f.read()
        cls.steps = yaml.safe_load(cls.deploy_text)["jobs"]["deploy"]["steps"]
        yaml.safe_load(cls.check_text)
        cls.names = [s.get("name", "") for s in cls.steps]

    def step(self, name):
        return self.steps[self.names.index(name)]

    def test_promtail_step_position_and_settings(self):
        step = next(s for s in self.steps if s.get("id") == "promtail_apply")
        i = self.steps.index(step)
        self.assertGreater(i, self.names.index("Finalize (health check + cleanup)"))
        self.assertLess(i, self.names.index("Fail if nginx recreate failed"))
        self.assertIs(step["continue-on-error"], True)
        self.assertTrue(step["with"]["command_timeout"])
        self.assertIn("timeout 8m bash monitoring/scripts/promtail_apply.sh", step["with"]["script"])
        self.assertIn("steps.deploy_vps.outcome == 'success'", step["if"])
        self.assertEqual(self.step("Deploy to VPS (code + env + docker compose)")["id"],
                         "deploy_vps")

    def test_notify_is_last_step_without_exit_1(self):
        self.assertEqual(self.names[-1], "Notify promtail apply failed")
        self.assertNotIn("exit 1", self.steps[-1]["run"])

    def test_promtail_removed_from_app_up_and_rollback(self):
        self.assertNotIn("node-exporter promtail", self.deploy_text)
        finalize = self.step("Finalize (health check + cleanup)")["with"]["script"]
        self.assertIn("grep -vx promtail", finalize)

    def test_monitoring_check_runs_this_test(self):
        self.assertIn("python3 monitoring/scripts/tests/test_promtail_apply.py -v",
                      self.check_text)
        self.assertIn(r"\.github/workflows/deploy\.yml", self.check_text)


def docker_usable():
    if not shutil.which("docker"):
        return False
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class RealImageTests(unittest.TestCase):
    """本物の docker と promtail の像を使う。docker が使えなければ CI では失敗、ほかは skip。"""

    @classmethod
    def setUpClass(cls):
        if docker_usable():
            return
        if os.environ.get("CI") == "true":
            raise AssertionError("CI なのに docker が使えない")
        raise unittest.SkipTest("docker が使えないため、本物の像の試験を飛ばす")

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="promtail-real-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def promtail(self, config_text, extra, stdin=None, limit=None):
        path = os.path.join(self.tmp, "config.yml")
        with open(path, "w") as f:
            f.write(config_text)
        cmd = ["docker", "run", "--rm"] + (["-i"] if stdin is not None else []) + [
            "-e", "PROMTAIL_LOKI_URL=http://127.0.0.1:1/x",
            "-v", path + ":/etc/promtail/config.yml:ro", IMAGE,
            "-config.file=/etc/promtail/config.yml", "-config.expand-env=true"] + extra
        if limit:
            cmd = ["timeout", str(limit)] + cmd
        return subprocess.run(cmd, input=stdin, capture_output=True, text=True, timeout=200)

    def current_config(self):
        with open(os.path.join(ROOT, CONFIG_REL)) as f:
            return f.read()

    def test_a_correct_config(self):
        proc = self.promtail(self.current_config(), ["-stdin", "-dry-run"],
                             stdin="promtail-apply-check password=FAKEVALUE1234567890\n")
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertEqual(sum("}\t" in line for line in proc.stdout.splitlines()), 1)

    def test_b_correct_config(self):
        proc = self.promtail(self.current_config(), ["-dry-run"], limit=20)
        self.assertEqual(proc.returncode, 124, proc.stderr[-2000:])

    def test_b_broken_fourth_job(self):
        good = "expression: (?P<container_name>[a-zA-Z0-9_-]+)"
        config = self.current_config()
        self.assertIn(good, config)
        broken = config.replace(good, "expression: (?P<container_name>[a-z")
        proc = self.promtail(broken, ["-dry-run"], limit=20)
        self.assertEqual(proc.returncode, 1, proc.stderr[-2000:])

    def test_c_write_positions_into_volume(self):
        volume = "promtail-apply-test-%d" % os.getpid()
        subprocess.run(["docker", "volume", "create", volume], check=True, capture_output=True)
        self.addCleanup(subprocess.run, ["docker", "volume", "rm", volume], capture_output=True)
        base = ["docker", "run", "--rm", "-i", "-v", volume + ":/var/lib/promtail",
                "--entrypoint", "sh", IMAGE, "-c"]
        data = POSITIONS_LONG_KEY + POSITIONS_PLAIN
        subprocess.run(base + ["cat > /var/lib/promtail/positions.yaml"], input=data, text=True,
                       check=True, capture_output=True, timeout=200)
        proc = subprocess.run(base + ["wc -l < /var/lib/promtail/positions.yaml"], input="",
                              text=True, check=True, capture_output=True, timeout=200)
        self.assertEqual(int(proc.stdout.strip()), data.count("\n"))

    def test_d_compose_hash_form(self):
        proc = subprocess.run(
            ["docker", "compose", "-f", "docker-compose.yml", "-f", EXPORTERS,
             "config", "--hash", "promtail"],
            cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, textwrap.shorten(proc.stderr, 2000))
        self.assertRegex(proc.stdout.strip(), r"^promtail [0-9a-f]{64}$")

    def test_e_single_file_mount_after_replace(self):
        # 手元のファイルが置き換わると、入れ物の中は古いまま・cp は手元の新しい中身を返す
        path = os.path.join(self.tmp, "config.yml")
        with open(path, "w") as f:
            f.write("OLD\n")
        name = "promtail-apply-mount-%d" % os.getpid()
        self.addCleanup(subprocess.run, ["docker", "rm", "-f", name], capture_output=True)
        subprocess.run(["docker", "run", "-d", "--name", name,
                        "-v", path + ":/etc/promtail/config.yml:ro",
                        "--entrypoint", "sh", IMAGE, "-c", "sleep 300"],
                       check=True, capture_output=True, timeout=200)
        with open(path + ".new", "w") as f:
            f.write("NEW\n")
        os.replace(path + ".new", path)
        inner = subprocess.run(["docker", "exec", name, "cat", "/etc/promtail/config.yml"],
                               capture_output=True, text=True, check=True, timeout=60)
        self.assertEqual(inner.stdout, "OLD\n")
        copied = os.path.join(self.tmp, "copied.yml")
        subprocess.run(["docker", "cp", name + ":/etc/promtail/config.yml", copied],
                       capture_output=True, check=True, timeout=60)
        with open(copied) as f:
            self.assertEqual(f.read(), "NEW\n")


if __name__ == "__main__":
    unittest.main()
