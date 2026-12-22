# 実装カード 便1c: 試験2件の赤の直し（試験だけ）

- 対象: PR #5961 / 枝 `release/own-inventory-menu`
- 担当: 実装役（Sonnet）。PO の実装承認は済み（2026-12-23）
- 目的: `pytest-run-internal` の赤2件を0件にする。製品コードと移行は変えない

## 1. 原因

1. `tests/test_inventory_search_logic.py::TestEndpointSmoke::test_empty_query_returns_zero` が 403。
   - 事実: `backend/app/routers/inventory_search.py:34` は `load_user_permissions` を名前で取り込む。取り込んだ時点の中身をつかみ続ける。
   - 事実: `backend/tests/conftest.py` の `bypass_permissions` は `app.auth.dependencies.load_user_permissions` だけを差し替える。
   - 事実: ファイルの先頭で `app.main` を読み込む試験は `backend/tests/test_own_inventory_pg.py:28` だけ。ほかは試験の中で読み込む。
   - 見立て（手順1と4で確かめる）: 試験を集める時点で `app.main` が読み込まれ、差し替え前の本物をつかむ。
2. 事実: `tests/test_tenant_loop_migration_guard.py` の分類表 `_REVIEWED` に `test_own_inventory_pg.py` の行が無い。

## 2. 触るファイル（2本だけ）

- `backend/tests/test_own_inventory_pg.py`
- `backend/tests/test_tenant_loop_migration_guard.py`

## 3. 手順

1. 直す前に、1つの pytest で `tests/test_own_inventory_pg.py tests/test_inventory_search_logic.py tests/test_tenant_loop_migration_guard.py` を流し、上の2件が落ちることを見る。落ちなければ直さずに `BLOCKED:`。
2. `test_own_inventory_pg.py` の先頭の `from app.main import app` を消し、`app` を使う関数の中（最初の行）で読み込む。理由を1行のコメントで残す（先頭で読むと、名前で取り込む側が差し替え前の権限確認をつかむ）。
3. `_REVIEWED` に足す: `"test_own_inventory_pg.py": ("own_database", "", frozenset({"20260925_010000_conditions_add_match_type.sql", "20261223_110000_add_own_inventory_unique.sql"}))`。この試験は `CREATE DATABASE` で使い捨ての DB を作り、その中だけに流す。
4. 手順1と同じ命令を流す。次に3本を逆の順で書いて流す。どちらも失敗0件、`test_own_inventory_pg.py` の18件が skipped にならないこと。
5. commit（`test: load app lazily in own inventory tests and classify migrations`）、`bash scripts/dev/check-before-submit.sh`、push。

## 4. 受入条件

| 基準 | 検証方法 |
|---|---|
| 直す前は2件が落ち、直した後は0件 | 手順1と4の結果 |
| 18件が本物の PostgreSQL で動く | 手順4の passed と skipped の数 |
| 変更は試験2本だけ | `git diff --stat` |

## 5. 触らない範囲

`conftest.py`・`inventory_search.py`・移行・画面・他の試験。
