"""試験の土台。一時フォルダに本店と作業場所を作り、HOME も一時フォルダにする。"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

TOOL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOL_DIR))
REMOTE = "https://github.com/shingo-ops/salesanchor.git"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]


def git(cwd, *args):
    subprocess.run([*GIT, "-C", str(cwd), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class Env:
    def __init__(self, home: Path):
        self.home = home
        self.main = home / "salesanchor"
        self.main.mkdir(parents=True)
        git(self.main, "init", "-q", "-b", "main")
        git(self.main, "remote", "add", "origin", REMOTE)
        (self.main / "README.md").write_text("x\n")
        git(self.main, "add", "README.md")
        git(self.main, "commit", "-q", "-m", "init")
        (self.main / ".claude-pipeline").mkdir()
        self.claims_file = self.main / ".claude-pipeline" / "claims.json"
        self.claims_file.write_text("{}\n")

    def worktree(self, name: str) -> Path:
        path = (self.home / "worktrees" / "salesanchor" / f"release-{name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        git(self.main, "worktree", "add", "-q", "-b", f"release/{name}", str(path))
        path = path.resolve()
        (path / ".worktree-id").write_text(json.dumps({"worktree_path": str(path)}))
        self.age(path, 120)
        return path

    def age(self, path: Path, minutes: float) -> None:
        stamp = time.time() - minutes * 60
        index = subprocess.run(["git", "-C", str(path), "rev-parse", "--git-path", "index"],
                               stdout=subprocess.PIPE, text=True).stdout.strip()
        index_path = Path(index) if os.path.isabs(index) else path / index
        for target in (path / ".worktree-id", index_path):
            if target.exists():
                os.utime(target, (stamp, stamp))

    def claims(self) -> dict:
        return json.loads(self.claims_file.read_text())

    def set_claim(self, branch, session, path, minutes_ago=120):
        claims = self.claims()
        when = time.time() - minutes_ago * 60
        iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(when))
        claims[branch] = {"session": session, "worktree_path": str(path), "claimed_at": iso}
        self.claims_file.write_text(json.dumps(claims, indent=2) + "\n")

    def run(self, *args, answer=None, tty=True):
        tty_file = self.home / "tty-answer"
        if answer is not None:
            tty_file.write_text(answer)
        tty_path = str(tty_file) if tty else str(self.home / "no-such-tty")
        env = {**os.environ, "HOME": str(self.home)}
        return subprocess.run(
            [sys.executable, str(TOOL_DIR / "claim_handover.py"), *args,
             "--tty-path", tty_path, "--answer-timeout", "2"],
            env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = (tmp_path / "home").resolve()
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return Env(home)
