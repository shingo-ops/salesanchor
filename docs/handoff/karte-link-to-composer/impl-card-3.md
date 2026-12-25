# 実装カード 便3: 返信欄に入れなかった理由を知らせに出す

- 設計: `docs/handoff/karte-link-to-composer/design.md` §12（Opus 自己審査 APPROVE: 同 §12-5）
- ブランチ: `release/karte-link-reason`（書類の commit が既に載っている）
- 区分: 画面（frontend）だけ。backend・migrations・scripts・.github は触らない
- PO 承認: 2026-12-26「1」（理由も出すように直す）

## 0. 読んだ節と照合（Opus）

- guards/00-common.md: 1手順1コマンド・出力に上限・sleep で待たない・gh run view を使わない → §0-1・§4 に反映。
- guards/03-file.md: 既存ファイルは1か所ずつ → 全部 Edit。
- guards/04-worktree.md: 作業場所は new-worktree.sh で作る・push は `-u origin HEAD` の形 → §0-1・§5 に反映。

## 0-1. 守ること

- 1手順1コマンド。出力は `| tail -40` などで上限を付ける。sleep で待たない。
- 作業場所は `bash scripts/new-worktree.sh` で作る（clone のまま commit しない）。
- 着手したら最初の返事の1行目に「受領確認: 便3 入れなかった理由」と書く。

## 1. 先に確かめる実物（違えば BLOCKED。行番号だけの違いは続けてよい）

| ファイル | 行 | 今の中身 |
|---|---|---|
| `frontend/src/pages/inbox/useInboxState.ts` | 145 | `insertRegistrationLink: (leadId: number, type: RegistrationLinkType, url: string) => boolean;` |
| `frontend/src/pages/inbox/useInboxState.ts` | 836 | `const composerRef = useRef({ leadId: selectedLeadId, ready: false, language: recipientLanguageSetting });` |
| `frontend/src/pages/inbox/useInboxState.ts` | 854 | `if (composer.leadId !== leadId \|\| !composer.ready \|\| outboundConfirmOpenRef.current) return false;` |
| `frontend/src/pages/inbox/InboxKartePanel.tsx` | 392 | `if (onInsertLink(leadId, type, res.registration_url)) {` |
| `frontend/src/pages/inbox/InboxKartePanel.tsx` | 399 | `toast.info(t("registration.linkReady"));` |

## 2. 触るファイル（これ以外は触らない）

### (1) 変更 `frontend/src/pages/inbox/registrationLinkMessage.ts`

- `RegistrationLinkType` の直後に足す:

```ts
/** 返信欄へ入れた結果。cannot_send は送れない会話、not_now は送信中・画像あり・確認画面・読み込み中・別の人の会話 */
export type RegistrationLinkInsertResult = "inserted" | "cannot_send" | "not_now";
```

### (2) 変更 `frontend/src/pages/inbox/useInboxState.ts`

- 145行と `insertRegistrationLink` の本体の戻り値の型を `boolean` から `RegistrationLinkInsertResult` にする（import も足す）。
- `composerRef` の初めの値に `cannotSend: false` を足し、`useEffect` の中を次にする（依存の配列は変えない）:

```ts
    const loaded = messagesData?.lead?.id === selectedLeadId;
    composerRef.current = {
      leadId: selectedLeadId,
      ready: canSend && !sending && !attachedFile && loaded,
      // 読み込み前も canSend は偽になる。読み込み済みの時だけ「送れない」と言う
      cannotSend: loaded && !canSend,
      language: recipientLanguageSetting,
    };
```

- 説明の行と判定を次にする。文を作る行・`setDraft`・`closeKartePanel()` は変えず、最後の `return true;` を `return "inserted";` にする:

```ts
  /** 送れない会話は cannot_send、別の人の会話・送信中・画像あり・確認画面が開いている時は not_now を返し、返信欄は変えない。 */
```

```ts
    if (composer.leadId !== leadId) return "not_now";
    if (composer.cannotSend) return "cannot_send";
    if (!composer.ready || outboundConfirmOpenRef.current) return "not_now";
```

### (3) 変更 `frontend/src/pages/inbox/InboxKartePanel.tsx`

