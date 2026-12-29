---
mode: handoff
---

# カード 便2-API の A — 発行で注文を作る・取り置き・仕入れの確定・発送（サーバー側）

- 枝: `release/invoice-order-link-bin2-api`（main から新しく作る。カード B も同じ枝に重ねる）
- 設計（先に全部読む）: `docs/handoff/invoice-order-link/design.md` の §3、§4 の全部、§5、§6 の K1・K2・K5〜K10・K14 と「4-2」の行
- 目的: 請求書の発行で注文が自動でできる。会社の設定どおりに自社在庫を取り置き、入金・確定・発送・キャンセルまで1つの部品で動かす。
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 始める条件: 便2-DB と便2-DB2（`orders.trouble_reason`）が本番に入っていること（2026-12-29 に Opus が本番5社で確認済み）。
- 合流の条件（Opus が見る。実装役は待たない）: 権限2つ（`orders.confirm_purchase`・`orders.view_cost`）が、データ変更の手順で本番の一覧に足され、Opus が数え終えていること。試験では、この2つの権限の行を試験の準備で入れる。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる。
- この便の範囲: サーバー側だけ。PayPal の送付と取り消しはカード B。売上と分析の集計、払いを隠す権限はカード C。画面は便2-UI。返品の検品は便4。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける。どれもこのカードに入れた。

「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。行番号は `c9ae7b4c9` のもの。ずれは関数名で探し、記録して続ける。

## 0. 続きから始める（2026-12-29・2回目）

- 済んだ所: §2-1〜§2-4 の部品（`ff75db07ace12393197b3d82eb68a47a500de232`）と、試験の土台・試験 (a)〜(g)（`d400980e4958eeced5c3ba9ab635f8144df066bc`）。Opus が設計と照合し、食い違いは無かった。作り直さない。
- 残り: 手順3から後の全部。試験 (d) の「確定・数の増減・発送」のマスと、試験 (e) の残り2例（手持ち5・ほか3・q=5・a=2／手持ち2・ほか1 の発送）も手順3で足す。
- コードの書き方: アプリと試験のコードは Write と Edit の道具で書く。Bash のヒアドキュメントや1行の Python でファイルを書かない。前回はこれで見張りに止まった。Write や Edit も見張りに止められたら、そこで停止して原文を報告する。
- 手順3は小分けに push する。§2-5 と試験、§2-6 と試験の2回に分け、それぞれ commit して push する。
- 前の担当の質問への答え（Opus の設計判断）:
  - `order_purchase_details` の「金額」は、`purchase_amount` と `purchase_total` の両方。数量は `purchase_quantity`。`purchase_shipping`（仕入れの送料）は今のまま直せる。
  - 「請求書から作った注文」は、`orders.reservation_timing` が空でない注文。この列を書くのは order_flow だけ。`invoice_id` では見分けない（手作りの古い注文にも入りうる）。見分ける関数は order_flow に1つだけ置き、全部の受け口がそれを使う。
