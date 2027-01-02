---
mode: handoff
---

# カード 便4a-API — 返品を検品して自社在庫へ戻す（移行・受け口・計算・試験）

- 枝: `release/order-returns-design`（設計文書と同じ枝に重ねる。新しい枝は作らない）
- 設計（先に全部読む）: `docs/handoff/order-returns/design.md` の D1〜D12 と K1〜K10・K12。次に `docs/handoff/order-returns/recon.md`。前の決まりは `docs/handoff/invoice-order-link/design.md` の §4-3
- 目的: 検品した人が結果を選んだ分だけ自社在庫が増え、その分の仕入れ代金が元の注文から外れる。外した額は検品した月の粗利に足す。
- 状態: PO 実装承認済み（2027-01-02 チャット。選択肢「1. この設計で作る」を選択）
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる。
- 画面は別のカードで作る。このカードでは画面の部品を作らない。返金と返送（D13〜D18）も作らない。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける・移行は在る物を実行しない。どれもこのカードに入れた。

受領確認: 読んだ後、返事の1行目に「カード order-returns-bin4a-api を受領」と書く。
「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。行番号は書いていない。関数名で探す。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル | すること |
|---|---|
| `migrations/20270102_210000_add_order_item_returns_inspection.sql` | 新規（§2-1）。着手時に同じ番号か後の番号の移行が main にあれば、それより後の番号にする |
| `backend/app/services/tenant.py` | 新しい会社の表の形を移行と同じにする（§2-1） |
| `migrations/20261024_100300_create_ai_cloud_views.sql`・`docs/handoff/cloud-case-ai/stage1-column-class.tsv` | `backend/tests/ops/test_ai_cloud_views.py` が足した列で赤になった時だけ、同じ形の行を足す |
| `backend/app/services/inventory_reservation.py` | 手持ちを増やす部品と、戻した分を引く部品（§2-2） |
| `backend/app/services/own_inventory_svc.py` | 行を探す・無ければ作る部品（§2-2） |
| `backend/app/services/order_returns.py` | 新規。検品の部品（§2-3） |
| `backend/app/services/order_flow.py` | 鍵を取る部品・`_audit`・定数を `order_returns.py` から使えるようにする分だけ。今の動きは変えない |
| `backend/app/schemas/order_return.py` | 新規。受け口の型 |
| `backend/app/routers/orders.py` | 受け口4つ（§2-4） |
| `backend/app/realtime/topics.py`・`backend/tests/test_realtime_topics.py` | 受け口の登録と、固定してある数（§2-4） |
| `backend/app/services/order_sales.py` | 調整の計算（§2-5） |
| `backend/app/routers/order_financials.py`・`backend/app/routers/analytics.py` | 調整を足し込む（§2-6） |
| `backend/app/schemas/order_financial.py` | 説明の行が要る時だけ。項目は増やさない |
| `frontend/src/lib/apiErrorReason.ts`・`frontend/src/locales/ja.json`・`frontend/src/locales/en.json`・`backend/tests/test_api_error_reason_sync.py` | 新しい失敗の文だけ（§2-7） |
| `frontend/api-contract/openapi.json` と、`npm run generate:api-types` が作り直す型 | 道具で作り直す |
| `backend/tests/test_order_returns_pg.py`・`backend/tests/test_order_returns_migration_pg.py` | 新規（§3） |
| `backend/tests/conftest.py` | SQLite の試験用の表 `order_item_returns` を足し、後片付けで割り当てより先に空にする分だけ |
| `backend/tests/test_item_candidates_pg.py`・`backend/tests/test_tenant_loop_migration_guard.py`・`backend/tests/test_role_catalog_lock_guard.py` | 新しい移行と新しい試験の登録だけ |
| `backend/tests/test_order_sales_pg.py` と、集計の受け口を偽の DB で確かめている今の試験 | 読む文が1つ増えたことで落ちる分だけ。確かめている中身は減らさない |
| `backend/tests/test_order_allocations_migration_pg.py` | `_migrate` で、今の移行を2回流した後に新しい移行も2回流す。確かめている中身は変えない（§7 の判断1） |
| `scripts/run_all_migrations.sh` | 新しい移行の説明1行と `run_sql` の1行だけ（§7 の判断2） |
| 移行・受け口・試験の名前を並べている登録の一覧 | 新しい物の名前を1行足すだけなら直してよい。足したファイルと行を報告に書く。守りの例外の一覧は含まない |
| `docs/handoff/order-returns/report-bin4a-api.md` | §5 の報告（新規） |

表に無いファイルを直さないと通らない時は、直さずに停止して `NEEDS_DECISION:` で報告する。

