---
mode: handoff
---
# カード 便2-DB — 注文に仕入れの割り当てと返品の記録を持つ表と守りを足す

- 枝: `release/invoice-order-link-bin2-db`（作成済み。このカードを含む commit が先頭にある）
- 設計: `docs/handoff/invoice-order-link/design.md`（先に §3-1・§3-2・§4-3・D47・D53・§5・§8 を読む）
- 目的: 請求書から作る注文の商品行ごとに、仕入元の割り当て・取り置いた数・確定・返品を DB に残せるようにする
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 始める条件: 便1の移行 `migrations/20261229_100000_add_quote_invoice_item_sources.sql` が main にあること
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる
- この便は表・列・守りだけ。受け口・画面・権限（`orders.confirm_purchase`・`orders.view_cost`）は次の便で足す。この便では作らない

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・07-migration.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・移行は一覧に登録する・自分の担当の表だけを数える・push は -u を付ける。どれもこのカードに入れた。
「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。

## 0. 本番の今の形（Opus が 2026-12-29 に読み取り専用で確かめた）

- 会社の部屋は 001・003・004・005・006 の5つ。`orders`・`invoices`・`order_items` は5社とも0件。
- `orders` の `fk_orders_invoice`（請求書への外部キー。RESTRICT の指定なし）は 001 と 003 にだけある。`orders_order_number_key`（番号の一意）は 001 にだけある。新しい会社の作り方にはどちらも無い。
- 決めたこと: 古い名前の守りは外さない。新しい名前の守りを全社に足す。001 と 003 には同じ役目の守りが2つ並ぶが、動きは変わらない。

## 1. 直してよいファイル（これ以外は触らない）

1. `migrations/20261229_110000_add_order_item_allocations.sql`（新規。main に同じか後の番号があれば、最後の番号より後に付け直して報告に書く）
2. `scripts/run_all_migrations.sh`（登録の行だけ）
3. `backend/app/services/tenant.py`（§2-3 の所だけ）
4. `migrations/20261024_100300_create_ai_cloud_views.sql`（分類の行と、3行目の行数の注記）
5. `docs/handoff/cloud-case-ai/stage1-column-class.tsv`（分類の行）・`scripts/migration-guard/reference-allowlist.tsv`（20261024_100300 の1行だけ）
6. `backend/tests/ops/test_ai_cloud_views.py`（行数の期待だけ）
7. `backend/tests/test_tenant_loop_migration_guard.py`（`_REVIEWED` に新しい試験の1件だけ）
8. `backend/tests/test_shared_db_cleanup_lock_guard.py`（`_REVIEWED` に、新しい試験の関数の登録だけ。要る時だけ）
9. `backend/tests/test_order_allocations_migration_pg.py`（新規）

## 2. 変更

### 2-1. 移行（`tenant_数字` の部屋を全部回す。何度流しても同じ）

書き方は `migrations/20261229_100000_add_quote_invoice_item_sources.sql`（以下「便1の移行」）に全部合わせる。

- 部屋ごとに、相手の表（`invoices`・`invoice_items`・`orders`・`order_items`・`own_inventory`）のどれかが無ければ飛ばす。
- 今ある表への列・守り・説明は、もう在れば実行しない。
- 「列と守り」「新しい表・索引・分離」「説明」を別々の DO の塊に分ける。
- GRANT は書かない。FORCE は付けない。データは1行も入れない・直さない（ADR-155）。
- 表・列・守りを消す文は書かない。戻し用の移行は作らない（設計 §8）。

今ある表に足す列:

| 表 | 列 | 型 | 守りの名前と条件 |
|---|---|---|---|
| `orders` | `reservation_timing` | VARCHAR(20)（空可） | `chk_orders_reservation_timing`: 空か、下の4つの値 |
| `order_items` | `bundle_size` | INTEGER（空可） | `chk_order_items_bundle_size`: `bundle_size IS NULL OR bundle_size >= 2` |
| `order_items` | `invoice_item_id` | INTEGER（空可） | 下の一意と外部キー |
| `public.tenant_settings` | `reservation_timing` | VARCHAR(20) NOT NULL DEFAULT 'on_issue' | `tenant_settings_reservation_timing_check`: 下の4つの値 |

