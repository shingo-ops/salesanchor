# 実装カード 便2: 確認画面が開いている間は返信欄にリンクを入れない

- 設計: `docs/handoff/karte-link-to-composer/design.md` §11（Opus 自己審査 APPROVE: 同 §11-5）
- ブランチ: `release/karte-link-dialog-guard`（書類の commit が既に載っている）
- 区分: 画面（frontend）だけ。backend・migrations・scripts・.github は触らない
- PO 承認: 便1の承認（2026-12-23「1」＋「PRマージ、デプロイまで完走させてくれ」）の範囲の不具合直し

## 0. 読んだ節と照合（Opus）

- guards/00-common.md: 1手順1コマンド・出力に上限・sleep で待たない・gh run view を使わない → §0-1・§4 に反映。
- guards/03-file.md: 新しいファイルは丸ごと書く・既存ファイルは1か所ずつ → 新規の試験は Write、ほかは Edit。
- guards/04-worktree.md: 作業場所は new-worktree.sh で作る・push は `-u origin HEAD` の形 → §0-1・§5 に反映。

## 0-1. 守ること

- 1手順1コマンド。出力は `| tail -40` などで上限を付ける。sleep で待たない。
- 既存ファイルは Edit、新しいファイルは Write。
- 作業場所は `bash scripts/new-worktree.sh` で作る（clone のまま commit しない）。
- 着手したら最初の返事の1行目に「受領確認: 便2 確認画面中のリンク」と書く。

## 1. 先に確かめる実物（違えば BLOCKED。行番号だけの違いは続けてよい）

| ファイル | 行 | 今の中身 |
|---|---|---|
| `frontend/src/pages/inbox/useInboxState.ts` | 144 | `insertRegistrationLink: (leadId: number, type: RegistrationLinkType, url: string) => boolean;` |
| `frontend/src/pages/inbox/useInboxState.ts` | 846 | `if (composer.leadId !== leadId \|\| !composer.ready) return false;` |
| `frontend/src/pages/inbox/InboxMessageThread.tsx` | 214 | `const [showOutboundPreview, setShowOutboundPreview] = useState(false);` |
| `frontend/src/pages/inbox/InboxMessageThread.tsx` | 217 | `const [showSendGuardDialog, setShowSendGuardDialog] = useState(false);` |
| `frontend/src/pages/inbox/InboxPage.tsx` | 251 | `deleteReaction={state.deleteReaction}` |
| `frontend/src/pages/inbox/InboxKartePanel.tsx` | 398 | `setRegLink(res.registration_url);` |

## 2. 触るファイル（これ以外は触らない）

### (1) 変更 `frontend/src/pages/inbox/useInboxState.ts`

- 144行の直後に型を足す:

```ts
  /** 送信前の確認画面（翻訳・送信の確認）が開いているかを知らせる。開いている間はリンクを返信欄へ入れない */
  setOutboundConfirmOpen: (open: boolean) => void;
```

- `insertRegistrationLink` の説明の行（`/** 返信欄に入れたら true。` で始まる行）の直前に足す:

```ts
  // 確認画面を見ている間に返信欄が変わると、確かめていない文が送られるか、送られずに消える（design.md §11）
  const outboundConfirmOpenRef = useRef(false);
  const setOutboundConfirmOpen = useCallback((open: boolean) => {
    outboundConfirmOpenRef.current = open;
  }, []);
```

- 説明の行を `/** 返信欄に入れたら true。別の人の会話・送れない・送信中・画像あり・確認画面が開いている時は何もせず false。 */` にする。
- 判定の行を次にする:

```ts
    if (composer.leadId !== leadId || !composer.ready || outboundConfirmOpenRef.current) return false;
```

- 返す値の `insertRegistrationLink,` の直後に `setOutboundConfirmOpen,` を足す。

### (2) 変更 `frontend/src/pages/inbox/InboxMessageThread.tsx`

- Props の `deleteReaction` の型の直後に足す:

```ts
  /** 送信前の確認画面が開いているかを知らせる（useInboxState の setOutboundConfirmOpen をそのまま渡す） */
  onOutboundConfirmOpenChange: (open: boolean) => void;
```

- 引数の `sendReaction, deleteReaction,` を `sendReaction, deleteReaction, onOutboundConfirmOpenChange,` にする。
- `showSendGuardDialog` の `useState` の直後に足す:

```tsx
  // 確認画面を見ている間は、カルテのリンクを返信欄へ入れさせない
  const outboundConfirmOpen = showOutboundPreview || showSendGuardDialog;
  useEffect(() => {
    onOutboundConfirmOpenChange(outboundConfirmOpen);
    return () => onOutboundConfirmOpenChange(false);
  }, [outboundConfirmOpen, onOutboundConfirmOpenChange]);
```

### (3) 変更 `frontend/src/pages/inbox/InboxPage.tsx`

- `deleteReaction={state.deleteReaction}` の直後に `onOutboundConfirmOpenChange={state.setOutboundConfirmOpen}` を足す。

### (4) 変更 `frontend/src/pages/inbox/InboxKartePanel.tsx`

- `generateLink` の `else` の中を次にする（ほかの行は変えない）:

```tsx
        // 返信欄に入れられない時は、リンクとコピーを出す。待つ間にメニューが閉じていても見えるように開く
        setRegLink(res.registration_url);
        setMenuOpen(true);
        toast.info(t("registration.linkReady"));
```

### (5) 文言 `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`

- `registration` の `linkInserted` の直後に、両方で同じ位置に足す。

ja:
```json
    "linkReady": "リンクを作りました。カルテの「⋯」を開くとコピーできます。",
```

en:
```json
    "linkReady": "The link is ready. Open the ⋯ menu in the customer panel to copy it.",
```

### (6) 試験（題は英語。lint `local/no-japanese-literal`）

- 変更 `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx`: 2つ足す。今ある試験は変えない。
  - `returns false while a confirmation screen is open`: 返信欄に `Hello` を入れ、`act(() => view.result.current.setOutboundConfirmOpen(true))` のあと `insert(view, 1)` が `false`、返信欄は `Hello` のまま。`setOutboundConfirmOpen(false)` のあとは `true` になり、文が足される。`sendMessageMock` は0回。
  - `returns false while a message is being sent`: `sendMessageMock` を手で終わらせる Promise にし、返信欄に `Hello` を入れて `submitSend()` を呼ぶ。`sending` が `true` になったら `insert(view, 1)` が `false`、返信欄は `Hello` のまま。最後に Promise を終わらせ、`sending` が `false` に戻るまで待つ。
- 新規 `frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx`: mock と props は `frontend/src/pages/inbox/InboxMessageThread.wideActions.test.tsx` の書き方に合わせる。`./OutboundTranslationPreview` は、`onClose` を呼ぶ `close-preview` ボタンだけの部品に差し替える（export の形は実物に合わせる）。`onOutboundConfirmOpenChange` は `vi.fn()`。
  - `reports open and closed for the translation preview`: `draft`・`trimmedDraft` を `Hello` にし、`translation.outbound.buttonTitle` のボタンを押すと最後の呼び出しが `true`、`close-preview` を押すと最後の呼び出しが `false`。
  - `reports open and closed for the send confirmation`: `draft`・`trimmedDraft` をひらがなの文、`recipientLanguageSetting` を `auto` にし、送信ボタンを押すと最後の呼び出しが `true`、`translation.sendGuard.cancel` を押すと最後の呼び出しが `false`。ひらがなは `"\u3042"` のように書く。
  - `reports closed when the thread goes away while open`: 開いたまま `unmount` すると最後の呼び出しが `false`。
