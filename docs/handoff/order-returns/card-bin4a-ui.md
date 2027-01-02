---
mode: handoff
---

# カード 便4a-UI: 返品を検品して自社在庫へ戻す窓

設計: `docs/handoff/order-returns/design.md` D1〜D12・K13。サーバー側のカード: `docs/handoff/order-returns/card-bin4a-api.md`（同じ枝 `release/order-returns-design` に入っている。画面も同じ枝に足す）。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。

受領確認: 読んだ後、返事の1行目に「カード 便4a-UI を受領」と書く。

見張りに止められた時と、カードに無い判断が要る時は停止し、原文を付けて報告する。

## 1. 直してよいファイル

| ファイル | 節 |
|---|---|
| `frontend/src/pages/orders/OrderReturnsModal.tsx`（新規） | 2-3〜2-6 |
| `frontend/src/pages/orders/OrderReturnsModal.css`（新規） | 2-7 |
| `frontend/src/pages/orders/OrderReturnsModal.stories.tsx`（新規） | 2-7 |
| `frontend/src/pages/orders/OrderReturnsModal.test.tsx`（新規） | 3 |
| `frontend/src/pages/orders/orderReturns.ts`（新規） | 2-2 |
| `frontend/src/pages/orders/orderReturns.test.ts`（新規） | 3 |
| `frontend/src/pages/orders/useOrderReturns.ts`（新規） | 2-5・2-6 |
| `frontend/src/pages/orders/OrdersTable.tsx` | 2-1 |
| `frontend/src/pages/orders/OrdersPage.tsx` | 2-1 |
| `frontend/src/pages/orders/OrderActionModals.test.tsx` | 2-1（渡す操作を1つ足すだけ） |
| `frontend/src/locales/ja.json`・`frontend/src/locales/en.json` | 2-7 |
| `backend/app/services/order_returns.py` | 2-8 |
| `backend/tests/test_order_returns_pg.py` | 2-8 |
| `docs/handoff/order-returns/report-bin4a-ui.md`（新規） | 5 |

ほかのファイルは直さない。2-8 のほかのサーバー側、点検の基準表、`frontend/src/components/` の金型も直さない。金型に足りない物があれば停止して報告する。

## 2. 作る物

### 2-1. 入口

- 変更前: `OrdersTable.tsx` の `case "trouble"` は、仕入元・解決・キャンセルのボタンを出す。
- 変更後: 同じ所に「返品」のボタンを足す。出すのは、直す権限があり（`canUpdate`）、`o.shipped_at` がある時だけ。`Button variant="secondary" size="sm"` を使い、`data-testid` は隣のボタンの付け方に合わせる。
- `OrderTableActions` に `openReturns` を足す。引数は `openSourcing` と同じ形。
- `OrdersPage.tsx` は、`sourcingTarget` と `OrderSourcingModal` と同じ形で `returnsTarget` と `OrderReturnsModal` を足す。
- ほかの状態の行には「返品」を出さない。

### 2-2. 型と計算（`orderReturns.ts`）

- 受け答えの型は `frontend/src/api/generated/schema.d.ts` に作られる型を使う（`npm run generate:api-types` で作る）。手で書き直さない。受け方は `orderSourcing.ts` の7〜11行と同じ。
- 入力中の行の型 `ReturnDraftLine`: `key`（画面だけの目印）・`allocationId`・`disposition`・`quantity`（入力の文字）・`isLoose`・`condition`・`unit`・`productId`・`productLabel`・`note`。選ぶ欄の初めの値はすべて「未選択」を表す `null`。数の初めの値は空の文字。
- `lineState(line, allocation)` は次のどれかを返す。

| 返す値 | 条件 |
|---|---|
| `untouched` | 結果が未選択 |
| `incomplete` | 結果は選んだが、下の「要る欄」に未選択か、1以上の整数でない数がある |
| `ready` | 要る欄がすべて埋まっている |

