---
mode: handoff
---

# カード 便2-UI — 仕入れ中ページで仕入元を確定し、発送・トラブル・キャンセルまで進める（画面）

- 枝: `release/invoice-order-link-bin2-ui`（main から新しく作る）
- 設計（先に全部読む）: `docs/handoff/invoice-order-link/design.md` の §3-4、§4（D3〜D8・D10・D12〜D18・D28〜D31・D37・D39・D40・D45・D46・D53・D54・D60）、§4-2、§4-3、§4-4、§6 の K5・K8〜K11
- 目的: 担当者が受注管理で、商品ごとに仕入元・数量・払いを決めて確定し、見込み利益を見て、発送までを記録できるようにする。注文を手で作る画面は無くす。
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 始める条件: 便2-API（カード A・B・b2・b3・b4・C・C2）が本番に入っていること。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる。
- この便の範囲: 画面だけ。返品の検品の画面は便4。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける。どれもこのカードに入れた。

「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。行番号のずれは関数名で探し、記録して続ける。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル（`frontend/src/` の下） | すること |
|---|---|
| `pages/orders/OrdersPage.tsx`・`OrdersTable.tsx`・`OrdersFormModal.tsx`・`useOrdersState.ts`・`orders.types.ts`・`OrdersFilterBar.tsx` | 新規登録と削除を外し、状態だけを読み、新しい操作を出す |
| `pages/orders/OrderSourcingModal.tsx`（新規）と story・試験 | 仕入れ中ページ。仕入元・数量・払いの入力と確定 |
| `pages/orders/orderSourcing.ts`（新規）と試験 | 小計・見込み利益・送る形を決める関数（画面の部品を持たない） |
| `pages/orders/useOrderSourcing.ts`（新規） | 割り当て・候補・仕入元の名簿を読み、保存する |
| `pages/orders/OrderActionModals.tsx`（新規）と試験 | 発送の記録・トラブル・トラブル解除・キャンセルの確認 |
| `pages/orders/` の CSS（今あるファイル。無ければ `OrderSourcingModal.css` を新しく作る） | 並びと余白。値は `tokens.css` の変数だけ |
| `components/PurchaseDetailPanel.tsx` と story | 請求書から作った注文で、決まる項目を外す |
| `components/OrderFinancialPanel.tsx` と story、`pages/sales/SalesPage.tsx` | 請求書から作った注文で、売上と仕入れの金額を読み取り専用にする。売上の一覧に「お金の状態」の列（入金待ち・前受金・売掛金・売上）と、入金日・発送を記録した日・今の残高3つを出す。値はサーバーの `sales_state`・`paid_at`・`shipped_at`・`*_total` をそのまま使い、画面で計算しない。状態の札は今ある金型を使う |
| `pages/inventory/InventorySettingsPanel.tsx` と試験 | 取り置きのタイミングの設定 |
| `pages/inventory/OwnInventoryPage.tsx`・`features/inventory/OwnInventoryRowPane.tsx` と試験 | 取り置きの内訳と、手で戻せる数の上限 |
| `pages/quote-create/LineItemSources.tsx` | 使い回す関数の輸出を足すだけ。動きは変えない |
| `lib/apiErrorReason.ts`・`lib/api.ts` と試験 | 在庫不足の返事を文にする |
| `locales/ja.json`・`locales/en.json` | 文を足す・使わなくなった文を消す |
| `docs/handoff/invoice-order-link/report-bin2-ui.md`（新規。ここだけリポジトリ直下からの場所） | 報告の全文 |
| `components/OrderLeadButtonMigration.test.tsx`・`lib/query/batch3ePages.test.tsx`・`components/SharedButtonMigration.test.tsx` | 受注の画面が変わった分だけ直す |

## 2. 変更

### 2-1. 受注管理の一覧

