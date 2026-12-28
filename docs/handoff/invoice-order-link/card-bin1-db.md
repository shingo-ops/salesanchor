---
mode: handoff
---
# カード 便1-DB — 見積と請求書に仕入元の控えを持つ表と列を足す

- 枝: `release/invoice-order-link-bin1-db`
- 設計: `docs/handoff/invoice-order-link/design.md`（先に全部読む。§3-1・§3-2・D8・D33・D47・D53・D58・§5・§8 が正）
- 目的: 見積と請求書の商品行ごとに、選んだ仕入元・数・払いを DB に残せるようにする
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 始める条件: PR 6016（自社在庫の単位とまとめの数）が main に入り、本番に反映されていること。入る前は始めない
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる
- この便は表と列だけ。受け口と画面は次のコードの便で直す（新しいサーバーへの切替が移行より先に走るため）

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・07-migration.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・移行は一覧に登録する・自分の担当の表だけを数える・push は -u を付ける。どれもこのカードに入れた。
「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。

## 1. 直してよいファイル（これ以外は触らない）

1. `migrations/20261229_100000_add_quote_invoice_item_sources.sql`（新規。main に同じか後の番号があれば、最後の番号より後に付け直して報告に書く）
2. `scripts/run_all_migrations.sh`（登録の行だけ）
3. `backend/app/services/tenant.py`（§2-3 の所だけ）
4. `migrations/20261024_100300_create_ai_cloud_views.sql`（分類の行と、3行目の行数の注記）
5. `docs/handoff/cloud-case-ai/stage1-column-class.tsv`（分類の行）・`scripts/migration-guard/reference-allowlist.tsv`（20261024_100300 の1行だけ）
6. `backend/tests/ops/test_ai_cloud_views.py`（行数の期待だけ）
7. `backend/tests/test_tenant_loop_migration_guard.py`（`_REVIEWED` に新しい試験の1件だけ）
8. `backend/tests/test_item_sources_migration_pg.py`（新規）
9. `backend/tests/test_inventory_sources_pg.py`（52行目の文の数の期待を 4 から 5 へ直すだけ。`own_inventory.unit_price` の説明文が1つ増えるため。5 以外になったら直さずに止まって報告する）

受け口・画面・型の書き出し・ほかの移行は1文字も触らない。

## 2. 変更

### 2-1. 移行（`tenant_数字` の部屋を全部回す。何度流しても同じ）

形は `migrations/20261126_100000_create_calendar_categories.sql` に合わせる。許可は `20260605_040000` の既定の許可で自動で付くので、GRANT は書かない。

共通:

- 部屋ごとに、相手の表（`quotes`・`quote_items`・`invoices`・`invoice_items`・`own_inventory`）のどれかが無ければ飛ばす。
- 今ある表への列の追加・守りの追加・説明付けは、もう在れば実行しない（鍵を取らないため。ADR-1037）。
- 列と守りの追加、新しい表、説明付けは、別々の DO の塊に分ける。
- データは1行も入れない・直さない（ADR-155）。

今ある表に足す列:

| 表 | 列 | 型 | 守りの名前と条件 |
|---|---|---|---|
| `quotes` | `internal_note` | TEXT（空可） | なし |
| `invoices` | `internal_note` | TEXT（空可） | なし |
| `quote_items` | `bundle_size` | INTEGER（空可） | `chk_quote_items_bundle_size`: `bundle_size IS NULL OR bundle_size >= 2` |
| `invoice_items` | `bundle_size` | INTEGER（空可） | `chk_invoice_items_bundle_size`: 同じ |
| `public.tenant_settings` | `invoice_show_supplier_names` | BOOLEAN NOT NULL DEFAULT TRUE | なし |
| `public.tenant_settings` | `orders_show_supplier_names` | BOOLEAN NOT NULL DEFAULT TRUE | なし |

`public.tenant_settings` の2列は `ADD COLUMN IF NOT EXISTS` を1つの文で流す（前例 `migrations/20261216_100000_add_inventory_shared_settings.sql`）。この2列には `pg_attribute` などの存在確認の文を付けない（確認 8 に止められる。例外の一覧にも足さない）。

新しい表 `quote_item_sources`。`invoice_item_sources` は、親の列を `invoice_item_id`、親の表を `invoice_items` に替え、名前の頭を `invoice_item_sources` に替えた同じ形:

| 列 | 型 |
|---|---|
| `id` | SERIAL PRIMARY KEY |
| `quote_item_id` | INTEGER NOT NULL、同じ部屋の `quote_items(id)` へ ON DELETE CASCADE。名前 `quote_item_sources_item_fkey` |
| `source_kind` | VARCHAR(10) NOT NULL |
| `supplier_id` | INTEGER 空可、`public.suppliers(id)` へ ON DELETE RESTRICT。名前 `quote_item_sources_supplier_fkey` |
| `own_inventory_id` | INTEGER 空可、同じ部屋の `own_inventory(id)` へ ON DELETE RESTRICT。名前 `quote_item_sources_own_inventory_fkey` |
| `source_name` | VARCHAR(255) NOT NULL |
| `quantity` | INTEGER NOT NULL |
| `unit_cost` | INTEGER 空可 |
| `feed_row_id` | UUID 空可（外部キーにしない） |
| `feed_posted_at` | TIMESTAMPTZ 空可 |
| `unit` | VARCHAR(50) 空可 |
| `bundle_size` | INTEGER 空可 |
| `sort_order` | INTEGER NOT NULL DEFAULT 0 |
| `created_at` | TIMESTAMPTZ NOT NULL DEFAULT NOW() |
| `updated_at` | TIMESTAMPTZ NOT NULL DEFAULT NOW() |

守り（名前の頭は `chk_quote_item_sources_`）:

- `kind`: `source_kind IN ('A_own','B_feed','C_manual')`
- `name`: `btrim(source_name) <> ''`
- `quantity`: `quantity >= 1`
- `unit_cost`: `unit_cost IS NULL OR unit_cost >= 0`
- `bundle_size`: `bundle_size IS NULL OR bundle_size >= 2`
- `ref`: 次の3つのどれか1つ
    - `source_kind = 'A_own'` で、`own_inventory_id` が入り、`supplier_id`・`feed_row_id`・`feed_posted_at` が空
    - `source_kind = 'B_feed'` で、`supplier_id` と `feed_row_id` が入り、`own_inventory_id` が空
    - `source_kind = 'C_manual'` で、`own_inventory_id`・`feed_row_id`・`feed_posted_at` が空（`supplier_id` は入っても空でもよい）

索引: 親の列・`supplier_id`・`own_inventory_id` に1つずつ。名前は `idx_quote_item_sources_` ＋ 列の名前。

会社ごとの分離: 両方の表で RLS を有効にし、`tenant_isolation_quote_item_sources`・`tenant_isolation_invoice_item_sources` を付ける。形は `tenant.py` の `tenant_isolation_quote_items` と同じで、親の行から見積（請求書）までたどって `tenant_id` を比べる。FORCE は付けない（明細の表と同じ）。

説明（COMMENT。`obj_description`・`col_description` が同じ文なら飛ばす）:

- `quote_item_sources` の表: 「見積の商品行ごとに選んだ仕入元の控え。お客様の用紙には載せない。ADR-1098」
- `invoice_item_sources` の表: 「請求書の商品行ごとに選んだ仕入元の控え。発行した時点の選択をそのまま残す。お客様の用紙には載せない。ADR-1098」
- 両方の `source_kind`: 「A_own=自社在庫、B_feed=在庫表の仕入元の行、C_manual=在庫表の行を選ばずに入れた仕入元」
- 両方の `unit_cost`: 「1つあたりの払い（円）。自社在庫の行は、自社在庫の単価＝仕入れた値段」
- 両方の `feed_row_id`: 「選んだ在庫表の行の番号の控え。在庫の行は入れ替わるので外部キーにしない」
- `quotes.internal_note`・`invoices.internal_note`: 「備考（社内用）。お客様の用紙には載せない」
- `quote_items.bundle_size`・`invoice_items.bundle_size`: 「まとめの数。空はまとめ無し。数量はまとめ1つを1と数える。ADR-1027」
- `own_inventory.unit_price`: 「仕入れた値段（円）。売る値段ではない」
- `public.tenant_settings.invoice_show_supplier_names`: 「見積と請求書の作成画面で仕入元名を出すか」
- `public.tenant_settings.orders_show_supplier_names`: 「受注管理で仕入元名を出すか」

戻し用の移行は作らない。設計 §8 のとおり、戻す時は受け口と画面を戻し、足した表と列は残す。

### 2-2. 登録

`scripts/run_all_migrations.sh` の `mr_report_summary` のすぐ上に、直前の登録と同じ形（説明の1行と `run_sql`）で足す。

### 2-3. 新しい会社の作り方（`tenant.py`）

- `quotes`・`invoices`・`quote_items`・`invoice_items` に、同じ列・同じ守りの名前を足す。
- 新しい表2つは、`own_inventory` の表と索引と説明の後に置く（先に置くと、参照先がまだ無くて失敗する）。
- RLS の有効化と分離の決まりは、`quote_items`・`invoice_items` の並びに足す。
- 会社ごとの表の説明の文は、移行と1文字も違えない。
- 比べるのは名前・型・既定値・空の可否・守り・索引・分離・説明。列の並び順は比べない。
- 見積・請求書・自社在庫の、ほかの列は変えない。

