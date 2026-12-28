---
mode: handoff
---

# カード 便1-API — 候補・仕入元の控え・引き継ぎ・表示の設定（サーバー側）

- 枝: `release/invoice-order-link-bin1-api`（main から新しく作る）
- 設計（先に全部読む）: `docs/handoff/invoice-order-link/design.md` の §3、§4（D7・D8・D20〜D23・D26・D32・D33・D35〜D40・D43・D44・D49・D53・D59）、§6 の K3・K4・K11・K15・K16、§8
- 目的: 見積と請求書の商品の候補を在庫表と同じ行にし、商品1行に複数の仕入元を控えて、見積から請求書へ全部引き継ぐ。
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 始める条件: 便1-DB（`card-bin1-db.md`）が本番に入り、全社に列と表があることを Opus が数え終えていること。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる。
- この便の範囲: サーバー側だけ。画面は `card-bin1-ui.md`。注文・取り置き・仕入れ中は便2。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける。どれもこのカードに入れた。

「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。行番号は main `6a11e6181` のもの。ずれは関数名で探し、記録して続ける。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル | すること |
|---|---|
| `backend/app/services/item_sources.py`（新規） | 仕入元の控えの確認・保存・写し・読み出し・知らせ |
| `backend/app/routers/inventory_offers.py` | 読む部分の切り出し、候補の受け口2つ、番号が空の行の除外、`bundle_size` |
| `backend/app/services/inventory_sources.py` | 自社の行の単位 |
| `backend/app/schemas/inventory_offers.py` | 候補の型、`InventoryRow.bundle_size` |
| `backend/app/schemas/invoice.py`・`backend/app/schemas/quote.py` | `internal_note`・`bundle_size`・`sources` |
| `backend/app/routers/invoices.py`・`backend/app/routers/quotes.py` | 保存・変換・発行・読み出し・選び直し |
| `backend/app/routers/archives.py` | 保管と復元の対象 |
| `backend/app/routers/own_inventory.py` | 参照中の行を消せない時の理由 |
| `backend/app/routers/order_purchase_details.py` | 仕入元ごとの履歴の名前 |
| `backend/app/routers/inventory_settings.py`・`backend/app/schemas/inventory_settings.py` | 表示の設定2つ |
| `frontend/src/lib/apiErrorReason.ts`・`frontend/src/lib/apiErrorReason.test.ts`・`frontend/src/locales` の `ja.json`・`en.json` | 理由コードの文だけ |
| `backend/tests/test_api_error_reason_sync.py` | 理由コードの追加 |
| `backend/tests/test_item_candidates_pg.py`・`backend/tests/test_item_sources_pg.py`（新規） | §3 の試験 |
| `backend/tests/test_inventory_distribution_rows.py`・`backend/tests/test_inventory_distribution_rows_pg.py` | 在庫表の1文が変わる分だけ（§3） |
| `frontend/api-contract/openapi.json` と、`npm run generate:api-types` が作り直す型 | 道具で作り直す。手で書かない |

`ja.json`・`en.json` の置き場所は `git ls-files` で確かめる。

## 2. 変更

### 2-1. 在庫表と候補を同じ部品から読む（D7・D43・D59）

- `list_inventory_view` の中身を、同じファイルの `read_inventory_view(...)` へ移す。在庫表の受け口と候補の受け口の両方がこれを呼ぶ。私用の関数は別のファイルへ動かさない（今ある試験が直接読んでいる）。
- `read_inventory_view` は、投影の前の生の行も返せる形にする。候補は生の `price_num` を使うため。
- 条件に `d.product_id IS NOT NULL` を、`read_inventory_view` の中で1か所だけ足す。件数・ページ・一覧の全部に効かせる。`_build_view_filters` は変えない（引数なしで空を返す試験がある）。
- `InventoryRow` に `bundle_size: int | None` を足す。値は、ページに出る行の番号だけを使い、`public.analysis_results`（`id = ANY`）と自社の `own_inventory` から引く。配信の部品 `tcg_distribution_svc.py` は変えない。
- `own_inventory_rows_select()` の `''::text AS unit_canonical` を `COALESCE(oi.unit, '')::text AS unit_canonical` に替える。main で既に単位が入っていれば、そのまま使って記録する。

### 2-2. 候補の受け口 `GET /inventory/item-candidates`

