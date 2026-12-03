# 審査: 便2b 商材とプランの登録画面のカード（architect 2回目）

- 審査の種類: 同じ会社の AI どうしの審査（設計の審査役 architect → カードを書いた Opus）。人の審査ではない。
- 審査した物: origin/release/viewer-contract-card-2b `d38b9749b` の docs/handoff/viewer-contract-stage/card-2b.md（全文）。1回目の結果は origin/release/viewer-contract-card-2b-review1 の docs/handoff/viewer-contract-stage/review-2b-architect-1.md。
- 照らした物: origin/main `f3aa7fff7`（カードの基準）と、同じ commit の design.md（`d38b9749b` の版）§3-4d・§3-4・§8 A45。
- 行番号の書き方: card-2b.md と design.md は `d38b9749b` の行。ほかは `f3aa7fff7` の行。パスはリポジトリの頭から。
- 型の動きの確かめ: backend/requirements.txt:1・:8 と同じ fastapi 0.136.3・pydantic 2.10.6 を使い捨ての venv（作業場所の外）に入れ、D3b の型を写した小さな FastAPI の口に TestClient で送って確かめた（製品のコードは動かしていない。結果は (2) に書く）。

## 判定: APPROVE

1. 1回目の R1（PUT・POST の値の決まり、null の 422、T2・K3・K5 の追記）は D3b・D4〜D7・§2 で全部直っている。
2. D3b の型の書き方は pydantic 2.10.6 で書いたとおりに動き（空白だけの name・null・1.5・上限超えが 422、`{"code": null}` は検証を通って処理で immutable にできる）、response_model を足しても既存の口と CI「API contract is up to date」は壊れない。
3. 1回目で○だった所は崩れていない。残りは軽い指摘（L1〜L5）だけで、実装役はこのままで作れる。

## (1)〜(4) の表

| # | 見る点 | 結果 | 一言 |
|---|---|---|---|
| (1) | 1回目の R1 が D3b・D4〜D7・§2 で直ったか | ○ | 5つの直し方すべてに対応する文がある（下の表） |
| (2) | 反映した L1〜L6・L8・L9 が正しく、新しい矛盾が無いか | ○（軽い指摘あり） | 型は実際に動く。生成型の手順の順番も CI と同じ。response_model は前例どおり。上限の値が design.md に無い（L1）・StrictInt の書き方（L2）・手順の番号（L3） |
| (3) | 1回目で○だった所が崩れていないか | ○ | §0-3・§1 の数、金型の props、試験の置き場は変わっておらず実物と合う |
| (4) | 実装役が迷わず作れるか | ○（軽い指摘あり） | §2 の T の並び（L4）と、bool に true 以外の値（L5）だけ |

## (1) 1回目の R1 の直り

| R1 の直し方 | カードの場所 | 結果 |
|---|---|---|
| 1. プランの code・name の決まり | card-2b.md:24（D6 の code（ProductCode）・name（NameStr））と :17（ProductCode はプランの code も同じ） | ○ |
| 2. PUT の各欄の決まり | :23（D5 の NameStr・PaymentDays・bool）・:25（D7 の NameStr・PriceJpy・bool・list[FeatureKey]） | ○ |
| 3. null の扱い（DB の NOT NULL まで届かせない） | :19（直せる欄は `X \| None = None` と model_validator(mode="after") で 422。feature_keys の null も同じ）・:20（直せない欄は `Any = None` で null でも immutable） | ○ |
| 4. T2 の追記 | :128（プランの code "A-1"・name "   "、商材の PUT の name ""・null・default_payment_days 0・is_active null、プランの PUT の unit_price_jpy -1・name null・feature_keys null・is_active null） | ○ |
| 5. K3・K5 の追記 | :135（code・seller_tenant_id が null でも immutable、name null で行も updated_at も同じ、`{}` で updated_at だけ進む）・:137（name null か feature_keys null で行も機能の行も updated_at も同じ） | ○ |

