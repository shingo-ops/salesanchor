# 実装カード（便1）: 使われていない「仕入元個別ルール」を画面とプログラムから外す

- 親: `docs/handoff/remove-supplier-aliases/design.md`（正）。現在地は同じ場所の `recon.md`。
- 状態: PO 実装承認済み（2027-01-01）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/02-db.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 仕入元個別ルールを外す」と報告する。
- リポジトリは公開。試験の値は全部架空にする。
- DB の表は消さない。`migrations/`・`scripts/`（一番上の階層）・`.github/` は触らない。

## 触るファイル（これ以外は触らない）

消す:

- `backend/app/routers/super_admin_aliases.py`
- `backend/app/services/supplier_alias_rules.py`
- `backend/tests/test_super_admin_aliases.py`
- `backend/tests/test_supplier_alias_import_pg.py`
- `backend/tests/test_supplier_alias_rules.py`

直す（サーバー）:

- `backend/app/main.py`
- `backend/app/realtime/topics.py`
- `backend/app/services/knowledge_rule_categories.py`
- `backend/app/schemas/central_masters.py`
- `backend/app/schemas/inventory_search.py`
- `backend/app/services/inventory_search.py`
- `backend/app/routers/inventory_search.py`
- `backend/app/services/po_renderer.py`
- `backend/app/routers/purchase_orders.py`（説明文だけ）
- `backend/app/auth/dependencies.py`（説明文だけ）
- `backend/tests/error_detail_baseline.json`
- `backend/tests/test_inventory_search.py`
- `backend/tests/test_inventory_search_logic.py`
- `backend/tests/test_po_renderer.py`
- `backend/tests/test_po_mailer.py`
- `backend/tests/test_knowledge_rules_list_pg.py`
- `backend/tests/test_api_error_reason_sync.py`
- `backend/tests/test_shared_db_cleanup_lock_guard.py`
- `backend/tests/test_get_access_audit.py`

直す（画面）:

- `frontend/src/pages/super-admin/KnowledgeAliasesTab.tsx`
- `frontend/src/pages/super-admin/KnowledgeAliasesTab.test.tsx`
- `frontend/src/pages/super-admin/AnalysisRulesPage.tsx`
- `frontend/src/components/RoleKnowledgeButtonMigration.test.tsx`
- `frontend/src/components/InventorySearchBar.tsx`（冒頭の説明だけ）
- `frontend/src/lib/apiErrorReason.ts`
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- `frontend/api-contract/openapi.json`（命令で作り直す。手で直さない）
- `frontend/scripts/loading-clear-baseline.json`（数が変わった時だけ）
- `frontend/package.json`（`check:uncalled-api` を足すだけ）

新しく作る:

- `frontend/scripts/check-uncalled-api.js`
- `frontend/scripts/uncalled-api-baseline.json`
- `docs/handoff/remove-supplier-aliases/result.md`

この一覧に無いファイルが、消した名前を読んでいて壊れる時は、直さずに停止して知らせる。

## 順番（commit を分ける。1つごとに GitHub へ送る）

1. サーバーと `openapi.json`
2. 画面と文言
3. 自動の確認
4. `result.md`

## やること1: サーバー

1. 上の「消す」5つを消す。`main.py` の import と `include_router` を外す。`/super-admin/product-options` も一緒に消える（呼ぶのは外す登録欄だけ）。
2. `topics.py`: `/api/v1/super-admin/aliases` で始まる4行だけを消す。conditions と units の aliases は別物なので残す。
3. `knowledge_rule_categories.py`: `ALIAS_TEXT_REQUIRED` を消す。`require_not_blank` は残す。
4. `central_masters.py`: `SupplierAlias` で始まる4つの型と、その説明を消す。`UnitAlias` で始まる型は残す。
5. `services/inventory_search.py`: 呼び名を読む部分だけを消す。
   - `MATCHED_VIA_PRIORITY` の `supplier_alias`。
   - `alias_columns` と `alias_pred`。
   - `m_alias` の WITH 句と、それを足す `UNION ALL`。
   - `CASE` の `supplier_alias` の行2つ。
   - 数・番号・名前を書いた説明文。
   - ほかの探し方、優先の数字、返事の形、関数の名前は変えない。
   - `routers/inventory_search.py` と `schemas/inventory_search.py` は、説明の文から呼び名を外す。
6. `po_renderer.py`: 商品名はいつも標準名にする。
   - `POItemForRender.alias_text`・`PODataForRender.unregistered_aliases`・呼び名の SELECT・`unregistered` の組み立て・PDF の末尾の「alias 未登録」の欄を消す。
   - `display_name_for_pdf` は標準名を返すだけになる。残さず、使う所を `standard_name` に直す。メールの本文も `standard_name` にする。
   - 説明文を実際の動きに直す。`register_japanese_font`・宛名・差出人・金額は変えない。
   - 使わなくなった import・変数を消す。
