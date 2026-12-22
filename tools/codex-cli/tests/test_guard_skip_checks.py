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