- 試験で前の部品に誤りが見つかったら、設計に合わせて直し、報告に書く。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル | すること |
|---|---|
| `backend/app/services/order_flow.py`（新規） | 注文の状態と在庫を動かす唯一の部品 |
| `backend/app/services/inventory_reservation.py` | 取り置きの部品を2つに分ける。発送の決まりを D31 にする |
| `backend/app/services/item_sources.py` | 仕入れ中の確かめに使う入口を足す（D33・D53・D54） |
| `backend/app/services/invoice_totals.py` | 行の円の額の部品（D34） |
| `backend/app/routers/invoices.py` | 発行・入金・取り消し・入金の確認が order_flow を呼ぶ |
| `backend/app/routers/integrations.py` | 入金の2つの入口と、動作試験の請求書が order_flow を呼ぶ |
| `backend/app/routers/orders.py`・`backend/app/schemas/order.py` | 手入力の受け口を閉じる、新しい受け口、返す項目 |
| `backend/app/routers/order_purchase_details.py` | D30、仕入元ごとの履歴の出どころ |
| `backend/app/routers/order_shipping_details.py` | 請求書から作った注文では、追加と削除を断る |
| `backend/app/routers/own_inventory.py`・`backend/app/schemas/own_inventory.py` | D46・D57、消せない時の理由 |
| `backend/app/routers/inventory_settings.py`・`backend/app/schemas/inventory_settings.py` | 取り置きのタイミングの設定 |
| `backend/app/routers/products.py` | 商品を消す前の確かめ（D48） |
| `backend/app/routers/companies.py` | 会社の統合の順を、請求書→注文にする |
| `backend/app/realtime/topics.py`・`frontend/src/lib/realtime/topics.ts` | 新しい書き込みの受け口の登録 |
| `frontend/src/lib/apiErrorReason.ts`・`frontend/src/lib/apiErrorReason.test.ts`・`frontend/src/locales/ja.json`・`frontend/src/locales/en.json` | 理由コードの文だけ |
| `scripts/qa/cleanup-smoke-data.sh` | 見本を消す順（返品→割り当て→注文→請求書→見積→在庫） |
| `backend/tests/test_order_flow_pg.py`・`backend/tests/test_order_flow_entrypoints.py`（新規） | §3 の試験 |
| `backend/tests/test_item_candidates_pg.py` と、同じ移行の不足で落ちる今の試験の土台 | 土台が流す移行の一覧に `20261229_110000_add_order_item_allocations.sql` と、要れば `20261229_120000_add_orders_trouble_reason.sql` を足す分だけ。試験の判定は変えない |
| `backend/tests/conftest.py` | SQLite の表に、足りない列と表を足す分だけ |
| `backend/tests/test_api_error_reason_sync.py`・`backend/tests/test_shared_db_cleanup_lock_guard.py`・`backend/tests/test_realtime_topics.py` | 新しい理由コード・後片付け・受け口の登録の分だけ |
| 閉じた受け口を使っている今の試験（`test_orders.py`・`test_order_items_ben2.py`・`test_order_purchase_details.py`・`test_order_shipping_details.py`・`test_order_financials.py`・`test_order_commissions.py`・`test_invoices.py`・`test_analytics.py`・`test_dashboard.py`・`test_customer_conversion.py`・`test_customer_conversion_pg.py`・`test_get_access_audit.py`・`test_security.py`・`test_txn_backbone_constraints.py`・`helpers_txn.py`・`test_own_inventory` で始まるもの） | 注文を受け口で作っていた準備を、行を直接入れる形に替える。確かめている中身は減らさない |
| `frontend/api-contract/openapi.json` と、`npm run generate:api-types` が作り直す型 | 道具で作り直す。手で書かない |

## 2. 変更

### 2-1. order_flow の決まり

- 置き場は `backend/app/services/order_flow.py`。自分では commit も rollback もしない。呼ぶ側が commit し、そのあと会社を付け直す（ADR-072）。
- 断る時は `OrderFlowError(code, http_status, detail)` を投げる。受け口がこれを `HTTPException` に替える。文は §2-10 の表。
- `orders.status`・`orders.paid_at`・`order_shipping_details.shipped_at`・`order_item_allocations` の書き換えは、この部品だけが行う。
- 鍵の順は、請求書→注文→自社在庫（番号の小さい順）→割り当て。自社在庫は、使う行の番号を先に全部集めて並べ、`ORDER BY id FOR UPDATE` の1文で取る。鍵を取った後の値で計算する。
- 状態の変更は `WHERE id = :id AND status = :今の状態` を付け、0件なら `order_status_changed` で断る。
- 記録（監査）には、注文の番号・前後の状態・件数だけを書く。仕入元名・払い・備考・理由の本文は書かない。

### 2-2. 発行で注文を作る（D1・D2・D3・D32・D33・D34、設計 3-3）

`create_order_from_invoice(db, tenant_id, invoice_id, *, actor_user_id, reserve=True)`

