# 報告 便8: 役割を書き換える試験を、共通の札で1つずつにする

カード: `docs/handoff/ci-test-shared-collisions/card-bin8.md`。実施: クラウドの実装役。

## 1. 流した命令と結果

`python`・`ruff` は、Python 3.12 の仮想環境（作業場所の外）のもの。場所は、断りが無ければ `backend`。

| 命令 | exit | passed / failed / skipped |
|---|---|---|
| `./scripts/dev/executor-preflight.sh`（作業場所の直下） | 1 | 落ちたのは GitHub API と gh の2項目だけ（クラウドでは続けてよい項目） |
| `pip install -r requirements.txt -r requirements-dev.txt` | 0 | — |
| 直す前: `python -m pytest -n0 --no-cov tests/test_role_catalog_lock_guard.py` | 1 | 5 / 1 / 0 |
| 直した後: 同じ命令 | 0 | 6 / 0 / 0 |
| `python -m pytest -n0 --no-cov tests/test_shared_db_cleanup_lock_guard.py tests/test_tenant_loop_migration_guard.py` | 0 | 6 / 0 / 0 |
| 12ファイル 1回目: `python -m pytest -n 4 --dist=loadfile --no-cov <12ファイル>` | 0 | 431 / 0 / 0 |
| 同じ 2回目 | 0 | 431 / 0 / 0 |
| 同じ 3回目 | 0 | 431 / 0 / 0 |
| `ruff check`（直した・足した14ファイル） | 0 | All checks passed |
| `git diff -w origin/main -- backend/tests` | 0 | 消えた行は0件（assert の行も0件） |

- pytest には `-p no:cacheprovider -q` を足した（作業場所に控えを残さないため）。12ファイルには `--tb=short -rs` も足した。
- DB は使い捨ての PostgreSQL 16（`--encoding=UTF8 --locale=C.UTF-8`、localhost:5432）。試験用ロールと権限、環境変数は `.github/workflows/test.yml` に合わせた。接続の認証は trust（CI はパスワード認証）。Redis は立てていない。
- 見張りに止められた命令は無い。未実施の基準は無い。

## 2. 直す前の見張りの一覧（35件・`ファイル::関数名` と行）

```
ops/test_ai_cloud_views.py::_prepare_roles 行 123,126,127
ops/test_ai_cloud_views.py::test_meta_grants_with_ai_reader 行 252
ops/test_ai_cloud_views.py::test_role_migration_is_idempotent 行 481
ops/test_ai_cloud_views.py::test_t10_ai_job_assignment_columns_are_classified_on_bootstrapped_db 行 718,719
ops/test_ai_cloud_views.py::test_t10_calendar_categories_are_classified_on_bootstrapped_db 行 1096,1097
ops/test_ai_cloud_views.py::test_t10_calendar_color_key_is_classified_on_bootstrapped_db 行 1054,1055
ops/test_ai_cloud_views.py::test_t10_calendar_owner_settings_is_classified_on_bootstrapped_db 行 1141,1142
ops/test_ai_cloud_views.py::test_t10_classification_covers_real_shaped_tables 行 539,540
ops/test_ai_cloud_views.py::test_t10_duty_and_invoice_columns_are_classified_on_bootstrapped_db 行 1012,1013
ops/test_ai_cloud_views.py::test_t10_issuer_columns_are_classified_on_bootstrapped_db 行 875,876
ops/test_ai_cloud_views.py::test_t10_new_device_approval_columns_are_classified_on_bootstrapped_db 行 603,604
ops/test_ai_cloud_views.py::test_t10_ops_incidents_alertname_severity_are_allowed 行 1200,1201
ops/test_ai_cloud_views.py::test_t10_secretary_rules_columns_are_classified_on_bootstrapped_db 行 939,940
ops/test_ai_cloud_views.py::test_t10_viewer_contract_columns_are_classified_on_bootstrapped_db 行 799,800
ops/test_ai_cloud_views.py::test_t10_web_push_columns_are_classified_on_bootstrapped_db 行 655,656
ops/test_ai_cloud_views.py::test_t10b_role_with_other_attributes_stops_migration 行 464,467,472,474
ops/test_ai_dev001_writer_db.py::pg 行 74
ops/test_ai_dev001_writer_db.py::test_migration_is_idempotent 行 361
ops/test_ai_dev001_writer_db.py::test_migration_skips_when_tenant_001_is_absent 行 375
ops/test_ai_dev001_writer_db.py::test_migration_stops_when_role_has_unexpected_attributes 行 385,388,391
ops/test_ai_job_assignments_db.py::db 行 109,110
ops/test_ai_job_assignments_db.py::test_o_app_role_cannot_delete 行 601
ops/test_ai_ro_views.py::pg 行 90
ops/test_ai_ro_views.py::test_ai_reader_role_migration_is_idempotent 行 179,180
ops/test_ops_case_db.py::_prepare 行 120,123,126,127,128
ops/test_ops_case_db.py::pg 行 167
ops/test_ops_case_db.py::test_migration_is_idempotent 行 622,623
ops/test_ops_case_db.py::test_migration_stops_when_same_name_role_has_other_attributes 行 612,615,618
ops/test_ops_case_report_kind_migration.py::pg 行 73,76,77,78,93
test_ai_credentials_pg.py::env 行 110,119
test_ai_credentials_tables_pg.py::env 行 98,107
test_openai_choices_migration_pg.py::_database 行 84
test_ops_case_router.py::env 行 139,142,143,144,159
test_ops_guard_router.py::_apply_through_case_migrations 行 130,133,134,135,150
test_translation_tenant_assignment_pg.py::env 行 113
```

カード §2-2・§2-3 の表に無い場所は無かった。

## 3. 直したファイル

- 新規: `backend/tests/role_catalog_lock.py`、`backend/tests/test_role_catalog_lock_guard.py`
- `backend/tests/`: `test_ai_credentials_pg.py`、`test_ai_credentials_tables_pg.py`、`test_openai_choices_migration_pg.py`、`test_translation_tenant_assignment_pg.py`、`test_ops_case_router.py`、`test_ops_guard_router.py`
- `backend/tests/ops/`: `test_ai_cloud_views.py`、`test_ai_dev001_writer_db.py`、`test_ai_job_assignments_db.py`、`test_ai_ro_views.py`、`test_ops_case_db.py`、`test_ops_case_report_kind_migration.py`
- 報告: この文書

## 4. commit

- `db9f1fb54` 部品と見張り
- `1b7b22110` 12ファイル
- この報告の commit
