# 実装カード 便4: 理由をメニューの注意書きにし、リンクの左右に余白を作る

- 設計: `docs/handoff/karte-link-to-composer/design.md` §13（Opus 自己審査 APPROVE: 同 §13-6）
- ブランチ: `release/karte-link-note`（書類の commit が既に載っている）
- 区分: 画面（frontend）だけ
- PO 承認: 2026-12-28 の修正の指示2点

## 0. 守ること

- 1手順1コマンド。出力は `| tail -40` などで上限を付ける。sleep で待たない。既存ファイルは1か所ずつ Edit。
- 作業場所は `bash scripts/new-worktree.sh` で作る（clone のまま commit しない）。
- 最初の返事の1行目に「受領確認: 便4 注意書きと余白」と書く。

## 1. 先に確かめる実物（違えば BLOCKED。行番号だけの違いは続けてよい）

| ファイル | 今の中身 |
|---|---|
| `frontend/src/pages/inbox/InboxKartePanel.tsx` | `toast.info(t("registration.linkNotInserted"), { description: t("registration.linkReady"), duration: 8000 });` が1か所 |
| `frontend/src/pages/inbox/InboxKartePanel.tsx` | `<div className="karte-overflow-link" style={{ padding: "var(--spacing-2)"` で始まる行が1か所 |
| `frontend/src/components/Callout.tsx` | `variant`・`title`・`className` を受け、`warning` は `role="alert"` |
| `frontend/src/tokens.css` | `--space-2` は 8px、`--space-3` は 12px |

## 2. 触るファイル（4つだけ）

### (1) `frontend/src/pages/inbox/InboxKartePanel.tsx`

- `import { Callout } from "../../components/Callout";` を `Button` の import の次に足す。
- `regLink` の state の次に足す:

```tsx
  // 送れない会話なのでリンクだけを出した。注意書きはリンクと一緒に残す（design.md §13）
  const [linkBlocked, setLinkBlocked] = useState(false);
```

- `generateLink` の初めの `setRegLink(null);` の次に `setLinkBlocked(false);` を足す。
- `if (result === "cannot_send") { … } else { … }` を次にする:

```tsx
        if (result === "cannot_send") {
          // 理由が無いと故障に見える。消える知らせでなく、押した場所の下に残す（design.md §13）
          setLinkBlocked(true);
        } else {
          toast.info(t("registration.linkReady"));
        }
```

- リンクの枠の先頭を次にする（`Button` は変えない。`style` は消す）:

```tsx
            <div className="karte-overflow-link">
              {linkBlocked && (
                <div className="karte-overflow-link__note">
                  <Callout variant="warning" title={t("registration.linkNotInserted")} />
                </div>
              )}
              <a className="karte-overflow-link__url" href={regLink} target="_blank" rel="noopener noreferrer">{regLink}</a>
```

### (2) `frontend/src/pages/inbox/InboxPage.css`

- `.karte-overflow-menu button:hover { … }` の次に足す:

```css
/* 発行したリンク。左右はメニューの各行の文字と同じ位置にそろえる */
.karte-overflow-link__note { padding: var(--space-2) var(--space-3) 0; }
.karte-overflow-link__url {
  display: block;
  padding: var(--space-2) var(--space-3);
  word-break: break-all;
}
```

### (3) `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`（題は英語）

- `tells why the link is not in the reply box when the conversation cannot be sent to`: `toast.info` の確かめを0回に変え、`screen.getByRole("alert").textContent` が `lookup("registration.linkNotInserted")` である確かめを足す。並びも確かめる: 発行のボタン→注意書き→リンクの順（`compareDocumentPosition` と `Node.DOCUMENT_POSITION_FOLLOWING`）。
- 足す `keeps the note with the link when the menu is closed and opened again`: `cannot_send` で発行→`fireEvent.mouseDown(document.body)` でメニューが消える→「⋯」を押す→注意書きとリンクが両方ある。
- 足す `removes the note when the link goes into the reply box on the next try`: 1回目 `cannot_send`、2回目 `inserted`。2回目のあと「⋯」を開くと、注意書きもリンクも無い。
- `opens the closed menu again and tells where the link is`（`not_now`）に、`screen.queryByRole("alert")` が無い確かめを足す。

