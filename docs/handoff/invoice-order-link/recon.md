# recon — invoice-order-link（請求書・注文・仕入れ・取り置きの連動）

**仕事名**: invoice-order-link
**日付**: 2026-12-28
**対象ADR**: ADR-021、ADR-093、ADR-095、ADR-099、ADR-101、ADR-102、ADR-103、ADR-104、ADR-105、ADR-148、ADR-155、ADR-072、ADR-1037、ADR-027、ADR-067、ADR-144
**基準**: origin/main 1b5afbf38。審査の指摘に関わる行は 19f94e3c2 で確かめ直した
**担当**: Opus（設計担当。同一AIによる調査）

## 目次

- file:line 引用表
- 既存の仕様との関係
- 本番の実物
- 変えると影響を受ける所
- 不明点リスト

## file:line 引用表

| 引用先 `path:line` | 確認内容 |
|---|---|
| `backend/app/routers/invoices.py:863` | 発行。`status='issued'` にする。注文は作らない |
| `backend/app/routers/integrations.py:692` | PayPal の動作試験。発行済みの請求書を直接作る（発行の2つ目の入口） |
| `backend/app/routers/invoices.py:900` | 手での入金確認。`:909` で注文を仕入れ中へ進める |
| `backend/app/routers/invoices.py:1150` | PayPal の入金確認。`:1162` で注文を仕入れ中へ進める |
| `backend/app/routers/integrations.py:800` | PayPal の試験の入金確認。`:807` で注文を進める |
| `backend/app/routers/integrations.py:953` | PayPal の試験の入金確認の別の道。`:960` で注文を進める |
| `backend/app/routers/invoices.py:952` | 取り消し。行の鍵を取らない。注文に触れない。支払い済みは断る |
| `backend/app/routers/invoices.py:398` | 請求書・見積の商品の候補。権限は `invoices.create` か `quotes.create` |
| `backend/app/services/inventory_aggregated_service.py:236` | 上の候補の中身。旧い `public.inventory` を読む |
| `backend/app/routers/inventory_offers.py:351` | 在庫表。権限は `products.view`。候補とは別のデータを読む |
| `backend/app/routers/invoices.py:530` | 承認済みの見積から請求書の下書きを作る。商品行を写す。仕入元の情報は無い |
| `backend/app/routers/invoices.py:744` | 下書きの請求書の変更。商品行は変えられない |
| `backend/app/services/tenant.py:847` | `quote_items`。仕入元の欄が無い |
| `backend/app/routers/orders.py:481` | 手での登録。注文を作る場所はここと、保管からの復元（`backend/app/routers/archives.py:143`）の2つ |
| `backend/app/routers/orders.py:409` | 注文の商品行を作る唯一の場所 |
| `backend/app/routers/orders.py:521` | 注文の変更。状態をどれへでも変えられる。在庫に触れない |
| `backend/app/routers/orders.py:628` | 注文の削除。在庫に触れない |
| `backend/app/services/tenant.py:461` | `orders`。`invoice_id` は別の移行で追加。1請求書1注文の守りは無い |
| `backend/app/services/tenant.py:924` | `invoice_items`。仕入元の欄が無い |
| `backend/app/services/tenant.py:941` | `order_items`。請求書の行との結び付きが無い |
| `backend/app/services/tenant.py:1011` | `purchase_orders`。`supplier_id` が必須なので自社分は入らない |
| `backend/app/services/tenant.py:1212` | `own_inventory`。値段の列は `unit_price` の1つ。2026-12-28 にPOが「仕入れた値段」と決めた。商品と状態の組で1行 |
| `backend/app/services/tenant.py:1956` | `order_purchase_details`。注文1件に1行、仕入元名は手書き |
| `backend/app/services/inventory_reservation.py` | 取り置き・解除・発送の部品。どの注文が何個取ったかは残らない |
| `backend/app/routers/own_inventory.py:391` | 取り置きが残る在庫は消せない。ほかは行ごと消える |
| `backend/app/routers/order_financials.py:62` | 仕入れの金額を手入力で受ける |
| `backend/app/routers/analytics.py:1628` | 粗利は、手入力の仕入れの金額がある注文だけを数える |
| `backend/app/routers/archives.py:33` | 保管の対象に orders・quotes・invoices が入る。復元は番号を捨てて入れ直す |
| `backend/app/routers/orders.py:571` | 「支払済」の受け口。注文の入金日だけを書き、状態は進めない |
| `backend/app/routers/orders.py:382` | 注文に商品行を足す受け口 |
| `backend/app/routers/orders.py:313` | 状態ごとの件数。`orders.status` で数える |
| `frontend/src/pages/orders/useOrdersState.ts:59` | 画面の段階。送り状・追跡番号・入金日から画面で計算する。件数の札と食い違う |
| `backend/app/schemas/order_shipping_detail.py:59` | `shipped_at` は変更の受け口から書ける |
| `backend/app/routers/integrations.py:942` | 取り消し済みの請求書への入金の通知は、何もせず200を返す |
| `backend/app/services/paypal_payments.py:565` | PayPal の請求を送る。取り下げる部品は無い |
| `backend/app/services/inventory_reservation.py` | 発送の部品は、手持ちと引当済みを同じ数だけ減らす |
| `backend/app/routers/companies.py:833` | 会社の統合。注文→見積→請求書の順に更新する |
| `backend/app/services/tenant.py:1492` | 新しい会社の `orders.invoice_id` には外部キーが無い |
| `backend/app/services/tenant.py:143` | 初めの役割「仕入れ」。受注を見る権限が無い |
| `.github/workflows/deploy.yml:535` | 新しいサーバーへの切り替え。移行（同 `:1186`）より先 |
| `backend/app/routers/analytics.py:553` | 売上は `orders.total_amount` の合計。通貨と状態を見ない。日付は注文の作成日 |
| `backend/app/services/invoice_renderer.py:446` | `invoices.notes` はお客様の用紙に印字される。社内用には使えない |

