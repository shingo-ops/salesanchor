# 実装カード: 正規化ルールの一覧を、変換後が空のルールがあっても開けるようにする

- 親: `docs/handoff/knowledge-rules-list-fix/design.md`（正）。現在地は同じ場所の `recon.md`。
- 状態: PO 実装承認済み（2026-12-31）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 正規化ルールの一覧」と報告する。
- リポジトリは公開。試験の値は全部架空にし、本番のルールの中身を書かない。

## 触るファイル（これ以外は触らない）

- `backend/app/services/knowledge_rule_categories.py`（新規）
- `backend/app/schemas/central_masters.py`（knowledge_rules の節だけ）
- `backend/app/routers/super_admin_knowledge.py`
- `backend/tests/test_knowledge_rules_list_pg.py`・`backend/tests/test_knowledge_rule_categories.py`（新規）
- `backend/tests/test_api_error_reason_sync.py`
- `frontend/api-contract/openapi.json`（道具で作り直す）
- `frontend/src/lib/apiErrorReason.ts`・`frontend/src/lib/apiErrorReason.test.ts`
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- `frontend/src/pages/super-admin/KnowledgeAliasesTab.tsx`・`frontend/src/pages/super-admin/KnowledgeAliasesTab.test.tsx`（後ろは新規）
- `frontend/src/components/RoleKnowledgeButtonMigration.test.tsx`
- `docs/handoff/knowledge-rules-list-fix/result.md`（新規）

## やること: サーバー

### 1. 種類の定義 `knowledge_rule_categories.py`

- 冒頭の説明に「種類の定義はここだけ。画面は GET /super-admin/knowledge/categories で受け取る」と設計書の場所を書く。
- `KNOWLEDGE_RULE_CATEGORIES: dict[str, bool]`（種類 → 変換後が要るか）。この順番で置く。

| 種類 | 要るか |
|---|---|
| normalize | True |
| split | True |
| alias_normalize | True |
| exclude | False |
| message_exclude | False |
| message_exclude_no_digit | False |
| followup_plural_word | False |
| block_delimiter | False |
| status_keyword | True |

- `NORMALIZED_TO_REQUIRED = "knowledge_normalized_to_required"`
- `resolve_normalized_to(category: str, value: str | None) -> str | None`: `value` が None・空・空白だけなら、要る種類と表に無い種類は `ValueError(NORMALIZED_TO_REQUIRED)`、要らない種類は None を返す。それ以外は `value` をそのまま返す（前後の空白も変えない）。

### 2. 型（`central_masters.py`）

- `KnowledgeRuleBase.normalized_to` を `Optional[str] = Field(default=None, max_length=500)` にする。要るかの判定は口で行う、と1行書く。
- `KnowledgeRuleUpdate` の `category` と `pattern` に `min_length=1` を足す。
- `KnowledgeRuleResponse` は `BaseModel` を直に継ぐ独立の型にする。長さや値の検査は付けない。項目と順番は今と同じ（category, pattern_type, pattern, normalized_to(Optional[str]), priority, language, is_active, id, created_by(Optional[int]), created_at）。「入力の検査を継ぐと、1行のせいで一覧の全部が落ちる」と理由を1行書く。
- `KnowledgeRuleCategoryResponse`: `value: str`、`normalized_to_required: bool`。

### 3. 口（`super_admin_knowledge.py`）

- `GET /super-admin/knowledge/categories`（`require_super_admin`、`list[KnowledgeRuleCategoryResponse]`）。定義の順番で返す。冒頭の API の一覧にも足す。
- 作成: `resolve_normalized_to` の結果で保存する。`ValueError` は 400、detail は理由コードの文字列。detail には `"knowledge_normalized_to_required"` を直に書くか定数を使う（突き合わせの試験は `backend/app` の中に引用符つきの文字があるかを見る）。
- 更新: `category` か `normalized_to` が送られた時だけ、`SELECT category, normalized_to FROM public.knowledge_rules WHERE id = :id FOR UPDATE` で今の行を読む。無ければ今と同じ 404 `not_found:knowledge_rule`。送られた値を今の値に重ねて判定する。`normalized_to` が送られた時は判定の結果で保存する。`category` だけが送られた時は、判定だけして `normalized_to` は書き換えない。断る時は `rollback` してから 400。`category` に null が来た時は、判定をせずに今の 409 の道に任せる。
- CSV 取り込み: `category`・`pattern` が空なら今と同じ「必須列が空」。`normalized_to` は同じ関数で判定し、断る時も `L{行}: 必須列が空`。要らない種類の空は None で入れる。見出しに `normalized_to` の列が要る決まりは変えない。
- 一覧・削除・書き出しの SQL は変えない。

