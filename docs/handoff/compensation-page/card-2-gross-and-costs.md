---
mode: handoff
---
# カード2 — 粗利の式をそろえ、費用を必ず入力してもらう

- 枝: `release/compensation-gross`（カード1の枝の上に作る。カード1が本番に入った後で PR にする）
- 設計: `docs/handoff/compensation-page/design.md`（先に §4-1・§4-5・§5・§7 を読む）
- 目的: 粗利を全画面で1つの式にし、費用が空のまま進めないようにする
- 状態: PO 実装承認済み（2027-01-01「PRマージ、デプロイまで完走させてくれ。」）
- 担当: クラウドの Sonnet（実装）。PR 作成・審査・マージは Opus

読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・02-db.md・04-worktree.md・10-executor.md
照合結果: 命令は cd で始める・自分の担当の表だけを数える・push は -u を付ける。どれもこのカードに入れた。

## 1. 直してよいファイル（これ以外は触らない）

backend/app:
1. `services/order_sales.py`・`services/order_flow.py`・`services/paypal_payments.py`・`services/fedex_ship.py`
2. `routers/order_financials.py`・`routers/orders.py`・`routers/invoices.py`・`routers/integrations.py`・`routers/shipping.py`・`routers/analytics.py`
3. `schemas/order_financial.py`・`schemas/order.py`・`schemas/shipping.py`
4. `services/order_costs.py`・`routers/order_costs.py`・`schemas/order_costs.py`（新規）と `main.py`（登録の行だけ）
5. `services/paypal_invoice_flow.py`（手数料の通貨を渡す所だけ）

backend/tests:
6. `test_order_sales_pg.py`・`test_order_flow_pg.py`・`test_paypal_invoice_flow_pg.py`・`test_order_financials.py`・`test_analytics.py`・`test_company_stats.py`・`test_invoices.py`・`test_customer_conversion.py`
7. `test_order_costs_pg.py`（新規）。入口・文言・通知の一覧を持つ試験は、新しい受け口の登録が要る時だけ

frontend:
8. `src/components/OrderFinancialPanel.tsx`・`src/pages/invoice-detail/InvoiceDetailPage.tsx`・`src/pages/sales/SalesPage.tsx`
9. `src/pages/orders/` の `OrderActionModals.tsx`・`OrderSourcingModal.tsx`・`useOrderSourcing.ts`・`orderSourcing.ts`
10. 上の画面の隣にある試験・stories・CSS、`src/locales/ja.json`・`src/locales/en.json`、`src/lib/apiErrorReason.ts`
11. `api-contract/openapi.json` と `src/api/generated/schema.d.ts`（道具で作り直す）

見本の数字が落ちた時は、計算の変更が理由の期待だけを直し、直した行と理由を報告に書く。

## 2. 粗利の式（`order_sales.py` の1か所だけ）

- 請求の円 = floor((total_amount − tax_amount − duty_amount) × 発行時の為替)。円の請求書は為替を掛けない。空の税と関税は0。今の「数量×単価」から作る請求の円は、この値に置き換える。
- 仕入れ代金 = 割り当ての `subtotal` の合計。`tenant_supplier_tax_settings.price_excludes_tax` が TRUE の仕入先の分だけ、合計してから ×(100+税率)/100 を1回切り捨てる。
- 税率は `public.tax_rates` の、仕入れを確定した日（`confirmed_at` の日本の日付。無ければ発送の日本の日付）に有効な行。印の付いた仕入先があるのに税率の行が無ければ、仕入れ代金は不明にする。
- 粗利 = 請求の円 − 仕入れ代金 − 仕入れ送料 − 決済手数料 − 発送送料 − その他の費用 − 作業の報酬。外貨は項目ごとに1回切り捨てる。
- その他の費用は `order_financials` の wise・両替・外注・梱包・広告・返金・返送料。空は0円。`purchase_shipping`・`paypal_fee`・`tax_refund`・`commission_base_amount` は、請求書のある注文では読まない。
- 作業の報酬（発送・仕入れ・トラブル）は、カード3がつなぐ差し込み口だけを作る。今回は必ず0円。
- 発送送料は、円に直せる確定送料、次に見込み送料（円）の順に使う。確定送料が円に直せない通貨なら、見込み送料を使う。どちらも無ければ入力待ち。
- 円への直し方: JPY はそのまま。請求書と同じ通貨は発行時の為替。USD は `invoices.exchange_rate_usd`。
- `OrderSale` に `purchase_cost`（仕入れ代金）・`total_cost`（全部の費用）・`missing_costs`（並び）を持たせる。並びの名前と順は `purchase_shipping`・`payment_fee`・`shipping_fee`。
- 入力待ちが1つでもあるか、仕入れ代金が不明なら、`total_cost` と粗利と粗利率は空。発送前は今と同じ。
- 粗利率の分母は請求の円。売上（`amount_jpy`）は変えない。
- `SalesTotals.cost` は全部の費用の合計。`uncosted_orders` は、発送済みで粗利が出ない注文の数。
- 請求書の無い古い注文は今の `compute_derived` のまま。
- 表を足して結ぶ時に行が増えないようにする。注文ごとの問い合わせを増やさない（1回で読む）。

