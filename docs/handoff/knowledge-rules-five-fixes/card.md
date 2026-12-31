# 実装カード: 正規化ルールの画面に残る不具合5つを直す

- 親: `docs/handoff/knowledge-rules-five-fixes/design.md`（正）。現在地は同じ場所の `recon.md`。
- 状態: PO 実装承認済み（2026-12-31）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: ルールの画面の不具合5つ」と報告する。
- リポジトリは公開。試験の値は全部架空にし、本番のルールの中身を書かない。

## 触るファイル（これ以外は触らない）

- `backend/app/services/knowledge_rule_categories.py`
- `backend/app/schemas/central_masters.py`（`KnowledgeRuleCategoryResponse` だけ）
- `backend/app/routers/super_admin_knowledge.py`・`backend/app/routers/super_admin_suppliers.py`（`create_knowledge_rule` だけ）・`backend/app/routers/super_admin_aliases.py`（作成と更新だけ）
- `backend/tests/test_knowledge_rule_categories.py`・`backend/tests/test_knowledge_rules_list_pg.py`・`backend/tests/test_api_error_reason_sync.py`
- `frontend/api-contract/openapi.json`（道具で作り直す）
- `frontend/src/lib/apiErrorReason.ts`・`frontend/src/lib/apiErrorReason.test.ts`
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- `frontend/src/pages/super-admin/KnowledgeAliasesTab.tsx`・`frontend/src/pages/super-admin/KnowledgeAliasesTab.test.tsx`
- `frontend/src/components/RoleKnowledgeButtonMigration.test.tsx`
- `docs/handoff/knowledge-rules-five-fixes/result.md`（新規）

## やること: サーバー

1. `knowledge_rule_categories.py`
   - `KNOWLEDGE_RULE_CATEGORIES` は変えない。
   - `CATEGORY_USED_IN_ANALYSIS: dict[str, bool]` を足す。normalize・split・alias_normalize・exclude は False、message_exclude・message_exclude_no_digit・followup_plural_word は True。block_delimiter と status_keyword は直に書かず、`supplier_rule_usage.LINK_CATEGORY_USAGE` から「`unused` でなければ True」で導く。「解析の版を変えるときはここも直す」と1行書く。
   - `PATTERN_REQUIRED = "knowledge_pattern_required"`・`ALIAS_TEXT_REQUIRED = "supplier_alias_text_required"`。
   - `require_not_blank(value: str | None, reason: str) -> None`: `value` が文字列で、`strip()` すると空なら `ValueError(reason)`。None は通す（今の道に任せる）。値は返さない・変えない。
2. `KnowledgeRuleCategoryResponse` に `used_in_analysis: bool` を足し、`list_categories` で返す。
3. `require_not_blank` を次の5か所で、DB に触る前に呼ぶ。`ValueError` は 400、detail は理由コードの文字列。更新は、その項目が送られた時だけ。
   - `super_admin_knowledge.py` の `create_rule`・`update_rule`（`pattern`）
   - `super_admin_suppliers.py` の `create_knowledge_rule`（`pattern`。種類の検査の後）
   - `super_admin_aliases.py` の `create_alias`・`update_alias`（`alias_text`）
4. 検査を `central_masters.py` の型に置かない（別名の返事の型が入力の型を継ぐため）。CSV は今も空白を断るので変えない。
5. 理由コード2つを `apiErrorReason.ts` の `knowledge_normalized_to_required` の後ろに足す（`apiError.knowledgePatternRequired`・`apiError.supplierAliasTextRequired`）。`apiErrorReason.test.ts` の数は 85 → 87。`test_api_error_reason_sync.py` の並びにも足す。
6. API の約束: `cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json`。差が `KnowledgeRuleCategoryResponse` だけなことを見る。ほかが変わったら停止する。

## やること: 画面（`KnowledgeAliasesTab.tsx`）

1. `RuleCategory` の型に `used_in_analysis: boolean` を足す。
2. `emptyRule.category` を `""` にする。
3. 編集を始めた時の種類を持つ（新規は `""`）。種類の選択肢は、`used_in_analysis` の種類（受け取った順）、その後ろに、編集を始めた時の種類（空でなく、まだ無い時）。今の `categoryOptions.push(ruleForm.category)` は置き換える。
4. 種類が空の時だけ、先頭に `<option value="" disabled>` を `t("common.pleaseSelect")` で出す。欄は今も `required` なので、空のままでは送られない。
5. 選んでいる種類が、受け取った一覧で `used_in_analysis: false` の時、種類の欄の下に `t("supplierExtractionRules.usage.unused")` を出す。一覧の種類の列にも、その行の種類の名前の下に同じ文を `<small>` で出す。見た目は今ある `<small>`（`color: var(--text-muted)`・`fontSize: var(--font-xs)`）に合わせる。種類の一覧がまだ無い時と、一覧に無い種類には出さない。
6. `loadRules`・`loadAliases` に、それぞれ `useRef(0)` の番号を持たせる。書き方は `frontend/src/features/tcg-import-workflow/useImportStageDetails.ts:19` に合わせる。始めに番号を進め、返事が来た時に番号が変わっていたら、成功も失敗も何もしない。
7. 読み込みに成功したら、選択を、返ってきた行の id だけに絞る（関数の形の更新を使う）。
8. `bulkDeleteRules`・`bulkDeleteAliases` の始めに、`setRuleError("")`・`setAliasError("")`。
9. 保存・削除の後の読み直し、窓の中の失敗文の出し方は変えない。

