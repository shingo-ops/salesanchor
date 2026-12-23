#!/usr/bin/env python3
"""Codex PreToolUse guard for the verified Sales Anchor rules CW01--CW05 and CW08."""

from __future__ import annotations

import json
import importlib.util
import os
import re
import shlex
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


GLOBAL_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
PREFIX_COMMANDS = {
    "env", "sudo", "command", "builtin", "exec", "time", "nohup", "nice", "xargs",
    "timeout", "if", "then", "elif", "else", "while", "until", "do", "{", "!",
}
PREFIX_VALUE_OPTIONS = {"-u", "-g", "-n", "-s", "-k"}
SEPARATOR_CHARS = set(";&|()\n")
COMMIT_VALUE_OPTIONS = {
    "-m", "-F", "-C", "-c", "-t", "--message", "--file", "--template", "--author",
    "--date", "--fixup", "--squash", "--trailer",
}
COMMIT_VALUE_LETTERS = "mFCct"
COMMIT_INLINE_VALUE_LETTERS = "uS"


def long_option_name(word: str) -> str | None:
    if not word.startswith("--") or word == "--":
        return None
    return word.split("=", 1)[0]


def abbreviates(name: str, full: str, minimum: int) -> bool:
    return len(name) >= minimum and full.startswith(name)


def split_words(segment: str) -> list[str]:
    try:
        return shlex.split(segment)
    except ValueError:
        return segment.split()


def short_cluster(word: str) -> bool:
    return re.fullmatch(r"-[A-Za-z]+", word) is not None


def commit_skips_checks(args: list[str]) -> bool:
    index = 0
    while index < len(args):
        word = args[index]
        index += 1
        if word == "--":
            break
        if word in COMMIT_VALUE_OPTIONS:
            index += 1
            continue
        name = long_option_name(word)
        if name is not None and (
            abbreviates(name, "--no-verify", 6) or abbreviates(name, "--amend", 4)
        ):
            return True
        if short_cluster(word):
            for position, letter in enumerate(word[1:], start=1):
                if letter in COMMIT_VALUE_LETTERS:
                    if position == len(word) - 1:
                        index += 1
                    break
                if letter in COMMIT_INLINE_VALUE_LETTERS:
                    break
                if letter == "n":
                    return True
    return False


def fetch_forces(args: list[str]) -> bool:
    for word in args:
        if word == "--":
            break
        if word == "-f":
            return True
        name = long_option_name(word)
        if name is not None and abbreviates(name, "--force", 4):
            return True
        if short_cluster(word) and "f" in word[1:]:
            return True
        if not word.startswith("-") and word.startswith("+"):
            return True
    return False


def segment_skips_checks(words: list[str]) -> bool:
    index = 0
    while index < len(words):
        word = words[index]
        assignment = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", word, re.DOTALL)
        if assignment:
            if assignment.group(1).startswith("GIT_CONFIG") and "core.hookspath" in assignment.group(2).lower():
                return True
            index += 1
        elif word in PREFIX_COMMANDS:
            index += 1
            while index < len(words) and words[index].startswith("-"):
                option = words[index]
                index += 1
                if option in PREFIX_VALUE_OPTIONS:
                    index += 1
            if word == "timeout" and index < len(words):
                index += 1
        else:
            break
    if index >= len(words) or os.path.basename(words[index]) != "git":
        return False
    index += 1
    while index < len(words) and words[index].startswith("-"):
        option = words[index]
        index += 1
        if option.startswith("--config-env="):
            if option.split("=", 1)[1].lower().startswith("core.hookspath"):
                return True
            continue
        if option in GLOBAL_OPTIONS_WITH_VALUE:
            if option in ("-c", "--config-env") and index < len(words) and words[index].lower().startswith("core.hookspath"):
                return True
            index += 1
    if index >= len(words):
        return False
    subcommand, args = words[index], words[index + 1:]
    if subcommand == "commit":
        return commit_skips_checks(args)
    if subcommand in ("push", "merge", "pull"):
        for word in args:
            if word == "--":
                break
            name = long_option_name(word)
            if name is not None and abbreviates(name, "--no-verify", 6):
                return True
    if subcommand in ("fetch", "pull") and fetch_forces(args):
        return True
    if subcommand == "config":
        reads = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "-l", "--list"}
        new_reads = bool(args) and args[0] in ("get", "list")
        if any(word.lower() == "core.hookspath" for word in args) and not reads.intersection(args) and not new_reads:
            return True
    return False