- 要る欄: 数は常に要る。`bundle_size` が2以上の行は `isLoose` が要る。「状態を変えて戻す」は `condition` が要る。`needs_unit` が真で「戻さない」以外なら `unit` が要る。`needs_product` が真で「戻さない」以外なら `productId` が要る。
- 単位の「なし」は空の文字、未選択は `null`。取り違えない。
- `piecesOf(line, allocation)`: 1個の単位の数。`isLoose` が真なら入力の数、ほかは 入力の数 × `bundle_size`（空なら1）。
- `overLimit(lines, allocation)`: 同じ割り当ての、結果を選んだ行の `piecesOf` の合計が `remaining_pieces` を超える時に真。「戻さない」も数に入れる。
- `toPayload(lines, seenCount)`: `ready` の行だけを送る形にする。使わない欄は `null`。「戻さない」と「そのまま戻す」では `restock_condition` を `null`、「戻さない」では `restock_unit` と `restock_product_id` も `null`。`bundle_size` が2未満か空の行は `is_loose` を `null`。
- 粗利・代金・在庫の増え方は画面で計算しない。在庫の増え方はサーバーの試し見の返事を出す。

### 2-3. 窓の並び

`Modal`（`size="lg"`、題は「返品」）の中に、上から次の順で出す。

1. 注文番号と今の状態。
2. 節「検品して自社在庫へ戻す」。説明「結果を選ぶまで、在庫は動きません。」
3. 割り当てごとの枠。商品名、仕入元名（無ければ自社在庫を表す今ある文）、状態、発送した数と単位、残りの数を出す。`unit_cost` は返事に値がある時だけ「払い」として出す。空なら見出しごと出さない。
4. 枠の中に入力の行（2-4）。初めは1行。「結果を分ける」で同じ割り当ての行を足せる。足した行は外せる。最後の1行は外せない。
5. 枠の中に、これまでの検品の記録（2-6）。記録が無ければ節ごと出さない。
6. 節「保存すると変わること」（2-5）。
7. 説明「発送した月の売上と利益は変わりません。減った分は、検品した月で数えます。」
8. 足元のボタン「閉じる」と「検品を保存」。

`remaining_pieces` が0の割り当ては、入力の行を出さず「すべて検品済みです。」と出す。返送と返金の欄は作らない（便4b）。

### 2-4. 入力の行

| 欄 | 部品 | 出す条件 |
|---|---|---|
| 結果（そのまま戻す・状態を変えて戻す・戻さない） | `Select` | 常に |
| 戻し方（まとめのまま・バラで（1個ずつ）） | `Select` | `bundle_size` が2以上 |
| 戻った数 | `TextField inputMode="numeric"` | 常に |
| 戻す時の状態 | `Select`（`condition_options`） | 結果が「状態を変えて戻す」 |
| 単位 | `Select`（`unit_options`。空の値は「単位なし」の文） | `needs_unit` が真で、結果が「戻さない」以外 |
| 商品 | `AsyncCombobox` | `needs_product` が真 |
| メモ | `Textarea`（1000字まで） | 結果を選んだ後 |

- `needs_product` が真で商品を選んでいない間、結果の選択肢は「戻さない」だけにする。商品を選ぶと3つになる。商品を外したら、結果が「戻さない」以外なら未選択へ戻す。
- 商品の探し方は `frontend/src/pages/inventory/OwnInventoryPage.tsx` の `loadProducts` と `AsyncCombobox` の使い方に合わせる。探す文は `ownInventory.*` の今ある文を使い回す。
- 欄を隠す時は、その値を未選択へ戻す。
- 単位は今ある値だけから選ぶ。単位の名前を画面で変えたり作ったりしない。
- 行の知らせ: `untouched` なら「未選択のため、在庫は動きません。」。`incomplete` なら「まだ選んでいない欄があります。」。`overLimit` なら「発送した数より多く戻せません。」を出す。

### 2-5. 試し見と保存

