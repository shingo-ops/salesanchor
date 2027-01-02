# recon: 返品の検品と、返金・返送の記録

起点: origin/main `a7f98e1fc`（2027-01-02 に、報酬の変更の合流後に読み直した）。読んだ人: Opus。設計: [design.md](design.md)

## 1. 今の動き（観測した事実）
- 返品の検品の表 `order_item_returns` はある。読み書きするコードは無い（`backend/app/services/tenant.py:1236`）。
- 返金の表 `order_refunds` と、返送の表 `order_return_shipments`・`order_return_shipment_items` もある。使うコードは無い（`backend/app/services/tenant.py:2276`・`backend/app/services/tenant.py:2296`）。
- 返金と返送料は、今は注文の費用の2欄 `refund_amount`・`return_fee` に手で入れる（`frontend/src/components/OrderFinancialPanel.tsx:93`・`backend/app/routers/order_financials.py:81`）。いつ返金したかは残らない。
- トラブルの印は、自由に書いた理由だけを残す。在庫は動かさない（`backend/app/services/order_flow.py:738` の `ship_order`、`:801` の `mark_trouble`、`:815` の `resolve_trouble`）。受け口は `backend/app/routers/orders.py:613` から。
- 受注の一覧のトラブルの行には、仕入れ・解決・取り消し（未発送だけ）の操作がある（`frontend/src/pages/orders/OrdersTable.tsx:110`）。

## 2. 在庫の部品
- 取り置き・取り置きの解除・発送で減らす部品はある（`backend/app/services/inventory_reservation.py:20`・`backend/app/services/inventory_reservation.py:91`・`backend/app/services/inventory_reservation.py:123`）。**手持ちを増やす部品は無い。**
- 自社在庫は 会社・商品・状態・単位・まとめの数 の組で1行に決まる（`backend/app/services/tenant.py:1102`）。
- 返品の記録が指す自社在庫の行は消せない（`backend/app/routers/own_inventory.py:501`）。

## 3. お金の計算
- 売上と粗利を計算する場所は1つだけ（`backend/app/services/order_sales.py:8`）。月は発送を記録した日本時間の日で決まる（`backend/app/services/order_sales.py:482`）。
- 返金と返送料は、発送した月の費用として引かれる（`backend/app/services/order_sales.py:50`）。後から入れると、過去の月の数字が変わる。
- 在庫へ戻した品の仕入れ代金を、元の注文から引く処理は無い。このまま在庫へ戻すと、同じ仕入れ代金が「元の注文」と「次に売った注文」の2回引かれる。
- PR #6158（合流済み）で、割り当ての小計を注文ごとに読む場所と、消費税の還付の計算が入った（`backend/app/services/order_sales.py:335`）。作業の報酬も粗利から引かれる（`backend/app/services/order_sales.py:419`）。
- 報酬は、発送した月の粗利をこの部品から読む（`backend/app/services/compensation.py:241`）。

## 4. 本番の数（読み取りだけ・2027-01-02）
- 注文の費用の表は5社とも 0 件。返金・返送料の手入力も 0 件。移す値は無い。
- 注文はテナント001の見本4件だけ。ほかの4社は 0 件。

## 5. 前の決まりと ADR
- ADR-1098（`docs/adr/ADR-1098-invoice-order-allocation-link.md`）: 注文と仕入元の割り当て。返品は検品した人が選んで自社在庫へ戻す。
- 前の設計 `docs/handoff/invoice-order-link/design.md:43`（未選択では戻らない）・`docs/handoff/invoice-order-link/design.md:86`（検品できるのは発送済みだけ）・`docs/handoff/invoice-order-link/design.md:266`（まとめ売りの一部の返品は便4で決める）・`docs/handoff/invoice-order-link/design.md:268`（戻し先の行の探し方）。
- ADR-105（`docs/adr/ADR-105-sa-trouble-refund.md`）: トラブルの理由5つ、対応方法5つ。
- ADR-1102（`docs/adr/ADR-1102-compensation-and-gross-profit.md`・Proposed）: 返金と返送料は粗利から引く。
- ADR-1027: 値段は1単位あたり。まとめの数は条件として持つ。ADR-151: 日付は日本時間。ADR-027: 画面の文は辞書から。ADR-067・ADR-144: 見た目と部品は金型。

## 6. 使える金型
- 窓・単一選択・プルダウン・文字欄・表・札のほか、打って探して選ぶ欄 `AsyncCombobox` がある。トラブル等の窓の形は `frontend/src/pages/orders/OrderActionModals.tsx`（二重送信を止める印つき）。

## 7. 確かめていないこと
- 値引きだけの返金の申告の扱い（税理士に確かめる）。
