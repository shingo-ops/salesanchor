# カード 便1 — 自社在庫を在庫表に混ぜて出す

- 枝: `release/own-inventory-in-list`
- 設計: `docs/handoff/own-inventory-in-list/design.md`（先に全部読む。§3・§4・§5 が正）
- 目的: 在庫表の1つの表で自社と仕入元の在庫を見られ、DB を見てもどちらか分かるようにする
- 状態: PO 実装承認済み（2026-12-25 チャット「2」「PRマージ、デプロイまで完走させてくれ」）
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成
- マージ: PO 本人の「GO #PR番号」が要る（戻す移行に列を消す文があるため。design §8）。実装役は push で終わる

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・作業場所は公式の道具で作る・push は -u を付ける。どれもこのカードと依頼文に入れた。
「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。

## 1. 直してよいファイル（これ以外は触らない）

1. `migrations/20261225_150000_add_own_inventory_source_kind.sql`（新規）
2. `migrations/20261225_150001_add_own_inventory_source_kind_down.sql`（新規）
3. `scripts/run_all_migrations.sh`（登録の行だけ）
4. `backend/app/services/tenant.py`（own_inventory の表だけ）
5. `migrations/20261024_100300_create_ai_cloud_views.sql`（分類1行と行数の注記）
6. `docs/handoff/cloud-case-ai/stage1-column-class.tsv`（分類1行）・`scripts/migration-guard/reference-allowlist.tsv`（20261024_100300 の1行だけ）
7. `backend/app/services/inventory_sources.py`（新規）
8. `backend/app/services/tcg_result_order.py`
9. `backend/app/routers/inventory_offers.py`
10. `backend/app/schemas/inventory_offers.py`
11. `backend/app/realtime/topics.py`
12. `frontend/src/lib/realtime/topics.ts`
13. `frontend/src/pages/inventory/InventoryPage.tsx`
14. `frontend/src/features/inventory/inventoryColumns.tsx`・`inventoryFormat.ts`・`InventoryRowDrawer.tsx`
15. `frontend/src/features/inventory/OwnInventoryRowPane.tsx`（新規）
16. `frontend/src/locales/ja.json`・`en.json`・`frontend/scripts/error-text-next-action-baseline.json`（`inventory.distributionOff` の1行を消すだけ）
17. `frontend/api-contract/openapi.json`（道具で作り直す）
18. 試験: `backend/tests/test_inventory_distribution_rows.py`・`test_inventory_distribution_rows_pg.py`・`test_own_inventory_pg.py`・`test_realtime_topics.py`・`test_tenant_loop_migration_guard.py`・`test_read_probe_tables.py`（関数の一覧に2行足すだけ）・`backend/tests/ops/test_ai_cloud_views.py`・`backend/tests/test_inventory_sources_pg.py`（新規）、`frontend/src/pages/inventory/` と `frontend/src/features/inventory/` の `*.test.ts(x)`

`tcg_distribution_svc.py`・`viewer.py`・GAS は1文字も触らない。

## 2. 変更

### 2-1. DB

- 移行は `20261223_143700` と同じ形で会社の部屋を回す。`ADD COLUMN IF NOT EXISTS source_kind VARCHAR(10) NOT NULL DEFAULT 'A_own' CONSTRAINT chk_own_inventory_source_kind CHECK (source_kind = 'A_own')`。
- 列の追加と説明付けは、別々の DO の塊に分ける（列の追加で取る強い鍵を、説明付けの間も握らないため）。
- 2つ目の塊で design §5 の説明を3つの表に付ける。`obj_description` が同じ文なら飛ばす。`public.analysis_results` と `public.inventory` は無ければ飛ばす。`own_inventory.source_kind` の列にも「在庫の出どころ。A_own=自社在庫。仕入元側は B_feed」と付ける。
- 戻す移行は列を外すだけ（`DROP COLUMN IF EXISTS`、CASCADE は使わない）。先頭に手動だけの注記と、流す順を書く: AI 用の窓を外す2本（20261024_100200・20261017_125900）→ この移行 → 窓を作る2本（20261017_130100・20261024_100300）。窓が列を使っているので、順を守らないと止まる。
- `run_all_migrations.sh` は末尾の並び（`mr_report_summary` の上）に、20261223_143700 と同じ書き方で足す。
- `tenant.py` は `reserved_qty` などと同じ表の中に、同じ列・同じ制約の名前で足す（`note_en` の後）。索引の後に、`own_inventory` の表と `source_kind` の列の COMMENT も移行と同じ文で足す。
- 分類は `('tenant_*','own_inventory',ARRAY['source_kind'],'allow','値の決まり chk_own_inventory_source_kind で値が限られる')`。行数は 1176 → 1177（注記と試験の両方）。tsv も同じ形で足す。
- `20261024_100300` を書き終えた後、`reference-allowlist.tsv` のその行の sha256 を新しい中身の値に直す。同じ行の decision_ref の末尾に ` / own-inventory-in-list card-bin1（分類1行追加: own_inventory.source_kind）` を足す。直さないと CI の Migration Guard（確認8と全件走査）が落ちる。