### 2-4. AI 用の窓の分類（D47）

次の11列分を足す。形は同じファイルの今の行に合わせる。

| 表 | 列 | 分類 | 理由 |
|---|---|---|---|
| `quote_item_sources`・`invoice_item_sources` | `source_kind` | allow | 値の決まり（それぞれの `kind` の守りの名前）で値が限られる |
| 同 | `source_name`・`unit_cost`・`unit` | mask | 社外へ出さない値（D47）。`unit` は値の決まりが無い |
| `quotes`・`invoices` | `internal_note` | mask | 社外へ出さない値（D47） |
| `own_inventory` | `unit_price` | mask | 社外へ出さない値（D47） |

- 行数は、main の今の値に11を足す（PR 6016 が入った main なら 1180 → 1191）。違う値なら、実物を数えて合わせ、報告に書く。
- 3行目の注記と `test_ai_cloud_views.py` の期待を同じ値にし、tsv にも同じ11列を足す。
- 書き終えた後、`reference-allowlist.tsv` のその行の sha256 を新しい中身の値に直し、decision_ref の末尾に ` / invoice-order-link card-bin1-db（分類11列追加）` を足す。

## 3. 試験（今ある試験は消さない・弱めない）

`backend/tests/test_item_sources_migration_pg.py`（本物の PostgreSQL。使い捨ての DB を作る形は `test_inventory_sources_pg.py` の `test_i_…` に合わせる。表の定義の写しを試験に書かない）

- (a) 移行を2回流してもエラーにならない。新しい会社の作り方だけで作った部屋と、足した物を全部外して移行を流した部屋で、列・守り・索引・分離・説明の差が0件（対象は新しい表2つと `quotes`・`invoices`・`quote_items`・`invoice_items`・`own_inventory`）。
- (b) `ref` の守り: 正しい形の4通り（自社／在庫表／手入力で登録済み／手入力で登録なし）が入り、間違いの形（自社に `supplier_id`、在庫表で `feed_row_id` が空、手入力に `own_inventory_id`、知らない `source_kind`）はどれも断られる。
- (c) `quantity` 0、`unit_cost` −1、`bundle_size` 1、空白だけの `source_name` は断られる。`unit_cost` の空と0は入る。
- (d) 商品行を消すと控えも消える。控えがある自社在庫の行と仕入元は消せない。
- (e) アプリの役（`salesanchor_app`）で会社1として読むと、会社2の控えが0件。書く時も会社2の商品行へは入れられない。
- (f) 移行の前に入れた見積と請求書の行が、移行の後も件数・値とも同じで、足した列は空。
- (g) `public.tenant_settings` の今ある行で、2つの設定がどちらも true になる。
- (h) 表の無い部屋（`tenant_963` のような空の部屋）を飛ばして最後まで流れる。

(b)(e) は、守りや分離を一時的に外すと落ちることを1回ずつ確かめ、戻して記録する。

`_REVIEWED` には、使い捨て DB（`own_database`）として1件足す。

## 4. 停止条件と禁止

- 始める前に、main の `own_inventory` に `unit` と `bundle_size` があることを見る。無ければ `BLOCKED: PR 6016 が main に無い` で終える。
- このカードに無い変更が要る・行の中身がカードと合わない時は、直さずに `NEEDS_DECISION:` で終える。行番号のずれは記録して続ける。
- 今ある試験の期待は、分類の行数だけ直してよい。ほかを直さないと通らない時は止まる。
- 表・列を消す文を移行に書かない。
- PR を作らない。マージしない。main を取り込まない。本番に接続しない。台帳（active-work.d）を commit しない。
- Bash に psql の語を書かない。commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 始める条件を見る
    cd 作業場所 && grep -n "bundle_size" backend/app/services/tenant.py
    期待する出力: own_inventory の中に1行以上。

手順2 §2 と §3 を作る。

手順3 使い捨ての PostgreSQL（localhost）で流す
    準備: `.github/workflows/test.yml` の「Create non-superuser role for RLS tests」と同じ形で、DB `jarvis_test_db`、管理の役 `jarvis`、アプリの役 `salesanchor_app`（NOSUPERUSER・NOBYPASSRLS）を作る。
    環境変数: `GITHUB_ACTIONS=true`、`ENVIRONMENT=test`、`RLS_ADMIN_DATABASE_URL`（jarvis で接続）、`RLS_TEST_DATABASE_URL`（salesanchor_app で接続）。値の形は test.yml の pytest の段と同じで、ポートだけ合わせる。無いと PostgreSQL の試験が全部 skip になる。
    cd 作業場所/backend && python -m pytest tests/test_item_sources_migration_pg.py tests/test_inventory_sources_pg.py tests/test_own_inventory_pg.py tests/test_tenant_loop_migration_guard.py tests/ops/test_ai_cloud_views.py -q --no-cov
    期待する出力: exit 0、skipped 0。PostgreSQL を立てられない時は飛ばさず報告に書く。

