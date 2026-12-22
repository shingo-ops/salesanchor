# 実装カード 便1: カルテで発行したリンクを返信欄へ入れる

- 設計: `docs/handoff/karte-link-to-composer/design.md` §3（Opus 自己審査 APPROVE: 同 §9）
- ブランチ: `release/karte-link-to-composer`（origin/main 83ca3a2f7 起点・書類の commit が既に載っている）
- 区分: 画面（frontend）だけ。backend・migrations・scripts・.github は触らない
- PO 承認: 2026-12-23「1」（返信欄に入れて担当者が送る）＋「PRマージ、デプロイまで完走させてくれ」

## 0. 読んだ節と照合（Opus）

- guards/00-common.md: 1手順1コマンド・出力に上限・sleep で待たない・gh run view を使わない → §0-1・§4 に反映。
- guards/03-file.md: 新しいファイルは丸ごと書く・既存ファイルは1か所ずつ → §2 (1) と新規の試験は Write、ほかは Edit。
- guards/04-worktree.md: 作業場所は new-worktree.sh で作る・push は `-u origin HEAD` の形 → §0-1・§5 に反映。

## 0-1. 守ること

- 1手順1コマンド。出力は `| tail -40` などで上限を付ける。sleep で待たない。
- 既存ファイルは Edit、新しいファイルは Write。
- 作業場所は `bash scripts/new-worktree.sh` で作る（clone のまま commit しない）。
- 着手したら最初の返事の1行目に「受領確認: 便1 カルテのリンクを返信欄へ」と書く。

## 1. 先に確かめる実物（違えば BLOCKED。行番号だけの違いは続けてよい）

| ファイル | 行 | 今の中身 |
|---|---|---|
| `frontend/src/pages/inbox/InboxKartePanel.tsx` | 255 | `<ActionBar` （`key` なし） |
| `frontend/src/pages/inbox/InboxKartePanel.tsx` | 372 | `const generateLink = async (type: "register" \| "add_address" \| "change_billing") => {` |
| `frontend/src/pages/inbox/useInboxState.ts` | 298 | `const [draft, setDraft] = useState("");` |
| `frontend/src/pages/inbox/useInboxState.ts` | 824 | `const canSend = !!messagingWindow?.can_send_at_all && !discordChannelMissing;` |
| `frontend/src/pages/inbox/InboxPage.tsx` | 261 | `<InboxKartePanel` |

## 2. 触るファイル（これ以外は触らない）

### (1) 新規 `frontend/src/pages/inbox/registrationLinkMessage.ts`

```ts
import type { i18n as I18nInstance } from "i18next";

/** 発行できるリンクの種類（backend の POST /registration-tokens の type と同じ） */
export type RegistrationLinkType = "register" | "add_address" | "change_billing";

const MESSAGE_KEYS: Record<RegistrationLinkType, string> = {
  register: "registration.linkMessage.register",
  add_address: "registration.linkMessage.addAddress",
  change_billing: "registration.linkMessage.changeBilling",
};

/**
 * 返信欄に入れる案内の文を作る。文は文言ファイルだけに置く。
 * 言語は相手に合わせる。「自動」は送信前の確認（ADR-142）と同じく日本語以外として扱い、英語にする。
 */
export function buildRegistrationLinkMessage(
  i18n: Pick<I18nInstance, "getFixedT">,
  type: RegistrationLinkType,
  url: string,
  recipientLanguage: "auto" | "ja" | "en",
): string {
  return i18n.getFixedT(recipientLanguage === "ja" ? "ja" : "en")(MESSAGE_KEYS[type], { url });
}
```

- 型の検査が `MESSAGE_KEYS[type]` や `getFixedT` の戻り値で落ちるときは、型の注記だけ直してよい（動きは変えない）。

### (2) 変更 `frontend/src/pages/inbox/useInboxState.ts`

- `useTranslation()` から `i18n` も受け取る。
- `canSend`（824行）と `sendDisabled` の後ろに足す:

```ts
  // カルテで発行したリンクを返信欄へ入れる（docs/handoff/karte-link-to-composer/design.md §3）。
  // リンクの発行を待つ間に会話や状態が変わるので、判定は ref の最新値で行う。
  const composerRef = useRef({ leadId: selectedLeadId, ready: false, language: recipientLanguageSetting });
  useEffect(() => {
    composerRef.current = {
      leadId: selectedLeadId,
      ready: canSend && !sending && !attachedFile && messagesData?.lead?.id === selectedLeadId,
      language: recipientLanguageSetting,
    };
  }, [selectedLeadId, canSend, sending, attachedFile, messagesData, recipientLanguageSetting]);

  /** 返信欄に入れたら true。別の人の会話・送れない・送信中・画像ありでは何もせず false。 */
  const insertRegistrationLink = useCallback((leadId: number, type: RegistrationLinkType, url: string): boolean => {
    const composer = composerRef.current;
    if (composer.leadId !== leadId || !composer.ready) return false;
    const message = buildRegistrationLinkMessage(i18n, type, url, composer.language);
    setDraft((prev) => (prev.trim() ? `${prev.trimEnd()}\n\n${message}` : message));
    closeKartePanel();
    return true;
  }, [i18n, closeKartePanel]);
```

- 返す値の型（110行付近の interface）と返す値に `insertRegistrationLink` を足す。
- `composerRef` という名前が既にあれば `linkComposerRef` にする。

### (3) 変更 `frontend/src/pages/inbox/InboxPage.tsx`

- `useInboxState()` から `insertRegistrationLink` を取り出し、`InboxKartePanel` の属性の最後に `insertRegistrationLink={insertRegistrationLink}` を足す。

### (4) 変更 `frontend/src/pages/inbox/InboxKartePanel.tsx`

- `Props` と引数に `insertRegistrationLink: (leadId: number, type: RegistrationLinkType, url: string) => boolean;` を足す。
- `<ActionBar` に `key={leadDetail.id}` と `onInsertLink={insertRegistrationLink}` を足す。
- `ActionBar` の props に `onInsertLink: (leadId: number, type: RegistrationLinkType, url: string) => boolean;` を足す。
- `import { toast } from "../../components/loading/Toast";` を足す。
- 部品が残っているかの ref と、`generateLink` の置き換え:

```tsx
  // 会話を切り替えると key でこの部品は消える。消えたあとに前の人の結果を画面へ出さない。
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);

  const generateLink = async (type: RegistrationLinkType) => {
    setRegLinkLoading(true);
    setRegLink(null);
    try {
      const res = await api.post("/registration-tokens", { lead_id: leadId, type }) as { registration_url: string };
      if (!mountedRef.current) return;
      if (onInsertLink(leadId, type, res.registration_url)) {
        setMenuOpen(false);
        toast.success(t("registration.linkInserted"));
      } else {
        // 返信欄に入れられない会話では、今までどおりリンクとコピーを出す
        setRegLink(res.registration_url);
      }
    } catch {
      if (mountedRef.current) toast.error(t("registration.linkCreateFailed"));
    } finally {
      if (mountedRef.current) setRegLinkLoading(false);
    }
  };
```

- ほかの行（ボタンの文・並び・見た目・class・style）は変えない。

### (5) 文言 `frontend/src/locales/ja.json`・`en.json`

- `registration` の `copyLink` の直後に、両方で同じ位置に足す。

ja:
```json
    "linkInserted": "返信欄にリンクを入れました。内容を確かめて送信してください。",
    "linkCreateFailed": "リンクを作れませんでした。画面を読み込み直して、もう一度お試しください。",
    "linkMessage": {
      "register": "お取引に必要な情報のご登録をお願いいたします。\n下のリンクから入力してください。リンクは1回だけ使えます。\n{{url}}",
      "addAddress": "配送先の住所を追加できます。\n下のリンクから入力してください。リンクは1回だけ使えます。\n{{url}}",
      "changeBilling": "請求先の住所を変更できます。\n下のリンクから入力してください。リンクは1回だけ使えます。\n{{url}}"
    },
```

en:
```json
    "linkInserted": "The link is in the reply box. Check the message, then send it.",
    "linkCreateFailed": "The link could not be created. Reload the page and try again.",
    "linkMessage": {
      "register": "Please register your details so we can process your orders.\nUse the link below. It can only be used once.\n{{url}}",
      "addAddress": "You can add a delivery address.\nUse the link below. It can only be used once.\n{{url}}",
      "changeBilling": "You can change your billing address.\nUse the link below. It can only be used once.\n{{url}}"
    },
```

### (6) 試験（題は英語。lint `local/no-japanese-literal`）

- 新規 `frontend/src/pages/inbox/registrationLinkMessage.test.ts`
  - `i18next` の `createInstance()` を本物の ja.json・en.json で初期化する（前例: `frontend/src/features/auth/RecoveryCodePrompt.test.tsx:37`）。
  - 3種類 × `ja`・`en`・`auto`。`ja` は ja.json の文、`en` と `auto` は en.json の文で、最後の行が URL そのものであること（`&`・`=` が化けない URL で試す）。