### 2-2. 自社の行（`inventory_sources.py`）

- 定数 `SOURCE_KIND_OWN = "A_own"`、`SOURCE_KIND_FEED = "B_feed"`、`OWN_SUPPLIER_TOKEN = "own"`。
- `own_inventory_rows_select()` は、`distribution_final_select_plain()` が出す列と同じ名前・順番・型に、末尾の `source_kind text`・`own_inventory_id integer` を足した SELECT を返す。`FROM own_inventory oi JOIN public.products p` と `LEFT JOIN public.type_master ser`、`WHERE oi.tenant_id = :own_tenant_id AND oi.status = 'active' AND oi.available_qty > 0`。
- 列は次の26個をこの順で出す（1〜24 は `_distribution_final_select` と同じ名前と順）。

| 番 | 列 | 式 |
|---|---|---|
| 1 | posted_at | `''::text` |
| 2 | mark | `COALESCE(p.mark, '')` |
| 3 | japanese_title | `COALESCE(p.name, '')` |
| 4 | english_title | `COALESCE(p.name_en, '')` |
| 5 | condition | `oi.condition` |
| 6 | unit_price | `COALESCE(ROUND(oi.unit_price)::bigint::text, '')` |
| 7 | quantity | `oi.available_qty::text` |
| 8 | note_ja | `COALESCE(oi.note_ja, '')` |
| 9 | status | `OFFER_TYPE_TO_STATUS["in_stock"]` の値を `::text` |
| 10 | release_date | `COALESCE(p.release_date::text, '')` |
| 11 | series | `COALESCE(ser.name_ja, '')` |
| 12 | provider | `''::text` |
| 13 | search_keywords | 配信行と同じ string_agg の式（`tcg_distribution_svc.py:338`） |
| 14 | ship_ja | `''::text` |
| 15 | posted_ts | `NULL::timestamptz` |
| 16 | row_key | `CONCAT('own-', oi.id)` |
| 17 | product_id | `oi.product_id` |
| 18 | supplier_id | `NULL::integer` |
| 19 | unit_canonical | `''::text` |
| 20 | price_num | `oi.unit_price` |
| 21 | qty_num | `oi.available_qty::numeric` |
| 22 | merged_count | `1` |
| 23 | sort_ord | `oi.id::bigint` |
| 24 | extraction_item_ids | `ARRAY[]::text[]` |
| 25 | source_kind | `'A_own'::text`（定数から作る） |
| 26 | own_inventory_id | `oi.id` |

- `own_inventory` はスキーマ名を付けずに書く。
- 一覧の SELECT は `oi.source_kind` を読まない。本番は新しいサーバーへの切替（`.github/workflows/deploy.yml:540`）が移行（同 `:1168`）より先なので、読むと移行が終わるまで全社の在庫表が 500 になる。値は CHECK で1つに決まるので結果は同じ。理由をコードの注記にも1行書く。

### 2-3. 並びと受け口

