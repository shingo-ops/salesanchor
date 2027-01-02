---
mode: handoff
---
# カード3 — 報酬の自動計算・支払い・還付の受け口を作る

- 枝: `release/compensation-api`（カード2の枝の上に作る。カード2が本番に入った後で PR にする）
- 設計: `docs/handoff/compensation-page/design.md`（先に §4-1・§4-2・§4-3・§4-4・§5・§7 を読む）
- 目的: 担当を自動で記録し、月ごとの報酬を読むたびに計算し、支払い済みの額を固定する
- 状態: PO 実装承認済み（2027-01-01「PRマージ、デプロイまで完走させてくれ。」）
- 担当: クラウドの Sonnet（実装）。PR 作成・審査・マージは Opus

読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・02-db.md・04-worktree.md・10-executor.md
照合結果: 命令は cd で始める・自分の担当の表だけを数える・push は -u を付ける。どれもこのカードに入れた。

## 1. 直してよいファイル（これ以外は触らない）

backend/app:
1. 新規: `services/compensation_rules.py`（設定の形・1行の計算）・`services/compensation_roles.py`（担当の記録）・`services/compensation.py`（月の集計と支払い）・`services/tax_refund.py`
2. 新規: `routers/compensation.py`・`schemas/compensation.py`。`main.py` は登録の行だけ
3. `services/order_sales.py`・`services/order_flow.py`・`services/customer_conversion.py`
4. `routers/leads.py`（リードの統合の埋める列だけ）・`routers/order_financials.py`・`routers/orders.py`（呼ぶ所の引数だけ）
5. `realtime/topics.py`（新しい書き込みの受け口の登録だけ）

backend/tests:
6. 新規: `test_compensation_rules.py`・`test_compensation_pg.py`・`test_compensation_roles_pg.py`・`test_tax_refund.py`
7. `test_order_sales_pg.py`・`test_order_flow_pg.py`・`test_order_costs_pg.py`・`test_order_financials.py`・`test_customer_conversion.py`・`conftest.py`（足りない列と表の定義だけ）
8. 入口・文言・通知・権限の一覧を持つ試験は、新しい受け口の登録が要る時だけ。見張りを弱める変更はしない

frontend:
9. `src/lib/apiErrorReason.ts`・`src/locales/ja.json`・`src/locales/en.json`（新しい失敗の文だけ）
10. `api-contract/openapi.json` と `src/api/generated/schema.d.ts`（道具で作り直す）

実装で広がった分（カードに入れ忘れた物。409で断る2つは利用者に見える新しい動きで、design.md の §4-5 と §5 に書いた）: `routers/order_costs.py`（同時の直しに備え、請求書→注文の順に行の鍵を取る）、`routers/order_purchase_details.py`・`routers/order_shipping_details.py`（費用を空に戻させない守り）、`routers/staff.py`（記録がある人の削除を断る）、`services/carrier_adapter.py`、`scripts/qa/cleanup-smoke-data.sh`、`frontend/scripts/uncalled-api-baseline.json`。

見本の数字が落ちた時は、計算の変更が理由の期待だけを直し、直した行と理由を報告に書く。

## 2. 設定と1行の計算（`compensation_rules.py`。DB を読まない純粋な計算）

- 役は6つ: `sales_acquired`・`sales_current`・`order`・`purchase`・`ship`・`trouble`。基準は `sales`・`gross`。
- 画面に初めて出す値: 営業の2つは固定0・粗利・0.10。受注は固定0・粗利・0。仕入れは固定100、発送は固定200、トラブルは固定500で、どれも粗利・0。
- 受注の0は、今の既定10%からの意図した変更（2027-01-01 の PO の決定）。この1行をコードの説明に書く。
- 1行の報酬 = 固定 + floor(基準額 × 率)。基準額がマイナスなら率の分は0円。計算は Decimal だけで行う。
- `sales` の基準額は請求の円。`gross` の基準額は粗利 + 還付（会社が還付を受け、設定の版の `include_tax_refund` も真の時だけ足す）。
- 使う設定は `effective_from <= 発送の時刻` の最新の行（同じ時刻は id の大きい方）。最初の行より前の発送は対象外。
- `is_employee` の人と、担当が空の役は0円。粗利から引く時も同じ。