## 3. 受け口

- `order_financials` の応答: `purchase_cost` は仕入れ代金、`cost_total` は全部の費用。`missing_costs` を、1件・売上の一覧の両方に足す。`orders.view_cost` が無い人には空の並びでなく null を返す。
- 請求書のある注文の `operating_profit_with_tax_refund` は空を返す（還付はカード3）。
- 請求書のある注文では、`purchase_shipping`・`paypal_fee`・`commission_base_amount`・`tax_refund` を送っても 409 `order_value_from_invoice`。
- 分析の粗利・粗利率・仕入れの入力率は、同じ `OrderSale` の値を足すだけにする。別の式を書かない。
- 入金（手）: 本文の `payment_fee` を必須にする（0以上・小数2桁・請求書の通貨）。本文なし・空は 422。`mark_invoice_paid` は、支払いの手段が無くても手数料を書く。手段の列は変えない。
- 仕入れの確定: 本文の `purchase_shipping` を必須にする（円・0以上の整数）。本文なし・空は 422。`order_purchase_details` に、行があれば更新、無ければ作る（`order_id` の一意を使う）。状態の変更と同じ取引で書く。
- 発送の記録: 本文の `shipping_fee`（円・0以上の整数）。円に直せる確定送料が無く、本文も空なら 422 `order_shipping_fee_required`。あれば `est_shipping_fee` に書く。円に直せる確定送料がある時は書かない。今ある見込み送料があっても、空なら 422。
- PayPal: 手数料の通貨も取り出す。請求書の通貨と違えば空にする。自動の入金は止めない。
- FedEx: 応答に金額が無ければ、確定送料と通貨を空にする。0円と分ける。応答の型も空を許す。
- `GET /orders/{id}/costs`: `payment_fee`・`payment_fee_currency`・`purchase_shipping`・`shipping_fee`（円に直した今の値）・`shipping_fee_confirmed`（真偽）・`missing_costs` を返す。`orders.view` と `orders.view_cost` が要る。
- `PATCH /orders/{id}/costs`: 送った欄だけを直す。空（null）は 422。0は通す。`orders.update` と `orders.view_cost` が要る。請求書の無い注文は 409 `order_costs_need_invoice`。
- PATCH で円に直せる確定送料がある注文の `shipping_fee` は 409 `order_shipping_fee_confirmed`。まだ入金していない請求書の `payment_fee` は 409 `order_payment_not_recorded`。
- PATCH は前後の値を監査記録に残す。画面への知らせの形は、注文の今の更新に合わせる。commit の後に部屋の付け直し（`reset_tenant_context()`）を行う。
- 仕入れ調整の読み取りの応答に、今の `purchase_shipping` を足す（`orders.view_cost` が無ければ空）。

## 4. 画面

