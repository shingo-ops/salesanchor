"""プログラムの中に AI の名前の写しが無いことを見る（K1）。

設計: docs/handoff/line-extraction-ai-ssot/design.md（受け入れ基準 K1・§5 の2）
使う AI の名前は担当表（public.ai_job_assignments）だけに置く。ここで見る型は recon.md §2 と同じ。
除くのは次の2か所だけ。印が無くなるか増えたら不合格にする。
- backend/app/services/llm_budget.py の料金表（始まりと終わりの印の間。名前ごとの単価で、どれを使うかの設定ではない）
- backend/app/services/tenant.py の印の付いた1行（訳文の表の列の既定値。過去の行を書いた AI の記録用）
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

PRICING_FILE = "backend/app/services/llm_budget.py"
PRICING_BEGIN = "AI-MODEL-PRICING-BEGIN"
PRICING_END = "AI-MODEL-PRICING-END"
COLUMN_FILE = "backend/app/services/tenant.py"
COLUMN_MARK = "AI-MODEL-COLUMN-DEFAULT"

SCAN_DIRS = ("backend/app", "secretary-agent", "secretary-codex")
SCAN_FILES = ("docker-compose.yml", ".github/workflows/deploy.yml")
_SKIP_PARTS = {"__pycache__", "node_modules", "fixtures"}

FORBIDDEN = re.compile(
    r"""gemini-[0-9]
      | gpt-[0-9]
      | claude-(?:sonnet|opus|haiku|fable|[0-9])
      | (?P<q>["'`])(?:sonnet|opus|haiku)(?P=q)
      | TRANSLATION_MODEL
      | (?:getenv|environ)[^\n]*MODEL
    """,
    re.IGNORECASE | re.VERBOSE,
)


def _scanned_files() -> list[Path]:
    files = [REPO / name for name in SCAN_FILES]
    for directory in SCAN_DIRS:
        for path in sorted((REPO / directory).rglob("*")):
            if not path.is_file() or _SKIP_PARTS & set(path.parts) or ".test." in path.name:
                continue
            files.append(path)
    return files


def _without_exceptions(relative: str, lines: list[str]) -> list[tuple[int, str]]:
    """(行番号, 行)。除く2か所を外す。印の数や場所がおかしければ AssertionError。"""
    numbered = list(enumerate(lines, start=1))
    begins = [n for n, line in numbered if PRICING_BEGIN in line]
    ends = [n for n, line in numbered if PRICING_END in line]
    marks = [n for n, line in numbered if COLUMN_MARK in line]
    if relative == PRICING_FILE:
        assert len(begins) == 1 and len(ends) == 1 and begins[0] < ends[0], (
            f"{relative}: 料金表の始まりと終わりの印は1つずつ（始まり {begins}・終わり {ends}）"
        )
        numbered = [(n, line) for n, line in numbered if not begins[0] <= n <= ends[0]]
    else:
        assert not begins and not ends, f"{relative}: 料金表の印はこのファイルに置けない"
    if relative == COLUMN_FILE:
        assert len(marks) == 1, f"{relative}: 列の既定値の印は1行だけ（{marks}）"
        assert "engine " in lines[marks[0] - 1], f"{relative}: 印は訳文の列 engine の行に付ける"
        numbered = [(n, line) for n, line in numbered if n != marks[0]]
    else:
        assert not marks, f"{relative}: 列の既定値の印はこのファイルに置けない"
    return numbered


def _violations(relative: str, text: str) -> list[str]:
    return [
        f"{relative}:{n}: {line.strip()}"
        for n, line in _without_exceptions(relative, text.splitlines())
        if FORBIDDEN.search(line)
    ]


def test_no_ai_model_name_in_product_code():
    files = _scanned_files()
    scanned = {path.relative_to(REPO).as_posix() for path in files}
    assert {PRICING_FILE, COLUMN_FILE, "secretary-agent/server.mjs", "secretary-codex/server.mjs"} <= scanned
    found: list[str] = []
    for path in files:
        found += _violations(path.relative_to(REPO).as_posix(), path.read_text(encoding="utf-8", errors="replace"))
    assert not found, "AI の名前は担当表だけに置く:\n" + "\n".join(found)


@pytest.mark.parametrize("line", [
    'MODEL = "gemini-3.1-flash-lite"', "model = 'GEMINI-2.5-pro'", "m = `gpt-5`", 'x = "Sonnet"', "x = 'opus'",
    "x = `haiku`", 'x = "claude-sonnet-5"', 'os.getenv("GEMINI_MODEL")', 'os.environ["X_MODEL"]',
    "TRANSLATION_MODEL = x",
])
def test_scanner_finds_each_form(line):
    assert _violations("backend/app/x.py", line)


def test_scanner_allows_only_the_marked_places():
    pricing = f'# {PRICING_BEGIN}\nP = {{"gemini-3.1-flash-lite": 1}}\n# {PRICING_END}\n'
    assert _violations(PRICING_FILE, pricing) == []
    assert _violations(PRICING_FILE, pricing + 'D = "gemini-3.1-flash-lite"\n')
    column = f"    engine varchar DEFAULT 'gemini-2.5-flash' NOT NULL, -- {COLUMN_MARK}\n"
    assert _violations(COLUMN_FILE, column) == []


@pytest.mark.parametrize("relative,text", [
    (PRICING_FILE, "P = {}\n"),
    (PRICING_FILE, f"# {PRICING_BEGIN}\n# {PRICING_END}\n# {PRICING_BEGIN}\n# {PRICING_END}\n"),
    (COLUMN_FILE, "engine varchar\n"),
    (COLUMN_FILE, f"engine a -- {COLUMN_MARK}\nengine b -- {COLUMN_MARK}\n"),
    ("backend/app/x.py", f'M = "gemini-3.1-flash-lite"  # {COLUMN_MARK}\n'),
    ("backend/app/x.py", f"# {PRICING_BEGIN}\n# {PRICING_END}\n"),
])
def test_scanner_fails_when_a_mark_is_missing_or_extra(relative, text):
    with pytest.raises(AssertionError):
        _violations(relative, text)