## 3. 粗利と還付

- カード2の差し込み口をつなぐ。粗利から引くのは、発送・仕入れ・トラブルの「固定の分」と「基準が `sales` の率の分」だけ。
- 基準が `gross` の率の分と、営業の2つと受注は引かない。対象外の注文は0円。§2 の同じ計算を呼び、式を2つ書かない。
- 還付の対象は仕入れ代金だけ。税込みは 払い×税率÷(100+税率)、税抜き印は 払い×税率÷100。
- 税率と割合は、仕入れを確定した日（`confirmed_at` の日本の日付。無ければ発送の日本の日付）のもの。
- 一部だけ戻る印の仕入先は割合を掛ける。印の無い仕入先と、仕入先の分からない割り当ては100%。
- 割合の表はコードの1か所に置く: 2023-09-30 まで100%、2023-10-01 から80%、2026-10-01 から70%、2028-10-01 から50%、2030-10-01 から30%、2031-10-01 から0%。
- 割合の根拠を説明に書く: 国税庁の令和8年度改正の資料。30%と0%の期間は民間の解説だけ。
- 注文ごとに合計してから、円未満を1回だけ切り捨てる。
- 会社が還付を受けない時は0円。税率の行が無くて出せない時は空にし、その注文の報酬は入力待ちにする（名前は `tax_rate`）。
- `OrderSale` に `tax_refund` を足す。`order_financials` の `operating_profit_with_tax_refund` は、請求書のある注文では 粗利 + 還付 を返す。
- 注文の数だけ問い合わせを増やさない。足す表（担当・設定・名簿・印・税率）は、どれも1回のまとめ読みにする。

## 4. 担当の自動記録（`compensation_roles.py` から書き、`order_flow.py` が呼ぶ）

- `order_commissions` の（注文・役）の1行に書く。人が入っていれば上書きしない。自動の記録は `assigned_by` を空、`assigned_at` を今にする。
- 受注: 注文を作った時、請求書を発行した人。
- 仕入れ: 確定を押した人。確定を取り消したら、人・`assigned_by`・`assigned_at` を空に戻す。
- 発送: 発送を押した人。同じ取引で営業の2行も書く。獲得は `leads.acquired_by_user_id`、今の担当は会社の `sales_rep_id`、空ならリードの `assigned_to`。
- 営業が決まらない時は、人が空の行を作る。
- トラブル: 解決を押した人。解決のたびに最後の人へ替える。ただし `assigned_by` が入っている行（人が直した行）は替えない。
- 操作した人が分からない時は行を作らない（営業の2行は作る）。操作した人がこの会社の名簿に居ない時も同じ。
- キャンセルの時に `orders.cancelled_at`、解決のたびに `orders.trouble_resolved_at` へ今の時刻を書く。
- `promote_lead_if_customer` の切り替えの UPDATE で、`acquired_by_user_id` が空の時だけ、切り替えの時の今の担当（会社の `sales_rep_id`、空なら `assigned_to`）を書く。監査記録の新しい値にも入れる。
- この関数は SQLite の試験でも動く形を保つ。
- リードの統合: 残す側の獲得者が空なら、消える側の獲得者を引き継ぐ。人が API で直せる列の一覧には足さない。

## 5. 月の集計（`compensation.py`）

- 月は日本時間。発送・仕入れ・受注・営業の行は `orders.shipped_at` の月。トラブルの行は、発送と `trouble_resolved_at` の遅い方の月。解決の時刻が無いトラブルの行は数えない。
- 発送前にキャンセルした注文は `cancelled_at` の月。仕入れ（割り当てが全部確定済みで人がいる時）とトラブル（人がいる時）の固定の分だけ。設定はキャンセルの時刻のもの。率は0、基準額は空で出す。
- 請求書の無い古い注文と、`counted_order_condition` が除く試しの入金の注文は数えない。旧い役 `sales` の行は読まない。
- 粗利が出ない注文は「入力待ち」。固定の分も足さない。足りない費用の名前を付けて返す。
- 営業の未定: 発送済みの対象の注文で、営業の2つの役の行が無いか人が空のもの。その役の固定と率がどちらも0なら未定に数えない。
- 支払い済みの明細にある「注文×役」は、ほかの月では数えない。
- 支払い済みの人の月は、`commission_payouts` と `commission_payout_lines` だけを読む。計算し直さない。
- 人の行は、在籍中の名簿の全員と、その月に行のある人。名前は名簿の姓と名。ロールは `routers/staff.py` の名簿と同じ選び方（見せてよいロールのうち優先が最大の1つ）。
- 支払い状況は `paid`・`unpaid`・`none`（未払いで報酬が0円）の3つ。

