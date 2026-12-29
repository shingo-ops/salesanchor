"""役割（ロール）を作る・変える試験を、札（role_catalog_lock）の外で流すのを止める見張り（静的・DB を使わない）。

何を見るか:
役割はクラスタ全体で1つの表にあり、使い捨て DB を分けても全 worker で共有する。
同時に書き換えると `tuple concurrently updated` などで別の試験が落ちる。
そこで backend/tests/ の .py を ast で全部読み、関数ごとに、その関数自身の本文（説明文と入れ子の def は除く）で
次の物を探し、`with role_catalog_lock(...)` の中に無ければ落とす。
  - 役割を作る・変える語、または役割の移行の名前を含む文字列
  - 役割の移行の名前を値に持つ、ファイルの一番上の変数を使う所
役割の移行の一覧は migrations/ から毎回集めるので、新しい移行も対象になる。
`async with` は札と数えない。`with` は同じ関数の中だけを見る。

読めない書き方: 移行の名前を別のファイルから取り込む形は拾えない。

新しく足すときの決まり:
1. 役割を作る文・変える文と役割の移行だけを `with role_catalog_lock():` で囲む（DB の作成と表の準備は外）。
2. 札は入れ子にしない（自分を待って止まる）。札の中で、ほかの札を取る関数を呼ばない。ほかの札の中でもこの札を取らない。
3. 囲めないときは、下の `_REVIEWED` に `"ファイル(backend/tests からの相対)::関数名": "理由"` を足す。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

_TESTS_DIR = Path(__file__).resolve().parent
_MIGRATIONS_DIR = _TESTS_DIR.parents[1] / "migrations"
_SKIP = {Path(__file__).resolve(), _TESTS_DIR / "role_catalog_lock.py"}

_ROLE_WORDS = re.compile(r"\b(?:CREATE|ALTER)\s+(?:ROLE|USER)\b", re.I)
_LOCK_NAME = "role_catalog_lock"

# 札で囲まずに残す関数。
_REVIEWED: dict[str, str] = {
    "test_tenant_duty_rules_pg.py::_check_rules": "役割の名前が毎回違う",
    "test_tenant_isolation_daily_check.py::test_b2_bypass_role": "役割の名前が毎回違う",
    "test_tenant_isolation_daily_check.py::test_b3_plain_role": "役割の名前が毎回違う",
}


def _role_migrations() -> set[str]:
    """migrations/ の直下の .sql のうち、`--` の説明を除いた後に役割を作る・変える語がある物の名前。"""
    names: set[str] = set()
    for path in sorted(_MIGRATIONS_DIR.glob("*.sql")):
        body = re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8", errors="replace"))
        if _ROLE_WORDS.search(body):
            names.add(path.name)
    return names


def _has_migration_name(node: ast.AST, migrations: set[str]) -> bool:
    return any(
        isinstance(n, ast.Constant) and isinstance(n.value, str) and any(m in n.value for m in migrations)
        for n in ast.walk(node)
    )


def _role_variables(tree: ast.Module, migrations: set[str]) -> set[str]:
    """一番上の代入で、値の中に役割の移行の名前がある変数と、それを値に使う変数。"""
    assigns: list[tuple[list[str], ast.expr]] = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
        else:
            continue
        assigns.append(([t.id for t in targets if isinstance(t, ast.Name)], node.value))

    found: set[str] = set()
    while True:
        before = len(found)
        for names, value in assigns:
            uses = any(isinstance(n, ast.Name) and n.id in found for n in ast.walk(value))
            if uses or _has_migration_name(value, migrations):
                found.update(names)
        if len(found) == before:
            return found


def _is_lock(expr: ast.expr) -> bool:
    if not isinstance(expr, ast.Call):
        return False
    func = expr.func
    name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
    return name == _LOCK_NAME


def _unlocked_lines(fn: ast.AST, migrations: set[str], variables: set[str]) -> set[int]:
    """関数自身の本文で、札の外にある対象の行。"""
    lines: set[int] = set()

    def visit(node: ast.AST, locked: bool) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return  # 入れ子は別の関数として数える
        if isinstance(node, ast.With):
            for item in node.items:
                visit(item, locked)
            inner = locked or any(_is_lock(item.context_expr) for item in node.items)
            for stmt in node.body:
                visit(stmt, inner)
            return
        if not locked:
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if _ROLE_WORDS.search(node.value) or any(m in node.value for m in migrations):
                    lines.add(node.lineno)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in variables:
                lines.add(node.lineno)
        for child in ast.iter_child_nodes(node):
            visit(child, locked)

    body = list(fn.body)  # type: ignore[attr-defined]
    if ast.get_docstring(fn) is not None:  # type: ignore[arg-type]
        body = body[1:]
    for stmt in body:
        visit(stmt, False)
    return lines


def _scan_source(rel: str, text: str, migrations: set[str]) -> dict[str, set[int]]:
    """1 ファイルの原文を読み、札の外で役割を書き換える関数を `rel::関数名 -> {行}` で返す。"""
    tree = ast.parse(text)
    variables = _role_variables(tree, migrations)
    found: dict[str, set[int]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        lines = _unlocked_lines(node, migrations, variables)
        if lines:
            found.setdefault(f"{rel}::{node.name}", set()).update(lines)
    return found


def _actual() -> dict[str, set[int]]:
    migrations = _role_migrations()
    found: dict[str, set[int]] = {}
    for path in sorted(_TESTS_DIR.rglob("*.py")):
        if path.resolve() in _SKIP:
            continue
        rel = path.relative_to(_TESTS_DIR).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for key, lines in _scan_source(rel, text, migrations).items():
            found.setdefault(key, set()).update(lines)
    return found


def test_a_no_role_change_outside_lock():
    actual = _actual()
    missing = sorted(set(actual) - set(_REVIEWED))
    assert not missing, (
        "役割を作る・変える文か役割の移行を、札の外で流している。`with role_catalog_lock():` で囲む。"
        f"該当 {len(missing)} 件:\n"
        + "\n".join(f"{key} 行 {','.join(map(str, sorted(actual[key])))}" for key in missing)
    )
    stale = sorted(set(_REVIEWED) - set(actual))
    assert not stale, "_REVIEWED にあるが見つからない名前（表から消すか、名前を直す）: " + "; ".join(stale)


def test_b_collected_migrations_include_ai_reader():
    assert "20261017_130000_create_ai_reader_role.sql" in _role_migrations()


_FAKE_MIGRATIONS = {"00000000_fake_role.sql"}

_FAKE_UNLOCKED = '''
def make(cur):
    cur.execute("CREATE ROLE fake_role NOLOGIN")
'''

_FAKE_LOCKED = '''
def make(cur):
    with role_catalog_lock():
        cur.execute("CREATE ROLE fake_role NOLOGIN")
'''

_FAKE_OUTSIDE = '''
def make(cur):
    with role_catalog_lock():
        cur.execute("SELECT 1")
    cur.execute("ALTER ROLE fake_role CREATEDB")
'''

_FAKE_VARIABLE = '''
_ROLE_FILE = "00000000_fake_role.sql"
_FILES = (_ROLE_FILE,)


def make(cur):
    for name in _FILES:
        cur.execute(_read(name))
'''


def test_c_sample_without_lock_is_found():
    assert set(_scan_source("fake.py", _FAKE_UNLOCKED, _FAKE_MIGRATIONS)) == {"fake.py::make"}


def test_d_sample_inside_lock_is_accepted():
    assert _scan_source("fake.py", _FAKE_LOCKED, _FAKE_MIGRATIONS) == {}


def test_e_sample_with_lock_word_but_line_outside_is_found():
    assert _scan_source("fake.py", _FAKE_OUTSIDE, _FAKE_MIGRATIONS) == {"fake.py::make": {5}}


def test_f_sample_migration_name_through_variable_is_found():
    assert _scan_source("fake.py", _FAKE_VARIABLE, _FAKE_MIGRATIONS) == {"fake.py::make": {7}}
