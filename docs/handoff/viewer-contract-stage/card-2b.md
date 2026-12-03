# card: 便2b 商材とプランの登録画面（ADR-1061）

- 状態: 実装の承認済み。設計の審査 1回目 REVISE（ブランチ origin/release/viewer-contract-card-2b-review1 の docs/handoff/viewer-contract-stage/review-2b-architect-1.md）の R1 と L1〜L6・L8・L9 を反映済み（審査 2回目 APPROVE（ブランチ origin/release/viewer-contract-card-2b-review2 の review-2b-architect-2.md）の L1〜L4 も反映済み（L5 は画面から起きないので直さない）。L7・L10 は直さない。理由は審査のとおり前例の画面と同じ・起きる幅が狭い）。設計は PO 承認済み（2026-11-12、ideal-state 54。§3-4d は PO 2026-11-09「2」「1」・2026-11-11「1」）。PO 2026-12-04 00:46「2」（振込先の実データ登録は飛ばし、請求書作成ページの整備の次の段に進む）。この指示書が main に入ってからクラウドに渡す。
- きっかけ: 全体設定の「商材とプラン」は今「準備中」の画面（frontend/src/App.tsx:333〜:341 の ComingSoonPage）。書く口も無い。便3（請求書）の前に PO が最初の商材・プランをこの画面で入れる（design.md §4 の（２））。
- 設計: docs/handoff/viewer-contract-stage/design.md §3-4d（画面・口・値の決まり）・§3-4（表と RLS の決まり）・§8 A45。
- 担当: クラウドの Sonnet。§1 のファイルだけを作る・直す。本番・secrets・DB・migrations には触らない。PR は作らない（Opus が作る）。
- 基準: origin/main `f3aa7fff7`。行番号がずれていたら「変更前」の文字列で場所を探す。件数が §0-3 と合わなければ BLOCKED。
- 危険便か: いいえ（migrations/・deploy.yml・本番 scripts/ に触らない。表は 20261112_150000 の移行で本番に既にある）。
- 本カードの許可・禁止は、過去便の禁止条項をすべて上書きする。

## Opus の決めごと

- D1 新しい口は backend/app/routers/super_admin_sa_products.py の1ファイルに置く。形は backend/app/routers/super_admin_tax_rates.py と同じ（text() の SQL・`dependencies=[Depends(require_super_admin)]`・書く処理だけ `set_operator_context` を try の中で張り finally で `reset_operator_context`・`_sqlstate` で 23505 を見分ける）。router は prefix なしの `APIRouter(tags=["super-admin"])` で、道は `/super-admin/sa-products`・`/super-admin/sa-products/{product_id}`・`/super-admin/sa-products/{product_id}/plans`・`/super-admin/sa-plans/{plan_id}` を各関数に書く。backend/app/main.py に import（`super_admin_tax_rates,` の行の直後に `super_admin_sa_products,  # ADR-1061 便2b: 商材とプラン`）と include_router（税率の塊の直後に同じ形の塊）を足す。
- D2 含む機能の型は router のファイルの頭に `FeatureKey = Literal["inventory_view", "sheet_distribution"]` で置く（並びは移行の CHECK と同じ）。画面は別に一覧を持たない（design.md §3-4d「含む機能の一覧の正本」）。
- D3 GET /super-admin/sa-products: `{"products": [...], "sellers": [...]}` を返す。products は public.sa_products を id の順、各商材の plans は public.sa_plans を id の順。seller_tenant_name は public.tenants.tenant_name を JOIN で読む（写さない）。plans の feature_keys は public.sa_plan_features を読み、FeatureKey の並びの順に並べた配列（無ければ []）。使わない行（is_active false）も返す。sellers は public.tenants の id・tenant_name・is_active を id の順（is_active は列が NULL を許すので型は `bool | None`。値を作り替えない）。表を読む SQL は4本まで（商材と発行元の名前の JOIN・プラン・機能・sellers）で、商材ごとに SQL を流さない。
- D3b 受け取りの値の決まり（全部の書き込みの口で同じ。表の CHECK・NOT NULL に DB で当たる前に 422 で止め、500 にしない）:
  - 共通の型をファイルの頭に置く: `ProductCode = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,49}$")]`（プランの code も同じ）、`NameStr` = 前後の空白を取って1〜100字（空白だけは 422。StringConstraints(strip_whitespace=True, min_length=1, max_length=100)）、`PaymentDays = Annotated[int, Field(ge=1, le=90)]`、`PriceJpy = Annotated[StrictInt, Field(ge=0, le=999_999_999_999)]`（列は BIGINT。上限は画面の数の桁が狂わない範囲。StrictInt なので 1.5・1.0・true は 422）。
  - 返す形も pydantic の型（SaPlanOut・SaProductOut・SellerOut・SaProductListOut）で書き、各口に `response_model` を付ける（ADR-1010 の Decision 1。画面は生成された型を使う。D11）。
  - PUT の直せる欄は `X | None = None` で持ち、`@model_validator(mode="after")` で「model_fields_set にあって値が None の欄」があれば ValueError（→ 422）。feature_keys の null も同じ 422。DB の NOT NULL まで届かせない。
  - PUT の直せない欄（code・seller_tenant_id・billing_type・billing_interval）は `Any = None` で持つ。値が null でも送られた物として immutable の 422 にする（D5・D7）。
  - PUT で送られた直せる欄が0（`{}`）でも、`UPDATE … SET updated_at = now() WHERE id = :id` を流し、変えた行数が1でなければ RuntimeError（行が無いときは先に 404）。