- 呼ぶ場所は2つ。`issue_invoice` の状態の更新が1件だった直後と、動作試験の請求書を入れた直後。どちらも監査と commit の前。
- 注文の値は設計 3-3 の表のとおり。注文番号は `ORD-` ＋請求書番号。状態は `awaiting_payment` を必ず書く（列の初めの値は古い値なので使わない）。
- `reservation_timing` は、その時の会社の設定を写す。行が無い会社は `on_issue`。
- 商品行は `invoice_items` 1行につき1行。割り当ては `invoice_item_sources` 1行につき1行。
- 入れた商品行の数が、請求書の商品行の数と違えば `order_item_count_mismatch` で断る。発行ごと取り消される。
- `order_shipping_details` を1行入れる。宛先は `ship_to_snapshot` から写す。空なら宛先が空の行を入れる。
- `on_issue` の会社では、自社の割り当てを全部取り置く。足りなければ `order_stock_short` で断る。`detail` に商品名・要る数・残りの数を入れる。
- 同じ自社在庫を複数の商品行で使う時は、合計で足りるかを見る。
- 請求書が既に入金済みなら、状態を `sourcing` にし、`paid_at` を写す。`reserve=False` の時は取り置かない（D27）。この引数を使う受け口は作らない。
- 同じ請求書から2件目を作ろうとしたら、一意の守りに当たる前に `order_already_exists` で断る。
- 会社・連絡先・合計・通貨・送料は請求書の値を使う。注文の備考は空にする。請求書の社内用の備考を写さない。

### 2-3. 入金（D28・D41、設計 4-3 の「入金」）

`mark_invoice_paid(db, tenant_id, invoice_id, *, actor_user_id, via, paid_at)`

- 今ある4つの入口（`pay_invoice`・`confirm_paypal_payment`・`paypal_return`・`_handle_invoice_paid`）の、請求書と注文の更新をこの部品に寄せる。
- 請求書は状態の条件つきで更新する。1件だった時だけ注文へ進む。0件なら `False` を返し、二重に動かさない。
- 注文は `awaiting_payment` → `sourcing`。`paid_at` に請求書と同じ時刻を入れる。
- `on_payment` の会社では、取れる分だけ取り置く。足りなくても入金は断らない。
- 取り消し済みの請求書は入金済みにしない。
- `promote_lead_if_customer` は今の `via` の値のまま、今と同じ順で呼ぶ。
- 注文の無い請求書（この便の前に発行したもの）は、請求書だけを入金済みにする。

### 2-4. 取り消しとキャンセル（D14・D15・D16・D41・D45）

- `cancel_order(db, tenant_id, order_id, *, actor_user_id)` は、発送していない注文だけをキャンセルにする。取り置きを全部戻す。戻す数は `reserved_qty` から決める。
- `void_invoice` は請求書の行の鍵を取ってから状態を見る。発行済み・期限切れなら、請求書と注文を同じ取引で取り消す。入金済みは今のまま断る。
- `POST /orders/{order_id}/cancel` を足す。支払い待ちの注文なら請求書も取り消す。この時は `orders.update` と `invoices.void` の両方が要る。片方しか無ければ403。`require_permission` に鍵を2つ渡すと、どちらか1つで通ってしまう（`backend/app/auth/dependencies.py:637`）。入口は `orders.update` だけを求め、`invoices.void` は注文の状態を読んだ後に `load_user_permissions` で確かめる。入金済みなら `orders.update` だけでよく、請求書は入金済みのまま残す。返金は別の記録にする。
- `[VOID]` を付ける今の番号の決まりは変えない。注文番号は変えない。
- PayPal の請求番号が入っている請求書の取り消しはカード B で足す。A では今の動きのまま残し、関数の頭に「B で足す」と注記する。

### 2-5. 仕入れ中（D4〜D6・D9・D10・D12・D13・D33・D53・D54、設計 4-3）

- `GET /orders/{order_id}/allocations`（`orders.view`）は、商品行ごとに次を返す。