- 「新規登録」のボタンと、注文の「削除」「支払済みにする」「未払いに戻す」「仕入れ確定（`mark-purchased-`）」のボタンを消す。呼んでいた関数と、使わなくなった文も消す。
- 画面で段階を計算している `orderPhase` を消す。段階の列と状態の列は1つにまとめ、`getStatusPresentation("order", o.status)` だけで札を出す。段階の計算のためだけに注文ごとに読んでいた問い合わせも消す。送り状の表示などほかの用途で読んでいる物は残し、残した物を報告に書く。
- 左の状態の絞り込みと件数は、今のまま `orders.status` と `/orders/group-counts` を読む。
- 列に請求書番号を足す。押すと `/invoices/{invoice_id}` を開く。請求書を見る権限 `invoices.view` が無い人には、ただの文字で出す。
- 支払い待ちの行には、請求書の発行からの日数ではなく、注文の作成日を今の列で出す。新しい計算を足さない。
- 状態がトラブルの行には、理由 `trouble_reason` を札の下に出す。
- 編集の窓は、メモだけにする（D68。直しは card-bin2-ui-c.md）。変えた項目だけを PATCH で送る。
- 注文が0件の時の文は「注文はまだありません。請求書を発行すると、ここに自動で並びます。」にする。

### 2-2. 状態ごとに出す操作

`reservation_timing` が空の注文（請求書から作っていない物）には、編集と、発送と仕入れの記録だけを出す。

| 状態 | 出す操作 | 要る権限 |
|---|---|---|
| 支払い待ち | 仕入元を決める（確定のボタンは出さない）・キャンセル | `orders.confirm_purchase`（無い人は「仕入元を見る」）・キャンセルは `orders.update` と `invoices.void` の両方 |
| 仕入れ中 | 仕入元を決める・トラブルにする・キャンセル | `orders.confirm_purchase`（無い人は「仕入元を見る」）・`orders.update` |
| 発送待ち | 仕入元を見る・確定を取り消す・送り状発行・発送を記録・トラブルにする・キャンセル | 確定の取り消しは `orders.confirm_purchase`、ほかは `orders.update` |
| 完了 | 仕入元を見る・トラブルにする | `orders.update` |
| トラブル | 仕入元を見る・トラブルを解除・キャンセル（発送前だけ。`shipped_at` が空かで決める） | `orders.update` |
| キャンセル | 仕入元を見る | `orders.view` |

- 支払い待ちの注文では、支払いは請求書の画面で記録する。行の請求書番号がその入口になる。
- 権限の無い操作は出さない。サーバーが断る時の文は、今ある共通の道で出す。
- 送り状発行の今の動きは変えない。

### 2-3. 仕入れ中ページ（`OrderSourcingModal`）

金型 `Modal` の `size="xl"` の中に作る。読むのは `GET /orders/{id}/allocations`。

商品ごとに1つのかたまりを出す。見出しは商品名・状態・単位。その下に「請求単価」「請求数」「請求（円）」と「見込み利益」。その下に仕入元の行を並べる。

| 列 | 中身 | 入力 |
|---|---|---|
| 仕入元 | 名前。無い時は `sourceName` の決まり（自社在庫・仕入元n） | 選ぶ |
| 払い（1つあたり・円） | 選んだ時は候補の値段が入る | 直せる |
| 数量 | 足した時は、足りない数が入る | 入れる |
| 小計 | 数量 × 払い | 自動 |
| 取り置き | 自社在庫の行だけ `reserved_qty`。`short_qty` が1以上なら「在庫不足 n」 | 自動 |

- 請求単価は請求書の通貨で出す。円でない時は、発行した時の為替を添える。`billed_jpy` が空の時は、請求（円）と見込み利益に、計算できない理由と次にすることを出す（文は card-bin2-ui-b.md）。
- 見込み利益は `billed_jpy − 小計の合計`。プラスは「▲」と金額を `--color-success`、マイナスは「▼」と金額を `--color-error`、0は印なし。色だけに頼らず、印と文字でも分かる形にする。払いが空の行が1つでもあれば「払いを入れると出ます」。
- 注記を1行出す:「見込み利益は「請求 − 小計」です。送料と手数料は引いていません。」
- 計算は `orderSourcing.ts` の関数1つだけで行う。入力中はこの関数、開いた直後と保存の後はサーバーの `subtotal`・`cost_jpy`・`profit_jpy` をそのまま出す。
- `orders.view_cost` が無い人には、払い・小計・見込み利益の欄を出さない。サーバーが空で返した値を0と書かない。払いの欄を出さない人が保存する時は、`unit_cost` を送らない。

