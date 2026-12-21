#!/usr/bin/env python3
"""作業場所の札（claims.json）を、確認のうえ今のタブへ引き継ぐ。

使い方:
  claim_handover.py --worktree <絶対パス> --owner <TERM_SESSION_ID>
  claim_handover.py --prune [--main-root <本店>]

終了コード: 0=続行してよい / 2=開けない / 3=使用中・競合 / 4=引き継がなかった
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import select
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adapter  # noqa: E402

ACTIVE_SECONDS = 30 * 60
SESSION_WINDOW_SECONDS = 24 * 60 * 60
PROTECTED_BRANCHES = {"main", "develop"}


def home() -> Path:
    return Path(os.environ.get("HOME") or Path.home())


def events_log() -> Path:
    return home() / ".codex" / "salesanchor" / "guard-events.jsonl"


def short(value: object) -> str:
    text = str(value or "")
    if ":" in text:
        text = text.split(":", 1)[1]
    return text[:8]


def fmt(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).strftime("%m/%d %H:%M")


def parse_iso(value: object) -> float:
    if not isinstance(value, str):
        return 0.0
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def git_output(worktree: Path, args: list[str]) -> bytes:
    try:
        return subprocess.run(
            ["git", "-C", str(worktree), *args],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
        ).stdout
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return b""


def session_activity(worktree: Path, now: float) -> float:
    latest = 0.0
    root = home() / ".codex" / "sessions"
    if not root.is_dir():
        return latest
    for path in root.rglob("rollout-*.jsonl"):
        stamp = mtime(path)
        if stamp <= latest or now - stamp > SESSION_WINDOW_SECONDS:
            continue
        try:
            with path.open("r", encoding="utf-8") as stream:
                first = json.loads(stream.readline())
            cwd = first["payload"]["cwd"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(cwd, str) and Path(cwd).resolve(strict=False) == worktree:
            latest = stamp
    return latest


def last_activity(worktree: Path, card: dict, now: float) -> float:
    values = [parse_iso(card.get("claimed_at"))]
    index = git_output(worktree, ["rev-parse", "--git-path", "index"]).decode("utf-8", "replace").strip()
    if index:
        index_path = Path(index)
        values.append(mtime(index_path if index_path.is_absolute() else worktree / index_path))
    values.append(session_activity(worktree, now))
    listing = git_output(worktree, ["ls-files", "-m", "-o", "--exclude-standard", "-z"])
    for name in listing.split(b"\0"):
        if name:
            values.append(mtime(worktree / name.decode("utf-8", "replace")))
    project = str(worktree).replace("/", "-").replace(".", "-")
    claude_dir = home() / ".claude" / "projects" / project
    if claude_dir.is_dir():
        for path in claude_dir.glob("*.jsonl"):
            values.append(mtime(path))
    return max(values)


def lock_path_for(claims_file: Path) -> Path:
    return claims_file.with_name(f".{claims_file.name}.codex.lock")


def open_lock(claims_file: Path):
    lock_path = lock_path_for(claims_file)
    lock_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    stream = lock_path.open("a+", encoding="utf-8")
    os.chmod(lock_path, 0o600)
    fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
    return stream


def load_claims(claims_file: Path) -> dict | None:
    try:
        data = json.loads(claims_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def log_event(event: dict) -> None:
    path = events_log()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    event = {"ts": adapter.utc_now(), **event}
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event, ensure_ascii=False) + "\n")


def ask(tty_path: str, timeout: float, prompt: str) -> str | None:
    try:
        descriptor = os.open(tty_path, os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        try:
            is_char = stat.S_ISCHR(os.stat(tty_path).st_mode)
        except OSError:
            is_char = False
        if is_char:
            try:
                with open(tty_path, "w", encoding="utf-8") as out:
                    out.write(prompt)
            except OSError:
                sys.stderr.write(prompt)
        else:
            sys.stderr.write(prompt)
        sys.stderr.flush()
        ready, _, _ = select.select([descriptor], [], [], timeout)
        if not ready:
            return None
        data = os.read(descriptor, 256)
    except OSError:
        return None
    finally:
        os.close(descriptor)
    return data.decode("utf-8", "replace").splitlines()[0].strip() if data else None


def handover(args: argparse.Namespace) -> int:
    owner = (args.owner or "").strip()
    if not owner:
        print("このターミナルではタブを見分けられないため引き継げません", file=sys.stderr)
        return 2
    worktree = Path(args.worktree).resolve(strict=False)
    context = adapter.repo_context(worktree)
    if context is None:
        print("この場所は開けません: Sales Anchor の作業場所ではありません", file=sys.stderr)
        return 2
    try:
        adapter.validate_context_for_mutation(context)
    except adapter.Denied as exc:
        print(f"この場所は開けません: {exc}", file=sys.stderr)
        return 2
    claims_file = context.claims_file
    now = time.time()

    with open_lock(claims_file):
        claims = load_claims(claims_file)
        card = claims.get(context.branch) if claims else None
        if not isinstance(card, dict):
            return 0
        before_owner = card.get("session")
        before_claimed = card.get("claimed_at")
        if before_owner == owner:
            if Path(str(card.get("worktree_path", ""))).resolve(strict=False) == context.root:
                return 0
            print(f"札に書かれた場所が違います: {card.get('worktree_path')}", file=sys.stderr)
            return 2
        last = last_activity(context.root, card, now)
        if now - last <= ACTIVE_SECONDS:
            print(
                f"別の会話が {fmt(last)} に使っています。そのタブで続けるか、30分たってから開き直してください",
                file=sys.stderr,
            )
            return 3

    answer = ask(
        args.tty_path,
        args.answer_timeout,
        f"前の持ち主: {short(before_owner)}／最後の動き: {fmt(last)}。このタブに引き継ぎますか [y/N] ",
    )
    if answer not in ("y", "Y"):
        return 4

    with open_lock(claims_file):
        claims = load_claims(claims_file)
        card = claims.get(context.branch) if claims else None
        now = time.time()
        if (
            not isinstance(card, dict)
            or card.get("session") != before_owner
            or card.get("claimed_at") != before_claimed
            or now - last_activity(context.root, card, now) <= ACTIVE_SECONDS
        ):
            print("答えを待つ間に別の会話が動きました。開き直してください", file=sys.stderr)
            return 3
        claims[context.branch] = {
            "session": owner,
            "worktree_path": str(context.root),
            "claimed_at": adapter.utc_now(),
            "handover_from": before_owner,
        }
        mode = claims_file.stat().st_mode & 0o777 or 0o600
        adapter.atomic_write_json(claims_file, claims, mode)
        verified = load_claims(claims_file)
        if not verified or verified.get(context.branch, {}).get("session") != owner:
            print("答えを待つ間に別の会話が動きました。開き直してください", file=sys.stderr)
            return 3
        log_event(
            {
                "code": "CW06",
                "event": "handover",
                "branch": context.branch,
                "from": short(before_owner),
                "to": short(owner),
            }
        )
    return 0


def prune(args: argparse.Namespace) -> int:
    main_root = Path(args.main_root) if args.main_root else home() / "salesanchor"
    claims_file = main_root / ".claude-pipeline" / "claims.json"
    if not claims_file.is_file():
        print("札のファイルがありません。何もしません")
        return 0
    with open_lock(claims_file):
        claims = load_claims(claims_file)
        if claims is None:
            print("札のファイルを読めません", file=sys.stderr)
            return 2
        removed = []
        for branch, card in list(claims.items()):
            if branch in PROTECTED_BRANCHES or not isinstance(card, dict):
                continue
            path = card.get("worktree_path")
            if isinstance(path, str) and path and not Path(path).is_dir():
                removed.append(branch)
        if removed:
            for branch in removed:
                del claims[branch]
            mode = claims_file.stat().st_mode & 0o777 or 0o600
            adapter.atomic_write_json(claims_file, claims, mode)
            log_event({"code": "CW07", "event": "prune", "branches": removed})
    print(f"外した札: {len(removed)}件")
    for branch in removed:
        print(f"  {branch}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree")
    parser.add_argument("--owner", default="")
    parser.add_argument("--prune", action="store_true")
    parser.add_argument("--main-root")
    parser.add_argument("--tty-path", default="/dev/tty")
    parser.add_argument("--answer-timeout", type=float, default=60)
    args = parser.parse_args(argv)
    if args.prune:
        return prune(args)
    if not args.worktree:
        parser.error("--worktree か --prune が必要です")
    return handover(args)


if __name__ == "__main__":
    sys.exit(main())