7. `purchase_orders.py`・`dependencies.py`: 説明文から呼び名を外す。動きは変えない。
8. `error_detail_baseline.json`: `app/routers/super_admin_aliases.py` の行を消す。
9. `backend/` で `ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json` を流す。差は、消した道と型、直した説明だけのはず。

試験（サーバー）:

- 呼び名の試験は消す。同じ試験の中でほかも見ている時は、呼び名の部分だけを消す。
- `test_po_renderer.py`: 標準名が PDF とメールの本文に出て、「alias 未登録」「unregistered alias」が出ないことを見る試験を1つ残す（無ければ足す）。
- `test_inventory_search.py`: 呼び名のほかの探し方の試験は、期待の値を変えずに残す。
- `test_shared_db_cleanup_lock_guard.py`・`test_get_access_audit.py`・`test_api_error_reason_sync.py`: 消したものの登録だけを外す。
- 期待の値を変えないと通らない試験が、呼び名のほかにあれば停止する。

## やること2: 画面

1. `KnowledgeAliasesTab.tsx`: 「仕入元個別ルール」の節・ポップアップ・削除の確認・state・読み込み・型を消す。仕入元と商品の選択肢の読み込みも消す。正規化ルールの動きと見た目は変えない。冒頭の説明を実際の形に直す。
2. 消した節の場所（正規化ルールの節の下）に案内を置く。
   - 部品は `components/Callout.tsx`（`variant="info"`）と `components/Button.tsx`（`variant="secondary"`・`size="sm"`）。新しい CSS と新しい部品は作らない。並びの間は今ある変数（`var(--space-2)` など）。
   - 題と本文は新しい文言 `superAdmin.knowledge.whereToRegister.title`・`superAdmin.knowledge.whereToRegister.body`。
   - 題（日）: 「仕入元ごとの読み方と、商品の呼び名の登録先」
   - 題（英）: `Where to register supplier rules and product names`
   - 本文（日）: 「仕入元ごとの読み方は「仕入元別ルール」で決めます。商品の別の呼び名は「商品マスタ」の検索キーワードに登録します。」
   - 本文（英）: `Set how each supplier's posts are read in "Per-Supplier Rules". Register other names for a product as search keywords in "Product Master".`
   - 英語の画面の名前は、`analysisRules.sidebar.extractionRules` と `analysisRules.sidebar.productMaster` の英語の値に合わせる。違う時はその値に直す。
   - ボタンの文は新しく作らない。`LineWorkflowGuidePanel.tsx` が使う `openExtractionRules` と `openProductMaster` の文言を、同じキーで使う。
   - ボタンの `data-testid` は `open-extraction-rules` と `open-product-master`。
3. `KnowledgeAliasesTab` に `onNavigate: (key: string) => void` を足す。`AnalysisRulesPage.tsx` は `onNavigate={handleSectionChange}` を渡す。ボタンは `extraction-rules` と `product-master` を渡す。
4. 文言: 使わなくなったキーを日英の両方から消す。消す前に、キーごとに `git grep` で使う所が0件であることを確かめる。対象は次のとおり。
   - `superAdmin.knowledge` の `aliasesSection`・`aliasesHelp`・`newAlias`・`selectSupplier`・`resolvedProductHelp`。
   - `superAdmin.knowledge.loadError` の `aliases`・`suppliers`。
   - `superAdmin.knowledge.fields` の `supplierId`・`supplierName`・`aliasText`・`resolvedProduct`。
   - `matchedVia` の `supplier_alias`。`apiError` の `supplierAliasTextRequired`。
   - `superAdmin.knowledge.title` は消さずに「正規化ルール」・`Normalization Rules` に直す。
   - 古い在庫検索の入力の例文（「仕入元 alias」を含む文）から、呼び名の部分を外す。
   - `csvImport` などの CSV の文言と、種類の名前（`alias_normalize` など）は触らない。
5. `apiErrorReason.ts`: `supplier_alias_text_required` の行を消す。

試験（画面）:

- `KnowledgeAliasesTab.test.tsx`・`RoleKnowledgeButtonMigration.test.tsx`: 呼び名の側の場合だけを消す。正規化ルールの側の場合は、期待の値を変えずに残す。
- 正規化ルールだけになって意味を失う試験（片方が失敗しても、もう片方は出る）は消し、`result.md` に名前を書く。
- 足す試験1: 案内の題が見え、`alias-row-` で始まる行と `aliases-new` が無い。
- 足す試験2: 2つのボタンを押すと、`onNavigate` が `extraction-rules`・`product-master` で1回ずつ呼ばれる。
- 足す試験3: 画面を開いた時に、`/super-admin/aliases`・`/super-admin/product-options` を呼ばない。

