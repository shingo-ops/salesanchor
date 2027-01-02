# 報酬ページの統合と粗利の定義そろえ — 設計

この文書は何か（1行）: 報酬を「発送した月に自動で数え、支払い済みを固定する」形へ作り替え、粗利の式を1か所にそろえる設計。

親: [報酬の仕様書](../../specs/management-center/compensation/README.md)　現在地: [docs/handoff/compensation-page/recon.md](./recon.md)
子: [card-1-db.md](./card-1-db.md)。カード2（粗利と費用）・カード3（報酬の計算と受け口）・カード4（画面）は、前のカードが本番に入った後の実物に合わせて、着手の直前にここへ足す。
状態: PO承認済みの方針（2027-01-01）。設計の審査は同じAIによる自己審査で、独立した審査ではない。
区分: 既存の延長・修正。関係するADR: ADR-021・ADR-104（本書で一部を改める）・ADR-105・ADR-1003・ADR-1008・ADR-1037・ADR-1091・ADR-1098・ADR-155・ADR-1102（新しく作る）。

## 1. あるべき姿

- 管理センターに「報酬」が1つあり、「報酬」と「報酬設定」の2つのタブを持つ。
- 発送を記録すると、人が何も押さなくても、その月の報酬に入る。
- 粗利は、取引が終わるまでの全費用を引いた額で、どの画面でも同じ額になる。

## 2. KGI（PO承認 2027-01-01「2」）

| # | ○になる条件 | 作るカード |
|---|---|---|
| 1 | 左のメニューから「報酬管理」がなくなり、管理センターに「報酬」が出る | 4 |
| 2 | 「報酬」と「報酬設定」の2つのタブがあり、黒い枠線が0か所になる | 4 |
| 3 | 選んだ月の報酬が1人1行で並び、スタッフ名・ロール・報酬額・支払い状況が出る | 3・4 |
| 4 | 行を押すと詳細のページが開き、注文ごとの内訳と担当者の直しができる | 3・4 |
| 5 | 報酬設定に6行が並び、固定金額・対象・％を変えられる | 3・4 |
| 6 | 発送を記録すると、ボタンを押さなくても、その月の報酬に入る | 2・3 |
| 7 | 見本の注文10件で、粗利と報酬が手計算と1円も違わない | 2・3 |
| 8 | 粗利を出すすべての画面で、同じ注文の粗利が同じ額になる | 2 |
| 9 | 送料や手数料が空のままでは次へ進めず、0を入れると進める | 2 |
| 10 | 支払い済みにした月の金額は、後から率や費用を変えても変わらない | 3 |
| 11 | 権限のない人には自分の報酬だけが見え、設定を変えられない | 3・4 |
| 12 | 還付が自動で計算され、2つの切り替えで報酬の額が変わる | 3・4 |

## 3. KPI

- 費用の入力待ちの注文の数（報酬ページに出す）。目標は、支払い済みにする時に0件。
- 営業の担当者が未定の注文の数（報酬ページに出す）。目標は、支払い済みにする時に0件。

## 4. 技術の How

### 4-1. 粗利の式（正本は `backend/app/services/order_sales.py` の1か所）

請求の円 = floor((total_amount − tax_amount − duty_amount) × 発行時の為替)。円の請求書は為替を掛けない。空の税・関税は0。

粗利 = 請求の円 − 次の合計。円未満は、外貨を円に直す項目ごとに切り捨てる。

| 引く物 | 正本 | 空のとき |
|---|---|---|
| 仕入れ代金 | `order_item_allocations.subtotal`。税抜き印の仕入先は ×(100+税率)/100 | 粗利は出さない（今と同じ） |
| 仕入れ送料 | `order_purchase_details.purchase_shipping` | 入力待ち `purchase_shipping` |
| 決済手数料 | `invoices.payment_fee`（請求書の通貨） | 入力待ち `payment_fee` |
| 発送送料 | `order_shipping_details.confirmed_shipping_fee`、無ければ `est_shipping_fee` | 入力待ち `shipping_fee` |
| その他の費用 | `order_financials` の wise・両替・外注・梱包・広告・返金・返送料 | 0円 |
| 発送・仕入れ・トラブルの報酬 | 下の4-3。固定の分と、売上が基準の％の分 | 0円 |

