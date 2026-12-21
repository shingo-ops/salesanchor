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
    assert "差分: 10件" in result.stdout
    assert list(home.iterdir()) == []
