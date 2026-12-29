---
mode: handoff
---

# カード 便2-API の B — PayPal の請求の送付と取り消しを、請求書と注文にそろえる（サーバー側）

- 枝: `release/invoice-order-link-bin2-api`（カード A の上に重ねる。新しい枝は作らない）
- 設計（先に全部読む）: `docs/handoff/invoice-order-link/design.md` の D14・D19・D41・D42・D45・D50・D55 と「PayPal の状態ごとの動き」、§6 の K5・K6 の行
- 目的: 取り消した請求書に、お客様が PayPal で払えてしまう道をなくす。送り直しで請求が2件になる道もなくす。
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 始める条件: カード A の実装が同じ枝に push され、Opus が中身を見終えていること（2026-12-29 に確認済み。残った直しは §0）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる。
- この便の範囲: PayPal への送付・取り消し・入金の知らせ。売上の集計と、払いを隠す権限はカード C。画面は便2-UI。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける。どれもこのカードに入れた。

「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。行番号は `c9ae7b4c9` のもの。カード A の後はずれるので、関数名で探す。

## 0. 先にする直し（カード A の仕上げ。Opus の判断・2026-12-29）

カード A の実装（`d8fffff1eebf1ecc84d4bc6a1cb6ef9edb26b315`）は Opus が設計と照合した。食い違いは無い。次の5つだけを先に直し、1回 commit して push する。

- (0-1) 失敗の文2つに「次にすること」を足す（ADR-1071）。`ja.json` は下の文にし、`en.json` も同じ意味にする。
  - `orderStatusNotAllowed`: 今の状態では、この操作はできません。画面を開き直して確認してください。
  - `orderShipStockShort`: 手持ちが足りないため、発送を記録できません。在庫の数を確認してください。
- (0-2) 請求書から作った注文では、`POST` と `PATCH /orders/{order_id}/purchase` の `purchase_status` も受け取らない。項目が送られたら 409 `order_use_purchase_confirm` を返す。確定の道を `/purchase/confirm` の1つにするため（D6・D30）。手作りの注文は今のまま。試験は、断られることと、行が変わらないこと。
- (0-3) 試験: 発送した注文をトラブルにした後、キャンセルが 409 で断られ、在庫と割り当ての数が変わらない（D16）。
- (0-4) 試験: `order_items` だけ、`own_inventory` だけで使っている商品が、それぞれ消せない（D48）。
- (0-5) 試験: 裏から届いた PayPal の入金で、自社在庫の合図が1回送られる。同じ通知の2回目では送られない。送るのは commit の後。

直した後に `npm run check:all` が exit 0 になることを確かめる。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル | すること |
|---|---|
| `backend/app/services/paypal_payments.py` | 作成と送付を分ける。消す・取り下げるの部品を足す。状態の読み取りに宛先メールを足す |
| `backend/app/services/paypal_invoice_flow.py`（新規） | 送付と取り消しの順番の決まりを1か所に置く |
| `backend/app/routers/invoices.py` | `issue_paypal_link`・`confirm_paypal_payment`・`void_invoice` が新しい部品を呼ぶ |
| `backend/app/routers/orders.py` | 注文のキャンセルが、請求書の取り消しの前に同じ部品を通る |
| `backend/app/routers/integrations.py` | 動作試験の請求書の送付、入金の通知の扱い |
| `backend/app/services/user_notices.py` | 知らせの種類の名前を足す |
| `backend/app/routers/order_purchase_details.py` | §0 の (0-2) だけ |
| `backend/tests/test_order_flow_pg.py`・`backend/tests/test_order_purchase_details.py`・商品を消す今の試験 | §0 の試験だけ |
| `frontend/src/lib/apiErrorReason.ts`・`frontend/src/lib/apiErrorReason.test.ts`・`frontend/src/locales/ja.json`・`frontend/src/locales/en.json` | 理由コードと知らせの文だけ |
| `backend/tests/test_paypal_invoice_flow_pg.py`（新規） | §3 の試験 |
| `backend/tests/test_api_error_reason_sync.py`・`backend/tests/test_shared_db_cleanup_lock_guard.py` | 新しい理由コードと後片付けの登録の分だけ |
| 名前に `paypal` か `integrations` を含む今の試験と、`backend/tests/test_invoices.py` | 送付の部品が2つに分かれた分だけ直す。確かめている中身は減らさない |
| `frontend/api-contract/openapi.json` と、`npm run generate:api-types` が作り直す型 | 道具で作り直す |