- 権限は `require_permission("invoices.create", "quotes.create")`（どちらか1つ）。
- 引数は `GET /inventory` と同じ。main の `list_inventory_view` にある絞り込みを全部受ける。`merge_same_post` だけは受けず、常に false で読む。
- 引数 `product_id`（空可）を足す。渡された時は、その商品の行だけを返す。画面が「仕入元を追加」の候補を引くのに使う。
- 返す全体: `items`・`total`・`page`・`per_page`・`suppliers`・`categories`・`conditions`・`units`・`show_supplier_names`。
- 返す行:

| 項目 | 値 |
|---|---|
| `row_id` | 在庫表の行の番号（仕入元の行は解析結果の番号、自社は `own-` ＋番号） |
| `source_kind`・`supplier_id`・`own_inventory_id`・`source_name` | 出どころと名前。自社の `source_name` は、在庫表の提供者と同じく画面が決めるので null |
| `quantity` | 空のままにする |
| `unit_price` | 払いの初めの値。`round_half_up` で四捨五入し、空は null。0に替えない（D36） |
| `product_id`・`product_name`・`name_en`・`category`・`mark`・`work_code`・`condition`・`unit`・`bundle_size`・`offered_at` | 在庫表と同じ値 |
| `box_weight_kg`・`case_weight_kg` | `_load_draft_product_extras` の値 |

- 請求書の側の表示を切った会社では、`source_name`・`supplier_id`・`own_inventory_id` を null、`suppliers` を空にする（D39）。絞り込みの `supplier_ids` は効かせたままにする。
- 無効の仕入元の行は出さない（D49）。在庫表が既に除いていれば、試験だけ足す。
- 今の `GET /invoices/draft-inventory` は残す。画面の便が反映された後に片付ける。

### 2-3. 請求単価の初めの値 `GET /inventory/item-candidates/default-price`（D35）

- 権限は 2-2 と同じ。引数は 2-2 の絞り込みと、`row_id`（必須）・`product_id`（必須）。返す値は `{"unit_price": int | null}`（円）。
- `row_id` が自社の行なら null を返す。
- 仕入元の行なら、同じ条件で今見えている行のうち、商品・状態・単位・まとめの数が選んだ行と同じ組を `aggregate_inventory_offers` で集計した値段を返す。規則は `load_aggregation_rules` で読む。単位が空どうしは同じ組とみなす。
- 値段が空の行と自社の行は集計に入れない。ページで切らず、組の全部の行を使う。
- 集計が値段を出さない状態では、選んだ行の値段を返す。それも空なら null。
- `row_id` の行が条件の中に無ければ 404 `item_source_row_gone`。
- 「同じ条件で見えている行の中で集計する」は、設計担当がこのカードで決めた。

### 2-4. 仕入元の控えの部品 `item_sources.py`

この部品は自分では commit しない。呼ぶ側が commit と会社の付け直し（ADR-072）をする。

送る形 `ItemSourceInput`（余計な項目は断る）。次の3つのうち、ちょうど1つと `quantity`（1以上）:

| 形 | 使う時 | サーバーが入れる値 |
|---|---|---|
| `source_id` | 既に控えてある行をそのまま残す | 今の控えの値。引き直さない |
| `row_id` | 在庫表の行を選ぶ | 名前・払い・単位・まとめの数・投稿の時刻を在庫から引く |
| `manual`（`supplier_id` か `source_name`、`unit_cost` は空可） | 在庫表に無い仕入元 | `supplier_id` があれば名前は `public.suppliers` から引く。払いは送られた値 |

確認（D33・D37・D53）。1つでも外れたら全部断り、何も保存しない:

- `row_id` の仕入元の行: その会社の在庫表の部品から読める行で、商品と状態が商品行と同じ。
- `row_id` の自社の行: 同じ会社・商品・状態で `status = 'active'`。
- `manual` の `supplier_id`: `public.suppliers` で `is_active = TRUE`。
- `source_id`: 同じ商品行の控え。数が今の控え以下なら、投稿が消えていても仕入元が無効でも通す。数を増やす時は、元の行で数を確かめ直す。
- 数は、その行の今の数まで。行の数が空なら上限なし。
- 同じ `row_id`・同じ `supplier_id` の手入力・同じ名前の手入力は、1つの商品行に2度入れられない。
- まとめの数は商品行と同じ。単位も同じ。どちらかの単位が空なら単位は比べない。

