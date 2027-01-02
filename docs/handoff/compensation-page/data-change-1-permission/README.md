# data-change 1: 報酬の権限キーを1回だけ追加

`public.permissions` に `compensation.manage` の1行だけを追加する本番の手順です。migration には書きません（ADR-1007）。
設計は `docs/handoff/compensation-page/design.md` §4-3・§10。SQL は `docs/handoff/inventory-custom-conditions/data-change-1-permission/README.md` で本番に通した形と同じで、鍵の名前・説明・分類だけが違います。

行が入ると、全会社のオーナーとシステム管理者に届きます（`backend/app/auth/dependencies.py`）。ほかの役割には付きません。

## 実行前の必須条件

1. 報酬の受け口（API）を含む PR が main に入り、本番反映が成功している。
2. `00_precheck_read.sql` の `KEY_ROWS` が 0。違えば停止する。
3. 実行直前の DB バックアップが成功し、識別子・時刻・サイズを下の記録へ書く。中身は転記しない。
4. PO の実行許可（2027-01-01「必要な権限は全て必要な場合は使用して良い許可を与える。PRマージ、デプロイまで完走させてくれ。」）。

## 危ない操作の表

| 操作 | 影響 | 元に戻す方法 |
|---|---|---|
| `01_apply.sql`（1行を足す） | オーナーとシステム管理者が、全員分の報酬・設定・支払い状況を扱えるようになる | `09_rollback_dryrun.sql` → `09_rollback_apply.sql` |
| `09_rollback_apply.sql`（1行を消す） | 役割に付けた分も一緒に消える。全員が自分の分だけになる | 別に PO の承認を取ってから行う |

## 順番

1. reader 鍵で `00_precheck_read.sql` を流す。
2. prod1 の `scripts/backup.sh` でバックアップを取る。
3. `01_dryrun.sql` を流し、`DRYRUN_OK` を見る。もう一度 precheck を流し、0 のままと確かめる。
4. `01_apply.sql` を流し、`APPLY_OK` を見る。
5. reader 鍵で `02_verify_read.sql` を流し、`KEY_ROWS=1` と5つの値を確かめる。

書込みの流し方（ファイル名だけ替える）:

```
ssh -o BatchMode=yes prod1 'docker exec -i astro-webapp-postgres-1 psql -X -U jarvis -d jarvis_db -v ON_ERROR_STOP=1' < docs/handoff/compensation-page/data-change-1-permission/01_dryrun.sql
ssh -o BatchMode=yes prod1 'docker exec -i astro-webapp-postgres-1 psql -X -U jarvis -d jarvis_db -v ON_ERROR_STOP=1' < docs/handoff/compensation-page/data-change-1-permission/01_apply.sql
```

## 戻し方

1. `09_rollback_dryrun.sql` を流し、出た `LINKED_ROWS`（一緒に消える行の数）を記録する。
2. PO がその数を見て、消すことを別に承認する。
3. バックアップを取り、記録する。
4. `09_rollback_apply.sql` を、psql の引数 `-v expected_linked=` に dry-run の `LINKED_ROWS` を付けて流す。数が違えば何も保存されずに止まる。

## 実行記録

| 段 | 日時・実行者・SQL sha256・出力 |
|---|---|
| precheck | 未実行 |
| backup | 未実行 |
| dry-run | 未実行 |
| apply | 未実行 |
| verify | 未実行 |
| rollback | 未実行 |
