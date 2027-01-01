---
mode: handoff
---
# カード1 — 報酬の置き場所を作る（列・表だけ）

- 枝: `release/compensation-db`（作成済み。このカードは main に入っている）
- 設計: `docs/handoff/compensation-page/design.md`（先に §4-2・§4-3 を読む）
- 目的: 報酬の設定の履歴、支払いの固定、担当の記録、返金と返送の置き場所を DB に用意する
- 状態: PO 実装承認済み（2027-01-01「PRマージ、デプロイまで完走させてくれ。」）
- 担当: クラウドの Sonnet（実装）。PR 作成・審査・マージは Opus

読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・02-db.md・04-worktree.md・07-migration.md・10-executor.md
照合結果: 命令は cd で始める・移行は一覧に登録する・自分の担当の表だけを数える・push は -u を付ける。どれもこのカードに入れた。

## 1. 直してよいファイル（これ以外は触らない）

1. `migrations/20270102_100000_add_compensation_tables.sql`（新規。main に同じか後の番号があれば、その後の番号にして報告に書く）
2. `scripts/run_all_migrations.sh`（登録の行だけ。`mr_report_summary` のまとまりのすぐ上）
3. `backend/app/services/tenant.py`（同じ列・表・守り・説明だけ）
4. `migrations/20261024_100300_create_ai_cloud_views.sql`・`docs/handoff/cloud-case-ai/stage1-column-class.tsv`（分類の行と行数の注記）・`scripts/migration-guard/reference-allowlist.tsv`（そのファイルの1行だけ）
5. `backend/tests/test_compensation_tables_pg.py`（新規）
6. `backend/tests/ops/test_ai_cloud_views.py`（行数の期待と、新しい列の漏れ0件の試験）
7. `backend/tests/test_tenant_loop_migration_guard.py`・`backend/tests/test_shared_db_cleanup_lock_guard.py`（`_REVIEWED` への登録だけ）
8. `backend/tests/test_tenant_schema_helpers.py`・`scripts/lint_tenant_schema.py`（表の一覧を持っていて、足さないと落ちる時だけ）

## 2. 作る物

手本は `migrations/20261229_110000_add_order_item_allocations.sql` と `backend/tests/test_order_allocations_migration_pg.py`。書き方・在り無しの確かめ・塊の分け方・分離の決まりを全部合わせる。何度流しても同じになる。値の行は1つも書かない。GRANT の扱いも手本に合わせる。列や表をなくす文は書かない。

### 2-1. 今ある表

| 表 | 変更 |
|---|---|
| `leads` | `acquired_by_user_id` INTEGER 空可 → `public.users(id)` ON DELETE SET NULL（`leads_acquired_by_user_id_fkey`） |
| `orders` | `cancelled_at`・`trouble_resolved_at` TIMESTAMPTZ 空可 |
| `order_commissions` | `assigned_by` INTEGER 空可 → `public.users(id)` ON DELETE SET NULL（`order_commissions_assigned_by_fkey`）、`assigned_at` TIMESTAMPTZ 空可 |
| `order_commissions` | `order_commissions_role_check` を張り替え、今の5つに `sales_acquired`・`sales_current` を足す。もう7つなら実行しない。外すのと足すのは1つの ALTER TABLE で行う |
| `order_purchase_details` | `purchase_shipping` の DEFAULT を外す。もう無ければ実行しない。列と値は残す |
| `public.tenant_settings` | `receives_tax_refund` BOOLEAN NOT NULL DEFAULT TRUE（`ADD COLUMN IF NOT EXISTS`） |

### 2-2. 新しい表

全部、会社ごとの部屋に作る。全部に `id` SERIAL 主キー、`tenant_id` INTEGER NOT NULL DEFAULT 会社の番号、`created_at` TIMESTAMPTZ NOT NULL DEFAULT NOW() を持つ。人の列は全部 `public.users(id)` へつなぎ、断りが無い限り空可で ON DELETE SET NULL。