- D4 POST /super-admin/sa-products（201）: 受け取りは code（ProductCode）・name（NameStr）・seller_tenant_id（int）・default_payment_days（PaymentDays。既定 3）。`extra="forbid"`。seller_tenant_id の会社が public.tenants に無ければ書かずに 422 detail "sa_product.seller_not_found"。code の重なり（23505）は 409 "sa_product.code_taken"。返すのは D3 の商材1行の形（plans は []）。
- D5 PUT /super-admin/sa-products/{product_id}: 受け取りは name（NameStr）・default_payment_days（PaymentDays）・is_active（bool）（どれも省いてよい。null は D3b で 422）と、直せない項目 code・seller_tenant_id（D3b の Any）。`extra="forbid"`。処理の最初で code か seller_tenant_id が送られていたら（`model_fields_set` で見る）何も書かずに 422 "sa_product.immutable"。行が無ければ 404 "sa_product.not_found"。送られた項目だけ `UPDATE … SET …, updated_at = now() WHERE id = :id` し、変えた行数が1でなければ RuntimeError（design.md §8 A31 の処理の動き）。返すのは D3 の商材1行の形（plans 付き）。
- D6 POST /super-admin/sa-products/{product_id}/plans（201）: 受け取りは code（ProductCode）・name（NameStr）・billing_type（Literal["one_time","subscription"]）・billing_interval（Literal["month","year"] か null。既定 null）・unit_price_jpy（PriceJpy）・feature_keys（list[FeatureKey]。既定 []）。`extra="forbid"`。商材が無ければ 404 "sa_product.not_found"。one_time で billing_interval がある、subscription で無い、のどちらも書かずに 422 "sa_plan.billing_interval_mismatch"。feature_keys に重なりがあれば 422 "sa_plan.feature_keys_duplicate"。1つの取引でプランを INSERT し、機能を1行ずつ INSERT。商材内の code の重なり（23505）は 409 "sa_plan.code_taken"。返すのはプラン1行の形（D3 の plans の1つ）。
- D7 PUT /super-admin/sa-plans/{plan_id}: 受け取りは name（NameStr）・unit_price_jpy（PriceJpy）・is_active（bool）・feature_keys（list[FeatureKey]）（どれも省いてよい。null は D3b で 422）と、直せない項目 code・billing_type・billing_interval（D3b の Any）。`extra="forbid"`。どれかが送られていたら何も書かずに 422 "sa_plan.immutable"。行が無ければ 404 "sa_plan.not_found"。feature_keys の重なりは 422 "sa_plan.feature_keys_duplicate"。1つの取引で、送られた列と updated_at を UPDATE（feature_keys だけのときも updated_at を進める。変えた行数が1でなければ RuntimeError）し、feature_keys が送られたときだけ `DELETE FROM public.sa_plan_features WHERE plan_id = :id` してから入れ直す。返すのはプラン1行の形。
- D8 DELETE の道は作らない。
- D9 backend/app/realtime/topics.py の、`("DELETE", "/api/v1/super-admin/tax-rates/{rate_id}"): …,` の行の直後に4行を足す。値は税率の行と同じ書き方の理由の文:
  - `("POST", "/api/v1/super-admin/sa-products"): "商材とプラン ADR-1061 便2b: 最高管理者だけが使う商材の追加で画面更新の通知対象外（保存した画面は自分で読み直す）",`
  - `("PUT", "/api/v1/super-admin/sa-products/{product_id}"): "商材とプラン ADR-1061 便2b: 最高管理者だけが使う商材の直しで画面更新の通知対象外（保存した画面は自分で読み直す）",`
  - `("POST", "/api/v1/super-admin/sa-products/{product_id}/plans"): "商材とプラン ADR-1061 便2b: 最高管理者だけが使うプランの追加で画面更新の通知対象外（保存した画面は自分で読み直す）",`
  - `("PUT", "/api/v1/super-admin/sa-plans/{plan_id}"): "商材とプラン ADR-1061 便2b: 最高管理者だけが使うプランの直しで画面更新の通知対象外（保存した画面は自分で読み直す）",`