- 金型は `TextField`・`Button`・`SectionCard` など今ある物だけ。新しい部品・色や px の直書き・生の input は使わない。文字は全部 `t()`。ja と en のキーをそろえる。
- 入金の登録: 入金日の横に「決済手数料（通貨）」。空の間は登録のボタンを押せない。「費用が無ければ0を入れてください」と書く。入金日の今の生の欄は触らない。
- 仕入れの確定: 確定のボタンの近くに「仕入れ送料（円）」。今の値があれば入れておく。空の間は確定を押せない。
- 発送の記録: 「発送の送料（円）」。確定送料があれば欄を出さず、その額を見せる。空の間は記録を押せない。
- 売上情報のパネル: 請求書のある注文では、PayPal手数料・仕入れ送料・還付・報酬の基準額の欄と、還付込みの利益を出さない。代わりに3つの費用の欄を出し、`/orders/{id}/costs` へ保存する。請求書の無い注文は今のまま。
- パネルと売上の一覧: `missing_costs` があれば、粗利の所に「費用の入力待ち」と、足りない費用の名前を出す。
- パネルの粗利の下見は、請求書のある注文では出さない。サーバーの値だけを見せる（式を2つ持たない）。
- 仕入れ調整の小窓の「見込み利益」は「請求と仕入れの差額」に変え、説明の文も合わせる。
- 分析の「仕入コスト未入力」は「費用の入力待ち」に変える。

## 5. 試験

- (a) 手計算の見本10件: 円と外貨、税と関税あり、税抜き印の仕入先、手数料0円、確定送料 USD、見込み送料だけ、その他の費用あり、赤字、仕入元が2つ、税率の変わり目。期待の数は式を呼ばず数字で書き、計算の過程を1行のコメントに書く。
- (b) 3つの費用を1つずつ空にすると `missing_costs` に出て、粗利が空になる。0を入れると粗利が出る。
- (c) 同じ注文の粗利が、注文1件・売上の一覧・月の合計・分析で同じ。
- (d) 入金・確定・発送は、本文なしと空で 422。0で通る。422 の時は状態も値も変わらない。
- (e) 確定の時に `order_purchase_details` の行が無い形と有る形の両方。取り消してもう一度確定しても1行。
- (f) PayPal の手数料の通貨が違うと空。FedEx の金額なしは空で、0円でない。
- (g) `/costs` の権限・409 の3つ・監査記録・ほかの会社の注文は 404。
- (h) 1か月1,000件の発送済みの注文で、売上の一覧の計算が2秒以内。
- (i) 画面: 空の間は3つのボタンが押せない。0で押せる。請求書のある注文で二重の欄が出ない。

## 6. 禁止

- 設計と違う作りが要る時は、直さずに停止して `NEEDS_DECISION:` で終える。行番号の違いは記録して続ける。
- 見張りに止められたら、言い換えや別の道具で通さない。停止して `BLOCKED:` で終える。
- 移行を書かない。列を足さない。報酬の受け口（commissions）は触らない。
- PR を作らない。本番に接続しない。台帳（active-work.d）を commit しない。
- Bash に psql の語を書かない。ファイルの作成と変更は Read・Edit・Write だけで行う。1つの発言は600文字以内。

## 7. 手順

手順1 §2 から §5 を作る。サーバー側・画面の順に、区切りごとに commit する。

手順2 サーバー側の試験（PostgreSQL は依頼文の使い捨ての DB を使う）
    cd backend && .venv/bin/python -m pytest tests/test_order_sales_pg.py tests/test_order_flow_pg.py tests/test_order_costs_pg.py tests/test_paypal_invoice_flow_pg.py tests/test_order_financials.py tests/test_invoices.py tests/test_analytics.py -q --no-cov
    期待する出力: 失敗0件、PostgreSQL の試験が skipped でない

手順3 API の形を作り直す
    cd backend && ENVIRONMENT=test .venv/bin/python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd frontend && npm run generate:api-types
    期待する出力: 2つとも exit 0

手順4 画面の検査
    cd frontend && npx tsc --noEmit
    cd frontend && npm run lint
    cd frontend && npm run test:unit -- src/pages/orders src/pages/invoice-detail src/pages/sales src/components
    期待する出力: 3つとも失敗0件

手順5 §1 のファイルだけを commit する。文は Write でファイルに書き、1行目は `feat:` で始める。末尾は `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。

手順6 push
    cd "$(git rev-parse --show-toplevel)" && git push -u origin release/compensation-gross
    期待する出力: 枝の名前は `release/compensation-gross` のまま

## 8. 報告

受領確認: 最初に「カード2 を受領」と1行書く。最後に、変えたファイル・試験の数・直した今ある期待・カードと違った所を書き、最後の行を `DONE`・`BLOCKED:`・`NEEDS_DECISION:` のどれかにする。

END OF CARD
