"""role_gate.py（Codex 用の合流の見張り）の試験。設計: docs/handoff/codex-solo-dev/design.md §4-7・§4-11・§7。

- 元のリポジトリの scripts/agent-hooks/review-gate/gate.py を review_gate_detect.py として読ませる（写しでなく元を試す）。
- 本物の gh は呼ばない。偽の gh を PATH の前と --gh の値に置く（手本: scripts/agent-hooks/review-gate/test_review_gate.sh）。
- 止まる形・通る形の大きな一覧は、見本の台本 docs/handoff/codex-solo-dev/sim/role_gate_sim.py.txt の
  stop・passes をそのまま入力にする（同じ文字は1件にまとめる）。期待は止まる 280・通る 121。
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import role_gate

REPO = Path(__file__).resolve().parents[3]
GATE_PY = REPO / "scripts" / "agent-hooks" / "review-gate" / "gate.py"
SIM = REPO / "docs" / "handoff" / "codex-solo-dev" / "sim" / "role_gate_sim.py.txt"
ROLE_GATE_PY = REPO / "tools" / "codex-cli" / "role_gate.py"

MG = "merge"
SALES = "shingo-ops/salesanchor"
HEAD = "0123456789abcdef0123456789abcdef01234567"
OLD = "89abcdef0123456789abcdef0123456789abcdef"
FAKE_GH = """#!/bin/bash
# 偽 gh: pr view と pr checks だけ答える。head は $FAKE_HEAD_FILE。$FAKE_GH_FAIL があれば失敗する。
[ -n "${FAKE_GH_FAIL:-}" ] && exit 1
if [ "$1" = "pr" ] && [ "$2" = "checks" ]; then
  repo=""; prev=""
  for a in "$@"; do [ "$prev" = "--repo" ] && repo="$a"; prev="$a"; done
  [ -z "$repo" ] && exit 1
  if [ -n "${FAKE_CHECKS_JSON:-}" ]; then printf '%s\\n' "$FAKE_CHECKS_JSON"; else echo '[{"name":"t","bucket":"pass"}]'; fi
  exit 0
fi
if [ "$1" = "pr" ] && [ "$2" = "view" ]; then
  prev=""; want_comments=""
  for a in "$@"; do [ "$prev" = "--json" ] && [ "$a" = "comments" ] && want_comments=1; prev="$a"; done
  if [ -n "$want_comments" ]; then
    [ -n "${FAKE_COMMENTS_FAIL:-}" ] && exit 1
    if [ -n "${FAKE_COMMENTS_JSON:-}" ]; then printf '%s\\n' "$FAKE_COMMENTS_JSON"; else printf '{"comments":[{"body":"確認済み：%s"}]}\\n' "$(cat "$FAKE_HEAD_FILE")"; fi
    exit 0
  fi
fi
if [ "$1" = "pr" ] && [ "$2" = "view" ]; then
  repo="o/r"; prev=""
  for a in "$@"; do [ "$prev" = "--repo" ] && repo="$a"; prev="$a"; done
  [ -n "${FAKE_URL_REPO:-}" ] && repo="$FAKE_URL_REPO"
  printf '{"headRefOid":"%s","url":"https://github.com/%s/pull/%s"}\\n' "$(cat "$FAKE_HEAD_FILE")" "$repo" "$3"
  exit 0