### (4) `frontend/tests-e2e/karte-visual-gate.spec.ts`

- `[karte-link]` 2件目の `.sa-toast` の確かめ（`const toast` から `.sa-toast__desc` の行まで）を次に置きかえる。残りの確かめは変えない:

```ts
    await expect(page.locator(".sa-toast")).toHaveCount(0);
    const menu = page.locator(".karte-overflow-menu");
    const note = menu.getByRole("alert");
    // eslint-disable-next-line local/no-japanese-literal -- asserting i18n output
    await expect(note).toHaveText("この会話には今は送れないため、返信欄には入れていません。");
```

- `const linkBox` の2つの `toBeVisible` のあとに足す:

```ts
    // The note sits between the menu item and the link, and the link text keeps 12px on both sides.
    const box = await menu.evaluate((el) => {
      const range = document.createRange();
      range.selectNodeContents(el.querySelector(".karte-overflow-link a") as Element);
      const text = range.getBoundingClientRect();
      const frame = el.getBoundingClientRect();
      const item = (el.querySelector(".karte-overflow-item") as Element).getBoundingClientRect();
      const alert = (el.querySelector("[role=alert]") as Element).getBoundingClientRect();
      return {
        left: text.left - frame.left,
        right: frame.right - text.right,
        itemToNote: alert.top - item.bottom,
        noteToLink: text.top - alert.bottom,
      };
    });
    expect(box.left).toBeGreaterThanOrEqual(12);
    expect(box.right).toBeGreaterThanOrEqual(12);
    expect(box.itemToNote).toBeGreaterThanOrEqual(0);
    expect(box.noteToLink).toBeGreaterThanOrEqual(0);
```

### 触らない

- 文言の JSON・`frontend/src/components/`・`frontend/src/pages/inbox/useInboxState.ts`・`frontend/src/tokens.css`・ほかの定義の無い変数・backend・migrations・scripts・`.github/`・`*.png`。

## 3. 想定分岐

| 起きたこと | すること |
|---|---|
| §1 の中身が違う・`npm ci` が通らない | BLOCKED: |
| 今ある試験が、知らせから注意書きに変わったこと以外の理由で落ちる | NEEDS_DECISION:（文面そのまま） |
| CSS の検査（色・固定値・クラス名）が落ちる | NEEDS_DECISION:（文面そのまま）。除外の印を付けない |
| lint・型が import の並び・未使用・型だけで落ちる | 文面どおり直してよい |
| Playwright のブラウザが入らない | その文面を書いて続ける（CI で動く）。動いたと書かない |
| 触っていないファイルの理由で検査が落ちる | 検査名と文面を書いて続ける |

## 4. 確かめの命令（frontend で。4〜7 は互いに独立なので並行でよい）

1. `npm ci 2>&1 | tail -5`
2. `npm run generate:api-types 2>&1 | tail -5`
3. §2 を入れる
4. `npx vitest run src/pages/inbox 2>&1 | tail -40`
5. `npm run check:all 2>&1 | tail -40`
6. `npm run lint 2>&1 | tail -40`
7. `npm run build 2>&1 | tail -20`
8. `npx playwright test tests-e2e/karte-visual-gate.spec.ts -g "karte-link" 2>&1 | tail -30`
9. 8 が動いた時だけ: `.karte-overflow-link__url` の `padding` を一時的に消して 8 が落ちることを見てから、元に戻す
10. `git status --short` → §2 の4ファイルだけ（作業場所の登録ファイルは除く）

## 5. 終わり方

- commit を1つ作り（文は `fix: show the karte link reason as a note in the menu`、末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git log --oneline -1` で確かめてから `git push -u origin HEAD:release/karte-link-note` で push する。PR は作らない。
- 最後の行は `DONE: <sha>`・`BLOCKED: 理由`・`NEEDS_DECISION: 理由` のどれか。止まった時は命令とその文面をそのまま書く。

END OF CARD