手順4 移行の検査
    cd 作業場所 && python3 scripts/check-migration-value-writes.py repo
    期待する出力: exit 0（sha256 の直し忘れがあると落ちる）。

手順5 commit と push
    git add で §1 のファイルだけを足し、`git commit -F` で commit する（1行目 `feat: add per-line supplier source tables for quotes and invoices`、末尾 `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）。
    cd 作業場所 && git diff origin/main --numstat
    cd 作業場所 && git push -u origin release/invoice-order-link-bin1-db
    cd 作業場所 && git ls-remote origin release/invoice-order-link-bin1-db
    期待する出力: §1 のファイルだけ。push した番号が手元の commit と同じ。

## 6. 報告

- 受領確認: 最初に「カード 便1-DB を受領」と1行書く。
- 完了報告に手順1〜5 の結果の行と、(a)〜(h) と試験の名前の対応を書く。
- 止まった時は、手順の番号・最後のコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

## 7. 審査の後の直し（2026-12-28。試験 (h) だけ）

- 理由: 試験 (h) が、相手の表の定義を自分で書いている。§3 の「表の定義の写しを試験に書かない」に反し、自動の確かめ（test-schema-dup）も赤になった。
- 直すファイルは `backend/tests/test_item_sources_migration_pg.py` だけ。直す所は `test_h_rooms_without_the_tables_are_skipped` と、要る時だけ先頭の説明と定数。
- 変更後の形:
  1. `tenant_963` は今と同じ空の部屋のまま。
  2. `tenant_964` は `bootstrap_tenant_schema(admin, 964)` で普通に作る（取引を開く前に呼ぶ）。
  3. `_strip` で `tenant_964` と `tenant_962` の足した物を外す。そのあと `ALTER TABLE tenant_964.own_inventory RENAME TO own_inventory_moved` で名前を変えて「一部だけの部屋」にする。表は消さない。移行は表の名前の有無で部屋を飛ばすので、名前を変えれば同じ条件を試せる（1回目の依頼は、表を消す形にしていてクラウドの見張りに止められた。消さない形に設計を改めた）。
  4. 移行の前後で、`tenant_963` と `tenant_964` の列の一覧（表の名前と列の名前）が同じことを確かめる。前の一覧について、`tenant_963` の行が0件、`tenant_964` に `quotes` がある、`quotes` と `invoices` に `internal_note` が無い、`quote_items` と `invoice_items` に `bundle_size` が無い、も確かめる。
  5. `tenant_962` に新しい表ができることを、今と同じように確かめる。
- 文字列を分けて書くなど、点検を避けるだけの直しはしない。ほかの試験は変えない。
- 確かめ方: この試験ファイルの全部と、`.github/workflows/` にある test-schema-dup の点検と同じ命令を流す。

## 8. 審査の後の直し 2（見張りの分類表への登録だけ）

必須の試験 `backend/tests/test_shared_db_cleanup_lock_guard.py::test_every_shared_db_cleanup_is_classified` が落ちた。試験 (d) の「仕入元を消そうとして断られる」文が、分類表に無いため。文は、試験が自分で作った使い捨て DB の中だけで流れる。見張りの冒頭の「新しく足すときの決まり」2 の手順で登録する。

直してよいファイルは次の3つだけ。

1. `backend/tests/test_item_sources_migration_pg.py`: 試験 (d) の中の関数 `_run` の名前を `_run_d` に変える（定義と `asyncio.run` の2か所）。ほかの試験の `_run` は変えない。登録が (d) だけに効くようにするため。
2. `backend/tests/test_shared_db_cleanup_lock_guard.py`: `_REVIEWED` に1件だけ足す。場所は `test_ai_credentials_pg.py::` の行のまとまりの後。見張りの決まり・正規表現・ほかの行は変えない。
   - 名前: `test_item_sources_migration_pg.py::_run_d`
   - 分類: `own_database`
   - 理由: `_database() が CREATE DATABASE した使い捨て DB（:行番号）。文は外部キーに断られる前提の確認で、その DB への接続（:行番号）`。行番号は直した後の実物に合わせる。
3. `backend/tests/test_tenant_loop_migration_guard.py`: この試験ファイルの `_REVIEWED` の理由の文だけ、`963`（空の部屋）と `964`（一部だけの部屋）にも流すことを書き足す。ほかの行は変えない。

確かめること（件数を報告に書く）:

- 上の3つの試験ファイルの全部が合格する。
- 登録の行だけを一時的に外すと、分類の試験が落ちることを1回確かめ、戻す。

END OF CARD