### 4. 理由コード

- `apiErrorReason.ts` の表の最後に `knowledge_normalized_to_required: "apiError.knowledgeNormalizedToRequired",`。
- ja「この種類のルールには「変換先」が必要です。入力して、もう一度保存してください。」／ en「This rule type needs a "Convert To" value. Enter one and save again.」。
- `apiErrorReason.test.ts` の数（84 → 85）と `test_api_error_reason_sync.py` の並びに1つ足す。

### 5. API の約束

`cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json`。差が knowledge の口と型だけなことを見る。ほかの所が変わったら停止する。

## やること: 画面（`KnowledgeAliasesTab.tsx`）

1. `RULE_CATEGORIES` の直書きを消す。`GET /super-admin/knowledge/categories` を最初の読み込みで取り、`ruleCategories: {value, normalized_to_required}[]` に持つ。失敗は `ruleCategoriesError` に入れ、編集の窓の種類の欄の下に出す。
2. 種類の選択肢は、受け取った一覧。編集中の値（`ruleForm.category`）が一覧に無い時は、その値を後ろに足す。
3. 変換後の欄の `*` と `required` は、選んでいる種類が `normalized_to_required` の時だけ付ける。一覧が無い時・一覧に無い種類の時は付けない（サーバーが断る）。
4. `KnowledgeRule.normalized_to` は `string | null`。編集の窓は `?? ""`。送る時、空・空白だけなら `null`、ほかはそのまま。表では空なら「—」（`<code>` で囲まない）。「—」が今ある共通の文言にあれば、そのキーを使う。
5. 一覧の URL は `/super-admin/knowledge?per_page=500`、検索の時は `/super-admin/knowledge?per_page=500&q=…`。
6. `rules`・`aliases` の初期値は `null`（まだ読んでいない）。表の中身は次の順で決める。
   - 失敗の文がある: 表の行を出さない（「データなし」も出さない）。前の一覧も出さない。
   - `null`: 1行の `<td colSpan={…}>` の中に `<LoadingBlock />`（`components/loading`。`docs/CC_UI_GOVERNANCE.md:27`。文字だけの表示は自動確認が止める。名前は部品の既定の `common.loading` を使う）
   - 0件: 今と同じ `common.noData`
   - ほか: 一覧
7. 読み込みの失敗は `ruleLoadError`・`aliasLoadError` に分ける。読み始めに消し、失敗したら文を入れて一覧を `null`、選択を空にする。成功したら文を空にする。文は下の `loadError` の文を使い、サーバーの文は使わない。
8. `suppliersError` の文も `loadError.suppliers` にする。
9. 保存と削除の失敗（`ruleError`・`aliasError`）は、窓が開いていれば窓の中（ボタンの上）、閉じていれば今の場所に出す。両方には出さない。窓を閉じる時（閉じる・取り消し）は文を消す。閉じた後に遅れて届いた失敗は、今の場所に出る（今ある試験が見ている）。
10. 失敗の文は全部 `<div className="error-message" role="alert">`。
11. ルールの表に「有効／無効」の列を、言語の列の後ろに足す。見出しは `common.status`、中身は `components/Badge.tsx` の `Badge`（有効は `success`＋`common.active`、無効は `neutral`＋`common.inactive`）。手本は `SupplierExtractionRulesPage.tsx:402-404`。colSpan は 9。
12. 新規作成の最初の種類（normalize）は変えない。

### 文言（ja・en 同じキー。`superAdmin.knowledge` の下）

| キー | ja | en |
|---|---|---|
| categories.followup_plural_word | 複数を指す言葉 | Words for Multiple Items |
| categoryHelp（後ろに足す） | 「複数を指す言葉」は、一致方法が部分一致の時だけ働きます。「変換先」に * が無い種類は、空のまま保存できます。 | "Words for Multiple Items" works only with the "Substring" match method. You can leave "Convert To" blank for types where it has no *. |
| loadError.rules | ルールの一覧を読み込めませんでした。通信の状態を確かめて、もう一度「検索」を押してください。 | Could not load the rules. Please check your connection and press "Search" again. |
| loadError.aliases | 仕入元個別ルールの一覧を読み込めませんでした。通信の状態を確かめて、もう一度「検索」を押してください。 | Could not load the per-supplier rules. Please check your connection and press "Search" again. |
| loadError.suppliers | 仕入元の一覧を読み込めませんでした。通信の状態を確かめて、この画面を開き直してください。 | Could not load the suppliers. Please check your connection and open this page again. |
| loadError.categories | ルールの種類を読み込めませんでした。通信の状態を確かめて、この画面を開き直してください。 | Could not load the rule types. Please check your connection and open this page again. |