- 粗利が基準の％の分は、粗利を決めた後に出るので引かない（引くと循環する）。営業と受注の報酬も引かない。
- 発送送料の通貨: 見込み（est）は円として扱う（表に通貨の列が無いため。入力欄に「円」と書く）。確定は `confirmed_currency`。円はそのまま、請求書と同じ通貨は発行時の為替、USD は `invoices.exchange_rate_usd` があれば使う。確定を円に直せない時は見込みを使い、それも無ければ入力待ち（人が円で入れれば進めるようにするため）。
- 入力待ちが1つでもあれば、粗利と粗利率は空にし、`missing_costs`（上の名前の並び）を返す。画面は「費用の入力待ち」と出す。
- 粗利率の分母は請求の円。発送前は今と同じく売上も粗利も空。
- 還付は粗利に入れない。4-4で別に出す。
- 請求書の無い古い注文は、今の `compute_derived` のまま。報酬の対象にしない。

設計側の判断: 返金と返送料は、今回は `order_financials` の今の欄だけを読む。4-2の新しい返金・返送の表は場所だけ作り、書くのも読むのも次回の画面と同時に始める。2か所を同時に読まない。

### 4-2. DB（カード1。構造だけ。値は書かない）

会社ごとの部屋:

| 表 | 変更 |
|---|---|
| `leads` | 列 `acquired_by_user_id`（→ `public.users(id)`、消えたら空） |
| `orders` | 列 `cancelled_at`・`trouble_resolved_at` TIMESTAMPTZ |
| `order_commissions` | `role` の CHECK に `sales_acquired`・`sales_current` を足す（張り替え）。列 `assigned_by`（→ users）・`assigned_at` |
| `order_purchase_details` | `purchase_shipping` の DEFAULT を外す |
| `tenant_commission_setting_versions`（新） | 設定の履歴。`effective_from` TIMESTAMPTZ・`rates` JSONB・`include_tax_refund` BOOLEAN DEFAULT TRUE・`created_by` |
| `tenant_supplier_tax_settings`（新） | 仕入先の印。`supplier_id`（→ `public.suppliers`、会社ごとに一意）・`price_excludes_tax`・`partial_refund`（どちらも DEFAULT FALSE）・`updated_by` |
| `commission_payouts`（新） | 月×人の支払い。`user_id`・`period_month` DATE（1日だけ許す）・`total_amount` NUMERIC(14,0)・`paid_at`・`paid_by`・`UNIQUE(user_id, period_month)` |
| `commission_payout_lines`（新） | 固定した明細。`payout_id`・`order_id`・`role`・`basis`・`basis_amount`・`rate`・`fixed_amount`・`amount`・`UNIQUE(order_id, role)`（同じ仕事を2回払わない） |
| `order_refunds`（新） | 返金。`order_id`・`order_item_id`（空＝注文全体）・`quantity`・`amount_jpy`・`refunded_on`・`reason_code`（ADR-105 の5つ＋その他）・`reason_note`・`created_by` |
| `order_return_shipments`（新） | 返送。`order_id`・`carrier`・`tracking_number`・`return_fee_jpy`・`label_file_id`・`customs_invoice_file_id`・`created_by` |
| `order_return_shipment_items`（新） | 返送した商品。`return_shipment_id`・`order_item_id`・`quantity` |

全社共通: `public.tenant_settings` に `receives_tax_refund` BOOLEAN NOT NULL DEFAULT TRUE。

- 新しい表は全部、行の見え方の守り（tenant_id で分ける）を付ける。
- 支払いの取り消しは行を消す。監査記録に前の額を残す。
- 返金の方法（ADR-105 §3）と対応方法（同 §2）の列は、次回の画面と同時に足す。選択肢を画面の設計で決めてから守りを付けるため。在庫への戻し方（同 §4）は今ある `order_item_returns` に置くので、新しい列は作らない。
- 返金と返送の商品が同じ注文の物かは、DBでは守らない。次回の受け口で確かめる。
- 旧 `tenant_commission_settings` と、`order_commissions` の金額の列は残す。読むのも書くのもやめる。

### 4-3. 報酬の計算（カード3。保存せず、読む時に計算する）

`rates` の形（6行ぶん。DBは値で持ち、画面で％にする）:
`{"sales_acquired":{"fixed":0,"basis":"gross","rate":"0.10"}, "sales_current":{同じ}, "order":{"fixed":0,"basis":"gross","rate":"0"}, "purchase":{"fixed":100,"basis":"gross","rate":"0"}, "ship":{"fixed":200,…}, "trouble":{"fixed":500,…}}`

