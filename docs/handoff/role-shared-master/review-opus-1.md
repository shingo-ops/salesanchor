# Opus 審査: 便1（ロールの6表を作る）

- 日付: 2027-01-02
- 対象: 枝 `release/role-shared-master-design` の実装 commit `db372697d`・`eb0d8aa5e`（12ファイル）
- 照らした文書: `docs/handoff/role-shared-master/design.md`・`card-1-tables.md` §3〜§6
- 位置づけ: 設計を書いた同じ AI による審査。独立した審査は、マージ前の reviewer が別に行う。

## 見たこと

| 点 | 結果 |
|---|---|
| 移行の文 `migrations/20270102_200000_create_shared_role_tables.sql` | カード §3-1・§3-2 のとおり。6表・守り24件・引き金4件。値の書き込みは0行 |
| 標準の値の元 `scripts/db/seed_shared_roles.sql` | 1つの DO。共通のロールが1件でもあれば何もしない。移行の一覧と配備の手順から呼ばれない |
| 試験 `backend/tests/test_shared_role_tables_pg.py` | カード §3-6 の12項目がそろう。見え方はアプリの役割 `salesanchor_app` で確かめている |
| 点検の一覧 | 守る表・移行の表の一覧・読み取り専用の窓の分類に、6表が入っている |
| 投入の手順 `docs/handoff/role-shared-master/seed-run/` | 手元の一時的な PostgreSQL 16 で、移行2回・事前確認・試し・本実行・確認・二重実行の拒否・戻しまで通った（`local-trial.txt`。ロール7件・権限393件・使える会社2件。権限の鍵は本番から読んだ139件） |
| 触った範囲 | `backend/app`・`frontend` の差分は0件。読む所が無いので、画面と権限は変わらない |

## カードと違う点（妥当と判断）

- `scripts/tests/test_migration_value_writes.py` の「似た名前」の例を `tenant_001.role_permissions` から `tenant_001.staff_permissions` に替えた。元の例は、今回から守る表の名前そのものになり、例として成り立たないため。点検の条件は緩めていない。
- 確認8（守る表の名前の参照）の例外を1行足した。当たるのは構造・引き金の関数・許可の行だけで、値の書き込みを見る確認7は例外なしで通っている。

## 残ること

- PostgreSQL の試験は、担当の手元では流れていない。GitHub の自動確認で、skip でなく通ったことを見てからマージする。
- 標準の値の投入は、反映の後に別の手作業で1回だけ行う（`docs/handoff/role-shared-master/seed-run/`）。