取り置きのタイミングの4つの値:

- `on_issue`: 請求書を発行した時
- `on_payment`: 支払いを受け取った時
- `on_purchase`: 仕入れを確定した時
- `none`: 取り置きをしない

`public.tenant_settings` は `ADD COLUMN IF NOT EXISTS` の1つの文に、名前つきの CHECK まで書く。存在確認の文は付けない。例外の一覧にも足さない。

今ある表に足す守り（この順に足す。後の物が前の物を使う）:

| 表 | 名前 | 中身 |
|---|---|---|
| `orders` | `uq_orders_order_number` | UNIQUE (`order_number`) |
| `orders` | `uq_orders_invoice_id` | UNIQUE (`invoice_id`) |
| `orders` | `orders_invoice_fkey` | FOREIGN KEY (`invoice_id`) → 同じ部屋の `invoices(id)` ON DELETE RESTRICT |
| `invoice_items` | `uq_invoice_items_id_quantity_unit_price` | UNIQUE (`id`, `quantity`, `unit_price`) |
| `order_items` | `uq_order_items_invoice_item_id` | UNIQUE (`invoice_item_id`) |
| `order_items` | `order_items_invoice_item_fkey` | FOREIGN KEY (`invoice_item_id`, `quantity`, `unit_price`) → 同じ部屋の `invoice_items (id, quantity, unit_price)` ON DELETE RESTRICT |

新しい表 `order_item_allocations`。列・守り・索引・名前の付け方は `invoice_item_sources` と同じにし、名前の頭を `order_item_allocations` に替える。違う所だけを書く:

- 親の列は `order_item_id` INTEGER NOT NULL。同じ部屋の `order_items(id)` へ ON DELETE RESTRICT。名前は `order_item_allocations_item_fkey`。取り置いた数の記録が残ったまま商品行が消えると、在庫の引当済みが戻らなくなるため、CASCADE にしない。
- 足す列:

| 列 | 型 | 守り |
|---|---|---|
| `subtotal` | BIGINT GENERATED ALWAYS AS (`unit_cost::bigint * quantity`) STORED | 人は書けない |
| `reserved_qty` | INTEGER NOT NULL DEFAULT 0 | `chk_order_item_allocations_reserved_qty`: 0以上かつ `quantity` 以下。1以上は `source_kind = 'A_own'` の時だけ |
| `shipped_qty` | INTEGER NOT NULL DEFAULT 0 | `chk_order_item_allocations_shipped_qty`: 同じ条件 |
| `confirmed_at` | TIMESTAMPTZ 空可 | なし |
| `confirmed_by` | INTEGER 空可 → `public.users(id)` ON DELETE SET NULL。名前 `order_item_allocations_confirmed_by_fkey` | `chk_order_item_allocations_confirmed`: `confirmed_by` が入るのは `confirmed_at` が入る時だけ |

新しい表 `order_item_returns`:

| 列 | 型 |
|---|---|
| `id` | SERIAL PRIMARY KEY |
| `allocation_id` | INTEGER NOT NULL、同じ部屋の `order_item_allocations(id)` へ ON DELETE RESTRICT。名前 `order_item_returns_allocation_fkey` |
| `quantity` | INTEGER NOT NULL |
| `disposition` | VARCHAR(20) NOT NULL |
| `restock_condition` | VARCHAR(50) 空可 |
| `restock_own_inventory_id` | INTEGER 空可、同じ部屋の `own_inventory(id)` へ ON DELETE RESTRICT。名前 `order_item_returns_restock_fkey` |
| `inspected_at` | TIMESTAMPTZ NOT NULL DEFAULT NOW() |
| `inspected_by` | INTEGER 空可、`public.users(id)` へ ON DELETE SET NULL。名前 `order_item_returns_inspected_by_fkey` |
| `note` | TEXT 空可 |
| `created_at` | TIMESTAMPTZ NOT NULL DEFAULT NOW() |

