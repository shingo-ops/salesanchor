# recon: 在庫表共有設定のデータ書き換え2件の実行記録

## 目的
PR 5936（合流 2026-12-22 06:14 JST・deploy run 50900650348 success）の反映後に流した2件のデータ書き換えの実行記録を、各手順書の記録欄に残す。

## 現在地（観測事実）
- 記録欄は全行「未実行」だった: `docs/handoff/inventory-custom-conditions/data-change-1-permission/README.md`、`docs/handoff/inventory-custom-conditions/data-change-2-delete-user-inventory-filters/README.md`
- 流した SQL は main の `docs/handoff/inventory-custom-conditions/data-change-1-permission/01_apply.sql`・`docs/handoff/inventory-custom-conditions/data-change-2-delete-user-inventory-filters/01_apply.sql` ほか。実行時に main から取り、sha256 を控えた
- 実行ログ（生出力）は手元の作業用フォルダに保存。DBの控えは prod1 の /home/ubuntu/backups/postgres/ に残る
- 既存 ADR: ADR-1007（構造変更とデータ書き換えを分ける）。手順書は PR 5936 の設計どおり

## 対象外
- コード・migration・本番の台本は触らない
- rollback は流していないので記録しない
