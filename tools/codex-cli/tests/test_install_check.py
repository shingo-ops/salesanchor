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
    assert "差分: 16件" in result.stdout
    assert list(home.iterdir()) == []


def _embedded_python():
    text = (TOOL_DIR / "install.sh").read_text(encoding="utf-8")
    return text.split("python3 - <<'PY'\n", 1)[1].split("\nPY\n", 1)[0]


def _run_embedded(home, mode, src_dir=TOOL_DIR):
    env = {**os.environ, "HOME": str(home), "SRC_DIR": str(src_dir), "MODE": mode,
           "RESTORE_NAME": "", "BACKUP_DIR": "", "SOURCE_COMMIT": ""}
    return subprocess.run(["python3", "-"], input=_embedded_python(), env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _models():
    pairs = (line.split("=", 1) for line in (TOOL_DIR / "models.env").read_text(encoding="utf-8").splitlines())
    return dict(pairs)


def test_install_replaces_model_marks_from_models_env(tmp_path):
    home = tmp_path / "h"
    home.mkdir()
    result = _run_embedded(home, "install")
    assert result.returncode == 0, result.stderr
    models = _models()
    generator = (home / ".codex/agents/generator.toml").read_text(encoding="utf-8")
    reviewer = (home / ".codex/agents/reviewer.toml").read_text(encoding="utf-8")
    assert f'model = "{models["WORKER_MODEL"]}"' in generator
    assert f'model = "{models["REVIEWER_MODEL"]}"' in reviewer
    installed = [p for p in home.rglob("*") if p.is_file()]
    assert installed
    for path in installed:
        text = path.read_text(encoding="utf-8")
        assert "__HOME__" not in text, path
        for key in ("LEAD_MODEL", "WORKER_MODEL", "REVIEWER_MODEL"):
            assert f"__{key}__" not in text, path
    cxsa = (home / ".codex/shell/cxsa.zsh").read_text(encoding="utf-8")
    assert f"CXASTRAGO_MODEL='{models['LEAD_MODEL']}'" in cxsa
    check = subprocess.run(["bash", str(TOOL_DIR / "install.sh"), "--check"],
                           env={**os.environ, "HOME": str(home)}, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert check.returncode == 0, check.stdout
    assert "差分: 0件" in check.stdout


def test_install_stops_when_models_env_value_is_malformed(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "models.env").write_text(
        "LEAD_MODEL=GPT 5\nWORKER_MODEL=gpt-reserve\nREVIEWER_MODEL=gpt-5.6-terra\n", encoding="utf-8")
    home = tmp_path / "h"
    home.mkdir()
    result = _run_embedded(home, "install", src)
    assert result.returncode == 2
    assert "models.env" in result.stderr
    assert list(home.iterdir()) == []


def test_install_stops_when_models_env_is_missing_a_key(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "models.env").write_text("LEAD_MODEL=gpt-5.6-terra\nWORKER_MODEL=gpt-reserve\n", encoding="utf-8")
    home = tmp_path / "h"
    home.mkdir()
    result = _run_embedded(home, "install", src)
    assert result.returncode == 2
    assert list(home.iterdir()) == []


def test_check_counts_a_destination_that_still_has_a_model_mark(tmp_path):
    home = tmp_path / "h"
    home.mkdir()
    assert _run_embedded(home, "install").returncode == 0
    target = home / ".codex/agents/generator.toml"
    target.write_text(target.read_text(encoding="utf-8").replace(_models()["WORKER_MODEL"], "__WORKER_MODEL__"),
                      encoding="utf-8")
    check = subprocess.run(["bash", str(TOOL_DIR / "install.sh"), "--check"],
                           env={**os.environ, "HOME": str(home)}, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert check.returncode == 1
    assert "モデルの印が残っている" in check.stdout
    assert "差分: 1件" in check.stdout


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
