---
mode: handoff
---
# 実装カード 便2: 在庫表の自社の行の見え方・式の1か所化・セット数の列・カスタム条件の自社在庫

親: [design.md](./design.md)（§13-2 が正・§13-5 の審査）・[recon.md](./recon.md)（§7 追記2）

- 状態: PO 実装承認済み（2026-12-28 チャット「1」= design §9 を決定・3便で本番まで。「PRマージ、デプロイまで完走させてくれ」。2026-12-30 PO「1」= まとめる仕組みの設計から進める）。§13 の設計審査は第2回で APPROVE（design §13-5）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ判断。
- 土台: origin/main 6fc1a21d1（2026-12-30 fetch。設計の枝 release/inventory-collapse-bin2 の土台と同じ）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は Opus が作る | ○ |
| 3 | 報告の宛先 | ○（§6） |
| 4 | 1便1目的（在庫表の自社の行と、まとめの下ごしらえだけ。まとめる段は便3） | ○ |
| 5 | 起点の明示 | ○（手順1） |
| 6 | PR 欄の書式（PR は Opus） | ○ |
| 7 | 合格基準を出力まで縛る | ○ |
| 8 | 件数の停止に名前を出す手順を対で置く | ○（手順6） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§6） |
| 11 | 行番号を停止条件にしない | ○ |
| 12 | 停止は不可逆・本番影響のもの中心 | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

## 1. 目的

在庫表（/inventory）の自社在庫の行に、最後に直した日時と「3パックセット」のようなセット数つきの名前を出す。カスタム条件の提供者に「自社在庫」を選べるようにする。便3（同じ物を1行にまとめる）に要るセット数を1文の列にし、取り元を1か所にする。

## 2. 触るファイル（これ以外は触らない）

- `backend/app/services/tcg_distribution_svc.py`（`search_keywords_sql()` を足し、配信行でそれを使うだけ）
- `backend/app/services/inventory_sources.py`
- `backend/app/routers/inventory_offers.py`
- `backend/app/services/item_sources.py`
- `backend/app/schemas/inventory_settings.py`
- `backend/tests/test_read_probe_tables.py`・`backend/tests/test_inventory_sources_pg.py`・`backend/tests/test_tcg_work_matching_integration.py`・`backend/tests/test_inventory_shared_settings.py`
- `frontend/api-contract/openapi.json`（生成だけ）
- `frontend/src/features/inventory/inventoryColumns.tsx`
- `frontend/src/pages/inventory/InventoryConditionForm.tsx`・`frontend/src/pages/inventory/inventoryEffectiveFilters.ts`・`frontend/src/pages/inventory/InventoryPage.tsx`（コメント1行だけ）
- `frontend/src/pages/inventory/InventoryPage.ownstock.test.tsx`・`frontend/src/pages/inventory/inventoryEffectiveFilters.test.ts`
- 突き合わせの試験や検査が赤になったときだけ、その検査が指すファイル。報告に理由を書く。
- `migrations/`・`deploy.yml`・`scripts/` は触らない。`frontend/src/locales/` は触らない（使う文言 `inventory.ownInventory` は ja/en に既にある）。

## 3. 作るもの（design.md §13-2 が正。ここは要点）

### 3-1. 検索ワードの式を1つの関数へ（§13-2 (1)）

- `tcg_distribution_svc.py` に `search_keywords_sql() -> str` を足す。今の配信行にある `COALESCE((SELECT string_agg(psk.keyword, ' | ' ORDER BY psk.position, psk.id) FROM public.product_search_keywords psk WHERE psk.product_id = p.id), '')` の文字列を、改行と空白まで今と同じに返す。配信行はこの戻り値を埋め込む。
- `inventory_sources.py` の同じ式も、この関数を使う。
- `test_read_probe_tables.py` の `INVENTORY_FUNCTIONS` に `("backend/app/services/tcg_distribution_svc.py", "search_keywords_sql")` を足す。
- 配信行の文字列が1文字も変わらないことは、`test_inventory_distribution_rows.py` の SHA の試験（`test_fresh_only_false_sql_is_identical_to_before`）を**直さずに**通して確かめる。`_VIEW_SQL_BEFORE` は直さない。