- D10 誤りの detail はキーの文字だけ（日本語の文を入れない）。画面の理由コードの表 frontend/src/lib/apiErrorReason.ts には足さない（税率の画面と同じく、画面の中で detail を t() のキーに直す）。detail に `not_found:` の形は使わない。
- D11 画面のファイル:
  - frontend/src/pages/super-admin/saProductsForm.ts: 型は手で書かず、生成された型から取る（`import type { components } from "../../api/generated/schema";` で `components["schemas"]["SaProductOut"]` など。前例 frontend/src/features/tcg-sold-out/soldOutApi.ts:3〜:9。ADR-1010）。含む機能の一覧の定数も置かない（D2。型は生成された型の feature_keys の要素の型を使う）。入力の形⇔送る形の変換（商材の作る形・直す形、プランの作る形・直す形。直す形には直せない項目を入れない）・請求の種類の選択の値（"one_time"・"month"・"year" の3つ）と billing_type／billing_interval の対応・detail から文言キーへの変換（D12 のキー。知らない値は errorGeneric）。
  - frontend/src/pages/super-admin/SaProductsPage.tsx: 画面の本体（一覧・Drawer）。
  - frontend/src/pages/super-admin/SaProductModal.tsx・SaPlanModal.tsx: 足す・直すの Modal（作るときと直すときで同じ部品。直すときは直せない欄を disabled で見せる）。
  - frontend/src/App.tsx: import 1行（`import TaxRatesPage …` の直後に `import SaProductsPage from "./pages/super-admin/SaProductsPage";`）と、sa-products の Route の element を `<SaProductsPage />` に差し替え（ComingSoonPage の塊を1行の `<Route path="sa-products" element={<SaProductsPage />} />` にする）。ComingSoonPage の import は他でも使うので消さない。
- D12 画面の中身は design.md §3-4d のとおり:
  - 最高管理者でなければ PageLayout の中に「権限がありません」（superAdmin.accessDenied）を出し、API を呼ばない（TaxRatesPage.tsx:120〜:132 と同じ）。PageLayout の navKey は "nav.superAdminSaProducts"、subtitleKey は "superAdmin.saProducts.subtitle"。
  - 通信は TaxRatesPage と同じく lib/api の api.get・api.post・api.put と useState（useApiCache・useApiQuery は使わない）。保存のあとは一覧を読み直し、開いている Drawer の商材は読み直した一覧から引き直す。
  - 一覧は DataTable（onRowClick で Drawer を開く・rowTestId `sa-product-row-{id}`）。列は 名前・コード・発行元の会社・既定の支払日数・状態（Badge。使う＝variant "success"、使わない＝variant "neutral"）・プランの数。空は EmptyState（size "compact"）。
  - 見出しの右（ContentToolbar の right）に「商材を足す」Button（variant "primary"・size "sm"）。
  - Drawer（title は商材の名前）の中: 商材の項目（コード・発行元・既定の支払日数・状態）・「商材を直す」と「プランを足す」の Button・プランの DataTable（列は 名前・コード・請求の種類（1回だけ／毎月／毎年）・金額（税抜の円。`t("superAdmin.saProducts.priceValue", { price })` で、price は `Number(v).toLocaleString("ja-JP")`）・含む機能（t() の名前を「、」で並べる。言葉は t() のキー superAdmin.saProducts.featureSeparator）・状態の Badge・「直す」Button）。
  - 商材の Modal の欄: コード（TextField）・名前（TextField）・発行元の会社（Select。options は sellers の id と tenant_name。is_active が false の会社は disabled）・既定の支払日数（TextField type number、1〜90）・使う（Toggle。直すときだけ出す）。
  - プランの Modal の欄: コード・名前（TextField）・請求の種類（Select。options は D11 の3つ。文字は t()）・金額（TextField type number、min 0、step 1）・含む機能（Checkbox を FeatureKey の2つ分。label は `t("superAdmin.saProducts.features.<key>")`。並びは API の値の並びではなく、2つのキーを画面のコードに書く。この2つのキーの並びは ja.json の features の塊の並びと同じにする）・使う（Toggle。直すときだけ出す）。
  - Toggle は Toggle.tsx の props（checked・onCheckedChange・id）で、外側の label で名前を付ける（前例 frontend/src/pages/admin/InvoiceRegistrationField.tsx）。
  - 誤りは Modal の中の Callout（variant "warning"。role が alert になる。Callout.tsx の variant は warning と info の2つだけ。title は superAdmin.saProducts.errorTitle）に出す。成功は一覧の上に `success-message`（TaxRatesPage.tsx:208〜:212 と同じ）。
  - 消すボタンは作らない。
  - 新しい CSS ファイルを作らない。色・寸法の値を書かない（ADR-067）。生の select・input を書かない（ADR-144）。