守り（名前の頭は `chk_order_item_returns_`）:

- `quantity`: `quantity >= 1`
- `disposition`: `disposition IN ('as_is','changed_condition','discard')`
- `restock`: 次の3つのどれか1つ
    - `discard` で、`restock_own_inventory_id` と `restock_condition` が空
    - `as_is` で、`restock_own_inventory_id` が入る（`restock_condition` は入っても空でもよい）
    - `changed_condition` で、`restock_own_inventory_id` が入り、`restock_condition` が空でも空白だけでもない（NULL の時に CHECK が通らないよう `IS NOT NULL` を明記する）

索引: `idx_order_item_returns_allocation_id`・`idx_order_item_returns_restock_own_inventory_id`。

会社ごとの分離: `tenant_isolation_order_item_allocations`・`tenant_isolation_order_item_returns`。形は `tenant_isolation_invoice_item_sources` と同じで、親をたどって `orders.tenant_id` を比べる。割り当ては `order_items` → `orders`、返品は `order_item_allocations` → `order_items` → `orders`。書く時の条件の有無も手本に合わせる。

説明（COMMENT。同じ文なら飛ばす）:

- `order_item_allocations` の表: 「注文の商品行ごとの仕入元の割り当て。請求書の控えから初期値を作り、仕入れ中ページで確定する。お客様の用紙には載せない。ADR-1098」
- `order_item_returns` の表: 「返品を検品した結果。検品した人が選んだとおりに自社在庫へ戻す。ADR-1098」
- `order_item_allocations.source_kind`・`unit_cost`・`feed_row_id`: `invoice_item_sources` の同じ列と同じ文
- `order_item_allocations.subtotal`: 「払いの小計（円）。1つあたりの払い×数。自動で計算する」
- `order_item_allocations.reserved_qty`: 「この行が自社在庫から取り置いている数。自社在庫の行だけに入る」
- `order_item_allocations.shipped_qty`: 「発送で自社在庫から引いた数。自社在庫の行だけに入る」
- `order_item_returns.disposition`: 「as_is=そのまま戻す、changed_condition=状態を変えて戻す、discard=戻さない」
- `orders.reservation_timing`: 「請求書を発行した時の、取り置きのタイミングの設定の控え」
- `order_items.bundle_size`: `invoice_items.bundle_size` と同じ文
- `order_items.invoice_item_id`: 「元の請求書の商品行。数と単価も一緒に結び、ずれを DB が断る」
- `public.tenant_settings.reservation_timing`: 「自社在庫を取り置くタイミング。on_issue=請求書の発行、on_payment=支払いの受け取り、on_purchase=仕入れの確定、none=取り置きをしない」

`own_inventory` には新しい説明を足さない。

### 2-2. 登録

`scripts/run_all_migrations.sh` の `mr_report_summary` のまとまりのすぐ上、便1の登録の次に、説明の1行と `run_sql` を足す。

### 2-3. 新しい会社の作り方（`tenant.py`）

- 移行と同じ列・守りの名前・索引・分離・説明を持たせる。説明の文は移行と1文字も違えない。
- `orders` の `reservation_timing` と `uq_orders_order_number` は表の定義の中に書く。
- `orders` の `invoice_id` は後ろの `ALTER TABLE` で足している。`uq_orders_invoice_id` と `orders_invoice_fkey` はその文の後に、`fk_order_items_order` と同じ「無ければ足す」DO の塊で足す。
- `invoice_items` と `order_items` は表の定義の中に書く（`order_items` は `invoice_items` の後にある）。
- 新しい表2つは `invoice_item_sources` の表と索引の後に、割り当て、返品の順で置く。説明はその後に置く。
- RLS の有効化と分離の決まりは、便1の2つの表の並びに足す。
- ほかの表・列・役割・権限は変えない。

### 2-4. AI 用の窓の分類（D47）

次の12行を足す。形は同じファイルの今の行に合わせる。