| 項目 | 値 |
|---|---|
| `order_item_id`・`product_id`・`product_name`・`condition`・`unit`・`bundle_size`・`quantity` | 商品行の値 |
| `unit_price`・`currency`・`exchange_rate` | 請求の単価と、発行した時の為替 |
| `billed_jpy` | 行の円の額（D34 の部品で切り捨て）。為替が無ければ null |
| `allocations` | `id`・`source_kind`・`supplier_id`・`own_inventory_id`・`source_name`・`quantity`・`unit_cost`・`subtotal`・`unit`・`bundle_size`・`feed_row_id`・`feed_posted_at`・`reserved_qty`・`shipped_qty`・`confirmed_at`・`short_qty` |
| `cost_jpy` | 小計の合計。1つでも払いが空なら null |
| `profit_jpy` | 請求−小計の合計。どちらかが null なら null。保存しない |
| `allocated_qty` | 割り当ての数の合計 |

- `short_qty` は、取り置く設定の会社で、割り当ての数から取り置いた数と残りの数を引いて足りない分。
- 名前を隠す会社では、`load_supplier_name_settings(...)[1]` に従い `source_name`・`supplier_id`・`own_inventory_id`・`feed_row_id` を null にする（D39・D40）。
- `PUT /orders/{order_id}/items/{order_item_id}/allocations`（`orders.confirm_purchase`）は、その商品行の割り当てを全部入れ替える。残す行は `id` を送り、番号を変えない。
- 確かめは `item_sources.py` の今の部品を使う。足す・選び直す・数を増やす時は D33 と D53 の確かめをする。減らす・払いだけ直す時は省く。番号で選ぶ仕入元は、その会社から見える有効なものだけにする。
- 商品行の数を超える割り当ては `item_source_total_over` で断る。足りないのは保存してよい。
- 取り置きの増減は設計 4-3 の表のとおり。減らす時に戻す数は `max(0, a − 新しい数)`。外す時は a を全部戻す。
- `POST /orders/{order_id}/purchase/confirm`（`orders.confirm_purchase`）は、全部の商品行で数が一致し、払いが全部入っている時だけ通す。`confirmed_at` と `confirmed_by` を入れ、状態を `awaiting_shipping` にする。払い0円は「入っている」と数える。
- `none` の会社で残りが足りない時は、確定は通し、返事の `warnings` に商品名と足りない数を入れる。
- `POST /orders/{order_id}/purchase/unconfirm`（`orders.confirm_purchase`）は、発送前の `awaiting_shipping` だけ。`confirmed_at` と `confirmed_by` を空にする。`on_purchase` の会社だけ取り置きを全部戻す。
- 今ある `PATCH /orders/{order_id}/purchase/status` は、請求書から作った注文では確定の道に使えない。`order_use_purchase_confirm` で断る。詳細行が無くても404にしない（D30）。
- `order_purchase_details` の仕入元名・金額・数量は、請求書から作った注文では受け取らない。送られたら `order_value_from_invoice` で断る。仕入れ日・取引番号などは今のまま直せる。
- `GET /purchase/by-supplier` は、請求書から作った注文では割り当てから読む。それ以外の注文は今のまま。1つの注文が2重に出ないようにする。

### 2-6. 発送とトラブル（D16・D18・D31、設計 4-2）

- `POST /orders/{order_id}/ship`（`orders.update`）を足す。条件は `awaiting_shipping`・入金済み・確定済み・追跡番号あり。追跡番号は `order_shipping_details` の値を読む。本文で受け取った時はそこへ書いてから進む。
- 自社の割り当てごとに、手持ち −q、引当済み −a、`reserved_qty`=0、`shipped_qty`=q。
- 発送の後の手持ちが、残る引当済みの合計を下回るなら `order_ship_stock_short` で断る。
- `shipped_at` を書いてよいのはこの受け口だけにする。`order_shipping_details` の追加と変更の受け口からは `shipped_at` を外す。`backend/app/routers/shipping.py` は今の UPDATE が `shipped_at` を書いていないので触らない。
- 請求書から作った注文では、`order_shipping_details` の追加と削除を `order_shipping_row_fixed` で断る。
- `POST /orders/{order_id}/trouble`（`orders.update`）は、理由を必ず受け取り `orders.trouble_reason` に入れる。前後の空白・タブ・改行・全角空白を落としてから、1〜1000字かを見る。空なら422。DB の守りは半角の空白しか落とさないので、受け口で断る。在庫は動かさない。
- `POST /orders/{order_id}/trouble/resolve`（`orders.update`）は、事実の時刻から戻す先を決める。`shipped_at` があれば `completed`、全部の割り当てに `confirmed_at` があれば `awaiting_shipping`、ほかは `sourcing`。理由は消さない。

