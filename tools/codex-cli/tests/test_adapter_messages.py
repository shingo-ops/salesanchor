import pytest

import adapter

GUARD = adapter.Path("/nonexistent")


def config():
    return adapter.AdapterConfig(GUARD, GUARD, GUARD, GUARD, GUARD, GUARD, GUARD)


def patch(path):
    return f"*** Begin Patch\n*** Add File: {path}\n+x\n*** End Patch"


def event(cwd, path):
    return {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "apply_patch",
            "cwd": str(cwd), "tool_input": {"command": patch(path)}}


def test_k4_from_outside_cwd_mentions_cxsa(env, monkeypatch, tmp_path):
    wt = env.worktree("foo")
    outside = tmp_path / "plain"
    outside.mkdir()
    monkeypatch.setattr(adapter, "run_patch_shared_guards", lambda *a, **k: None)
    with pytest.raises(adapter.Denied) as info:
        adapter.process_event(config(), event(outside, wt / "a.txt"), {"TERM_SESSION_ID": "T"})
    text = str(info.value)
    assert "cxsa foo" in text and str(outside) in text


def test_k4_other_worktree_mentions_cxsa(env):
    a, b = env.worktree("a"), env.worktree("b")
    context = adapter.repo_context(a)
    targets = adapter.parse_patch(patch(b / "x.txt"), a)
    with pytest.raises(adapter.Denied) as info:
        adapter.validate_patch_boundaries(context, targets)
    assert "cxsa b" in str(info.value) and str(a) in str(info.value)


def test_k4_target_outside_sales_anchor_has_no_cxsa(env, tmp_path):
    a = env.worktree("a")
    context = adapter.repo_context(a)
    targets = adapter.parse_patch(patch(tmp_path / "elsewhere.txt"), a)
    with pytest.raises(adapter.Denied) as info:
        adapter.validate_patch_boundaries(context, targets)
    assert "cxsa" not in str(info.value) and "書き換えられません" in str(info.value)


def test_non_release_branch_only_suggests_worktree_flag(env):
    a = env.worktree("a")
    ctx = adapter.RepoContext(a, "feature/x", env.main, env.claims_file, True)
    assert "cxsa --worktree" in adapter.cxsa_hint(ctx) and "cxsa x" not in adapter.cxsa_hint(ctx)


def test_k16_bash_path_calls_cw_guard_and_denies(env, monkeypatch, tmp_path):
    wt = env.worktree("foo")
    quiet = tmp_path / "quiet.sh"
    quiet.write_text("#!/bin/bash\nexit 0\n")
    cw = tmp_path / "cw.py"
    cw.write_text(
        "import json\n"
        "print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', "
        "'permissionDecision': 'deny', "
        "'permissionDecisionReason': 'Blocked by Sales Anchor guard CW08.'}}))\n"
    )
    cfg = adapter.AdapterConfig(quiet, quiet, cw, GUARD, GUARD, GUARD, GUARD)
    monkeypatch.setattr(adapter, "ensure_started_and_claimed", lambda *a, **k: None)
    bash_event = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Bash",
                  "cwd": str(wt), "tool_input": {"command": "git commit -m x --no-verify"}}
    with pytest.raises(adapter.Denied) as info:
        adapter.process_event(cfg, bash_event, {"TERM_SESSION_ID": "T"})
    assert "CW08" in str(info.value)


def test_owned_by_another_session_message(env):
    wt = env.worktree("foo")
    env.set_claim("release/foo", "OTHER", wt)
    with pytest.raises(adapter.Denied) as info:
        adapter.claim_worktree(adapter.repo_context(wt), "ME", adapter.utc_now())
    assert "別のタブ" in str(info.value) and "cxsa --worktree" in str(info.value)


def test_k16b_bash_path_calls_cw_guard_with_only_cw08(env, monkeypatch, tmp_path):
    wt = env.worktree("foo")
    quiet = tmp_path / "quiet.sh"
    quiet.write_text("#!/bin/bash\nexit 0\n")
    args_file = tmp_path / "args.json"
    cw = tmp_path / "cw.py"
    cw.write_text(
        "import json, sys\n"
        f"open({str(args_file)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
        "print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', "
        "'permissionDecision': 'deny', "
        "'permissionDecisionReason': 'Blocked by Sales Anchor guard CW08.'}}))\n"
    )
    cfg = adapter.AdapterConfig(quiet, quiet, cw, GUARD, GUARD, GUARD, GUARD)
    monkeypatch.setattr(adapter, "ensure_started_and_claimed", lambda *a, **k: None)
    bash_event = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Bash",
                  "cwd": str(wt), "tool_input": {"command": "git commit -m x --no-verify"}}
    with pytest.raises(adapter.Denied):
        adapter.process_event(cfg, bash_event, {"TERM_SESSION_ID": "T"})
    assert adapter.json.loads(args_file.read_text()) == ["--only", "CW08"]