- 1行の報酬 = 固定 + floor(基準額 × 率)。基準額は `sales`＝請求の円、`gross`＝粗利＋還付（4-4の両方がONのとき）。基準額がマイナスなら％の分は0円。
- 使う設定は、発送した時刻に有効だった最新の行。最初の行より前に発送した注文は対象外。
- 発送した月は `orders.shipped_at` の日本時間の月。トラブルの行は、発送と解決の遅い方の月。解決の時刻は `orders.trouble_resolved_at`（解決のたびに今の時刻を書く）。担当を後で直しても月は動かない。
- 発送前にキャンセルした注文は、`orders.cancelled_at` の月に、仕入れ（確定済みのとき）とトラブル（行があるとき）の固定の分だけを数える。使う設定はキャンセルした時刻のもの。
- `is_employee` の人は全部0円（今と同じ）。粗利から引く時も0円。
- 粗利が入力待ちの注文は、固定の分も含めて「入力待ち」とし、その注文に担当がいる人の月は支払い済みにできない。
- 支払い済みの明細にある「注文×役」は、ほかの月では数えない（後でトラブルを解決し直しても二重に払わない）。
- 仕入先の印・還付を受けるか・`is_employee` は履歴を持たない。事実の直しとして扱い、変えると未払いの月は過去の分も計算し直す。支払い済みの月は動かない。
- キャンセルした注文は `counted_order_condition` で除かれる。キャンセルした月の報酬は、別の読み方で数える。
- 率に人ごとの上書きは無い。後で足すときは、`rates` の横に人の表を置き「ロール＜人」で重ねる。

担当の自動記録（`order_commissions` の行。すでに人が入っていれば上書きしない。例外は trouble だけで、解決のたびに書き直す。ただし、人が直した trouble と、支払い済みの明細にある trouble は書き直さない）:

| 役 | いつ | 誰 |
|---|---|---|
| order | 請求書から注文ができた時 | 請求書を発行した人 |
| purchase | 仕入れを確定した時 | 押した人。確定を取り消したら空に戻す |
| ship | 発送を記録した時 | 押した人 |
| trouble | トラブルを解決した時 | 押した人（毎回、最後に解決した人。人が直した後は替えない） |
| sales_acquired | 発送を記録した時 | `leads.acquired_by_user_id` |
| sales_current | 発送を記録した時 | `COALESCE(companies.sales_rep_id, leads.assigned_to)` |

- `leads.acquired_by_user_id` は `promote_lead_if_customer` の1か所で書く。値は切り替えの時の `COALESCE(companies.sales_rep_id, leads.assigned_to)`。空の時だけ書く。
- 営業が未定のときは行を空の人で作り、報酬ページの「営業の担当者が未定」に出す。人が選ぶと注文に書く。獲得はリードの獲得者が空ならそこにも書く。今の担当は、会社の担当が空ならそこにも書く。
- 直しは `PUT /compensation/orders/{id}/roles/{role}`。直した人と時刻を残す。次のどちらかなら409で断り、先に未払いへ戻すよう知らせる。①その注文のどれかの役が支払い済みの明細にある（発送・仕入れ・トラブルの担当は粗利を通してほかの役の報酬にも効くため、役で分けずに注文まるごと止める）。②直した先の人の、その報酬が入る月が支払い済み。「未定」から人を選ぶ時も②で断る。②が無いと、直した先の人に払われないまま気づけない。

受け口（新しいルーター compensation。旧 `backend/app/routers/order_commissions.py`・`backend/app/routers/tenant_commission_settings.py` は画面を替えた後に消す）:

| 受け口 | 中身 | 権限 |
|---|---|---|
| `GET /compensation/monthly?month=YYYY-MM` | 1人1行・入力待ちの注文・担当が未定の注文 | `compensation.manage` は全員分。無い人は自分の行だけ |
| `GET /compensation/monthly/{user_id}?month=` | 注文ごとの内訳 | 同じ。他人の分は403 |
| `PUT /compensation/monthly/{user_id}/payout` | 支払い済みにする／未払いに戻す | manage |
| `GET /compensation/settings` | 今の設定・履歴・仕入先の一覧・2つの切り替え | manage |
| `POST /compensation/settings` | 新しい版を足す | manage |
| `PUT /compensation/suppliers/{supplier_id}` | 仕入先の印 | manage |
| `PUT /compensation/tax-refund` | 還付を受けるか | テナントのオーナー |
| `PUT /compensation/orders/{id}/roles/{role}` | 担当の直し | manage |