## 2. 変更

### 2-1. 表に3列を足す

- 手本は `migrations/20261229_120000_add_orders_trouble_reason.sql`。全部の会社の部屋を回し、表が無い部屋は飛ばし、在る物は実行しない。データは変えない。戻し用の移行は作らない。
- `order_item_returns` に足す列:
  - `is_loose` BOOLEAN NOT NULL DEFAULT FALSE
  - `voided_at` TIMESTAMPTZ（空可）
  - `voided_by` INTEGER（空可）。外部キー `order_item_returns_voided_by_fkey` は `public.users(id)` へ、ON DELETE SET NULL
- 守り `chk_order_item_returns_void`: `voided_by` は `voided_at` がある時だけ入る。
- 3列に説明を付ける。`is_loose` は「真なら数は1個の単位。偽ならまとめの単位」、`voided_at` は「検品を取り消した時刻。行は消さない」、`voided_by` は「取り消した人」。
- `tenant.py` の表の作り方を、移行を当てた後とぴったり同じ形にする（列の順・守りの名前・説明）。

### 2-2. 在庫の部品

- `inventory_reservation.py` に2つ足す。どちらも `tenant_id` で絞り、commit しない。
  - `restock_qty`: 手持ちだけを増やす。状態が「売り切れ」なら「販売中」に変える。「停止中」は変えない。
  - `unrestock_qty`: 手持ちだけを減らす。手持ち − 取り置き が足りない時は ValueError。
- `own_inventory_svc.py` に、会社・商品・状態・単位・まとめの数で行を探す部品と、無ければ作る部品を足す。空の値どうしも同じと見る（今の一意の守りと同じ）。
- 作る時は `INSERT … ON CONFLICT DO NOTHING` を使う。作ったら `record_audit_log` に残す。手持ちは 0 で作り、数は `restock_qty` で入れる。

### 2-3. 検品の部品（`order_returns.py`）

失敗は `OrderFlowError`。部品は commit しない。

**読む部品**: 割り当てごとに次を返す。
- 商品名・商品の番号・状態・単位・まとめの数・割り当ての数・全体の個数（数 × まとめの数。まとめが空なら1）・まだ戻せる個数・払い・仕入元の名前。
- 今ある検品の記録（取り消した物も含む）。結果・数・バラか・状態・戻し先の番号・検品の時刻・取り消しの時刻・メモ。
- 注文の全部の記録の件数（取り消した物も含む）、状態の選択肢、単位の選択肢、単位を選ぶ必要があるか、商品を選ぶ必要があるか。

**受け取る行**: `allocation_id`・`disposition`（空可）・`quantity`（空可・1以上）・`is_loose`（空可）・`restock_condition`・`restock_unit`（空の文字は「単位なし」、項目が無いか空なら「未選択」）・`restock_product_id`・`note`（1000文字まで）。

**確かめる順**:
1. 注文に鍵をかける。発送済み（`shipped_at` がある）でトラブルの状態でなければ `order_status_not_allowed`。
2. 送られた記録の件数 `seen_count` が今の件数と違えば `order_return_stale`。
3. `disposition` が空の行は捨てる。全部が空なら `order_return_empty`（422）。**空の行で在庫も記録も変えない**（K1）。
4. 割り当てがこの注文の物でなければ `not_found:order_item_allocation`（404）。
5. 数が空なら `order_return_quantity_required`（422）。割り当てのまとめの数が2以上で `is_loose` が空なら `order_return_loose_required`（422）。まとめの数が空の行は `is_loose` を偽として扱う。
6. 個数は バラなら `quantity`、ほかは `quantity × まとめの数`。取り消していない記録と今回の分の合計が全体の個数を超えたら `order_return_over`。「戻さない」も数える。
7. 「戻さない」は状態・単位・商品が送られていても使わず、戻し先と状態を空で残す。
8. 「状態を変えて戻す」の状態は、選択肢（`condition_options`）にある物だけ。違えば `order_return_condition_invalid`（422）。
9. 商品は商品行の物を使う。商品行に無い時だけ `restock_product_id` を使い、`product_is_visible` で確かめる。どちらも無ければ `order_return_product_required`（422）。

まとめの数は商品行（`order_items.bundle_size`）の値を使う。