- 試し見は `POST /orders/{id}/returns/preview`。送る形は保存と同じ。
- 呼ぶ条件: `ready` の行が1つ以上、`incomplete` の行が0、`overLimit` が0。入力が止まって300ミリ秒後に1回だけ呼ぶ。
- 呼ぶたびに番号を1つ進め、最後の番号でない返事は捨てる（手本は `AsyncCombobox` の `requestRef`）。窓を閉じた後と部品が外れた後の返事も捨てる。
- 入力が変わったら、前の試し見の結果はすぐ消す。
- 返事の行ごとに、増える在庫を出す。`target` が `existing` か `new` なら、商品名・状態・単位と「＋数」。`new` なら「新しい行を作ります」と出す。`none` なら「在庫へは戻しません」と出す。
- `status` が `inactive` の行は `Callout` で「停止中の在庫に足します。在庫表には出ません。」と出す。
- `current_unit_price` と `new_unit_price` の両方に値があり、額が違う時は、両方の額を `Callout` で出す。「今ある在庫の単価は変わりません。」も添える。値が空なら何も出さない。
- 「検品を保存」を押せるのは、今の入力と同じ内容の試し見が成功していて、送信中でない時だけ。
- 保存は `POST /orders/{id}/returns`。二重送信は `useOrderSourcing.ts` の `run()` と同じ ref の鍵で止める。
- 送信中は、Esc・×・閉じる・枠の外を押しても閉じない。入力も変えられない。
- 成功したら、`invalidate(["orders"])` と `invalidate(["own-inventory"])` を呼び、入力を空にして記録を読み直す。窓は開いたまま、「検品を保存しました。」を出す。
- 失敗したら `ApiError` の `message` を `role="alert"` で出す。サーバーの文をもう一度言い換えない。
- `responseDetail` が `order_return_stale` か `order_return_already_voided` の時は、入力と試し見を捨てて読み直す。失敗の文は残す。合言葉の受け方は `useOrderSourcing.ts` の `STATUS_CHANGED_DETAILS` に合わせる。
- ほかの失敗では、入力を残す。

### 2-6. 読み取りと取り消し

- 窓を開くたびに `GET /orders/{id}/returns` を読む。前に開いた時の古い写しのままで入力させない。読み込み中は `LoadingBlock`、失敗は文と「もう一度読む」を出す。
- `seen_count` は読んだ返事の値をそのまま送る。画面で足し引きしない。
- 記録の1件ごとに、結果・数・まとめのままかバラか・状態・検品した日・メモを出す。日付は受注の画面で今使っている日付の関数を使う。
- `voided_at` がある記録は「取り消し済み」と出し、取り消しのボタンは出さない。
- 取り消しは `POST /orders/{id}/returns/{return_id}/void`。押すと同じ窓の中で「この検品を取り消すと、戻した在庫も元に戻ります。」と出し、「取り消す」「やめる」の2つを出す。ブラウザの確認の窓は使わない。
- 取り消しの二重送信、送信中に閉じない決まり、成功後と失敗後の扱いは 2-5 と同じ。

### 2-7. 見た目と文

- 文はすべて `t("…")`。新しい文は `orders.returns.*`、ボタンの「返品」だけ `orders.actions.returns`。ja と en に同じ鍵を足す。今ある文で同じ意味の物は使い回す。
- 色・余白・文字の大きさはすべて `var(--…)`。手本は `OrderSourcingModal.css`。素の `select`・`input`・`button` は使わない。
- 幅が狭い時は、欄を縦に1列で並べる。横にはみ出さない。
- `OrderReturnsModal.stories.tsx` の手本は `OrderSourcingModal.stories.tsx`。
- 各欄に `label` を付ける。同じ窓に同じ名前の欄が並ぶため、`id` は行の目印から作り、重ねない。

### 2-8. サーバー側の小さな直し（審査の任意の指摘）

- 変更前: `create_returns` の中の `own_inventory_svc.ensure_variant_row` が `LookupError` を出すと、断りの返事にならない。
- 変更後: その呼び出しの `LookupError` だけを受けて、`OrderFlowError("order_return_stale")` にする。`raise … from exc` の形にする。ほかの例外は受けない。
- 試験を `test_order_returns_pg.py` に4つ足す。土台は同じファイルの今ある関数を使う。

| 記号 | 見ること |
|---|---|
| s1 | `ensure_variant_row` が `LookupError` を出すように差し替えて保存すると、409 と `order_return_stale`。在庫も記録も変わらない |
| s2 | 同じ取り消しを `run` で同時に2回送ると、200 が1つと 409（`order_return_already_voided`）が1つ。在庫は1回分だけ減る |
| s3 | 検品の保存と、前の検品の取り消しを `run` で同時に送る。500 が無い。取り消しは 200。保存は 200 か、409 の `order_return_stale`。在庫の数は、取り消していない記録の数の合計と合う |
| s4 | ほかの会社から、試し見と取り消しを送ると 404。在庫も記録も変わらない。`test_k10_only_shipped_trouble_orders_of_this_company` の会社の変え方に合わせる |

