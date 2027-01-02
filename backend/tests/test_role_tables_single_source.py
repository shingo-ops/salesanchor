"""ロールの正本は public の6表だけ（ADR-1104）。古い会社の区画の3表を読み書きする SQL が無いことを見る（DB 不要）。

backend/app の文字列を ast で読み、FROM・JOIN・INTO・UPDATE の後に次が来たら落とす。
- public. の付かない roles・role_permissions・user_roles
- 会社の区画の名前（波かっこの埋め込みや tenant_NNN）を前に付けた3表
あわせて tenant_table_ref で3表を引く書き方と、無くした標準の定数・写す処理の名前が無いことも見る。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"

_TABLES = r"(?:roles|role_permissions|user_roles)"
# 会社の区画の名前（{schema}・{schema_name}・tenant_004 など）。public. は含まない
_TENANT_PREFIX = r"(?:\{[^{}]*\}|tenant_\d+)\."
_SQL = re.compile(rf"\b(?:FROM|JOIN|INTO|UPDATE)\s+(?:{_TENANT_PREFIX})?{_TABLES}\b", re.I)
_TABLE_REF = re.compile(rf"tenant_table_ref\([^()]*,\s*[\"']{_TABLES}[\"']\s*\)")

# 表を作る文と守りの文だけは除く（便4まで会社の区画の表は残すため。値は読み書きしない）
_ALLOWED = {("services/tenant.py", name) for name in ("_TENANT_TABLES_SQL", "_RLS_ENABLE_SQL", "_RLS_POLICY_SQL")}


def _string_of(node: ast.AST) -> str | None:
    """文字列（f文字列は埋め込みを {…} にしたもの）。文字列でなければ None。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts = []
        for value in node.values:
            if isinstance(value, ast.Constant):
                parts.append(str(value.value))
            else:
                parts.append("{" + ast.unparse(value.value) + "}")
        return "".join(parts)
    return None


def find_old_table_sql(source: str, rel: str) -> list[str]:
    """source の中の、古い3表を読み書きする SQL（`ファイル:行: 一致した部分`）。"""
    tree = ast.parse(source)
    allowed_nodes: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and (rel, t.id) in _ALLOWED for t in node.targets
        ):
            allowed_nodes.update(id(child) for child in ast.walk(node))

    found: list[str] = []
    seen: set[int] = set()
    for node in ast.walk(tree):
        if id(node) in allowed_nodes or id(node) in seen:
            continue
        value = _string_of(node)
        if value is None:
            continue
        if isinstance(node, ast.JoinedStr):
            seen.update(id(child) for child in ast.walk(node))
        found.extend(f"{rel}:{node.lineno}: {m.group(0)}" for m in _SQL.finditer(value))
    found.extend(f"{rel}: {m.group(0)}" for m in _TABLE_REF.finditer(source))
    return found


def _app_sources():
    for path in sorted(APP_DIR.rglob("*.py")):
        yield path.relative_to(APP_DIR).as_posix(), path.read_text(encoding="utf-8")


def test_app_sql_reads_only_public_role_tables():
    found = [hit for rel, source in _app_sources() for hit in find_old_table_sql(source, rel)]
    assert not found, "古い会社の区画のロール3表を読み書きしている: " + " / ".join(found)


def test_checker_catches_bad_examples():
    bad = [
        'q = "SELECT id FROM roles WHERE 1 = 1"',
        'q = "SELECT 1 FROM user_roles ur JOIN public.roles r ON r.id = ur.role_id"',
        'q = "INSERT INTO user_roles (user_id) VALUES (1)"',
        'q = "UPDATE roles SET name = 1"',
        'q = f"SELECT 1 FROM {schema}.role_permissions"',
        'q = "SELECT 1 FROM tenant_004.user_roles"',
        't = tenant_table_ref(db, tenant_id, "roles")',
    ]
    for source in bad:
        assert find_old_table_sql(source, "x.py"), source
    for source in ('q = "SELECT id FROM public.roles"', 'q = "INSERT INTO public.user_roles (user_id) VALUES (1)"'):
        assert find_old_table_sql(source, "x.py") == [], source


def test_standard_constants_and_copy_are_gone():
    found = [
        f"{rel}: {word}"
        for rel, source in _app_sources()
        for word in ("DEFAULT_ROLES", "seed_system_roles")
        if word in source
    ]
    assert not found, " / ".join(found)