- `tcg_result_order.py`: 状態の価値順の式を `condition_rank_sql(column: str) -> str` に切り出し、`result_order_sql()` は `condition_rank_sql("cr.canonical")` を使う。`result_order_sql()` の出力は1文字も変えない（今ある SHA-256 の試験で確かめる）。
- `_build_inventory_view_sql` に省略できる引数 `own_select: str | None = None` を足す。None のとき、出す SQL は今と同じ。
- 渡されたとき: `rows_main` を「配信行に `'B_feed'::text`・`NULL::integer` を足したもの UNION ALL own_select」にし、sort_ord を付け直す。順は `pp.release_date DESC NULLS LAST, 商品番号 ASC NULLS LAST, condition_rank_sql(状態の列), 状態の列 COLLATE "C" ASC NULLS LAST, 自社が先, 元の sort_ord`。商品番号は配信行の並びと同じ `products.id`（結合した側）を使う。`rows_plain` にも同じ形で足す（並びの付け直しは要らない）。
- 自社が先頭になるのは既定の並び（発売日）のとき。単価や数量などの列で並べ替えたときは、同じ商品・同じ状態の中で、自社の行もその列の値の順に入る。`_build_view_order_by` は変えない。
- 受け口は `tenant_id: int = Depends(get_current_tenant)` を足し、いつも own_select と `own_tenant_id` を渡す。
- `max_age_hours` が None のとき、即返すのをやめ、配信行を0件にして（age_condition に ` AND FALSE`）自社の行だけ返す。`window_hours` は None のまま。設定が None でも 500 にしない。
- `_build_view_filters`: `supplier_ids` の CSV に `own` があれば自社の行も通す。`own` だけなら自社だけ。整数も `own` も無ければ今と同じ扱い。`hide_supplier_ids` は `(d.supplier_id IS NULL OR …)` の形にせず、`d.source_kind = 'A_own' OR 今の条件` とする。どちらの条件も OR を含むので、全体を必ず `( … )` で囲む（条件どうしは AND でつなぐため、囲まないとほかの絞り込みが効かなくなる）。形は、`own` だけ `(d.source_kind = 'A_own')`、`own` と仕入元の番号 `(d.source_kind = 'A_own' OR 今の条件)`、隠す側 `(d.source_kind = 'A_own' OR 今の条件)`。own_select 無しで `_build_view_filters` を使う今の試験の期待が変わる所は、`own_enabled: bool = False` の引数で分け、受け口だけ True を渡す。
- 行を返す形: `source_kind: Literal["A_own","B_feed"]`、`own_inventory_id: int | None`。`supplier_id`・`unit_price`・`offered_at`・`posted_at` を空にできる型にする。自社の行の単価が NULL なら None。仕入元の行の値は今と同じ。
- 形態（unit）で絞ると自社の行は出ない。自社在庫は形態を持たないため（design §4）。
- 候補の suppliers は supplier_id が None の行を除く。分類と状態の候補には自社の行も入れる。

### 2-4. 合図

- `TOPIC_OWN_INVENTORY = "own.inventory"`。own-inventory の書き込み7経路を `_PENDING` から `WRITE_ROUTE_TOPICS`（SCOPE_TENANT）へ移す。`import/preview` は書かないので今のまま。
- 画面側 `ownInventory: "own.inventory"`。在庫表の購読 `INVENTORY_TOPICS` に足す。

### 2-5. 画面

- 提供者の列: `source_kind === "A_own"` なら `<Badge variant="info" size="sm">` で `t("inventory.ownInventory")`。時刻は出さない。単価が null なら「-」（今ある空の表し方があればそれを使う）。スマホのボタンの列（`buildInventoryRawTextColumn`）は自社の行でも同じボタンを出し、押すと同じ `onOpen` で開く。自社の行の `aria-label` は `t("inventory.ownRowOpenButton")`、絵は今ある `PAGE_ICONS.inventory`。仕入元の行は今のまま。
- 提供者の絞り込み: PC とスマホに渡す選択肢の先頭に `{ value: "own", label: t("inventory.ownInventory") }`。共有の条件を作る2か所には、今までの仕入元だけの選択肢を渡す。
- `InventoryRowDrawer`: 自社の行なら最初に `OwnInventoryRowPane` を返す（super admin も同じ）。中身は Drawer・Stack・ReadOnlyField・LoadingBlock・Callout だけで組み、値は `useApiQuery` で `GET /own-inventory/{id}` から読む。Drawer の `title` は `t("inventory.ownInventory")`。項目とラベルの鍵は順に、商品 `ownInventory.col.product`、状態 `ownInventory.col.condition`、在庫数 `ownInventory.physicalQty`、引当済み `ownInventory.reservedQty`、利用可能数 `ownInventory.availableQty`、単価 `ownInventory.col.unitPrice`、備考 `ownInventory.noteJa`。どれも今ある鍵で、ラベルの鍵は新しく足さない。商品名は `OwnInventoryPage.tsx:123-126` と同じ出し方（英語表示なら英語名、無ければ日本語名、商品コード、番号の順）。単価は同 `:320` と同じで、空なら文字の「-」を渡す（`ReadOnlyField` は値が空だと「未登録」と出し、一覧の「-」と食い違うため）。404 は新しい鍵 `inventory.ownRowNotFound`、ほかの失敗は `inventory.ownRowLoadError`（文は design §5 の表）。
- 新しい CSS・直書きの色・直書きの文字は使わない。
- 文言は design §5 の表の6つの鍵のとおりにする。`inventory.distributionOff` は失敗の文でなくなるので、`error-text-next-action-baseline.json` からその1行を消す。