- D13 文言キー: ja.json と en.json の superAdmin の中の新しい塊 "saProducts"（今は無い）に置く。両方で同じキー。日本語の直書きは0（ADR-027）。features の塊は inventory_view「在庫の閲覧」/"Inventory view"、sheet_distribution「シートの配布」/"Sheet distribution"。請求の種類は oneTime「1回だけ」・monthly「毎月」・yearly「毎年」。誤りの文は D4〜D7 の detail の8つ（seller_not_found・code_taken（商材）・immutable（商材）・not_found（商材）・billing_interval_mismatch・code_taken（プラン）・immutable（プラン）・not_found（プラン））と feature_keys_duplicate・入力の形（422 で detail がキーでないとき）・それ以外の、合わせて11の文。文は「何が起きたか＋次にすること」の形（ADR-1071）。
- D14 試験の会社: 発行元には会社 999 を使う（既存の試験 backend/tests/test_viewer_contract_public_tables_pg.py:89 が同じ pg fixture で seller_tenant_id 999 を INSERT して通っている）。無い会社には 123456 を使い、試験の中で先に `SELECT count(*) FROM public.tenants WHERE id = 123456` が0であることを確かめる。

## 0. カード発行前チェック

| # | 確かめたこと | 結果 |
|---|---|---|
| 1 | 設計の節（§3-4d・§8 A45）と PO の答えを指している | ○ |
| 2 | 触るファイルを §1 に全部並べた（新しく作る9・直す6） | ○ |
| 3 | 直すファイルの「変更前」の文字列を f3aa7fff7 で数えた（§0-3） | ○ |
| 4 | 危険パス（migrations/・deploy.yml・本番 scripts/）を含まない | ○ |
| 5 | 対象外（表・移行・請求書の作成画面・閲覧者の請求書の口）を書いた | ○ |
| 6 | 画面の文字はすべて t()。ja.json と en.json に同じキーを足す | ○ |
| 7 | 新しい置き場所を作らない（値は今の3表だけ。発行元の名前は tenants を読む。機能の正本は表の CHECK） | ○ |
| 8 | 試験のコマンドは今のリポジトリにある（pytest・vitest・tsc・eslint）。実 PostgreSQL の試験は CI で動き、手元では skip と出てよい（先例 backend/tests/test_viewer_contract_public_tables_pg.py の needs_ci_pg） | ○ |
| 9 | 停止の条件を §4 に書いた | ○ |
| 10 | 報告の形を §5 に書いた | ○ |

A45 のうち2つは便3へ回す（Opus の判断。理由: 閲覧者の請求書の作成画面と口がまだ無く、試せないため。f3aa7fff7 で backend/app に閲覧者の請求書を作る口は0件。backend/app/routers/invoices.py:309 の invoice-draft は会社どうしの請求書で別物）:
- 「使わないにした商材とプランは請求書の作成画面の選択肢に出ない」
- 「プランの金額を直しても発行済みの請求書の金額は変わらない」
この2つは便3のカードの受入条件に入れる（design.md §8 A45 に注記を足す）。

