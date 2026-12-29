---
mode: handoff
---

# カード 便2-API の B の仕上げ — 同時に押した時のすき間を4つふさぐ（サーバー側）

- 枝: `release/invoice-order-link-bin2-api`（カード A・B の上に重ねる。新しい枝は作らない）
- 設計（先に読む）: `docs/handoff/invoice-order-link/design.md` の D14・D41・D42・D55。`docs/handoff/invoice-order-link/card-bin2-api-b.md` の §2-3〜2-6
- 目的: 請求書の取り消し・送付・入金が重なった時も、お金と記録が食い違わず、食い違う時は担当者に必ず知らせる。
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 始める条件: カード B が同じ枝に push され、Opus が中身を見終えていること。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける。どれもこのカードに入れた。

受領確認: END OF CARD まで読んだ後、返事の1行目に「カード 便2-API の B の仕上げを受領」と書く。

「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル | すること |
|---|---|
| `backend/app/routers/orders.py` | §2-1。`cancel_order` の中だけ |
| `backend/app/routers/integrations.py` | §2-2。`paypal_return` の中だけ |
| `backend/app/services/paypal_invoice_flow.py` | §2-3・§2-4 |
| `backend/tests/test_paypal_invoice_flow_pg.py` | §3 の試験 |
| `backend/tests/test_paypal_test_invoice.py` | 書式のくずれ `r1= await` を `r1 = await` にする1か所だけ |

表に無いファイルを直さないと通らない時は、直さずに `NEEDS_DECISION:` で止まる。

## 2. 変更

### 2-1. キャンセルの途中で状態が変わった注文

今は、支払い待ちの注文のキャンセルで PayPal の側を済ませてから鍵を取り直す。その間に入金済みになっていると、支払い待ちのつもりで押したキャンセルが、入金済みの注文に通ってしまう。

- PayPal の側を済ませた後の2回目の `_lock()` が `None` を返したら、`OrderFlowError("order_status_changed")` で断る。注文・請求書・取り置きは変えない。
- 1回目から支払い待ちでない注文のキャンセル（D15）は今のまま。

### 2-2. 戻りの画面でお金を受け取った後に、取り消されていた請求書

- `capture_order` が受け取り済みを返し、`mark_invoice_paid` が False の時は、commit の後に請求書の状態を読み直す。
- 取り消し済みなら、`_handle_invoice_paid` と同じく `KIND_PAYPAL_PAID_AFTER_VOID` を `once=True` で知らせる。請求書と注文は変えない。お客様への画面は今のまま。

### 2-3. 支払い済みと分かったが、入金済みにできなかった時（`_settle_paid`）

- `mark_invoice_paid` が False の時は、commit の後に請求書の状態を読み直す。
- 取り消し済みなら、`KIND_PAYPAL_PAID_AFTER_VOID` を `once=True` で知らせ、`paypal_invoice_changed` で断る。
- 入金済みなら（ほかの入口が先に済ませた）、今のまま `paypal_already_paid` で断る。

### 2-4. 同時に送った時の番号の重なり（`send`）

- 新しく作る時に番号の重なりで断られたら、請求書の `paypal_order_id` を読み直す。
- `known_number` と違っていれば、`paypal_invoice_changed` で断る。同じなら今のまま `paypal_invoice_number_conflict` で断る。
- どちらの時も、請求書の番号は書き換えない。

## 3. 試験（使い捨ての PostgreSQL。PayPal は偽物）

- (n) 注文のキャンセルで PayPal の取り下げが済んだ直後に、請求書を手で入金済みにする（本物の `/pay` の受け口を別のスレッドで呼ぶ）。キャンセルは 409 `order_status_changed`。請求書は入金済み、注文は仕入れ中、取り置きは残る。
- (o) 戻りの画面で `capture_order` が受け取り済みを返す直前に請求書を取り消す。取り消し済みのまま、知らせ `paypal_paid_after_void` が1つ。同じ戻りをもう一度開いても1つのまま。
- (p) 送り直しと取り消しの両方で、状態の読み取りが `PAID` を返す直前に請求書を取り消す。409 `paypal_invoice_changed`、知らせが1つ。
- (q) 送付で番号の重なりが返る直前に、請求書へ別の番号を入れる。409 `paypal_invoice_changed`、番号はそのまま。番号が変わっていない時は `paypal_invoice_number_conflict` のまま。
- カード A・B の試験は全部残し、中身を減らさない。
- (n) から (q) は、それぞれの直しを外すと落ちることを確かめ、結果を報告に書く。外した変更は commit しない。

## 4. 停止条件

- 表に無いファイルの変更が要る、今の試験の意味を変えないと通らない、設計と実物が食い違う: `NEEDS_DECISION:` で止まる。
- 命令が見張りに止められた: 別の書き方で通さず、止められた命令と文を書いて `BLOCKED:` で止まる。
- 本番・本番の DB・本物の PayPal には触らない。PR は作らない。

## 5. 手順

1. §3 の試験を先に書き、落ちることを確かめる。
2. §2 を直し、§3 とカード A・B の試験を流す。
3. ruff と、`backend/tests` の全部を流す。
4. commit して push する。

## 6. 報告

HEAD の全桁、変更したファイルの一覧、合格数と skip の数、直しを外した確認の結果、確かめていないこと。最後の行は `DONE`・`BLOCKED:`・`NEEDS_DECISION:` のどれか。

END OF CARD