商品行の `bundle_size` と単位（D53）:

- `row_id` の仕入元があれば、最初に選んだ行の値を商品行に入れる。手入力だけなら、送られた値を使う。
- 商品行を作った後は変えない。仕入元を全部外しても残る。

読み出し: 見積と請求書の詳細で、商品行ごとに `sources` を `sort_order, id` の順で返す。項目は `id`・`source_kind`・`supplier_id`・`own_inventory_id`・`source_name`・`quantity`・`unit_cost`・`unit`・`bundle_size`・`feed_posted_at`・`changes`。表示を切った会社では `supplier_id`・`own_inventory_id`・`source_name` を null にする。

知らせ `changes`（D22・D38）は、請求書が下書きの時だけ計算する。それ以外は空:

| 符号 | 意味 | 一緒に返す値 |
|---|---|---|
| `gone` | 元の行が今は無い。自社の行なら販売中でない | なし |
| `price` | 払いが今の値段（四捨五入の後）と違う | 今の値段 |
| `quantity` | 選んだ数が今の数より多い | 今の数 |
| `unit`・`bundle_size`・`product`・`condition` | 今の行の値が控えと違う | 今の値（`product` は値なし） |

手入力の控えには知らせを付けない。

### 2-5. 見積と請求書

- `QuoteItemInput`・`InvoiceItemInput` に `bundle_size`（空か2以上）と `sources`（初めは空の一覧、最大20）を足す。`QuoteCreate`・`QuoteUpdate`・`InvoiceCreate`・請求書の PATCH と、両方の応答に `internal_note`（最大2000文字）を足す。
- 応答の商品行に `bundle_size` と `sources` を足す。一覧の受け口には、備考も仕入元も足さない。
- 仕入元を1つ以上選んだ商品行の単価が0なら断る（K3）。仕入元の無い行の単価の決まりは変えない。
- 見積・請求書を作る: 商品行の INSERT に `RETURNING id` を付け、同じ取引の中で控えを入れる。
- 見積から請求書へ変換: 商品行を1つずつ入れて新しい番号を受け取り、その行の控えを全項目写す。`internal_note` と `bundle_size` も写す。払いと数は引き直さない（D20）。
- 変換の前に、同じ `quote_id` で `status <> 'voided'` の請求書があれば断る（D44）。見積の行の鍵を取った後に数える。
- 発行: 請求書の行の鍵を取った後、商品行ごとに仕入元の数の合計が請求の数を超えたら断る（D32）。未選択と不足は通す。D33 の確認も行い、払いは引き直さない。変えていない控えは、投稿が消えていても通す。
- 請求書番号: INSERT の時は `invoice_number` を空で入れ、返った id から `IN-{id:04d}-01` を作って UPDATE する。`MAX(id) + 1` の2か所を消す。`erp_key` など、番号から作る値も同じ UPDATE で入れる。
- お客様向けの用紙と、その下見には、控え・社内用の備考を渡さない（K4）。

### 2-6. 下書きの選び直し `PUT /invoices/{invoice_id}/items/{item_id}/sources`（D22）

- 権限は `invoices.create`。営業の役割は `invoices.update` を持たないため。
- 請求書の行の鍵を取り、`draft` の時だけ通す。ほかは今ある理由コード `invoice_not_draft` で断る。
- 送る形は `{"sources": [ItemSourceInput]}`。その商品行の控えを全部入れ替える。残す行は `source_id` で送る。
- 商品行の数・単価・単位・まとめの数は変えない。請求の計算もしない。
- 監査の記録を残す。商品行がその請求書の物でなければ 404。

### 2-7. 保管と復元（D26）

- `ARCHIVABLE_TABLES` から `orders` と `invoices` を外す。
- 仕入元の控えを1つでも持つ見積の保管は断る。
- 復元は、元の表が `orders` か `invoices` なら断る。過去の控えには仕入元の印が無い。見積の復元は、控えを持つ見積を保管できなくなるので、そのまま通す。

### 2-8. 表示の設定と、ほかの受け口