## 3. 試験（今ある試験は消さない・弱めない）

`test_inventory_sources_pg.py`（本物の PostgreSQL。土台の作り方は `test_own_inventory_pg.py` と `test_inventory_distribution_rows_pg.py` に合わせる）

- (a) active・在庫10・引当3 の行が1行で出て、数は7、`source_kind` は A_own、番号は `own-` に行の id を付けたもの。inactive・sold_out・利用可能0 の行は出ない。
- (b) `supplier_ids=own` は自社だけ、`own` と仕入元の番号なら両方、仕入元の番号だけなら自社なし。`hide_supplier_ids` に仕入元を入れても自社を残す。上の3つの形それぞれに、どの行にも当たらない分類の絞り込みを重ねると0件になる（OR の囲み忘れを見つけるため）。
- (c) 同じ表に会社1と会社2の行を入れ、会社1で読むと会社2の行が0件（superuser の接続で RLS が効かない状態でも0件）。
- (d) 仕入元の行を、発売日が違う商品2つ・状態2つ・同じ投稿でまとまる組1つを含む6行以上で作る。自社0件で、own_select ありと無しの SQL を流し、行の番号の並び・件数・候補が完全に一致し、期限の秒の差が1以内。まとめあり・なしの両方。
- (e) 単価 NULL の行で受け口が 200、unit_price は null。最安の印は単価 NULL の行に付かない。
- (f) 自社1行と、いまの時刻に投稿された仕入元1行を入れ、設定 `max_age_hours` を無しにして受け口を呼ぶ。返る行は自社の1行だけ、total は1、window_hours は null。
- (g) `fresh_only=true` でも自社の行が出る。形態で絞ると自社の行は出ない。
- (h) 既定の並びでは、同じ商品・同じ状態の中で自社が先頭。単価の昇順では単価の値の順に入る。
- (i) 移行を2回流しても同じ。`source_kind='B_feed'` の挿入は CHECK で落ちる。新しい会社の作り方（bootstrap）と移行の後で、列の型・既定値・制約の名前が一致。3つの表の説明が付き、新しい会社の作り方でも own_inventory の説明が付く。
- (p) 列 `source_kind` がまだ無い own_inventory でも受け口が 200 を返し、自社の行の source_kind は A_own（切替が移行より先に来る時間の再現）。

ほか

- (j) `viewer.py` と `tasks/viewer_inventory_cache.py` と `tcg_distribution_svc.py` が `inventory_sources` を読み込まないことをソースで確かめる。
- (k) 7経路が `own.inventory` を会社の範囲で出し、`import/preview` は出さない。
- (l) 画面: 自社の行に印・時刻なし・単価「-」。仕入元の行に印なし。
- (m) 画面: 「自社在庫」を選ぶと `supplier_ids=own` を送る。共有の条件の選択肢には出ない。
- (n) 画面: 自社の行を開くと `/own-inventory/{id}` を読み、原文と解析を読まない。スマホ幅でも、自社の行のボタンを押すと同じ中身が開く。
- (o) 画面: `own.inventory` の合図で一覧を取り直す。