**戻し先の決め方**（画面が行の番号を送っても使わない）:
- 「そのまま戻す」で、バラでなく、割り当てが自社の行で、その行の商品・状態・まとめの数が今も商品行と同じなら、その行。
- ほかは、商品・状態（「そのまま」は商品行の状態）・単位・まとめの数（バラなら空）で探し、無ければ作る。
- 単位: 割り当ての控えを使う。自社の行の控えが空なら「単位なし」。在庫表と手入力の行の控えが空なら商品行の単位。どちらも `unit_options` にある時だけ使う。名簿に無いか、在庫表と手入力の行で両方とも空なら、送られた `restock_unit` を使う。それも未選択なら `order_return_unit_required`（422）。名簿に無い単位が送られた時も同じ失敗。

**新しい行の単価**:
- 割り当ての払いから出す。払いが空なら空。
- 仕入先が税抜きの印を持つ時は ×(100＋税率)÷100。税率は §2-5 で共用にした部品から取る。税率が無い時は空。
- バラの時は、まとめの数で割る。
- 掛け算と割り算を全部してから、小数2桁で1回だけ切り捨てる。
- 既にある行の単価は変えない。

**書く順**: 注文 → 無い行を作る（商品・状態・単位・まとめの数の順に並べる）→ 自社在庫の全部の行に番号の小さい順で鍵 → 割り当てに鍵 → 上限をもう一度数える → `restock_qty` → 記録を1行ずつ残す → 監査の記録。
監査の記録には番号・結果・数だけを書く。仕入元の名前・払い・メモの本文は書かない。

**試し見の部品**: 同じ確かめと決め方を使い、何も書かない。行ごとに、戻し先が今ある行か新しい行か、その行の状態（停止中か）、今の単価、新しく作る時の単価、増える数を返す。

**取り消しの部品**:
1. 注文に鍵。トラブルの状態でなければ `order_status_not_allowed`。
2. 記録がこの注文の物でなければ `not_found:order_item_return`（404）。取り消し済みなら `order_return_already_voided`。
3. 戻し先がある時は、行に鍵をかけて `unrestock_qty`。足りなければ `order_return_void_short`。引く数は、検品の時に増やした数と同じ。
4. `voided_at` と `voided_by` を入れる。行は残す。自動で作った自社在庫の行も残す。

在庫に足す数は、戻し先の行の数え方に合わせる。まとめの行へは `quantity`（まとめの数え方）、バラの行へは `quantity`（1個の数え方）。つまり在庫に足す数はいつも `quantity` で、まとめの数を掛けるのは上限と代金の計算の時だけ。

### 2-4. 受け口（`orders.py`）

| 受け口 | 権限 | 中身 |
|---|---|---|
| `GET /orders/{order_id}/returns` | `orders.view` | 読む部品 |
| `POST /orders/{order_id}/returns/preview` | `orders.update` | 試し見。本文は保存と同じ |
| `POST /orders/{order_id}/returns` | `orders.update` | 保存。本文は `seen_count` と `lines`（1〜200行）。返事は読む部品の中身 |
| `POST /orders/{order_id}/returns/{return_id}/void` | `orders.update` | 取り消し。返事は読む部品の中身 |

- 払い・単価・増減の額は、`can_view_cost` が偽の人には空で返す。`can_view_cost` は commit より前に呼ぶ。隠す処理は1か所にまとめ、4つで使う。
- 仕入元の名前・仕入先の番号は、会社の設定（`load_supplier_name_settings` の受注側）が非表示なら空で返す。
- commit は今ある `_commit_stock_change` を使う。
- `topics.py`: 保存と取り消しは `WRITE_ROUTE_TOPICS` に自社在庫の知らせとして足す。試し見は書かないので `NO_SIGNAL_ROUTES` に、今ある分類の中で「書かない POST」に当たる所へ足す。

### 2-5. 計算（`order_sales.py`）

- `_load_costs` の中の「仕入先の印・税率・日付」を読む所を部品に分け、`_load_costs` と新しい関数と §2-3 の単価で共用する。同じ読み方を2回書かない。`load_order_sales` の返す値は1円も変えない。
- 新しい型 `SaleAdjustment`: `order_id`・`happened_on`（日本時間の日付）・`restocked_cost`・`tax_refund_decrease`・`order_item_ids`。
- 新しい関数 `load_sale_adjustments`: 引数は `load_order_sales` と同じ絞り込み（`tenant_id`・`order_id`・`join`・`where`・`params`）と、起きた日の範囲 `happened_from`・`happened_to`。発送した日では絞らない。
- 出来事は2種類。検品した日に＋、取り消した日に−。どちらも `sale_date` で日本時間の日付にする。「戻さない」は入れない。
- 1日分の額 ＝ その日までの累計で計算した額 − 前の日までの累計で計算した額。
- 累計の計算: 割り当てごとに 外す小計 ＝ 小計 × 戻した個数 ÷ 全体の個数 を1回切り捨てる。次に、外す前と外した後の仕入れ代金を `_purchase_cost` と同じ式で1回ずつ出し、差を `restocked_cost` とする。還付も `order_tax_refund` を外す前と後で1回ずつ出し、差を `tax_refund_decrease` とする。還付を受けない会社は 0。
- 粗利が空の注文は返さない。戻しと取り消しが同じ日に打ち消して 0 円になった日も返さない。
- 返品の記録が1件も無い時は、割り当てや税率を読みに行かずに空で返す。
- `total_sales(rows, adjustments=())`: 調整の `restocked_cost` を仕入れ代金の合計から引き、粗利に足す。売上と請求の円は変えない。率は調整後の粗利で出す。
- 関数の説明に「作業の報酬は戻しても変わらないので含めない」と書く。

