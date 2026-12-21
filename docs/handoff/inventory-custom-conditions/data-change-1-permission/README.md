# data-change 1: 在庫表共有設定の権限キーを1回だけ追加

この文書は、`public.permissions` に `inventory.settings.manage` の1行だけを追加する本番手順です。migrationには書きません（ADR-1007）。

## 実行前の必須条件

1. 共有設定の構造migrationと新APIを含むPRがmainにGO付きでマージされ、deployが成功している。
2. `00_precheck_read.sql` の `KEY_ROWS` が0である。不一致なら停止する。
3. 実行直前のDBバックアップが成功し、バックアップ識別子・時刻・サイズをこのREADMEの記録欄へ書く。中身や設定値は転記しない。
4. POがdry-run用とapply用にそれぞれ書込みを許可し、実行するSQLのsha256を記録する。

## 順番

1. reader鍵で `00_precheck_read.sql` を実行する。
2. 書込み権限で `01_dryrun.sql` を実行し、`DRYRUN_OK` を確認する。ROLLBACK後にprecheckを再実行し、0行のままであることを確認する。
3. 別の書込み許可で `01_apply.sql` を実行し、`APPLY_OK` を確認する。
4. reader鍵で `02_verify_read.sql` を実行し、`KEY_ROWS=1` と正確な5属性を確認する。
5. 管理者で在庫表の設定を1回保存し、`PUT /api/v1/inventory/shared-settings` が 403 でなく 200 を返すことを確かめる。

SQLはDB全体の件数・IDを決め打ちしない。開始時の件数との差が1だけであることを同一transactionでguardする。

## 戻し方

権限キーを消すと、管理者の共有設定更新は403になる。また外部キーにより、各テナントの `role_permissions` など、権限キーに紐付いた行が一緒に消える。

1. `09_rollback_dryrun.sql` を実行し、出力の `LINKED_ROWS`（一緒に消える行の合計。表ごとの `LINKED` も出る）を実行記録へ書く。
2. POはその `LINKED_ROWS` を見て、`09_rollback_apply.sql` の実行を別承認する。
3. DBのバックアップを取り、識別子・時刻・サイズを記録する（戻すと各会社の役割の紐付きが消え、件数しか残らないため）。中身や設定値は転記しない。
4. apply は書込み手順と同じく、sshで入り `docker exec -i` で標準入力から流す。`-v expected_linked=<dry-runのLINKED_ROWS>` は遠くの側（引用符の中）の psql の引数に入れる:
   ```
   ssh -o BatchMode=yes prod1 'docker exec -i astro-webapp-postgres-1 psql -X -U jarvis -d jarvis_db -v ON_ERROR_STOP=1 -v expected_linked=<dry-runのLINKED_ROWS>' < docs/handoff/inventory-custom-conditions/data-change-1-permission/09_rollback_apply.sql
   ```
   apply の `LINKED_ROWS` が違えば同じtransaction内で失敗し、何も保存されない。値を付け忘れるとpsqlがエラーで止まる。
5. SQLは削除後に紐付き行が0であることも確認し、0でなければ失敗する。外部キーが1列でない場合も失敗して止まる。
6. 両SQLは `SET LOCAL row_security = off` を使う。行の見え方の決まり（RLS）で数が黙って少なくなる代わりに、実行役が RLS を外せない役割だとエラーで止まる。その時は実行せず、止めて報告する。

## 実行記録

| 段 | 日時・実行者・SQL sha256・出力 |
|---|---|
| backup | 未実行 |
| precheck | 未実行 |
| dry-run | 未実行 |
| apply | 未実行 |
| verify | 未実行 |
| rollback-dryrun | 未実行 |
| rollback-backup | 未実行 |
| rollback-apply | 未実行 |
