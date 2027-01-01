# 結果（便1）: 使われていない「仕入元個別ルール」を外す

- 枝: `release/remove-supplier-aliases`。実装の時点では PR は無い。その後、設計担当が PR #6118 を出した。
- カード: `docs/handoff/remove-supplier-aliases/card.md`

## commit

| 番号 | 内容 |
|---|---|
| `fa07dd861` | サーバーと `openapi.json` |
| `02d128b55` | 画面と文言 |
| `f7b45a6ed` | 自動の確認 `check:uncalled-api` |
| `3b145138f` | 直した試験4ファイルの import の並び（ruff） |
| この文書の commit | `result.md` |

## 流した命令の終わりの行

| 確かめ | 命令（要約） | 終わりの行 |
|---|---|---|
| A | `pytest`（直した試験・`test_error_detail_guard.py`・`topics` を見る試験）`--no-cov` | `173 passed, 15 skipped, 2 warnings` |
| B | 直した Python のファイルの `ruff check` | `All checks passed!` |
| C | `npx tsc --noEmit` | 終了コード 0 |
| C | 直した2つの試験（vitest） | `Test Files 2 passed (2)`・`Tests 34 passed (34)` |
| C | `npm run check:all` | 終了コード 0 |
| 見張り | `check:uncalled-api` | `基準どおり（API の道 614 本・届くファイル 499・呼ぶ所が見つからない 204 本）` |
| 検索 | `git grep -n "supplier_aliases" -- backend/app` | 0件 |
| 検索 | カードの2つ目の `git grep` | 足した試験3の道の名前の1行だけ |
| 差 | `git diff --stat origin/main...HEAD -- migrations .github scripts` | 差なし |

- skip は 15（本物の PostgreSQL が要る試験。手元では立てていない。GitHub の自動確認で流れる）。
- A を `--no-cov` なしで流すと、一部の試験だけを流すため、全体の網羅率の下限で失敗の表示が出る。
- `npx tsc --noEmit` の前に `npm run generate:api-types` が要る（生成物が無いと失敗する）。

## 表に入った道の数

204 本。理由は全部「導入時点（2027-01-01）」。

## 消した試験の名前

- `test_super_admin_aliases.py`（ファイルごと）: `test_supplier_aliases_unique_constraint`・`test_csv_import_xmax_counts_inserted_vs_skipped`・`test_supplier_aliases_different_language_allowed`
- `test_supplier_alias_import_pg.py`（ファイルごと）: `test_k1_empty_source_row_keeps_every_row`・`test_k2_unknown_supplier_rejects_dry_run_and_commit`・`test_k3_bad_value_rejects_whole_file`・`test_k4_failure_while_writing_rolls_back_all`・`test_k5_duplicates_are_skipped_and_not_counted`・`test_k6_exported_csv_imports_into_empty_table`・`test_k7_create_without_source_uses_manual`
- `test_supplier_alias_rules.py`（ファイルごと）: `test_k8_languages_match_check`・`test_k8_sources_match_check`・`test_k8_default_source_matches_column_default`・`test_k8_max_length_matches_column`・`test_good_row_is_converted`・`test_empty_source_becomes_csv_import`・`test_bad_value_is_rejected`・`test_too_long_reason_does_not_echo_text`
- `test_inventory_search.py`: `test_search_supplier_alias`
- `test_po_renderer.py`: `test_display_name_for_pdf_uses_alias_when_present`・`test_display_name_for_pdf_falls_back_to_standard_name`・`test_pdf_contains_alias_text`・`test_pdf_lists_unregistered_aliases`・`test_build_email_uses_alias_not_standard_name`・`test_build_email_falls_back_to_standard_name_when_no_alias`
  - 足した: `test_pdf_and_email_show_standard_name_only`・`test_build_email_subject_includes_po_number`
- `test_knowledge_rules_list_pg.py`: `test_f2_blank_alias_text_is_rejected`（`test_f3_surrounding_spaces_are_kept` は呼び名の部分だけを消した）
- `KnowledgeAliasesTab.test.tsx`: `aliases` の側の場合（K7 の3つ・F6・F7 の2つ・F8）
- `RoleKnowledgeButtonMigration.test.tsx`: `alias` の側の場合（作成と変更・cancel と再送の2つ・Modal の close と escape）。`keeps rule required and alias supplier guards at zero writes` は `keeps rule required guard at zero writes` にした
- 正規化ルールだけになって意味を失い、丸ごと消した試験: 無し。`(K7) shows loading, not no-data, while reading` は、もう片方の一覧を待つ行を外して残した

## カードどおりでない所・見てほしい所

