# design — 在庫表で「同じ物」を条件で1行にまとめる（自社在庫も候補）

- 状態: PO 承認済み（2026-12-28 PO「1」= §9 A〜J をそのまま決定・3便で本番まで進める）。設計審査は §12。
- 現状の事実: recon.md（同じフォルダ）。番号は recon の節。
- 発行名義: POの委任に基づくClaude Opus（ccopusgo）。

## 1. 目的と成功条件（KGI）

PO の依頼（2026-12-28）: 同じ状態の同じ商品が複数並ぶのを、カスタム条件で「一番安い仕入元だけ」「最安との差が○円以内で在庫が一番多い仕入元だけ」などに1行にしたい。自社在庫が条件に当たらないときも、自社在庫を出すか出さないかを選べるようにしたい。

| # | 成功条件（PO が画面で○×を付けられる形） |
|---|---|
| K1 | カスタム条件の編集画面に「同じ物をまとめる」の欄があり、選び方（まとめない／一番安い／値段の差○円以内で在庫が一番多い）・値段の差（円）・在庫の差（個）・自社在庫を別の行で出すか、を保存できる |
| K2 | 「一番安い」の条件を選ぶと、同じ物（§3）は在庫表で1行だけになり、その行は同じ物の中で一番安い |
| K3 | 「値段の差○円以内で在庫が一番多い」の条件を選ぶと、最安との差が○円以内で、在庫が最安より○個以上多い行のうち在庫が一番多い行が残る。当てはまる行が無ければ最安が残る |
| K4 | 単位かセット数が違う行は別の物として残る（例: RRRカードの1枚売りと束売りが両方残る） |
| K5 | 自社在庫の登録画面・一覧・取り込み表に「単位」「セットの数」がある。同じ商品・状態でも単位かセット数が違えば別の行で登録できる |
| K6 | 販売の状態が「有効」で売れる数が1以上の自社在庫が、在庫表に「自社在庫」として出る |
| K7 | まとめる条件で自社在庫が選ばれなかったとき、「別の行で出す」なら自社在庫の行も出て、「出さない」なら出ない |
| K8 | カスタム条件を選んでいないとき、在庫表の行は今と同じ（自社在庫の行が足されることを除く） |
| K9 | 最安・在庫最多の印は §3 の同じ物の中で比べる（1枚売りと束売りを比べない） |

## 2. 対象と対象外

- 対象: アプリの在庫表（GET /inventory と InventoryPage）、カスタム条件（保存の形と編集画面）、自社在庫（表の列・索引・登録画面・一覧・CSV）。
- 対象外:
  - GAS 在庫一覧（配信行 distribution_rows_parts は変えない。カスタム条件も自社在庫も GAS には無い。§9-H）。
  - 見積の下書きの選び方 public.inventory_aggregation_rules（変えない）。
  - 単位をそろえる仕組み（別セッション release/unit-unify-inventory-shaping）。
  - 会社の設定の使われていない3つの設定（tenant_settings.inventory_agg_filter ほか）の削除は次の便（§9-J）。
  - ADR-095 付録1-1（1注文で複数提供元から引くときの価格）は別の話。今回は決めない。

## 3. 決めたこと（PO の決定 2026-12-28）

- 「同じ物」= 商品・状態・在庫か予約か・セットの数・単位 の5つが全部同じ（PO「1」）。
- まとめる決まりはカスタム条件ごとに持つ。値段の差（円）と在庫の差（個）も条件として登録して切り替える（PO の文）。
- 自社在庫もまとめる候補に入れる（PO「1」）。単価は仕入れた値段として扱う（PO「1」）。
- セットは別物（PO の文）。単位が違えば別物（PO「1」）。
- 自社在庫に単位とセットの数の欄を足す（PO「1」・登録イメージを確認済み）。

## 4. 保存の形（DB・SSOT）

### 4-1. まとめる決まり（カスタム条件の JSON に足す）

public.tenant_settings.inventory_custom_conditions の各要素（backend/app/schemas/inventory_settings.py:11-37）に4項目を足す。列は増やさない（JSONB の中身の型を pydantic で守る）。

