---
mode: handoff
---

# 報告 便2-API の c2 — NEEDS_DECISION（手順2で停止）

## 1. 受領確認

- 目的: 払いを見る権限の無い人に、払いが返る受け口を0にする。注文1件の売上を、売上の一覧と同じ数字にする。
- 触るファイル: カード §1 の表（仕入れ情報・売上情報の受け口と型、`order_sales.py`、`analytics.py` の説明2行、試験、型の作り直し、この報告）。
- 止まる条件: 表の外の直しが要る／新しい失敗の文が要る／期待値を §2 の外の理由で変えたい／(o) でほかの隠していない受け口が見つかる／設計と実物が食い違う。

## 2. 停止の理由

(o) で、カードに無く、「隠さなくてよい一覧」にも入れられない受け口が見つかった（§5）。直していない。

| 受け口 | 返る項目 | 今の守り | 実装役の見立て |
|---|---|---|---|
| `GET /purchase-orders/{po_id}`・`POST /purchase-orders` | `items[].unit_cost`・`items[].subtotal` | `purchase_orders.view`／`create` だけ | 払いそのもの。初めの役割「営業」は `orders.view_cost` が無いのに、この2つの権限を持つ（`app/services/tenant.py`） |
| `GET`・`POST /orders/{order_id}/items` | `subtotal` | `orders.view`／`orders.update` | 商品行の売る値段の小計で、払いではない（項目名が同じだけ） |
| `GET /tcg/analysis-dashboard/llm-usage` | `cost_jpy` | super admin だけ | AI の利用料で、注文の払いではない |

(o) の項目名に当たらないが、払いが返る受け口（コードの型を読んで確認。試験は流していない）:

- `GET /purchase-orders` と、発注書の状態を変える受け口（order・receive・unreceive・cancel）: `POResponse.total_amount`（仕入れの合計）。
- `GET /purchase-orders/{po_id}/pdf`: 型が無い。中身は未確認。

### 決めてほしいこと

1. 発注書（`/purchase-orders`）をどうするか。
   - A: `orders.view_cost` で守る（または払いを空にする）。カードの表に `purchase_orders.py` と型を足す必要がある。`total_amount` と PDF も対象にする。
   - B: 今の権限のままと決め、設計 §4-4 に書き、(o) の「隠さなくてよい一覧」に足す。
   - 目的の「払いが返る受け口を0にする」に合うのは A。
2. 商品行の `subtotal` と llm-usage の `cost_jpy` を、理由つきで「隠さなくてよい一覧」に足してよいか。足す案を勧める（カードは一覧に入れてよい種類を4つに限っているので、実装役では足していない）。

## 3. 終わったこと・終わっていないこと

- 終わった: 手順1、手順2（`tests/test_order_sales_pg.py` に (m)〜(o) を足し、(i) の読み取りの一覧に仕入れ情報を足した）。
- 終わっていない: §2-1〜§2-6 の実装、手順4（型の作り直し）。
- 実行していない: 手順5（5ファイルの試験）、手順6（全部の試験）、手順7（`npx tsc --noEmit`）。
- この枝の (i)(m)(m2)(m3)(m4)(m5)(n)(o) は、今は落ちる。

(o) の書き方の注意: (o) は `_HIDING_CHECKED` と `_NOT_HIDDEN` に無い受け口があると落ちる。上の表の受け口はどちらにも入れていない。

## 4. 流した命令

| 命令 | exit | 結果 |
|---|---|---|
| `git fetch origin` / `new-worktree.sh` / `git pull --ff-only origin release/invoice-order-link-bin2-api` | 0 | 早送りできた（作った直後の枝にカードが無かったため1回） |
| `./scripts/dev/executor-preflight.sh` | 1 | GitHub API と gh の2項目が FAIL。git の名前と origin/main は OK |
| `python3.12 -m venv /tmp/venv312` / `pip install`（requirements 2つ） | 0 | |
| `pytest tests/test_order_sales_pg.py -q -rs`（直す前のコード・localhost の使い捨て PostgreSQL 16・`GITHUB_ACTIONS=true`） | 1 | 21 passed・8 failed・0 skipped。「Coverage failure」は1ファイルだけ流したため |
| `git commit -F` / `git push -u origin release/invoice-order-link-bin2-api`（試験） | 0 | pre-push の提出前の検査は落ちた検査 0 件 |

落ちた8件と理由:

| 試験 | 直す前に起きたこと |
|---|---|
| (i)・(m) | 仕入れ情報の読み取りに払いの数字が出る |
| (m2) | 払いを送らない新規の返事で `total_with_shipping` が `"0"` |
| (m3) | 権限の無い人の変更が 200 |
| (m4) | 権限の無い人の削除が 204 |
| (m5) | 権限の無い人の `sort_by=purchase_total` が 200 |
| (n) | 発送前の注文1件の売上に仕入れ 3000 が出る |
| (o) | §2 の表の受け口が一覧に無い |

(m6) は「権限があれば通る」ことを見る試験なので、直す前から通る。

試験の commit: `c6e16a9bf076cc5e87948f6e607ef60f35d376de`（この報告の commit はその後）。

## 5. (o) で集めた受け口

- 隠すことを確かめる一覧: `GET /orders/{id}/allocations`、`PUT /orders/{id}/items/{item}/allocations`、`POST /orders/{id}/purchase/confirm`・`unconfirm`、`POST`・`GET`・`PATCH /orders/{id}/financial`、`GET /financials/monthly`・`/financials/orders`、`POST`・`GET`・`PATCH /orders/{id}/purchase`、`PATCH /orders/{id}/purchase/status`、`GET /purchase/by-supplier`、`GET /analytics/summary`・`revenue-summary`・`channels`。
- 隠さなくてよい一覧（見積）: `GET`・`POST /quotes`、`GET`・`PATCH /quotes/{id}`、`send`・`approve`・`reject`。
- 隠さなくてよい一覧（請求書）: `GET`・`POST /invoices`、`preview`、`GET`・`PATCH /invoices/{id}`、`from-quote`、`issue`、`items/{item}/sources`、`pay`、`void`、`paypal-link`、`paypal-confirm`。
- どちらにも無い: §2 の表の5つ（メソッドと場所の組）。

型の無い受け口のうち、注文に関わる物（集められない）:

- `DELETE /orders/{order_id}`・`/financial`・`/purchase`・`/shipping`
- `GET /orders/{order_id}/shipping/elogi-csv`・`GET /shipping/elogi-csv`（中身の払いの有無は未確認）
- `GET /purchase-orders/{po_id}/pdf`（未確認）

## 6. 注文の表（orders・order_items）を読む所

`backend/app` を文字の検索で集めた。ORM や動的に組む名前は漏れる可能性がある。「部品」は `order_sales`。「除く」はキャンセルと `PAYPAL-TEST` を除くか。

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

1. 発注書の払い（§2）。
2. `_all_three_conditions_met` は `orders.paid_at` を、キャンセルと `PAYPAL-TEST` の注文も含めて見る。意図かどうかは未確認。

## 8. 後片付け

使い捨ての PostgreSQL（`/tmp/pg-c2`）は停止した。