- 受注の％の初期値は0。今の初期値10%は使わない（PO決定）。会社は画面で変えられる。
- 内訳の基準額（粗利・売上）は、`compensation.manage` か `orders.view_cost` を持つ人にだけ返す。どちらも無い人の自分の内訳では空で返し、報酬額だけを見せる。
- 支払い済みにできるのは、終わった月で、入力待ち0件・営業の未定0件のときだけ。同じ取引の中で明細を書き、以後その人のその月は固定した額だけを読む。
- 支払い済みの後に返金が出た時の差し引きは、返金の画面と同時（次回）。今回は、支払い済みの額が動かないことだけを守る。
- 新しい権限は `compensation.manage` の1つ。行は1回だけのデータの変更で足す（手順書は、着手の時にこのフォルダの下に作る）。

### 4-4. 還付（カード3）

- 対象は仕入れ代金だけ。仕入れ送料は入れない（少なめに出る）。
- 税込みの仕入先: 払い × 税率 ÷ (100+税率)。税抜きの仕入先: 払い × 税率 ÷ 100。税率は `load_tax_row` で仕入れ日（`confirmed_at` の日本時間）のものを読む。
- 「一部だけ戻る」印の仕入先は、仕入れ日の割合を掛ける。2023-10-01から80%、2026-10-01から70%、2028-10-01から50%、2030-10-01から30%、2031-10-01から0%。2023-09-30以前は100%。
- 割合の出典は国税庁の令和8年度改正の資料と、民間の解説。30%と0%の期間は民間の解説だけで確かめた。法律の値なので、コードの1か所に表で置く。
- 注文ごとに合計してから1回だけ円未満を切り捨てる。
- 会社が還付を受けないとき（`receives_tax_refund` がOFF）は0円。報酬に入れるかは設定の版の `include_tax_refund`。

### 4-5. 費用の必須化（カード2）

| 操作 | 必須の入力 | 書き先 |
|---|---|---|
| 入金の登録（手） | `payment_fee`（請求書の通貨・0以上） | `invoices.payment_fee` |
| 仕入れの確定 | `purchase_shipping`（円・0以上） | `order_purchase_details.purchase_shipping` |
| 発送の記録 | `shipping_fee`（円・0以上）。確定送料がすでにあれば不要 | `order_shipping_details.est_shipping_fee` |

- 空なら422で断る。0は通す。PayPal の自動の入金は今のまま。手数料の通貨が請求書と違えば空にする。FedEx で金額が無ければ0でなく空にする。
- 後から直す受け口 `GET・PATCH /orders/{id}/costs` を1つ作る。3つの正本へ書く。支払い済みの明細にある注文でも直せるが、固定した報酬は動かない。
- 請求書から作った注文では、一度入れた仕入れ送料と発送の送料を空に戻せない（仕入情報・発送情報の直しと、仕入情報の削除を409で断る）。0は通す。この守りはカード3で入れる。
- `OrderFinancialPanel` から、二重になる欄（PayPal手数料・仕入れ送料・還付・報酬の基準額）を外し、3つの費用の欄を足す。請求書の無い注文は今のまま。
- 仕入れ調整の小窓の「見込み利益」は「請求と仕入れの差額」に変える。

### 4-6. 画面（カード4）

- `/management-center/compensation`（報酬・報酬設定の2タブ、`?tab=settings`）、`/management-center/compensation/:userId?month=`（詳細）。旧 `/commissions`・`/commission-settings`・`/management-center/commission` は転送する。
- 金型だけで作る: `PageLayout`・`Tabs`・`DataTable`・`SectionCard`・`Select`・`TextField`・`Button`・`Badge`。金型に黒い枠は無いので、金型は変えない。
- 自分の分だけの人にも管理センターの「報酬」を見せる。「報酬設定」のタブは manage の人だけ。

## 5. 弊害とトレードオフ

