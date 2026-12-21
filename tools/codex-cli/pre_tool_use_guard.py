#!/usr/bin/env python3
"""Codex PreToolUse guard for the verified Sales Anchor rules CW01--CW05."""

from __future__ import annotations

import json
import importlib.util
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable


GitOutput = Callable[[list[str], str], str]


def git_output(arguments: list[str], cwd: str) -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", cwd, *arguments], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def command_target_dir(command: str, cwd: str) -> str:
    match = re.match(r"^[\s]*cd[\s]+([^ &|;]+)", command)
    if not match:
        return cwd
    candidate = os.path.expanduser(match.group(1))
    return candidate if os.path.isdir(candidate) else cwd


def is_salesanchor(cwd: str, runner: GitOutput) -> bool:
    return "shingo-ops/salesanchor" in runner(["remote", "get-url", "origin"], cwd)


def is_permits_path(path: str) -> bool:
    normalized = os.path.normpath(os.path.expanduser(path))
    return ("/.claude/permits" in normalized or normalized.endswith(".claude/permits")
            or "write-receipts" in normalized or ".codex/salesanchor/permit_bridge.py" in normalized)


def patch_changes_permits(patch: str) -> bool:
    for line in patch.splitlines():
        match = re.match(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", line)
        if match and is_permits_path(match.group(1).strip()):
            return True
    return False


def is_psql_write(command: str) -> bool:
    patterns = (
        r"ssh\b.*\bpsql\b.*<\s*\S",
        r"ssh\b.*\bpsql\b.*-f\s+\S",
        r"\|\s*(?:ssh\b[^|]*\bpsql|docker\b[^|]*\bpsql|\bpsql)\b",
        r"docker\b.*\bexec\b.*-i\b.*\bpsql\b.*<\s*\S",
        r"docker\b.*\bexec\b.*\bpsql\b.*-f\s+\S",
    )
    if any(re.search(pattern, command, re.IGNORECASE | re.DOTALL) for pattern in patterns):
        return True

    match = re.search(r'\bpsql\b[^|&;]*-c\s+"([^"]+)"', command, re.IGNORECASE)
    if not match:
        return False
    return bool(
        re.search(
            r"\b(INSERT\s+INTO|UPDATE\s+\w+|DELETE\s+FROM|CREATE\s+|ALTER\s+|DROP\s+|TRUNCATE\s+|GRANT\s+|REVOKE\s+)\b",
            match.group(1),
            re.IGNORECASE,
        )
    )


def consume_write_receipt(event: dict) -> bool:
    try:
        spec = importlib.util.spec_from_file_location("permit_bridge", Path(__file__).with_name("permit_bridge.py"))
        if spec is None or spec.loader is None:
            return False
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.wait_for_receipt(event)
    except (OSError, ValueError, ImportError, AttributeError):
        return False


def evaluate(event: dict, runner: GitOutput = git_output) -> str | None:
    tool_name = event.get("tool_name", "")
    tool_input = event.get("tool_input", {})
    command = tool_input.get("command", "")
    cwd = event.get("cwd") or os.getcwd()
    if not isinstance(command, str):
        return None

    if tool_name == "apply_patch":
        return "CW05" if patch_changes_permits(command) else None
    if tool_name != "Bash":
        return None

    root = runner(["rev-parse", "--show-toplevel"], cwd)
    if root == os.path.expanduser("~/crm-app-new") or root.startswith("/private/tmp/"):
        if re.search(r"git (push|fetch)", command):
            return "CW03"

    target_dir = command_target_dir(command, cwd)
    branch = runner(["branch", "--show-current"], target_dir)
    if branch in {"main", "develop"} and re.search(r"git commit", command):
        return "CW01"
    if re.search(r"git push.*(--force|--force-with-lease).*(origin )?(develop|main)", command):
        return "CW02"
    if is_permits_path(command):
        return "CW05"
    if is_salesanchor(cwd, runner) and is_psql_write(command):
        if not consume_write_receipt(event):
            return "CW04"
    return None


def record_deny(rule_id: str, tool_name: str) -> None:
    try:
        log_dir = Path.home() / ".codex" / "salesanchor"
        log_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(log_dir, 0o700)
        log_file = log_dir / "guard-events.jsonl"
        descriptor = os.open(log_file, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.fchmod(descriptor, 0o600)
            record = {
                "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "decision": "deny",
                "rule_id": rule_id,
                "tool": tool_name,
            }
            os.write(descriptor, (json.dumps(record, separators=(",", ":")) + "\n").encode())
        finally:
            os.close(descriptor)
    except OSError:
        pass


def deny_output(rule_id: str) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"Blocked by Sales Anchor guard {rule_id}.",
        }
    }


def process(event: dict, runner: GitOutput = git_output) -> dict | None:
    rule_id = evaluate(event, runner)
    if not rule_id:
        return None
    try:
        record_deny(rule_id, event.get("tool_name", ""))
    except OSError:
        pass
    return deny_output(rule_id)


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return 0
    output = process(event)
    if output:
        print(json.dumps(output, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