- `GET /inventory/item-source-settings`: 権限は `products.view`・`invoices.create`・`quotes.create` のどれか。`PUT` は `inventory.settings.manage`。値は `invoice_show_supplier_names` と `orders_show_supplier_names`。書き方は、同じファイルの共用の設定にならう。
- `orders_show_supplier_names` を切った会社では、`GET /purchase/by-supplier` の `supplier_name` と `supplier_url` を null にする。名前での検索と名前での並べ替えは 403 `supplier_names_hidden` で断る（D40）。
- 注文1件の仕入れの詳細の名前は便2で扱う。便2で手入力の欄ごと置き換えるため。
- 自社在庫の削除で、控えが参照している行は 409 `own_inventory_in_use` で断る。外部キーの失敗を受けて返す。

### 2-9. 理由コード

`HTTPException(detail="理由コード")` で返す。4か所（`apiErrorReason.ts`・`apiErrorReason.test.ts`・`ja.json` と `en.json` の `apiError`・`test_api_error_reason_sync.py`）を一緒に直す。en.json には同じ意味の英語を書く。

| 符号 | 応答 | 日本語の文 |
|---|---|---|
| `item_source_row_gone` | 404（保存と発行では 409） | 選んだ在庫が今はありません。候補から選び直してください。 |
| `item_source_not_allowed` | 409 | 選んだ仕入元が商品か状態と合いません。候補から選び直してください。 |
| `item_source_unit_mismatch` | 409 | 単位が違うため、別の商品行にしてください。 |
| `item_source_quantity_over` | 409 | 仕入元の数が在庫の数を超えています。数を減らしてください。 |
| `item_source_total_over` | 409 | 仕入元の数の合計が請求の数を超えています。数を直してください。 |
| `item_source_duplicate` | 409 | 同じ仕入元が2回選ばれています。1つにまとめてください。 |
| `item_price_required` | 409 | 単価が入っていない商品があります。単価を入れてください。 |
| `quote_already_invoiced` | 409 | この見積の請求書はもうあります。作り直す時は、先に請求書を取り消してください。 |
| `archive_not_supported` | 409 | この記録は保管と復元の対象外です。 |
| `own_inventory_in_use` | 409 | 見積か請求書の記録があるため消せません。無効にしてください。 |
| `supplier_names_hidden` | 403 | 仕入元名を表示しない設定のため、名前では探せません。 |

## 3. 試験（今ある試験は消さない・弱めない）

使い捨ての PostgreSQL で流す。表は移行を流して作り、表の定義の写しを試験に持たない。

`test_item_candidates_pg.py`:

- (a) K3: 同じ条件で在庫表と候補を呼び、行の番号・順・値段・数・状態・単位・まとめの数を1行ずつ比べる。絞り込みなし、仕入元、状態、値段の上下、数の上下、自社だけ、の6通り。
- (b) 商品の番号が空の行は、在庫表と候補の両方に出ず、件数にも入らない。
- (c) 値段が空の仕入元の行は、候補の `unit_price` が null。
- (d) 請求単価の初めの値: 自社の行は null。仕入元の行は集計の値。自社の行を足しても値が変わらない。単位かまとめの数が違う行を足しても変わらない。集計しない状態は選んだ行の値段。
- (e) K11: 表示を切った会社の応答の全文に、仕入元名と仕入元の番号が無い。もう一方の設定だけを切った時は、候補の名前が出る。
- (f) K14: 権限の無い人は 403。別の会社の自社在庫が1行も出ない。

`test_item_sources_pg.py`:

- (g) 2つの仕入元に分けた見積と請求書を保存し、控えの全項目が在庫の値と同じ。
- (h) 断る形を1つずつ送り、全部断られ、行が1つも増えない: 別の会社の自社在庫、別の商品の自社在庫、別の状態の自社在庫、別の商品の在庫表の行、無効の仕入元、在庫を超える数、同じ仕入元2回、違う単位、違うまとめの数、単価0。
- (i) K15: 見積→承認→変換で、見積と請求書の全項目を1つずつ比べる（投稿の行の番号・時刻・単位・まとめの数・備考も）。途中で元の投稿の値段を変えても、控えは変わらず `changes` に `price` が出る。
- (j) 投稿が消えた下書きは、変えずに発行できる。`changes` は `gone`。
- (k) 発行: 合計が超えたら断る。不足と未選択は通る。発行の後の選び直しは断る。営業の役割で選び直せる。
- (l) 同じ見積の2回目の変換は断る。取り消した後は変換できる。
- (m) 請求書番号が、その請求書の id と一致する。2つの接続から同時に作っても重ならない。
- (n) K4: 分割した請求書の PDF、見積書の PDF、下見の応答に、仕入元名と社内用の備考の文字が無い。文字を取り出せることを、お客様に見せる備考で先に確かめる。
- (o) K16: 仕入元の行と自社の行から作った商品行から、商品マスタの4つの分類を読める。商品の無い手入力の行は「分類なし」になる。
- (p) 保管と復元: 注文・請求書・控えを持つ見積は断る。控えの無い見積は今までどおり。過去の請求書の控えからの復元も断る。
- (q) 参照されている自社在庫の削除は 409、参照の無い行は今までどおり消える。
- (r) `orders_show_supplier_names` を切ると、仕入元ごとの履歴の応答に名前が無く、名前での検索は 403。