### 文言（ja・en 同じキー）

| キー | ja | en |
|---|---|---|
| apiError.knowledgePatternRequired | 「検索キーワード」が空白だけです。言葉を入力して、もう一度保存してください。 | "Search Keyword" is blank. Enter a word and save again. |
| apiError.supplierAliasTextRequired | 「受信通知のワード」が空白だけです。言葉を入力して、もう一度保存してください。 | "Inbound word" is blank. Enter a word and save again. |
| superAdmin.knowledge.rulesHelp | LINEの投稿を解析する時に使う言葉のルールです。解析しない投稿の言葉、複数を指す言葉、商品の区切り記号を登録します。 | Word rules used when LINE posts are analyzed: words that exclude a post, words for multiple items, and product block delimiters. |
| superAdmin.knowledge.patternTypeHelp | 検索キーワードの照合方法。正規表現は高度な指定です（例:『^本日.*休み』は「本日」で始まり、その後に「休み」がある文に一致）。 | How the search keyword is matched. Regex is an advanced pattern (e.g. "^Closed.*today" matches text that starts with "Closed" and later has "today"). |
| superAdmin.knowledge.categoryHelp（後ろに足す） | 「商品の区切り記号」は、抽出ルール設定で選んだ仕入元だけに働きます。 | "Product Block Delimiter" works only for suppliers that select it in the extraction rule settings. |

en の後ろに足す文は、前の文との間に空白を1つ入れる。

## 試験

名前の頭に `(F番号)` を付ける（F は設計書の K と同じ番号。今ある `(K番号)` は前回の物）。

- `test_knowledge_rule_categories.py`: F1。`CATEGORY_USED_IN_ANALYSIS` の並びが `KNOWLEDGE_RULE_CATEGORIES` と同じ。使うのは4種類。リンクを通らない7種類について、`app/tasks/tcg_extraction.py` と `app/services/gemini_raw_copy_v102_product_first.py` のソースに引用符つきで出る種類の集まりと、True の集まりが同じ。`require_not_blank` の空・半角空白・全角空白・改行・None・前後に空白のある語。
- `test_knowledge_rules_list_pg.py`: F1 の API、F2、F3。別名の表と `/super-admin/knowledge-rules` の口も、同じ形で足す（要る表は `migrations/` の実物を流す）。断られた時は DB の行が変わっていないことも見る。
- `KnowledgeAliasesTab.test.tsx`: F4〜F8。`CATEGORIES` に `used_in_analysis` を足す。F6・F7・F8 はルールと別名の両方。F7 は、返事を手で遅らせ、「古い成功」「古い失敗」の両方を見る。今ある `(K6)`・`(K8)` のうち、種類の選択肢と最初の種類を前提にする物だけを新しい動きに直す。`(K8) switches required with the category` は、保存済みの `normalize` の行を編集して始める形にする。ほかの確かめを弱めない。
- `RoleKnowledgeButtonMigration.test.tsx`: `categories` の返事に `used_in_analysis: true` を足し、新規作成の時に種類を選ぶ手順を足す。`fillKnowledge` は作成と編集の両方で使われるので、種類は作成の時だけ選ぶ。送る中身の確かめは残す。
- 試験に日本語を直に書くと、commit の前の検査（ADR-027）で止まる。`i18n.t` か JSON から作る。全角空白は `"\u3000"` と書く。
- F9: commit の後、`KnowledgeAliasesTab.tsx` だけを `git checkout origin/main --` で戻し、F4・F6・F7・F8 が赤になる出力を残す。その後 `git checkout HEAD --` で戻し、`git status` が空なことを見る。
- `ui-allow` や検査の例外は足さない。

## 確かめ

A と B は同時に流す。C は B の後に流す。

- A（`backend/`）: 先に `uv pip install --system -r requirements.txt -r requirements-dev.txt`。`python -m pytest tests/test_knowledge_rule_categories.py tests/test_knowledge_rules_list_pg.py tests/test_super_admin_knowledge.py tests/test_super_admin_aliases.py tests/test_supplier_rule_usage.py tests/test_api_error_reason_sync.py -q` と、触ったファイルの `ruff check`。本物の DB が無くて skip になったら、その数を書く（CI が流す）。
- B（`frontend/`）: `npx vitest run --config vitest.unit.config.ts --project unit src/pages/super-admin/KnowledgeAliasesTab.test.tsx src/pages/super-admin/AnalysisRulesPage.test.tsx src/components/RoleKnowledgeButtonMigration.test.tsx src/lib/apiErrorReason.test.ts` と、触ったファイルの `npx eslint --max-warnings=0`。
- C（`frontend/`）: `npm run prebuild` の後に、`npx tsc -b` と `npm run check:all` を同時に流す（`*.tsbuildinfo`・`vite.config.js`・`vite.config.d.ts` は commit しない）。
- `git diff --stat origin/main...HEAD` に、上のファイルと設計の文書・台帳のほかが無い。

## 終わったら

commit して同じ枝に push する。PR は作らない。結果（F1〜F10 の○×、流した命令の終わりの行）を `docs/handoff/knowledge-rules-five-fixes/result.md` に書いて一緒に push する。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、確かめの赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、生の出力を付けて、返事の最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