## 6. 受け口（`/api/v1/compensation`。権限の鍵は `compensation.manage`）

- `GET /monthly?month=YYYY-MM`: 月・計算を始めた時刻・月が終わったか・人の行・入力待ちの注文・営業が未定の注文。人の行には、名前・ロール・報酬額・支払い状況・支払日・支払った操作の人・支払い済みにできない理由の並び。
- 鍵の無い人には自分の行と、自分が担当の入力待ちだけを返す。未定の一覧は空にする。
- `GET /monthly/{user_id}?month=`: 注文ごとの明細（注文番号・会社名・役・発送日・基準・基準額・率・固定・額・直せるか）と入力待ち。鍵の無い人が他人を見ると 403。
- 鍵も `orders.view_cost` も無い人には、基準が粗利の行の基準額を空で返す。
- `PUT /monthly/{user_id}/payout`: 本文は月と `paid`（真偽）。真なら支払い済み、偽なら未払いに戻す。
- 支払い済みにできない時は 409。今月か先の月 `compensation_month_not_closed`、入力待ち `compensation_costs_missing`、営業の未定がその月に1件でもある `compensation_sales_unassigned`、0円 `compensation_nothing_to_pay`。
- 入力待ちは、その人が担当の注文だけを見る。
- 支払い済みにする時は、その月の対象の注文の行を id 順に鍵を掛けてから計算し、同じ取引で支払いと明細（0円の行も）を書く。
- 同じ指示が2回来たら、今の状態をそのまま返す（二重に書かない）。同時に2つ来ても1件だけにする。
- 未払いに戻す時は支払いの行を消し、監査記録に前の額・支払日・明細を残す。
- `GET /settings`: 今の設定（1件も無ければ §2 の初めの値と `saved: false`）・履歴・仕入先の一覧と印・2つの切り替え・自分がオーナーか。
- `POST /settings`: 6役の全部と `include_tax_refund`。固定は0以上の整数、率は0から1で小数6桁まで、基準は2つのどちらか。違えば 422。`effective_from` はサーバーの今の時刻だけを使い、本文では受けない。
- 履歴は足すだけで、直す・消す受け口は作らない。最初の保存より前の発送は対象外になることを、説明に書く。
- `PUT /suppliers/{supplier_id}`: 2つの印。この会社から見えない仕入先は 404。
- `PUT /tax-refund`: `receives_tax_refund`。`require_tenant_owner` を使う。
- `PUT /orders/{order_id}/roles/{role}`: 担当の直し。本文は `user_id`（空は不可）。この会社の名簿に居ない人は 422 `compensation_user_not_found`。
- 直す時は先に注文の行へ鍵を掛ける。その注文が支払い済みの明細にあれば 409 `compensation_order_paid`。選んだ人のその月が支払い済みなら 409 `compensation_month_paid`。
- 直すと `assigned_by` と `assigned_at` を書く。獲得はリードの獲得者が空の時だけ、今の担当は会社の担当が空の時だけ、そこにも書く。
- `PUT` と `POST` は全部、前後の値を監査記録に残す。commit の後に部屋の付け直し（`reset_tenant_context()`）を行い、画面への知らせの表に登録する。
- ほかの会社の注文・人・支払いは 404 で、中身を出さない。

## 7. 試験