design.md の値の決まり（design.md:408）・口の表（design.md:402〜:406）とも食い違いは無い（上限の値だけ L1）。

## (2) 反映した L の確かめ

### D3b の型（L6 を含む）

venv で確かめた結果（事実）:

| 送った物 | 結果 |
|---|---|
| 商材 POST の name "   " | 422 string_too_short（StringConstraints の strip が先に効く） |
| 商材 POST の name " ok " | 201（前後の空白を取った値になる） |
| 商材 POST の code "A-1"・name 101字 | 422 |
| 商材 PUT `{"name": null}`・`{"is_active": null}` | 422（model_validator の ValueError。detail は配列。loc は ["body"]） |
| 商材 PUT `{"code": null}` | 検証は通る（200）。model_fields_set に code が入るので、D5 の処理の最初で 422 sa_product.immutable にできる |
| 商材 PUT `{}`・`{"name": ""}`・`{"default_payment_days": 0}` | 検証は通る・422・422 |
| プラン POST の unit_price_jpy 1.5・1000000000000・-1、feature_keys ["x"] | どれも 422 |

- 生成される OpenAPI の欄: `NameStr | None` は `anyOf [string(minLength 1, maxLength 100), null]`、`Any = None` は型の無い欄（`{"title": "Code"}`）になる。openapi-typescript では `unknown` の任意の欄になり、D11 の「直す形に直せない項目を入れない」と矛盾しない。
- model_validator の誤りは detail が配列なので、画面は D13 の「入力の形（422 で detail がキーでないとき）」の文に落ちる（card-2b.md:50・:144）。矛盾は無い。

### 生成された型を使う手順の順番（L1）

- 生成の道: frontend/package.json:10 の `generate:api-types` は frontend/api-contract/openapi.json から src/api/generated/schema.d.ts を作る。生成物は .gitignore:128 で commit しない。
- CI: .github/workflows/frontend-check.yml:30 で型を作ってから :58 で `npx tsc --noEmit`。e2e.yml:114 も型を作る。frontend/package.json:54 の prebuild も型を作る。よって commit する openapi.json（§1 の直す6の1つ、card-2b.md:120）に新しい口が入っていれば CI の tsc は通る。
- カードの手順: §3 手順4の2つ目（card-2b.md:160）で「先に手順6を流して openapi.json を作り直し、generate:api-types」とあり、その後に vitest・tsc（:161・:162）。順番は CI と同じで正しい（番号の書き方は L3）。
- 前例: frontend/src/features/tcg-sold-out/soldOutApi.ts:3・:8〜:9 が `import type { components }` で `components["schemas"][…]` を使っている。D11（card-2b.md:34）の書き方と同じ。`import type` は vitest では消えるので、画面の試験は生成物が無くても動く。
- 名前の重なり: frontend/api-contract/openapi.json に SaPlanOut・SaProductOut・SellerOut・SaProductListOut の名前は今0件。FastAPI が名前を変えて付け直すことは無い。

### response_model を足すことの影響

- 前例: backend/app/routers/super_admin_tax_rates.py:63・:76 が既に response_model を付けている。新しい口に付けるのは同じ形。
- 既存の口: 新しい router のファイルの中だけに付けるので、既存の口の OpenAPI は変わらない。
- CI「API contract is up to date」: .github/workflows/api-contract-check.yml:38 で書き出し、:51 で型を作り、:53〜:58 で `git diff --exit-code -- frontend/api-contract/`。手順6（card-2b.md:167）の書き出しは :38 と同じコマンド（python3.12 と ENVIRONMENT=test）で、その結果を commit するので通る。手順6の「差は新しい口5本と型だけ」で他の差を BLOCKED にするのも正しい。
- 配線の点検: .github/workflows/dangling-route-gate.yml:35 の scripts/check-dangling-routes.js は「消えた口」だけを見る（同ファイル:5〜:11）ので、口を足すだけの今回は関係しない。ADR-1010 の Decision 4 の画面→API の台帳は CI に無い（.github/workflows に API の台帳の点検は見当たらない）ので、今回足す物は無い。

