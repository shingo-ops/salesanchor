#!/usr/bin/env python3
"""scripts/ops/ai_wake.py の試験（ADR-1012 段階4 便4b）。通信は使わない（API と /fire は偽物）。"""
import importlib.util
import io
import json
import socket
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("ai_wake", ROOT / "scripts" / "ops" / "ai_wake.py")
aw = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(aw)

OPS_TOKEN = "fake-ops-token-aaa111"
CASE_TOKEN = "fake-case-token-bbb222"
FIRE_TOKEN = "fake-fire-token-ccc333"
ROUTINE_ID = "routine_fake_ddd444"
SECRETS = (OPS_TOKEN, CASE_TOKEN, FIRE_TOKEN)
INC_A = "11111111-1111-4111-8111-111111111111"
INC_B = "22222222-2222-4222-8222-222222222222"


def ago(**kw):
    return datetime.now(timezone.utc) - timedelta(**kw)


def ev(step, inc=INC_A, n=1, at=None, note="PO: 直して", reason=None):
    at = at or ago(minutes=2)
    rnd = {"step": step, "n": n, "at": at.isoformat()}
    if reason:
        rnd["reason"] = reason
    return {
        "id": f"{step}-{inc}-{n}-{at.timestamp()}",
        "incident_id": inc,
        "occurred_at": at.isoformat(),
        "kind": "ai",
        "detail": {"note": note, "round": rnd},
    }


def report(kind="investigation", status="reported", proposal=None):
    return {"kind": kind, "status": status, "proposal": proposal}


class FakeApi:
    def __init__(self, events=None, reports=None, halt=False, fail_post_steps=(), control_error=False):
        self.events = events or {}
        self.reports = reports if reports is not None else {INC_A: [report(proposal={"手順": "直す"})]}
        self.halt = halt
        self.fail_post_steps = fail_post_steps
        self.control_error = control_error
        self.calls = []

    def __call__(self, method, path, token, body=None):
        self.calls.append((method, path, token, body))
        if path == "/ops/control":
            if self.control_error:
                raise aw.ApiError("GET /ops/control -> HTTP 500")
            return {"halt_all": self.halt}
        if path.startswith("/ops/events?"):
            step = path.split("round_step=")[1].split("&")[0]
            return {"items": self.events.get(step, [])}
        if path.endswith("/reports"):
            inc = path.split("/")[3]
            return {"items": self.reports.get(inc, [])}
        if method == "POST":
            step = body["round"]["step"]
            if step in self.fail_post_steps:
                raise aw.ApiError("POST -> HTTP 500")
            return {}
        raise AssertionError(f"unexpected call {method} {path}")

    def posts(self):
        return [c[3] for c in self.calls if c[0] == "POST"]

    def post_steps(self):
        return [(p["round"]["step"], p["round"].get("reason")) for p in self.posts()]


class AIWakeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.env = self.dir / "env"
        self.write_env()
        for target, value in (
            ("TEXTFILE_DIR", str(self.dir)),
            ("ENV_FILE", str(self.env)),
            ("LIMIT_PER_HOUR", 20),
            ("LIMIT_PER_DAY", 20),
        ):
            p = mock.patch.object(aw, target, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(aw, "code_version", return_value="abc123def")
        p.start()
        self.addCleanup(p.stop)

    def write_env(self, fire_token=FIRE_TOKEN, routine=ROUTINE_ID):
        self.env.write_text(
            f"OTHER=zzz-other\nOPS_API_TOKEN='{OPS_TOKEN}'\nCASE_ADMIN_TOKEN={CASE_TOKEN}\n"
            f"AI_WAKE_EXECUTE_FIRE_TOKEN={fire_token}\nAI_WAKE_EXECUTE_ROUTINE_ID={routine}\n",
            encoding="utf-8",
        )

    def run_main(self, api, fire_result="200"):
        fire = mock.Mock(side_effect=fire_result) if isinstance(fire_result, Exception) else mock.Mock(return_value=fire_result)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(aw, "api", api), mock.patch.object(aw, "fire", fire), redirect_stdout(out), redirect_stderr(err):
            rc = aw.main()
        return rc, fire, out.getvalue(), err.getvalue()

    def prom(self, name):
        return (self.dir / name).read_text(encoding="utf-8")

    def exists(self, name):
        return (self.dir / name).exists()

    # W1
    def test_w01_halted(self):
        api = FakeApi(events={"approve": [ev("approve")]}, halt=True)
        rc, fire, out, _ = self.run_main(api)
        self.assertEqual(rc, 0)
        fire.assert_not_called()
        self.assertEqual(api.posts(), [])
        self.assertIn("salesanchor_ai_wake_halted 1", self.prom("ai_wake_run.prom"))
        self.assertEqual(len(out.strip().splitlines()), 1)

    # W2
    def test_w02_limit_day_and_hour(self):
        wakes = [ev("wake", INC_B, n=i + 1, at=ago(minutes=5 + i)) for i in range(20)]
        api = FakeApi(events={"approve": [ev("approve")], "wake": wakes})
        rc, fire, _, _ = self.run_main(api)
        self.assertEqual(rc, 0)
        fire.assert_not_called()
        self.assertEqual(api.post_steps(), [("wake_skipped", "limit")])
        self.assertTrue(self.exists("ai_wake_skipped.prom"))
        # 1 時間の数え方: 1 時間より前の wake は 1 時間の数に入らない
        old = [ev("wake", INC_B, n=i + 1, at=ago(hours=2, minutes=i)) for i in range(5)]
        recent = [ev("wake", INC_B, n=50 + i, at=ago(minutes=3 + i)) for i in range(2)]
        day, hour = aw.count_wakes(old + recent, aw.now_utc())
        self.assertEqual((day, hour), (7, 2))
        with mock.patch.object(aw, "LIMIT_PER_HOUR", 2), mock.patch.object(aw, "LIMIT_PER_DAY", 20):
            api2 = FakeApi(events={"approve": [ev("approve")], "wake": old + recent})
            _, fire2, _, _ = self.run_main(api2)
        fire2.assert_not_called()
        self.assertEqual(api2.post_steps(), [("wake_skipped", "limit")])
        # 1 日の上限だけ: wake 20 件がすべて 1 時間より前（2〜21 時間前）
        spread = [ev("wake", INC_B, n=i + 1, at=ago(hours=2 + i)) for i in range(20)]
        self.assertEqual(aw.count_wakes(spread, aw.now_utc()), (20, 0))
        api3 = FakeApi(events={"approve": [ev("approve")], "wake": spread})
        _, fire3, _, _ = self.run_main(api3)
        fire3.assert_not_called()
        self.assertEqual(api3.post_steps(), [("wake_skipped", "limit")])

    # W3
    def test_w03_one_wake_per_approve(self):
        for step in aw.HANDLED_STEPS:
            api = FakeApi(events={"approve": [ev("approve")], step: [ev(step)]})
            _, fire, _, _ = self.run_main(api)
            fire.assert_not_called()
            self.assertEqual(api.posts(), [], step)
        api = FakeApi(events={"approve": [ev("approve", n=1), ev("approve", n=2)], "wake": [ev("wake", n=1)]})
        _, fire, _, _ = self.run_main(api)
        fire.assert_called_once()
        self.assertEqual(api.posts()[0]["round"]["n"], 2)

    # W4
    def test_w04_no_ticket(self):
        api = FakeApi(events={"approve": [ev("approve")]})
        _, fire, _, _ = self.run_main(api)
        fire.assert_called_once()
        for _, path, _, _ in api.calls:
            self.assertNotIn("ticket", path)
        sent = fire.call_args[0][2]
        self.assertNotIn("ticket", sent.lower())
        self.assertNotIn("札", sent)

    # W5
    def test_w05_fire_400(self):
        api = FakeApi(events={"approve": [ev("approve")]})
        rc, fire, _, _ = self.run_main(api, "400")
        self.assertEqual(rc, 0)
        self.assertEqual([s for s, _ in api.post_steps()], ["wake", "wake_failed"])
        self.assertEqual(api.posts()[1]["note"], "role=execute http=400")
        self.assertTrue(self.exists("ai_wake_skipped.prom"))
        self.assertIn("salesanchor_ai_wake_skipped_timestamp_seconds", self.prom("ai_wake_skipped.prom"))

    # W6
    def test_w06_no_secrets(self):
        for result in ("200", "400", "timeout"):
            api = FakeApi(events={"approve": [ev("approve")]})
            _, _, out, err = self.run_main(api, result)
            blob = out + err + json.dumps(api.posts(), ensure_ascii=False)
            for name in ("ai_wake_run.prom", "ai_wake_skipped.prom"):
                if self.exists(name):
                    blob += self.prom(name)
            for s in SECRETS + (ROUTINE_ID,):
                self.assertEqual(blob.count(s), 0, (result, s))
        api = FakeApi(control_error=True)
        _, _, out, err = self.run_main(api)
        for s in SECRETS:
            self.assertNotIn(s, out + err)

    # W7
    def test_w07_full(self):
        api = FakeApi(reports={INC_A: [report(proposal="あ" * 8000)]}, events={"approve": [ev("approve")]})
        _, fire, _, _ = self.run_main(api)
        fire.assert_not_called()
        self.assertEqual(api.post_steps(), [("wake_skipped", "full")])
        self.assertTrue(self.exists("ai_wake_skipped.prom"))

    # W8
    def test_w08_wake_note_fails(self):
        api = FakeApi(events={"approve": [ev("approve")]}, fail_post_steps=("wake",))
        rc, fire, _, err = self.run_main(api)
        self.assertEqual(rc, 1)
        fire.assert_not_called()
        self.assertFalse(self.exists("ai_wake_run.prom"))
        self.assertEqual(len(err.strip().splitlines()), 1)

    # W9
    def test_w09_failed_not_retried(self):
        failed = [ev("wake", at=ago(minutes=1)), ev("wake_failed", at=ago(minutes=1))]
        api = FakeApi(events={"approve": [ev("approve")], "wake": failed[:1], "wake_failed": failed[1:]})
        _, fire, _, _ = self.run_main(api)
        fire.assert_not_called()
        self.assertEqual(api.posts(), [])

    # W10
    def test_w10_limit_skip_not_repeated(self):
        wakes = [ev("wake", INC_B, n=i + 1, at=ago(minutes=5 + i)) for i in range(20)]
        api = FakeApi(events={"approve": [ev("approve")], "wake": wakes, "wake_skipped": [ev("wake_skipped", reason="limit")]})
        _, fire, _, _ = self.run_main(api)
        fire.assert_not_called()
        self.assertEqual(api.posts(), [])

    # W11
    def test_w11_timeout(self):
        api = FakeApi(events={"approve": [ev("approve")]})
        _, _, _, _ = self.run_main(api, "timeout")
        self.assertEqual([s for s, _ in api.post_steps()], ["wake", "wake_failed"])
        self.assertEqual(api.posts()[1]["note"], "role=execute http=timeout")
        with mock.patch.object(aw.urllib.request, "urlopen", side_effect=socket.timeout()):
            self.assertEqual(aw.fire("t", "r", "x"), "timeout")

    # W12
    def test_w12_no_usable_report(self):
        cases = [
            {},
            {INC_A: [report(status="investigating", proposal={"a": 1})]},
            {INC_A: [report(proposal=None)]},
            {INC_A: [report(proposal="  ")]},
            {INC_A: [report(proposal=[])]},
            {INC_A: [report(proposal={})]},
            {INC_A: [report(kind="verification", proposal={"a": 1})]},
        ]
        for reports in cases:
            api = FakeApi(events={"approve": [ev("approve")]}, reports=reports)
            _, fire, _, _ = self.run_main(api)
            fire.assert_not_called()
            self.assertEqual(api.post_steps(), [("wake_skipped", "no_report")], reports)
            self.assertTrue(self.exists("ai_wake_skipped.prom"))
        api = FakeApi(events={"approve": [ev("approve")], "wake_skipped": [ev("wake_skipped")]}, reports={})
        _, fire, _, _ = self.run_main(api)
        fire.assert_not_called()
        self.assertEqual(api.posts(), [])

    # W13
    def test_w13_ensure_ascii_false(self):
        api = FakeApi(reports={INC_A: [report(proposal={"手順": "日本語で直す"})]}, events={"approve": [ev("approve")]})
        _, fire, _, _ = self.run_main(api)
        sent = fire.call_args[0][2]
        self.assertIn('"手順": "日本語で直す"', sent)
        self.assertNotIn("\\u", sent)
        self.assertIn(INC_A, sent)
        self.assertIn("PO: 直して", sent)
        self.assertIn("abc123def", sent)
        # 書き出した後の長さで数える（辞書の書き出しは中身より長くなる）
        proposal = {"手順": "あ" * 7960}
        self.assertLessEqual(len(proposal["手順"]), 8000)
        api = FakeApi(reports={INC_A: [report(proposal=proposal)]}, events={"approve": [ev("approve")]})
        _, fire, _, _ = self.run_main(api)
        fire.assert_not_called()
        self.assertEqual(api.post_steps(), [("wake_skipped", "full")])
        # 整形せず書き出すと 8000 字以下・indent=2 で書き出すと 8000 字超になる形
        proposal = ["あ"] * 1500
        self.assertLessEqual(len(json.dumps(proposal, ensure_ascii=False)), 8000)
        self.assertGreater(len(json.dumps(proposal, ensure_ascii=False, indent=2)), 8000)
        api = FakeApi(reports={INC_A: [report(proposal=proposal)]}, events={"approve": [ev("approve")]})
        _, fire, _, _ = self.run_main(api)
        fire.assert_not_called()
        self.assertEqual(api.post_steps(), [("wake_skipped", "full")])

    # 追加: /fire の設定が空
    def test_x01_fire_not_configured(self):
        for kw in ({"fire_token": ""}, {"routine": ""}):
            self.write_env(**kw)
            api = FakeApi(events={"approve": [ev("approve")]})
            rc, fire, _, err = self.run_main(api)
            self.assertEqual(rc, 1)
            fire.assert_not_called()
            self.assertEqual(api.posts(), [])
            self.assertFalse(self.exists("ai_wake_run.prom"))
        self.write_env()

    # 追加: 候補なしは動いた印だけ・出力は 1 行
    def test_x02_idle(self):
        api = FakeApi()
        rc, fire, out, _ = self.run_main(api)
        self.assertEqual(rc, 0)
        fire.assert_not_called()
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertIn("version=abc123def", out)
        self.assertTrue(self.exists("ai_wake_run.prom"))
        self.assertFalse(self.exists("ai_wake_skipped.prom"))

    # 追加: 成功時は wake を先に書き、/fire の本文は文だけ
    def test_x03_success_order(self):
        api = FakeApi(events={"approve": [ev("approve")]})
        rc, fire, _, _ = self.run_main(api)
        self.assertEqual(rc, 0)
        self.assertEqual(api.post_steps(), [("wake", None)])
        self.assertEqual(api.posts()[0]["note"], "role=execute http=-")
        self.assertEqual(fire.call_args[0][0], FIRE_TOKEN)
        self.assertEqual(fire.call_args[0][1], ROUTINE_ID)
        self.assertFalse(self.exists("ai_wake_skipped.prom"))

    # 追加: 1 回に 1 件だけ、古い approve から
    def test_x04_oldest_first(self):
        api = FakeApi(
            events={"approve": [ev("approve", INC_B, at=ago(minutes=1)), ev("approve", INC_A, at=ago(minutes=9))]},
            reports={INC_A: [report(proposal="a")], INC_B: [report(proposal="b")]},
        )
        _, fire, _, _ = self.run_main(api)
        fire.assert_called_once()
        self.assertEqual(len(api.posts()), 1)
        self.assertIn(INC_A, fire.call_args[0][2])

    # X5: /fire の通信が ValueError・HTTPException で落ちても http=0 を返す
    def test_x05_fire_value_and_http_errors(self):
        for exc in (ValueError("bad"), aw.http.client.HTTPException("bad")):
            with mock.patch.object(aw.urllib.request, "urlopen", side_effect=exc):
                self.assertEqual(aw.fire("t", "r", "x"), "0")

    # X6: wake_failed の注記自体が失敗したら、型名だけの 1 行を標準エラーに出す
    def test_x06_wake_failed_note_fails(self):
        api = FakeApi(events={"approve": [ev("approve")]}, fail_post_steps=("wake_failed",))
        rc, _, _, err = self.run_main(api, "400")
        self.assertEqual(rc, 0)
        self.assertEqual(err.strip().splitlines(), ["ai_wake note wake_failed failed: ApiError"])
        for s in SECRETS + (ROUTINE_ID,):
            self.assertNotIn(s, err)
        self.assertTrue(self.exists("ai_wake_skipped.prom"))


if __name__ == "__main__":
    unittest.main()