- (a) 手計算の見本10件: 同じ人で計20%、別の人で10%ずつ、基準が売上、固定と率の両方、粗利がマイナス、`is_employee`、税抜き印、一部だけ戻る印、税率の変わり目、担当が空。期待の数は式を呼ばず数字で書き、計算の過程を1行のコメントに書く。
- (b) 2つの切り替えの4通りで、還付が報酬に入るのは両方 ON の時だけ。会社の切り替えが OFF なら還付は0円。
- (c) 設定を変える前と後の発送で、前の注文は前の率、後の注文は後の率。最初の保存より前の発送は出ない。
- (d) 月の境: 日本時間の1日0時の前後。トラブルの解決が翌月なら翌月に出る。
- (e) 発送前のキャンセル: 仕入れとトラブルの固定の分だけが、キャンセルの月に出る。
- (f) 支払い: 4つの 409、支払い済みの後に費用や率を変えても額が同じ、戻すとまた計算、2回送っても1件、同時に2つ送っても1件。
- (g) 支払い済みの後でトラブルを解決し直しても、同じ役を2回数えない。
- (h) 自動の記録の6役。人が直した行を上書きしない。取り消しで空に戻る。獲得者は担当を替えた後も残る。
- (i) 権限: 鍵の無い人は自分の分だけ、他人は 403、設定は 403、還付の切り替えはオーナー以外 403。ほかの会社のデータは出ない。
- (j) 表の決まり（CHECK と UNIQUE）に、全部の書き込みの道を本物の PostgreSQL で1回ずつ通す。
- (k) 1人の月の額が、明細の合計と同じ。注文1件・売上の一覧・分析の粗利も同じまま。
- (l) 1か月1,000件の発送で、月の一覧が2秒以内。問い合わせの回数が、10件と1,000件で同じ。

## 8. 禁止

- 設計と違う作りが要る時は、直さずに停止して `NEEDS_DECISION:` で終える。行番号の違いは記録して続ける。
- 見張りに止められたら、言い換えや別の道具で通さない。停止して `BLOCKED:` で終える。
- 移行を書かない。列を足さない。権限の行を足す SQL も書かない。返金と返送の表は読まない・書かない。
- 今ある2つの受け口（`order_commissions`・`tenant_commission_settings`）は消さない・直さない。画面は作らない。
- PR を作らない。本番に接続しない。台帳（active-work.d）を commit しない。
- Bash に psql の語を書かない。ファイルの作成と変更は Read・Edit・Write だけで行う。1つの発言は600文字以内。

## 9. 手順

手順1 §2 から §7 を作る。計算・担当の記録・受け口の順に、区切りごとに commit する。

手順2 サーバー側の試験（PostgreSQL は依頼文の使い捨ての DB を使う）
    cd backend && .venv/bin/python -m pytest tests/test_compensation_rules.py tests/test_tax_refund.py tests/test_compensation_pg.py tests/test_compensation_roles_pg.py -q --no-cov
    cd backend && .venv/bin/python -m pytest tests/test_order_sales_pg.py tests/test_order_flow_pg.py tests/test_order_costs_pg.py tests/test_order_financials.py tests/test_customer_conversion.py -q --no-cov
    cd backend && .venv/bin/python -m pytest tests/test_realtime_topics.py tests/test_permission_catalog.py tests/test_api_error_reason_sync.py tests/test_analytics.py -q --no-cov
    期待する出力: 失敗0件、PostgreSQL の試験が skipped でない

手順3 API の形を作り直す
    cd backend && ENVIRONMENT=test .venv/bin/python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd frontend && npm run generate:api-types
    cd frontend && npx tsc --noEmit
    期待する出力: 3つとも exit 0

手順4 §1 のファイルだけを commit する。文は Write でファイルに書き、1行目は `feat:` で始める。末尾は `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。

手順5 push
    cd "$(git rev-parse --show-toplevel)" && git push -u origin release/compensation-api
    期待する出力: 枝の名前は `release/compensation-api` のまま

## 10. 報告

受領確認: 最初に「カード3 を受領」と1行書く。最後に、変えたファイル・試験の数・直した今ある期待・カードと違った所を書き、最後の行を `DONE`・`BLOCKED:`・`NEEDS_DECISION:` のどれかにする。

END OF CARD
