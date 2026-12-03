# 審査: 便2b 商材とプランの登録画面のカード（architect 1回目）

- 審査の種類: 同じ会社の AI どうしの審査（設計の審査役 architect → カードを書いた Opus）。人の審査ではない。
- 審査した物: origin/release/viewer-contract-card-2b `daa474dbf` の docs/handoff/viewer-contract-stage/card-2b.md（全文）と、同じ commit の docs/handoff/viewer-contract-stage/design.md §8 A45 の注記。
- 照らした物: origin/main `f3aa7fff7`（カードの基準。`daa474dbf` の親で、カードと design.md と active-work.d の1ファイル以外は同じ）。
- 行番号の書き方: カードと design.md は `daa474dbf` の行。ほかは `f3aa7fff7` の行。パスはリポジトリの頭から。

## 判定: REVISE

1. 口・値の決まり・金型・試験の形はおおむね実物と合う。§0-3 の8つの数は実物と全部合い、金型の props も D12 の書き方で使える。
2. ただし、書き込みの道のうち「プランの POST の code・name」と「2つの PUT の各欄（null を含む）」が表の CHECK・NOT NULL に当たったときの扱いがカードに書かれておらず、そのまま作ると利用者の入力で 500 になる（R1）。
3. R1 は D5〜D7 と §2 の T2・K3・K5 に数行足すだけで直る。直せば APPROVE できる。

## (1)〜(5) の表

| # | 見る点 | 結果 | 一言 |
|---|---|---|---|
| (1) | 口・値の決まり（D3〜D8）と §3-4d・移行の制約・RLS の一致。全部の書き込みの道で制約に当たる扱い | × | 一致はするが、プランの code・name と PUT の各欄・null の扱いが抜け（R1） |
| (2) | §0-3 の数と §1 のファイルが実物と合うか。触らない物で直す必要がある物 | ○ | P1〜P8 は全部期待どおり。新しく作る9・直す6も数が合う。触らない物で直す必要がある物は見つからなかった |
| (3) | 金型の props が D12 の書き方で使えるか | ○ | Badge・Toggle・Select・Checkbox・Drawer・DataTable・Callout・Modal・PageLayout・TextField・EmptyState・ContentToolbar は全部合う |
| (4) | 試験が受入条件に足りるか・CI で動くか | ○（軽い指摘あり） | R1 の分の試験は R1 に含める。DELETE の道が無いことの試験が無い（L3） |
| (5) | 実装役が迷わず作れるか | ○（軽い指摘あり） | D11 の型の置き場の書き方・D3 の SQL の本数・§2 の「11種」が読み違えやすい（L1・L2・L4） |

## (1) 口・値の決まりと表の制約・RLS

合っている物（事実）:
- 商材の code の CHECK `^[a-z0-9][a-z0-9_-]{0,49}$`（migrations/20261112_150000_create_viewer_contract_public_tables.sql:31）と D4 の Field(pattern) が同じ文字（docs/handoff/viewer-contract-stage/card-2b.md:16）。
- name の CHECK `char_length(btrim(name)) BETWEEN 1 AND 100`（同 sql:32・:50）と D4 の「前後の空白を取って1〜100字」。
- default_payment_days の CHECK 1〜90（同 sql:33）と D4。
- code の UNIQUE（同 sql:30）→ D4 の 409 sa_product.code_taken。プランの UNIQUE (product_id, code)（同 sql:48）→ D6 の 409 sa_plan.code_taken。
- seller_tenant_id の FK（同 sql:25）→ D4 の先の確かめで 422 sa_product.seller_not_found。product_id の FK（同 sql:39）→ D6 の 404 sa_product.not_found。
- billing_type の CHECK（同 sql:51）→ D6 の Literal。billing_interval の CHECK（同 sql:52〜:55）→ D6 の 422 sa_plan.billing_interval_mismatch。unit_price_jpy の CHECK（同 sql:56）→ D6 の「0以上の整数」。
- feature_key の CHECK（同 sql:64）→ D2 の Literal の並び。主キー (plan_id, feature_key)（同 sql:63）→ D6・D7 の 422 sa_plan.feature_keys_duplicate の先の確かめ。
- RLS: 3表とも ENABLE と FORCE、読むのは USING (true)、書くのは `current_setting('app.is_operator', true) = 'true'`（同 sql:187〜:212）。public.tenants も読むのは USING (true)（migrations/20261016_170000_add_tenants_write_rls.sql:6〜:10）なので、GET を印なしで読む D3 は通る。書く処理は set_operator_context を try の中で張り finally で戻す形（backend/app/routers/super_admin_tax_rates.py:86〜:107）を D1 が指している。
- 権限: salesanchor_app に3表の SELECT・INSERT・UPDATE・DELETE と2つの順番の USAGE がある（同 sql:262〜:267）。
- 印が無いときの動き: INSERT は WITH CHECK で RLS の誤り、UPDATE は0行。D5 の「変えた行数が1でなければ RuntimeError」と K7 がこれを確かめる形で、前例（backend/tests/test_viewer_contract_public_tables_pg.py:300〜:321）と同じ。

