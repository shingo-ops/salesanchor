"""One-use handoff from the permit-consuming hook to the Codex hook.

No ticket issuance. Both hooks must run, in that order, for the same event.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from datetime import datetime, timezone


def _key(event):
    command = event.get("tool_input", {}).get("command")
    if event.get("tool_name") != "Bash" or not isinstance(command, str) or not command:
        raise ValueError("Invalid event")
    identity = [command, os.path.realpath(event.get("cwd") or os.getcwd()),
                event.get("session_id"), event.get("tool_use_id")]
    return hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()


def _timestamp(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def exchange(event, *, consume_ticket=False, home=None, now=None):
    """The first hook consumes the ticket; the second consumes its bound receipt."""
    home = Path.home() if home is None else Path(home)
    now = datetime.now(timezone.utc).timestamp() if now is None else now
    try:
        key = _key(event)
        directory = home / ".codex" / "salesanchor" / "write-receipts"
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if directory.is_symlink() or directory.stat().st_uid != os.getuid():
            return False
        os.chmod(directory, 0o700)
        lock_fd = os.open(directory / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(lock_fd, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            receipt = directory / (key + ".json")
            if consume_ticket:
                # A previous failed attempt must not leave a usable grant.
                receipt.unlink(missing_ok=True)
                for ticket in sorted((home / ".claude" / "permits").glob("danger-permit-*.json")):
                    try:
                        fd = os.open(ticket, os.O_RDONLY | os.O_NOFOLLOW)
                        with os.fdopen(fd) as stream:
                            if os.fstat(stream.fileno()).st_uid != os.getuid():
                                continue
                            data = json.load(stream)
                        created = _timestamp(data["created_at"])
                        expires = _timestamp(data["expires_at"])
                        if (data.get("op") != "psql write" or data.get("created_by") != "manual"
                                or not created <= now < expires or not 0 < expires - created <= 1800):
                            continue
                        # Claim before granting. Competing old consumers may have removed it.
                        ticket.unlink()
                        fd = os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                        with os.fdopen(fd, "w") as stream:
                            json.dump({"key": key, "issued": now, "expires": min(expires, now + 30)}, stream)
                            stream.flush()
                            os.fsync(stream.fileno())
                        return True
                    except (OSError, ValueError, KeyError, TypeError):
                        continue
                return False
            try:
                fd = os.open(receipt, os.O_RDONLY | os.O_NOFOLLOW)
                with os.fdopen(fd) as stream:
                    stat = os.fstat(stream.fileno())
                    if stat.st_uid != os.getuid() or stat.st_mode & 0o077:
                        return False
                    data = json.load(stream)
                receipt.unlink()
                return (data.get("key") == key and data["issued"] <= now < data["expires"]
                        and 0 < data["expires"] - data["issued"] <= 30)
            except (OSError, ValueError, KeyError, TypeError):
                return False
    except (OSError, ValueError, TypeError):
        return False


def wait_for_receipt(event, *, timeout=3.0, home=None):
    """Hooks may run concurrently. Wait boundedly without issuing a grant."""
    deadline = time.monotonic() + timeout
    while True:
        if exchange(event, home=home):
            return True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        time.sleep(min(0.025, remaining))


if __name__ == "__main__":
    try:
        event = json.load(sys.stdin)
        allowed = exchange(event, consume_ticket=sys.argv[1:] == ["consume-ticket"])
    except (ValueError, TypeError):
        allowed = False
    if allowed:
        print("consumed")
    sys.exit(0 if allowed else 2)
