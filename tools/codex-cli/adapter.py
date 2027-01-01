#!/usr/bin/env python3
"""Codex hook adapter for the existing Sales Anchor development guards.

The adapter translates Codex hook inputs into the input shape accepted by the
existing read-only Claude guard scripts. It never executes the requested tool.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


ELIGIBLE_BRANCH_PREFIXES = ("feature/", "fix/", "release/")
SALESANCHOR_REMOTE = re.compile(r"github\.com(?::|/)shingo-ops/salesanchor(?:\.git)?$")
PATCH_HEADER = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.*)$")
MOVE_HEADER = re.compile(r"^\*\*\* Move to: (.*)$")
CONTROL_CHARACTER = re.compile(r"[\x00-\x1f\x7f]")
LEADING_CD = re.compile(
    r"^\s*cd[ \t]+(?:--[ \t]+)?(\"[^\"$`\n]*\"|'[^'\n]*'|[^\s;&|<>()$`\\]+)"
    r"[ \t]*(?:&&|;|\n|$)"
)
class Denied(RuntimeError):
    """A relevant hook operation could not be proven safe."""


@dataclass(frozen=True)
class AdapterConfig:
    worktree_only_guard: Path
    worktree_access_guard: Path
    cw_guard: Path
    events_log: Path
    state_dir: Path
    claude_home: Path
    notify_script: Path
    timeout_seconds: float = 5.0


@dataclass(frozen=True)
class RepoContext:
    root: Path
    branch: str
    main_root: Path
    claims_file: Path
    registered: bool


@dataclass(frozen=True)
class PatchTarget:
    operation: str
    raw_path: str
    lexical_path: Path
    canonical_path: Path


@dataclass(frozen=True)
class PrBody:
    text: str
    source: str


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def deny_output(reason: str) -> dict[str, Any]:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def event_name(event: Mapping[str, Any]) -> str:
    value = event.get("hook_event_name", event.get("hookEventName", ""))
    if isinstance(value, str):
        return value.lower().replace("_", "")
    return ""


def require_session_id(event: Mapping[str, Any]) -> str:
    value = event.get("session_id")
    if not isinstance(value, str) or not value.strip() or CONTROL_CHARACTER.search(value):
        raise Denied("Sales Anchor Codex guard requires a valid session_id.")
    return value.strip()


def owner_identity(event: Mapping[str, Any], environ: Mapping[str, str]) -> str:
    session_id = require_session_id(event)
    terminal_id = environ.get("TERM_SESSION_ID", "").strip()
    if terminal_id and not CONTROL_CHARACTER.search(terminal_id):
        return terminal_id
    return f"codex:{session_id}"


def require_absolute_directory(value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value or not os.path.isabs(value):
        raise Denied(f"{label} must be an absolute existing directory.")
    missing = f"{label}: {value} はありません（フォルダではありません）。場所の名前を確かめてください。"
    try:
        path = Path(value).resolve(strict=True)
    except OSError as exc:
        raise Denied(missing) from exc
    if not path.is_dir():
        raise Denied(missing)
    return path


def run_git(cwd: Path, arguments: Sequence[str]) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(cwd), *arguments],
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise Denied(f"Git context could not be verified: {' '.join(arguments)}") from exc
    return result.stdout.strip()


def parse_worktree_roots(porcelain: str) -> set[Path]:
    roots: set[Path] = set()
    for line in porcelain.splitlines():
        if line.startswith("worktree "):
            roots.add(Path(line.removeprefix("worktree ")).resolve(strict=False))
    return roots


def repo_context(cwd: Path) -> RepoContext | None:
    try:
        root = Path(run_git(cwd, ["rev-parse", "--show-toplevel"])).resolve(strict=True)
        remote = run_git(root, ["remote", "get-url", "origin"])
    except Denied:
        return None
    if not SALESANCHOR_REMOTE.search(remote):
        return None
    branch = run_git(root, ["branch", "--show-current"])
    common_raw = run_git(root, ["rev-parse", "--git-common-dir"])
    common_dir = Path(common_raw)
    if not common_dir.is_absolute():
        common_dir = root / common_dir
    common_dir = common_dir.resolve(strict=True)
    main_root = common_dir.parent if common_dir.name == ".git" else common_dir.parent
    roots = parse_worktree_roots(run_git(root, ["worktree", "list", "--porcelain"]))
    return RepoContext(
        root=root,
        branch=branch,
        main_root=main_root,
        claims_file=main_root / ".claude-pipeline" / "claims.json",
        registered=root in roots,
    )


def is_within(path: Path, root: Path) -> bool:
    try:
        return os.path.commonpath((str(path), str(root))) == str(root)
    except ValueError:
        return False


def resolve_patch_path(cwd: Path, raw_path: str) -> tuple[Path, Path]:
    if not raw_path or raw_path != raw_path.strip() or CONTROL_CHARACTER.search(raw_path):
        raise Denied("apply_patch contains an empty or invalid file path.")
    expanded = Path(os.path.expanduser(raw_path))
    lexical = Path(os.path.abspath(expanded if expanded.is_absolute() else cwd / expanded))
    canonical = Path(os.path.realpath(lexical))
    return lexical, canonical


def parse_patch(command: Any, cwd: Path) -> list[PatchTarget]:
    if not isinstance(command, str):
        raise Denied("apply_patch command must be a string.")
    lines = command.splitlines()
    if len(lines) < 3 or lines[0] != "*** Begin Patch" or lines[-1] != "*** End Patch":
        raise Denied("apply_patch envelope is missing or malformed.")

    raw_targets: list[tuple[str, str]] = []
    active_operation: str | None = None
    active_path: str | None = None
    move_may_follow = False
    seen_headers: set[str] = set()
    for line in lines[1:-1]:
        header = PATCH_HEADER.match(line)
        if header:
            operation, raw_path = header.groups()
            if raw_path in seen_headers:
                raise Denied("apply_patch repeats a structural file header.")
            seen_headers.add(raw_path)
            raw_targets.append((operation, raw_path))
            active_operation = operation
            active_path = raw_path
            move_may_follow = operation == "Update"
            continue
        move = MOVE_HEADER.match(line)
        if move:
            raw_path = move.group(1)
            if active_operation != "Update" or active_path is None or not move_may_follow:
                raise Denied("apply_patch contains an orphan Move destination.")
            if raw_path in seen_headers:
                raise Denied("apply_patch repeats a structural file header.")
            seen_headers.add(raw_path)
            raw_targets.append(("Move", raw_path))
            active_operation = None
            active_path = None
            move_may_follow = False
            continue
        if line == "*** End of File":
            move_may_follow = False
            continue
        if line.startswith("*** "):
            raise Denied(f"apply_patch contains an unknown structural header: {line}")
        move_may_follow = False

    if not raw_targets:
        raise Denied("apply_patch contains no recognized file operation.")

    targets: list[PatchTarget] = []
    resolved: set[tuple[Path, Path]] = set()
    for operation, raw_path in raw_targets:
        lexical, canonical = resolve_patch_path(cwd, raw_path)
        key = (lexical, canonical)
        if key in resolved:
            raise Denied("apply_patch targets the same resolved path more than once.")
        resolved.add(key)
        targets.append(PatchTarget(operation, raw_path, lexical, canonical))
    return targets


def effective_bash_cwd(event: Mapping[str, Any]) -> Path:
    tool_input = event.get("tool_input", {})
    if not isinstance(tool_input, Mapping):
        raise Denied("Bash tool_input is invalid.")
    base_value = tool_input.get("workdir", event.get("cwd"))
    base = require_absolute_directory(base_value, "Bash working directory")
    command = tool_input.get("command", "")
    if not isinstance(command, str):
        raise Denied("Bash command must be a string.")
    if re.match(r"^\s*cd(?:\s|$)", command):
        match = LEADING_CD.match(command)
        if not match:
            raise Denied("Bash leading cd could not be resolved safely.")
        try:
            path = shlex.split(match.group(1))[0]
        except (ValueError, IndexError) as exc:
            raise Denied("Bash leading cd could not be resolved safely.") from exc
        candidate = Path(os.path.expanduser(path))
        if not candidate.is_absolute():
            candidate = base / candidate
        base = candidate.resolve(strict=True)
        if not base.is_dir():
            raise Denied("Bash leading cd target is unavailable.")
    return base


def bash_event_for_effective_cwd(
    event: Mapping[str, Any], effective_cwd: Path
) -> dict[str, Any]:
    converted = dict(event)
    original_input = event.get("tool_input", {})
    if not isinstance(original_input, Mapping):
        raise Denied("Bash tool_input is invalid.")
    command = original_input.get("command", "")
    if not isinstance(command, str):
        raise Denied("Bash command must be a string.")
    if re.match(r"^\s*cd(?:\s|$)", command):
        match = LEADING_CD.match(command)
        if not match:
            raise Denied("Bash leading cd could not be resolved safely.")
        command = command[match.end() :].lstrip()
    tool_input = dict(original_input)
    tool_input["workdir"] = str(effective_cwd)
    tool_input["command"] = command
    converted["cwd"] = str(effective_cwd)
    converted["tool_input"] = tool_input
    return converted


def ensure_worktree_id(context: RepoContext) -> None:
    if context.root == context.main_root:
        return
    marker = context.root / ".worktree-id"
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Denied("Registered Sales Anchor worktree is missing a valid .worktree-id.") from exc
    recorded = data.get("worktree_path")
    if not isinstance(recorded, str) or Path(recorded).resolve(strict=False) != context.root:
        raise Denied("Sales Anchor .worktree-id does not match the active worktree.")


def validate_context_for_mutation(context: RepoContext) -> None:
    if not context.registered:
        raise Denied("Sales Anchor path is not a registered Git worktree.")
    if context.root == context.main_root or context.branch in {"main", "develop", "master"}:
        raise Denied("Sales Anchor main/develop supervision scopes cannot be claimed for mutation.")
    if not context.branch.startswith(ELIGIBLE_BRANCH_PREFIXES):
        raise Denied(f"Sales Anchor branch is not claim-eligible: {context.branch or '(detached)'}")
    ensure_worktree_id(context)


def atomic_write_json(path: Path, data: Mapping[str, Any], mode: int) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary_path = Path(temporary)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
        os.chmod(path, mode)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def claim_worktree(context: RepoContext, owner: str, timestamp: str) -> None:
    validate_context_for_mutation(context)
    claims_file = context.claims_file
    if not claims_file.is_file():
        raise Denied(f"Canonical claims file is unavailable: {claims_file}")
    lock_path = claims_file.with_name(f".{claims_file.name}.codex.lock")
    lock_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as lock_stream:
        os.chmod(lock_path, 0o600)
        fcntl.flock(lock_stream.fileno(), fcntl.LOCK_EX)
        before = claims_file.read_bytes()
        try:
            claims = json.loads(before.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise Denied("Canonical claims file is invalid JSON.") from exc
        if not isinstance(claims, dict):
            raise Denied("Canonical claims file must contain an object.")
        existing = claims.get(context.branch)
        canonical_root = str(context.root)
        if existing:
            if not isinstance(existing, dict):
                raise Denied(f"Existing claim for {context.branch} is malformed.")
            existing_owner = existing.get("session")
            existing_path = existing.get("worktree_path")
            if existing_owner != owner or not isinstance(existing_path, str):
                if claims_file.read_bytes() != before:
                    raise Denied("Claims changed while checking a conflicting owner.")
                raise Denied(
                    f"この作業場所（{context.branch}）は別のタブの会話が持っています。"
                    f"続けるには、新しいタブで `cxsa --worktree {context.root}` を打って引き継いでください。"
                )
            if Path(existing_path).resolve(strict=False) != context.root:
                raise Denied(f"Existing claim path does not match {context.branch}.")
            return
        claims[context.branch] = {
            "session": owner,
            "worktree_path": canonical_root,
            "claimed_at": timestamp,
        }
        mode = claims_file.stat().st_mode & 0o777 or 0o600
        atomic_write_json(claims_file, claims, mode)
        verified = json.loads(claims_file.read_text(encoding="utf-8"))
        if verified.get(context.branch, {}).get("session") != owner:
            raise Denied("Canonical claim registration could not be verified.")


def record_start_once(
    config: AdapterConfig, context: RepoContext, owner: str, timestamp: str
) -> None:
    config.state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(config.state_dir, 0o700)
    key = hashlib.sha256(f"{owner}\0{context.root}".encode()).hexdigest()
    marker = config.state_dir / f"start-{key}.lock"
    with marker.open("a+", encoding="utf-8") as marker_stream:
        os.chmod(marker, 0o600)
        fcntl.flock(marker_stream.fileno(), fcntl.LOCK_EX)
        marker_stream.seek(0)
        if marker_stream.read().strip() == "recorded":
            return
        config.events_log.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        descriptor = os.open(config.events_log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        record = {
            "type": "start",
            "session": owner,
            "branch": context.branch or "unknown",
            "ts": timestamp,
            "pwd": str(context.root),
        }
        try:
            os.fchmod(descriptor, 0o600)
            os.write(descriptor, (json.dumps(record, ensure_ascii=False) + "\n").encode())
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        marker_stream.seek(0)
        marker_stream.truncate()
        marker_stream.write("recorded\n")
        marker_stream.flush()
        os.fsync(marker_stream.fileno())


def ensure_started_and_claimed(
    config: AdapterConfig,
    context: RepoContext,
    owner: str,
    *,
    mutation: bool,
) -> None:
    timestamp = utc_now()
    if mutation:
        claim_worktree(context, owner, timestamp)
    elif context.root != context.main_root and context.branch.startswith(ELIGIBLE_BRANCH_PREFIXES):
        claim_worktree(context, owner, timestamp)
    record_start_once(config, context, owner, timestamp)


def run_guard(
    path: Path,
    interpreter: str,
    event: Mapping[str, Any],
    owner: str,
    timeout: float,
    extra_args: Sequence[str] = (),
) -> None:
    if not path.is_file():
        raise Denied(f"Required shared guard is unavailable: {path}")
    environment = os.environ.copy()
    environment["TERM_SESSION_ID"] = owner
    try:
        result = subprocess.run(
            [interpreter, str(path), *extra_args],
            input=json.dumps(event),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Denied(f"Shared guard failed: {path.name}") from exc
    if result.returncode != 0:
        reason = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else path.name
        raise Denied(f"Shared guard denied or failed: {reason}")
    for line in result.stdout.splitlines():
        try:
            output = json.loads(line)
        except json.JSONDecodeError:
            continue
        decision = output.get("hookSpecificOutput", {}).get("permissionDecision")
        if decision == "deny":
            reason = output.get("hookSpecificOutput", {}).get("permissionDecisionReason", path.name)
            raise Denied(str(reason))


def write_event(event: Mapping[str, Any], target: PatchTarget) -> dict[str, Any]:
    converted = dict(event)
    converted["tool_name"] = "Write"
    converted["tool_input"] = {"file_path": str(target.lexical_path)}
    return converted


def synthetic_patch_event(
    event: Mapping[str, Any], targets: Sequence[PatchTarget]
) -> dict[str, Any]:
    headers = ["*** Begin Patch"]
    seen: set[str] = set()
    for target in targets:
        for path in (target.raw_path, str(target.lexical_path), str(target.canonical_path)):
            if path not in seen:
                headers.append(f"*** Update File: {path}")
                seen.add(path)
    headers.append("*** End Patch")
    converted = dict(event)
    converted["tool_name"] = "apply_patch"
    converted["tool_input"] = {"command": "\n".join(headers)}
    return converted


def run_patch_shared_guards(
    config: AdapterConfig,
    event: Mapping[str, Any],
    owner: str,
    targets: Sequence[PatchTarget],
) -> None:
    for target in targets:
        converted = write_event(event, target)
        run_guard(config.worktree_only_guard, "bash", converted, owner, config.timeout_seconds)
        run_guard(config.worktree_access_guard, "bash", converted, owner, config.timeout_seconds)
    run_guard(
        config.cw_guard,
        sys.executable,
        synthetic_patch_event(event, targets),
        owner,
        config.timeout_seconds,
    )


def cxsa_hint(destination: RepoContext) -> str:
    if destination.branch.startswith("release/"):
        slug = destination.branch.removeprefix("release/")
        return f"新しいタブで `cxsa {slug}`（作成済みなら `cxsa --worktree {destination.root}`）を打ってください。"
    return f"新しいタブで `cxsa --worktree {destination.root}` を打ってください。"


def outside_worktree_message(context: RepoContext, target: PatchTarget) -> str:
    destination = target_salesanchor_context(target)
    if destination is None:
        return f"この会話の作業場所の外（{target.raw_path}）は書き換えられません。"
    return (
        f"この会話は {context.root} の作業場所で動いているため、{target.raw_path} は書き換えられません。"
        f"別の作業場所なら{cxsa_hint(destination)}"
    )


def validate_patch_boundaries(context: RepoContext, targets: Sequence[PatchTarget]) -> None:
    for target in targets:
        if not is_within(target.lexical_path, context.root):
            raise Denied(outside_worktree_message(context, target))
        if not is_within(target.canonical_path, context.root):
            raise Denied(outside_worktree_message(context, target))


def nearest_existing_directory(path: Path) -> Path | None:
    candidate = path if path.is_dir() else path.parent
    while not candidate.exists() and candidate != candidate.parent:
        candidate = candidate.parent
    return candidate if candidate.is_dir() else None


def target_salesanchor_context(target: PatchTarget) -> RepoContext | None:
    for path in (target.lexical_path, target.canonical_path):
        directory = nearest_existing_directory(path)
        if directory is None:
            continue
        context = repo_context(directory)
        if context is not None:
            return context
    return None


class UnsplittableCommand(Denied):
    """The command text could not be split into words by shlex."""


def join_line_continuations(text: str) -> str:
    """Remove backslash-newline pairs exactly where bash does."""
    out: list[str] = []
    state = "outside"
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if state == "single":
            out.append(char)
            if char == "'":
                state = "outside"
            index += 1
            continue
        if char == "\\":
            if index + 1 < length:
                following = text[index + 1]
                if following == "\n":
                    index += 2
                    continue
                out.append(char)
                out.append(following)
                index += 2
                continue
            out.append(char)
            index += 1
            continue
        if state == "outside":
            if char == "'":
                state = "single"
            elif char == '"':
                state = "double"
        elif char == '"':
            state = "outside"
        out.append(char)
        index += 1
    return "".join(out)


def tokenize_single_command(command: str) -> list[str]:
    match = LEADING_CD.match(command) if re.match(r"^\s*cd(?:\s|$)", command) else None
    if re.match(r"^\s*cd(?:\s|$)", command) and not match:
        raise Denied("PR command has an unsupported leading cd.")
    body = command[match.end() :] if match else command
    body = join_line_continuations(body)
    try:
        lexer = shlex.shlex(body, posix=True, punctuation_chars=";&|<>")
        lexer.whitespace_split = True
        lexer.commenters = ""
        values = list(lexer)
    except ValueError as exc:
        raise UnsplittableCommand("PR command contains invalid quoting.") from exc
    return values


def classify_pr_tokens(tokens: Sequence[str]) -> tuple[str, list[str]] | None:
    if len(tokens) >= 3 and tokens[:2] == ["gh", "pr"] and tokens[2] in {"create", "edit"}:
        return tokens[2], list(tokens[3:])
    if len(tokens) >= 2 and tokens[0] == "bash" and Path(tokens[1]).name == "gh-pr-create-safe.sh":
        return "create", list(tokens[2:])
    if tokens and Path(tokens[0]).name == "gh-pr-create-safe.sh":
        return "create", list(tokens[1:])
    if tokens and tokens[0] in {"env", "command", "sudo", "builtin", "exec"}:
        for index in range(len(tokens) - 2):
            if list(tokens[index : index + 2]) == ["gh", "pr"] and tokens[index + 2] in {
                "create",
                "edit",
            }:
                raise Denied("PR command prefix is ambiguous; invoke gh pr directly.")
        if any(Path(token).name == "gh-pr-create-safe.sh" for token in tokens):
            raise Denied("PR wrapper prefix is ambiguous; invoke the wrapper directly.")
    if tokens and tokens[0] in {"bash", "zsh", "sh"} and any(
        "gh pr create" in token or "gh pr edit" in token for token in tokens[1:]
    ):
        raise Denied("Nested shell PR commands are not inspectable; invoke gh pr directly.")
    return None


def body_option(arguments: Sequence[str]) -> tuple[str, str] | None:
    found: list[tuple[str, str]] = []
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        if argument in {"--body", "--body-file"}:
            if index + 1 >= len(arguments):
                raise Denied(f"{argument} requires one literal value.")
            found.append((argument, arguments[index + 1]))
            index += 2
            continue
        if argument.startswith("--body-file="):
            found.append(("--body-file", argument.split("=", 1)[1]))
        elif argument.startswith("--body="):
            found.append(("--body", argument.split("=", 1)[1]))
        index += 1
    if len(found) > 1:
        raise Denied("PR command must contain exactly one body option.")
    return found[0] if found else None


def extract_pr_body(command: str, cwd: Path) -> PrBody | None:
    try:
        tokens = tokenize_single_command(command)
    except UnsplittableCommand:
        stripped = command.replace("\\\n", "")
        for quote in ("'", '"', "\\"):
            stripped = stripped.replace(quote, "")
        stripped = stripped.lower()
        if re.search(r"(?<![A-Za-z0-9_.\-])gh(?![A-Za-z0-9_.\-])", stripped) or (
            "gh-pr-create-safe" in stripped
        ):
            raise
        return None
    segments: list[list[str]] = [[]]
    for token in tokens:
        if token and set(token) <= set(";&|<>"):
            if segments[-1]:
                segments.append([])
            continue
        segments[-1].append(token)
    segments = [segment for segment in segments if segment]
    classified_segments: list[tuple[str, list[str]]] = []
    for segment in segments:
        classified = classify_pr_tokens(segment)
        if classified is not None:
            classified_segments.append(classified)
    if not classified_segments:
        return None
    if len(classified_segments) != 1 or len(segments) != 1:
        raise Denied("PR validation supports one literal PR command per tool call.")
    operation, arguments = classified_segments[0]
    if any("$" in argument or "`" in argument for argument in tokens):
        raise Denied("PR command must not contain shell expansion.")
    option_and_value = body_option(arguments)
    if option_and_value is None:
        if operation == "create":
            raise Denied("PR creation requires one literal --body-file or --body value.")
        return None
    option, literal = option_and_value
    if option == "--body":
        if not literal:
            raise Denied("PR body must not be empty.")
        return PrBody(literal, "inline")
    if literal == "-":
        raise Denied("PR body from stdin is not inspectable; use a literal --body-file.")
    body_path = Path(os.path.expanduser(literal))
    if not body_path.is_absolute():
        body_path = cwd / body_path
    body_path = body_path.resolve(strict=False)
    if not body_path.is_file():
        raise Denied(f"PR body file is unavailable: {body_path}")
    try:
        return PrBody(body_path.read_text(encoding="utf-8"), str(body_path))
    except (OSError, UnicodeError) as exc:
        raise Denied(f"PR body file could not be read: {body_path}") from exc


def validate_pr_body(context: RepoContext, body: PrBody, timeout: float) -> None:
    validator = context.root / "scripts" / "dev" / "validate-pr-body.sh"
    if not validator.is_file():
        raise Denied(f"Canonical PR body validator is unavailable: {validator}")
    try:
        environment = os.environ.copy()
        environment.pop("PR_BODY_VALIDATE_SKIP", None)
        result = subprocess.run(
            ["bash", str(validator)],
            cwd=context.root,
            input=body.text,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Denied("Canonical PR body validation failed to run.") from exc
    if result.returncode != 0:
        detail = result.stderr.strip().splitlines()[0] if result.stderr.strip() else body.source
        raise Denied(f"Canonical PR body validation failed: {detail}")


def notify_plan_if_needed(
    config: AdapterConfig, event: Mapping[str, Any], cwd: Path
) -> None:
    command = event.get("tool_input", {}).get("command") if isinstance(event.get("tool_input"), Mapping) else None
    try:
        targets = parse_patch(command, cwd)
    except Denied:
        return
    plans_root = (config.claude_home / "plans").resolve(strict=False)
    if not any(is_within(target.canonical_path, plans_root) for target in targets):
        return
    if not config.notify_script.is_file():
        return
    subprocess.Popen(
        ["bash", str(config.notify_script), "プラン作成完了です"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def process_event(
    config: AdapterConfig,
    event: Mapping[str, Any],
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any] | None:
    environment = os.environ if environ is None else environ
    owner = owner_identity(event, environment)
    name = event_name(event)

    if name == "sessionstart":
        cwd = require_absolute_directory(event.get("cwd"), "SessionStart cwd")
        context = repo_context(cwd)
        if context is None:
            return None
        ensure_started_and_claimed(config, context, owner, mutation=False)
        return None

    tool_name = event.get("tool_name")
    if name == "posttooluse" and tool_name == "apply_patch":
        cwd = require_absolute_directory(event.get("cwd"), "apply_patch cwd")
        notify_plan_if_needed(config, event, cwd)
        return None
    if name and name != "pretooluse":
        return None

    if tool_name == "apply_patch":
        cwd = require_absolute_directory(event.get("cwd"), "apply_patch cwd")
        tool_input = event.get("tool_input")
        if not isinstance(tool_input, Mapping):
            raise Denied("apply_patch tool_input is invalid.")
        targets = parse_patch(tool_input.get("command"), cwd)
        context = repo_context(cwd)
        if context is None:
            run_patch_shared_guards(config, event, owner, targets)
            foreign_contexts = [target_salesanchor_context(target) for target in targets]
            if any(item is not None for item in foreign_contexts):
                destination = next(item for item in foreign_contexts if item is not None)
                raise Denied(
                    f"この会話は {cwd} で始まっているため、{destination.root} は書き換えられません。"
                    f"{cxsa_hint(destination)}"
                )
            return None
        ensure_started_and_claimed(config, context, owner, mutation=True)
        validate_patch_boundaries(context, targets)
        run_patch_shared_guards(config, event, owner, targets)
        return None

    if tool_name == "Bash":
        cwd = effective_bash_cwd(event)
        context = repo_context(cwd)
        if context is None:
            return None
        converted = bash_event_for_effective_cwd(event, cwd)
        ensure_started_and_claimed(config, context, owner, mutation=False)
        run_guard(config.worktree_only_guard, "bash", converted, owner, config.timeout_seconds)
        run_guard(config.worktree_access_guard, "bash", converted, owner, config.timeout_seconds)
        run_guard(config.cw_guard, sys.executable, converted, owner, config.timeout_seconds, ("--only", "CW08"))
        command = converted.get("tool_input", {}).get("command")
        if not isinstance(command, str):
            raise Denied("Bash command must be a string.")
        body = extract_pr_body(command, cwd)
        if body is not None:
            validate_pr_body(context, body, config.timeout_seconds)
        return None
    return None


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree-only-guard", type=Path, required=True)
    parser.add_argument("--worktree-access-guard", type=Path, required=True)
    parser.add_argument("--cw-guard", type=Path, required=True)
    parser.add_argument("--events-log", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--claude-home", type=Path, required=True)
    parser.add_argument("--notify-script", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=5.0)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    config = AdapterConfig(
        worktree_only_guard=args.worktree_only_guard,
        worktree_access_guard=args.worktree_access_guard,
        cw_guard=args.cw_guard,
        events_log=args.events_log,
        state_dir=args.state_dir,
        claude_home=args.claude_home,
        notify_script=args.notify_script,
        timeout_seconds=args.timeout,
    )
    try:
        raw = sys.stdin.read()
        event = json.loads(raw)
        if not isinstance(event, dict):
            raise Denied("Codex hook input must be a JSON object.")
        output = process_event(config, event)
    except (json.JSONDecodeError, OSError, TypeError, AttributeError, ValueError, Denied) as exc:
        print(json.dumps(deny_output(str(exc)), ensure_ascii=False, separators=(",", ":")))
        return 0
    if output:
        print(json.dumps(output, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