抜けている物 → R1:
- D6 はプランの code・name の決まりを書いていない（card-2b.md:18）。D4 の pattern と空白の取り方は商材の受け取りの形にだけ書いてある（card-2b.md:16）。プランの CHECK（sql:49・:50）に当たると IntegrityError の 23514 で、D1 の形（23505 だけを 409 にし、他は投げ直す。super_admin_tax_rates.py:98〜:102）では 500 になる。
- D5・D7 は PUT の name・default_payment_days・unit_price_jpy の決まりを書いていない（card-2b.md:17・:19）。design.md:408 の値の決まりは全部の口にかかるが、カードは PUT の形に写していない。
- PUT で欄に null が送られたときの扱いが無い。D5・D7 は「どれも省いてよい」欄で、送られた項目は model_fields_set で見る（card-2b.md:17・:19）。`{"name": null}` や `{"is_active": null}` を送ると、送られた項目として `SET name = NULL` になり、NOT NULL（sql:24・:26〜:27・:44〜:45）の 23502 で 500 になる。feature_keys に null が来たとき「送られた」と見て全部消すのか、形の誤りにするのかも書かれていない。
- §2 の T2 はプランの code・name と PUT の形を試していない（card-2b.md:122）。

## (2) §0-3 の数と §1 のファイル

`f3aa7fff7` で数えた結果（grep -cF）:

| # | 期待 | 実物 |
|---|---|---|
| P1 | 1 | 1（frontend/src/App.tsx:337） |
| P2 | 1 | 1（frontend/src/App.tsx:99） |
| P3 | 1 | 1（backend/app/main.py:616） |
| P4 | 1 | 1（backend/app/realtime/topics.py:169） |
| P5 | 0 と 0 | 0 と 0 |
| P6 | 0 | 0（backend/app/routers/ に sa-products を含むファイルは0） |
| P7 | 1 | 1（migrations/20261112_150000_create_viewer_contract_public_tables.sql:64） |
| P8 | 無い | 無い |

- 「きっかけ」の App.tsx:333〜:341 は実物の Route の塊（:333 の `<Route` から :341 の `/>`）と合う。ComingSoonPage は他に :262・:316 で使うので import を残す決まり（card-2b.md:31）は正しい。
- TaxRatesPage.tsx:120〜:132（権限の守り）・:208〜:212（success-message）、test_viewer_contract_public_tables_pg.py:45〜:72（非 PG）・:89 付近（会社 999。実際の INSERT は :100）、api-contract-check.yml:34〜:57 は実物と合う。
- 会社 999 は backend/tests/rls_bootstrap.py:251〜:256 で tenant_name 'Test Tenant'・is_active TRUE で入る。K1 はこれで成り立つ。
- §1 の「新しく作る9・直す6」は列挙と数が合う。
- 触らない物の確かめ:
  - settings/SettingsHubPage.test.tsx は自分で道を組み（:21〜:25）、:56 の「準備中」の試験は App.tsx に頼らない。カードの説明（card-2b.md:116）どおり。
  - frontend/src/config/routeTitles.ts:19 と settingsNav.ts:14 に sa-products が既にある。直す必要は無い。
  - frontend/scripts/check-page-layout.js は super-admin/ を subtitleKey の点検から外している（:27〜:28）ので、権限が無いときの PageLayout に subtitleKey が無くても赤にならない。
  - backend/app/routers/super_admin_tax_rates.py は scripts/lint_tenant_schema.py --mode strict で OK（同じ形の新しい router も public.〜 で書けば通る見込み。新しいファイルは未確認）。
  - .gitignore:128 で frontend/src/api/generated/ は commit しないので、§1 に schema.d.ts が無いのは正しい。