## 既存の仕様との関係

- `docs/specs/quote-invoice/kgi.md` の Q11 は「発行で注文と自動でひもづく。漏れ0件」。今回の望みと同じ。
- `docs/specs/transaction-flow/ssot-allocation.md` の S3 は、`order_items` を「売った物」の正本とする。
- 同じ文書の S6 は、仕入れの事実の置き場を `purchase_orders` とする。S14 は、注文の行から在庫への参照を1本だけとする。1つの商品を複数の仕入元に分ける今回の決定とは合わない。
- `docs/adr/ADR-102-sa-order-management.md` は、引当を「注文明細をどの提供元から何個取るか」と定める。分割も許す。今回の決定と同じ。
- 同じADRは、人の確認なしの自動確定を禁じる。
- `docs/adr/ADR-104-sa-payment-confirmation-status-pnl.md` は、原価を仕入れの実額から自動で出し、手入力にしないと定める。
- `docs/adr/ADR-105-sa-trouble-refund.md` は、返品の在庫処理を3つから必ず選ぶと定める。

- ライブラリの仕様: PayPal の請求の取り下げは `POST /v2/invoicing/invoices/{invoice_id}/cancel`、成功は204（Context7 `/paypal/paypal-rest-api-specifications`、2026-12-28 に確認）。取り下げ済みの請求をもう一度取り下げると `INVOICE_CANCELED_ALREADY`、下書きと予約の請求を取り下げると `CANNOT_CANCEL_DRAFT_INVOICE`・`CANNOT_CANCEL_SCHEDULED_INVOICE` の断りがある。請求を消すのは `DELETE /v2/invoicing/invoices/{invoice_id}`、成功は204。送付は `POST /v2/invoicing/invoices/{invoice_id}/send`。
- 送付済みの請求に `DELETE` を呼んだ時の応答は未確認。D42 は `DRAFT`・`SCHEDULED` と読めた時だけ呼び、断られたら状態を読み直す。
- 今の送付の部品は、作成と送付を1回の呼び出しで続けて行い、番号は両方が終わった後にだけ保存する（`backend/app/services/paypal_payments.py:565`、`backend/app/routers/invoices.py:1037`）。送付だけ失敗すると番号は残らない。
- 在庫表の行の番号は `public.analysis_results` の `id`（`backend/app/services/tcg_distribution_svc.py:344`）。まとめの数はこの番号で引ける。
- PayPal の入金の通知は、自社の参照（会社の番号と請求書の番号）を持つ（`backend/app/routers/invoices.py:1045` 付近の `reference`）。PayPal の番号が合わなくても請求書を特定できる。

