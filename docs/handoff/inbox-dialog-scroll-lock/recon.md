# recon: 受信箱の全画面ダイアログ4つに背面スクロール固定を広げる

実測時の origin/main SHA: cdda730c6（この worktree の起点。遅れ0コミット）
前便: `docs/handoff/modal-drawer-scroll-lock/design.md`（§5 G2 に本便の宿題を残したもの）

引用した行番号はすべて起点 SHA 時点の現物で確認している。

## 1. 対象4つの開閉状態と描画箇所

| # | ダイアログ | 開閉の state | 描画（条件つき） |
|---|---|---|---|
| 1 | 連絡先カルテ（プロフィール） | `frontend/src/pages/inbox/useInboxState.ts:291` `showProfileModal` | `frontend/src/pages/inbox/InboxPage.tsx:391` `{showProfileModal && leadDetail && (` |
| 2 | 送信下訳プレビュー（ADR-110） | `frontend/src/pages/inbox/InboxMessageThread.tsx:217` `showOutboundPreview` | 同 `:699` `{showOutboundPreview && (` |
| 3 | 送信ガード確認（ADR-142/143） | 同 `:220` `showSendGuardDialog` | 同 `:714` `{showSendGuardDialog && (` |
| 4 | 画像ライトボックス | 同 `:212` `lightboxUrl`（`useState<string \| null>(null)`） | 同 `:887` `{lightboxUrl && (` |

4つとも**条件つき描画**＝開いたときにだけ DOM に入る。

`frontend/src/pages/inbox/InboxMessageThread.tsx:222` に
`const outboundConfirmOpen = showOutboundPreview || showSendGuardDialog;` が既にある（2と3をまとめた既存の値）。

## 2. 背面スクロールを止める処理の有無

- 4つとも**無い**。`frontend/src/pages/inbox/` 配下で `useBodyScrollLock` を呼んでいるのは
  `frontend/src/pages/inbox/useInboxState.ts:354` `useBodyScrollLock(showKartePanel);` の1か所だけ
  （前便 #5970 より前からある。カルテパネル用）。
- `document.body.style.overflow` を直接書いている箇所も受信箱には無い。

## 3. 暗幕とダイアログの DOM の形（touch-action を書けるかの判断材料）

4つとも**暗幕がダイアログの親**（flex で中央寄せ）。前便で Modal 金型について確かめたのと同じ形。

- `frontend/src/components.css:316` `.modal-overlay`（`display: flex; align-items: center; justify-content: center`）
  の中に `frontend/src/pages/inbox/InboxProfileModal.tsx:68-75` のダイアログ本体（`.inbox-profile-modal`）が入る
- `frontend/src/pages/inbox/InboxPage.css:1619` `.outbound-translation-overlay`（同じく flex 中央寄せ）
- 同 `:1778` `.send-guard-overlay`（同じく flex 中央寄せ）
- ライトボックスは `frontend/src/pages/inbox/InboxMessageThread.tsx:892-898` の `style` 属性
  （`position: "fixed", inset: 0, display: "flex", alignItems: "center", justifyContent: "center"`）

4つとも `overscroll-behavior` も `touch-action` も持っていない。

## 4. 中身がスクロールする箱

- `frontend/src/pages/inbox/InboxPage.css:1582-1588` `.inbox-profile-modal` — `height: 85vh; overflow-y: auto`
- 同 `:1625-1631` `.outbound-translation-modal` — `max-height: 85vh; overflow-y: auto`
- 同 `:1366` `.right-panel-tab-content` — `flex: 1; overflow-y: auto`
  （カルテパネルと連絡先カルテの**両方**で使う共通の箱）
- `frontend/src/pages/inbox/InboxPage.css:1787-1797` `.send-guard-dialog` — スクロールしない（`overflow` 指定なし）
- ライトボックスの中身は `frontend/src/pages/inbox/InboxMessageThread.tsx:899-904` の `<img>` だけ＝スクロールしない

## 5. カルテパネルとの同時開き

`showKartePanel`（`frontend/src/pages/inbox/useInboxState.ts:290`）と `showProfileModal`（同 `:291`）は
別々の `useState` で、排他にする処理は無い＝**同時に開きうる**。
送信下訳・送信ガード・ライトボックスは `InboxMessageThread` のローカル state なので、
カルテパネルとは**別のコンポーネント**で管理されている＝こちらも同時に開きうる。
前便で入れた参照カウント（`frontend/src/hooks/useBodyScrollLock.ts`）が効く形。

## 6. 既存の守り手（テスト）

- `frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx` — 送信下訳プレビューと
  送信ガード確認ダイアログの両方を開く既存テストがある（本便の守り手を足す土台になる）
- 連絡先カルテ（プロフィール）と画像ライトボックスの単体テストは**無い**
- `frontend/tests-e2e/` に受信箱のダイアログを開く Playwright の spec は**無い**
- 受信箱配下の単体テストは14ファイル（`InboxKartePanel.*` 2・`InboxMessageThread.*` 3・`InboxPage.newLead` 1・
  `MessageReactionBadges` 1・`translationRequests` 1・`useInboxState.*` 6）

## 7. 金型（Modal / Sheet）の入口

- `frontend/src/components/Modal.tsx` の props: `open` / `onClose` / `title` / `size?`（sm・md・lg・xl）/
  `dismissOnOverlay?` / `children` / `footer?`
- `frontend/src/components/Sheet.tsx` の props: `open` / `onClose` / `title` / `children` / `footer?`

4つとも金型を通さず直接 `div` で描いている。金型に寄せるには見た目（幅・高さ・余白・タブの配置）を
作り直す必要があり、本便の範囲では扱わない（design.md §3）。