「検索」「部分一致」「変換先」は、画面に出ている実物の文字（`common.search`・`patternTypes.substring`・`fields.normalizedTo`）と同じ。このカードの「変換後」は「変換先」の欄（`normalized_to`）のこと。

## 試験

名前の頭に `(K番号)` を付ける。

- `test_knowledge_rules_list_pg.py`（本物の PostgreSQL。型は `backend/tests/test_super_admin_sa_products_pg.py` の冒頭。表は `migrations/058_create_knowledge_rules.sql` を流す。前例 `backend/tests/test_supplier_extraction_overview_pg.py:27`）: K1・K2・K3・K4・K5。K2 と K3 は種類を全部回す。断られた時は DB の行が変わっていないことも見る。更新の無い id は 404。書き出した CSV に空の行があっても、そのまま取り込めることも見る。
- `test_knowledge_rule_categories.py`（DB なし）: K1 の型の試験（変換後 None・空文字・言語や長さが変わった行でも返事の型が作れる）、`resolve_normalized_to` の全部の種類と表に無い種類、K6（9種類と、ja・en の `categories` に全部の名前がある）。
- `KnowledgeAliasesTab.test.tsx`: K6・K7・K8・K9。K7 は、ルールと個別ルールのそれぞれで「失敗→データなしが無い→検索で成功→文が消えて行が出る」「成功→失敗で前の一覧が残らない」「読んでいる間は `LoadingBlock` の読み込み中が出て、データなしが無い」。K8 は、要らない種類の空→`null`、要る種類の必須、種類を替えると必須が替わる、一覧に無い保存値が残る。窓の中の失敗文が1か所だけに出ることも見る。
- `RoleKnowledgeButtonMigration.test.tsx`: 固定の URL と `categories` の返事だけを直す。ほかの確かめを弱めない。
- 試験に日本語を直に書くと、commit の前の検査（ADR-027）で止まる。`i18n.t` か JSON から作る。
- K10: commit の後、`central_masters.py`・`super_admin_knowledge.py`・`KnowledgeAliasesTab.tsx` を `git checkout origin/main --` で戻し、K1 と K7 が赤になる出力を残す。その後 `git checkout HEAD --` で戻し、`git status` が空なことを見る。
- `ui-allow` や検査の例外は足さない。

## 確かめ

A と B は同時に流す。C は B の後に流す。

- A（`backend/`）: `python -m pytest tests/test_knowledge_rule_categories.py tests/test_knowledge_rules_list_pg.py tests/test_super_admin_knowledge.py tests/test_api_error_reason_sync.py -q` と、触ったファイルの `ruff check`。本物の DB が無くて skip になったら、その数を書く（CI が流す）。
- B（`frontend/`）: `npx vitest run --config vitest.unit.config.ts --project unit src/pages/super-admin/KnowledgeAliasesTab.test.tsx src/pages/super-admin/AnalysisRulesPage.test.tsx src/components/RoleKnowledgeButtonMigration.test.tsx src/lib/apiErrorReason.test.ts` と、触ったファイルの `npx eslint --max-warnings=0`。
- A の前に `backend/` で `uv pip install --system -r requirements.txt -r requirements-dev.txt` を流す（試験の道具は dev の側にある）。
- C（`frontend/`）: `npm run prebuild` の後に、`npx tsc -b` と `npm run check:all` を同時に流す（`*.tsbuildinfo`・`vite.config.js`・`vite.config.d.ts` は commit しない）。
- `git diff --stat origin/main...HEAD` に、上のファイルと設計の文書・台帳のほかが無い。

## 終わったら

commit して同じ枝に push する。PR は作らない。結果（K1〜K11 の○×、流した命令の終わりの行）を `docs/handoff/knowledge-rules-list-fix/result.md` に書いて一緒に push する。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、確かめの赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、生の出力を付けて、返事の最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