### 2-7. 手入力の受け口を閉じる（D17・D28・D29）

- `POST /orders`・`DELETE /orders/{order_id}`・`POST /orders/{order_id}/items`・`PATCH /orders/{order_id}/paid` は消さずに残し、どれも409で断る。文は §2-10。権限の確かめは今のまま先に行う。
- `PATCH /orders/{order_id}` は、備考と送り先の担当に要る項目だけを受け取る。`OrderUpdate` から `invoice_id`・`order_number`・`total_amount`・`currency`・`status`・送料を外す。外した項目が送られたら422。
- 注文の一覧と1件の返事に `invoice_id`・`invoice_number`・`reservation_timing`・`trouble_reason`・`shipped_at` を足す。商品行に `bundle_size`・`invoice_item_id` を足す。
- 会社の統合（`backend/app/routers/companies.py` の `merge` の中）は、付け替えの順を請求書→注文→見積にする。

### 2-8. 自社在庫のページ（D46・D57）

- 一覧と1件の返事に `order_reserved_qty`（終わっていない注文の `reserved_qty` の合計）と `manual_reserved_qty`（引当済みから引いた残り）を足す。一覧は1文でまとめて引き、行ごとに読みに行かない。
- 「取り置き解除」は `manual_reserved_qty` まで。「発送」も同じ。超えたら `own_inventory_reserved_by_order` で断る。
- 発送もキャンセルもしていない注文の割り当てがある行は、単位・まとめの数・状態の書き換えを `own_inventory_used_by_order` で断る。`reserved_qty` が0でも断る。単価・備考・手持ちは今のまま直せる。確かめは行の鍵を取った後、状態の照合の前に置く。
- 消す時の `IntegrityError` は、`item_sources_own_inventory_fkey` に加えて `order_item_allocations_own_inventory_fkey` と `order_item_returns_restock_fkey` も `own_inventory_in_use` にする。守りの名前は移行のファイルで確かめる。

### 2-9. 設定と、ほかの守り

- `GET` と `PUT /inventory/item-source-settings` に `reservation_timing` を足す。値は `on_issue`・`on_payment`・`on_purchase`・`none`。送られなかった項目は変えない。変えた設定は、次に作る注文から効く。
- `backend/app/routers/products.py` の `_DOWNSTREAM_TABLES_TO_CHECK` に `order_items` と `own_inventory` を足す（D48）。
- 在庫が動く受け口は `TOPIC_OWN_INVENTORY`・`SCOPE_TENANT` へ登録する。対象は、発行・入金の確認・入金・取り消し・注文のキャンセル・割り当ての入れ替え・確定・確定の取り消し・発送。画面側の `topics.ts` と同じ集合にする。
- 裏から届く入金（`_handle_invoice_paid`・`paypal_return`）は登録表に載らない道なので、commit と会社の付け直しの後に、同じ合図を送る今の部品を直接呼ぶ。会社の番号は請求書から決まったものを使う。

### 2-10. 断る時の文

画面側の文は `ja.json` と `en.json` に足し、`apiErrorReason.ts` に対応を足す。