| 弊害 | 対処 |
|---|---|
| 発送済みの注文も、費用が空なら粗利が「入力待ち」に変わる | 後から直す受け口を同じPRで出す。完了報告でPOに伝える |
| 今ある仕入れ送料の0円は、入れ忘れと本当の0円を見分けられない（列の既定値が0だったため） | 今ある0円は「入力済みの0円」として計算する。違う注文は後から直す受け口で直せる。既定値はカード1で外すので、これからの行は見分けられる。完了報告でPOに伝える |
| 読むたびに計算するので、注文が多い月は重い | 月で絞ってから読む。1か月1,000件の試験で2秒以内を見る |
| 旧の列と表が残る | 読み書きをやめたことを表の説明に書く。削除はPO本人のGOが要るので別の作業 |
| 還付は税額の見込みで、申告の額ではない | 画面に「見込み」と書く |
| 返品で在庫へ戻した注文は、画面の粗利と報酬の元の粗利がずれる（KGI 8 の例外）。画面は `load_sale_adjustments` の分を足し、報酬（`backend/app/services/compensation.py:241`）は `load_order_sales` だけを読むため | 報酬から返金を引く作業（`docs/handoff/order-returns/design.md` の D19）で、どの月に入れるかを決めて合わせる。完了報告でPOに伝える |
| 注文の担当に記録がある人は、スタッフの名簿から削除できなくなる（409） | 消すと社員かどうかの印も消え、未払いの額が変わるため。辞めた人は削除の代わりに状態を `inactive` にする。完了報告でPOに伝える |

戻し方: カード2〜4はPRの取り消しで戻る。カード1の列と表は残しても動きに影響しない。

## 6. 外部・過去事例の参照と我々への応用

外部の事例は該当なし。式と月の数え方はPOの決定で決まり、他社の事例は成功の証明にならないため。

## 7. 受入基準と検証方法

| 基準 | 検証方法 |
|---|---|
| KGI 7・8 | 本物のPostgreSQLの試験で、見本10件の手計算の表と全項目を照合。売上管理・分析・ゴールの3つの受け口の粗利が同じ額 |
| KGI 6・9・10・11・12 | 同じく本物のPostgreSQLの試験。切り替え2つは4通りすべて |
| KGI 1〜5 | 画面の試験と、本番の tenant_001 の目視 |
| 会社の分離 | 別の会社の行が見えない試験を、新しい表ぜんぶに付ける |
| 表の守りとの整合 | CHECK・UNIQUE を、書き込みの道ぜんぶで1回ずつ通す |

## 8. 維持の仕組み

守り手: backend/tests/test_order_sales_pg.py

| 守る物 | 守り手 |
|---|---|
| 粗利の式が1つ | `backend/tests/test_order_sales_pg.py` に、3つの受け口の一致の試験を足す |
| 空の費用を0円と数えない | `backend/tests/test_order_flow_pg.py` に、空で422・0で通る試験を足す |
| 権限の欠け | `backend/tests/test_permission_catalog.py` |
| 新しい会社にも同じ表 | `backend/tests/test_tenant_schema_helpers.py`・`scripts/lint_tenant_schema.py` |
| 画面の金型 | `.github/workflows` のデザイントークンと金型の確かめ（ADR-067・ADR-144） |

## 9. 接触面

| 面 | 影響 |
|---|---|
| DB | 4-2のとおり。AI用の見せ物（`migrations/20261024_100300_create_ai_cloud_views.sql`）の分類も足す |
| API | 入金・仕入れ確定・発送の本文に必須が増える。画面と同じPRで出す |
| 画面 | 報酬・売上管理・受注・請求書の詳細・サイドメニュー |
| 権限 | `compensation.manage` を足す。旧画面の `orders.view` での表示はなくなる |
| 外部との連携 | PayPal の手数料の通貨、FedEx の金額なし |
| 運用 | スマホ幅の画面は金型の動きに任せる。受信箱・予定には触れない |

## 10. 出す順番と危ない操作

1. 文書 → 2. カード1（DB）→ 3. カード2（粗利と費用。画面つき）→ 4. カード3（API）→ 5. 権限の行の追加 → 6. カード4（画面）→ 7. tenant_001 で12条件を確認。

| 操作 | 戻せるか | 止まる時間 | 影響する利用者 |
|---|---|---|---|
| 移行（列・表・CHECKの張り替え） | 列は残しても無害。CHECKは広げるだけ | 1秒以内のロック待ち（ADR-1037） | なし |
| 権限の行を1つ足す | 戻しのSQLあり | なし | オーナーとシステム管理者 |

次回以降: 返金と返送の入力画面と差し引き（返金の方法・対応方法の列を含む）、人ごとの設定、時給、リードと商談の件数単価。