| 項目 | 型 | 既定 | 意味 |
|---|---|---|---|
| collapse_method | "none" \| "cheapest" \| "balanced" | "none" | まとめない／一番安い／値段の差○円以内で在庫が一番多い |
| collapse_price_diff | int 0〜10,000,000 | 0 | 値段の差（円）。balanced のときだけ使う |
| collapse_qty_diff | int 0〜1,000,000 | 0 | 在庫の差（個）。0 は「在庫の差の条件なし」（在庫が最安より多ければよい） |
| collapse_show_own | bool | true | 自社在庫が選ばれなかったとき、自社在庫を別の行で出す |

- 既存の保存済み条件は項目が無い → 既定値で読む（まとめない）。書き換えの移行は不要。
- 「何か1つは条件を入れる」検査（inventory_settings.py:35）に collapse_method != "none" も数える。

### 4-2. 自社在庫の単位とセットの数（各会社の部屋の own_inventory）

- 列を足す: unit text NULL（public.line_units.canonical の名前。空は単位なし）、bundle_size integer NULL（2 以上。空は1つ売り）。CHECK (bundle_size IS NULL OR bundle_size >= 2)。
- 単位は書き込むときにサーバーが public.line_units と照合する（状態と同じ形・ADR-099 追記 2026-12-23）。自社在庫用の単位の一覧は作らない。
- 一意の索引を (tenant_id, product_id, condition, unit, bundle_size) NULLS NOT DISTINCT に張り替える（migrations で新しい索引を作ってから古い索引を消す。backend/app/services/tenant.py:1230-1232 の新しい部屋の DDL も同じにする）。
- ADR-099 に追記: 自社在庫の1行は「会社×商品×状態×単位×セット数」で1つ。

## 5. 在庫表の計算（GET /inventory）

backend/app/routers/inventory_offers.py:283-347 の1文の中で行う（動的ビュー・ADR-099 §4。保存しない）。

1. rows_x（:300-303）に自社在庫の行を UNION ALL で足す（rows_own）。配信行の定義 distribution_rows_parts は変えない（GAS に出さない）。
   - 出す自社在庫: status='active' かつ available_qty >= 1。
   - 列の当て方: product_id・condition・unit_canonical=unit・bundle_size・price_num=unit_price・qty_num=available_qty・status='In Stock'・note_ja=note_ja・posted_ts=updated_at・provider=NULL・supplier_id=NULL・source='own'（新しい列。配信行は 'supplier'）・row_key='own:<id>'・japanese_title は配信行と同じ式でセット数の呼び名を付ける（tcg_distribution_svc.py:265-276 の式を関数にして両方で使う）。
   - 値段が空の自社在庫は「一番安い」「差○円以内」の候補にしない（行は collapse_show_own に従う）。
2. rows_f（:307）の絞り込みは今のまま両方の行に掛ける。提供者の絞り込み（:217-221）は、候補に「自社在庫」（値 own）を足し、仕入元を選んでいて自社在庫を選んでいないときは自社在庫を出さない。仕入元の非表示（:223-227）は自社在庫に効かない。
3. 新しい段 rows_c（rows_f と rows_pg の間）でまとめる。collapse_method='none' または条件未選択なら rows_c = rows_f。
   - まとまり: PARTITION BY product_id, condition, status, COALESCE(bundle_size,0), COALESCE(unit_canonical,'')
   - 安い順: price_num ASC, qty_num DESC NULLS LAST, 自社在庫を先, provider ASC, row_key ASC（同点の扱い §9-D）
   - cheapest: 安い順の先頭1行。
   - balanced: 「price_num − 最安 ≦ collapse_price_diff かつ COALESCE(qty_num,0) − COALESCE(最安のqty,0) ≧ collapse_qty_diff かつ COALESCE(qty_num,0) > COALESCE(最安のqty,0)」の行があれば、在庫の多い順（qty DESC, price ASC, 自社在庫を先, provider, row_key）の先頭。無ければ最安。backend/app/services/inventory_aggregation.py:263-304 と同じ判定（数量が空は0として比べる）。
   - 自社在庫が選ばれず collapse_show_own=true なら、その自社在庫の行も残す。
