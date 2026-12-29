---
mode: handoff
---

# カード 便2-API の C — 売上の集計を請求書の円にそろえ、払いと利益を権限で隠す（サーバー側）

- 枝: `release/invoice-order-link-bin2-api`（カード A・B・b2・b3・b4 の上に重ねる。新しい枝は作らない）
- 設計（先に全部読む）: `docs/handoff/invoice-order-link/design.md` の D12・D13・D34・D50・D52・D56・D65、§4-4、§6 の K8 の行
- 目的: 同じ注文の売上と粗利が、売上管理・月ごとの集計・分析のどこで見ても同じになる。払いと利益は、権限のある人にだけ返す。
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 始める条件: カード A・B・b2・b3・b4 の実装が同じ枝に push され、Opus が中身を見終えていること（済み）。売上に数える日を PO が決めていること（2026-12-29。入金日の決定を、同じ日に「発送を記録した日」へ変えた。§2-1 に書き込み済み）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる。
- この便の範囲: 集計の読み方と、返す項目の制限。表の形は変えない。報酬の元の額（`commission_base_amount`）の整理は便5。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける。どれもこのカードに入れた。

「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。行番号は `c9ae7b4c9` のもの。その後の直しでずれているので、関数名で探す。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル | すること |
|---|---|
| `backend/app/services/time.py` | 日付を日本時間の0時の時刻に直す関数が無い時だけ、1つ足す |
| `backend/app/services/order_sales.py`（新規） | 注文1件の売上・仕入れ・粗利の決まりを1か所に置く |
| `backend/app/routers/order_financials.py` | 月ごとの集計・売上の一覧・受注ごとの売上が新しい部品を読む。権限で隠す |
| `backend/app/schemas/order_financial.py` | 隠す項目を空にできる型にする |
| `backend/app/routers/analytics.py` | §2-3 の表の所だけ |
| `backend/app/routers/goals.py` | 売上の実績の読み取りだけ |
| `backend/app/routers/dashboard.py`・`backend/app/tasks/dashboard.py` | 注文の集計だけ |
| `backend/app/tasks/reports.py` | 注文の CSV だけ |
| `backend/app/routers/order_commissions.py` | 読み取りと計算し直しの権限だけ |
| `backend/app/routers/orders.py`・`backend/app/routers/order_purchase_details.py` | カード A で足した仕入れ中の受け口と仕入元ごとの履歴で、払い・小計・見込み利益を隠す所だけ |
| `frontend/src/api/funnel.ts`・`frontend/src/pages/dashboard/FunnelRevenuePage.tsx`・`frontend/src/pages/dashboard/FunnelLeadsPage.tsx`・`frontend/src/pages/dashboard/FunnelSection.tsx`・`frontend/src/pages/sales/SalesPage.tsx`・`frontend/src/components/OrderFinancialPanel.tsx` | 空で届いた項目を「-」と出す所だけ。見た目は変えない |
| `backend/tests/test_order_sales_pg.py`（新規） | §3 の試験 |
| `backend/tests/test_order_financials.py`・`backend/tests/test_analytics.py`・`backend/tests/test_dashboard.py`・`backend/tests/test_order_commissions.py`・`backend/tests/test_audit_goals_carrier.py` | 集計の元が変わった分だけ直す。確かめている中身は減らさない |
| `backend/tests/test_shared_db_cleanup_lock_guard.py`・`backend/tests/conftest.py` | 後片付けの登録と、SQLite の表の列の分だけ |
| `frontend/api-contract/openapi.json` と、`npm run generate:api-types` が作り直す型 | 道具で作り直す |

表に無いファイルを直さないと通らない時は、直さずに `NEEDS_DECISION:` で止まる。

## 2. 変更

### 2-1. 決まりを1か所に置く（`order_sales.py`）

集計の SQL は、すべてこの部品が返す「注文1件につき1行」の問い合わせを元にする。各所に同じ式を書かない。