## (3) 金型の props

| 金型 | D12 の書き方 | 実物 | 結果 |
|---|---|---|---|
| Badge | variant "success"・"neutral" | frontend/src/components/Badge.tsx:16 に両方ある | ○ |
| Toggle | checked・onCheckedChange・id、外の label | Toggle.tsx:12〜:16。前例 frontend/src/pages/admin/InvoiceRegistrationField.tsx:34〜:35 | ○ |
| Select | label・options（value・label・disabled） | Select.tsx:20〜:24（value は string。会社の id は String() で渡す）・:79 label | ○ |
| Checkbox | label は t() 済みの文字 | Checkbox.tsx:19。checked・onChange は input の属性で渡せる（:25〜:26） | ○ |
| Drawer | title・open・onClose | Drawer.tsx:28〜:31 | ○ |
| DataTable | onRowClick・rowTestId・emptyState | DataTable.tsx:94・:101・:117 | ○ |
| Callout | variant "warning"・title | Callout.tsx:13・:19。warning は role="alert"（:28） | ○ |
| Modal | open・onClose・title・footer | Modal.tsx:25〜:33 | ○ |
| PageLayout | navKey・subtitleKey | PageLayout.tsx:5 ほか。前例 TaxRatesPage.tsx:162 | ○ |
| TextField | label・type number・min・step・disabled | TextField.tsx:23〜:32（input の属性を通す） | ○ |
| EmptyState | size "compact" | EmptyState.tsx:16 | ○ |
| ContentToolbar | right | ContentToolbar.tsx:8 | ○ |

## (4) 試験

- A45 の点と試験の対応: 403（T1・画面）、足す（K1・K4）、直す（K3・K5）、immutable（K3・K5・画面）、409（K2・K4・画面）、消すボタンが無い（画面）、Literal と CHECK の並び（T3）、使わないの行も出る（K6）、印が無いと止まる（K7）。便3へ回す2つは design.md:743 の注記と card-2b.md:62〜:65 で揃っている。
- CI で動くか: 実 PostgreSQL の試験は needs_ci_pg（test_viewer_contract_public_tables_pg.py:27〜:30）で CI だけ動く。helper の `_api`・`_api_or_error`・`_setup`・`_app_conn_and_url`・pg は test_viewer_contract_public_tables_pg.py から import できる（`_api` は同ファイル:22 で test_super_admin_viewers.py から取り込んだ物。`_no_flag` は試験の中の関数で import できないので「前例」として写す。カードの書き方どおり）。画面の試験は .github/workflows/e2e.yml:89 付近の vitest で動く。openapi.json は api-contract-check.yml:53〜:57 で照合される。
- 足りない物: R1 の分（プランの code・name、PUT の null・値の範囲）と L3（DELETE の道が無いこと）。

## (5) 実装役が迷わず作れるか

R1 を直せば作れる。読み違えやすい所は L1・L2・L4。

## R（直さないと作れない・壊れる）

### R1 書き込みの道で表の制約に当たる扱いを全部の欄に書く

- ファイル: docs/handoff/viewer-contract-stage/card-2b.md
- 場所と直し方:
  1. D6（:18）の「受け取りは code・name・…」の後に「code と name の決まりは D4 と同じ（code は同じ pattern、name は前後の空白を取って1〜100字・空白だけは 422）」を足す。
  2. D5（:17）に「name・default_payment_days は D4 と同じ決まり。is_active は bool」を、D7（:19）に「name は D4 と同じ決まり、unit_price_jpy は D6 と同じ決まり。is_active は bool」を足す。
  3. D5 と D7 に null の扱いを足す。例:「直せる欄に null が送られたら、何も書かずに 422（形の誤り。Pydantic の検証で止める。型は `str | None = None` にせず、欄が送られて値が None なら field_validator か model_validator で弾く）。feature_keys の null も同じく 422。直せない欄は null でも送られたものとして 422 *.immutable」。どちらの書き方にするかは Opus が決めてよいが、DB の NOT NULL まで届かせないことを書く。
  4. §2 の T2（:122）に足す: プランの code "A-1"・name "   "、商材の PUT の name ""・default_payment_days 0・name null・is_active null、プランの PUT の unit_price_jpy -1・name null・feature_keys null。どれも 422。
  5. §2 の K3・K5（:128・:130）に「null を送ったときに行が変わらない（updated_at も同じ）」を1つずつ足す（DB まで届かないことの確かめ）。
