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
| deploy commit / deploy run | 未実行 |
| 旧配線不在の確認 | 未実行 |
| backup identifier / 時刻 / サイズ | 未実行 |
| precheck | 未実行 |
| dry-run | 未実行 |
| apply | 未実行 |
| verify | 未実行 |
