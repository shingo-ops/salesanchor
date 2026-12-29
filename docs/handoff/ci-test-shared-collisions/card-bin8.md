# カード 便8: 役割を書き換える試験を、共通の札で1つずつにする

設計: `docs/handoff/ci-test-shared-collisions/design.md` §18。調べ: 同じ場所の `recon.md` §9。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。

受領確認: 読んだ後、返事の1行目に「カード 便8 を受領」と書く。

見張りに止められた時と、カードに無い判断が要る時は停止し、原文を付けて報告する。

## 1. 直してよいファイル

| ファイル | 節 |
|---|---|
| `backend/tests/role_catalog_lock.py`（新規） | 2-1 |
| `backend/tests/` の `test_ai_credentials_pg.py`・`test_ai_credentials_tables_pg.py`・`test_openai_choices_migration_pg.py`・`test_translation_tenant_assignment_pg.py`・`test_ops_case_router.py`・`test_ops_guard_router.py` | 2-2 |
| `backend/tests/ops/` の `test_ai_cloud_views.py`・`test_ai_dev001_writer_db.py`・`test_ai_job_assignments_db.py`・`test_ai_ro_views.py`・`test_ops_case_db.py`・`test_ops_case_report_kind_migration.py` | 2-2・2-3 |
| `backend/tests/test_role_catalog_lock_guard.py`（新規） | 2-4 |
| `docs/handoff/ci-test-shared-collisions/report-bin8.md`（新規） | 5 |

ほかのファイルは直さない。移行・製品コード・CI の設定・conftest.py に触らない。今ある assert と期待値を変えない。

## 2. 変更前と変更後

### 2-1. 部品 `role_catalog_lock`

次の形で作る。説明文は、設計 §18-2 の決めごとを短く書く。

```python
from __future__ import annotations

import os
from contextlib import contextmanager

_LOCK_KEY = 1024001  # 役割の表の札。ほかの札（1012002・20260623・2147483647）と重ねない


@contextmanager
def role_catalog_lock():
    import psycopg2

    url = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")
    if not url:
        raise RuntimeError("role_catalog_lock には RLS_ADMIN_DATABASE_URL か TEST_PG_URL が要る")
    conn = psycopg2.connect(url.replace("postgresql+asyncpg://", "postgresql://", 1))
    try:
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute("SELECT pg_advisory_lock(%s)", (_LOCK_KEY,))
        try:
            yield
        finally:
            cur.execute("SELECT pg_advisory_unlock(%s)", (_LOCK_KEY,))
    finally:
        conn.close()
```

### 2-2. 札で囲む場所

取り込みは `from tests.role_catalog_lock import role_catalog_lock`。行番号は main の 0c5cf07be のもの。

| ファイル | 関数と行 | 囲む中身 |
|---|---|---|
| `test_ai_credentials_pg.py` | `env` 109-111 | 役割を作る1文 |
| 同じ | `env` 119-120 | `_BEFORE_BOOTSTRAP` の for 全部 |
| `test_ai_credentials_tables_pg.py` | `env` 97-99 | 役割を作る1文 |
| 同じ | `env` 107-108 | `_BEFORE_BOOTSTRAP` の for 全部 |
| `test_openai_choices_migration_pg.py` | `_database` 84-85 | `_BEFORE_BOOTSTRAP` の for 全部 |
| `test_translation_tenant_assignment_pg.py` | `env` 113-114 | `_BEFORE_BOOTSTRAP` の for 全部 |
| `test_ops_case_router.py` | `env` 137-144 | 役割の有無の確かめから、役割の移行2本まで |
| 同じ | `env` 159 | `20261031_210000_create_ops_case.sql` の1行 |
| `test_ops_guard_router.py` | `_apply_through_case_migrations` 128-135 | 役割の有無の確かめから、役割の移行2本まで |
| 同じ | 同じ関数 150 | `20261031_210000_create_ops_case.sql` の1行 |
| `ops/test_ai_cloud_views.py` | `_prepare_roles` 122-127 | `_AI_READER_SQL` から `_ROLE_SQL` まで |
| 同じ | `test_meta_grants_with_ai_reader` 252 | `_AI_READER_SQL` の1行 |
| 同じ | `test_role_migration_is_idempotent` 481 | `_ROLE_SQL` の1行 |
| 同じ | `test_t10_` で始まる12の試験（539・603・655・718・799・875・939・1012・1054・1096・1141・1200 とその次の行） | `_AI_READER_SQL` と `_ROLE_SQL` の2行 |
| `ops/test_ai_dev001_writer_db.py` | `pg` 74、`test_migration_is_idempotent` 361、`test_migration_skips_when_tenant_001_is_absent` 375 | それぞれ `_MIGRATION` の1行 |
| `ops/test_ai_job_assignments_db.py` | `db` 109-110 | `_AI_READER_SQL` と `_ROLE_SQL` の2行 |
| 同じ | `test_o_app_role_cannot_delete` 599-601 | 役割の有無の確かめと、作る文 |
| `ops/test_ai_ro_views.py` | `pg` 90-91 | for 全部 |
| 同じ | `test_ai_reader_role_migration_is_idempotent` 179-180 | 2行 |
| `ops/test_ops_case_db.py` | `_prepare` 118-128 | 役割の有無の確かめから `_ROLE_SQL` まで（`_INCIDENTS_SQL` は外） |
| 同じ | `pg` 167 | `_CASE_SQL` の1行だけ。所要の測りは今の行のまま |
| 同じ | `test_migration_is_idempotent` 622-623 | `_CASE_SQL` の2行 |
| `ops/test_ops_case_report_kind_migration.py` | `pg` 71-78 | 役割の有無の確かめから、役割の移行2本まで |
| 同じ | `pg` 93 | `_CASE_SQL` の1行 |