| 合言葉 | HTTP | 文 |
|---|---|---|
| `order_status_changed` | 409 | ほかの人が先に状態を変えました。画面を開き直してください。 |
| `order_status_not_allowed` | 409 | 今の状態では、この操作はできません。画面を開き直して確認してください。 |
| `order_already_exists` | 409 | この請求書の注文は、もうできています。 |
| `order_item_count_mismatch` | 409 | 商品の数が合わないため、発行を止めました。もう一度開いて確かめてください。 |
| `order_stock_short` | 409 | 自社在庫が足りません。数を減らすか、ほかの仕入元を選んでください。 |
| `order_allocation_qty_mismatch` | 409 | 仕入元の数の合計が、注文の数と合っていません。 |
| `order_allocation_cost_missing` | 409 | 払いが入っていない仕入元があります。 |
| `order_allocation_confirmed` | 409 | 仕入れを確定した後は変えられません。先に確定を取り消してください。 |
| `order_tracking_missing` | 409 | 追跡番号を入れてから、発送を記録してください。 |
| `order_ship_stock_short` | 409 | 手持ちが足りないため、発送を記録できません。在庫の数を確認してください。 |
| `order_create_by_invoice` | 409 | 注文は、請求書を発行すると自動でできます。 |
| `order_delete_use_cancel` | 409 | 注文は消せません。キャンセルを使ってください。 |
| `order_pay_by_invoice` | 409 | 入金は、請求書の画面で記録してください。 |
| `order_value_from_invoice` | 409 | この値は請求書と仕入元から決まるため、ここでは変えられません。 |
| `order_use_purchase_confirm` | 409 | 仕入れ中の画面で、仕入元を確定してください。 |
| `order_shipping_row_fixed` | 409 | 送り先の行は、請求書から自動でできます。 |
| `own_inventory_reserved_by_order` | 409 | 注文が取り置いている分は、ここでは動かせません。注文の画面で変えてください。 |
| `own_inventory_used_by_order` | 409 | 終わっていない注文で使っているため、単位・まとめの数・状態は変えられません。 |

## 3. 試験（使い捨ての PostgreSQL で、受け口を通して書く）

`backend/tests/test_order_flow_pg.py` に書く。後片付けで public の行を消す時は、`test_shared_db_cleanup_lock_guard.py` の表へ登録する。

- (a) K1: 発行1件に注文1件。下書きは0件。同じ請求書を2つの接続から同時に発行しても1件。商品行の途中で失敗させたら、請求書は下書きのまま、注文も取り置きも0件。
- (b) K1: 見積の作成→承認→請求書→発行を、`tenant.py` で新しく作った会社でも通す。
- (c) K2: 注文の会社・連絡先・合計・通貨・送料・商品行の全項目・割り当ての全項目を、請求書と1つずつ比べる。
- (d) K5・K6: 設計 4-3 の表のすべてのマスを、4つの設定で、手持ち・引当済み・`reserved_qty`・`shipped_qty` の数で確かめる。
- (e) 設計 §6 の K5・K6 の行にある例を全部。手持ち5・ほか3・q=5・a=2 の例、手持ち2・ほか1 の発送の例、入金済みで `reserve=False` の例を含む。PayPal の例はカード B。
- (f) K7: 最後の1個を2つの接続から同時に発行する。50回。通るのは毎回1件、もう1件は `order_stock_short`。商品2つを逆の順に並べた場合も50回。500 と待ち合いの失敗は0回。
- (g) 入金と取り消しを同時に送る試験を20回。どちらが先でも、請求書と注文の状態がそろい、引当済みの合計が合う。
- (h) K8: 円と外貨、黒字・赤字・0円・払いが空・為替が空。設計 D34 の例（9,077円）。
- (i) K9: 数が合わない、払いが空、支払い待ち、トラブル中の確定が断られ、行が変わらない。
- (j) K10: 発行の時に選んだ仕入元が `invoice_item_sources` に残り、確定した仕入元が `order_item_allocations` に残る。仕入れ中で変えても請求書の控えは変わらない。
- (k) D53・D54: 設計 §6 の「K9・K10・K12」の行のうち、返品を除く例を全部。
- (l) K14: 他社の仕入元、別の商品と別の状態の自社在庫、別の商品の在庫表の行、他社の注文の番号を送り、全部断られる。権限の無い人は403。
- (m) 4-2: 6つの状態と、全部の操作の組み合わせを表で回す。設計の表に無い移りは全部断られ、行が変わらない。トラブルの理由は、半角空白・タブ・改行・全角空白だけの4例と1001字が422、前後に空白が付いた理由は落として入る。
- (n) §2-7 の閉じた受け口4つと、`PATCH` で外した項目が断られる。
- (o) D57・D46: 使用中の行の3項目の書き換えが断られる。取り置き0でも断られる。解除と発送は手での分まで。
- (p) 取り置きのずれ: (a)〜(o) の終わりごとに、自社在庫の行ごとに「引当済み − 注文の `reserved_qty` の合計」が、始めに入れた手での分と同じ。

