#!/usr/bin/env bash
# tools/codex-cli/ の写しを Mac の ~/.codex などへ入れ直す。入れ先は下の表だけ。
# 使い方: install.sh | install.sh --check | install.sh --restore <退避フォルダ名>
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SRC_DIR/../.." && pwd)"
MODE="install"
RESTORE_NAME=""
case "${1:-}" in
  "") ;;
  --check) MODE="check" ;;
  --restore)
    MODE="restore"
    RESTORE_NAME="${2:-}"
    if [[ -z "$RESTORE_NAME" ]]; then echo "install.sh: --restore には退避フォルダ名が必要です。" >&2; exit 2; fi
    ;;
  *) echo "使い方: install.sh [--check | --restore <退避フォルダ名>]" >&2; exit 2 ;;
esac

run_py() {
  SRC_DIR="$SRC_DIR" MODE="$1" RESTORE_NAME="$RESTORE_NAME" BACKUP_DIR="${2:-}" SOURCE_COMMIT="${3:-}" python3 - <<'PY'
import difflib, os, shutil, sys, tempfile
from pathlib import Path

HOME = Path.home()
SRC = Path(os.environ["SRC_DIR"])
MODE = os.environ["MODE"]

# 入れ先の表（リポジトリの写し, 入れ先, 変換するか, 権限(None=元の権限)）
TABLE = [
    ("adapter.py", HOME / ".codex/salesanchor/adapter.py", False, 0o755),
    ("permit_bridge.py", HOME / ".codex/salesanchor/permit_bridge.py", False, None),
    ("permit_bridge.py", HOME / "salesanchor/.codex/hooks/permit_bridge.py", False, None),
    ("pre_tool_use_guard.py", HOME / "salesanchor/.codex/hooks/pre_tool_use_guard.py", False, None),
    ("hooks.global.json", HOME / ".codex/hooks.json", True, None),
    ("hooks.repo.json", HOME / "salesanchor/.codex/hooks.json", True, None),
    ("cxsa.zsh", HOME / ".codex/shell/cxsa.zsh", False, None),
    ("cxastrago.zsh", HOME / ".codex/shell/cxastrago.zsh", False, None),
    ("salesanchor-sol.md", HOME / ".codex/prompts/salesanchor-sol.md", False, None),
    ("claim_handover.py", HOME / ".codex/salesanchor/claim_handover.py", False, 0o755),
    ("salesanchor.rules", HOME / ".codex/rules/salesanchor.rules", False, None),
]

def converted(name, transform):
    data = (SRC / name).read_text(encoding="utf-8")
    return data.replace("__HOME__", str(HOME)) if transform else data

def check():
    differences = 0
    for name, dest, transform, _mode in TABLE:
        want = converted(name, transform).splitlines()
        if not dest.is_file():
            print(f"違い: {name} → {dest}（入れ先が無い）{len(want)}行")
            differences += 1
            continue
        have_text = dest.read_text(encoding="utf-8")
        have = have_text.splitlines()
        diff = [l for l in difflib.unified_diff(have, want, lineterm="", n=0) if l[:1] in "+-" and l[:3] not in ("+++", "---")]
        if "__HOME__" in have_text:
            print(f"違い: {name} → {dest}（__HOME__ が残っている）")
            differences += 1
        elif diff:
            print(f"違い: {name} → {dest}（{len(diff)}行）")
            differences += 1
    print(f"差分: {differences}件")
    return 0 if differences == 0 else 1

def backup(backup_dir):
    backup_dir = Path(backup_dir)
    absent = []
    seen = set()
    for _name, dest, _t, _m in TABLE:
        if dest in seen:
            continue
        seen.add(dest)
        if dest.is_file():
            target = backup_dir / str(dest).lstrip("/")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, target)
        else:
            absent.append(str(dest))
    (backup_dir / "absent.txt").write_text("".join(a + "\n" for a in absent), encoding="utf-8")
    (backup_dir / "source-commit.txt").write_text(os.environ.get("SOURCE_COMMIT", "") + "\n", encoding="utf-8")
    print(f"退避: {backup_dir}")

def install():
    for name, dest, transform, mode in TABLE:
        dest.parent.mkdir(parents=True, exist_ok=True)
        text = converted(name, transform)
        fd, tmp = tempfile.mkstemp(prefix=f".{dest.name}.", dir=dest.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(text)
            if mode is not None:
                perm = mode
            elif dest.exists():
                perm = dest.stat().st_mode & 0o777
            else:
                perm = (SRC / name).stat().st_mode & 0o777
            os.chmod(tmp, perm)
            os.replace(tmp, dest)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    print(f"入れた件数: {len(TABLE)}")

def restore():
    root = HOME / ".codex/backups" / os.environ["RESTORE_NAME"]
    if not root.is_dir():
        print(f"退避フォルダがありません: {root}", file=sys.stderr)
        return 2
    count = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.parent == root and path.name in ("absent.txt", "source-commit.txt"):
            continue
        dest = Path("/" + str(path.relative_to(root)))
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        count += 1
    absent = root / "absent.txt"
    if absent.is_file():
        for line in absent.read_text(encoding="utf-8").splitlines():
            if line and Path(line).is_file():
                Path(line).unlink()
                count += 1
    print(f"戻した件数: {count}")
    return 0

if MODE == "check":
    sys.exit(check())
elif MODE == "backup":
    backup(os.environ["BACKUP_DIR"])
elif MODE == "install":
    install()
elif MODE == "restore":
    sys.exit(restore())
PY
}

if [[ "$MODE" == "check" ]]; then run_py check; exit $?; fi
if [[ "$MODE" == "restore" ]]; then run_py restore; exit $?; fi

cd "$REPO_ROOT"
# 手順0: 手元の写しが本番の元（origin/main）と同じことを確かめる
git fetch origin main
if [[ -n "$(git status --porcelain -- tools/codex-cli/)" ]] || ! git diff --quiet origin/main -- tools/codex-cli/; then
  echo "install.sh: 手元の写しが origin/main と違うため、何も入れずに止まります。" >&2
  exit 1
fi
# 注記: 試験はここでは流さない。クラウドで入れる commit と同じ中身に流し、通った記録を PR に残す（設計 4-7）。
# 手順1: 退避
BACKUP_DIR="$HOME/.codex/backups/codex-cli-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"
run_py backup "$BACKUP_DIR" "$(git rev-parse origin/main)"
# 手順2: 入れる
run_py install
# 手順3: 古い札を外して、差分0件を確かめる
python3 "$HOME/.codex/salesanchor/claim_handover.py" --prune
run_py check
