import os
import subprocess

from conftest import TOOL_DIR


def test_check_reports_differences_without_writing(tmp_path):
    home = tmp_path / "h"
    home.mkdir()
    result = subprocess.run(["bash", str(TOOL_DIR / "install.sh"), "--check"],
                            env={**os.environ, "HOME": str(home)}, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert result.returncode == 1
    assert "差分: 11件" in result.stdout
    assert list(home.iterdir()) == []


def test_install_keeps_current_permission_of_destination(tmp_path):
    home = tmp_path / "h"
    target = home / ".codex/salesanchor/permit_bridge.py"
    target.parent.mkdir(parents=True)
    target.write_text("old\n", encoding="utf-8")
    os.chmod(target, 0o600)
    text = (TOOL_DIR / "install.sh").read_text(encoding="utf-8")
    code = text.split("python3 - <<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
    env = {**os.environ, "HOME": str(home), "SRC_DIR": str(TOOL_DIR), "MODE": "install",
           "RESTORE_NAME": "", "BACKUP_DIR": "", "SOURCE_COMMIT": ""}
    result = subprocess.run(["python3", "-"], input=code, env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert result.returncode == 0, result.stderr
    assert target.stat().st_mode & 0o777 == 0o600
    assert (home / ".codex/salesanchor/adapter.py").stat().st_mode & 0o777 == 0o755