| 項目 | 決まり |
|---|---|
| 数える注文 | 状態がキャンセルでない。会社の符号が `PAYPAL-TEST` でない。会社が空の注文は数える |
| 入金済み | 数える注文のうち、つながった請求書の `status` が `paid` で `paid_at` が空でないもの |
| 発送済み | 数える注文のうち、`orders.shipped_at` が空でないもの。書くのは `order_flow.ship_order` だけ |
| 売上 | 発送済みの注文だけが持つ。つながった請求書の `amount_jpy`。発送前の注文と、請求書の無い注文は空（0にしない）。`amount_jpy` が空の時も空 |
| 商品の請求の円 | カード A で使った、行ごとの円を合計で1回だけ切り捨てる計算（D34）と同じ値 |
| 仕入れ | 割り当ての `subtotal` の合計。割り当てが無い、または払いが空の行が1つでもある注文は空 |
| 粗利 | 発送済みの注文だけが持つ。商品の請求の円 − 仕入れ。どちらかが空なら空。送料と手数料は引かない |
| 粗利率 | 粗利 ÷ 商品の請求の円。分母が0か空なら空 |
| 売上に数える日 | `orders.shipped_at`（発送を記録した時刻）を、日本時間の日付で見る（PO 2026-12-29）。例: 12月入金・1月発送は1月の売上 |
| お金の状態 `sales_state` | 入金済みか・発送済みかの2つから計算する。DB に列を足さない。どちらでもない＝`awaiting_payment`（入金待ち）、入金済みだけ＝`advance_received`（前受金）、発送済みだけ＝`accounts_receivable`（売掛金）、両方＝`sold`（売上）。請求書の無い注文は空 |
| 新しいお客様 | 人数は、初めての入金がその期間にある会社で数える（顧客の定義。D65）。売上の金額を新規とリピートに分ける時は、期間より前に売上（発送済み）がある会社をリピートとする |

- 売上に数える日は、この部品の関数1つだけが決める。ほかの所は `orders.created_at` で売上の期間を絞らない。
- `orders.paid_at` は集計に使わない。入金日の元は `invoices.paid_at` だけ。`order_shipping_details.shipped_at` と `ship_date` も集計に使わない。発送日の元は `orders.shipped_at` だけ。
- `sales_state` を決める式も、この部品の関数1つにする。今の流れでは入金前に発送できないので、`accounts_receivable` の注文は普通は出ない。計算は4通りとも作る。
- 期間の始まりと終わりは、日本時間の0時を時差つきの時刻に直して渡す。始まりは含み、終わりは含まない。日付だけを渡すと、データベースの時間帯で境目がずれる。直す関数は `backend/app/services/time.py` にある物を先に探し、無ければ同じファイルに1つ足す。
- 日ごと・月ごとに束ねる時も、日本時間の日付で束ねる。
- 今日を含む期間は、今日の終わりまでを含める。期間の日数は今のまま変えない。
- 件数は2種類に分ける。「売上の件数」は発送を記録した日で数える。「受注の件数」は注文を作った日で数える。どちらを使うかは §2-2 と §2-3 に書く。
- 数える注文の条件も、この部品の関数1つにする。件数だけを数える所も同じ関数を使う。
- 請求の円の計算を SQL でも書く時は、Python の計算と同じ値になることを試験 (b) で確かめる。
- 割り当てと商品行を同時に結ぶと行が増えて二重に足すので、先に注文ごとにまとめてから結ぶ。

### 2-2. 売上管理（`order_financials.py`）

- `get_monthly_summary` と `list_sales_orders` は、新しい部品だけを読む。`_COST_SQL_EXPR` は、使う所が無くなれば消す。
- 月ごとの集計は、発送を記録した日がその月の注文だけを足す。件数 `count` は売上の件数。
- 売上の一覧の行には、発送前の注文も出す。発送前の行は、売上・仕入れ・粗利・率を空で返す。各行に入金日 `paid_at`・発送を記録した時刻 `shipped_at`・`sales_state`・請求書の円 `invoice_amount_jpy` を足す（無ければ空）。並び順は今のまま。
- 売上の一覧に、今の残高を3つ足す。`awaiting_payment_total`・`advance_received_total`・`accounts_receivable_total`。どれも期間で絞らず、数える注文の全部から、その状態の請求書の円を足す。売上の合計には混ぜない。受注ごとの売上（GET）にも `sales_state` を足す。
- 売上の一覧の `count` は、今のまま行の数。合計は発送済みの行だけを足す。
- 合計の粗利は、注文ごとの粗利を足したもの。仕入れが空の注文は粗利に入れない。合計の仕入れも、粗利に入れた注文の分だけを足す。
- 合計の粗利率は、粗利に入れた注文の商品の請求の円の合計を分母にする。
- 一覧に、発送済みなのに仕入れが決まっていないため粗利に入れていない注文の数 `uncosted_orders` を足す。月ごとの集計にも同じ名前で足す。
- 受注ごとの売上（GET）は、請求書のある注文では売上・仕入れ・粗利を新しい部品の値で返す。発送を記録する前なら3つとも空（初めの版は「入金前なら」と書いていた。直しはカード C2）。手で入れた手数料の列は今のまま返す。
- 請求書から作った注文（`order_flow` の見分ける関数で決める）では、新規（POST）と変更（PATCH）で `revenue_amount` と `purchase_cost` を受け取らない（設計 §3-4）。送られていれば 409 `order_value_from_invoice`（登録済みの合言葉）で断る。送られていなければ、ほかの項目は今のまま書ける。新規で送られていない時、表の2つの列には今の初めの値が入る。集計はこの列を読まない。
- 売上の一覧の各行と、受注ごとの売上（GET）の返事に `amounts_from_invoice`（真偽）を足す。請求書から作った注文なら真。画面はこの値で2つの欄を読み取り専用にする。