| 表 | 列と守り |
|---|---|
| `tenant_commission_setting_versions` | `effective_from` TIMESTAMPTZ NOT NULL DEFAULT NOW()、`rates` JSONB NOT NULL（CHECK: `jsonb_typeof(rates) = 'object'`）、`include_tax_refund` BOOLEAN NOT NULL DEFAULT TRUE、`created_by`。索引 `(effective_from DESC, id DESC)` |
| `tenant_supplier_tax_settings` | `supplier_id` INTEGER NOT NULL → `public.suppliers(id)` ON DELETE CASCADE、`price_excludes_tax`・`partial_refund` BOOLEAN NOT NULL DEFAULT FALSE、`updated_by`、`updated_at` TIMESTAMPTZ NOT NULL DEFAULT NOW()。UNIQUE (`supplier_id`) |
| `commission_payouts` | `user_id` INTEGER NOT NULL ON DELETE RESTRICT、`period_month` DATE NOT NULL（CHECK: 日が1）、`total_amount` NUMERIC(14,0) NOT NULL（CHECK: 0以上）、`paid_at` TIMESTAMPTZ NOT NULL DEFAULT NOW()、`paid_by`。UNIQUE (`user_id`, `period_month`) |
| `commission_payout_lines` | `payout_id` INTEGER NOT NULL → `commission_payouts(id)` ON DELETE CASCADE、`order_id` INTEGER NOT NULL → `orders(id)` ON DELETE RESTRICT、`role` TEXT NOT NULL（CHECK: `sales_acquired`・`sales_current`・`order`・`purchase`・`ship`・`trouble`）、`basis` TEXT NOT NULL（CHECK: `sales`・`gross`）、`basis_amount` NUMERIC(14,0) 空可、`rate` NUMERIC(7,6) NOT NULL（CHECK: 0以上1以下）、`fixed_amount`・`amount` NUMERIC(14,0) NOT NULL（CHECK: 0以上）。UNIQUE (`order_id`, `role`) |
| `order_refunds` | `order_id` NOT NULL → `orders(id)` ON DELETE RESTRICT、`order_item_id` 空可 → `order_items(id)` ON DELETE RESTRICT（空は注文全体）、`quantity` INTEGER 空可（CHECK: 1以上。商品が空なら数も空）、`amount_jpy` NUMERIC(14,0) NOT NULL（CHECK: 1以上）、`refunded_on` DATE NOT NULL、`reason_code` TEXT NOT NULL（CHECK: `damaged`・`wrong_item`・`not_received`・`defective`・`customer_request`・`other`）、`reason_note` TEXT 空可（CHECK: `other` の時は空も空白だけも不可）、`created_by` |
| `order_return_shipments` | `order_id` NOT NULL → `orders(id)` ON DELETE RESTRICT、`carrier` VARCHAR(20) 空可（CHECK: `order_shipping_details_carrier_check` と同じ値）、`tracking_number` VARCHAR(100) 空可、`return_fee_jpy` NUMERIC(14,0) 空可（CHECK: 0以上）、`label_file_id`・`customs_invoice_file_id` TEXT 空可（会社の Google ドライブのファイルの番号）、`created_by` |
| `order_return_shipment_items` | `return_shipment_id` NOT NULL → `order_return_shipments(id)` ON DELETE CASCADE、`order_item_id` NOT NULL → `order_items(id)` ON DELETE RESTRICT、`quantity` INTEGER NOT NULL（CHECK: 1以上）。UNIQUE (`return_shipment_id`, `order_item_id`) |

- 守りの名前は `表の名前_列の名前_check`・`_fkey`・`_key`。63文字を超える時は短くして、移行と `tenant.py` で同じにする。
- 外部キーの列には索引を付ける。一意の守りの先頭の列には付けない。
- 分離の決まりは `tenant_isolation_` ＋表の名前。`tenant_id = current_setting('app.tenant_id', true)::INTEGER` を、読む時と書く時の両方に付ける。書き方は手本に合わせる。
- 各表に日本語の説明（COMMENT）を1つ付け、末尾に ADR-1102 と書く。
- 旧 `tenant_commission_settings` には触らない。

