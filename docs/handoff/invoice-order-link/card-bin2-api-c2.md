---
mode: handoff
---

# カード 便2-API の c2 — 注文1件ごとの仕入れ情報でも払いを隠し、カード C の残りをそろえる

- 枝: `release/invoice-order-link-bin2-api`（カード C の上に重ねる。新しい枝は作らない）
- 設計（先に読む）: `docs/handoff/invoice-order-link/design.md` の §4-4 と D65・D66
- 目的: 払いを見る権限の無い人に、払いが返る受け口を0にする。注文1件の売上と、売上の一覧の数字を同じにする。
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 始める条件: カード C の実装が同じ枝に push され、Opus が中身を見終えていること。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる。
- なぜ要るか: カード C の §2-4 の表に、設計側が次の受け口を入れ忘れた。§2-2 の「入金前なら空」は、入金日で数えていた頃の決まりの直し残しだった。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける。どれもこのカードに入れた。

「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。行番号は書いていない。関数名で探す。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル | すること |
|---|---|
| `backend/app/routers/order_purchase_details.py` | §2-1・§2-2 |
| `backend/app/schemas/order_purchase_detail.py` | 送料込みの合計を空にできる型にする（§2-1） |
| `backend/app/routers/order_financials.py` | §2-3・§2-4 |
| `backend/app/services/order_sales.py` | §2-4 |
| `backend/app/routers/analytics.py` | §2-5 の古い説明の行だけ |
| `backend/tests/test_order_sales_pg.py` | §3 の試験 |
| `backend/tests/test_order_purchase_details.py`・`backend/tests/test_order_financials.py`・`backend/tests/test_order_flow_pg.py` | §2 の変更で変わる分だけ。確かめている中身は減らさない |
| `backend/tests/test_orders.py` | §2-6 の試験1件だけ |
| `docs/handoff/invoice-order-link/report-bin2-api-c2.md` | §6 の報告（新規） |
| `frontend/api-contract/openapi.json` と、`npm run generate:api-types` が作り直す型 | 道具で作り直す |

表に無いファイルを直さないと通らない時は、直さずに `NEEDS_DECISION:` で止まる。

## 2. 変更

### 2-1. 注文1件ごとの仕入れ情報を返す時に、払いを隠す

- 対象は、`order_purchase_details.py` の `_build_response` を使う4つの受け口（読み取り・新規・変更・状態の変更）。
- `can_view_cost` が偽の人には、`purchase_amount`・`purchase_total`・`purchase_shipping`・`total_with_shipping` を空（null）で返す。ほかの項目は今のまま返す。
- `OrderPurchaseDetailResponse.total_with_shipping` は空を許す型にする。今の `_fill_derived` は、値が空だと 0 を計算して入れる。キーが無い時だけ計算する形に直す。隠した値が 0 に戻ってはいけない。
- `can_view_cost` は受け口の側で、`commit` より前に呼ぶ。隠す処理は1か所にまとめ、4つの受け口で同じ物を使う。

### 2-2. 払いを書く・消す・並べ替える時に、払いを見る権限を求める

- 新規（`POST /orders/{order_id}/purchase`）と変更（`PATCH /orders/{order_id}/purchase`）: 送られた項目に `purchase_amount`・`purchase_total`・`purchase_shipping` のどれかがあり、`can_view_cost` が偽なら 403。空（null）を送った時も 403。見えない払いを、空で上書きさせないため。どれも送っていなければ、今までどおり通す。
- 削除（`DELETE /orders/{order_id}/purchase`）: `require_permission("orders.view_cost")` を、今の権限とは別にもう1つ付ける。
- 仕入元ごとの履歴（`GET /purchase/by-supplier`）: `can_view_cost` が偽の人が `sort_by=purchase_total` を送ったら 403。並び順から払いの大小が分かるため。
- 403 の文は、`require_permission` が返す形と同じにする（`backend/app/auth/dependencies.py` の `checker` の文。鍵は `orders.view_cost`）。新しい文は作らない。
- 新規と変更で断る順番は、404（注文が無い）→ 403 → 409（請求書から作った注文）。

