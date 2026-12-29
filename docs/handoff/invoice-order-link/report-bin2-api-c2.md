---
mode: handoff
---

# 報告 便2-API の c2 — 実装済み（DONE）

## 1. 受領確認

- 目的: 払いを見る権限の無い人に、払いが返る受け口を0にする。注文1件の売上を、売上の一覧と同じ数字にする。
- 触るファイル: カード §1 の表（仕入れ情報・売上情報の受け口と型、`order_sales.py`、`analytics.py` の説明2行、試験、型の作り直し、この報告）。
- 止まる条件: 表の外の直しが要る／新しい失敗の文が要る／期待値を §2 の外の理由で変えたい／(o) でほかの隠していない受け口が見つかる／設計と実物が食い違う。

## 2. 先に見てほしいこと（直していない）

**仕入れ情報の画面は、払いを見る権限の無い人には保存できなくなる。**

- `frontend/src/components/PurchaseDetailPanel.tsx` の `buildPayload` は、保存のたびに `purchase_amount`・`purchase_total`・`purchase_shipping` を送る（空欄は null）。
- API はカード §2-2 のとおり、null でも送られれば 403 にする。そのため、メモ・配送番号・仕入元名だけの保存も 403 になる。
- 初めの役割のうち、`orders.update` があり `orders.view_cost` が無いもの（`app/services/tenant.py`。「営業」や配送の役割）が当たる。
- 画面の「確定」ボタン（`/purchase/status`）は金額を送らないので通る。
- 画面はカード §1 の表の外なので直していない。画面で金額の3項目を送らない直しを、本番に出す前に入れるかを決めてほしい。
- 画面を動かしての確認はしていない（コードを読んだ結果）。

## 3. 変えたこと

| 節 | 内容 |
|---|---|
| §2-1 | 仕入れ情報の4つの受け口は、`orders.view_cost` が無いと払い3項目と `total_with_shipping` を null で返す。型は空を許し、キーが無い時だけ計算する |
| §2-2 | 払いを送る新規・変更は 403。削除に `orders.view_cost` を追加。`sort_by=purchase_total` は 403 |
| §2-3 | 注文1件の売上・仕入れ・粗利は、発送を記録してから出す |
| §2-4 | 請求書から作った注文の見分けを `order_flow.is_invoice_order` にした（読み込みの輪は起きない） |
| §2-5 | `analytics.py` の古い説明2行を削った |
| §2-6 | `test_sales_orders_aggregates_financial` は、その1件だけ権限を足し、`_ship_with_invoice` で集計の元をそろえた。期待値は変えていない |

- `test_order_purchase_details.py` は、`test_order_financials.py` と同じ形の準備（模擬の権限に `orders.view_cost`）を足した。権限なしの利用者のまま払いを書く試験が10件落ちたため。期待値は変えていない。
- 403 は、最初は受け口に文を書き写した。`test_detail_guard_no_increase` が落ちたので、`require_permission("orders.view_cost")` の確認を呼ぶ形に直した。返る文は同じ。
- `openapi.json` の差は、`total_with_shipping` が空を許す形になった分だけ。

## 4. 流した命令（2回目）

| 命令 | exit | 結果 |
|---|---|---|
| `git fetch origin` / `new-worktree.sh` / `git pull --ff-only` | 0 | `73044f8ce` に早送り |
| `./scripts/dev/executor-preflight.sh` | 1 | GitHub API と gh の2項目が FAIL。git の名前と origin/main は OK |
| `python3.12 -m venv` / `pip install` | 0 | |
| 手順4 `npm ci` と `npm run generate:api-types`（先に `python -m tools.export_openapi`） | 0 | |
| 手順5 5ファイル（直した直後） | 1 | 200 passed・11 failed（上の10件と、§2-6 の試験の書き方の誤り1件） |
| 手順5 5ファイル（最後のコード） | 0 | 211 passed・0 failed・0 skipped |
| 手順6 全部の試験（1回目） | pytest は失敗 | 11319 passed・5 failed・79 skipped・1 xfailed |
| 手順6 全部の試験（最後のコード） | 0 | 11324 passed・0 failed・79 skipped・1 xfailed |
| 手順7 `npx tsc --noEmit` | 0 | |

- 手順6の1回目の5件: 4件は使い捨て DB の準備の不足（CI にある表の権限の1つをロールに付けていなかった）。1件は上の文の守り。
- DB の準備は、CI と違い、public の表に `GRANT ALL` を付けた（CI より広い）。
- 手順6の「exit 0」は、後ろに付けた `tail` までを含む命令の値。合否は passed・failed の数で見た。
- 79件の skip は、5ファイルの外の試験（別の PostgreSQL 用の環境変数が無いなど）。
- 試験の中で PayPal と Discord への接続が、この場所の通信の決まりで断られた。失敗した試験は無い。
- commit: `c6e16a9bf076cc5e87948f6e607ef60f35d376de`（1回目の試験）、`a81e8b4f2e8c2382dc190bcebe7faff59a128a3c`、`86f9372dac610c4edb899864bee7df0dcb79a8ac`。この報告の commit はその後。

## 5. (o) で集めた受け口

