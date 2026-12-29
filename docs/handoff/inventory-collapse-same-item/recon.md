# recon — 在庫表で「同じ物」を条件で1行にまとめる

- 基準: origin/main 19f94e3c2（2026-12-28 fetch 後）。本番の値は reader 鍵（ADR-1024）で 2026-12-28 に読んだもの。
- 生出力の保管: ~/CC報告ファイル-keep/2026-12-28-inventory-collapse-unit/（recon-collapse-same-item.md と prod-read-*.txt）

## 0. 既存 ADR の検索

- `git grep -i -E "集計フィルタ|最安|own_inventory|自社在庫" docs/adr` と docs/adr/FEATURE-INDEX.md を見た。
- 関係する ADR:
  - docs/adr/ADR-099-sa-inventory-model.md:52-58 §5 集計フィルタ（①なし（既定）②最安値優先 ③バランス「価格差¥X以内かつ在庫差Y以上なら高在庫を優先」）。テナント設定として書かれている。
  - docs/adr/ADR-099-sa-inventory-model.md:48-50 §4 集計は動的ビュー（実テーブルに保存しない）。
  - docs/adr/ADR-099-sa-inventory-model.md:38-41 在庫ソース A（自社在庫・発注不要）／B（仕入元・取り寄せが走る）。
  - docs/adr/ADR-099-sa-inventory-model.md:104-108 追記 2026-12-23: 自社在庫の1行は「会社×商品×状態」で1つ。DB の一意の索引で守る。
  - docs/adr/ADR-095-sa-ssot-two-backbone-architecture.md:89-91 付録1-1 A+B 混合時の価格・採用ルール（1注文で複数提供元から引くとき）は未決。今回の「表示で1行を選ぶ」とは別の話。
  - ADR-1014（在庫表の行の定義は distribution_rows_parts の1か所）。

## 1. 在庫表の行の出どころ

- GET /inventory: /Users/tanizawashingo/worktrees/salesanchor/release-inventory-collapse-same-item/backend/app/routers/inventory_offers.py:350-475
- 行は LINE 解析の配信行（GAS 在庫一覧と同じ行）。定義は backend/app/services/tcg_distribution_svc.py:309-411 distribution_rows_parts の1か所。
- 1文の組み立て: backend/app/routers/inventory_offers.py:283-347 `_build_inventory_view_sql`
  - rows_main → rows_x（作品・カテゴリー・cond_block を足す :300-303）→ rows_f（絞り込み :307）→ rows_pg（並び・ページ・印 :322-325）
  - 総数は rows_f の件数（:332）。絞り込み候補（facet）は絞り込み前の行から（:342-346）。
- 絞り込みの WHERE: backend/app/routers/inventory_offers.py:190-261 `_build_view_filters`（提供者 supplier_ids :217-221、状態 :233-237、形態 unit_in :238-242、数量・単価の範囲 :253-260）
- 印（最安・在庫最多）: backend/app/routers/inventory_offers.py:310-321。まとまりは `PARTITION BY d.product_id, d.status, d.condition`。単位とセット数を見ていない（1枚売りと束売りを比べる）。
- 行の型: backend/app/routers/inventory_offers.py:153-187 `_project_inventory_rows`。supplier_id は int 必須（:170）。
- 在庫表に自社在庫は出ていない（frontend/src/pages/inventory/InventoryPage.tsx に own の参照なし）。

## 2. 単位とセット数

- 単位は投稿ごとに解析が決める: backend/app/services/line_analysis_v102_svc.py:767-769
- 商品ごとに単位をそろえる処理は無い（products.unit は DROP 済み: migrations/20260602_030000_add_products_unit.sql:1-12。tcg_unit_recovery_svc.py は dry-run 専用）。
- セット数 bundle_size があれば商品名に「N単位セット」を付ける: backend/app/services/tcg_distribution_svc.py:265-276
- 単位の名簿 public.line_units（本番）: Box=BOX / Case=カートン / Pack=パック / Piece=枚 / Set=セット / 個=個 / Booklet・MasterCarton・本・点（日本語名なし）
- 直近30日・セット数なし・売り切れ除く: 同じ商品・状態・在庫か予約かで単位が混ざる組 25組（prod-read-units30*.txt）。例 MEGA 30th Sealed box: Box 80 / Set 131 / 個 37 行。RRRカード Bulk: Piece 70円 / Set 8,500〜9,000円 / 単位なし 9,000円。

## 3. 自社在庫