## 0-2. 読んだ節

- docs/ai-agents/executor-checklist.md の 00-common・03-file・10-executor。
- docs/handoff/design-partner-card-ops/guards/00-common.md（1手順1コマンド・出力に上限・プレースホルダなし・commit と push は git log で確かめる）・11-lint.md。照合: 手順はすべて `cd` で始まる（L01）・`gh pr create` なし（L08）・`rm ` なし（L11）・`gh run view` なし（L21）・`--admin` `--auto` なし（L18）・`sleep` なし。

## 受領確認

最初の返事の1行目と2行目に次を書く。

```
RECEIVED viewer-contract-bin2b HEAD=（git rev-parse HEAD の40文字）
本報告はカード 便2b 商材とプランの登録画面 の実行結果である
```

## 0-3. 実装前点検

手順2で数える。1つでも違えば停止する（BLOCKED）。

| # | ファイル | 数える文字列 | 期待 |
|---|---|---|---|
| P1 | frontend/src/App.tsx | `title={t("nav.superAdminSaProducts")}` | 1 |
| P2 | frontend/src/App.tsx | `import TaxRatesPage from "./pages/super-admin/TaxRatesPage";` | 1 |
| P3 | backend/app/main.py | `super_admin_tax_rates.router, prefix="/api/v1", tags=["super-admin"],` | 1 |
| P4 | backend/app/realtime/topics.py | `("DELETE", "/api/v1/super-admin/tax-rates/{rate_id}"):` | 1 |
| P5 | frontend/src/locales/ja.json と en.json | `"saProducts": {` | 0 と 0 |
| P6 | backend/app/routers/ | `sa-products` | 0 |
| P7 | migrations/20261112_150000_create_viewer_contract_public_tables.sql | `CHECK (feature_key IN ('inventory_view', 'sheet_distribution'))` | 1 |
| P8 | frontend/src/pages/super-admin/ | SaProductsPage.tsx のファイル | 無い |

## 1. 触るファイル

新しく作る（9）:
- backend/app/routers/super_admin_sa_products.py
- backend/tests/test_super_admin_sa_products.py（DB を使わない。403 と 422 の形）
- backend/tests/test_super_admin_sa_products_pg.py（実 PostgreSQL。助けの関数は test_viewer_contract_public_tables_pg.py から import する）
- frontend/src/pages/super-admin/saProductsForm.ts
- frontend/src/pages/super-admin/saProductsForm.test.ts
- frontend/src/pages/super-admin/SaProductsPage.tsx
- frontend/src/pages/super-admin/SaProductModal.tsx
- frontend/src/pages/super-admin/SaPlanModal.tsx
- frontend/src/pages/super-admin/SaProductsPage.test.tsx

直す（6）:
- backend/app/main.py（import 1行・include_router 1塊）
- backend/app/realtime/topics.py（4行）
- frontend/src/App.tsx（import 1行・Route 1つ）
- frontend/src/locales/ja.json・frontend/src/locales/en.json
- frontend/api-contract/openapi.json（手順6で作り直すだけ。手で書かない）

触らない: migrations/・backend/tests/conftest.py・backend/tests/test_viewer_contract_public_tables_pg.py・frontend/src/components/（金型を足さない・直さない）・frontend/src/lib/apiErrorReason.ts・frontend/src/pages/super-admin/settings/（settingsNav.ts と SettingsHubPage.test.tsx は変えない。SettingsHubPage.test.tsx は自分で道を組むので App.tsx の差し替えに影響されない）・frontend/src/config/routeTitles.ts・backend/app/routers/invoices.py。

## 2. 試験に入れること

