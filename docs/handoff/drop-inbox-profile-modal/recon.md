# recon: 到達不能になっている「プロフィールモーダル」を消す

実測時の origin/main SHA: 03a424478（この worktree の起点。遅れ0コミット）
前便: `docs/handoff/inbox-dialog-scroll-lock/design.md`（§5 G7 で「PO 判断」として出した件）

引用はすべて起点 SHA の現物で確認している。

## 1. 「開く」命令が製品コードに1つも無い

- `grep -rn "setShowProfileModal(" --include=*.ts --include=*.tsx frontend/src` の結果のうち製品コードは
  `frontend/src/pages/inbox/InboxPage.tsx:405`（`onClose` で **false**）と
  `frontend/src/pages/inbox/useInboxState.ts:975`（Escape で **false**）の2件だけ。**true にする箇所は0件**。
- 開く入口（`karte-open-link` ボタンの `onClick={() => setShowProfileModal(true)}`）は、コミット
  `efbac8aa9`（2026-10-14 `refactor(inbox): unify karte mobile header with conversation header,
  drop open-customer-page link`）でボタンごと削除されている。
- したがって `frontend/src/pages/inbox/InboxProfileModal.tsx`（275行）は**実機では開けない**。

## 2. 右上のアイコンで開くのは別物（残すもの）

- スマホ: `frontend/src/pages/inbox/InboxThreadHeaderMobile.tsx:165`
  `onClick={() => (showKartePanel ? closeKartePanel() : openKartePanel())}`（読み上げ名は辞書の
  `inbox.karteToggle` ＝「顧客情報」）
- PC: `frontend/src/pages/inbox/InboxMessageThread.tsx:499` と 同 `:543` にも同じ切り替え
- どれも `showKartePanel`（`frontend/src/pages/inbox/useInboxState.ts:290`）＝**右から出る情報の欄**を開く。
  本便では触らない。

## 3. 状態は共有していない（消しても欄に波及しない）

- 欄のタブ: `frontend/src/pages/inbox/useInboxState.ts:285` `karteTab`（型は同 `:108`、返り値は同 `:1285`）
- モーダルのタブ: 同 `:292` `profileModalTab`（型は同 `:115-116`、返り値は同 `:1292-1293`）
- **別々の `useState`**。モーダル側を消しても欄のタブは影響を受けない。
- 見た目の部品（`.right-panel-tab` / `.right-panel-tab-content`）は欄とモーダルで共用しているが、
  欄が使い続けるので CSS は残す。

## 4. 消す範囲（44か所・6ファイル）

| ファイル | 該当行 |
|---|---|
| `frontend/src/pages/inbox/InboxProfileModal.tsx` | ファイルごと（275行） |
| `frontend/src/pages/inbox/InboxPage.tsx` | `:12`（冒頭の一覧コメント）・`:36`（取り込み）・`:48-49`（受け取り）・`:391-406`（描画） |
| `frontend/src/pages/inbox/useInboxState.ts` | `:113-117`（型）・`:291-293`（状態）・`:401-405`（背面固定の条件）・`:963-979`（Esc と初期フォーカス）・`:1290-1294`（返り値） |
| `frontend/src/pages/inbox/InboxPage.css` | `:1582-1600`（`.inbox-profile-modal` まわり）。`:1627` は別規則の中のコメントなので文面だけ直す |
| `frontend/src/pages/inbox/InboxPage.newLead.test.tsx` | `:45`（作りものの値）・`:54`（差し替え） |
| `frontend/src/pages/inbox/useInboxState.bodyScrollLock.test.tsx` | 前便で足した2本目（`:89` のコメントを含む） |

## 5. 辞書とトークン

- モーダルが使う辞書キーは41件すべて `leads.*` / `common.*` / `inbox.*` で、**右の欄でも使っている共通キー**。
  辞書（`frontend/src/locales/ja.json` と同じ場所の en.json）は触らない。
- CSS トークン: `--modal-profile-max-w`（`frontend/src/tokens.css:334`）は
  `frontend/src/pages/inbox/InboxPage.css:1634`（送信下訳プレビュー）でも使うので残す。
  `--modal-profile-min-w`（同 `:331`）は本便の削除で参照0になるが、トークンの整理は別の話なので残す。

## 6. 検査側からの参照

- `frontend/tests-e2e/` に `inbox-profile-modal` / `InboxProfileModal` / `showProfileModal` の参照は**0件**
  （`git grep -ln ... -- frontend/tests-e2e` が空）。
- 単体テストの参照は上の表の2ファイルだけ。

## 7. 既存 ADR の検索

- `docs/adr/ADR-122-realpage-modal-standardization.md` — 「実ページの手書きモーダル31件を標準 Modal 部品へ
  順次置き換える（各PR個別）」。本件はその31件の1つだが、**開けない**ので「寄せる」より「消す」ほうが筋
  （置き換えても誰も開けない画面が増えるだけ）。
- `docs/adr/ADR-144-ui-component-governance.md` — UI 共通部品の遵守ガバナンス。消す方向と矛盾しない。
- `docs/adr/ADR-1015-autonomy-b-class-no-po-approval.md` — B 区分の進め方。
- `git grep -il "到達不能\|dead code\|死んだコード" -- docs/adr/` → 0件（死んだコードの扱いを決めた ADR は無い）。
