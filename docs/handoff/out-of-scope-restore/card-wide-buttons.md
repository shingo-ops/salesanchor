# 実装カード: 広い画面にも「対象外にする」「対象外から戻す」のボタンを出す

- 読んだ節: docs/handoff/design-partner-card-ops/guards/03-file.md・docs/handoff/design-partner-card-ops/guards/04-worktree.md
- 受領確認: 着手の最初に「受領確認: card-wide-buttons」と1行書いてから始める。
- 停止: 点検が合わない・試験が落ちる・触るファイルの外に差分が出たら、その場で停止し BLOCKED: で返す。推測で直さない。
- 設計: docs/handoff/out-of-scope-restore/design.md §12（正）。
- 状態: PO 承認済み（2026-11-30「1」: 広い画面でも出すよう直し、本番に入れてから K1・K6 を確かめる）。実装してよい。
- 作業場所: 実装の枝は release/out-of-scope-wide-buttons-impl。クラウドでは clone のあと `bash scripts/new-worktree.sh release/out-of-scope-wide-buttons-impl` で origin/main から場所を作る。その場所で `git merge --no-edit origin/release/out-of-scope-wide-buttons` を流し、設計の commit を取り込んでから作業する（clone のまま commit しない）。
- 触るファイルは 2 本だけ: `frontend/src/pages/inbox/InboxMessageThread.tsx`（変える）・`frontend/src/pages/inbox/InboxMessageThread.wideActions.test.tsx`（新しく作る）。ほかは触らない（CSS・ja.json・en.json・スマホの 2 ファイル・サーバー・ADR・docs も触らない）。

## 0. 着手前の実物点検（違ったら止めて BLOCKED: で返す）

1. `frontend/src/pages/inbox/InboxMessageThread.tsx` に、§1 の「変更前」が 1 字も違わずに 1 か所だけあること。
2. 同じファイルの props に `handleExclude: (targetLeadId?: number) => Promise<void>;` と `handleRestore: (targetLeadId?: number) => Promise<void>;` があり、分割代入で `handleExclude, handleRestore` を受けていること。
3. 同じファイルで `INBOX_ACTION_ICONS.exclude` と `INBOX_ACTION_ICONS.restore` が既に使われていること（会話の上のメニューの中）。
4. `frontend/src/locales/ja.json` に `"exclude": "対象外にする"` と `"restoreFromOutOfScope": "対象外から戻す"` があること（読むだけ・変えない）。
5. `frontend/src/pages/inbox/InboxMessageThread.discordSendError.test.tsx` があること（試験のモックの作法の手本）。

## 1. `frontend/src/pages/inbox/InboxMessageThread.tsx`

変更前（1 か所）:

```tsx
        <div className="inbox-thread-actions">
          <button type="button" className="inbox-thread-action-btn"
            onClick={() => handleMarkUnread()}
            aria-label={t("inbox.markUnread")} data-tooltip={t("inbox.markUnread")}>
            <INBOX_ACTION_ICONS.markUnread size={ICON.base} weight="fill" aria-hidden="true" />
          </button>
        </div>
```

変更後:

```tsx
        <div className="inbox-thread-actions">
          <button type="button" className="inbox-thread-action-btn"
            onClick={() => handleMarkUnread()}
            aria-label={t("inbox.markUnread")} data-tooltip={t("inbox.markUnread")}>
            <INBOX_ACTION_ICONS.markUnread size={ICON.base} weight="fill" aria-hidden="true" />
          </button>
          {(selectedConversation?.lead_status ?? leadDetail?.status) === "out_of_scope" ? (
            <button type="button" className="inbox-thread-action-btn"
              onClick={() => handleRestore()}
              aria-label={t("inbox.restoreFromOutOfScope")} data-tooltip={t("inbox.restoreFromOutOfScope")}>
              <INBOX_ACTION_ICONS.restore size={ICON.base} weight="fill" aria-hidden="true" />
            </button>
          ) : (
            <button type="button" className="inbox-thread-action-btn"
              onClick={() => handleExclude()}
              aria-label={t("inbox.exclude")} data-tooltip={t("inbox.exclude")}>
              <INBOX_ACTION_ICONS.exclude size={ICON.base} weight="fill" aria-hidden="true" />
            </button>
          )}
        </div>
```

## 2. `frontend/src/pages/inbox/InboxMessageThread.wideActions.test.tsx`（新規）

- 先頭のモック（react-router-dom・react-i18next の t はキーをそのまま返す・usePermissions・useIsMobile は false・../../lib/api）と `renderThread` は `frontend/src/pages/inbox/InboxMessageThread.discordSendError.test.tsx` と同じ形で書く。props には `handleRestore: vi.fn()` も入れる。`sendError` は null、`draft` と `trimmedDraft` は空文字にする。
- 試験 (a): `selectedConversation: { lead_id: 1, lead_status: "lead" }` で描く。`screen.getAllByLabelText("inbox.exclude")` が 1 つ。押すと `handleExclude` が 1 回呼ばれる。`screen.queryByLabelText("inbox.restoreFromOutOfScope")` は null。
- 試験 (b): `selectedConversation: { lead_id: 1, lead_status: "out_of_scope" }` で描く。`inbox.restoreFromOutOfScope` のボタンが 1 つ。押すと `handleRestore` が 1 回呼ばれる。`inbox.exclude` は null。
- 試験 (c): `selectedConversation: null`・`leadDetail: { status: "out_of_scope" }` でも (b) と同じく戻すボタンが出る。
- メニュー（「その他の操作」）は開かないので、メニューの中の同じ文言とは重ならない。

## 3. 確かめ

- `cd frontend && npx vitest run src/pages/inbox/InboxMessageThread.wideActions.test.tsx src/pages/inbox/InboxMessageThread.discordSendError.test.tsx src/pages/inbox/useInboxState.excludeRestore.test.tsx` が全部通る。
- `cd frontend && npx tsc --noEmit -p .` と `cd frontend && npx eslint src/pages/inbox/InboxMessageThread.tsx src/pages/inbox/InboxMessageThread.wideActions.test.tsx` が 0 件。
- `git diff --name-only origin/main...HEAD` に、上の 2 本と設計の commit の 2 本（design.md・このカード）以外が無い。

## 4. 渡し方

- commit は 1 つ（文は Write でファイルにし `git commit -F` で流す）。`git push -u origin release/out-of-scope-wide-buttons-impl`。PR は作らない。
- 終わりの一行は 「DONE: 」の後ろに commit の 40 桁、または「BLOCKED: 」の後ろに理由。

END OF CARD