DB を使わない（test_super_admin_sa_products.py。形は test_viewer_contract_public_tables_pg.py:45〜:72 の非 PG の部分）:
- T1 最高管理者でない人は5本の口（GET・POST 商材・PUT 商材・POST プラン・PUT プラン）がすべて 403。
- T2 422 の形: 商材の code "A-1"・"-a"・51字、name ""・"   "・101字、default_payment_days 0・91、知らない欄。プランの code "A-1"、name "   "、unit_price_jpy -1・1.5・1000000000000、billing_type "weekly"、feature_keys ["x"]。商材の PUT の name ""・name null・default_payment_days 0・is_active null。プランの PUT の unit_price_jpy -1・name null・feature_keys null・is_active null。どれも 422（DB を使わないので、検証で止まることの確かめ）。
- T3 router の FeatureKey の並び（typing.get_args）が、移行のファイルの `ck_sa_plan_features_feature_key` の CHECK の IN の中の並びと同じ（ファイルを読んで正規表現で取り出す。A45）。
- T4 `app.routes` に `/api/v1/super-admin/sa-products` と `/api/v1/super-admin/sa-plans` で始まる DELETE の道が0本（A45「消す道が無い」）。

実 PostgreSQL（test_super_admin_sa_products_pg.py。`needs_ci_pg`・pg fixture・`_setup`・`_app_conn_and_url`・`_api` を流用。書くのはアプリの役割 salesanchor_app の URL）:
- K1 商材を足す（201）→ GET に出る。seller_tenant_name が会社 999 の tenant_name と同じ。sellers に会社 999 がいる。
- K2 同じ code の商材は 409 sa_product.code_taken。会社 123456 は 422 sa_product.seller_not_found。どちらも sa_products の行の数が変わらない。
- K3 商材の PUT で name・default_payment_days・is_active が変わる。code か seller_tenant_id を送ると（値が null でも）422 sa_product.immutable で行が変わらない（updated_at も同じ）。name null を送ると 422 で行が変わらない（updated_at も同じ）。`{}` を送ると 200 で updated_at だけ進む。無い id は 404 sa_product.not_found。
- K4 プランを足す: subscription・month・feature_keys ["sheet_distribution","inventory_view"] で 201。GET の feature_keys が ["inventory_view","sheet_distribution"] の順。one_time と month の組、subscription と null の組は 422 sa_plan.billing_interval_mismatch。同じ商材で同じ code は 409 sa_plan.code_taken。別の商材なら同じ code が通る。無い商材は 404 sa_product.not_found。feature_keys の重なりは 422 sa_plan.feature_keys_duplicate。
- K5 プランの PUT: unit_price_jpy・name・is_active が変わる。feature_keys [] で機能の行が0になる。feature_keys を送らないと機能の行は変わらない。code・billing_type・billing_interval のどれかを送ると 422 sa_plan.immutable で行が変わらない。name null か feature_keys null を送ると 422 で行も機能の行も変わらない（updated_at も同じ）。無い id は 404 sa_plan.not_found。
- K6 使わないにした商材とプランも GET に出る（is_active false）。
- K7 印が張られないと書けない（A31 の処理の動き）: `app.routers.super_admin_sa_products.set_operator_context` を何もしない関数に差し替え、商材の POST が 500 になり行が増えない。商材の PUT は変えた行数が0で RuntimeError（500）になり行が変わらない（前例 test_viewer_contract_public_tables_pg.py の `_no_flag` と `_api_or_error`）。

画面（saProductsForm.test.ts）:
- 請求の種類の3つの値と billing_type／billing_interval の往復。
- 直す形に直せない項目が入らない。空の名前の前後の空白を取る。
- detail のキー9種（D13 の8つと feature_keys_duplicate）から文言キーへ。422 で detail がキーでない（配列）ときは入力の形の文、知らない値は errorGeneric。合わせて11の文。

画面（SaProductsPage.test.tsx。形は TaxRatesPage.test.tsx）:
- 最高管理者でないと「権限がありません」で api.get を呼ばない。
- 一覧に商材の行と状態の Badge（使う・使わない）が出る。行を押すと Drawer にプランの行・金額・含む機能の名前が出る。
- 商材を足す: Modal に入れて保存すると api.post が `/super-admin/sa-products` と正しい形で呼ばれ、一覧を読み直す。409 sa_product.code_taken で Modal に Callout の文が出る。
- プランを直す: Modal のコード・請求の種類が disabled、保存の api.put の形にコード・請求の種類が無い。
- 画面に「削除」のボタンが無い。

## 3. 手順