- 表: 各会社の部屋の own_inventory（backend/app/services/tenant.py:1212-1232）。列: id, tenant_id, product_id, physical_qty, reserved_qty, available_qty, unit_price, condition, status, note_ja, note_en, antique_ledger_id, created_at, updated_at。単位・セット数の列は無い。
- 一意の索引 (tenant_id, product_id, condition) NULLS NOT DISTINCT: migrations/20261223_143700_add_own_inventory_unique.sql:13-14、backend/app/services/tenant.py:1230-1232
- 販売の状態 active / inactive / sold_out: backend/app/schemas/own_inventory.py:20
- 引当・解除・発送は id で行を引く: backend/app/services/inventory_reservation.py:41-127（索引の列を足しても影響しない）
- CSV の列: backend/app/services/own_inventory_svc.py:39-42 `product_id, product_code, product_name, condition, physical_qty, unit_price, status, note_ja, note_en`
- 登録画面の欄: frontend/src/pages/inventory/OwnInventoryFormFields.tsx:48-111（状態 Select・在庫数・単価・販売の状態・メモ日英）。商品は OwnInventoryPage.tsx:151-180 の検索欄。
- 本番の自社在庫は全社0行（2026-12-28）。

## 4. すでにある「1つを選ぶ」仕組み（2か所）

1. public.tenant_settings.inventory_agg_filter / agg_price_threshold_jpy / agg_qty_threshold（migrations/20260604_050000_add_tenant_policy_columns.sql:25-27,43-44）。画面 /admin/tenant-policy（frontend/src/pages/admin/TenantPolicyPage.tsx:164-205）。読むのは保存と初期値だけで、在庫表には効いていない。本番5社すべて none/0/0。
2. public.inventory_aggregation_rules（状態ごと・会社共通）。選び方 backend/app/services/inventory_aggregation.py:263-304 `_pick_best_offer`: 安い順（値段→在庫の多い順→仕入元名→順番）で最安を決め、「値段の差≦許容 かつ 在庫の差≧許容 かつ 在庫が最安より多い」行があれば在庫の多い順の先頭、無ければ最安。見積の下書き（invoices.py）と /inventory/aggregated が使う。

## 5. カスタム条件の保存先

- public.tenant_settings.inventory_custom_conditions JSONB（最大6件）: migrations/20261216_100000_add_inventory_shared_settings.sql:1-24
- 形: backend/app/schemas/inventory_settings.py:11-37 `InventoryCustomCondition`（id, name, price_min/max, qty_min/max, sort_field/dir, conditions, supplier_ids）
- 画面: frontend/src/pages/inventory/InventoryConditionForm.tsx:149-270（単価・数量の範囲、状態、提供者、並び替え、概要、保存）
- 選び方（#6000）: カスタム条件を選んだ瞬間だけほかの絞り込みを空にし、あとから足した絞り込みと両方に合う行を出す。

## 6. 未確認

- なし（設計の判断が要る点は design.md §9 で PO に一括で確かめる）。

## 7. 追記（2026-12-30・origin/main 6fc1a21d1）

- 節1の「在庫表に自社在庫は出ていない」は、PR #5988（2026-12-28 17:06 JST 合流）の後は成り立たない。今は backend/app/services/inventory_sources.py:16-59 の自社の行が、backend/app/routers/inventory_offers.py:325-373・:509-515 で在庫表の1文に混ざる。
- 照合の表と、便2・便3の作り直しは design.md §13。
- 検索ワードの式が2か所にある: backend/app/services/tcg_distribution_svc.py:337-342 と backend/app/services/inventory_sources.py:36-41。
- 自社の行の商品名は products の名前だけ（inventory_sources.py:27-28）。提供日は空（同:24・:43）。
- 試験 DB の単位の表に tenant_id が無い（backend/tests/test_tcg_work_matching_integration.py:248-269）。
- 追記2（2026-12-30・§13 第1回審査の指摘の照合・Opus が読んだ）:
  - backend/tests/test_inventory_sources_pg.py:146 は自社の行の offered_at・posted_at を None と固定している。
  - frontend/src/pages/inventory/InventoryPage.ownstock.test.tsx:118-122 (l) は自社の行に時刻が無いこと、:147-155 (m) は条件の編集画面に「自社在庫」の候補が無いことを固定している。
  - 応答の offered_at・posted_at は `posted_ts` から作る（backend/app/routers/inventory_offers.py:196-197）。
  - `load_bundle_sizes`（inventory_offers.py:548-563）を呼ぶのは inventory_offers.py:633・:706・:844 と backend/app/services/item_sources.py:168 の4か所。本番の `read_inventory_view` はいつも own_select を渡す（inventory_offers.py:514）。
  - own-inventory-in-list design.md §5 の「時刻は出さない」「条件の編集画面に足さない」は、PO の「2」の後に AI が決めた形（同 design.md 冒頭の状態の行）。
