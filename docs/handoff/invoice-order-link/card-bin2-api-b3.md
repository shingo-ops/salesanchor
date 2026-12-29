---
mode: handoff
---

# カード 便2-API の追加 — 仕入れ中ページの候補と、PayPal の動作試験の会社作成（サーバー側）

- 枝: `release/invoice-order-link-bin2-api`（カード A・B・B の仕上げの上に重ねる。新しい枝は作らない）
- 設計（先に読む）: `docs/handoff/invoice-order-link/design.md` の D7・D39・D49・D54・D60・D62
- 目的: 仕入れの担当者が、注文の商品行ごとに仕入元の候補を見て選べるようにする。PayPal の動作試験が、会社の無い状態からでも通るようにする。
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける。どれもこのカードに入れた。

受領確認: END OF CARD まで読んだ後、返事の1行目に「カード 便2-API の追加を受領」と書く。

「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル | すること |
|---|---|
| `backend/app/routers/inventory_offers.py` | §2-1。候補の行の組み立てを1つの関数に切り出し、注文の商品行用の受け口を足す |
| `backend/app/routers/suppliers.py` | §2-2。`list_supplier_catalog` の権限だけ |
| `backend/app/routers/integrations.py` | §2-3。`paypal_test_invoice` の会社の find-or-create だけ |
| `backend/tests/test_order_flow_pg.py` | §3 の (r)〜(v) |
| `backend/tests/test_paypal_invoice_flow_pg.py` | §3 の (w)。`test_l_…` の「会社がもうある形」の準備と注記を外してよい |
| `backend/tests/test_paypal_test_invoice.py` | SQLite の表の準備に `leads` が要る時だけ |
| `backend/tests/conftest.py` | 同上。`leads` の表か列が足りない時だけ |
| `backend/tests/error_detail_baseline.json` | §2-4。`integrations.py`・`invoices.py`・`orders.py` の3行の数を下げるだけ |
| `backend/tests/test_tenant_loop_migration_guard.py` | §2-4。`test_item_candidates_pg.py` の行に移行の名前を2つ足すだけ |
| openapi と型の生成物 | リポジトリの生成の命令で作り直した物だけ。手で書かない |

## 2. 変更

### 2-1. 注文の商品行ごとの候補

1. `list_item_candidates` の中で、`view` を読んだ後の部分（行の組み立て・絞り込みの選択肢・無効の仕入元を除く所・返事の作成）を、1つの関数に切り出す。名前を出すかは引数で受ける。`list_item_candidates` はその関数を呼び、返事は今と1文字も変えない。
2. 受け口 `GET /orders/{order_id}/items/{order_item_id}/candidates` を同じファイルに足す。
   - 権限は `require_permission("orders.confirm_purchase")` だけ。返事の型は `ItemCandidateListResponse`。
   - 受け取るのは `condition_in`・`unit_in`・`supplier_ids`・`sort`・`order`・`page`・`per_page`。決まりと説明は `list_item_candidates` と同じ。`sort` の初めの値は `unit_price`、`order` の初めの値は `asc`。
   - 商品行を `order_items` から、注文番号と行番号の両方で引く。無ければ 404 で、合言葉は割り当ての受け口（`order_flow.replace_allocations`）が商品行の無い時に返す物と同じにする。
   - 商品番号が空の行は、`read_inventory_view` を呼ばずに0件の返事を返す。
   - `read_inventory_view` に、その行の `product_id` と `active_suppliers_only=True` を渡す。投稿のまとめはしない。
   - 名前は表示の設定に関わらず返す（`show_supplier_names` は true）。
   - まとめの数や単位が商品行と違う候補も返す。選べるかは画面と保存の受け口が決める。
3. 在庫表・見積・請求書の候補の SQL は変えない。新しい SQL は商品行を引く1つだけ。

### 2-2. 登録済みの仕入元の一覧

`list_supplier_catalog` の権限を `require_permission("purchase_orders.view", "orders.confirm_purchase")` にする（どちらか1つあれば読める）。返す中身は変えない。

### 2-3. PayPal の動作試験の会社

