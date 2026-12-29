# 現在地: 抽出ルール設定の画面は、保存に失敗しても何も出ない

調べた元: origin/main `be4c70329`（2026-12-29）。行番号はこの時点のもの。

## 1. 失敗が見えない書き込みは4つ

| 操作 | 場所 | 失敗した時の今の動き |
|---|---|---|
| 保存 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx` の `handleSave` | `catch` が無い。ボタンが押せる状態に戻るだけ |
| ルールを外す | 同じファイルの `handleDeleteKnowledgeLink` | `catch` の中が空 |
| ルールの追加 | 同じファイルの `handleAddKnowledgeLink` | `catch` の中が空 |
| ルールの新規作成 | 同じファイルの `handleCreateAndLinkKnowledgeRule` | `catch` の中が空 |

- 新規作成は「ルールを作る」と「仕入元に付ける」の2回の書き込み。2回目だけ失敗すると、ルールは共用の表に残る。もう一度押すと同じルールが2つできる。
- `public.knowledge_rules` に中身の重複を断る制約は無い（`migrations/058_create_knowledge_rules.sql:25-38`）。`supplier_knowledge_links` は仕入元とルールの組が一意（`migrations/20260924_050000_create_supplier_knowledge_links.sql:13`）。
- ルールの3つのボタンは、送っている間も押せる。
- 返事を待つ間に一覧へ戻り、別の仕入元を開ける。遅れた返事は、今開いている仕入元の画面に反映される。

## 2. 失敗の中身

- 通信の土台 `frontend/src/lib/api.ts:12-24` は、サーバーが断ると `ApiError`（状態の番号と理由）を投げる。時間切れと通信切れは英語の別の例外になる。この2つと5xxでは、サーバー側で書けたかどうか画面からは分からない。
- 理由コードを画面の文にする関数は既にある（`frontend/src/lib/apiErrorReason.ts` の `apiErrorReasonMessage`）。仕入元が無い時の `not_found:supplier_master` は対応済み。
- リンクの追加の 409 は、日本語の文がそのまま返る（`backend/app/routers/super_admin_suppliers.py`）。画面にそのまま出すと英語の画面に日本語が出る。
- 書き込みは自動では送り直されない。

## 3. 既にある決まりと部品

- ADR-1071: 失敗の文は「何が起きたか＋次にすること」。例外の中身・番号・理由コードを出さない。文は画面側が選ぶ。新しい部品は作らない。見張りは `frontend/scripts/check-error-text-next-action.js`。
- ADR-1054（取り直し）、ADR-027（文言は ja・en 同じキー）、ADR-144（金型）。
- 同じ管理画面の失敗の表示は `error-message` の帯に `role="alert"`（`frontend/src/pages/super-admin/ViewerTemplatesPage.tsx:303`）。見た目は `frontend/src/components.css:412`。
