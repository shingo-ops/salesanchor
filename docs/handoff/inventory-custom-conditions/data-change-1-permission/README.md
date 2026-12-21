# data-change 1: 在庫表共有設定の権限キーを1回だけ追加

この文書は、`public.permissions` に `inventory.settings.manage` の1行だけを追加する本番手順です。migrationには書きません（ADR-1007）。

## 実行前の必須条件

1. 共有設定の構造migrationと新APIを含むPRがmainにGO付きでマージされ、deployが成功している。
2. `00_precheck_read.sql` の `KEY_ROWS` が0である。不一致なら停止する。
3. POがdry-run用とapply用にそれぞれ書込みを許可し、実行するSQLのsha256を記録する。

## 順番

1. reader鍵で `00_precheck_read.sql` を実行する。
2. 書込み権限で `01_dryrun.sql` を実行し、`DRYRUN_OK` を確認する。ROLLBACK後にprecheckを再実行し、0行のままであることを確認する。
3. 別の書込み許可で `01_apply.sql` を実行し、`APPLY_OK` を確認する。
4. reader鍵で `02_verify_read.sql` を実行し、`KEY_ROWS=1` と正確な5属性を確認する。
5. 管理者で在庫表の設定を1回保存し、`PUT /api/v1/inventory/shared-settings` が 403 でなく 200 を返すことを確かめる。

SQLはDB全体の件数・IDを決め打ちしない。開始時の件数との差が1だけであることを同一transactionでguardする。

## 戻し方

`09_rollback_dryrun.sql` が成功した後、POの別承認で `09_rollback_apply.sql` を実行する。権限キーを消すと、管理者の共有設定更新は403になる。ロールに紐付けた行は外部キーのCASCADEで消えるため、先に影響を確認する。

## 実行記録

| 段 | 日時・実行者・SQL sha256・出力 |
|---|---|
| precheck | 未実行 |
| dry-run | 未実行 |
| apply | 未実行 |
| verify | 未実行 |
