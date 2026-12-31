# 現在地: 正規化ルールの画面に残る不具合5つ

調べた元: origin/main `6db07adf7`（2026-12-31）と、本番の DB の読み取り（2026-12-31。中身は社外秘なので数だけ書く）。

## 1. 起きていること

画面は `frontend/src/pages/super-admin/KnowledgeAliasesTab.tsx`。

| 番号 | 不具合 | 根拠 |
|---|---|---|
| ① | 解析に使われない種類を選べる。新規作成の最初の種類もその1つ（normalize） | `:57-65`・`:195-196` |
| ② | 検索で見えなくなった行も、選んだまま残り、一括削除で消える | `:154-167` は成功した時に選択を絞らない。`:252-262` は選択の全部を消す |
| ③ | 空白だけの検索キーワードを保存できる | 画面は `required` だけ（`:521`）。サーバーは1文字以上だけを見る（`backend/app/schemas/central_masters.py:38`） |
| ④ | 遅れて届いた古い検索結果が、新しい結果を上書きする | `:154-167`・`:169-182` に順番の確認が無い |
| ⑤ | 前の失敗の文が、一括削除を始めても残る | `:252-262`・`:316-326` に消す処理が無い |

②〜⑤は、仕入元個別ルール（別名）の側にも同じ形がある。

## 2. 種類ごとの、今の解析での扱い

| 種類 | 読む所 | 今の解析 |
|---|---|---|
| message_exclude / message_exclude_no_digit | `backend/app/tasks/tcg_extraction.py:194-196` | 使う |
| followup_plural_word | `backend/app/services/gemini_raw_copy_v102_product_first.py:196-200`（部分一致だけ） | 使う |
| block_delimiter | `backend/app/services/gemini_raw_copy_v8.py:73-102`（仕入元とのリンク経由だけ） | 使う |
| status_keyword | 旧版の指示文だけ | 使わない |
| normalize / split / alias_normalize / exclude | `backend/app` に読む処理が無い | 使わない |

使わない種類は5つ。リンク経由の2つの扱いは `backend/app/services/supplier_rule_usage.py:33-37` に既に定義があり、`backend/tests/test_supplier_rule_usage.py` が解析とのずれを止めている。

## 3. 空白だけの検索キーワードの危険

`backend/app/tasks/tcg_extraction.py:149-170` の部分一致は `pattern in text`。空白だけの語を「メッセージ除外」に入れると、空白を含む投稿が全部、解析から外れる。

本番の登録は37件。空白だけの語は0件、前後に空白のある語も0件。使わない4種類（normalize・split・alias_normalize・exclude）の登録も0件で、status_keyword は4件ある。

## 4. 同じ表に書く口

- `backend/app/routers/super_admin_knowledge.py:112-144`（作成）・`:152-206`（更新）・`:257-335`（CSV。空白だけは今も断る）。
- `backend/app/routers/super_admin_suppliers.py:890-913`（抽出ルール設定から足す口。空の検査が無い）。
- 別名の表は `backend/app/routers/super_admin_aliases.py:107-139`（作成）・`:141-173`（更新）・CSV（空白だけは今も断る）。

DB（`migrations/058_create_knowledge_rules.sql`）に空白を止める制約は無い。

## 5. 画面の説明文

`superAdmin.knowledge.rulesHelp` は「受信通知に含まれるワードを、別のワードに自動変換するルール」と書いている。変換する種類は今の解析で1つも使われないので、事実と違う。`patternTypeHelp` の例も変換の例になっている。

## 6. 使える形と決まり

- 最後の返事だけを使う書き方: `frontend/src/features/tcg-import-workflow/useImportStageDetails.ts:19`（`useRef` の番号）。
- 「今の解析では使われません。」の文: `supplierExtractionRules.usage.unused`（ja・en にある）。
- 「選択してください」の文: `common.pleaseSelect`。
- 検索した所: `docs/adr`・`docs/adr/FEATURE-INDEX.md`・`docs/handoff/knowledge-rules-list-fix/`・`docs/handoff/supplier-rule-usage/`。
- ADR-1071（失敗の文は理由コードで返す）、ADR-144（金型を使う）、ADR-027（ja・en 同じキー）。