## 2. 変更

### 2-1. PayPal と話す部品（`paypal_payments.py`）

- `create_and_send_invoice` を `create_invoice_draft` と `send_invoice` に分ける。古い関数は消し、呼ぶ所を全部移す。
- 足す部品は2つ。`delete_invoice`（`DELETE /v2/invoicing/invoices/{id}`）と `cancel_sent_invoice`（`POST /v2/invoicing/invoices/{id}/cancel`）。
- 書く前に、PayPal の公式の説明で、この2つの受け口の本文と返事の番号を確かめる。読めなければ `NEEDS_DECISION:` で止まる。
- `get_invoice_status` の返事に `recipient_email` を足す。今ある項目は変えない。
- 返事の形は今の部品と同じ `{"ok", "status_code", "message", …}`。鍵・宛先メール・返事の本文は記録に出さない。
- どれも同期の通信なので、呼ぶ側は今と同じ `run_in_threadpool` を使う。

### 2-2. 順番の決まり（`paypal_invoice_flow.py`）

`decide_cancel(status)` と `decide_resend(status)` を、通信もDBも使わない純粋な関数で書く。答えは次の表のとおり。

| PayPal の状態 | 取り消しの時 | 送り直しの時 |
|---|---|---|
| `DRAFT`・`SCHEDULED` | 下書きを消す | 新しく作らず、その番号を送る |
| `SENT`・`UNPAID` | 取り下げる | 送らず、今のリンクを返す |
| `CANCELLED`・`AUTO_CANCELLED`・404 | 済みと数えて進む | 新しく作り、番号を入れ替える |
| `PAID` | 入金の道へ回し、取り消しは断る | 入金の道へ回し、送り直しは断る |
| `MARKED_AS_PAID`・`PAID_EXTERNAL`・`PARTIALLY_PAID`・`PAYMENT_PENDING`・返金の状態・知らない状態 | 断り、担当者へ知らせる | 断り、担当者へ知らせる |

- 状態が読めない時（通信の失敗、401、5xx）は、取り消しも送り直しも断る。
- 下書きを消す時に「もう無い」なら済み。断られたら状態を1回だけ読み直し、表に戻る。2回目も断られたら断る。
- 取り下げで「もう取り下げ済み」なら済み。

### 2-3. 送付（D55）

順番は次のとおり。外と通信している間は、取引も鍵も持たない。

- （1）請求書を読み、今の確かめ（状態・金額・支払い方法・宛先）をする。読んだ `paypal_order_id` を覚える。取引を終える。
- （2）番号があれば状態を読み、`decide_resend` に従う。`DRAFT` で宛先メールが今と違えば、下書きを消して新しく作る。
- （3）下書きを作る。
- （4）番号を保存して commit する。条件は、請求書が `issued` か `overdue` で、番号が（1）で読んだ値のまま。番号を入れ替える時は、古い支払いリンクも空にする。
- （5）保存が0件なら、作った下書きを消して `paypal_invoice_changed` で断る。
- （6）送る。
- （7）リンクを（4）と同じ考え方の条件で保存して commit する。0件なら、取り消しと同じ部品で取り下げ、`paypal_invoice_changed` で断る。
- 番号の比べ方は、空と空も同じと数える形（`IS NOT DISTINCT FROM`）にする。SQLite の試験で通らない時は、空の時と値の時で文を分ける。
- 送付に失敗しても番号は残す。次に押した時は（2）から始まる。
- 新しく作る時に、請求書番号の重なりで断られたら、番号は入れ替えず `paypal_invoice_number_conflict` で断る。
- 消す・取り下げるに失敗したら、担当者へ知らせる。
- 写しのPDFの作成は今のまま、送付が済んだ後に行う。失敗しても送付は成功のまま。

