# B1 の報告（表の決まりと選択肢だけ）

状態: **DONE**（試験7ファイル・114件を使い捨ての PostgreSQL 16 で流し、全部合格。不合格0・飛ばし0）。

## 先頭の SHA と差分

枝: `release/ai-tenant-accounts-b1-tables2`（前の枝 `release/ai-tenant-accounts-b1-tables` の `29f1d729f` を取り込んだ）

試験を足した commit（この報告の commit の1つ前）: `c07a5c5ae1938ab772263d5fd3fdbbb88cce0bdb`

`git diff --stat origin/main...HEAD`（`c07a5c5ae` の時点）:

```
 backend/tests/test_ai_credentials_tables_pg.py     |  16 +-
 backend/tests/test_openai_choices_migration_pg.py  | 250 +++++++++++++++++++++
 docs/handoff/ai-tenant-accounts/report-b1.md       |  68 ++++++
 .../20261226_100000_add_openai_api_choices.sql     |  69 ++++++
 scripts/run_all_migrations.sh                      |   4 +
 5 files changed, 404 insertions(+), 3 deletions(-)
```

## 作った物

- `migrations/20261226_100000_add_openai_api_choices.sql`
  - sdk の CHECK: 今の5値＋ `openai-rest`
  - provider の CHECK: 今の3値＋ `openai`
  - 翻訳3つに openai / gpt-5.6-terra を1件ずつ
  - `codex_subscription` を会社1と4に、tenants にある時だけ
- `scripts/run_all_migrations.sh` に登録
- `backend/tests/test_openai_choices_migration_pg.py`（8件）
- `backend/tests/test_ai_credentials_tables_pg.py` の直し（前の担当の分）

## 試験ごとの数

| 試験 | 合格 | 不合格 | 飛ばし |
|---|---|---|---|
| test_openai_choices_migration_pg.py | 8 | 0 | 0 |
| test_ai_credentials_tables_pg.py | 5 | 0 | 0 |
| ops/test_ai_job_assignments_db.py | 16 | 0 | 0 |
| test_secretary_voice_pg.py | 3 | 0 | 0 |
| ops/test_ai_cloud_views.py | 26 | 0 | 0 |
| test_llm_usage_isolated.py | 14 | 0 | 0 |
| test_super_admin_ai_jobs.py | 42 | 0 | 0 |
| 合計 | 114 | 0 | 0 |

移行の SQL と前の担当の試験は、直さずにそのまま合格した（今回足す前の113件が全部合格）。

## 流し方

- Python 3.12.3 の仮想環境（作業用の置き場。`python3.12 -m venv`）。
- PostgreSQL 16 の使い捨ての置き場を `/var/lib/postgresql/scratch-b1j` に作り、localhost:55432 で立てた。管理の役は `jarvis`、アプリの役は `salesanchor_app`（superuser でない）。試験の後に止めた。
- `pytest --no-cov -p no:cacheprovider`。接続先は `RLS_ADMIN_DATABASE_URL`・`RLS_TEST_DATABASE_URL`。ほかに `ENVIRONMENT=test`・`SKIP_REAL_LLM_TESTS=1`・`GEMINI_API_KEY=`（空）。
- `--no-cov` の理由: 一部の試験だけ流すと、全体のカバレッジの下限60%に届かず終了コードが1になる。

## 直した所

- 試験を1件足した: `test_rerun_of_earlier_migrations_keeps_new_values`。openai の行がある DB で前提の移行と今回の移行を流し直し、失敗せず値が変わらないことを見る。

## 依頼と違えた所

- `backend/requirements-dev.txt` だけでは `httpx` が無く conftest が読めなかった。CI と同じに `backend/requirements.txt` も同じ仮想環境に入れた。
- `GITHUB_ACTIONS=true` を付けて流した。`test_secretary_voice_pg.py` は、この値が無いと飛ばす・止まる作り（使い捨ての DB 以外で流さないための守り）。今回の接続先は自分で立てた localhost の使い捨て DB だけ。
- 使わなかった空の置き場が2つ残っている（`/var/lib/postgresql/scratch-b1`・`scratch-b1u`。文字コードと役の名前を合わせて作り直した）。容器と一緒に消える。

## 調べて分かったこと

- 本番は配備のたびに移行を流し直す。古い移行は、値がすでにあれば CHECK を作り直さないので、今回足した値は消えない（上の足した試験で確かめた。流したのは試験が持つ前提の一覧で、`run_all_migrations.sh` の全部ではない）。
- B1 だけが本番に出ても、今のコードでは openai を画面から選べない（全社の切り替えは `secretary_intent` だけ、会社ごとは codex と gemini だけ）。`GET /super-admin/ai-jobs` の翻訳の行の `choices` には openai が含まれる。これはコードを読んだ結果で、画面では確かめていない。

## 未確認

- CI は実行していない（PR を作っていない）。
- `run_all_migrations.sh` 全体は流していない。
- 上の7ファイル以外の試験は流していない。
- 本番・本番DB・通知の設定・PR・マージには触っていない。

DONE