### 2-3. AI 用の窓の分類

文字と JSON の列、社外へ出さない金額の列を、今の行と同じ形で足す。

| 分類 | 列 |
|---|---|
| allow（理由は CHECK の名前） | `role`・`basis`・`reason_code`・`carrier`（新しい表の分だけ） |
| mask | `rates`・`reason_note`・`tracking_number`・`label_file_id`・`customs_invoice_file_id`・`total_amount`・`basis_amount`・`rate`・`fixed_amount`・`amount`・`amount_jpy`・`return_fee_jpy` |

行数の注記と期待を数え直す。`reference-allowlist.tsv` はそのファイルの sha256 を新しい値にし、理由の末尾に ` / compensation-page card-1（分類の行を追加）` を足す。

## 3. 試験（`backend/tests/test_compensation_tables_pg.py`。使い捨ての DB。部屋は `tenant_981` から）

- (a) 移行を2回流しても通る。移行だけの部屋と、新しい会社の作り方の部屋で、列・守り・索引・分離・説明の差が0件。
- (b) 7つの役が `order_commissions` に入り、知らない役は断られる。張り替えの前にあった行は変わらない。
- (c) 同じ人の同じ月の支払い2件目、同じ注文と役の明細の2件目、月の2日、マイナスの額が断られる。
- (d) 返金: 注文全体と商品1つが入る。商品が空で数だけ入る形、0円、`other` で説明が空白だけの形は断られる。
- (e) 返送: 商品2つが入る。同じ商品の2件目と数0は断られる。
- (f) アプリの役で会社1として読むと、7つの新しい表ぜんぶで会社2の行が0件。会社2の行へ書けない。
- (g) `purchase_shipping` を書かずに行を足すと空になる。前からある0は0のまま。
- (h) 表が欠けた部屋を飛ばして最後まで流れる。`public.tenant_settings` の今ある行は TRUE になる。

## 4. 停止条件と禁止

- 設計と違う作りが要る時は、直さずに `NEEDS_DECISION:` で終える。行番号や数の違いは記録して続ける。
- 止められたら、言い換えや別の道具で通さない。`BLOCKED:` で終える。
- 今ある試験の期待は、分類の行数だけ直してよい。
- PR を作らない。本番に接続しない。台帳（active-work.d）を commit しない。main を取り込まない。
- Bash に psql の語を書かない。ファイルの作成と変更は Read・Edit・Write だけで行う。
- 1つの発言は600文字以内。

## 5. 手順

手順1 §2 と §3 を作る。

手順2 試験を流す（PostgreSQL の試験が skipped でも、数を書いて続ける。GitHub の自動確認で確かめる）
    cd backend && .venv/bin/python -m pytest tests/test_compensation_tables_pg.py tests/test_tenant_loop_migration_guard.py tests/test_shared_db_cleanup_lock_guard.py tests/ops/test_ai_cloud_views.py tests/test_tenant_schema_helpers.py -q --no-cov
    期待する出力: 失敗0件

手順3 移行の検査
    cd "$(git rev-parse --show-toplevel)" && python3 scripts/check-migration-value-writes.py repo
    期待する出力: exit 0

手順4 §1 のファイルだけを commit する。文は Write でファイルに書き、1行目は `feat: 報酬の設定と支払いの置き場所を作る`、末尾は `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。

手順5 push
    cd "$(git rev-parse --show-toplevel)" && git push -u origin release/compensation-db
    期待する出力: 枝の名前は `release/compensation-db` のまま

## 6. 報告

受領確認: 最初に「カード1 を受領」と1行書く。最後に、変えたファイル・試験の数・カードと違った所を書き、最後の行を `DONE`・`BLOCKED:`・`NEEDS_DECISION:` のどれかにする。

END OF CARD