### 2-4. 取り消し（D42）

- `void_invoice` と、請求書の取り消しを伴う `POST /orders/{order_id}/cancel` は、同じ1つの部品を通る。
- 順番は、番号を読む→取引を終える→PayPal の状態を読んで消すか取り下げる→請求書の行の鍵を取る→番号が読んだ時と同じか確かめる→カード A の取り消しを行う→commit。
- 番号が空だった請求書も、鍵を取った後にもう一度確かめる。番号が付いていたら `paypal_invoice_changed` で断る。
- 支払い方法が PayPal で、番号があり、接続が外れていれば `paypal_not_connected_for_cancel` で断る。
- `PAID` と分かった時は、カード A の `mark_invoice_paid` を呼んで commit し、`paypal_already_paid` で断る。`via` は `invoice_paypal_check` を使う。
- 支払いのリンクの形（`paypal_return`）では、請求書が取り消し済みなら `capture_order` を呼ばない。鍵を取る前に状態を読み直し、取り消し済みなら今の失敗の画面へ戻す。

### 2-5. 入金の通知（`_handle_invoice_paid`）

- 番号が合わない時と、請求書が取り消し済みの時は、請求書と注文を変えずに担当者へ知らせる。PayPal への返事は今のまま200。
- 同じ通知が何度来ても、知らせは請求書1件につき1つ。同じ種類で同じ請求書番号の行があれば足さない。
- 会社が決められない通知は、今のまま記録だけ残す。

### 2-6. 担当者への知らせ（`user_notices.py`）

- 宛先は `resolve_fallback_recipients`。入れるのは `insert_notices`。commit の後に `signal_notices_changed`。
- `channel_name` に請求書番号を入れる。`actor_name` と `link_url` は空。
- 種類は次の3つ。文は `notices.kind` の下に足す。

| 種類 | 文 |
|---|---|
| `paypal_paid_after_void` | 取り消した請求書 {{channel}} に、PayPal で入金がありました。PayPal の画面で返金を確かめてください |
| `paypal_cancel_failed` | 請求書 {{channel}} の PayPal の請求を取り下げられませんでした。PayPal の画面で確かめてください |
| `paypal_status_unusual` | 請求書 {{channel}} は、PayPal で特別な状態になっています。PayPal の画面で確かめてください |

- 断る返事を返す時も、知らせは残す。知らせの commit は、断る前に済ませる。

### 2-7. 動作試験の請求書（`integrations.py`、D19・D50・D55）

- 請求書・手入力で払い0円の仕入元1つ・注文を入れて commit する。続けて、§2-3 の（3）から（7）と同じ部品で送る。
- `exchange_rate` は1、`amount_jpy` は合計と同じ値を入れる。
- 送付に失敗しても、請求書と注文は残る。返事には今と同じ失敗の文を出す。

### 2-8. 断る時の文

| 合言葉 | HTTP | 文 |
|---|---|---|
| `paypal_invoice_changed` | 409 | ほかの人が先にこの請求書を変えました。画面を開き直してください。 |
| `paypal_invoice_number_conflict` | 409 | 同じ番号の請求が PayPal に残っています。この請求書を取り消して作り直すか、PayPal の画面で下書きを消してください。 |
| `paypal_status_unreadable` | 502 | PayPal の状態を読めませんでした。時間をおいて、もう一度押してください。 |
| `paypal_cancel_failed` | 502 | PayPal の請求を取り下げられませんでした。もう一度押してください。 |
| `paypal_not_connected_for_cancel` | 409 | PayPal の接続が外れています。設定でつなぎ直してから、取り消してください。 |
| `paypal_already_paid` | 409 | PayPal で支払いが済んでいます。入金済みにしました。 |
| `paypal_status_not_allowed` | 409 | PayPal で特別な状態になっているため、この操作はできません。PayPal の画面で確かめてください。 |

## 3. 試験（使い捨ての PostgreSQL。PayPal は偽物に置き換える）

偽物は、請求の状態を覚え、呼ばれた順番を記録する形にする。本物の PayPal へは通信しない。