### 2-6. 足し込む場所

| 場所 | 足し方 |
|---|---|
| 注文1件（`_build_response`） | 全部の日の調整を、仕入れ代金・原価の合計・粗利・率・還付の見込みを足した利益に入れる。売上は変えない |
| 月の集計（`get_monthly_summary`） | その月に起きた調整を `total_sales` に渡す。別の月に発送した注文の分も入る。件数は変えない |
| 売上管理の一覧（`list_sales_orders`） | 行ごとに全部の調整を入れ、合計にも全部を入れる |
| ホーム（`analytics.py` の `all_sales` を使う所） | 今の期間に起きた調整を `period_totals` に入れる。前期は売上だけなので触らない |
| 売上の要約（`scoped_sales` を使う所） | 同じ担当の絞り込みを掛けた、その月の調整を `month_totals` に入れる |
| 経路別の粗利（`margin_map` を作る所） | 注文ごとの全部の調整を足す |

- 注文1件の画面の仕入れ代金は「検品で外した後」の額になる。
- 売上だけを出す所、報酬の計算（`compensation.py`）は触らない。

### 2-7. 失敗の文

新しい符号は次の9つ。`apiErrorReason.ts` と2か国語の辞書に、起きたことと次にすることを1文ずつで書く。

| 符号 | 日本語の文 |
|---|---|
| `order_return_stale` | ほかの人が先に検品を記録しました。画面を開き直してください。 |
| `order_return_empty` | 検品の結果が選ばれていません。1行以上選んでください。 |
| `order_return_quantity_required` | 戻す数が入っていません。数を入れてください。 |
| `order_return_loose_required` | まとめのままか、バラでかが選ばれていません。どちらかを選んでください。 |
| `order_return_over` | 発送した数より多く入っています。数を直してください。 |
| `order_return_condition_invalid` | 選んだ状態が使えません。状態を選び直してください。 |
| `order_return_unit_required` | 単位が決まっていません。単位を選んでください。 |
| `order_return_product_required` | 戻す商品が決まっていません。商品を選ぶか、「戻さない」を選んでください。 |
| `order_return_void_short` | 戻した品がもう取り置きか発送に使われています。取り置きを外してから取り消してください。 |

- `order_return_already_voided` は `order_return_stale` と同じ文の鍵を使う。
- 404 の2つは、今ある `not_found:` の決まりに従う。

## 3. 試験

`backend/tests/test_order_returns_pg.py` は `test_order_flow_pg.py` と `test_order_sales_pg.py` の部品を使い、使い捨ての DB で流す。発送まで済ませてトラブルにした注文から始める。

| 名前の頭 | 確かめること |
|---|---|
| k1 | 結果が空の行だけを送ると断られ、在庫と記録が変わらない。空の行と選んだ行を混ぜると、選んだ分だけ動く |
| k2 | 12個入り2つで、まとめ1＋バラ12 は通る。まとめ1＋バラ13 は断る。2回に分けて送っても同じ。「戻さない」も上限に入る |
| k3 | 状態を変えて戻すと、選んだ状態の行だけが、その数だけ増える。元の行は変わらない |
| k3b | 売り切れの行へ戻すと販売中になる。停止中の行は停止中のまま増える。無い時は新しい行ができる |
| k4 | 「戻さない」で、在庫・仕入れ代金・粗利が変わらない |
| k5 | 税込みと税抜きの仕入先でそれぞれ、全部戻すと仕入れ代金が 0 円。戻した品を別の注文で発送すると、その注文の仕入れ代金が元の額と同じ。まとめの品をバラで戻した時の単価も確かめる |
| k6 | 発送の翌月に検品しても、発送した月の集計の返事が前後で全部同じ |
| k7 | 注文1件の粗利と、月ごとの粗利の合計が同じ。翌月に取り消すと、検品した月は変わらず、取り消した月に逆の額が出る。3回に分けて戻した合計が1回で戻した額と同じ |
| k8 | 取り消すと在庫の数が検品の前と同じ。取り置き済みなら断り、在庫も記録も変わらない。2回目の取り消しも断る |
| k9 | 2つの接続から同じ検品を同時に送ると、通るのは1つ。2つの注文が同じ2つの行へ逆の順で戻しても、止まり合わない |
| k10 | 未発送・完了のまま・ほかの注文の割り当て・ほかの会社の注文は断る |
| k12 | `orders.view_cost` が無い人には、4つの受け口の返事のどこにも払いと単価が無い。仕入元の名前の設定が非表示なら名前も無い |
| unit | 単位の決まりの全部の枝。名簿に無い時は選ぶまで断る |
| prod | 商品と結び付かない手入力の行は、商品を選ぶまで断る。「戻さない」は通る |
| prev | 試し見の前後で、在庫・記録・監査の行の数が同じ。試し見が示した単価と、保存した後の単価が同じ |
| places | §2-6 の6か所の全部で、調整が1回だけ入る |