## やること3: 自動の確認 `check-uncalled-api.js`

手本は `frontend/scripts/check-loading-clear.js`（説明の書き方・自己点検・表との突き合わせ）。

1. 入口: `index.html` と `viewer/index.html` の script の `src`。
2. 入口から import をたどり、画面が使うファイルを集める。
   - 読み取りは、今入っている `typescript` の `ts.createSourceFile` を使う。正規表現で読まない。新しい依存は足さない。
   - たどるもの: 値の import、中身だけの import、`export … from`、`import()`。`import type` と型だけの `export` はたどらない。
   - 道の書き方は `@/`（`src/`）と相対。`.tsx`・`.ts`・`index.tsx`・`index.ts` の順に探す。`.js` で終わる指定は `.ts` も探す。
   - 試験（`.test.`）・見本（`.stories.`）・型の宣言（`.d.ts`）は入れない。
3. 集めたファイルの文字列とテンプレート文字列から、`/` と英字で始まるものを集める。`${…}` は「どんな値でもよい1区切り」にする。`?` から後ろと、末尾の `/` は外す。説明文の中は見ない。
4. `api-contract/openapi.json` の道から、頭の `/api/v1` を外し、`{…}` を「どんな値でもよい1区切り」にして比べる。
   - 同じ区切りの数で、API の決まった語が全部合えば「呼ばれている」。
   - 画面の側の最後の区切りの後ろに `${…}` が付く形（問い合わせの条件を付ける書き方）は、その部分を外して比べた時も「呼ばれている」にする。
5. 「呼ぶ所が見つからない」道の一覧を、`uncalled-api-baseline.json` と比べる。
   - 形は `{ "/api/v1/…": "理由" }`。道の順に並べる。
   - 表に無い道がある: 赤。
   - 表にある道が、呼ばれるようになった・API から消えた: 赤。
   - 理由が空: 赤。
   - 赤の文には、道の名前と、次にすることを書く。「API が要らなければ消す。その API が読む登録欄に、ほかの使い道があるかも確かめる。画面のほかから呼ぶなら、表に理由を1行書く」。
6. 入口が無い、入口から届くファイルが1つも無い、`openapi.json` の道が0件の時は、緑にせず赤にする。
7. 今ある分の理由は、全部「導入時点（2027-01-01）」にする。表は、やること1と2の後の形で作る。表を作り直す引数 `--write` を付ける。今ある理由は残し、新しい道の理由は空にする（空は赤になる）。
8. 引数 `--root` で `frontend` の場所を変えられるようにする（過去のコードで試すため）。
9. 自己点検: 動くたびに、一時フォルダの作り物で次を確かめる。1つでも違えば赤。
   - 画面が API を呼ぶ: 緑。
   - その画面を入口から外す（ファイルは残す）: 赤。
   - 外したまま、表に理由を書く: 緑。
   - 理由を空にする: 赤。
   - 外した画面を戻し、表に残す: 赤。
   - 道を説明文にだけ書く: 赤。
10. `package.json`: `check:uncalled-api` を足し、`check:all` の最後にも足す。

## 確かめ（A・B・C は同時に流す）

- 先に `uv venv --python 3.12 /tmp/aliasenv` で場所を作り、`backend/` で `uv pip install --python /tmp/aliasenv/bin/python -r requirements.txt -r requirements-dev.txt`。画面は `frontend/` で `npm ci`。
- A（`backend/`）: 直した試験のファイルと `tests/test_error_detail_guard.py`、`tests` の中で `topics` を見る試験。
- B: 直した Python のファイルの `ruff check`。
- C（`frontend/`）: `npx tsc --noEmit`・直した2つの試験・`npm run check:all`。
- 本物の DB の試験は skip でよい（GitHub の自動確認が流す）。PostgreSQL を自分で立てない。印を手で付けて skip を外さない。
- `git grep -n "supplier_aliases" -- backend/app` が0件。
- `git grep -n "SupplierAlias\|super-admin/aliases\|product-options\|supplier_alias" -- backend/app frontend/src frontend/api-contract` が0件（足す試験3の中の道の名前は残ってよい）。
- `git diff --stat origin/main...HEAD` に、上のファイルと設計の文書・台帳のほかが無い。`migrations/` の差が無い。

## 終わったら

`result.md` に、commit の番号、流した命令の終わりの行、skip の数、消した試験の名前、表に入った道の数を書く。PR は作らない。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、確かめの赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、生の出力を付けて、返事の最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