仕入元の選び方:

- 「＋ 仕入元を追加」と「選び直す」で、候補の一覧を出す。候補は `GET /orders/{id}/items/{order_item_id}/candidates`。この一覧では仕入元名を必ず出す（D60）。
- 候補に無い相手は「一覧に無い仕入元を入れる」で入れる。`/suppliers/catalog` の名前から選ぶか、名前を打つ。払いも一緒に入れられる。
- 同じ候補を1つの商品に2度選べない。上限は `MAX_SOURCES`（20）。
- まとめの数が違う候補と、単位が違う候補は、選べない形で理由を添える。`lineItems.ts` の `isCompatible` を使う。
- 受注管理で名前を隠す会社では、保存済みの行は「仕入元1」「仕入元2」と出る。番号は商品ごとに、サーバーが返した並び順で振る。候補の一覧だけは名前が出る。

保存と確定:

- 「保存」は、変えた商品だけを `PUT /orders/{id}/items/{order_item_id}/allocations` で送る。行ごとに `id`（保存済み）・`row_id`（候補）・`manual`（手入力）のどれか1つと、`quantity`。払いは、直した行だけ `unit_cost` を付ける。
- 商品ごとに1つずつ順に送る。途中で断られたら、そこで止め、断られた商品の所に文を出す。保存できた商品は保存済みの表示に変える。
- 「仕入れを確定する」は、直していない変更が無く、全部の商品で数がそろい、払いが全部入っている時だけ押せる。押せない時は、足りない物を商品ごとに文で出す。
- `orders.view_cost` が無い人は払いが見えないので、払いの不足は画面で決めつけず、サーバーの返事 `order_allocation_cost_missing` の文を出す。
- 確定の返事の `warnings` は、窓の上に商品名と足りない数で出す。
- 支払い待ちでも、権限があれば仕入元を直して保存できる。確定は仕入れ中だけ。サーバーが保存を受けるのは支払い待ちと仕入れ中の2つ。ほかの状態では、入力欄を出さず文字で見せる。
- 直していない変更がある時に閉じようとしたら、画面の中で確かめる。ブラウザーの確認の窓は使わない。
- 409 `order_status_changed` の時は、読み直して新しい状態を出す。

### 2-4. 発送・トラブル・キャンセル

- 発送を記録: 追跡番号の欄。配送の表に入っている番号（`GET /orders/{id}/shipping` の `tracking_number`）を初めの値にする（D68）。空では押せない。`POST /orders/{id}/ship`。
- トラブルにする: 理由の欄（1〜1000字・必須）。`POST /orders/{id}/trouble`。
- トラブルを解除: 確かめの窓。`POST /orders/{id}/trouble/resolve`。
- 確定を取り消す: 確かめの窓。`POST /orders/{id}/purchase/unconfirm`。
- キャンセル: 確かめの窓。`POST /orders/{id}/cancel`。文は次のとおり。
  - 支払い待ち:「この注文と、もとの請求書を取り消します。取り置いた在庫は自動で戻ります。元には戻せません。」
  - 支払い後:「この注文を取り消します。取り置いた在庫は自動で戻ります。返金は自動では行いません。元には戻せません。」
- どれも、送っている間はボタンを押せない形にし、二重に送らない。終わったら `orders` と自社在庫の控えを読み直す。

### 2-5. 仕入れの記録と売上情報