| 表 | 列 | 分類 | 理由 |
|---|---|---|---|
| `order_item_allocations` | `source_kind` | allow | 値の決まり `chk_order_item_allocations_kind` で値が限られる |
| `order_item_allocations` | `source_name`・`unit`・`unit_cost`・`subtotal` | mask | 社外へ出さない値（D47） |
| `order_item_returns` | `disposition` | allow | 値の決まり `chk_order_item_returns_disposition` で値が限られる |
| `order_item_returns` | `restock_condition`・`note` | mask | 社外へ出さない値（D47） |
| `orders` | `reservation_timing` | allow | 値の決まり `chk_orders_reservation_timing` で値が限られる |
| `public.tenant_settings` | `reservation_timing` | allow | 値の決まり `tenant_settings_reservation_timing_check` で値が限られる |
| `order_financials` | `purchase_cost` | mask | 社外へ出さない値（D47） |
| `order_purchase_details` | `purchase_amount` | mask | 社外へ出さない値（D47） |

- 行数は main の今の値に12を足す（1191 → 1203）。違う値なら実物を数えて合わせ、報告に書く。`order_financials`・`order_purchase_details` の2列が既に分類されていたら `NEEDS_DECISION:` で止まる。
- 3行目の注記・`test_ai_cloud_views.py` の期待・tsv も同じにする。
- 書き終えた後、`reference-allowlist.tsv` のその行の sha256 を新しい中身の値に直し、decision_ref の末尾に ` / invoice-order-link card-bin2-db（分類12行追加）` を足す。

## 3. 試験（今ある試験は消さない・弱めない）

`backend/tests/test_order_allocations_migration_pg.py`。使い捨ての DB を作る形・流し方・形の比べ方は `backend/tests/test_item_sources_migration_pg.py` に合わせる。表の定義の写しを試験に書かない。部屋の番号は `tenant_971` から使う。

- (a) 移行を2回流してもエラーにならない。新しい会社の作り方だけの部屋と、この便で足した物を全部外して移行を流した部屋で、列（型・既定値・空の可否・自動計算の式）・守り・索引・分離・説明の差が0件。対象は新しい表2つと `orders`・`order_items`・`invoice_items`。
- (b) 001 と 003 の形: 足した物を外した部屋に `fk_orders_invoice` と `orders_order_number_key` を先に作り、移行を流しても通る。差はこの古い2つだけ。
- (c) 注文: 同じ請求書の注文の2件目、同じ注文番号の2件目が断られる。`invoice_id` が空の注文は2件入る。注文がある請求書は消せない。
- (d) 注文の商品行: 請求書の行と数か単価が違うと断られる。同じ請求書の行の2件目が断られる。請求書の行の側の数や単価だけを後で変えても断られる。`invoice_item_id` が空の行は入る。`bundle_size` 1 は断られる。
- (e) 割り当て: 正しい4通り（自社／在庫表／手入力で登録済み／手入力で登録なし）が入る。`reserved_qty`・`shipped_qty` は、−1、`quantity` を超える数、自社でない行の1が断られる。`subtotal` は払い×数と一致し、払いが空なら空。`subtotal` へ直接書くと断られる。払い 2000000000 × 数 10 でも計算できる。`confirmed_at` が空で `confirmed_by` だけ入る形は断られる。
- (f) 返品: 正しい3通りが入る。破棄で戻し先が入る形、戻すのに戻し先が空の形、`changed_condition` で状態が空・空白だけの形、数0、知らない `disposition` は断られる。
- (g) 消せない: 割り当てがある商品行・注文・自社在庫・仕入元、返品がある割り当て、返品の戻し先の自社在庫。
- (h) アプリの役（`salesanchor_app`）で会社1として読むと、会社2の割り当てと返品が0件。会社2の行へ書き込めない。
- (i) 移行の前に入れた請求書・請求書の行・注文（請求書なし）・注文の行が、件数も値も移行の後と同じ。足した列は空。
- (j) `public.tenant_settings` の今ある行は `on_issue` になる。知らない値は断られる。`orders.reservation_timing` も知らない値は断られる。
- (k) 表の無い部屋と、表が一部だけの部屋を飛ばして最後まで流れる。