- (a) §2-2 の表の全部のマスを、取り消しと送り直しで流す。結果の状態、PayPal への呼び出し、請求書・注文・引当済みを確かめる。
- (b) 送っている間（(3) の直後、(6) の直後）に請求書が取り消された時、PayPal に有効な請求が残らない。
- (c) 番号を保存した直後にサーバーが落ちた形を作る。その後の取り消しで下書きが消える。送り直しでは請求が1件だけ。
- (d) 送付を2つ同時に押しても、PayPal に残る請求は1件だけ。
- (e) 取り消しと、PayPal からの入金の通知を同時に送る。20回。請求書と注文の状態が必ずそろう。
- (f) 状態が読めない、消せない、取り下げられない時は、請求書・注文・引当済みが変わらず、もう一度押すと通る。
- (g) 取り消し済みの請求書への入金の通知で、知らせが1つだけ入る。同じ通知を3回送っても1つ。番号が違う時も同じ。
- (h) `paypal_return` は、取り消し済みの請求書で `capture_order` を呼ばない。
- (i) 宛先メールが変わった下書きは、消して作り直す。
- (j) 番号を入れ替えた時、古いリンクが空になる。
- (k) 外と通信している間に取引を持っていない。偽物が呼ばれた時に、その接続の取引が開いていないことを見る。
- (l) 動作試験の請求書から、注文が1件でき、仕入れの確定まで進む。
- (m) 記録に、鍵・宛先メール・返事の本文が出ない。

(4) と (7) の条件を一時的に外すと (b) と (d) が落ちることを手元で確かめ、戻してから報告に書く。

## 4. 停止条件と禁止

- 始める前に、同じ枝に `backend/app/services/order_flow.py` があるかを見る。無ければ `BLOCKED:` で止まる。
- カードに無い変更が要ると分かったら `NEEDS_DECISION:` で止まる。推測で広げない。
- 移行のファイルと画面は触らない。§1 の locales と理由コードだけが例外。
- 注文の状態と在庫は、カード A の部品を通して変える。ここに書き換えの文を足さない。
- PR の作成、main の取り込み、本番と本物の PayPal への接続、台帳の commit をしない。
- Bash に psql の語を書かない（検索の文字にも）。git は1命令ずつ。commit の文はファイルに書いて `git commit -F` で渡す。
- 途中の報告は600字以内。長い出力はファイルに置く。

## 5. 手順

- 手順1: 始める条件を §4 のとおり確かめる。
- 手順2の前に、§0 の5つを直し、手順4 の用意・手順5 の試験・手順7 の検査を流して、1回 commit して push する。
- 手順2: §2-1〜§2-3 と、試験 (a) の送り直しの分・(b)〜(d)・(i)〜(k) を作る。ここで1回 commit して push する。
- 手順3: 残りの §2 と試験を作る。
- 手順4: 使い捨ての PostgreSQL を、カード A の手順5 と同じ形で用意する。
- 手順5: 新しい試験と、関係する今の試験を流す。

  cd 作業場所/backend && python -m pytest tests -q -k "paypal or integrations or invoice or order or notice or webhook or api_error_reason or cleanup_lock or realtime"

- 手順6: 型を作り直す。

  cd 作業場所/backend && python -m tools.export_openapi ../frontend/api-contract/openapi.json

  cd 作業場所/frontend && npm ci

  cd 作業場所/frontend && npm run generate:api-types

- 手順7: 画面側の検査を流す。

  cd 作業場所/frontend && npx tsc --noEmit

  cd 作業場所/frontend && npm run check:all

  cd 作業場所/frontend && npx vitest run src/lib/apiErrorReason.test.ts

- 手順8: commit して push する。

## 6. 報告

1行目は「受領確認: カード 便2-API の B」。続けて `DONE`・`BLOCKED:`・`NEEDS_DECISION:` のどれか。
書くこと: HEAD の番号、変えたファイルの一覧、試験の合格数と skip の数と理由、条件を外すと落ちることを確かめた結果、PayPal の公式の説明で確かめた場所と内容、直した今の試験と理由、確かめていないこと（本物の PayPal の返事を含む）。

END OF CARD