def is_separator(word: str) -> bool:
    return bool(word) and all(char in SEPARATOR_CHARS for char in word)


def has_hookspath_assignment(words: list[str]) -> bool:
    for word in words:
        assignment = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", word, re.DOTALL)
        if (
            assignment
            and assignment.group(1).startswith("GIT_CONFIG")
            and "core.hookspath" in assignment.group(2).lower()
        ):
            return True
    return False


HEREDOC_START = re.compile(
    r"(?<!<)<<(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2(?=[ \t\n;&|<>)]|$)"
)


def heredoc_body_eol(command: str, start: int) -> int:
    """start 以降で、直前の "\\" の数が偶数の最初の改行の位置。無ければ -1。"""
    index = command.find("\n", start)
    while index != -1:
        backslashes = 0
        cursor = index - 1
        while cursor >= start and command[cursor] == "\\":
            backslashes += 1
            cursor -= 1
        if backslashes % 2 == 0:
            return index
        index = command.find("\n", index + 1)
    return -1


def strip_heredocs(command: str) -> str:
    position = 0
    while True:
        match = HEREDOC_START.search(command, position)
        if not match:
            return command
        eol = heredoc_body_eol(command, match.end())
        if eol == -1:
            return command
        delimiter = match.group(3)
        strip_tabs = match.group(1) == "-"
        line_start = eol + 1
        closing_end = -1
        while line_start <= len(command):
            line_end = command.find("\n", line_start)
            if line_end == -1:
                line_end = len(command)
            line = command[line_start:line_end]
            if strip_tabs:
                line = line.lstrip("\t")
            if line == delimiter:
                closing_end = line_end
                break
            if line_end >= len(command):
                break
            line_start = line_end + 1
        if closing_end == -1:
            return command
        command = command[:eol] + command[closing_end:]
        position = eol


def skips_checks(command: str) -> bool:
    command = strip_heredocs(command)
    command = command.replace("\\\n", " ")
    command = command.replace("`", "\n")
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace = " \t\r"
        lexer.commenters = ""
        words = list(lexer)
    except ValueError:
        if has_hookspath_assignment(command.split()):
            return True
        for segment in re.split(r"&&|\|\||;|\||\n", command):
            if segment_skips_checks(split_words(segment)):
                return True
        return False
    if has_hookspath_assignment(words):
        return True
    segment: list[str] = []
    for word in words:
        if is_separator(word):
            if segment_skips_checks(segment):
                return True
            segment = []
        else:
            segment.append(word)
    return segment_skips_checks(segment)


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


def evaluate(event: dict, runner: GitOutput = git_output, only: str | None = None) -> str | None:
    tool_name = event.get("tool_name", "")
    tool_input = event.get("tool_input", {})
    command = tool_input.get("command", "")
    cwd = event.get("cwd") or os.getcwd()
    if not isinstance(command, str):
        return None

    if only == "CW08":
        if tool_name == "Bash" and skips_checks(command) and is_salesanchor(command_target_dir(command, cwd), runner):
            return "CW08"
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
    if skips_checks(command) and is_salesanchor(target_dir, runner):
        return "CW08"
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


CW08_REASON = (
    "確かめ（hook）を飛ばす指定、直前の記録の書き換え（--amend）、強制の取り込みは使えません。"
    "指定を外して流し直してください。確かめで落ちたときは、落ちた理由を直してから記録し直します。"
)


def deny_output(rule_id: str) -> dict:
    reason = f"Blocked by Sales Anchor guard {rule_id}."
    if rule_id == "CW08":
        reason = f"{reason}{CW08_REASON}"
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def process(event: dict, runner: GitOutput = git_output, only: str | None = None) -> dict | None:
    rule_id = evaluate(event, runner, only=only)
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
    only = "CW08" if sys.argv[1:] == ["--only", "CW08"] else None
    output = process(event, only=only)
    if output:
        print(json.dumps(output, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
