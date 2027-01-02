# Opus 審査: 便2（読み書きを全社1か所の表へ切り替える）

- 日付: 2027-01-02
- 対象: 枝 `release/role-shared-master-switch` の実装（アプリ・道具・試験）
- 照らした文書: `docs/handoff/role-shared-master/design.md`・`card-2-switch.md`
- 位置づけ: 設計を書いた同じ AI による審査。独立した審査は、マージ前の reviewer が別に行う。

## 見たこと

| 点 | 結果 |
|---|---|
| 読み書きの入口 `backend/app/services/role_store.py` | 権限の効き方・付けられるロール・自社化・標準に戻す処理が、この1か所にまとまっている |
| 会社の区切り | 直す文・消す文に `tenant_id` の条件が入っている。共通の行は会社の操作で変えられない（403 `shared_role_not_editable`） |
| 古い3表を読む所 | `backend/app` と `scripts`（過去の移し替えの道具 `migrate_*` を除く）で0件。試験 `backend/tests/test_role_tables_single_source.py` が見張る |
| 新しい会社 | `backend/app/services/tenant.py` から標準ロールの写しを作る処理を外した。3表の形だけは便4まで残す |
| 試験 | 表の形に合わせた書き換えで、確かめる条件を弱めた所は無い |
| 写しの手順 `docs/handoff/role-shared-master/bin2/` | 手元の一時的な PostgreSQL 16 で、写し・比較・招待の付け替え・戻しまで通った |

## 残ること

- PostgreSQL の試験は、担当の手元では流れていない。GitHub の自動確認で、skip でなく通ったことを見てからマージする。
- `.github/workflows/schema-check.yml:155` のコメントに、外した関数の名前が残る。動きには関係しない。便4の片付けで直す。
- 写しは合流の直前、比較は写しの後と反映の後の2回行う。決めた違い（会社1の営業・会社3のCS）のほかに1件でも差があれば止める。