- `insertRegistrationLink` と `onInsertLink` の型の戻り値を `boolean` から `RegistrationLinkInsertResult` にする（import も足す）。
- `generateLink` の `if (onInsertLink(…)) { … } else { … }` を次にする:

```tsx
      const result = onInsertLink(leadId, type, res.registration_url);
      if (result === "inserted") {
        setMenuOpen(false);
        toast.success(t("registration.linkInserted"));
      } else {
        // 返信欄に入れられない時は、リンクとコピーを出す。待つ間にメニューが閉じていても見えるように開く
        setRegLink(res.registration_url);
        setMenuOpen(true);
        if (result === "cannot_send") {
          // 理由が無いと故障に見える（design.md §12）。2文あるので長めに出す
          toast.info(t("registration.linkNotInserted"), { description: t("registration.linkReady"), duration: 8000 });
        } else {
          toast.info(t("registration.linkReady"));
        }
      }
```

### (4) 文言 `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`

- `registration` の `linkReady` の直後に、両方で同じ位置に足す。

ja:
```json
    "linkNotInserted": "この会話には今は送れないため、返信欄には入れていません。",
```

en:
```json
    "linkNotInserted": "You can't send to this conversation right now, so the link is not in the reply box.",
```

### (5) 試験（題は英語。lint `local/no-japanese-literal`）

- 変更 `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx`
  - `insert` の補助関数の戻り値を `RegistrationLinkInsertResult` にする。
  - 今ある確かめの `insert(...)` の `toBe(true)` は `toBe("inserted")` にする。`insert(...)` の `toBe(false)` は、送れない会話の1件（`returns false when the conversation cannot be sent to`）だけ `toBe("cannot_send")`、ほかは `toBe("not_now")` にする。題の `false`・`true` も値に合わせる。`canSend`・`sending` の確かめと、返信欄・送信0回の確かめは変えない。
  - 足す試験 `returns not_now while the conversation is still loading`: `getMessagesMock` を手で終わらせる Promise にし、`setup()` を使わず `renderHook` して `selectedLeadId` が `1` になるのを待つ。`insert(view, 1)` が `"not_now"`、返信欄は空。最後に Promise を `mockMessages(true)` と同じ形の値で終わらせ、`messagesData?.lead?.id` が `1` になるまで待つ。
- 変更 `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`
  - `onInsertLink` の差し替えの `true` は `"inserted"`、`false` は `"not_now"` にする。型は `vi.fn((): RegistrationLinkInsertResult => "inserted")` の形にする。今ある確かめは変えない。
  - `opens the closed menu again and tells where the link is` に、`toast.info` が `(lookup("registration.linkReady"))` だけで呼ばれた確かめを足す。
  - 足す試験 `tells why the link is not in the reply box when the conversation cannot be sent to`: `onInsertLink` は `"cannot_send"`。発行を押すと、リンクとコピーのボタンが見え、`toast.info` が1回、引数は `(lookup("registration.linkNotInserted"), { description: lookup("registration.linkReady"), duration: 8000 })`。`toast.success` は0回。

### (6) 追加: 画面点検と、部屋の無い Discord の試験（(1)〜(5) の commit のあとに足す）

- 変更 `frontend/tests-e2e/karte-visual-gate.spec.ts`: 今ある `[karte-link]` の直後に1件足す。今ある1件と基準の画像は変えない。