- 実際の動きが表と違う時は、試験を動きに合わせず停止して報告する。

## 3. 試験

| 記号 | 見ること | 置き場 |
|---|---|---|
| a | `lineState`: 未選択は `untouched`。数が空・0・1.5・-1・文字なら `incomplete`。要る欄を1つずつ空にすると、そのたびに `incomplete` | `orderReturns.test.ts` |
| b | `overLimit`: 2個入りのまとめ1つとバラ1つで残り3なら偽、残り2なら真。「戻さない」の行も数に入る | 同じ |
| c | `toPayload`: 未選択の行を送らない。単位なしは空の文字、使わない欄は `null` | 同じ |
| d | トラブルで発送済みの行だけ「返品」が出る。未発送のトラブル、発送済みだが完了の行、直す権限の無い人には出ない | `OrderReturnsModal.test.tsx` |
| e | 開いた直後は選ぶ欄がすべて未選択で、保存が押せず、試し見が0回 | 同じ |
| f | 要る欄を埋めると試し見が1回。続けて数を変えても、止まってからの1回だけ | 同じ |
| g | 先に出した試し見の返事が後から届いても、画面は新しい方のまま | 同じ |
| h | 試し見が失敗した時と、試し見の後に入力を変えた直後は、保存が押せない | 同じ |
| i | 同じ割り当てを「そのまま」2と「戻さない」1に分けて保存すると、2行が1回の POST で届く。`seen_count` は読んだ値 | 同じ |
| j | まとめの数が2以上の行だけ戻し方の欄が出る。選ぶまで保存できない | 同じ |
| k | 商品の無い行は、商品を選ぶまで「戻さない」しか選べない | 同じ |
| l | 停止中の在庫の知らせと、違う単価2つの知らせが出る。単価が空なら出ない | 同じ |
| m | `unit_cost` が空なら「払い」の見出しも出ない | 同じ |
| n | 保存を続けて2回押しても POST は1回。送信中に Esc・×・閉じるを押しても `onClose` が0回 | 同じ |
| o | `order_return_stale` で入力が消え、文が出て、読み直しが走る。ほかの失敗では入力が残る | 同じ |
| p | 取り消しは「取り消す」を押すまで POST が0回、押すと1回。取り消し済みの記録にボタンが無い | 同じ |
| q | 保存の後、受注と自社在庫の両方の読み直しが呼ばれる | 同じ |

- 試験の土台は `OrderSourcingModal.test.tsx` に合わせる。
- g・h・n は、守っている行を1度わざと外し、試験が落ちることを確かめてから戻す。結果を報告に書く。
- 今ある試験は消さない。

## 4. 受入条件

| 基準 | 検証方法 |
|---|---|
| 受注の画面の試験が failed 0 | `frontend` で `npm run test:unit -- src/pages/orders` |
| 全部の点検が exit 0 | `frontend` で `npm run check:all` |
| 型の点検が exit 0 | `frontend` で `npm ci`、`npm run generate:api-types`、`npx tsc --noEmit` の順 |
| 文の鍵が ja と en で同じ | `npm run check:all` の中の点検 |
| 返品のサーバー側の試験が failed 0 | 使い捨ての DB を立て、`backend` で `python -m pytest tests/test_order_returns_pg.py --no-cov` |
| 呼ぶ画面の無い受け口が0（基準表は直さない） | `frontend` で `npm run check:uncalled-api` が exit 0 |
| 直したファイルが §1 の表の中だけ | `git diff --stat` で、始めた時の先頭の commit と比べる |

## 5. 終わり方

`docs/handoff/order-returns/report-bin4a-ui.md` に、流した命令、exit code、passed・failed・skipped の数、わざと外して落ちた記録、直したファイルの一覧、カードに無くて自分で決めた所を書く。

commit して origin の同じ枝へ push する。PR は作らない。最後の行は DONE、BLOCKED: 理由、NEEDS_DECISION: 内容 のどれか。

END OF CARD