4. 総数（:332）・ページ（:322-325）・印は rows_c から。印のまとまりも §3 の5つ（:310-321 の PARTITION を差し替え）。
5. 受け口に問い合わせ値を足す: collapse（none|cheapest|balanced）・collapse_price_diff・collapse_qty_diff・collapse_show_own。画面はカスタム条件を選んだときに渡し、ほかの絞り込みを足しても保つ（#6000 の「カスタム条件＋足した条件」）。
6. 行の型: InventoryRow.supplier_id を int | None に、source（"supplier"|"own"）を足す。frontend の api 型は生成し直す。原文タブ（extraction_item_ids）は自社在庫では空で、開く導線を出さない。

## 6. 画面（デザイントークン・金型だけ・i18n）

- カスタム条件の編集（frontend/src/pages/inventory/InventoryConditionForm.tsx）: 既存の Card variant="container" の並びに「同じ物をまとめる」Card を1つ足す。中身は既存の金型（Select・TextField・Checkbox 相当の既存部品）だけ。値段の差・在庫の差は balanced のときだけ出す。概要（InventoryConditionSummary）にも1行出す。
- 在庫表: 提供者の欄に自社在庫は「自社在庫」（i18n キー）。提供者の絞り込み候補にも「自社在庫」。
- 自社在庫の登録・編集（OwnInventoryFormFields.tsx）: 状態の下に「単位」Select（line_units の名簿・空を選べる）と「セットの数」TextField（空＝1つ売り）。一覧に2列。
- CSV: own_inventory_svc.py:39-42 の列に unit・bundle_size を condition の後ろに足す。古い列の表（2列なし）も読めるようにする（無ければ空として扱う）。取り込みの突き合わせの鍵も5つにする。
- 文言は ja.json / en.json の同じキー。直書き・色の直値は使わない（ADR-027・ADR-144）。

## 7. 受け入れ基準と検証方法

| 基準 | 検証方法 |
|---|---|
| K1 保存できる | pytest: 4項目の保存・既定・範囲外 422。vitest: 編集画面の欄の出し分けと保存の送信値 |
| K2 一番安いで1行 | pytest（本物 PostgreSQL）: 同じ物3行（値段違い）→1行・最安。本番: 試しの条件で MEGA 30th Box の行が1行（試しの条件はあとで消す） |
| K3 差○円以内 | pytest: inventory_aggregation._pick_best_offer と同じ入力で同じ行が選ばれる表（10通り以上、数量空を含む） |
| K4 単位・セット違いは残る | pytest: 同じ商品・状態で単位違い・セット数違いが別に残る |
| K5 自社在庫の2欄 | pytest: 単位の照合・一意の索引（5つ）・CSV の新旧の列。vitest: 登録画面と一覧 |
| K6 自社在庫が出る | pytest: active かつ売れる数≧1 だけ出る。inactive・sold_out・0 は出ない |
| K7 別の行で出す | pytest: collapse_show_own の真偽で自社在庫の行の有無 |
| K8 条件なしは今と同じ | pytest: 条件なしの応答が自社在庫の行を除いて変更前と同じ（既存の在庫表の試験が全部通る） |
| K9 印 | pytest: 1枚売りと束売りで印が別に付く |
| GAS は変わらない | pytest: distribution_rows_parts の SQL 文字列が変更前と同じ（既存試験）・GAS 配信の受け口の試験が通る |
| 移行の安全 | 本物 PostgreSQL で up→down→up。本番の自社在庫は0行（2026-12-28）なので値の書き換えは無い |

## 8. 弊害と対処

