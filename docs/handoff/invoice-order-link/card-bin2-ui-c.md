# カード 便2-UI-c: 追跡番号の出どころと、審査の指摘の直し

設計: `docs/handoff/invoice-order-link/design.md` D68・§4-2。元のカード: `card-bin2-ui.md`。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。

受領確認: 読んだ後、返事の1行目に「カード 便2-UI-c を受領」と書く。

見張りに止められた時と、カードに無い判断が要る時は停止し、原文を付けて報告する。

## 1. 直してよいファイル

| ファイル | 節 |
|---|---|
| `frontend/src/pages/orders/OrderActionModals.tsx` | 2-1・2-6 |
| `frontend/src/pages/orders/OrdersPage.tsx` | 2-1 |
| `frontend/src/pages/orders/OrdersFormModal.tsx` | 2-2 |
| `frontend/src/pages/orders/orders.types.ts` | 2-2 |
| `frontend/src/pages/orders/useOrdersState.ts` | 2-2 |
| `backend/app/tasks/reports.py` | 2-3 |
| `frontend/src/pages/orders/OrderSourcingModal.tsx` | 2-4・2-5・2-6 |
| `frontend/src/pages/orders/orderSourcing.ts` | 2-5 |
| `frontend/src/pages/orders/useOrderSourcing.ts` | 2-7 |
| `frontend/src/locales/ja.json`・`frontend/src/locales/en.json` | 2-2・2-5 |
| `frontend/src/pages/orders/` の試験4種（`OrderActionModals.test.tsx`・`OrderSourcingModal.test.tsx`・`orderSourcing.test.ts`・ほか今ある受注の試験） | 3 |
| `frontend/src/components/OrderLeadButtonMigration.test.tsx` | 3 |
| `backend/tests/test_order_sales_pg.py` | 3 |
| `docs/handoff/invoice-order-link/report-bin2-ui.md` | 5 |

ほかのファイルは直さない。点検の基準表も直さない。

## 2. 変更前と変更後

### 2-1. 「発送を記録」の窓の初めの値

- 変更前: `OrdersPage.tsx` が `trackingNumber: o.tracking_number` を渡し、`OrderActionModals.tsx` がそれを初めの値にする。
- 変更後: `OrderAction` から `trackingNumber` を消す。渡す側の行も消す。
- `kind` が `ship` の時だけ、窓を開いた時に `api.get` で `/orders/{orderId}/shipping` を1回読む。型は `{ tracking_number: string | null }`。
- 読み方の手本は `frontend/src/components/ShippingDetailPanel.tsx` の 213〜245 行（`cancelled` の印と、`ApiError` の `status === 404`）。前に開いた時の写しを出さないため、`useApiQuery` は使わない。
- 読み込み中: 欄を出さず、`t("common.loading")` を出す。実行のボタンは押せない。
- 404: 番号は空。欄を出して入力できる。
- ほかの失敗: 失敗の文（`Error` なら `message`、ほかは `t("common.fetchError")`）を今ある `error-message` の形で出す。欄は出さない。実行のボタンは押せない。空の番号とは見なさない。
- `ship` のほかの操作では、読み取りをしない。

### 2-2. 編集の窓はメモだけ

- `orders.types.ts`: `EDIT_FIELDS` を `["notes"]` にする。`emptyForm` も `notes` だけにする。
- `useOrdersState.ts` の `handleEdit`: `notes` だけを入れる。
- `OrdersFormModal.tsx`: 配送業者・追跡番号・発送先の国の欄と、その配列を消す。使わなくなる import も消す。冒頭の説明文を「メモだけ。配送業者・追跡番号・発送先は配送の窓で直す（D68）」に合わせる。
- `OrderListItem` の型の `shipping_carrier`・`tracking_number`・`shipping_country` は、画面で使う所が無くなれば消す。
- `ja.json`・`en.json` の `orders.shippingCarrier`・`orders.trackingNumber`・`orders.shippingCountry` は、`frontend/src` 全体で使う所が0件になったと確かめてから消す。

### 2-3. CSV の出力

`backend/app/tasks/reports.py` の `EXPORT_QUERIES["orders"]` だけを直す。

| 変更前 | 変更後 |
|---|---|
| `o.shipping_carrier, o.tracking_number,` | `sd.carrier, sd.tracking_number,` |
| （結合なし） | `FROM orders o` の次の行に `LEFT JOIN order_shipping_details sd ON sd.order_id = o.id` |

見出しと列の順は変えない。

### 2-4. 仕入元の行の目印

- 変更前: `choose()` の `key: replaced?.key ?? `row-${candidate.row_id}``。選び直した行の後に同じ候補を足すと、同じ目印の行が2つになる。
- 変更後: 足す行の目印は、窓の中で一度も重ならない連番にする（`useRef` の数を1つずつ増やし、`new-1`・`new-2` の形）。手入力の行（`manual-` と時刻の形）も同じ連番にする。選び直しは今のまま元の目印を使う。

### 2-5. 払いの小数