- 今ある `test_read_probe_tables.py` の `INVENTORY_FUNCTIONS` に、`backend/app/services/inventory_sources.py` の `own_inventory_rows_select` と、`backend/app/services/tcg_result_order.py` の `condition_rank_sql` を足す。`READ_PROBE_TABLES` は変えない（会社ごとの表は計測の対象外。スキーマ名なしの `own_inventory` はこの試験の拾い出しに当たらない）。試験は関数の原文から `public.表名` を拾うので、この2つの関数の説明文に、読まない表の名前を `public.` 付きで書かない。

(b)(c)(d)(f)(p) は、条件を一時的に外すと落ちることを1回ずつ確かめ、戻して記録する。

## 4. 停止条件と禁止

- このカードに無い変更が要る・行の中身がカードと合わない時は、直さずに `NEEDS_DECISION:` で終える。行番号のずれは記録して続ける。
- 今ある試験の期待は、行の型に項目が増えた分と、合図の経路の一覧と、分類の行数と、次の2つだけ直してよい。ほかを直さないと通らない時は止まる。
    1. `test_inventory_distribution_rows.py:102` の SHA-256（`_VIEW_SQL_BEFORE`）: 値は変えない。比べる相手を、受け口の SQL から `_build_inventory_view_sql(own_select=None)` が作る SQL に替える（受け口と同じ引数で組み立てる）。加えて、受け口の SQL が fresh_only の指定なしと `fresh_only=False` で同じこと、受け口の SQL が同じ引数の `distribution_rows_parts` の head で始まることも確かめる（受け口が渡す前半を固定するため）。`_GOLDEN` は触らない。
    2. 同 `:235` の「配信設定が無いと空」: 即返しをやめるので、DB の代役が空の結果を返す形にし、`total` 0・`items` 空・`window_hours` null の期待は変えない。
- PR を作らない。マージしない。本番に接続しない。台帳（active-work.d）を commit しない。
- Bash に psql の語を書かない。commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 §2 と §3 を作る。

手順2 型を作り直す
    cd 作業場所/backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci && npm run generate:api-types
    期待する出力: 差分は在庫表の行の型と supplier_ids の説明だけ。

手順3 使い捨ての PostgreSQL（localhost）で流す
    準備: `.github/workflows/test.yml` の「Create non-superuser role for RLS tests」と同じ形で、DB `jarvis_test_db`、管理の役 `jarvis`、アプリの役 `salesanchor_app`（NOSUPERUSER・NOBYPASSRLS）を作る。
    環境変数: `GITHUB_ACTIONS=true`、`ENVIRONMENT=test`、`RLS_ADMIN_DATABASE_URL`（jarvis で接続）、`RLS_TEST_DATABASE_URL`（salesanchor_app で接続）。値の形は test.yml の pytest の段と同じで、ポートだけ合わせる。無いと PostgreSQL の試験が全部 skip になる。
    cd 作業場所/backend && python -m pytest tests/test_inventory_sources_pg.py tests/test_inventory_distribution_rows.py tests/test_inventory_distribution_rows_pg.py tests/test_own_inventory.py tests/test_own_inventory_pg.py tests/test_realtime_topics.py tests/test_tenant_loop_migration_guard.py tests/test_read_probe_tables.py tests/ops/test_ai_cloud_views.py -q --no-cov
    期待する出力: exit 0、skipped 0。PostgreSQL を立てられない時は飛ばさず報告に書く。

    cd 作業場所 && python3 scripts/check-migration-value-writes.py repo
    期待する出力: exit 0（sha256 の直し忘れがあると落ちる）。

手順4 画面側の検査
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run src/pages/inventory src/features/inventory src/lib
    期待する出力: どれも exit 0。

手順5 commit と push
    git add で §1 のファイルだけを足し、`git commit -F` で commit する（1行目 `feat: show own stock in the inventory list with an explicit source`、末尾 `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）。
    cd 作業場所 && git diff origin/main --numstat
    cd 作業場所 && git push -u origin release/own-inventory-in-list
    cd 作業場所 && git ls-remote origin release/own-inventory-in-list
    期待する出力: §1 のファイルと設計の docs だけ。push した番号が手元の commit と同じ。

## 6. 報告

- 受領確認: 最初に「カード 便1 を受領」と1行書く。
- 完了報告に手順2〜5 の結果の行と、(a)〜(p) と試験の名前の対応を書く。
- 止まった時は、手順の番号・最後のコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

END OF CARD