- 理由: 今の書き方のまま作ると、プランの code・name と PUT の null が CHECK（sql:49・:50）・NOT NULL（sql:24 ほか）に当たり、D1 の形では 23505 以外が投げ直されて 500 になる。§2 の試験はこれを見つけない。

## L（軽い指摘。直さなくても作れる）

- L1 D11（card-2b.md:28）の「型（SaProduct・SaPlan・Seller・SaProductList）・`FEATURE_KEYS` は置かない（D2）」は、型も置かないと読める。型を saProductsForm.ts に置くのか、どこに置くのかを1文で書く。なお ADR-1010（Accepted。docs/adr/ADR-1010 の Decision 1）は手書きの型を新しく作らないとしており、生成された型 frontend/src/api/generated/schema.d.ts を読む前例がある（frontend/src/features/tcg-sold-out/soldOutApi.ts:3・frontend/src/pages/inventory/OwnInventoryPage.tsx:11）。前例 TaxRatesPage.tsx:25〜:35 は手書き。生成の型を使うなら、§3 の手順で openapi.json の書き出し（手順6）と `npm run generate:api-types` を tsc（手順4）の前に流す順に直す。
- L2 D3（card-2b.md:15）の「表を読む SQL は3本まで（商材と会社・プラン・機能）」に sellers を読む1本が入っていない。sellers を入れて4本までか、商材の JOIN と別に数えるかを書く。
- L3 A45 の「DELETE の道が無い」の API 側の試験が無い。T に「app.routes に /api/v1/super-admin/sa-products・sa-plans の DELETE が無い」を1つ足すとよい。
- L4 §2 の画面の試験（card-2b.md:137）の「detail のキー11種」は、detail のキーは9種（D13 の8つ＋feature_keys_duplicate）で、残り2つは「422 でキーでない」と「それ以外」。「9種のキーと2つの場合、合わせて11の文」と書く。
- L5 sellers の is_active: ORM の定義は NULL を許す（backend/app/models.py:16。nullable の指定なし）。本番の列が NOT NULL かは未確認。返す型を bool にするなら SQL で COALESCE(is_active, true) にするか、型を bool | None にするかを書くと、GET が 500 になる恐れを消せる。
- L6 unit_price_jpy の上限が無い。列は BIGINT（sql:44）で、それを超える整数は DB で 500 になり、画面の Number() は 2^53 を超えると桁が狂う。`le=` で上限（例 99,999,999,999）を足すかを決める。
- L7 Modal を Drawer の上で開いたとき、Esc で両方が閉じる（Drawer.tsx:103〜:107 と Modal.tsx:73〜:77 はどちらも document に付き、stopPropagation では他方を止められない）。前例の画面も同じなので今回は直さなくてよいが、Drawer の onEscape で「Modal が開いている間は何もしない」を書くと親切。
- L8 D7（card-2b.md:19）で feature_keys だけが送られたとき、プランの行の UPDATE をするか（updated_at を進めるか）が読み取りにくい。D5 も送られた項目が0のとき（`{}`）の動きが無い。「送られた項目が0でも updated_at = now() だけの UPDATE をし、変えた行数が1でなければ RuntimeError」と書けば迷わない。
- L9 §3 手順4 の vitest は `npx vitest run …` で frontend/vite.config.ts の storybook の組も読む（:56〜:80）。軽い設定 `--config vitest.unit.config.ts --project unit` を付けるとよい（frontend/package.json:46）。また CI の check:all（frontend/package.json:48）に入る check:error-text-next-action・check:loading-clear・check:i18n-missing-keys を手順に足すと、push の後で赤になるのを防げる（新しい画面で `set…Loading(true)` と書くと check-loading-clear.js:29 で赤になる。TaxRatesPage は setFetching で避けている）。
- L10 D4 の seller_tenant_id の先の確かめと INSERT の間に会社が消えると FK の 23503 で 500 になる。DELETE の道は super_admin_tenants.py にあるが、sa_products の FK は ON DELETE RESTRICT（sql:25）なので起きるのは確かめと INSERT の間だけ。直さなくてよい。

END OF REVIEW