- 変更 `frontend/src/pages/inbox/InboxMessageThread.wideActions.test.tsx`・`frontend/src/pages/inbox/InboxMessageThread.discordSendError.test.tsx`: props の `deleteReaction: vi.fn(),` の直後に `onOutboundConfirmOpenChange: vi.fn(),` を足すだけ。
- 変更 `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`: `toast` の差し替えに `info: vi.fn()` と `beforeEach` の `mockReset` を足す。今ある試験の確かめは変えない。足す試験:
  - `opens the closed menu again and tells where the link is`: 発行を手で終わらせる Promise にし、`onInsertLink` は `false`。発行を押したあと `fireEvent.mouseDown(document.body)` でメニューが閉じるのを確かめ、発行を終わらせると、リンクとコピーのボタンが見え、`toast.info` が1回。
  - `passes the link type for each menu item`: `it.each` で `ADD_ADDRESS`→`add_address`、`CHANGE_BILLING`→`change_billing`。`renderBar("lead", true, onInsertLink)` で押すと、`api.post` が `("/registration-tokens", { lead_id: 1, type })`、`onInsertLink` が `(1, type, URL)` で1回ずつ。
- 変更 `frontend/tests-e2e/karte-visual-gate.spec.ts`: `[karte-link]` の試験の `toHaveValue` の直後に、次の2行を足す（`sendCount` の確かめはその後に残す）:

```ts
    await expect(page.getByRole("menu")).toHaveCount(0);
    await page.waitForLoadState("networkidle");
```

### 触らない

- CSS・`frontend/src/components/`・`frontend/src/pages/inbox/OutboundTranslationPreview.tsx`・backend・migrations・scripts・`.github/`・見た目の基準画像（`*.png`）。

## 3. 想定分岐

| 起きたこと | すること |
|---|---|
| §1 の中身が違う | BLOCKED: |
| 今ある試験が、props の不足以外の理由で落ちる | NEEDS_DECISION:（文面そのまま）。今ある確かめを書き換えて通さない |
| `InboxMessageThread` を描画する試験がほかにもあり、props の不足で落ちる | 同じ1行を足してよい。ファイル名を最後に書く |
| lint の react-hooks の決まりが ref の書き方で落ちる | NEEDS_DECISION:（文面そのまま） |
| lint・型が import の並び・未使用・型だけで落ちる | 文面どおり直してよい |
| `networkidle` に届かず試験が時間切れになる | その行を `await page.waitForTimeout(500);` に替えてよい。替えたことを最後に書く |
| Playwright のブラウザが入らず画面点検を動かせない | その文面を書いて続ける（CI で動く）。動いたと書かない |
| 触っていないファイルの理由で検査が落ちる | 検査名と文面を書いて続ける。直さない |
| `npm ci` が通らない | BLOCKED: |

## 4. 確かめの命令（frontend で上から1つずつ）

1. `npm ci 2>&1 | tail -5`
2. §2 を入れる
3. `npx vitest run src/pages/inbox 2>&1 | tail -40`
4. `npm run check:all 2>&1 | tail -40`
5. `npm run lint 2>&1 | tail -40`（無ければ飛ばす）
6. `npm run build 2>&1 | tail -20`
7. `npx playwright test tests-e2e/karte-visual-gate.spec.ts -g "karte-link" 2>&1 | tail -30`
8. 新しい試験が本当に見張っているかの確かめ: (1) の判定の `|| outboundConfirmOpenRef.current` を一時的に消し、`npx vitest run src/pages/inbox/useInboxState.insertLink.test.tsx 2>&1 | tail -30` で1件落ちることを見てから元に戻す
9. `git status --short` → §2 の12ファイルだけ（作業場所の登録ファイルは除く）

## 5. 終わり方

- commit を1つ作り（文は `fix: keep karte links out of the reply box while a confirmation is open`、末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git log --oneline -1` で確かめてから `git push -u origin HEAD:release/karte-link-dialog-guard` で push する。PR は作らない。
- 停止するときは、止まった命令とその文面をそのまま書き、最後の行を `BLOCKED: 理由` か `NEEDS_DECISION: 理由` にする。
- うまくいったら最後の行を `DONE: <sha>` にする。

END OF CARD