- 会社 `PAYPAL-TEST` がもうある時は、今のまま何も足さない。
- 無い時は、`leads` を `lead_code = 'PAYPAL-TEST'` で探す。無ければ1件作る。値は `tenant_id`、`lead_code`、`customer_name` = `PayPal決済テスト`、`status` = `LeadStatus.out_of_scope.value`。ほかの列は書かない。
- 会社を作る INSERT に、そのリードの番号を `lead_id` として足す。
- commit の場所は変えない。

### 2-4. 見張りの試験2つに合わせる（カード A・B の直しの分）

- `error_detail_baseline.json`: `python -m pytest tests/test_error_detail_guard.py` が「減った」と出す3行を、出た数へ下げる。§2 の直しの後に数える。数を上げる直しと、行を足す直しはしない。
- `test_tenant_loop_migration_guard.py`: 分類表の `test_item_candidates_pg.py` の `frozenset` に、`20261229_110000_add_order_item_allocations.sql` と `20261229_120000_add_orders_trouble_reason.sql` を足す。分類（`own_database`）と説明の文は変えない。この試験が使い捨ての DB にだけ流すことは、Opus が確かめた。

## 3. 試験（先に書き、落ちることを確かめてから直す）

`test_order_flow_pg.py` に足す。道具は同じファイルの `issued`・`pay`・`api`・`feed`・`own` を使う。

- (r) `orders.confirm_purchase` だけを持つ人が、注文の商品行の候補を読める。仕入元の行と自社の行が両方出て、別の商品の行は出ない。請求書用の候補の受け口は、同じ人には 403 のまま。
- (s) `orders.confirm_purchase` が無い人（`orders.view` だけ）は 403。
- (t) 請求書側と受注側の名前の表示を両方切っても、`source_name`・`supplier_id`・`own_inventory_id` が返る。無効にした仕入元の行は出ない。同じ時に、請求書用の候補の受け口は名前を返さない。
- (u) 返った `row_id` をそのまま割り当ての保存に使うと通る。
- (v) 別の注文の商品行の番号・無い番号・別の会社の注文は 404。商品番号が空の商品行は 200 で0件。商品番号が空の行は、使い捨ての DB で直接作ってよい。
- (v2) `GET /suppliers/catalog` は、`purchase_orders.view` だけでも `orders.confirm_purchase` だけでも読め、どちらも無い人は 403。

`test_paypal_invoice_flow_pg.py`:

- (w) `PAYPAL-TEST` の会社もリードも無い所から、動作試験の受け口が 200 になる。会社は1件で `lead_id` が入る。リードは1件で状態は `out_of_scope`。2回流しても会社とリードは1件ずつ。

今ある候補の試験（`test_item_candidates_pg.py`）は中身を変えずに全部通す。

## 4. 停止条件

- 表に無いファイルの変更が要る、今の試験の意味を変えないと通らない、設計と実物が食い違う: `NEEDS_DECISION:` で止まる。
- 命令が見張りに止められた: 別の書き方で通さず、止められた命令と文を書いて `BLOCKED:` で止まる。
- 本番・本番の DB・本物の PayPal には触らない。PR は作らない。

## 5. 手順

1. §3 の試験を書き、落ちることを確かめる。
2. §2 を直し、§3 と `test_item_candidates_pg.py`・`test_order_flow_pg.py`・`test_paypal_invoice_flow_pg.py`・`test_paypal_test_invoice.py` を流す。
3. openapi と型を作り直す。ruff と `tsc --noEmit` を流す。
4. commit して push する。
5. `backend/tests` の全部を、`PATH=/tmp/venv312/bin:$PATH` を付けて流す（付けないと `test_help_runs` が別の Python を拾って落ちる）。§2-4 の2つの試験は合格になる。落ちた物があれば名前と理由を報告に書く。

## 6. 報告

HEAD の全桁、変更したファイルの一覧、合格数と skip の数、確かめていないこと。最後の行は `DONE`・`BLOCKED:`・`NEEDS_DECISION:` のどれか。

END OF CARD
