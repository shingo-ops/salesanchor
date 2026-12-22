# カード 便1d — 移行の番号の時刻を変える（名前だけ）

- 枝: `release/own-inventory-menu`（便1と同じ枝に commit を足す）
- 理由: main に `20261223_110000_enable_secretary_chat_tenant1.sql`（#5964）が先に入り、時刻の刻印が重なった。`.github/workflows/migration-guard.yml:291` の検査は重なりを赤にする
- 本番ではまだ1回も流れていないので、名前を変えても動きは変わらない

## 1. 名前を変えるファイル（`git mv`）

| 今 | 後 |
|---|---|
| `migrations/20261223_110000_add_own_inventory_unique.sql` | `migrations/20261223_143700_add_own_inventory_unique.sql` |
| `migrations/20261223_110001_add_own_inventory_unique_down.sql` | `migrations/20261223_143701_add_own_inventory_unique_down.sql` |

## 2. 中の名前を合わせる場所（これ以外は触らない）

`20261223_110000_add_own_inventory_unique` → `20261223_143700_add_own_inventory_unique`、`20261223_110001_add_own_inventory_unique_down` → `20261223_143701_add_own_inventory_unique_down`

1. `migrations/20261223_143701_add_own_inventory_unique_down.sql:2`
2. `scripts/run_all_migrations.sh:1519`・`:1520`
3. `backend/app/services/tenant.py:1230`（コメント）
4. `backend/tests/test_own_inventory_pg.py:45`
5. `backend/tests/test_tenant_loop_migration_guard.py:352`

`20261223_110000_enable_secretary_chat_tenant1.sql` とその行・試験は別の作業のもの。触らない。

## 3. 確かめること

- `git grep -n -E '2026122[3]_11000[01]_add_own_inventory' -- migrations scripts backend` が 0 件
- `git ls-files migrations` の中で、刻印 `20261223_143700`・`20261223_143701` が1件ずつ
- SQL の中身が、上の名前の1行のほかは変わっていない（`git diff -M` で確かめる）
- `bash -n scripts/run_all_migrations.sh`、`bash scripts/check-migration-duplicate-registration.sh`
- `python -m pytest backend/tests/test_tenant_loop_migration_guard.py backend/tests/test_own_inventory_pg.py -q`（DB が無く飛ばされた数は、そのまま報告する）