1. `cd` で作業場所を作る: `git fetch origin` → `bash scripts/new-worktree.sh release/viewer-contract-bin2b-sa-products` → 表示された場所へ cd。ブランチが origin にあれば `git switch -C release/viewer-contract-bin2b-sa-products origin/release/viewer-contract-bin2b-sa-products`（merge は使わない。scripts/agent-hooks/cloud/rules.md）。
2. `./scripts/dev/executor-preflight.sh` を流す。§0-3 を1つずつ数える（git grep -c か grep -c）。違えば BLOCKED。
3. §1 のファイルを D1〜D14 のとおり作る・直す。
4. 試験を流す（1つずつ）:
   - `cd backend && python3.12 -m pytest tests/test_super_admin_sa_products.py tests/test_super_admin_sa_products_pg.py tests/test_realtime_topics.py tests/test_viewer_contract_public_tables_pg.py -q`（Python 3.12 の venv。先例 docs/handoff/auth-new-device-approval/stageW-card.md:163〜:164）
   - 先に手順6を1回だけ流して openapi.json を作り直し、`cd frontend && npm run generate:api-types` で生成された型を作る（生成物 src/api/generated/ は commit しない。.gitignore:128）。
   - `cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/pages/super-admin/saProductsForm.test.ts src/pages/super-admin/SaProductsPage.test.tsx src/pages/super-admin/settings/SettingsHubPage.test.tsx src/pages/super-admin/TaxRatesPage.test.tsx`
   - `cd frontend && npx tsc --noEmit -p .`
   - `cd frontend && npx eslint src/pages/super-admin/SaProductsPage.tsx src/pages/super-admin/SaProductModal.tsx src/pages/super-admin/SaPlanModal.tsx src/pages/super-admin/saProductsForm.ts src/App.tsx`
   - ja.json と en.json の superAdmin.saProducts のキーが同じことを `node -e` で数えて報告する。
   - `cd frontend && npm run check:i18n-missing-keys`・`npm run check:loading-clear`・`npm run check:error-text-next-action`・`npm run check:page-layout`・`npm run check:page-size`（CI の check:all の一部。1つずつ）。
5. 日本語の直書きが無いことを確かめる: `cd frontend && grep -nP '[\x{3040}-\x{30ff}\x{4e00}-\x{9fff}]' src/pages/super-admin/SaProductsPage.tsx src/pages/super-admin/SaProductModal.tsx src/pages/super-admin/SaPlanModal.tsx src/pages/super-admin/saProductsForm.ts`（コメント以外で0行）。
6. 口の形の書き出しを作り直す（手順4の2つ目（生成の箇条書き）で1回だけ流す。ここに来たら流し直さず、`git diff --stat -- frontend/api-contract/` で差だけ確かめる。CI「API contract is up to date」。.github/workflows/api-contract-check.yml:34〜:57）: `cd backend && ENVIRONMENT=test python3.12 -m tools.export_openapi ../frontend/api-contract/openapi.json`。差は新しい口5本と型だけのはず。それ以外の差が出たら BLOCKED。
7. commit の文は Write で /tmp/commit-msg-2b.txt に書き、`git commit -F /tmp/commit-msg-2b.txt` で記録する。git は1回に1つの命令。push は `git push -u origin release/viewer-contract-bin2b-sa-products`。push のあと `git log --oneline -3 origin/release/viewer-contract-bin2b-sa-products` で確かめる。

## 4. 止まる条件（BLOCKED か NEEDS_DECISION で止め、理由を書く）

- §0-3 の数が1つでも違う。
- §1 に無いファイルを直す必要が出た（金型の足し・conftest の直し・表の直しを含む）。
- 新しい金型（frontend/src/components/）か、新しい色・寸法の値か、新しい CSS ファイルが要ると分かった。
- 金型の props が D12 の書き方と合わない（例 Badge の variant に success が無い）。
- 試験が赤で、理由がこのカードの外にある。
- Bash の文に psql の語を書かない。秘密の値を出さない。

## 5. 報告の形（1件600字まで。長いときは分ける）

1. 受領確認の2行。
2. §0-3 の P1〜P8 の数（表）。
3. 作った・直したファイルの一覧と行数（git diff --stat の生の出力）。
4. §3 手順4・5・6 のコマンドごとの結果（通った数・落ちた数・skip の数。実 PostgreSQL の試験が手元で skip なら skip と書く）。
5. push の確かめ（git log の3行）。
6. 最後の行に DONE か BLOCKED: か NEEDS_DECISION:。

END OF CARD
