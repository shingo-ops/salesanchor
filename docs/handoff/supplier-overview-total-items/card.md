# 実装カード: 「解析結果数」に正しい件数を出す

- 親: `docs/handoff/supplier-overview-total-items/design.md`（正）
- 状態: PO 実装承認済み（2026-12-28）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 解析結果数」と報告する。

## 触るファイル

- `backend/app/routers/super_admin_suppliers.py`
- `backend/app/schemas/central_masters.py`
- `backend/tests/test_supplier_extraction_overview_pg.py`（新規）
- `frontend/api-contract/openapi.json`（道具で作り直すだけ）
- `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx`

これ以外は触らない。

## やること

### 1. ルーター `list_supplier_extraction_overview`

`COALESCE(ng.unit_ng_count, 0) AS unit_ng_count` から `ORDER BY` までを、次に変える。`has_extraction_rules` の式は変えない。

```sql
                COALESCE(c.total_items, 0) AS total_items,
                COALESCE(c.unit_ng_count, 0) AS unit_ng_count
            FROM public.suppliers s
            LEFT JOIN (
                SELECT
                    sc.supplier_id,
                    COUNT(ar.id) AS total_items,
                    COUNT(ar.id) FILTER (WHERE ar.unit_resolved = FALSE) AS unit_ng_count
                FROM public.supplier_channels sc
                JOIN public.source_messages sm ON sm.supplier_channel_id = sc.id AND sm.is_active = TRUE
                JOIN public.extraction_jobs ej ON ej.source_message_id = sm.id
                JOIN public.extraction_items ei ON ei.extraction_job_id = ej.id
                JOIN public.analysis_results ar ON ar.extraction_item_id = ei.id
                GROUP BY sc.supplier_id
            ) c ON c.supplier_id = s.id
            WHERE s.tenant_id IS NULL AND s.is_active = TRUE
            ORDER BY COALESCE(c.unit_ng_count, 0) DESC, s.name ASC
```

返す所に `total_items=int(row["total_items"]),` を `unit_ng_count` の前へ足す。`summary`・docstring・節の頭の説明に「解析結果数」を足す。

### 2. スキーマ `SupplierExtractionOverviewItem`

`unit_ng_count` の前に `total_items: int  # 有効な投稿の analysis_results 件数` を足す。

### 3. API の形

`backend` で `ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json`。差は `SupplierExtractionOverviewItem` と、この API の summary・説明だけ。

### 4. 画面の型

手書きの `interface SupplierOverviewItem` を消し、次にする。import はほかの import の並びに置く。画面のほかの行は変えない。

```ts
import type { components } from "../../api/generated/schema";

type SupplierOverviewItem = components["schemas"]["SupplierExtractionOverviewItem"];
```

### 5. 試験（新規）

`backend/tests/test_review_gemini_summary_pg.py` と同じ `pg` の土台・同じ skip を使う。表はすべて `public` に入れる。値は架空。`list_supplier_extraction_overview(db=...)` を直接呼び、入れた仕入元だけを名前で選んで見る。

- 解析結果3件（単位不明1件）→ 3 と 1
- チャンネルの無い仕入元 → 0 と 0。単位不明のある仕入元より後ろに並ぶ
- 投稿が無効（`is_active = FALSE`）→ 数えない
- チャンネル2つ（2件と1件）→ 3
- 会社の仕入元（`tenant_id` あり）と無効の仕入元 → 返らない

## 確かめること（出力を全部報告に貼る）

1. `ruff check` を変えた Python 3ファイルに流して緑。
2. `python -m pytest tests/test_supplier_extraction_overview_pg.py tests/test_super_admin_supplier_extraction_rules.py -q`。新しい試験は手元では skip でよい（CI で動く）。
3. `frontend` で `npm ci`・`npm run generate:api-types` の後、`npx tsc --noEmit` と `npm run check:all` が緑。この2つは同時に流してよい。
4. 画面の `row.total_items` を一時的に `row.total_itemz` にすると `npx tsc --noEmit` が赤、戻すと緑。
5. `git diff --stat` が「触るファイル」の5つだけ。

## 想定される分岐

- 本物の表の必須の列が足りず試験の行が入らない: 表の定義（`migrations/20260921_110000_pipeline_tables_public.sql`）を見て必須の列を足す。それでも決められない時は止める。
- `openapi.json` に関係ない差が出る: 入れずに止めて報告する。
- 型の差し替えで `tsc` が別の行を赤にする: 直さず `NEEDS_DECISION:` で止める。

## 提出

commit の文は `fix: 抽出ルール設定の解析結果数に正しい件数を出す`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。枝を GitHub へ送って終わる。PR は作らない。
停止した時は、最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書いて報告する。終わった時は `DONE` と書く。

END OF CARD