1. 1つ目の commit は単独では送れなかった。push の前の検査 `check-dangling-routes` が、画面がまだ消した API を呼んでいるため止めた。2つ目の commit を作ってから、まとめて送った。`--no-verify` は使っていない。
2. `test_inventory_search_logic.py` の `UNION ALL` の期待の数を 7 から 6 にした。呼び名の枝が1つ減ったため。
3. ruff の I001 は main にもあった（同じ4ファイルで9件）。CI が見るのは `backend/app/` だけ。B を緑にするため、直した。
4. 自動の確認は、画面が `"/api/v1/…"` と頭を付けて書く道を数えない（カードは `openapi.json` の側だけ頭を外す）。表の中の `/api/v1/conversations/stream`・`/api/v1/events/stream`・`/api/v1/erp/export-invoices`・`/api/v1/orders/{order_id}/shipping/elogi-csv` は、画面に呼ぶ所がある。画面の側も頭を外すかは、未決。
5. 画面の説明の英語の名前は、`analysisRules.sidebar.extractionRules` の値 `Supplier Rules` に合わせた。
6. `.claude-pipeline/active-work.d/release-remove-supplier-aliases.md` は、この便の前の commit `971cb0f6a` に入っている。この便では触っていない。
7. 過去のコードを `--root` で試すことは、していない。

## 追加の直し（`card-1b.md`）: 画面の側の頭の `/api/v1` も外す

上の「カードどおりでない所」4 の未決は、この直しで解消した。

- `check-uncalled-api.js`: 頭を外す処理を `stripApiPrefix` にまとめ、画面の文字列と API の道の両方で使う。
- 自己点検に「画面が `/api/v1/things/${id}` と頭を付けて呼ぶ → 緑」を足した。直す前のプログラムに自己点検だけを足した一時の写しは赤（`自己点検に失敗`・終了コード 1）。写しは消した。
- 確かめ: `npm run check:uncalled-api` は `基準どおり（API の道 614 本・届くファイル 499・呼ぶ所が見つからない 196 本）`。`npm run check:all` は終了コード 0。
- 表は 204 本 → 196 本。消えた行だけで、増えた行と理由の変更は無い。

消えた道:

- `/api/v1/conversations/stream`
- `/api/v1/erp/export-invoices`
- `/api/v1/events/stream`
- `/api/v1/leads/stream`
- `/api/v1/orders/{order_id}/shipping/elogi-csv`
- `/api/v1/public/register`
- `/api/v1/public/register/address`
- `/api/v1/public/register/change-billing`

## 追加の直し2（`card-1c.md`）: 件数の試験と、ファイル名の大文字小文字

- `apiErrorReason.test.ts`: 表の行数の期待を 87 から 86 にした。表 `API_ERROR_REASON_KEYS` の行は、構文の解析で数えて 86（同じ名前の行は無い）。
- `check-uncalled-api.js`: `isFile` は、フォルダの一覧に同じつづりの名前がある時だけ「ある」と答える。自己点検に「`Thing.tsx`（呼ぶ所なし）と `thing.ts`（呼ぶ）があり、画面が `./thing` を読み込む → 緑」を足した。足した2つのファイルは点検の後に消す。
- クラウドは Linux なので、この自己点検は直す前でも緑になる。Mac では設計担当が確かめた。直した版は終了コード0。`isFile` だけを直す前に戻した版は、自己点検に失敗して終了コード1。見分けるのはファイル名だけで、親フォルダ名の大文字小文字は Mac では見分けない（CI は Linux なので影響しない）。
- 画面の試験を全部流す命令は、`frontend-check.yml` ではなく `e2e.yml` の `unit-run` にある（`npm run test:coverage`）。

| 確かめ | 終わりの行 |
|---|---|
| `npx vitest run src/lib/apiErrorReason.test.ts` | `Tests 16 passed (16)` |
| `npm run test:coverage` | `Test Files 290 passed (290)`・`Tests 3556 passed (3556)`・終了コード 0 |
| `npm run check:uncalled-api` | `基準どおり（API の道 614 本・届くファイル 499・呼ぶ所が見つからない 196 本）`。表に差なし |
| `npm run check:all` | 終了コード 0 |

## 追加の直し3（`card-1d.md`）: main の取り込み後の直し

- `origin/main` を merge で取り込んだ（衝突なし）。
- `backend/tests/test_pdf_date_jst.py` の `_po_data()` から、便1で外した項目の2行を消した。
- 表 `uncalled-api-baseline.json` は 196 本 → 197 本。増えたのは `/api/v1/staff/join-invites/{invite_id}/reissue` の1本だけで、理由を書いた。
- `executor-preflight.sh` はクラウドで2項目が FAIL（GitHub API への到達、`gh` の `shingo-cc` 認証）。この便は PR を作らないため、先へ進めた。
- カードの pytest の命令は、試験は 22 件合格。ただし2ファイルだけなので、全体のカバレッジ基準（`--cov-fail-under=60`）の FAIL が出る。`--no-cov` を付けた同じ試験は終了コード 0。

| 確かめ | 終わりの行 |
|---|---|
| `python -m pytest tests/test_pdf_date_jst.py tests/test_po_renderer.py -q` | `22 passed`（`FAIL Required test coverage of 60% not reached. Total coverage: 1.29%`） |
| 同じ命令に `--no-cov` | `22 passed`・終了コード 0 |
| `npm run check:uncalled-api` | `基準どおり（API の道 614 本・届くファイル 499・呼ぶ所が見つからない 197 本）` |