- 在庫表の1文がさらに重くなる → rows_c は窓関数1段。自社在庫は会社の部屋の表で行数が少ない。反映前後で GET /inventory の応答時間を本番で3回ずつ測る（基準値を先に取る）。
- 自社在庫の索引の張り替え → 新しい索引を先に作り、古い索引を後で消す。ロック待ち1秒（ADR-1037）の決まりに従う。
- 既存の保存済み条件 → 項目が無ければまとめないで読むので、見た目は変わらない。
- supplier_id が空の行が増える → 画面の提供者の表示・並び替え（:125 provider）・行の開閉の試験で空を扱う。

## 9. PO に一括で確かめたこと（2026-12-28 PO「1」で全部決定）

- A. カスタム条件の編集画面に「同じ物をまとめる」の欄を足す（§6・イメージのページ）。
- B. 絞り込み（値段・数量・状態・提供者・検索）に合う行の中から1行を選ぶ（#6000 の「カスタム条件＋足した条件に合うもの」と同じ考え）。
- C. 選び方の中身は、見積の下書きで使っている今の選び方と同じ（§5-3）。値段が空の行は候補にしない。数量が空の行は0として比べる。
- D. 値段も在庫も同じときは自社在庫を先に選ぶ（ADR-099 の表で自社在庫は「発注不要」、仕入元は「取り寄せが走る」）。仕入元同士は仕入元名の順。
- E. 在庫表に出る自社在庫は「有効」かつ売れる数が1以上。提供者の欄は「自社在庫」。提供日の欄は自社在庫を最後に直した日時。
- F. 提供者の絞り込みに「自社在庫」を足す。仕入元を選んで自社在庫を選ばないときは自社在庫を出さない。
- G. カスタム条件を選んでいないときは、まとめない（ADR-099 §5 の既定「①なし」）。自社在庫の行は出る。
- H. GAS 在庫一覧は変えない（カスタム条件も自社在庫も GAS には無いため）。
- I. 最安・在庫最多の印も同じ5つの中で比べる。
- J. 会社の設定画面にある、使われていない「集計フィルタ」の3つの設定は、次の便で消す（このあと別に確かめる）。

## 10. 分け方と順番・戻し方

| 便 | 中身 | 危険な道 | 戻し方 |
|---|---|---|---|
| 便1 | 自社在庫の単位・セット数（migration・tenant.py DDL・受け口・CSV・登録画面・一覧）・ADR-099 追記 | migrations/ あり → 委任 GO | down の migration（索引を戻して列を消す。本番0行） |
| 便2 | 在庫表に自社在庫の行・提供者の候補・行の型 | なし | PR を戻す |
| 便3 | カスタム条件の4項目・まとめる段 rows_c・印の5つ・編集画面 | なし | PR を戻す（保存済みの4項目は無視されるだけ） |

各便: 実装はクラウドの Sonnet → Opus の審査役 APPROVE → 全チェック緑 → 確認済みのコメント → 合流 → 本番反映 → 本番で受け入れ基準を確かめる。

## 11. 外部・過去事例の参照と我々への応用

- 過去事例（社内）: 見積の下書きの選び方 inventory_aggregation.py:263-304 を同じ判定で使う（判定を2つ作らない）。own-inventory-menu（docs/handoff/own-inventory-menu/design.md）で「状態は正本の名簿で照合・自社用の一覧を作らない」を決めた形を単位にも使う。
- 外部事例: 比較サイトの「最安値のみ表示」は一般的な形だが、数値の根拠になる公開事例は今回の判断に使わない（判断は社内の実データ §recon-2 で行った）。該当事例を探さない理由: 選び方は PO が具体的に指定し、既存の社内実装と同じ判定にするため。

## 維持の仕組み

- 判定の正本は1つ: SQL の rows_c と Python の _pick_best_offer が同じ結果になる表の試験（K3）を CI で常に回す。
- 単位がそろったら（別セッション）、同じ物が自然に1行にまとまる。この設計の変更は要らない。
- ADR-099 に「集計フィルタはカスタム条件ごと」「自社在庫の1行の鍵」を追記する（便1・便3）。

## 12. 設計審査

- 未実施（PO の §9 の確認のあと、クラウドで審査する）。
