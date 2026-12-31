---
mode: handoff
---
# 実装カード: 受信した文の下に、保存済みの和訳を最初から出す

親: [design.md](./design.md)

- 状態: カード作成済み（2026-12-31 Opus）。
- PO の承認: 2026-12-31。和訳が押すまで出ない件を直す提案に対し「確立したなら進める」。本番反映まで完走する指示は 2026-12-31 の委任の文。
- 担当: クラウドの Sonnet（実装）。PR と本番は Opus。
- 区分: C（DB の形・守るファイル・CI 設定・secrets に触らない）。
- 読んだ節（docs/handoff/design-partner-card-ops/guards/）: 02-db.md・03-file.md・04-worktree.md・05-pr.md（2026-12-31）。

## 1. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `backend/app/routers/leads.py` | 設計 3-1。`list_lead_messages` だけ |
| `frontend/src/lib/messages.ts` | 設計 3-2 |
| `frontend/src/pages/inbox/InboxMessageThread.tsx` | 設計 3-3 |
| `backend/tests/test_messages.py` | K1〜K3。試験用の表は `backend/tests/conftest.py` の定義を読み込んで使う。自前の定義は置かない |
| `backend/tests/conftest.py` | `CONV_UNIFY_MESSAGE_TRANSLATIONS_DDL` に `tenant_id INTEGER` の列を1つ足すだけ |
| `frontend/src/pages/inbox/InboxMessageThread.savedTranslation.test.tsx` | 新しく作る。K4〜K8・K10 |
| 一覧 API を呼ぶ今ある backend の試験 | 試験用の表が無くて落ちる時だけ、表を足す。確かめの中身は変えない |

触らないもの: `migrations/`・`.github/`・CSS・`frontend/src/locales/`・`backend/app/services/message_translator.py`・`frontend/src/pages/inbox/InboxThreadHeaderMobile.tsx`。

## 2. 作り方の決まり

- 訳の読み取りは文の件数に関わらず1回。文ごとに読まない。
- 出す訳を決める所は1つの関数にまとめ、欄とボタンの両方が同じ結果を使う。
- 文言・色・余白を直書きしない。今ある `msg-translation` と `inbox.translate`・`inbox.showOriginal`・`inbox.translatedBy` を使う。
- `frontend/api-contract/openapi.json` は返りの形を持っていないので変わらない見込み。CI の決まりの作り方で差が出たら、理由を書いて止まる。
- 試験の文は作り物だけ。

## 3. 手順

1. `bash scripts/new-worktree.sh release/inbox-saved-translation` で場所を作り、その中で `git switch -C release/inbox-saved-translation origin/release/inbox-saved-translation` を流す。clone したままの場所で commit しない。
2. `./scripts/dev/executor-preflight.sh` を流す。GitHub の API と gh の名義だけで落ちる時は、報告に書いて続ける。
3. 試験を先に足し、直す前のコードで落ちることを見てから作る。
4. 流す物: 上の試験、一覧 API を呼ぶ今ある backend の試験、`frontend/src/pages/inbox/` の試験の全部、frontend の型の確認と lint。
5. commit して、この枝だけに送る。PR は作らない。`.claude-pipeline/active-work.d` の登録ファイルは commit しない。

## 3-2. 審査の後の直し（2026-12-31・この節だけを行う）

作った物は枝に入っている。次の2つだけを直す。

1. `backend/tests/test_messages.py` の `_MESSAGE_TRANSLATIONS_DDL` をやめ、`backend/tests/conftest.py` の `CONV_UNIFY_MESSAGE_TRANSLATIONS_DDL` を読み込んで使う。読み込み方は `backend/tests/test_conversation_unify_bin1.py` に合わせる。conftest の定義には `tenant_id INTEGER` の列だけを足す（空でよい列。ほかの列は変えない）。
2. `frontend/src/pages/inbox/InboxMessageThread.tsx` の失敗の文を、`shownTranslation` がある時は出さない。K10 の試験を先に足し、直す前に落ちることを見る。

流す物: `backend/tests/test_messages.py`・`backend/tests/test_conversation_unify_bin1.py`、`frontend/src/pages/inbox/` の試験の全部、frontend の型の確認と lint、`.github/workflows/test-schema-dup-gate.yml` と同じ形での `scripts/check_test_schema_dup.py`。

## 4. 守ること

- 続行してよい: 行番号のずれ、名前の付け方など、設計の意味が変わらないこと。違えた所は報告に書く。
- 止まって聞く: 設計と実物が食い違い、動きの意味が変わる時。§1 に無いファイルを触る必要が出た時は、名前と理由を書いて `NEEDS_DECISION:` で止まる。
- 今ある確かめを消さない・弱めない。本番・本番の DB に触らない。
- 消す命令は使わない。掃除は不要。
- 見張りに止められたら、別の方法で通さず `BLOCKED:` で停止し、理由を報告に書く。ただし、止めた文が正しい書き方を示していれば、その書き方で1回だけやり直してよい。

## 5. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| K1〜K8・K10・K11 | 設計の表のとおり。試験の名前と結果の行を報告に書く | Sonnet |
| 差分が §1 の範囲だけ | `git diff --stat` を読む | Opus |
| K9 | 本番の画面を見る | Opus |

## 6. 報告

- 受領確認: 最初に「カードを受領」と出す。
- 送った先頭の SHA（40文字）、`git diff --stat` の生出力、試験ごとの合格・不合格・飛ばした数、設計と違えた所、していないことを全文で書く。
- 状態は `DONE` か `BLOCKED:` か `NEEDS_DECISION:` のどれか1つ。最後の行は「報告おわり」。

END OF CARD
