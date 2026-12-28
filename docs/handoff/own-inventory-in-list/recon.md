# recon — own-inventory-in-list（自社在庫を在庫表に混ぜて出す）

**仕事名**: own-inventory-in-list
**日付**: 2026-12-25
**対象ADR**: ADR-099、ADR-1014、ADR-1016、ADR-1023、ADR-1037、ADR-1052、ADR-072、ADR-027、ADR-067、ADR-144
**基準**: origin/main 8d76caa19
**担当**: Opus（設計担当。同一AIによる調査）

## 目次

- file:line 引用表
- 本番の実物
- 変えると影響を受ける所
- 不明点リスト

## file:line 引用表

| 引用先 `path:line` | 確認内容 |
|---|---|
| `backend/app/routers/inventory_offers.py:355` | 在庫表の受け口。今は配信行だけを返す。自社在庫は読まない |
| `backend/app/routers/inventory_offers.py:283` | 1文の組み立て。`rows_main`（配信行）に作品・分類・状態のまとまりを付け、件数・ページ・候補を返す |
| `backend/app/routers/inventory_offers.py:190` | 絞り込み。仕入元は整数だけを採る |
| `backend/app/routers/inventory_offers.py:153` | 行を返す形に直す。仕入元番号と単価は空を許さない |
| `backend/app/services/tcg_distribution_svc.py:309` | 配信行の定義（1か所）。GAS と閲覧ページも使う。SQL は試験で SHA-256 固定 |
| `backend/app/services/tcg_distribution_svc.py:282` | 区分と status の対応（在庫 = In Stock） |
| `backend/app/services/tcg_result_order.py:21` | 並び順の定義。状態の価値順は `cr.canonical` に固定 |
| `backend/app/services/tenant.py:1212` | 新しい会社の `own_inventory`。出どころの列は無い |
| `backend/app/services/own_inventory_svc.py` | 自社在庫の読み書き。スキーマ名なし＋`tenant_id` 条件で読む |
| `migrations/20260604_140000_create_own_inventory.sql:51` | 表の説明が旧いまま（B在庫を public.inventory と書いている） |
| `migrations/20260604_150000_add_inventory_source_kind.sql:14` | `public.inventory.source_kind`（値は `B_feed` だけ） |
| `migrations/20261223_143700_add_own_inventory_unique.sql:4` | 全会社を回す移行の手本 |
| `migrations/20261024_100300_create_ai_cloud_views.sql:546` | AI 用の伏せた窓の分類。`own_inventory` の行がある |
| `backend/tests/ops/test_ai_cloud_views.py:488` | 分類の行数 1176 を固定している |
| `backend/tests/test_tenant_loop_migration_guard.py:354` | 会社を回す移行を流す試験の登録表 |
| `backend/app/realtime/topics.py:320` | 自社在庫の書き込み8経路。どれも合図を出していない |
| `frontend/src/lib/realtime/topics.ts` | 画面側の合図の名前。サーバーと同じ集合に保つ |
| `frontend/src/pages/inventory/InventoryPage.tsx:122` | 仕入元の絞り込み。選択肢は応答の suppliers から作る |
| `frontend/src/features/inventory/inventoryColumns.tsx` | 在庫表の列。提供者の列に仕入元名と投稿時刻を出す |
| `frontend/src/features/inventory/InventoryRowDrawer.tsx` | 行を開いた中身。LINE の原文と解析だけ |
| `backend/app/routers/viewer.py:237` | 社外の閲覧ページ。配信行の関数だけを使う |
| `docs/adr/ADR-099-sa-inventory-model.md:87` | 「在庫マスタに提供元種別(A/B)を必ず持たせ」 |
| `docs/specs/inventory-management/to-be.md:17` | 「データを完全に分離」。今回 PO が変えると決めた |

## 本番の実物（2026-12-25 読み取り）

- `own_inventory` は tenant_001・003・004・005・006 の5社すべてにある（各14列）。行は12/24時点で全社0件。
- `public.inventory` は88件。すべて `B_feed`・CSV 取り込みで、最後の更新は 2026-09-24。在庫表は読まない。見積・請求の商品行だけが読む。
- 仕入元の在庫の正本は LINE 解析の結果（`public.analysis_results` ほか）。表の説明は付いていない。
- 配信設定は48時間。

## 変えると影響を受ける所

- 配信行の関数を使うのは在庫表・GAS 出力・閲覧ページの3つ。関数を変えなければ在庫表だけが変わる。
- `_build_inventory_view_sql` を直接呼ぶ試験が `backend/tests/test_inventory_distribution_rows_pg.py` にある。足す引数は省略できる形にする。
- 読み取りの計測（`scripts/run_all_migrations.sh:327`）は public の表だけを対象にする作り。会社ごとの表は対象にできない。

## 不明点リスト

- [x] 会社ごとに自社在庫の表が全部あるか → 5社すべてにある。
- [x] 閲覧ページに自社在庫が出るおそれ → 配信行の関数を変えないので出ない。試験で固定する。
- 未確認のまま残る点は無い。
