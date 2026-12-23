# recon — own-inventory-menu（管理センターに「在庫」を足す）

**仕事名**: own-inventory-menu
**日付**: 2026-12-23
**対象ADR**: ADR-099
**基準**: origin/main 159380d66
**担当**: Opus（設計担当。同一AIによる調査）

## 目次

- file:line 引用表
- 本番の数（読み取り専用の鍵で確認）
- 不明点リスト

## file:line 引用表

| 引用先 `path:line` | 確認内容 |
|---|---|
| `backend/app/routers/own_inventory.py:59` | 一覧の受け口。商品名・検索は無い |
| `backend/app/routers/own_inventory.py:56` | 直せる列。在庫数（physical_qty）は入っていない |
| `backend/app/routers/own_inventory.py:90` | 追加の受け口。同じ商品・同じ状態の確認は無い |
| `backend/app/routers/own_inventory.py:172` | 直す受け口。行を押さえずに更新する |
| `backend/app/services/inventory_reservation.py:42` | 引当・解除・発送は行を押さえて（FOR UPDATE）更新する |
| `migrations/20260604_140000_create_own_inventory.sql:33` | 会社ごとの表。売れる数は計算列、引当≦在庫の検査あり。商品×状態の一意は無い |
| `backend/app/services/tenant.py:1212` | 新しい会社を作るときの同じ表の定義 |
| `backend/app/services/tcg_condition_review_svc.py:44` | 配信対象外の状態を外す既存の部品 |
| `backend/app/routers/conditions.py:412` | CSV 取り込みの手本（下見 → 指紋の照合 → 1取引で確定） |
| `backend/app/routers/conditions.py:42` | CSV の上限 2MB |
| `backend/app/routers/invoices.py:399` | 見積・請求の在庫は状態を名前の文字列で扱う |
| `backend/app/realtime/topics.py:318` | own-inventory の書き込み口は「画面への合図なし（保留）」に登録済み |
| `frontend/src/pages/inventory/OwnInventoryPage.tsx:31` | 今の画面。商品は番号だけ、操作は引当・解除・発送の3つ |
| `frontend/src/App.tsx:242` | 今の画面の道 /own-inventory。どのメニューからも行けない |
| `frontend/src/App.tsx:437` | 管理センターの中の仕入元の道（手本） |
| `frontend/src/pages/management-center/ManagementCenterPage.tsx:49` | 「データ管理」の並び。在庫は無い |
| `frontend/src/constants/menuPermissions.ts:142` | 在庫の権限のまとまり（products.view など） |
| `frontend/src/lib/apiErrorReason.ts:11` | 失敗の理由コードと文の対応表 |
| `frontend/src/components/AsyncCombobox.tsx:1` | 打ちながら探す欄の既存部品 |
| `scripts/run_all_migrations.sh:1514` | 移行の並びの末尾 |
| `docs/specs/management-center/ideal-state.md:31` | PO の言葉「その他にもテナント独自テーブルを持っている項目はここに載せる」 |
| `docs/specs/inventory-management/dropship-procurement/kgi.md:1` | A4 は共用在庫の棚の話。会社ごとの自社在庫の表には及ばない |

## 本番の数（読み取り専用の鍵で確認）

- 自社在庫の行: 5社すべて 0件。
- 商品マスタ: 1475件。商品番号ありは 1462件（重複 0）、番号なしは 13件。
- 状態の正本 public.line_conditions（VIEW 名 public.conditions）: 有効な配信対象 27件、会社独自の行 0件。同じ名前が2組（PSA10、雑誌付き）。FLAG_SINGLE は内部用の目印。
- DB の版: 16.13。

## 不明点リスト

| # | 不明点 | 解消方法 | 状態 |
|---|---|---|---|
| 1 | 状態の正本はどこか | 本番と移行を照合 | ✅ public.line_conditions |
| 2 | 一意を足すと今の行とぶつかるか | 本番で数えた | ✅ 0件なのでぶつからない |
| 3 | 移行の版で NULLS NOT DISTINCT が使えるか | 本番 16.13・試験 postgres:16 | ✅ 使える（15以降） |

**未解決ゼロ確認**: 全て解消済み