`backend/tests/test_order_flow_entrypoints.py` に、書き方の見張りを置く。

- (q) `backend/app` の中で、注文の状態と `paid_at`・`shipped_at`・`order_item_allocations` を書き換える文があるファイルは `order_flow.py` だけ。
- (r) 請求書を発行済みか入金済みにする文がある関数は、どれも `order_flow` の部品を呼ぶ。
- (s) 見張りが本当に効くことを、わざと外した短い例を渡して落ちることで確かめる。

次の3つは、一時的に外すと試験が落ちることを手元で確かめ、戻してから報告に書く: 自社在庫の番号順の並べ替え、状態の条件つき更新、`max(0, a − 新しい数)`。

## 4. 停止条件と禁止

- 始める前に、main の `backend/app/services/tenant.py` に `order_item_allocations` と `trouble_reason` があるかを見る。無ければ `BLOCKED:` で止まる。
- カードに無い変更が要ると分かったら `NEEDS_DECISION:` で止まる。推測で広げない。
- 移行のファイルと画面は触らない。§1 の locales と理由コードだけが例外。
- 仕入元名・払い・社内用の備考・トラブルの理由を、ログと監査に書かない。
- PR の作成、main の取り込み、本番への接続、台帳の commit をしない。
- Bash に psql の語を書かない（検索の文字にも）。git は1命令ずつ。commit の文はファイルに書いて `git commit -F` で渡す。
- 途中の報告は600字以内。長い出力はファイルに置く。

## 5. 手順

- 手順1: 始める条件を §4 のとおり確かめる。
- 手順2: §2-1〜§2-4 と、試験 (a)〜(g) を作る。ここで1回 commit して push する。
- 手順3: §2-5〜§2-6 と、試験 (h)〜(m) を作る。ここで1回 commit して push する。
- 手順4: §2-7〜§2-10 と、試験 (n)〜(s) を作る。
- 手順5: 使い捨ての PostgreSQL を用意する。`.github/workflows/test.yml` を Read で開き「Create non-superuser role for RLS tests」と同じ形にする。`GITHUB_ACTIONS=true`・`ENVIRONMENT=test`・`RLS_ADMIN_DATABASE_URL`・`RLS_TEST_DATABASE_URL` と、`PGHOST`・`PGPORT`・`PGUSER`・`PGPASSWORD` を渡す。
- 手順6: 新しい試験と、関係する今の試験を流す。

  cd 作業場所/backend && python -m pytest tests -q -k "txn or permission or order or invoice or quote or inventory or purchase or shipping or integrations or analytics or dashboard or products or companies or realtime or archive or customer_conversion or api_error_reason or cleanup_lock or security or get_access"

- 手順7: 型を作り直す。

  cd 作業場所/backend && python -m tools.export_openapi ../frontend/api-contract/openapi.json

  cd 作業場所/frontend && npm ci

  cd 作業場所/frontend && npm run generate:api-types

- 手順8: 画面側の検査を流す。

  cd 作業場所/frontend && npx tsc --noEmit

  cd 作業場所/frontend && npm run check:all

  cd 作業場所/frontend && npx vitest run src/lib/apiErrorReason.test.ts

- 手順9: commit して push する。

## 6. 報告

1行目は「受領確認: カード 便2-API の A」。続けて `DONE`・`BLOCKED:`・`NEEDS_DECISION:` のどれか。
書くこと: HEAD の番号、変えたファイルの一覧、試験の合格数と skip の数と理由、外すと落ちることを確かめた3つの結果、直した今の試験と理由、行番号のずれ、確かめていないこと。

END OF CARD