- `CREATE DATABASE` と `bootstrap_tenant_schema` は札の外に置く。
- 札の中で別の `role_catalog_lock` を取らない。呼び出す関数が札を取らないことを確かめる。

### 2-3. 属性を変えて戻す3つの試験

変える文の前から、finally で戻し終わるまでを、1つの札で囲む。

| ファイル | 関数と行 |
|---|---|
| `ops/test_ai_cloud_views.py` | `test_t10b_role_with_other_attributes_stops_migration` 464-475（戻した後の流し直しと最後の assert まで） |
| `ops/test_ops_case_db.py` | `test_migration_stops_when_same_name_role_has_other_attributes` 612-618 |
| `ops/test_ai_dev001_writer_db.py` | `test_migration_stops_when_role_has_unexpected_attributes` 385-391 |

### 2-4. 見張りの試験 `test_role_catalog_lock_guard.py`

DB を使わない。手本は `backend/tests/test_shared_db_cleanup_lock_guard.py`。

1. `migrations/` の直下の `.sql` を読む。`--` の説明を除いた後に `CREATE ROLE`・`ALTER ROLE`・`CREATE USER`・`ALTER USER` がある物を、役割の移行として集める。
2. `backend/tests/` の `.py` を全部 `ast` で読む。自分自身と `role_catalog_lock.py` は除く。
3. ファイルの一番上の代入で、値の中に役割の移行の名前がある変数を集める。集めた変数を値に使う変数も集める。
4. 関数ごとに、自分の本文で次の物を探す。入れ子の関数は別に数え、説明文は除く。
   - 役割を作る・変える語、または役割の移行の名前を含む文字列
   - 3 で集めた変数を使う所
5. 見つけた所が `with role_catalog_lock(...)` の中に無ければ、`ファイル::関数名` と行を出して落とす。`async with` は札と数えない。`with` は同じ関数の中だけを見る。
6. 囲めない物は `_REVIEWED` に `"ファイル::関数名": "理由"` で書く。初めに書くのは次の3つだけ。理由は「役割の名前が毎回違う」。
   - `test_tenant_duty_rules_pg.py::_check_rules`
   - `test_tenant_isolation_daily_check.py::test_b2_bypass_role`
   - `test_tenant_isolation_daily_check.py::test_b3_plain_role`
7. `_REVIEWED` にあるのに見つからない名前も落とす。

見張りの中の試験は次の6つ。

| 試験 | 期待 |
|---|---|
| a | 今の試験の全部で、札の外が0件 |
| b | 集めた移行に `20261017_130000_create_ai_reader_role.sql` がある |
| c | 見本の文字列で、札なしの関数を見つける |
| d | 見本の文字列で、`with role_catalog_lock():` の中なら見つけない |
| e | 見本で、札の語は関数にあるが対象の行が札の外なら見つける |
| f | 見本で、変数を通した移行の名前も見つける |

## 3. 順番

1. 2-4 の見張りを先に書き、直す前の試験で a が落ちることを1回確かめる。落ちた時の一覧を報告に写す。
2. 2-1、2-2、2-3 を直す。
3. 1 の一覧に、2-2 と 2-3 の表に無い場所があれば停止して報告する。

## 4. 受入条件

| 基準 | 検証方法 |
|---|---|
| 見張りの試験が failed 0 | `backend` で `python -m pytest -n0 --no-cov tests/test_role_catalog_lock_guard.py` |
| 今ある見張りが failed 0 | `backend` で `python -m pytest -n0 --no-cov tests/test_shared_db_cleanup_lock_guard.py tests/test_tenant_loop_migration_guard.py` |
| 直した12ファイルが failed 0・error 0 | 使い捨ての PostgreSQL 16 で、12ファイルを `python -m pytest -n 4 --dist=loadfile --no-cov` で3回続けて流す |
| 書き方の点検が exit 0 | `backend` で `ruff check` に、直したファイルを渡す |
| assert の行が変わっていない | `git diff -w origin/main -- backend/tests` で、消えた assert の行が0件 |

使い捨ての PostgreSQL が見張りに止められた時は、その行だけ「未実施」と書き、止めた文面を写す。ほかの基準は続ける。

## 5. 終わり方

`report-bin8.md` に、流した命令、exit code、passed・failed・skipped の数、直す前の見張りの一覧、直したファイルの一覧を書く。

commit して origin の同じ枝 `release/ci-test-role-catalog-lock` へ push する。PR は作らない。最後の行は DONE、BLOCKED: 理由、NEEDS_DECISION: 内容 のどれか。

END OF CARD