- k6・k7 はトラブルの役の担当を置かずに数える。
- 時刻は試験の中で直接置く。今日の日付に頼らない。月の境目は日本時間で、UTC とずれる時刻を1つ入れる。
- `test_order_returns_migration_pg.py` は `test_order_allocations_migration_pg.py` を手本にする。2回流しても同じ・表の無い部屋は飛ばす・新しい会社の形と移行の後の形が同じ・守りが効く、の4つ。
- 直す前に k4・k6 の試験がわざと壊した計算で赤くなることを1回確かめ、報告に書く（壊した変更は commit しない）。

## 4. 手順

手順1. 作業場所で、関係する今の試験を流して、始める前の数を控える。

    cd 作業場所/backend && python -m pytest tests/test_order_flow_pg.py tests/test_order_sales_pg.py tests/test_own_inventory_pg.py -q

手順2. §2-1 を作り、移行の試験を流して commit する。

手順3. §2-2 から §2-4 と §2-7 を作り、k1〜k5・k8〜k10・k12・unit・prod・prev を流して commit する。

手順4. §2-5 と §2-6 を作り、k5〜k7・places と手順1の試験を流して commit する。

手順5. 受け口の型を道具で作り直し、差を commit する。openapi の作り方は `frontend/package.json` と今ある説明に従う。

手順6. 全部の試験を流す。長い時は分けて流し、数を足す。

    cd 作業場所/backend && python -m pytest tests -q -x --maxfail=20

手順7. 画面の型の検査を流す。

    cd 作業場所/frontend && npx tsc --noEmit

手順8. 報告を書いて commit し、push する。

    cd 作業場所 && git push -u origin release/order-returns-design

commit は手順ごとに分ける。前の commit は書き換えない。

## 5. 報告（`docs/handoff/order-returns/report-bin4a-api.md`）

- 流した命令ごとの exit code と、passed・failed・skipped の数。
- §3 の表の名前ごとに、試験の名前と結果。
- わざと壊して赤を見た2つの記録。
- 変えたファイルの一覧（`git diff --stat origin/main`）。
- カードと違う作りにした所。無ければ「無し」。
- 最後の commit の全桁。

## 7. 手順2の後の判断（2027-01-02・Opus。設計は変えない）

1. `test_order_allocations_migration_pg.py` は直してよい。`test_tenant_loop_migration_guard.py` の、この試験の行にも新しい移行の名前を足す。
2. `scripts/run_all_migrations.sh` に登録する。場所は最後の `run_sql` の行の下で、集計の説明の行より上。説明は「order-returns 便4a: 返品の検品の記録に、バラの印と取り消しの印（列と守りだけ・冪等）」。
3. `test_order_sales_pg.py` の `_HIDING_CHECKED` に返品の受け口4つを足してよい。足すのは、k12 の試験で4つとも隠れることを確かめた後。`_NOT_HIDDEN` には足さない。

手順1と手順2の移行は済んでいる（commit `e44845192`）。やり直さない。続きは、判断1と判断2の直しを commit してから、手順3へ進む。

## 6. 停止する時

- 見張りに止められたら、言い換えや別の道で通さず、停止して `BLOCKED:` で原文を報告する。
- 設計と今のコードが食い違う時、カードに無い判断が要る時は、推測せず停止して `NEEDS_DECISION:` で報告する。
- `load_order_sales` の返す値を変えないと通らない時は停止する。
- 守りの例外の一覧は足さない。足さないと通らない時は停止する。
- 本番に触れない。PR は作らない。

END OF CARD