### 2-3. 分析・目標・ホーム・CSV

| 場所 | 変えること |
|---|---|
| `analytics.py` ダッシュボードの受注の集計・前の期間の集計 | 売上は新しい部品から、発送を記録した日で読む。`order_count` は受注の件数（注文を作った日）。`active` は支払い待ち・仕入れ中・発送待ち・トラブルを数える |
| 同 粗利 | 新しい部品の粗利を、発送を記録した日で読む。`cost_coverage_rate` は、期間に発送した注文のうち仕入れが決まった割合 |
| 同 新規のお客様・12か月以内のお客様 | §2-1 の「新しいお客様」の決まりで数える。12か月以内のお客様は、12か月以内に入金があり、期間より前にも入金がある会社 |
| 同 日ごと・月ごとの売上 | 新しい部品の売上と日 |
| 同 `order_stopped`・`no_repeat_after_first`・受注後に注文が無い会社 | 数える注文の条件を足す（日は注文を作った日のまま） |
| 同 売上のまとめ（実績・新規とリピート・粗利） | 新しい部品を発送を記録した日で読む。新規とリピートの金額は §2-1 の決まり。仕入れ未定の数は発送済みの注文だけを数える。会社ごとに1回ずつ数える今の読み方は、1回の問い合わせに直す |
| 同 経路ごとの粗利 | 新しい部品の粗利。リードを作った日で絞る今の期間は変えない。発送済みの注文だけが入る |
| 同 会社ごとの売上の前後の比較（2220 行付近） | 金額（今の期間・前の期間・平均の額）は新しい部品の売上を発送を記録した日で足す。件数・注文の間隔・最後の注文は、数える注文を作った日で見る。平均の額は、読んだ期間の売上の合計 ÷ 売上の件数。0件なら0 |
| `goals.py` 売上の実績 | 新しい部品の売上と日 |
| `routers/dashboard.py`・`tasks/dashboard.py` | 合計は新しい部品の売上（発送済みの全期間）。件数は数える注文の全部。`pending_count` は「支払い待ち」の数。返す名前は変えない |
| `tasks/reports.py` 注文の CSV | 数える注文の条件を足す。列は変えない |

- 仕上げに `backend/app` で注文の表を読む所を全部数える。条件を付けた所と、付けない理由（1件を番号で引く、など）を表にして報告する。

### 2-4. 払いと利益を隠す（`orders.view_cost`）

| 受け口 | 権限が無い人への返し方 |
|---|---|
| 受注ごとの売上の読み取り | 仕入れ・手数料・粗利・率を空で返す。売上は返す |
| 受注ごとの売上の新規・変更・削除 | 403（今の権限に加えて求める） |
| 月ごとの集計・売上の一覧 | 仕入れ・粗利・率を空で返す。売上・件数・`sales_state`・3つの残高は返す |
| 報酬の読み取り・計算し直し・追加・削除（`order_commissions.py` の5つ） | 403（今の権限に加えて求める） |
| 分析のダッシュボード・売上のまとめ・経路ごと | 粗利・率・仕入れの割合・仕入れ未定の数を空で返す |
| 仕入れ中の割り当ての読み取り・仕入元ごとの履歴 | 払い・小計・見込み利益を空で返す。仕入元名と数は返す |
| 注文1件ごとの仕入れ情報（`order_purchase_details.py`） | 初めの版で漏れていた。決まりと実装はカード C2 |

- 隠すのはサーバー。画面だけで隠さない。0 を返さず、空（null）を返す。
- 権限は `load_user_permissions` で調べる。調べる関数は1つにして、`order_sales.py` ではなく受け口の側で呼ぶ。
- 「今の権限に加えて求める」所は、`require_permission` を2つ別々に付ける。1つの `require_permission` に鍵を2つ渡すと、どちらか1つで通ってしまう（`backend/app/auth/dependencies.py:637`）。
- 仕入れ中の変更と確定の返事にも、同じ隠し方を使う。
- 在庫表と自社在庫の画面の単価は変えない。

## 3. 試験（`test_order_sales_pg.py`。本物の PostgreSQL）

部屋の番号は、ほかの試験と重ならない所を選び、報告に書く。