## 本番の実物

- 2026-12-28 12:39 JST に、テナント 001・003・004・005・006 で `orders`・`order_purchase_details`・`purchase_orders`・`invoices` を数えた。すべて0件。古いデータの移し替えは要らない。
- 2026-12-28 13:10 JST に、保管中を除く `public.products` 1,473件の分類の埋まり具合を数えた。大分類 `product_kind_id` 1,473、中分類 `work_id` 1,473、小分類 `product_line_id` 1,345、細分類 `product_format_id` 1,303、発売日 1,308、メーカー `manufacturer_id` 534。
- 2026-12-28 14:13 JST に、`public.analysis_results` のうち現行で商品が決まっている行の単位を数えた。値段などの配信の条件は掛けていない。同じ状態の番号14でも、単位は Box 4,288・Set 101・個 17・点 1 と混ざる。状態の番号19は単位の空欄が 640。まとめ売り（`bundle_size` あり）は43行で、番号46の Piece はまとめ無し49行とまとめ売り37行が並ぶ。同じ商品・同じ状態で、単位かまとめの数が2通り以上ある組は264。
- 自社在庫 `own_inventory` に単位の列は無い（`backend/app/services/tenant.py:1212`、origin/main）。PR 6016（未マージ、2026-12-28 時点の HEAD bef32925d）が `unit` と `bundle_size` を足し、一意の守りを 会社・商品・状態・単位・まとめの数 に広げる。

## 変えると影響を受ける所

- 請求書と見積は、商品行の部品 `frontend/src/pages/quote-create/LineItemsTable.tsx` と候補の読み込みの部品（調査の時点では同じ場所の useDraftInventory.ts。便1の画面で消し、`frontend/src/pages/quote-create/useItemCandidates.ts` に替えた）を一緒に使う。
- 仕入れの入力は `frontend/src/components/PurchaseDetailPanel.tsx`、受注の画面は `frontend/src/pages/orders/`。
- 仕入れの金額は `backend/app/routers/analytics.py`、`backend/app/routers/order_financials.py`、`backend/app/services/commission_calculator.py` が使う。

## 不明点リスト

| 番号 | 不明点 | 扱い |
|---|---|---|
| U1（確認済み） | 在庫表の絞り込みのうち、画面側だけで行うものが残っているか | 行を捨てる処理は画面側に無い。ただし、一覧の条件と各欄の重ね合わせは画面側で計算してから受け口へ渡し、重なりが空なら問い合わせずに0件にする（`frontend/src/pages/inventory/inventoryEffectiveFilters.ts:36`、`frontend/src/pages/inventory/InventoryPage.tsx:213-262`）。候補も同じ関数と同じ引数の作り方を使う |
| U2（確認済み） | 在庫表の行で、商品が決まっていないものが候補に混ざるか | 仕組みの上では混ざりうる（`backend/app/services/tcg_distribution_svc.py:365` は LEFT JOIN で、商品の有無を条件にしない）。本番で商品が空・単位と単価あり・除外でない行は31行。投稿日は2026-09-10〜09-20（2026-12-28 に読み取り）。在庫表の受け口は番号が空だと失敗する（PR 5988 の枝の `backend/app/routers/inventory_offers.py:174`）。扱いは design の D43 |
| U3（確認済み） | 自社在庫を在庫表に出す変更（PR 5988）が本番に入る日 | 2026-12-28 17:27 JST ごろに本番へ反映。5社とも `own_inventory.source_kind` の列があることを読み取りで確認 |
| U4 | 自社在庫に単位とまとめの数を足す変更（PR 6016）が本番に入る日 | 済み。2026-12-28 21:52 JST に main へ合流し、本番に反映された。便1はその後に始めた |