(a)(h)(n) は、確認を一時的に外すと落ちることを1回ずつ確かめ、戻して記録する。

今ある試験で直してよい所: 在庫表の1文の長さと SHA の控え、`inspect.getsource(list_inventory_view)` を見ている所の対象の関数名、行の項目の一覧。確かめている中身は変えない。

## 4. 停止条件と禁止

- 始める前に、main の `backend/app/services/tenant.py` に `invoice_item_sources` があることを見る。無ければ `BLOCKED: 便1-DB が main に無い` で終える。
- このカードに無い変更が要る・行の中身がカードと合わない時は、直さずに `NEEDS_DECISION:` で終える。行番号のずれは記録して続ける。
- 移行のファイルを足さない・直さない。注文・取り置き・入金の動きを変えない。
- 画面の部品（`frontend/src/pages`・`frontend/src/components`）を触らない。
- 仕入元名・払い・社内用の備考を、記録（ログ）と監査の本文に書かない。監査には番号と件数だけを書く。
- PR を作らない。マージしない。main を取り込まない。本番に接続しない。台帳（active-work.d）を commit しない。
- Bash に psql の語を書かない。commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 始める条件を見る
    cd 作業場所 && grep -n "invoice_item_sources" backend/app/services/tenant.py
    期待する出力: 1行以上。

手順2 §2 と §3 を作る。

手順3 使い捨ての PostgreSQL（localhost）で流す
    準備: `.github/workflows/test.yml` の「Create non-superuser role for RLS tests」と同じ形で、DB `jarvis_test_db`、管理の役 `jarvis`、アプリの役 `salesanchor_app`（NOSUPERUSER・NOBYPASSRLS）を作る。
    環境変数: `GITHUB_ACTIONS=true`、`ENVIRONMENT=test`、`RLS_ADMIN_DATABASE_URL`（jarvis で接続）、`RLS_TEST_DATABASE_URL`（salesanchor_app で接続）。値の形は test.yml の pytest の段と同じで、ポートだけ合わせる。無いと PostgreSQL の試験が全部 skip になる。
    cd 作業場所/backend && python -m pytest tests/test_item_candidates_pg.py tests/test_item_sources_pg.py -q --no-cov
    期待する出力: exit 0、skipped 0。PostgreSQL を立てられない時は飛ばさず報告に書く。

手順4 今ある試験を流す
    cd 作業場所/backend && python -m pytest tests -k "inventory or invoice or quote or archive or purchase or api_error_reason" -q --no-cov
    期待する出力: exit 0。

手順5 型を作り直す
    cd 作業場所/backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types
    期待する出力: 3つとも exit 0。

手順6 画面側の検査
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run src/lib/apiErrorReason.test.ts
    期待する出力: 3つとも exit 0。

手順7 commit と push
    git add で §1 のファイルだけを足し、`git commit -F` で commit する（1行目 `feat: record supplier sources on quote and invoice items`、末尾 `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）。
    cd 作業場所 && git diff origin/main --numstat
    cd 作業場所 && git push -u origin release/invoice-order-link-bin1-api
    cd 作業場所 && git ls-remote origin release/invoice-order-link-bin1-api
    期待する出力: §1 のファイルだけ。push した番号が手元の commit と同じ。

## 6. 報告

- 受領確認: 最初に「カード 便1-API を受領」と1行書く。
- 完了報告に手順1〜7 の結果の行と、(a)〜(r) と試験の名前の対応を書く。
- 在庫表の受け口の、変更の前と後の SQL の回数を書く。
- 止まった時は、手順の番号・最後のコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

END OF CARD
