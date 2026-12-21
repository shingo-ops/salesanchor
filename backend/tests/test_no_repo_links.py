"""出荷するコードに開発リポジトリへのリンクを書かない（PO 2026-12-22）。

backend/app の .py .html .txt .json に、開発リポジトリの URL が 0 件であることを確かめる。
試験自身が引っかからないよう、探す文字は組み立てる。
"""
from __future__ import annotations

from pathlib import Path

_APP = Path(__file__).resolve().parents[1] / "app"
_NEEDLE = "/".join(["github.com", "shingo-ops"])
_SUFFIXES = {".py", ".html", ".txt", ".json"}


def test_no_repo_links_in_backend_app():
    hits = []
    for path in sorted(_APP.rglob("*")):
        if not path.is_file() or path.suffix not in _SUFFIXES:
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
            if _NEEDLE in line:
                hits.append(f"{path.relative_to(_APP)}:{lineno}")
    assert hits == [], "開発リポジトリへのリンクが入っています:\n" + "\n".join(hits)