- `PurchaseDetailPanel`: 請求書から作った注文では、仕入元名・金額・数量・合計・状態の欄と、確定のボタンを出さない。送る中身にも入れない。担当・取引番号・仕入れ日・URL・配送・送料・メモは残す。見分けは、呼ぶ側が注文の `reservation_timing` から決めて渡す。
- `PurchaseDetailPanel` で `orders.view_cost` が無い人には、仕入れ金額・合計・送料・送料込みの合計の欄と、削除のボタンを出さない。保存する中身にも金額の3項目を入れない（空で送ってもサーバーが 403 で断る。D66）。
- `OrderFinancialPanel`: 一覧の行の `amounts_from_invoice` が真なら、売上と仕入れの金額を読み取り専用の文字で出し、送る中身から外す。「この金額は請求書と仕入元から決まります。」を添える。
- 同じ注文では、仕入れの合計・粗利・粗利率・営業利益を画面で計算しない。サーバーの `cost_total`・`gross_profit`・`gross_profit_rate`・`operating_profit_with_tax_refund` をそのまま出す（今の `preview` は手数料も引くので、売上の一覧の粗利とずれる）。まだ売上情報の行が無い注文は4つとも「-」。手で作った注文の `preview` は今のまま。
- 金額が null の時は「-」。
- `OrderFinancialPanel` で、サーバーが null で返した金額は、人が欄を直していなければ送らない。今は空の欄を0として送るので、保存だけで元の値が0になり得る。0で返った項目と新規の登録の送り方は今のまま。

### 2-6. 取り置きのタイミングの設定

`ItemSourceSettingsSection` に、金型 `Select` を1つ足す。

| 値 | 文 |
|---|---|
| `on_issue` | 請求書を発行（最初の設定） |
| `on_payment` | 支払い受取 |
| `on_purchase` | 仕入れ確定 |
| `none` | 取り置きをしない |

- 名前は「自社在庫を取り置くタイミング」。説明は「変えた後にできた注文から使われます。今ある注文は変わりません。」
- 保存は、変えた項目 `reservation_timing` だけを送る。仕入元名の2つの設定は今のまま。

### 2-7. 自社在庫の取り置きの内訳

- 自社在庫の画面で、取り置きの数の所に「注文の分 n・手での分 n」を出す。`order_reserved_qty`・`manual_reserved_qty` を読む。画面で引き算しない。
- 「取り置き解除」の上限は手での分。手での分が0なら、この操作を出さず「注文の分は、受注管理で動かします。」を出す。
- 「発送」の上限は、手持ちから注文の分を引いた数。

### 2-8. 在庫不足の文

- サーバーの返事が辞書で、`code` が文字の時も、今の対応表を引く。
- `order_stock_short` で商品名・必要な数・残りの数がそろっている時は「{{product}} の自社在庫が足りません。必要 {{required}}・残り {{available}}。数を減らすか、ほかの仕入元を選んでください。」を出す。そろっていない時は、今ある `apiError.orderStockShort` を出す。
- 文字列だけの返事と、`code` の無い辞書の動きは変えない。

### 2-9. 決まり

- 文は全部 `t()`。`ja.json` と `en.json` に同じキーで入れる。失敗の文は「次にすること」まで書く。
- 入力と選択は今ある金型（`Select`・`TextField`・`Textarea`・`AsyncCombobox`・`Button`・`Badge`・`Callout`・`Modal`・`DataTable`・`Stack`）だけを使う。
- スマホの幅（375px）で、横にはみ出さず、払いと数量を入れられる形にする。

## 3. 試験（今ある試験は消さない・弱めない）

- (a) 計算: 黒字・赤字・0円・払いが空・請求の円が空・仕入元が複数。サーバーの `profit_jpy` と同じ値になる。
- (b) 送る形: 保存済み・候補・手入力の3通りで、`id`・`row_id`・`manual` のどれか1つだけが入る。払いを直していない行に `unit_cost` が入らない。
- (c) ▲と▼の印と色のクラス。0は印なし。
- (d) 確定のボタン: 数が足りない・多い・払いが空・未保存で押せない。そろうと押せる。
- (e) `orders.view_cost` の無い人: 払い・小計・見込み利益の文字が画面に無い。0 とも出ない。送る中身に `unit_cost` が無い。
- (f) 名前を隠す会社: 保存済みの行に「仕入元1」と出て、仕入元名の文字が無い。
- (g) 状態6つごとに、§2-2 の表どおりの操作が出る。権限の無い操作は出ない。
- (h) 途中で断られた保存: 1つ目は保存済み、2つ目に文が出て、3つ目は送られない。
- (i) キャンセルの文が、支払い待ちと支払い後で違う。二重に押しても1回だけ送る。
- (j) 新規登録・削除・支払済みのボタンが画面に無い。
- (k) 取り置きの設定: 4つの選択肢、`reservation_timing` だけを送る、権限の無い人に出ない。
- (l) 自社在庫: 内訳が出る。手での分が0なら解除を出さない。
- (m) 在庫不足の返事: 商品名と数が入った文。辞書に `code` が無い時は今までと同じ。
- (n2) `OrderFinancialPanel`: 請求書から作った注文で手数料に値があっても、粗利はサーバーの `gross_profit` と同じ数が出る。
- (n) `PurchaseDetailPanel` と `OrderFinancialPanel`: 請求書から作った注文で、決まる項目を送らない。ほかの注文は今までどおり送る。`orders.view_cost` の無い人は、手で作った注文でも金額の3項目を送らず、欄も削除のボタンも無い。
- (n3) `OrderFinancialPanel`: null で返った売上・仕入れを直さずに保存すると、送る中身にその項目が無い。直した時は入る。
- (o) `ja.json` と `en.json` のキーが同じ（今ある検査）。