- 変更前: `costValue` が `Math.floor(n)` で小数を黙って切り捨てる。
- 変更後: `costValue` は、0以上の整数の時だけ数を返す。ほかは `null`。
- `orderSourcing.ts` に `costInvalid(text: string): boolean` を足す。空なら偽。空でなく `costValue` が `null` なら真。
- 候補を選んだ時の `cost` は、`candidate.unit_price` を四捨五入した整数の文字にする（`Math.round`。サーバーの `_round` と同じ値）。
- `rowsSavable`: 今の条件に加え、`costInvalid(row.cost)` の行が1つでもあれば偽。引数の型に `cost` を足す。
- 払いの欄（行の欄と、手入力の欄）は、`costInvalid` が真の時に `TextField` の失敗の文の口で `t("orders.sourcing.costInteger")` を出す。手入力の「足す」ボタンも押せなくする。
- 足す文: ja は「払いは0以上の整数（円）で入れてください」、en は "Enter the cost as a whole number of yen, 0 or more"。

### 2-6. 送信中は窓を閉じない

- `OrderActionModals.tsx`: `sending` の間は、Esc・背景・×・やめるボタンのどれでも `onClose` を呼ばない。
- `OrderSourcingModal.tsx`: `sourcing.busy` の間は、`requestClose` が何もしない。閉じるボタンと、変更を捨てるボタンは押せなくする。
- 送信が成功した時に窓が閉じる動きは、今のまま残す。
- `frontend/src/components/Modal.tsx` は直さない。

### 2-7. 先に確定・キャンセルされた時の読み直し

- `useOrderSourcing.ts` の `isStatusChanged` を、`responseDetail` が `order_status_changed`・`order_allocation_confirmed`・`order_status_not_allowed` のどれかなら真にする。
- 動きは今の `statusChanged` のまま（下書きを捨て、理由の文を出し、読み直す）。

## 3. 試験

| 記号 | 確かめること | 場所 |
|---|---|---|
| a | `/orders/9/shipping` が番号を返すと、その番号が初めの値になる。変えずに押すと同じ番号を送る | `OrderActionModals.test.tsx` |
| b | 読み終わる前は、欄が無く、ボタンが押せない | 同じ |
| c | 404 なら欄が空で、入れると送れる | 同じ |
| d | 404 のほかの失敗では、失敗の文が出て、欄が無く、ボタンが押せない | 同じ |
| e | キャンセルなど `ship` のほかの操作では、読み取りが0回 | 同じ |
| f | 送信中に Esc・×・やめるを押しても `onClose` が0回。失敗した後は理由の文が残り、閉じられる | 同じ |
| g | 編集の窓の入力の欄は0個、文章の欄は1個。メモを変えると `{ notes }` だけを PATCH で送る | `OrderLeadButtonMigration.test.tsx` |
| h | ある候補から別の候補へ選び直した後、元と同じ候補を足す。片方の数を変えても、もう片方は変わらない。片方を外しても、もう片方は残る | `OrderSourcingModal.test.tsx` |
| i | 3つの合言葉のそれぞれで、下書きが消え、理由の文が出て、読み直しが走る。保存と確定の両方で見る | 同じ |
| j | 「選び直す」で、同じ行の仕入元が変わり、数は残る | 同じ |
| k | 手入力の仕入元を足して保存すると、`manual` の形で送る | 同じ |
| l | 保存を続けて2回押しても、PUT は1回 | 同じ |
| m | 払いに 1.5 を入れると文が出て、保存が押せない。1500 に直すと押せて、1500 を送る | 同じ |
| n | `costValue` は "1.5"・"-1"・"abc"・"" で `null`、"0" で 0、"1200.00" で 1200 | `orderSourcing.test.ts` |
| o | 配送の表の番号と `orders` の番号が違う注文で、CSV の追跡番号と配送業者が配送の表の値になる | `test_order_sales_pg.py` |

- 今ある試験は、この便で決まりが変わった所だけを直す。消した試験があれば、理由を報告に書く。
- 目印を変えたことで `data-testid` が変わる試験は、行の並びや名前で探す形に直してよい。
- h は、直す前のコードで落ちることを1回確かめ、結果を報告に書く。a も同じ。

## 4. 受入条件

| 基準 | 検証方法 |
|---|---|
| 受注の画面の試験が failed 0 | `frontend` で `npm run test:unit -- src/pages/orders src/components/OrderLeadButtonMigration.test.tsx` |
| 全部の点検が exit 0 | `frontend` で `npm run check:all` |
| 型の点検が exit 0 | `frontend` で `npm ci`、`npm run generate:api-types`、`npx tsc --noEmit` の順 |
| 売上と CSV の試験が failed 0・skipped 0 | `backend` で `python -m pytest -n0 --no-cov tests/test_order_sales_pg.py tests/test_celery.py` |
| サーバー側の書き方の点検が exit 0 | `backend` で `ruff check app/` |
| 画面に `o.tracking_number` を読む所が0件 | `frontend/src/pages/orders` を検索 |

## 5. 終わり方

`report-bin2-ui.md` の末尾に「便2-UI-c」の節を足す。流した命令、exit code、passed・failed・skipped の数、h と a が直す前に落ちた記録、直したファイルの一覧を書く。

commit して origin の同じ枝へ push する。PR は作らない。最後の行は DONE、BLOCKED: 理由、NEEDS_DECISION: 内容 のどれか。

END OF CARD