```ts
  test("[karte-link] Tells why the link is not in the reply box when the conversation cannot be sent to", async ({ page }) => {
    const leadId = leadShinkiNoDeal.id as number;
    const registrationUrl = "https://app.salesanchor.jp/register/e2e-token";
    let sendCount = 0;
    page.on("request", (req) => {
      if (req.method() === "POST" && new URL(req.url()).pathname === `/api/v1/leads/${leadId}/messages`) {
        sendCount += 1;
      }
    });

    await renderKarte(page, leadShinkiNoDeal, leadStatsEmpty, {
      [`GET /leads/${leadId}/messages`]: {
        messages: [],
        lead: {
          id: leadId,
          lead_code: leadShinkiNoDeal.lead_code,
          customer_name: leadShinkiNoDeal.customer_name,
          platform: "messenger",
        },
        messaging_window: {
          last_inbound_at: null,
          expires_at: null,
          can_send_response: false,
          requires_human_agent_tag: false,
          can_send_at_all: false,
        },
      },
      "POST /registration-tokens": { registration_url: registrationUrl },
    });

    await page.locator('[data-testid="karte-action-overflow"]').click();
    await page.getByRole("menuitem").first().click();

    const toast = page.locator(".sa-toast");
    await expect(toast).toHaveCount(1);
    // eslint-disable-next-line local/no-japanese-literal -- asserting i18n output
    await expect(toast.locator(".sa-toast__title")).toHaveText("この会話には今は送れないため、返信欄には入れていません。");
    // eslint-disable-next-line local/no-japanese-literal -- asserting i18n output
    await expect(toast.locator(".sa-toast__desc")).toHaveText("リンクを作りました。カルテの「⋯」を開くとコピーできます。");

    const linkBox = page.locator(".karte-overflow-link");
    await expect(linkBox.getByRole("link", { name: registrationUrl })).toBeVisible();
    await expect(linkBox.getByRole("button")).toBeVisible();
    await expect(page.locator(".inbox-textarea")).toHaveValue("");
    await page.waitForLoadState("networkidle");
    expect(sendCount).toBe(0);
  });
```

- 変更 `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx`: `returns cannot_send when the conversation cannot be sent to` の直後に `returns cannot_send for Discord without a channel` を足す。先に `useInboxState.ts` で `canSend` と `discordChannelMissing` の決まり方を読み、送れる期限は有り（`can_send_at_all: true`）・Discord・部屋なしの仮データにする。確かめは `discordChannelMissing` が `true`、`insert(view, 1)` が `"cannot_send"`、返信欄は空、送信0回。今ある試験の仮データは変えない。

### 触らない

- CSS・`frontend/src/components/`・`frontend/src/pages/inbox/InboxPage.tsx`・`frontend/src/pages/inbox/InboxMessageThread.tsx`・`frontend/tests-e2e/` の (6) 以外・backend・migrations・scripts・`.github/`・`*.png`。

## 3. 想定分岐

| 起きたこと | すること |
|---|---|
| §1 の中身が違う | BLOCKED: |
| 今ある試験が、戻り値の値の違い以外の理由で落ちる | NEEDS_DECISION:（文面そのまま）。今ある確かめを書き換えて通さない |
| lint の react-hooks の決まりが落ちる | NEEDS_DECISION:（文面そのまま） |
| lint・型が import の並び・未使用・型だけで落ちる | 文面どおり直してよい |
| Playwright のブラウザが入らず画面点検を動かせない | その文面を書いて続ける（CI で動く）。動いたと書かない |
| 触っていないファイルの理由で検査が落ちる | 検査名と文面を書いて続ける。直さない |
| `npm ci` が通らない | BLOCKED: |

## 4. 確かめの命令（frontend で。3〜6 は互いに独立なので並行でよい）

1. `npm ci 2>&1 | tail -5`
2. §2 を入れる
3. `npx vitest run src/pages/inbox 2>&1 | tail -40`
4. `npm run check:all 2>&1 | tail -40`
5. `npm run lint 2>&1 | tail -40`（無ければ飛ばす）
6. `npm run build 2>&1 | tail -20`
7. `npx playwright test tests-e2e/karte-visual-gate.spec.ts -g "karte-link" 2>&1 | tail -30`
8. 新しい試験が本当に見張っているかの確かめ: `cannotSend: loaded && !canSend` を一時的に `cannotSend: !canSend` にし、`npx vitest run src/pages/inbox/useInboxState.insertLink.test.tsx 2>&1 | tail -30` で足した1件が落ちることを見てから元に戻す
9. `git status --short` → §2 の (1)〜(5) は7ファイルだけ、(6) は2ファイルだけ（作業場所の登録ファイルは除く）

## 5. 終わり方

- commit を1つ作り（文は `fix: tell why a karte link is not in the reply box`、末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git log --oneline -1` で確かめてから `git push -u origin HEAD:release/karte-link-reason` で push する。PR は作らない。
- 停止するときは、止まった命令とその文面をそのまま書き、最後の行を `BLOCKED: 理由` か `NEEDS_DECISION: 理由` にする。
- うまくいったら最後の行を `DONE: <sha>` にする。

END OF CARD