### 2-3. 注文1件の売上を、売上の一覧と同じ決まりにする

- `order_financials.py` の `_build_response` は、請求書のある注文の売上・仕入れ・粗利を「入金済みか」で出し分けている。これを「発送を記録したか」（`OrderSale.shipped`）に変える。発送前は3つとも空。
- 関数の説明の「入金前は3つとも空」も「発送前は3つとも空」に直す。

### 2-4. 請求書から作った注文かの見分けを1つにする

- `order_sales.py` の `build_order_sale` と `order_financials.py` の `_build_response` は、`reservation_timing` が空でないかを直接見ている。どちらも `order_flow.is_invoice_order` を呼ぶ形にする。
- 読み込みの順番が輪になって動かない時は、直さずに `NEEDS_DECISION:` で止まる。SQL の文の中の `reservation_timing IS NULL` はそのままでよい。

### 2-5. 古い説明を消す

- `analytics.py` の `revenue_summary` にある「新規顧客: 当月に初めて発注した company」と「order_scope_join は mine の場合のみ適用」の2行を消す。今の計算と合っていない。

### 2-6. カード C で残った試験1件を直す

- `test_orders.py` の `test_sales_orders_aggregates_financial` が 403 で落ちている（全部の試験で落ちたのはこの1件だけ）。カード C の表に、設計側がこのファイルを入れ忘れた。
- 直してよいのは準備と権限だけ。模擬の権限に `orders.view_cost` を足し、請求書・商品行・割り当て・発送を記録した日をそろえる。手本は `test_order_financials.py` の `_with_view_cost` と `_ship_with_invoice`。
- 期待値（売上 1000・仕入れ 400・粗利 600・率 0.6）は変えない。同じファイルのほかの試験も変えない。権限を足すのはこの試験だけにする。

## 3. 試験（`test_order_sales_pg.py` に足す）

- (m) 払いを見る権限の無い人が、注文1件ごとの仕入れ情報を読む。4つの項目が全部空で、払いの数字が返事の文のどこにも無い。仕入元名・数・メモは返る。`total_with_shipping` が 0 でなく空であることも見る。
- (m2) 同じ人の変更（金額を送らない）と状態の変更の返事でも、4つの項目が空。
- (m3) 同じ人が金額の3項目のどれか1つを送ると 403。値がある時と null の時の両方。DB の払いは変わらない。
- (m4) 同じ人の削除は 403 で、行が残る。`orders.view_cost` だけの人も 403。
- (m5) 同じ人の `sort_by=purchase_total` は 403。`sort_by=created_at` は 200。
- (m6) `orders.view_cost` も持つ人には、読み取りで数字が返り、変更・削除・並べ替えが通る。
- (n) 入金済みで発送前の注文は、注文1件の売上でも売上・仕入れ・粗利が空。発送を記録した後は、売上の一覧の行と1円も違わない。
- 今ある試験 (i) の読み取りの一覧にも、注文1件ごとの仕入れ情報を足す。
- (o) 守りの試験: 応答の型に払いか利益の項目を持つ受け口を、アプリの受け口の一覧から自動で集める（入れ子の型の中も見る）。集めた受け口は、試験に書いた「隠すことを確かめた一覧」か「隠さなくてよい一覧（理由つき）」のどちらかに入っていなければ落ちる。項目名は `purchase_amount`・`purchase_total`・`purchase_shipping`・`total_with_shipping`・`purchase_cost`・`cost_total`・`cost_jpy`・`unit_cost`・`subtotal`・`gross_profit`・`gross_margin`・`profit_jpy`。型の無い受け口は集められないので、注文に関わる物の数と場所を報告に書く。
- 「隠さなくてよい一覧」に入れてよいのは、在庫表・自社在庫・見積・請求書の受け口（設計 §4-4 の表で、今の権限のままと決めた画面）と、次の5つだけ。それ以外で隠していない受け口が見つかったら、§5 で止まる。

