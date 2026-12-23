# data-change 2: 在庫表の個人設定を1回だけ削除

この文書は、廃止した個人設定 `public.user_inventory_filters` の全行を1回だけ削除する本番手順です。migrationには書きません（ADR-1007）。

## 実行前の必須条件

1. 新版がmainにGO付きでマージされ、deploy成功済みである。
2. 本番の新版に `GET/PATCH /api/v1/me/inventory-filters` のrouter登録がなく、フロントエンドが同APIを呼ばないことを、mainのcommitと本番配布版で確認する。旧配線が残る場合は停止する。
3. 実行直前のDBバックアップが成功し、バックアップ識別子・時刻・サイズをこのREADMEの記録欄へ書く。バックアップの中身や設定値を文書へ転記しない。
4. `00_precheck_read.sql` の行数を記録する。値を事前に想定しない。
5. POがdry-run用とapply用にそれぞれ書込みを許可し、実行するSQLのsha256を記録する。

## 順番

1. reader鍵で `00_precheck_read.sql` を実行する。
2. 書込み権限で `01_dryrun.sql` を実行し、`DRYRUN_OK` を確認する。transaction内で開始件数と削除件数が一致し、削除後0行であることを確認してROLLBACKする。
3. reader鍵でprecheckを再実行し、dry-runで行が残っていることを確認する。
4. 別の書込み許可で `01_apply.sql` を実行し、`APPLY_OK` を確認する。
5. reader鍵で `02_verify_read.sql` を実行し、`ROWS=0` を確認する。

`LOCK TABLE` は本実行中に同表への並行書込みを防ぐ。全件数はSQL開始時に読むため、事前の件数を決め打ちしない。

## 戻し方

[09_rollback.md](./09_rollback.md) のとおり、適用前バックアップからのPO承認済み復旧だけが戻し方である。個人設定の行を新たに作るrollback SQLは用意しない。

## 実行記録

| 項目 | 内容 |
|---|---|
| deploy commit / deploy run | `967f3eca24313096d5ebf325ff00720e4829750a`（PR 5936 合流 2026-12-22 06:14 JST）/ deploy run 50900650348 success |
| 旧配線不在の確認 | 2026-12-22・本番 `GET /api/v1/me/inventory-filters` は 404、`/api/v1/inventory/shared-settings` は 401（未ログイン）・本番配布版 `main-CUV2mGtR.js` に `inventory-filters` 0件・`shared-settings` 1件・main のフロントは試験の「呼ばない」確認2か所だけ |
| backup identifier / 時刻 / サイズ | `salesanchor_db_20261223_033038.sql.gz` / 2026-12-23 03:34:33 JST / 1.1G（`scripts/backup.sh`・prod1） |
| precheck | 2026-12-22 22:18:04 JST（dry-run 前後）と 2026-12-23 03:34 JST（apply 直前）・reader 鍵・`00_precheck_read.sql` sha256 `bc2ed44aa6e31364d8c1e3fdfdf787c8ff4ccfaa8a224cbc45c9e4e8ec83777e`・`ROWS=3`・`ENABLED_ROWS=1` |
| dry-run | 2026-12-22 22:18 JST・PO「1」・`01_dryrun.sql` sha256 `44012d38b4e48b4cc37c941bdc39cf8dc810f250c80d5bc7c125d21b43c46804`・`DRYRUN_OK`・直後の precheck `ROWS=3` |
| apply | 2026-12-23 03:34:33〜03:34:39 JST・PO「1」（dry-run とは別承認）・`01_apply.sql` sha256 `770690f185af424143f19135517269cebbee3862f1a906d1d0b4048ae5763b41`・`APPLY_OK` |
| verify | 2026-12-23 03:34:39 JST・reader 鍵・`02_verify_read.sql` sha256 `b41c122f8f1b56383d8c452b9ff7b3727bde99705a443194d2aa7efff6c738fb`・`ROWS=0` |