(d)(e)(h) は、守りや分離を一時的に外すと落ちることを1回ずつ確かめ、戻して記録する。

見張りの分類表への登録:

- `test_tenant_loop_migration_guard.py` の `_REVIEWED` に `own_database` として1件足す。流す部屋の番号を理由に全部書く。
- 消す文を流す試験の内側の関数は、名前をこの試験だけの名前（`_run_alloc_g` など）にする。`test_shared_db_cleanup_lock_guard.py` が落ちたら、冒頭の「新しく足すときの決まり」に従い `own_database` で登録する。便1の `test_item_sources_migration_pg.py::_run_d` が手本。

## 4. 停止条件と禁止

- 「始める条件」の移行が無ければ `BLOCKED: 便1の移行が main に無い` で終える。
- このカードに無い変更が要る・行の中身がカードと合わない時は、直さずに `NEEDS_DECISION:` で終える。行番号のずれは記録して続ける。
- 今ある試験の期待は、分類の行数だけ直してよい。ほかを直さないと通らない時は止まる。
- PR を作らない。マージしない。main を取り込まない。本番に接続しない。台帳（active-work.d）を commit しない。
- Bash に psql の語を書かない。検索の文字列に、行や表を消す SQL の語を書かない。
- commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 始める条件を見る
    cd 作業場所 && ls migrations/20261229_100000_add_quote_invoice_item_sources.sql
    期待する出力: その名前が1行。

手順2 §2 と §3 を作る。

手順3 使い捨ての PostgreSQL（localhost）で流す
    準備: `.github/workflows/test.yml` の「Create non-superuser role for RLS tests」と同じ形で、DB `jarvis_test_db`、管理の役 `jarvis`、アプリの役 `salesanchor_app` を作る。
    環境変数: `GITHUB_ACTIONS=true`、`ENVIRONMENT=test`、`RLS_ADMIN_DATABASE_URL`、`RLS_TEST_DATABASE_URL`。値の形は test.yml の pytest の段と同じで、ポートだけ合わせる。無いと PostgreSQL の試験が skip になる。
    cd 作業場所/backend && python -m pytest tests/test_order_allocations_migration_pg.py tests/test_item_sources_migration_pg.py tests/test_item_sources_pg.py tests/test_inventory_sources_pg.py tests/test_customer_conversion_pg.py tests/test_lead_merge_pg.py -q --no-cov
    cd 作業場所/backend && python -m pytest tests/test_tenant_loop_migration_guard.py tests/test_shared_db_cleanup_lock_guard.py tests/test_check_tenant_template_shape.py tests/ops/test_ai_cloud_views.py -q --no-cov
    期待する出力: どちらも exit 0、skipped 0。PostgreSQL を立てられない時は飛ばさず報告に書く。

手順4 移行の検査
    cd 作業場所 && python3 scripts/check-migration-value-writes.py repo
    期待する出力: exit 0（sha256 の直し忘れがあると落ちる）。

手順5 commit と push
    §1 のファイルだけを git add で足し、commit する。1行目は `feat: add order allocation and return tables`、末尾は Co-Authored-By の行（Claude Sonnet 5.6、noreply@anthropic.com）。
    cd 作業場所 && git log --oneline -3
    cd 作業場所 && git diff origin/main --numstat
    cd 作業場所 && git push -u origin release/invoice-order-link-bin2-db
    cd 作業場所 && git ls-remote origin release/invoice-order-link-bin2-db
    期待する出力: §1 のファイルとこのカードだけ。push 先の番号が手元の HEAD と同じ。

## 6. 報告

受領確認: 読んだ後、返事の1行目に「カード 便2-DB を受領」と書く。

1. 変えたファイルの一覧と、足した行数・消した行数
2. 試験の結果（合格・失敗・skip の数。(a)〜(k) ごと）
3. 守りを外すと落ちることを確かめた記録
4. カードと実物が違った所
5. 停止した時は、止まった理由の原文
6. 最後の行は `DONE`、`BLOCKED:` 理由、`NEEDS_DECISION:` 内容 のどれか

END OF CARD