### 3-2. 自社の行（§13-2 (2)・`own_inventory_rows_select`）

- 商品名は `bundle_title_sql()` をそのまま使う。式を書き写さない。`FROM own_inventory oi CROSS JOIN LATERAL (SELECT oi.bundle_size AS bundle_size, oi.unit AS unit_canonical) ar` とし、`p`（public.products）と下の `lu` を結合してから使う。
- 単位の呼び名 `lu`: `LEFT JOIN LATERAL (SELECT l.name_ja, l.name_en, l.canonical FROM public.line_units l WHERE l.canonical = oi.unit AND (l.tenant_id IS NULL OR l.tenant_id = :own_tenant_id) ORDER BY (l.tenant_id IS NULL), l.id LIMIT 1) lu ON TRUE`。is_active では絞らない。この LATERAL は `inventory_sources.py` の中の1か所だけに置く。
- `posted_at` は `TO_CHAR(oi.updated_at AT TIME ZONE 'Asia/Tokyo', 'YYYY-MM-DD HH24:MI:SS')`、`posted_ts` は `oi.updated_at`。
- 列の最後（`own_inventory_id` の後）に `oi.bundle_size AS bundle_size` を足す。
- 期限の秒数（`inventory_offers.py` の `__expiry_s` の計算）は、`own_select` があるときだけ `WHERE d.source_kind = 'B_feed'` を付ける。`own_select` が無いときの文字列は今のまま。

### 3-3. 仕入元の行のセット数と、取り元の1か所化（§13-2 (3)）

- `_with_own_rows` の仕入元の側: `SELECT f.*, 'B_feed'::text AS source_kind, NULL::integer AS own_inventory_id, arb.bundle_size AS bundle_size FROM (...) f LEFT JOIN {_distribution.TCG_SCHEMA}.analysis_results arb ON arb.id = CAST(f.row_key AS uuid)`。表の置き場は `TCG_SCHEMA` から取る。
- `_merged_rows_main` の外の列に `u.bundle_size` を足す。
- `own_select` が無いときの1文は今のまま。
- `load_bundle_sizes` を消す。呼ぶ4か所は行の `bundle_size` を読む:
  - 在庫表の一覧: `_project_inventory_rows` が `row.get("bundle_size")` を入れる（`row["bundle_size"]` にしない。鍵の無い辞書を渡す既存の試験があるため）。
  - 単品の受け口: 同じ投影の `row.bundle_size`。
  - 見積・請求の候補: `row.get("bundle_size")`。
  - `item_sources.py`: `row.get("bundle_size")`。
- `test_inventory_sources_pg.py` の `_view` の `skip` に `"bundle_size"` を足す。

### 3-4. 画面の提供日（§13-2 (4)）

- `inventoryColumns.tsx` で、自社の行も印の下に、仕入元の行と同じ `<div className="inventory-cell__sub">{fmtOfferedAt(it.offered_at ?? "")}</div>` を出す。新しい色・文字・部品は使わない。

### 3-5. カスタム条件で自社在庫を選ぶ（§13-2 (5)）