- 新規 `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx`
  - mock は `useInboxState.excludeRestore.test.tsx` の書き方に合わせる。`useTranslation` は `{ t: stableT, i18n: stableI18n }` を返し、`stableI18n.getFixedT` は `(lng) => (key, o) => \`${lng}|${key}|${o.url}\`` にする（どちらも試験の外で1回だけ作る）。
  - `getMessages` は `{ messages: [], lead: { id: 呼ばれた lead の id, platform: "messenger", … }, messaging_window: { can_send_at_all: true, … } }` を返す。
  - 確かめること: ①空の返信欄に入り `true` ②書きかけの文が残り、空行を挟んで後ろに足される ③別の lead の id では `false` で返信欄は変わらない ④`can_send_at_all: false` では `false` ⑤画像を付けていると `false` ⑥相手の言語を `ja` にすると `ja|…` が入り、自動では `en|…` ⑦どの場合も `sendMessage` が呼ばれない。
- 変更 `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`
  - `renderBar` に `onInsertLink` を足す（既定は `vi.fn(() => true)`）。今ある試験の中身は変えない。
  - 足す試験: ①`true` のとき、`onInsertLink` が `(1, "register", URL)` で1回呼ばれ、メニューが閉じ、`toast.success` が1回 ②`false` のとき、リンクと「コピー」が出る ③発行が失敗したとき `toast.error` が1回でメニューは開いたまま ④待つ間に部品が消えたら `onInsertLink` も `toast` も呼ばれない。
  - `toast` は `vi.mock("../../components/loading/Toast", …)`。ほかの export も要るなら `importOriginal` で残す。
- 変更 `frontend/tests-e2e/karte-visual-gate.spec.ts`
  - `renderKarte` に任意の第4引数 `extraMocks: MockMap = {}` を足し、`mocks` の最後に広げる。既存の呼び出しと見た目の画像は変えない。
  - 足す試験 `[karte-link] Register link goes into the reply box without sending`: リード段階・未登録の fixture（`registration_completed` が true でないこと）で、`GET /leads/{id}/messages` を送れる窓つき（`lead.id` も一致）で返し、`POST /registration-tokens` は `{ registration_url: "https://app.salesanchor.jp/register/e2e-token" }` を返す。「…」→ `role=menuitem` の1つ目を押す → `.inbox-textarea` の値に URL が入る。`POST /leads/{id}/messages` の通信が0回。

### 触らない

- CSS・`frontend/src/components/`・backend・migrations・scripts・`.github/`・見た目の基準画像（`*.png`）。

## 3. 想定分岐

| 起きたこと | すること |
|---|---|
| §1 の中身が違う | BLOCKED: |
| 今ある試験が落ちる | NEEDS_DECISION:（文面そのまま）。今ある試験を書き換えて通さない |
| lint の react-hooks の決まりが ref の書き方で落ちる | NEEDS_DECISION:（文面そのまま） |
| lint・型が import の並び・未使用・型だけで落ちる | 文面どおり直してよい |
| Playwright のブラウザが入らず画面点検を動かせない | その文面を書いて続ける（CI で動く）。動いたと書かない |
| 触っていないファイルの理由で検査が落ちる | 検査名と文面を書いて続ける。直さない |
| `npm ci` が通らない | BLOCKED: |

## 4. 確かめの命令（frontend で上から1つずつ）

1. `npm ci`
2. §2 を入れる
3. `npx vitest run src/pages/inbox 2>&1 | tail -40`
4. `npm run check:all 2>&1 | tail -40`
5. `npm run lint 2>&1 | tail -40`（無ければ飛ばす）
6. `npm run build 2>&1 | tail -20`
7. `npx playwright test tests-e2e/karte-visual-gate.spec.ts -g "karte-link" 2>&1 | tail -30`
8. `git status --short` → §2 の10ファイルだけ（作業場所の登録ファイルは除く）

## 5. 終わり方

- commit を1つ作り（文は `feat: put karte registration links into the inbox reply box`）、`git log --oneline -1` で確かめてから `git push -u origin HEAD:release/karte-link-to-composer` で push する。PR は作らない。
- 停止するときは、止まった命令とその文面をそのまま書き、最後の行を `BLOCKED: 理由` か `NEEDS_DECISION: 理由` にする。
- うまくいったら最後の行を `DONE: <sha>` にする。

END OF CARD