| 受け口 | 一覧に書く理由 |
|---|---|
| `GET /purchase-orders/{po_id}` と `POST /purchase-orders` | 発注書は今は使わない（画面なし・本番0件）。使い始める便で `orders.view_cost` を付ける（設計 D67） |
| `GET /orders/{order_id}/items` と `POST /orders/{order_id}/items` | `subtotal` は売る値段の小計で、払いではない |
| `GET /tcg/analysis-dashboard/llm-usage` | `cost_jpy` は AI の利用料で、注文の払いではない |

- `purchase_orders.py` は直さない。

(m) から (n) は、直す前のコードで落ちることを先に確かめてから、直して通す。

## 4. 手順

手順1 — 枝の先頭と、カード C の実装が入っていることを確かめる。

    cd 作業場所 && git status -sb
    cd 作業場所 && git log --oneline -12

手順2 — §3 の試験を書き、落ちることを見る。

手順3 — §2-1 から §2-5 の順に直す。

手順4 — 型を作り直す。

    cd 作業場所/frontend && npm run generate:api-types

手順5 — 関わる試験を流す。skip が0件であることも見る。

    cd 作業場所/backend && python -m pytest tests/test_order_sales_pg.py tests/test_order_purchase_details.py tests/test_order_financials.py tests/test_order_flow_pg.py tests/test_orders.py -q -rs

手順6 — サーバーの全部の試験を流す。

    cd 作業場所/backend && python -m pytest -q -rs

手順7 — 画面の型を確かめる。

    cd 作業場所/frontend && npx tsc --noEmit

手順8 — commit して push する。commit の文は Write でファイルに書いて渡す。

    cd 作業場所 && git add -A
    cd 作業場所 && git commit -F /tmp/commit-c2.txt
    cd 作業場所 && git push -u origin release/invoice-order-link-bin2-api

## 5. 止まる条件

- 表に無いファイルを直さないと通らない。
- 新しい失敗の文が要る。
- 今の試験の期待値を、§2 に書いていない理由で変えたくなった。
- (o) で、払いか利益を隠していない受け口が、ほかにも見つかった。
- 設計と実物が食い違う。

どれも、直さずに `NEEDS_DECISION:` か `BLOCKED:` と書いて停止する。

## 5-2. 1回目の停止への答え（2026-12-29・Opus）

- 1回目は手順2まで終わり、(o) で見つけた発注書などの扱いを聞いて正しく止まった。試験は `c6e16a9bf`、報告は `fe98f3fd3` に入っている。
- 答え: 発注書は設計 D67 のとおり対象外。§3 の (o) の表の5つを、理由つきで「隠さなくてよい一覧」に足す。
- 2回目は、(o) の一覧に5つを足してから、手順3へ進む。試験 (m) から (o) は書き直さない。
- 報告は、1回目の報告ファイルを書き直して最後の結果にする。注文の表を読む所の表（§6）と、気づいた穴は残す。

## 6. 報告（受領確認も含む）

- 最初に「受領確認」として、このカードの目的・触るファイル・止まる条件を3行で書く。
- 報告は `docs/handoff/invoice-order-link/report-bin2-api-c2.md` に書き、commit して push する。返事には要点だけを書く。仕入元の実名・投稿の原文・鍵の値は書かない。
- 報告には、注文の表（orders と order_items）を読む所の表も入れる。列は、ファイルと関数・何のために読むか・売上か払いか利益を使うか・`order_sales` の部品を使うか・キャンセルと `PAYPAL-TEST` を除くか。カード C の報告にあった表と「残る穴」が、設計側に届いていないため。気づいた穴も、直さずに一覧で書く。
- 終わったら、push した commit の番号、試験ごとの合格数と skip 数、(o) で集めた受け口の一覧を書く。
- 実行していない試験は「実行していない」と書く。

END OF CARD