### 他の L

- L2（SQL の本数）: card-2b.md:15 で「4本まで（商材と発行元の名前の JOIN・プラン・機能・sellers）」。○。
- L3（DELETE の道が無い）: card-2b.md:129 の T4。○。
- L4（11の文）: card-2b.md:50・:144 で「9種のキーと2つの場合、合わせて11」。○。
- L5（sellers の is_active）: card-2b.md:15 で `bool | None`、値を作り替えない。backend/app/models.py:16 の列は nullable の指定なし（NULL を許す）と合う。画面は「false の会社は disabled」（card-2b.md:44）なので null は選べる側に倒れる。矛盾は無い。
- L8（`{}` と feature_keys だけの PUT）: card-2b.md:21・:25。○。
- L9（vitest の軽い設定と check の追加）: card-2b.md:161 の `--config vitest.unit.config.ts --project unit` は frontend/package.json:46 と同じ。frontend/vitest.unit.config.ts はある。:165 の5つの check は frontend/package.json:48 の check:all に全部ある。○。

## (3) 1回目で○だった所

- §0-3 の P1〜P8・§1 の「新しく作る9・直す6」・触らない物（card-2b.md:89〜:122）は1回目から変わっていない。基準の origin/main は `f3aa7fff7` のままで、1回目の数がそのまま使える。
- 金型の props（D12、card-2b.md:38〜:49）は1回目と同じ文で、変わったのは D11 の型の置き場だけ。崩れは無い。
- 非 PG の 422 の試験は前例 backend/tests/test_viewer_contract_public_tables_pg.py:53〜:72（get_db を `_no_db` に差し替える）の形で、T2 の PUT にもそのまま使える（検証で止まれば処理に入らない）。

## (4) 実装役が迷わず作れるか

作れる。迷いそうな所は L3〜L5 だけで、どれも作る物は変わらない。

## R（直さないと作れない・壊れる）

無し。

## L（軽い指摘。直さなくても作れる）

- L1 unit_price_jpy の上限 999,999,999,999（card-2b.md:17）は design.md の値の決まり（design.md:408「0以上の整数」）に無い。カードの決めごととして通るが、便3（請求書の作成画面）が同じ値を読むので、design.md:408 に「上限 999,999,999,999（BIGINT と画面の数の桁の範囲。便2b）」を1文足すと、後の便が別の上限を書くのを防げる。
- L2 card-2b.md:17 の `PriceJpy = Annotated[int, Field(…)]`（StrictInt にして 1.5 を 422 にする）は、どちらの型で書くか読み取りにくい。確かめた結果: 普通の int でも 1.5 は 422 になる。StrictInt にすると 1.0 と true も 422 になる。StrictInt にするなら `Annotated[StrictInt, Field(ge=0, le=999_999_999_999)]` と書く。
- L3 §3 の手順6（card-2b.md:167）は「手順4の前に流す」とあり、手順4の中（:160）からも呼ばれる。番号の順に流すと2回流れる（同じ結果なので害は無い）。手順6の中身を手順3と4の間（新しい手順3b）に移すと読みやすい。
- L4 §2 の T が T1・T2・T4・T3 の並び（card-2b.md:127〜:130）。番号を並びに合わせる（T3 と T4 を入れ替える）と報告の照合で迷わない。
- L5 is_active（bool）と seller_tenant_id（int）・default_payment_days（int）は pydantic の lax の型なので、int の欄に JSON の true を送ると 1 になる（確かめた結果: lax の int に JSON の true を送ると 1 で通る）。画面からは起きないので直さなくてよい。厳しくするなら StrictBool・StrictInt にする。

END OF REVIEW