- `inventory_settings.py` の `InventoryCustomCondition` に `supplier_include_own: bool = Field(default=False, description=...)` を足し、「何か1つは条件を入れる」検査の `any(...)` にも数える。
- 画面の型 `InventoryCustomCondition`（`InventoryConditionForm.tsx`）に、省略できる項目 `supplier_include_own?: boolean` を足す。読むところは全部 `=== true`。初期値には `false` を入れる。既存の型付きの固定値は直さない。
- 編集画面の提供者の候補の先頭に `{ value: "own", label: t("inventory.ownInventory") }`。selected は、`supplier_include_own === true` なら先頭に `"own"`。onChange では `"own"` を取り除いて `supplier_include_own` に入れ、残りは `Number` にして `supplier_ids` に入れる。
- 概要: `supplier_include_own === true` なら、提供者の並びの先頭に `t("inventory.ownInventory")`。
- 保存できるかの検査 `hasFilter`: `draft.supplier_include_own === true` も数える。
- 重なり（`inventoryEffectiveFilters.ts`）: 保存側の一覧を `[...(saved.supplier_include_own === true ? ["own"] : []), ...saved.supplier_ids.map(String)]` にしてから、今の `mergeList` で重ねる。受け口は変えない。
- `InventoryPage.tsx` の `providerFilterOptions` の上のコメントを「カスタム条件でも自社在庫を選べる（design §13-2 (5)）」に直す。コードは変えない。
- 生成: `cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json` を流し、同じ commit に入れる。

### 3-6. 試験 DB の単位の表（§13-2 (6)）

- `test_tcg_work_matching_integration.py` の `apply_bundle_sale_columns`: line_units が実表で tenant_id が無いときは `ALTER TABLE public.line_units ADD COLUMN IF NOT EXISTS tenant_id integer`。それ以外は、`CREATE VIEW` より前に units に tenant_id が無ければ `ALTER TABLE public.units ADD COLUMN IF NOT EXISTS tenant_id integer`。既に VIEW で tenant_id を持たないときは `CREATE OR REPLACE VIEW public.line_units AS SELECT * FROM public.units`。列の確かめは今のロックを取らない形を守る。

### 3-7. 試験（書き直し2つ・足すもの）

- 書き直し:
  - (a) `test_inventory_sources_pg.py` の「自社の行に時刻なし」の確かめ（`row["offered_at"]`・`row["posted_at"]` が `None`）を、その行の own_inventory.updated_at と同じ時刻であることに変える。`own_inventory_id`・`supplier_id` の確かめはそのまま。
  - (b) `InventoryPage.ownstock.test.tsx` の (l): 固定値の自社の行に日時を入れ、自社の行にも日時が出ることを確かめる。名前の「without a time」も直す。印と「-」の確かめはそのまま。
  - (c) `InventoryPage.ownstock.test.tsx` の (m)「the shared condition form offers suppliers only」: 候補 `inventory-condition-suppliers-option-own` が出ることを確かめる形にし、名前も直す。
- 足す（本物 PostgreSQL・`test_inventory_sources_pg.py` の型に合わせる）:
  - (d) L3: 3個セット・単位「パック」の自社在庫で、商品名と英語名にセット数と単位が付く。セット数が空なら今の `p.name`。期待の文字は `bundle_title_sql()` の今の出力の形に合わせる（試験の中で式を書き写さない。手元で出た値を確かめて書く）。
  - (e) L4: 同じ canonical で共用と自社の line_units の行があるとき、自社の name_ja が出て、行が増えない。
  - (f) L5: 自社の行の提供日が updated_at。自社の updated_at を古くしても、期限の秒数が負にならず、仕入元の行だけで決まる。
  - (g) L6: 仕入元の行の `bundle_size` が analysis_results の値と同じ。自社の行が own_inventory の値と同じ。
- 足す（受け口の形・`test_inventory_shared_settings.py`）:
  - (h) `supplier_include_own` だけ真の条件を保存できる。省いた条件は偽に読まれる。
- 足す（画面）:
  - (i) `inventoryEffectiveFilters.test.ts`: `supplier_include_own: true` の条件で `supplierIds` の先頭に `"own"` が入る。省いた条件では入らない。
  - (j) `InventoryPage.ownstock.test.tsx` か既存の条件の画面の試験: 編集画面で「自社在庫」を選んで保存すると、送る値が `supplier_include_own: true`・`supplier_ids` に `own` が入らない。
- 既存の試験は緑のまま。特に、SHA の試験と `test_item_candidates_pg.py` は**直さずに**通す。

## 4. 守ること

