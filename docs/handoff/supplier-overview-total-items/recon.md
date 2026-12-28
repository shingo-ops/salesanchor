# 調査記録: 抽出ルール設定の「解析結果数」が undefined になる

- 調査日: 2026-12-28。基準: origin/main `5f7841cef`。

## 事実

1. 画面は `total_items` を読む（`frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:33`・`frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:479`）。
2. API の返す形に `total_items` が無い（`backend/app/schemas/central_masters.py:425`、`frontend/api-contract/openapi.json:38853`）。返す行を作る所も同じ（`backend/app/routers/super_admin_suppliers.py:698`）。
3. `git log -S total_items` では、画面を作ったコミット `93bff60d2` からこの状態。最近の見た目の直しのせいではない。
4. 見逃した理由: 画面の型が手書きで（`frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:30`）、API の形から作る型（`npm run generate:api-types` が組み立ての時に作る。git には入れない）とつながっていない。
5. 本番の読み取り（2026-12-28 16:00 JST。読むだけの鍵。仕入元の名前は出していない）:

| 問い合わせ | 時間 | 仕入元 | 解析結果の合計 | 単位が分からない件数 |
|---|---|---|---|---|
| 今の書き方（仕入元ごとに数える） | 7,772 ms | 299 | 数えていない | 123 |
| 今の書き方のまま全部を数える | 8,801 ms | 299 | 2,300 | 123 |
| 1回でまとめて数える（2回測定） | 94 ms・91 ms | 299 | 2,300 | 123 |

- 仕入元ごとに突き合わせて、単位が分からない件数が違う行は 0 件。
- 解析結果が 0 件の仕入元は 141、いちばん多い仕入元は 161 件。
- `unit_resolved` が NULL の行は 0 件（列は NOT NULL）。
- 時間は、読むだけの道のビューに問い合わせた時の値。アプリの中での時間は測っていない。

6. 表の全体は 202,737 行。画面の数は、有効な投稿（`source_messages.is_active = TRUE`）の解析結果だけを数えるので 2,300 件になる。「単位が分からない件数」と同じ範囲。

## 既存の決定

- `docs/adr/` と `docs/specs/` を「extraction-overview」「抽出ルール」で探した。この一覧の数え方を決めた ADR は無い。
- 関係する決定: ADR-027（文言）、ADR-144（画面の部品）。どちらも変えない。
- この画面の過去の調査: `docs/handoff/fix-extraction-rules-api-path/recon.md`。
