# 現在地: 正規化ルールの一覧が「内部サーバーエラー」で開けない

調べた元: origin/main `fa76d863f`（2026-12-31）と、本番の記録・DB の読み取り（2026-12-31）。

## 1. 起きていること

- 本番の `GET /super-admin/knowledge` が 500 を返す。中身は `ValidationError: 1 validation error for KnowledgeRuleResponse`（`normalized_to` が空）。
- 変換後の言葉が空のルールが最初に入った 2026-09-28 18:11 以降、この一覧は6回呼ばれて6回とも失敗した。成功は0回。その前は成功していた。
- 画面は、失敗した時も表に「データなし」と出す。ルールが消えたように見える。

## 2. 原因

- `backend/app/schemas/central_masters.py:40`: 入力の型が `normalized_to` を「1文字以上」と決めている。
- `backend/app/schemas/central_masters.py:69`: 一覧の返事の型が、入力の型をそのまま継いでいる。そのため、変換後が空の行が1つあるだけで、一覧の全部が失敗する。
- `migrations/058_create_knowledge_rules.sql:33`: DB の列は空（NULL）を許す。DB と API の約束がずれている。
- `backend/app/routers/super_admin_suppliers.py:861-912`: 仕入元ごとの別の口は空を許す。同じ表なのに、口によって決まりが違う。

## 3. 本番のデータ（読み取りだけ。中身は社外秘なので数だけ書く）

37件。変換後が空なのは5件で、全部 NULL。空文字は0件。

| 種類 | 件数 | 変換後が空 |
|---|---|---|
| block_delimiter | 18 | 0 |
| message_exclude | 9 | 0 |
| message_exclude_no_digit | 2（うち停止1） | 1 |
| followup_plural_word | 4 | 4 |
| status_keyword | 4 | 0 |

## 4. 変換後の言葉を使う種類と使わない種類

| 種類 | 読む所 | 変換後 |
|---|---|---|
| message_exclude / message_exclude_no_digit | `backend/app/services/tcg_extraction.py:173` 付近 | 使わない |
| followup_plural_word | `backend/app/services/gemini_raw_copy_v102_product_first.py:196-200`（部分一致だけを読む） | 使わない |
| block_delimiter | 仕入元のリンク経由で AI への指示 | 使わない |
| status_keyword | 旧版の指示文 | 使う |
| normalize / split / alias_normalize / exclude | `backend/app` に読む処理が無い。DB も0件 | — |

## 5. 画面の抜け

`frontend/src/pages/super-admin/KnowledgeAliasesTab.tsx`

- `:50` 種類の一覧が画面に直書きで、`followup_plural_word` が無い。編集の窓を開くと別の種類が選ばれて見える。
- `:467-468` どの種類でも変換後の言葉が必須。
- `:137-157`・`:341`・`:411` 付近: 読み込みに失敗しても空の表として「データなし」を出す。失敗の文は次に成功しても消えない。
- `:322-364` 有効か停止かが一覧に出ない。
- 一覧は既定の50件で切れる（`backend/app/routers/super_admin_knowledge.py:66`）。今は37件。

ほかに `backend/app/schemas/central_masters.py:58-65` の更新の型は、検索する言葉を空文字にできる。

## 6. 決まり

- 検索した所: `docs/adr`・`docs/adr/FEATURE-INDEX.md`・`docs/specs`（`knowledge_rules`・`normalized_to`・正規化ルール）。
- ADR-1071（失敗の文は理由コードで返す。`frontend/src/lib/apiErrorReason.ts`）、ADR-144（金型を使う）、ADR-027（ja・en 同じキー）。
- 設計仕様書: `docs/specs/line-analysis-tuning/README.md`。
- API の約束: `frontend/api-contract/openapi.json`。`.github/workflows/api-contract-check.yml` が作り直して差を見る。
