import pytest

import pre_tool_use_guard as guard

SALESANCHOR = "https://github.com/shingo-ops/salesanchor.git"

K13 = [
    "git commit -m x --no-verify",
    "git commit -nm x",
    "git commit --amend --no-edit",
    "git commit -am x -n",
    "git push --no-verify origin HEAD",
    "git merge origin/main --no-edit --no-verify",
    "git pull --no-verify origin main",
    "git fetch --force origin main",
    "git fetch origin +main:main",
    "git -c core.hooksPath=/dev/null commit -m x",
    "git config core.hooksPath /dev/null",
    'git commit -m "fix a; b" --no-verify',
    'git commit -m "a|b" -n',
    "git commit -m \"title\n\nbody\" --no-verify",
    "git commit -m x#y --no-verify",
    "git commit --no-verif -m x",
    "git commit -Sabc -n -m x",
    "git --config-env=core.hooksPath=HP commit -m x",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",
    "(nohup git fetch -f origin main)",
    "git commit -m x \\\n  --no-verify",
    "git commit \\\n -n -m x",
    "if ! git commit -m x; then git commit --no-verify -m x; fi",
    "{ git commit -n -m x; }",
    "! git commit -n -m x",
    "export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null; git commit -m x",
    "timeout 60 git commit -n -m x",
    "sudo -u me git commit -n -m x",
    "nice -n 5 git commit -n -m x",
    "`git commit -n -m x`",
    "for i in 1; do git push --no-verify; done",
    "while true; do git commit -n -m x; done",
    "git commit -F - <<'EOF' --no-verify\nmsg\nEOF",
    "git commit -F - <<'EOF'\nmsg\nEOF\ngit push --no-verify",
    'git commit -m "a << b" --no-verify',
    "git commit -F - <<'EOF' \\\n  --no-verify\nmsg\nEOF",
    "git commit -F - <<EOF \\\n-n\nmsg\nEOF",
    "git commit -F - <<EOF \\\n&& git -c core.hooksPath=/dev/null push\nmsg\nEOF",
    "cat <<EOF.X\nbody\nEOF.X\ngit commit --no-verify -m x\nEOF",
    "cat <<'EOF'X\nbody\nEOFX\ngit push --no-verify\nEOF",
]

K14 = [
    'git commit -m "fix: no-verify の記録"',
    "git commit -m x",
    "git commit -mnote",
    "git merge origin/main --no-edit",
    "git fetch origin main",
    "git config --get core.hooksPath",
    "git log --grep=--amend",
    "grep -- --no-verify a.txt",
    "git commit -uno -m x",
    "git config get core.hooksPath",
    "git config --get-urlmatch core.hooksPath x",
    'git commit -m "a; git commit -n -m b"',
    'git commit -m "fix #123"',
    "python3 -m pytest -q x 2>&1 | tail -8",
    "git push origin HEAD:release/x",
    "git pull --ff-only",
    "git push --force-with-lease origin release/x",
    "nice -n 5 git commit -m x",
    "timeout 60 git push origin HEAD",
    "if git diff --quiet; then echo ok; fi",
    "echo `date`; git commit -m x",
    "git commit -F - <<'EOF'\nfix: guard\n\n- `git commit --no-verify` を止める\nEOF",
    "git commit -F - <<'EOF'\nfix: don't\nEOF",
    "cat > /tmp/msg.txt <<'EOF'\n`git commit --no-verify`\nEOF\ngit commit -F /tmp/msg.txt",
    "git commit -F - <<EOF\ngit push --no-verify を止める\nEOF",
    "git commit -F - <<-EOF\n\tgit push --no-verify\n\tEOF",
    "git commit -F - <<'EOF' \\\n  -m extra\nfix: `git push --no-verify` を止める\nEOF",
    "git commit -F - <<EOF\nline \\\ngit push --no-verify\nEOF",
]


def make_runner(tmp_path, remote=SALESANCHOR):
    def runner(arguments, cwd):
        if arguments[:2] == ["remote", "get-url"]:
            return remote
        if arguments[:2] == ["branch", "--show-current"]:
            return "release/x"
        if arguments[:2] == ["rev-parse", "--show-toplevel"]:
            return str(tmp_path)
        return ""
    return runner


def make_event(command, tmp_path):
    return {"tool_name": "Bash", "cwd": str(tmp_path), "tool_input": {"command": command}}


@pytest.mark.parametrize("command", K13)
def test_k13_skip_checks_is_cw08(command, tmp_path):
    assert guard.evaluate(make_event(command, tmp_path), make_runner(tmp_path)) == "CW08"


@pytest.mark.parametrize("command", K14)
def test_k14_normal_commands_pass(command, tmp_path):
    assert guard.evaluate(make_event(command, tmp_path), make_runner(tmp_path)) is None


def test_k15_other_repo_is_not_blocked(tmp_path):
    runner = make_runner(tmp_path, remote="https://github.com/other/repo.git")
    event = make_event("git commit -m x --no-verify", tmp_path)
    assert guard.evaluate(event, runner) is None


def test_k16c_only_cw08_does_not_read_receipt(tmp_path, monkeypatch):
    def fail(event):
        raise AssertionError("consume_write_receipt must not be called")

    monkeypatch.setattr(guard, "consume_write_receipt", fail)
    runner = make_runner(tmp_path)
    psql = make_event('psql -c "insert into t values (1)"', tmp_path)
    assert guard.evaluate(psql, runner, only="CW08") is None
    skip = make_event("git commit -m x --no-verify", tmp_path)
    assert guard.evaluate(skip, runner, only="CW08") == "CW08"