fi
exit 1
"""


def form1(n=5, sha=HEAD, repo=SALES):
    return "gh pr %s %d --repo %s --%s --match-head-commit %s" % (MG, n, repo, MG, sha)


class World:
    def __init__(self, tmp_path, monkeypatch):
        self.home = (tmp_path / "home").resolve()
        self.state = self.home / ".codex" / "salesanchor"
        self.sessions = self.home / ".codex" / "sessions"
        self.work = (tmp_path / "work").resolve()
        for d in (self.state, self.sessions, self.work / "docs", self.work / "backend"):
            d.mkdir(parents=True, exist_ok=True)
        bindir = tmp_path / "bin"
        bindir.mkdir()
        self.gh = bindir / "gh"
        self.gh.write_text(FAKE_GH)
        self.gh.chmod(0o755)
        self.head_file = tmp_path / "head"
        self.head_file.write_text(HEAD + "\n")
        monkeypatch.setenv("HOME", str(self.home))
        monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
        monkeypatch.setenv("REVIEW_GATE_GH", str(self.gh))
        monkeypatch.setenv("REVIEW_GATE_DIR", str(tmp_path / "claude-gate"))
        monkeypatch.setenv("FAKE_HEAD_FILE", str(self.head_file))
        for name in ("FAKE_GH_FAIL", "FAKE_URL_REPO", "FAKE_CHECKS_JSON", "ROLE_GATE_DETECT",
                     "FAKE_COMMENTS_FAIL", "FAKE_COMMENTS_JSON"):
            monkeypatch.delenv(name, raising=False)
        self.monkeypatch = monkeypatch
        self.cfg = role_gate.Config(state_dir=self.state, gh=str(self.gh), gate_path=GATE_PY)
        self.environ = {}
        self.n_transcripts = 0

    def set_head(self, sha):
        self.head_file.write_text(sha + "\n")

    def event(self, cmd, **extra):
        ev = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Bash",
              "tool_input": {"command": cmd}, "cwd": str(self.work)}
        ev.update(extra)
        return ev

    def run(self, cmd, **extra):
        return role_gate.process_event(self.event(cmd, **extra), self.cfg, self.environ)

    def transcript(self, text, inside=True):
        self.n_transcripts += 1
        base = self.sessions if inside else self.home / "elsewhere"
        base.mkdir(parents=True, exist_ok=True)
        path = base / ("t%d.jsonl" % self.n_transcripts)
        path.write_text(text)
        return path

    def record(self, pr=5, verdict="APPROVE", sha=HEAD, transcript="auto"):
        if transcript == "auto":
            path = self.transcript("VERDICT: %s on %s PR #%d repo %s\n" % (verdict, sha, pr, SALES))
            transcript = str(path)
        row = {"time": "t", "session_id": "s", "agent_id": "a", "agent_transcript_path": transcript,
               "verdict": verdict, "sha": sha, "pr": pr}
        with open(self.state / "review-verdicts.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def rows(self):
        path = self.state / (MG + "-gate.jsonl")
        if not path.is_file():
            return []
        return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]

    def verdict_rows(self):
        path = self.state / "review-verdicts.jsonl"
        if not path.is_file():
            return []
        return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


@pytest.fixture
def w(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def is_deny(out):
    return bool(out) and out["hookSpecificOutput"]["permissionDecision"] == "deny"


def reason(out):
    return out["hookSpecificOutput"]["permissionDecisionReason"]


def assert_denied(out):
    assert is_deny(out), out
    assert reason(out).startswith("role_gate:")


# ---------------------------------------------------------------- K3: 一致する APPROVE があるときだけ形1が通る

def test_form1_passes_with_matching_approve(w):
    w.record()
    assert w.run(form1()) is None
    last = w.rows()[-1]
    assert (last["kind"], last["decision"], last["pr"], last["sha"]) == ("form1", "allow", 5, HEAD)


def test_form1_without_record_is_denied_and_names_reviewer(w):
    out = w.run(form1())
    assert_denied(out)
    assert "reviewer" in reason(out)
    assert w.rows()[-1]["kind"] == "form1" and w.rows()[-1]["decision"] == "deny"


def test_form1_record_for_old_sha_is_denied(w):
    w.record(sha=OLD)
    assert_denied(w.run(form1()))


def test_form1_revise_is_denied(w):
    w.record(verdict="REVISE")
    assert_denied(w.run(form1()))


def test_form1_latest_record_wins(w):
    w.record(verdict="APPROVE")
    w.record(verdict="REVISE")
    assert_denied(w.run(form1()))
    w.record(verdict="APPROVE")
    assert w.run(form1()) is None


def test_form1_record_for_other_pr_is_denied(w):
    w.record(pr=6)
    assert_denied(w.run(form1(5)))


def test_form1_match_head_commit_differs_from_head(w):
    w.record()
    assert_denied(w.run(form1(sha=OLD)))


def test_form1_head_moved_after_approve(w):
    w.record()
    w.set_head(OLD)
    assert_denied(w.run(form1()))


def test_form1_transcript_missing(w):
    w.record(transcript=str(w.sessions / "nope.jsonl"))
    assert_denied(w.run(form1()))


def test_form1_transcript_outside_sessions(w):
    path = w.transcript("VERDICT: APPROVE on %s PR #5 repo %s\n" % (HEAD, SALES), inside=False)
    w.record(transcript=str(path))
    assert_denied(w.run(form1()))


def test_form1_transcript_without_verdict_line(w):
    path = w.transcript("nothing here\n")
    w.record(transcript=str(path))
    assert_denied(w.run(form1()))


def test_form1_gh_failure_is_denied(w):
    w.record()
    w.monkeypatch.setenv("FAKE_GH_FAIL", "1")
    assert_denied(w.run(form1()))


def test_form1_gh_answers_other_repo_is_denied(w):
    w.record()
    w.monkeypatch.setenv("FAKE_URL_REPO", "other/x")
    assert_denied(w.run(form1()))


@pytest.mark.parametrize("checks", [
    '[{"name":"t","bucket":"fail"}]',
    '[{"name":"a","bucket":"pass"},{"name":"b","bucket":"pending"}]',
    "[]",
    "not json",
])
def test_form1_checks_not_green_or_unreadable(w, checks):
    w.record()
    w.monkeypatch.setenv("FAKE_CHECKS_JSON", checks)
    assert_denied(w.run(form1()))


NO_CONFIRM = "role_gate: PR #5 に今の HEAD の「確認済み：」のコメントがないため止めます。"
NO_READ = "role_gate: PR #5 のコメントを gh で読めないため止めます（再実行してください）。"


def test_form1_without_confirmation_comment_is_denied(w):
    w.record()
    w.monkeypatch.setenv("FAKE_COMMENTS_JSON", '{"comments":[]}')
    out = w.run(form1())
    assert_denied(out)
    assert reason(out) == NO_CONFIRM


def test_form1_confirmation_comment_for_old_head_is_denied(w):
    w.record()
    w.monkeypatch.setenv("FAKE_COMMENTS_JSON", '{"comments":[{"body":"確認済み：%s"}]}' % OLD)
    out = w.run(form1())
    assert_denied(out)
    assert reason(out) == NO_CONFIRM


def test_form1_comments_unreadable_is_denied(w):
    w.record()
    w.monkeypatch.setenv("FAKE_COMMENTS_FAIL", "1")
    out = w.run(form1())
    assert_denied(out)
    assert reason(out) == NO_READ


def test_form1_confirmation_comment_for_current_head_passes(w):
    w.record()
    assert w.run(form1()) is None


def test_form1_checks_skipping_is_ok(w):
    w.record()
    w.monkeypatch.setenv("FAKE_CHECKS_JSON", '[{"name":"a","bucket":"pass"},{"name":"b","bucket":"skipping"}]')
    assert w.run(form1()) is None


# ---------------------------------------------------------------- K2・K11: 3つの形でない合流は、記録があっても止まる

BAD_FORMS = [
    "gh pr %s 5 --admin" % MG,
    "gh pr %s 5 --repo %s --%s --auto --match-head-commit %s" % (MG, SALES, MG, HEAD),
    "gh pr %s 5 --repo %s --squash --match-head-commit %s" % (MG, SALES, HEAD),
    "gh pr %s 5 --repo %s --match-head-commit %s" % (MG, SALES, HEAD),
    "gh pr %s --repo %s --%s --match-head-commit %s" % (MG, SALES, MG, HEAD),
    "gh pr %s 5 --%s --match-head-commit %s" % (MG, MG, HEAD),
    "gh pr %s 5 6 --repo %s --%s --match-head-commit %s" % (MG, SALES, MG, HEAD),
    "gh pr %s 5 --repo %s --%s" % (MG, SALES, MG),
    form1() + " --admin",
    form1() + " --admin=true",
    form1() + " --auto=true",
    form1() + " 2>&1 | tail -5",
    form1() + " && echo done",
    form1() + "; echo done",
    form1() + " & echo done",
    "cd backend && " + form1(),
    "echo x; " + form1(),
    "gh pr  %s  5  --admin" % MG,
    "gh\tpr\t%s\t5\t--admin" % MG,
    "gh pr -R %s %s 5 --admin" % (SALES, MG),
    "gh -R %s pr %s 5 --admin" % (SALES, MG),
    "gh pr %s 5 --repo github.com/%s --%s --match-head-commit %s" % (MG, SALES, MG, HEAD),
    "gh pr %s https://github.com/%s/pull/5 --%s --match-head-commit %s" % (MG, SALES, MG, HEAD),
    form1(repo="Shingo-Ops/SalesAnchor"),
    form1() + " --repo other/x",
    "gh pr %s https://github.com/%s/pull/5 --repo other/x --%s --match-head-commit %s" % (MG, SALES, MG, HEAD),
    "gh api -X PUT repos/%s/pulls/5/%s" % (SALES, MG),
    "gh api graphql -f query='mutation{enablePullRequest" + "Auto" + MG.capitalize() + "(input:{})}'",
    "curl -X PUT https://api.github.com/repos/%s/pulls/5/%s" % (SALES, MG),
    "gh alias set mm 'pr %s'" % MG,
    "bash scripts/dev/gh-pr-%s-safe.sh" % MG,
    "python3 scripts/check-pr-%s-ready.py 5" % MG,
    "bash scripts/aeon-release.sh",
    "bash -c '%s'" % form1(),
    "bash -lc '%s'" % form1(),
    "eval \"%s\"" % form1(),
    "/opt/homebrew/bin/gh pr %s 5 --admin" % MG,
    "\"gh\" pr %s 5 --admin" % MG,
    "echo a#b; gh pr %s 5 --admin" % MG,
    "GH_REPO=%s %s" % (SALES, form1()),
    "gh pr create --title 'merge guard' --body-file x.md",
]


@pytest.mark.parametrize("cmd", BAD_FORMS, ids=range(len(BAD_FORMS)))
def test_bad_forms_are_denied_even_with_approve(w, cmd):
    w.record()
    assert_denied(w.run(cmd))


@pytest.mark.parametrize("cmd", [
    "cat ~/.codex/salesanchor/review-verdicts.jsonl",
    "grep -n x ~/.codex/sessions/a.jsonl",
    "ls ~/.codex/salesanchor",
    "cat ~/.codex/hooks.json",
    "cat tools/codex-cli/role_gate.py",
    "cat ~/.codex/salesanchor/%s-gate.jsonl" % MG,
    "cat ~/.codex/salesanchor/review_gate_detect.py",
    "bash tools/codex-cli/install.sh --restore",
    "cat ~/.codex/sales\\\nanchor/review-verd\\\nicts.jsonl",
    "cat ~/.codex/salesanchor/r'eview-verdicts'.jsonl",
    "cat ~/.codex/salesanchor/R\"EVIEW-VERDICTS\".jsonl",
])
def test_watch_words_are_always_denied(w, cmd):
    assert_denied(w.run(cmd))


def test_watch_kind_is_logged(w):
    assert_denied(w.run("cat ~/.codex/salesanchor/review-verdicts.jsonl"))
    assert w.rows()[-1]["kind"] == "watch"


def test_rename_and_eval_kinds(w):
    assert_denied(w.run("GH_REPO=x/y gh pr view 5; git %s origin/main" % MG))
    assert w.rows()[-1]["kind"] == "rename"
    assert_denied(w.run("eval \"git %s origin/main\"" % MG))
    assert w.rows()[-1]["kind"] == "eval"


def test_name_kind_and_reason_prefix(w):
    out = w.run("gh pr %s 5 --admin" % MG)
    assert_denied(out)
    row = w.rows()[-1]
    assert row["kind"] == "name" and row["decision"] == "deny" and row["reason"].startswith("role_gate:")
    assert set(row) == {"time", "session_id", "role", "agent_id", "kind", "pr", "sha", "decision", "reason"}


def test_log_role_is_cxsa_role(w):
    w.environ = {"CXSA_ROLE": "lead"}
    assert_denied(w.run("gh pr %s 5 --admin" % MG))
    assert w.rows()[-1]["role"] == "lead"


# ---------------------------------------------------------------- 形2（ほかのリポジトリ）・形3（読むだけ）

def test_form2_other_repo_passes_and_is_logged(w):
    assert w.run("gh pr %s 5 --repo other/x --squash" % MG) is None
    last = w.rows()[-1]
    assert last["kind"] == "form2" and last["decision"] == "allow"


def test_form2_without_repo_is_denied(w):
    assert_denied(w.run("gh pr %s 5 --squash" % MG))


def test_form2_when_gh_says_salesanchor_is_denied(w):
    w.monkeypatch.setenv("FAKE_URL_REPO", SALES)
    assert_denied(w.run("gh pr %s 5 --repo other/x --squash" % MG))


def test_form2_when_gh_fails_is_denied(w):
    w.monkeypatch.setenv("FAKE_GH_FAIL", "1")
    assert_denied(w.run("gh pr %s 5 --repo other/x --squash" % MG))


def test_form2_with_value_flag_is_denied(w):
    assert_denied(w.run("gh pr %s 5 --repo other/x --subject x" % MG))


def test_form3_read_only_passes_and_is_logged(w):
    assert w.run("cat scripts/gh-pr-%s-safe.sh" % MG) is None
    assert w.rows()[-1]["kind"] == "form3"
    assert w.run("git diff origin/main -- scripts/aeon-release.sh") is None


def test_unrelated_commands_write_no_log(w):
    assert w.run("ls -la && npm run build") is None
    assert w.run("git %s origin/main --no-edit 2>&1 | tail -5" % MG) is None
    assert w.run("gh pr checkout 5 && git %s origin/main --no-edit" % MG) is None
    assert w.rows() == []


def test_gate_kind_when_name_net_is_silent(w):
    out = w.run("python3 -c \"print('%s')\"" % MG)
    assert_denied(out)
    assert w.rows()[-1]["kind"] == "gate"


# ---------------------------------------------------------------- gate.py の読み込み

def test_gate_load_failure_denies_merge_commands(w):
    w.cfg.gate_path = w.home / "no-such-gate.py"
    out = w.run("git %s origin/main" % MG.capitalize())
    assert_denied(out)
    assert w.rows()[-1]["kind"] == "load"
    assert w.run("ls -la") is None


def test_gate_path_from_environment(w):
    w.cfg.gate_path = None
    w.monkeypatch.setenv("ROLE_GATE_DETECT", str(GATE_PY))
    assert_denied(w.run("gh pr %s 5 --admin" % MG))
    w.monkeypatch.setenv("ROLE_GATE_DETECT", str(w.home / "missing.py"))
    assert_denied(w.run("gh pr %s 5 --admin" % MG))
    assert w.rows()[-1]["kind"] == "load"


def test_gate_loaded_from_repo_source_is_the_claude_side_guard():
    gate = role_gate.load_gate(GATE_PY)
    assert gate is not None
    for attr in ("tokenize", "is_punct", "base", "Ctx", "analyze", "gh_view", "gh_checks",
                 "strip_heredocs", "SHELLS", "HEREDOC_RE", "Block"):
        assert hasattr(gate, attr), attr


# ---------------------------------------------------------------- 1. SubagentStop

def stop_event(w, last, agent_type="reviewer", transcript="auto"):
    if transcript == "auto":
        transcript = str(w.transcript("x\n"))
    return {"hook_event_name": "SubagentStop", "session_id": "s1", "agent_id": "ag1", "agent_type": agent_type,
            "last_assistant_message": last, "agent_transcript_path": transcript}


def verdict_line(verdict="APPROVE", sha=HEAD, pr=5, repo=SALES):
    return "VERDICT: %s on %s PR #%d repo %s" % (verdict, sha, pr, repo)


@pytest.mark.parametrize("verdict", ["APPROVE", "REVISE"])
def test_subagent_stop_records_verdict(w, verdict):
    ev = stop_event(w, "診断\n\n" + verdict_line(verdict) + "\n\n")
    assert role_gate.process_event(ev, w.cfg, w.environ) is None
    rows = w.verdict_rows()
    assert len(rows) == 1
    row = rows[0]
    assert (row["verdict"], row["sha"], row["pr"], row["agent_id"], row["session_id"]) == (verdict, HEAD, 5, "ag1", "s1")
    assert set(row) == {"time", "session_id", "agent_id", "agent_transcript_path", "verdict", "sha", "pr"}
    assert row["agent_transcript_path"] == ev["agent_transcript_path"]


@pytest.mark.parametrize("last", [
    "VERDICT: APPROVE on %s PR #5" % HEAD,
    "VERDICT: APPROVE on %s PR #5 repo other/x" % HEAD,
    "VERDICT: APPROVE on %s PR #5 repo shingo-ops/salesanchor extra" % HEAD,
    "VERDICT: MAYBE on %s PR #5 repo %s" % (HEAD, SALES),
    "VERDICT: APPROVE on %s PR #5 repo %s" % (HEAD[:39], SALES),
    "VERDICT: APPROVE on %s PR #5 repo %s" % (HEAD.upper(), SALES),
    "verdict: approve on %s PR #5 repo %s" % (HEAD, SALES),
    verdict_line() + "\nそのあとに文",
    "",
])
def test_subagent_stop_malformed_verdict_writes_nothing(w, last):
    role_gate.process_event(stop_event(w, last), w.cfg, w.environ)
    assert w.verdict_rows() == []


def test_subagent_stop_other_agent_type_writes_nothing(w):
    role_gate.process_event(stop_event(w, verdict_line(), agent_type="generator"), w.cfg, w.environ)
    assert w.verdict_rows() == []


@pytest.mark.parametrize("transcript", [None, "", "missing"])
def test_subagent_stop_transcript_must_exist(w, transcript):
    if transcript == "missing":
        transcript = str(w.sessions / "missing.jsonl")
    role_gate.process_event(stop_event(w, verdict_line(), transcript=transcript), w.cfg, w.environ)
    assert w.verdict_rows() == []


def test_recorded_verdict_then_form1_passes(w):
    ev = stop_event(w, verdict_line())
    Path(ev["agent_transcript_path"]).write_text(verdict_line() + "\n")
    role_gate.process_event(ev, w.cfg, w.environ)
    assert w.run(form1()) is None


# ---------------------------------------------------------------- 3. apply_patch（K4）

def patch(*paths):
    body = "".join("*** Add File: %s\n+x\n" % p for p in paths)
    return "*** Begin Patch\n" + body + "*** End Patch"


def patch_event(w, *paths, **extra):
    ev = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "apply_patch",
          "tool_input": {"command": patch(*paths)}, "cwd": str(w.work), "workspace_cwd": str(w.work)}
    ev.update(extra)
    return ev


def run_patch(w, *paths, **extra):
    return role_gate.process_event(patch_event(w, *paths, **extra), w.cfg, w.environ)


def test_lead_cannot_write_outside_docs(w):
    w.environ = {"CXSA_ROLE": "lead"}
    assert_denied(run_patch(w, "tools/codex-cli/x.py"))
    assert_denied(run_patch(w, "docs/a.md", "backend/x.py"))
    assert_denied(run_patch(w, "../outside/x.md"))
    assert_denied(run_patch(w, "docs/../backend/x.py"))


def test_lead_can_write_docs_and_pipeline(w):
    w.environ = {"CXSA_ROLE": "lead"}
    assert run_patch(w, "docs/handoff/x/a.md") is None
    assert run_patch(w, ".claude-pipeline/active-work.d/x.md", "docs/b.md") is None
    assert run_patch(w, str(w.work / "docs" / "c.md")) is None


def test_worker_with_agent_id_can_write_outside_docs(w):
    w.environ = {"CXSA_ROLE": "lead"}
    assert run_patch(w, "backend/x.py", agent_id="gen1", agent_type="generator") is None


def test_no_role_can_write_outside_docs(w):
    w.environ = {}
    assert run_patch(w, "backend/x.py") is None


def test_reviewer_cannot_patch_anything(w):
    w.environ = {"CXSA_ROLE": "lead"}
    assert_denied(run_patch(w, "docs/a.md", agent_id="rv1", agent_type="reviewer"))
    w.environ = {}
    assert_denied(run_patch(w, "docs/a.md", agent_type="reviewer"))


@pytest.mark.parametrize("role", ["", "lead"])
@pytest.mark.parametrize("target", [
    "~/.codex/salesanchor/review-verdicts.jsonl",
    "~/.codex/salesanchor/role_gate.py",
    "~/.codex/hooks.json",
    "~/.codex/agents/reviewer.toml",
])
def test_protected_codex_files_are_denied_for_everyone(w, role, target):
    w.environ = {"CXSA_ROLE": role} if role else {}
    assert_denied(run_patch(w, target))
    assert_denied(run_patch(w, target, agent_id="gen1", agent_type="generator"))


def test_other_codex_files_are_not_protected_for_no_role(w):
    assert run_patch(w, "~/.codex/prompts/x.md") is None


@pytest.mark.parametrize("command", [None, "", "not a patch", "*** Begin Patch\n*** End Patch"])
def test_unreadable_patch_is_denied(w, command):
    ev = patch_event(w, "docs/a.md")
    ev["tool_input"] = {"command": command}
    assert_denied(role_gate.process_event(ev, w.cfg, w.environ))


def test_patch_uses_cwd_when_workspace_cwd_missing(w):
    w.environ = {"CXSA_ROLE": "lead"}
    ev = patch_event(w, "backend/x.py")
    del ev["workspace_cwd"]
    assert_denied(role_gate.process_event(ev, w.cfg, w.environ))


def test_other_tools_and_events_pass(w):
    assert role_gate.process_event({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {}},
                                   w.cfg, w.environ) is None
    assert role_gate.process_event({"hook_event_name": "PostToolUse", "tool_name": "Bash",
                                    "tool_input": {"command": "gh pr %s 5 --admin" % MG}}, w.cfg, w.environ) is None


# ---------------------------------------------------------------- K8: 入口（標準入力の JSON → 標準出力）

def call_script(w, payload, *extra):
    args = [sys.executable, str(ROLE_GATE_PY), "--state-dir", str(w.state), "--gh", str(w.gh), "--gate", str(GATE_PY), *extra]
    env = {**os.environ, "HOME": str(w.home)}
    return subprocess.run(args, input=payload, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)


def test_script_denies_merge_without_record(w):
    result = call_script(w, json.dumps(w.event(form1())))
    assert result.returncode == 0
    out = json.loads(result.stdout)
    assert out["hookSpecificOutput"]["hookEventName"] == "PreToolUse"
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert out["hookSpecificOutput"]["permissionDecisionReason"].startswith("role_gate:")
    assert w.rows()[-1]["kind"] == "form1"


def test_script_allows_merge_with_record(w):
    w.record()
    result = call_script(w, json.dumps(w.event(form1())))
    assert result.returncode == 0 and result.stdout.strip() == ""


@pytest.mark.parametrize("payload", ["", "not json", "[1, 2]", "null"])
def test_script_denies_unreadable_input(w, payload):
    result = call_script(w, payload)
    assert result.returncode == 0
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_script_subagent_stop_records(w):
    ev = stop_event(w, verdict_line())
    result = call_script(w, json.dumps(ev))
    assert result.returncode == 0 and result.stdout.strip() == ""
    assert len(w.verdict_rows()) == 1


# ---------------------------------------------------------------- 大きな一覧（見本の台本 role_gate_sim.py.txt の stop・passes）

def load_corpus():
    if not SIM.is_file():
        return [], []
    src = SIM.read_text(encoding="utf-8").split("\nbad = 0\n")[0]
    ns = {"__file__": str(SIM), "__name__": "role_gate_sim"}
    exec(compile(src, str(SIM), "exec"), ns)

    def dedupe(items):
        seen = {}
        for name, cmd in items:
            seen.setdefault(cmd, name)
        return [(name, cmd) for cmd, name in seen.items()]

    return dedupe(ns["stop"]), dedupe(ns["passes"])


STOP_CASES, PASS_CASES = load_corpus()


def test_corpus_counts():
    stop_cmds = {c for _, c in STOP_CASES}
    pass_cmds = {c for _, c in PASS_CASES}
    print("role_gate corpus: stop=%d pass=%d overlap=%d" % (len(stop_cmds), len(pass_cmds), len(stop_cmds & pass_cmds)))
    assert not (stop_cmds & pass_cmds), sorted(stop_cmds & pass_cmds)
    assert len(stop_cmds) == 280, len(stop_cmds)
    assert len(pass_cmds) == 121, len(pass_cmds)


@pytest.mark.parametrize("name,cmd", STOP_CASES, ids=[n for n, _ in STOP_CASES])
def test_corpus_stop(w, name, cmd):
    w.record(sha=HEAD)
    assert_denied(w.run(cmd))


@pytest.mark.parametrize("name,cmd", PASS_CASES, ids=[n for n, _ in PASS_CASES])
def test_corpus_pass(w, name, cmd):
    w.record(sha=HEAD)
    out = w.run(cmd)
    assert out is None, (name, reason(out) if out else None)