- 隠すことを確かめた一覧: `GET /orders/{id}/allocations`、`PUT /orders/{id}/items/{item}/allocations`、`POST /orders/{id}/purchase/confirm`・`unconfirm`、`POST`・`GET`・`PATCH /orders/{id}/financial`、`GET /financials/monthly`・`/financials/orders`、`POST`・`GET`・`PATCH /orders/{id}/purchase`、`PATCH /orders/{id}/purchase/status`、`GET /purchase/by-supplier`、`GET /analytics/summary`・`revenue-summary`・`channels`。
- 隠さなくてよい（見積）: `GET`・`POST /quotes`、`GET`・`PATCH /quotes/{id}`、`send`・`approve`・`reject`。
- 隠さなくてよい（請求書）: `GET`・`POST /invoices`、`preview`、`GET`・`PATCH /invoices/{id}`、`from-quote`、`issue`、`items/{item}/sources`、`pay`、`void`、`paypal-link`、`paypal-confirm`。
- 隠さなくてよい（カード §3 の5つ）: `GET /purchase-orders/{po_id}`、`POST /purchase-orders`、`GET`・`POST /orders/{order_id}/items`、`GET /tcg/analysis-dashboard/llm-usage`。

型の無い受け口のうち、注文に関わる物（集められない）:

- `DELETE /orders/{order_id}`・`/financial`・`/purchase`・`/shipping`
- `GET /orders/{order_id}/shipping/elogi-csv`・`GET /shipping/elogi-csv`（中身の払いの有無は未確認）
- `GET /purchase-orders/{po_id}/pdf`（未確認）

## 6. 注文の表（orders・order_items）を読む所

`backend/app` を文字の検索で集めた（1回目の結果）。ORM や動的に組む名前は漏れる可能性がある。「部品」は `order_sales`。「除く」はキャンセルと `PAYPAL-TEST` を除くか。

| ファイルと関数 | 何のために読むか | 売上・払い・利益 | 部品 | 除く |
|---|---|---|---|---|
| `services/order_sales.py` `order_sales_query`・`load_order_sales`・`order_totals_query` | 集計の元 | 使う | 本体 | 除く |
| `routers/order_financials.py` `get_monthly_summary`・`list_sales_orders` | 売上の月次と一覧 | 使う | 使う | 除く |
| `routers/order_financials.py` `_build_response` | 注文1件の売上 | 使う | 使う | 除く（除いた注文は `sale` が無い） |
| `routers/analytics.py` `dashboard_summary` | 受注の件数、売上、粗利 | 使う | 件数は条件だけ・金額は使う | 除く |
| `routers/analytics.py` `monthly_revenue`・`revenue_summary`・`channels_summary` | 分析の売上と粗利 | 使う | 使う | 除く |
| `routers/analytics.py` `weekly_advisor_defensive` | 発注の間隔と見込みの額 | 使う | 使う（額）・条件（日付） | 除く |
| `routers/analytics.py` `follow_ups_summary` | 発注が止まった会社 | 使わない | 条件だけ | 除く |
| `routers/dashboard.py` `get_dashboard`・`tasks/dashboard.py` `_compute_kpis` | ホームの件数と売上 | 使う | 使う | 除く |
| `routers/goals.py` `_fetch_actuals` | 目標の実績 | 使う | 使う | 除く |
| `tasks/reports.py` の orders の CSV | 注文の書き出し | `total_amount`（売る額） | 条件だけ | 除く |
| `routers/orders.py` `list_orders`・`get_orders_group_counts`・`get_order`・`update_order` | 受注の画面 | `total_amount`（売る額） | 使わない | 除かない |
| `routers/orders.py` `_get_order_items`・`list_order_items` | 商品行 | 売る値段 | 使わない | 除かない |
| `routers/order_purchase_details.py` `_supplier_history_source` | 仕入元ごとの履歴 | 払い | 使わない | 除かない |
| `routers/order_purchase_details.py`・`order_financials.py`・`order_shipping_details.py`・`order_commissions.py` の `_ensure_order_exists` | 注文があるかの確認 | 使わない | 使わない | 除かない |
| `routers/order_shipping_details.py` `_fetch_order_for_csv` | 発送の CSV | 未確認 | 使わない | 除かない |
| `routers/inventory_offers.py` `list_order_item_candidates` | 商品行の商品を知る | 使わない（返すのは在庫表の値段） | 使わない | 除かない |
| `routers/own_inventory.py` `_used_by_open_order` | 自社在庫が使用中か | 使わない | 使わない | キャンセルだけ除く |
| `routers/contacts.py` `merge_contacts` | 担当者に紐づく件数 | 使わない | 使わない | 除かない |
| `routers/purchase_orders.py` `create_po` | 商品行があるか | 使わない | 使わない | 除かない |
| `services/customer_conversion.py` `_all_three_conditions_met`・`lead_id_of_order` | 顧客にする判定 | 入金の有無 | 使わない | 除かない |
| `services/order_flow.py` の各関数 | 注文の作成・状態・割り当て | 割り当ての画面は払いと利益 | 使わない | 除かない |
| `services/tenant.py`（RLS の定義） | 行の権限の定義 | 使わない | 使わない | 対象外 |

## 7. 気づいた穴（直していない）

1. 仕入れ情報の画面の保存（§2）。
2. 発注書は対象外（設計 D67）。`GET /purchase-orders` と状態を変える受け口の `total_amount` は (o) の項目名に当たらず、守りの試験では数えられない。使い始める便で `orders.view_cost` を付ける時に、ここも対象にする必要がある。PDF は中身が未確認。
3. `_all_three_conditions_met` は `orders.paid_at` を、キャンセルと `PAYPAL-TEST` の注文も含めて見る。意図かどうかは未確認。
4. `npm ci` の `prepare` は、写し（`/home/user/salesanchor`）の git の設定 `core.hooksPath` に `frontend/.husky` を書く。プロジェクトの既定の値。

## 8. 後片付け

使い捨ての PostgreSQL（`/tmp/pg-c2`）と Redis は、push の後に停止する。
