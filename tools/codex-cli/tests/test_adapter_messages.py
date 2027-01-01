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


# ---- 第18版（§28）: B1 の原文・K1・K2・K3 ----

B1_COMMAND = r"""python3 - <<'PY'
try:
    import markdown
except Exception as exc:
    print(f'markdown module unavailable: {exc}')
else:
    source = '| x | y |\n|---|---|\n| `git grep -E \'terra\\|reserve\'` | z |\n'
    print(markdown.markdown(source, extensions=['tables']))
PY
command -v pandoc || true
command -v cmark || true
command -v markdown || true"""

INVALID_QUOTING = "PR command contains invalid quoting."
MISSING_DIR = "{label}: {value} はありません（フォルダではありません）。場所の名前を確かめてください。"


def test_k1_b1_original_returns_none(env, monkeypatch, tmp_path):
    assert B1_COMMAND.count("\n") == 11 and not B1_COMMAND.endswith("\n")
    wt = env.worktree("foo")
    assert adapter.extract_pr_body(B1_COMMAND, wt) is None
    quiet = tmp_path / "quiet.sh"
    quiet.write_text("#!/bin/bash\nexit 0\n")
    quiet_cw = tmp_path / "quiet_cw.py"
    quiet_cw.write_text("pass\n")
    cfg = adapter.AdapterConfig(quiet, quiet, quiet_cw, GUARD, GUARD, GUARD, GUARD)
    monkeypatch.setattr(adapter, "ensure_started_and_claimed", lambda *a, **k: None)
    bash_event = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Bash",
                  "cwd": str(wt), "tool_input": {"command": B1_COMMAND}}
    assert adapter.process_event(cfg, bash_event, {"TERM_SESSION_ID": "T"}) is None


def test_k2_01_split_word_with_unclosed_quote_is_denied(env):
    with pytest.raises(adapter.UnsplittableCommand) as info:
        adapter.extract_pr_body("g''h pr create --body x '", env.worktree("foo"))
    assert str(info.value) == INVALID_QUOTING


def test_k2_02_gh_with_unclosed_quote_is_denied(env):
    with pytest.raises(adapter.UnsplittableCommand) as info:
        adapter.extract_pr_body("gh pr create --body-file a.md '", env.worktree("foo"))
    assert str(info.value) == INVALID_QUOTING


def test_k2_03_split_gh_word_is_checked(env):
    assert adapter.extract_pr_body("g''h pr create --body x", env.worktree("foo")) == adapter.PrBody("x", "inline")


def test_k2_04_backslash_newline_inside_word_is_joined(env):
    assert adapter.extract_pr_body("g\\\nh pr create --body x", env.worktree("foo")) == adapter.PrBody("x", "inline")


def test_k2_05_leading_cd_stays_denied(env):
    with pytest.raises(adapter.Denied) as info:
        adapter.tokenize_single_command("cd $HOME && gh pr create --body x")
    assert not isinstance(info.value, adapter.UnsplittableCommand)
    assert str(info.value) == "PR command has an unsupported leading cd."


def test_k2_06_unclosed_quote_without_gh_passes(env):
    assert adapter.extract_pr_body("echo 'a", env.worktree("foo")) is None


def test_k2_07_join_splits_word(env):
    assert adapter.join_line_continuations("g\\\nh") == "gh"


def test_k2_08_join_keeps_single_quoted(env):
    text = "'a\\\nb'"
    assert adapter.join_line_continuations(text) == text


def test_k2_09_join_removes_inside_double_quotes(env):
    assert adapter.join_line_continuations('"a\\\nb"') == '"ab"'


def test_k2_10_join_keeps_after_escaped_backslash(env):
    text = "x\\\\\n"
    assert adapter.join_line_continuations(text) == text


def test_k2_11_join_double_quote_with_apostrophe(env):
    assert adapter.join_line_continuations('"it\'s a\\\nb"') == '"it\'s ab"'


def test_k2_12_create_with_continuation_is_checked(env):
    assert adapter.extract_pr_body("gh pr create \\\n--body x", env.worktree("foo")) == adapter.PrBody("x", "inline")


def test_k2_13_edit_with_continuation_is_checked(env):
    assert adapter.extract_pr_body("gh pr edit 1 \\\n--body x", env.worktree("foo")) == adapter.PrBody("x", "inline")


def test_k3_missing_workdir_is_denied_in_japanese(env, tmp_path):
    wt = env.worktree("foo")
    missing = str(tmp_path / "no-such-dir")
    event = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Bash",
             "cwd": str(wt), "tool_input": {"command": "ls", "workdir": missing}}
    with pytest.raises(adapter.Denied) as info:
        adapter.effective_bash_cwd(event)
    assert str(info.value) == MISSING_DIR.format(label="Bash working directory", value=missing)


def test_k3_file_as_workdir_is_denied_in_japanese(env, tmp_path):
    wt = env.worktree("foo")
    not_dir = tmp_path / "plain.txt"
    not_dir.write_text("x")
    event = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Bash",
             "cwd": str(wt), "tool_input": {"command": "ls", "workdir": str(not_dir)}}
    with pytest.raises(adapter.Denied) as info:
        adapter.effective_bash_cwd(event)
    assert str(info.value) == MISSING_DIR.format(label="Bash working directory", value=str(not_dir))