- 担当は sleep しない。
- ファイルの作成と編集は Write／Edit ツールで行い、ヒアドキュメントで書かない。
- フックや自動判定に止められたら、言い換えて再試行せず、止まった手順・最後のコマンド・理由の原文を報告して終える。
- 止まるのは次のとき: 本番への接続・`main` への push・`--force`・ファイルの削除が要るとき／§2 に無いファイルを直さないと通らないとき／design.md §13-2 どおりに作れないとき／SHA の試験か `test_item_candidates_pg.py` を直さないと通らないとき。
- 行番号のずれは記録して続行する。
- PR を作らない。マージしない。GO 記録に書かない。本番に接続しない。
- Bash に psql の語を書かない。commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- new-worktree.sh が作った枝の名前のまま push する。別の名前の枝を作らない。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 作業場所を作り、設計の枝（push 済み）の先頭に合わせる（以後は毎回、出た作業場所へ cd する）
    cd 取り出した場所 && git fetch origin
    cd 取り出した場所 && bash scripts/new-worktree.sh release/inventory-collapse-bin2
    cd 作業場所 && git switch -C release/inventory-collapse-bin2 origin/release/inventory-collapse-bin2
    cd 作業場所 && git rev-parse HEAD
    cd 作業場所 && git rev-parse origin/release/inventory-collapse-bin2
    期待する出力: 2つの rev-parse が同じ値。design.md と card-bin2.md が作業場所にある。違えば停止。
    - 便2は設計の枝の続きとして作る（設計書と便2を1つの PR にする）。main は取り込まない。merge・pull・rebase・reset・force は使わない（scripts/agent-hooks/cloud/rules.md）。push が fast-forward でないと断られたら、直さずに停止する。

手順2 §3-1〜§3-6 を作る。

手順3 型を作り直す
    cd 作業場所/backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci && npm run generate:api-types
    cd 作業場所 && git diff --stat -- frontend/api-contract
    期待する出力: openapi.json の差分は `supplier_include_own` の分だけ。

手順4 §3-7 の試験を書き、流す（使い捨ての PostgreSQL を localhost に立てられれば `GITHUB_ACTIONS=true` を付けて PG の試験も流す）
    cd 作業場所/backend && python -m pytest tests/test_inventory_distribution_rows.py tests/test_read_probe_tables.py tests/test_inventory_shared_settings.py -q
    cd 作業場所/backend && python -m pytest tests/test_inventory_sources_pg.py tests/test_item_candidates_pg.py tests/test_tcg_work_matching_integration.py tests/test_inventory_distribution_rows_pg.py -q
    期待する出力: 1行目は全部 passed。2行目は PostgreSQL があれば全部 passed・skipped 0。立てられないときは skipped の数をそのまま報告に書く（PR の CI で確かめる）。

手順5 画面側の検査
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run src/pages/inventory src/features/inventory src/pages/quote-create
    期待する出力: どれも exit 0。

手順6 commit と点検
    git add で §2 のファイルだけを足し、`git commit -F` で commit する（1行目 `feat: show own stock time and set names in the inventory table`、末尾 `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`）。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git diff origin/main...HEAD --numstat
    期待する出力: §2 のファイルと設計の docs だけ。ほかがあれば名前を報告して停止。

手順7 push
    cd 作業場所 && git push -u origin release/inventory-collapse-bin2
    cd 作業場所 && git ls-remote origin release/inventory-collapse-bin2
    期待する出力: 手順6 の commit と同じ番号。

## 6. 報告

- 受領確認: 最初に「カード 便2 を受領」と1行書く。
- 完了報告の冒頭に「本報告はカード 便2（在庫表の自社の行とセット数の列）の実行結果である」と書き、手順3〜7 の生出力の要点（passed・failed・skipped の数、exit の値、commit 番号）を本文に含める。§3-7 の (a)〜(j) と試験の名前の対応表を書く。
- 止まったときは、止まった手順の番号・最後に実行したコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

END OF CARD
