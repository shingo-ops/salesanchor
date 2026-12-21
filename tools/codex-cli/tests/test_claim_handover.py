import json
import shutil
import subprocess
from pathlib import Path

import pytest

import adapter

TOOL_DIR = Path(__file__).resolve().parent.parent
OLD = "AAAAAAAA-1111-2222-3333-444444444444"
NEW = "BBBBBBBB-1111-2222-3333-444444444444"


def args(wt, owner=NEW):
    return ["--worktree", str(wt), "--owner", owner]


def test_k1_handover_with_yes(env):
    wt = env.worktree("foo")
    env.set_claim("release/foo", OLD, wt)
    result = env.run(*args(wt), answer="y\n")
    assert result.returncode == 0, result.stderr
    card = env.claims()["release/foo"]
    assert card["session"] == NEW and card["handover_from"] == OLD
    assert card["worktree_path"] == str(wt)
    events = (env.home / ".codex/salesanchor/guard-events.jsonl").read_text().splitlines()
    assert json.loads(events[-1])["code"] == "CW06"
    context = adapter.repo_context(wt)
    with pytest.raises(adapter.Denied):
        adapter.claim_worktree(context, OLD, adapter.utc_now())
    adapter.claim_worktree(context, NEW, adapter.utc_now())


def test_k3_recent_activity_is_stopped(env):
    wt = env.worktree("foo")
    env.set_claim("release/foo", OLD, wt, minutes_ago=5)
    before = env.claims_file.read_bytes()
    result = env.run(*args(wt), answer="y\n")
    assert result.returncode == 3
    assert "使っています" in result.stderr
    assert env.claims_file.read_bytes() == before


def test_k3_recent_edit_in_worktree_is_activity(env):
    wt = env.worktree("foo")
    env.set_claim("release/foo", OLD, wt)
    (wt / "new.txt").write_text("edit")  # 新規ファイル = 今の動き
    assert env.run(*args(wt), answer="y\n").returncode == 3


@pytest.mark.parametrize("answer,tty", [("N\n", True), ("\n", True), (None, False)])
def test_k5_no_answer_leaves_claims_untouched(env, answer, tty):
    wt = env.worktree("foo")
    env.set_claim("release/foo", OLD, wt)
    before = env.claims_file.read_bytes()
    result = env.run(*args(wt), answer=answer, tty=tty)
    assert result.returncode == 4
    assert env.claims_file.read_bytes() == before


def test_k6_prune_removes_only_missing_folders(env):
    wt = env.worktree("keep")
    env.set_claim("release/keep", OLD, wt)
    env.set_claim("release/gone", OLD, env.home / "worktrees/salesanchor/release-gone")
    env.set_claim("main", OLD, env.home / "worktrees/nowhere")
    result = env.run("--prune", "--main-root", str(env.main))
    assert result.returncode == 0, result.stderr
    claims = env.claims()
    assert "release/gone" not in claims
    assert claims["release/keep"]["session"] == OLD and "main" in claims
    last = json.loads((env.home / ".codex/salesanchor/guard-events.jsonl").read_text().splitlines()[-1])
    assert last["code"] == "CW07"


def test_same_owner_ok_but_wrong_path_is_refused(env):
    wt = env.worktree("foo")
    env.set_claim("release/foo", NEW, wt)
    assert env.run(*args(wt)).returncode == 0
    env.set_claim("release/foo", NEW, env.home / "elsewhere")
    result = env.run(*args(wt))
    assert result.returncode == 2 and "札に書かれた場所が違います" in result.stderr


def test_no_owner_and_main_are_refused(env):
    wt = env.worktree("foo")
    assert env.run("--worktree", str(wt), "--owner", "").returncode == 2
    assert env.run(*args(env.main)).returncode == 2


def test_no_card_is_ok(env):
    assert env.run(*args(env.worktree("foo"))).returncode == 0


def test_short_label():
    import claim_handover
    assert claim_handover.short("codex:abcdefghijkl") == "abcdefgh"
    assert claim_handover.short("12345678-aaaa") == "12345678"


def test_cxastrago_defined_by_managed_block():
    if not shutil.which("zsh"):
        pytest.skip("zsh が無い")
    out = subprocess.run(["zsh", "-c", f"source {TOOL_DIR}/cxastrago.zsh; functions cxastrago"],
                         stdout=subprocess.PIPE, text=True).stdout
    assert "go_main_root" in out and "-C" in out