- (a) 発行→入金→確定→発送の記録までした注文1件で、期間に発送日を含めて読むと、売上・仕入れ・粗利が、売上の一覧・月ごとの集計・ダッシュボード・売上のまとめ・経路ごとの5か所で1円も違わない。
- (b) 19.99 ドル×3・為替151.37 の商品の請求の円が 9,077 円。Python の計算と SQL の値が同じ。
- (b2) 請求書から作った注文で、`revenue_amount` か `purchase_cost` を送ると 409 `order_value_from_invoice`、表の値は変わらない。送らない手数料だけの新規と変更は通る。ほかの注文は今のまま書ける。`amounts_from_invoice` が2つの返事で正しい。
- (c) 円と外貨、黒字・赤字・0円・払いが空の4通り。払いが空の注文は粗利に入らず、`uncosted_orders` が1増える。
- (d) 1つの商品行を3つの仕入元に分けても、売上と商品の請求の円が二重に足されない。
- (e) キャンセルした注文と `PAYPAL-TEST` の注文は、§2-3 の表の全部の所で件数にも金額にも入らない。
- (f) 会社が空の注文は数に入る。
- (g) 売上に数える日の境目。発送を記録した時刻が日本時間の月末の 23:59 と、翌月初の 00:00 で、別の月に入る。月ごとの集計・売上のまとめ・月ごとの売上・目標の4か所で同じ。データベースの接続の時間帯が UTC でも日本時間でも同じ結果になる。
- (g2) 12月に入金し、1月5日に発送を記録した注文は、12月の売上0・1月の売上に全額。受注の件数は注文を作った月に1件。
- (g3) 発送前の注文は、§2-2・§2-3 の売上・粗利・`uncosted_orders` のどこにも入らない。売上の一覧には行が出て、売上が空。発送を記録すると、同じ注文が発送日の月に入る。
- (g4) 先月に売上があり、今月も売上がある会社の金額は、今月はリピート。先月に入金し今月初めて発送した会社の金額は、今月の新規。初めての入金が先月なら、新しいお客様の人数は先月に1。
- (g5) `sales_state` の4通りが §2-1 の表のとおり。売掛金の1通りは、データを直接そろえて確かめる。前受金の注文は `advance_received_total` に入り、発送を記録すると外れて売上に入る。3つの残高と売上のどれにも、同じ注文が二重に入らない。
- (h) 送料と PayPal の手数料がある請求書で、売上には入り、粗利には入らない。
- (i) `orders.view` だけを持つ人には、§2-4 の表のとおり空か 403 が返る。返事の全文に払いの数字が1つも無い。
- (i2) 403 と書いた受け口は、`orders.view_cost` だけの人にも、今の権限だけの人にも 403 を返す。
- (j) `orders.view_cost` を持つ人には、同じ受け口で数字が返る。
- (k) 他社の注文が、どの集計にも入らない（アプリと同じ権限の利用者で確かめる）。
- (l) 守りの試験: `backend/app` の中で、注文の合計を足す式（`SUM(` と `total_amount` の組）が注文の表に対して残っていたら落ちる。

## 4. 手順

手順1 — 今の枝の先頭と、カード A・B・b2・b3・b4 の実装が入っていることを確かめる。

    cd 作業場所 && git status -sb
    cd 作業場所 && git log --oneline -25

手順2 — `order_sales.py` を書き、試験 (b)(c)(d)(g)(g2) を先に通す。

手順3 — §2-2、§2-3、§2-4 の順に直す。

手順4 — 型を作り直す。

    cd 作業場所/frontend && npm run generate:api-types

手順5 — 新しい試験と、集計に関わる試験を流す。skip が0件であることも見る。

    cd 作業場所/backend && python -m pytest tests/test_order_sales_pg.py -q -rs
    cd 作業場所/backend && python -m pytest tests/test_order_financials.py tests/test_analytics.py tests/test_dashboard.py tests/test_order_commissions.py tests/test_audit_goals_carrier.py tests/test_permission_catalog.py tests/test_shared_db_cleanup_lock_guard.py -q -rs

手順6 — サーバーの全部の試験を流す。

    cd 作業場所/backend && python -m pytest -q -rs

手順7 — 画面の型と試験を流す。

    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npx vitest run --project unit

手順8 — commit して push する。commit の文は Write でファイルに書いて渡す。

    cd 作業場所 && git add -A
    cd 作業場所 && git commit -F /tmp/commit-c.txt
    cd 作業場所 && git push -u origin release/invoice-order-link-bin2-api

## 5. 止まる条件

- 表に無いファイルを直さないと通らない。
- 新しい失敗の文が要る（このカードでは足さない）。
- 今の試験の期待値を、§2 に書いていない理由で変えたくなった。
- 設計と実物が食い違う。

どれも、直さずに `NEEDS_DECISION:` か `BLOCKED:` と書いて停止する。

## 6. 報告（受領確認も含む）

- 最初に「受領確認」として、このカードの目的・触るファイル・止まる条件を3行で書く。
- 終わったら、push した commit の番号、試験ごとの合格数と skip 数、§2-3 の注文を読む所の表、§2-4 の受け口ごとの確かめの結果を書く。
- 実行していない試験は「実行していない」と書く。

END OF CARD