`OrderLeadButtonMigration.test.tsx` の、手での新規登録と編集の試験は、無くなった操作の分だけ、(j) と新しい編集の窓の試験に置き換える。リードの試験は触らない。

(b)(d)(e) は、守りを一時的に外すと落ちることを1回ずつ確かめ、戻して記録する。

## 4. 停止条件と禁止

- 始める前に、main の `frontend/api-contract/openapi.json` に `/orders/{order_id}/items/{order_item_id}/candidates` と `amounts_from_invoice` があることを見る。無ければ `BLOCKED: 便2-API が main に無い` で終える。
- このカードに無い変更が要る・中身がカードと合わない時は、直さずに `NEEDS_DECISION:` で終える。
- サーバー側（`backend/`）と移行を触らない。
- 新しい金型を作らない。生の select・input、色の直書き、`ui-allow` の追加をしない。要る時は `NEEDS_DECISION:` で終える。
- 仕入元名と払いを、URL・記録・ブラウザーの保存場所に入れない。
- `useOrdersState.ts` の `fmtCurrency`・`fmt`・`fmtRate` は、ほかの画面が使っていれば残す。
- PR を作らない。マージしない。main を取り込まない。台帳（active-work.d）を commit しない。
- commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 — 始める条件を確かめる。どちらも1以上であること。

    cd 作業場所 && grep -c "items/{order_item_id}/candidates" frontend/api-contract/openapi.json
    cd 作業場所 && grep -c "amounts_from_invoice" frontend/api-contract/openapi.json

手順2 — 画面の道具を入れる。

    cd 作業場所/frontend && npm ci

手順3 — §2 と §3 を書き、確かめる。全部 exit 0 であること。

    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run
    cd 作業場所/frontend && npm run build

手順4 — 古い道が残っていないこと。どちらも0件であること。

    cd 作業場所 && grep -rn "orderPhase" frontend/src
    cd 作業場所 && grep -rnE "orders/[^ ]*/paid|mark-paid-|mark-purchased-" frontend/src

手順5 — 変えたファイルが §1 の表の中だけであることを見て、commit して push する。

    cd 作業場所 && git diff origin/main --numstat
    cd 作業場所 && git push -u origin release/invoice-order-link-bin2-ui
    cd 作業場所 && git ls-remote origin release/invoice-order-link-bin2-ui

## 6. 報告

受領確認: 最初に「カード 便2-UI を受領」と1行書く。

1. 変えたファイルと行数
2. 手順3の4つの結果（試験は合格・失敗・とばした数）
3. (b)(d)(e) の守りを外した時に落ちた試験の名前
4. 消した問い合わせと、残した問い合わせ
5. 確かめていないこと（実機・本番の見た目など）
6. push した commit の全桁

報告の全文は `docs/handoff/invoice-order-link/report-bin2-ui.md` に書き、先頭に `mode: handoff` の見出しを付けて、最後の commit に入れて push する。

最後の行は次のどれか1つ: `DONE` ／ `BLOCKED: 理由` ／ `NEEDS_DECISION: 内容`

END OF CARD
