# recon: 受信箱の手書きダイアログ2つを共通の Modal 部品へ寄せる

実測時の origin/main SHA: 6a11e6181（この worktree の起点。遅れ0コミット）
前便: docs/handoff/drop-inbox-profile-modal/design.md（§5 G5 として残した宿題。ADR-122 の続き）

引用はすべて起点 SHA の現物で確認している。

## 1. 対象A: 送信ガード確認ダイアログ

- 描画: `frontend/src/pages/inbox/InboxMessageThread.tsx:720-759`（`{showSendGuardDialog && (` の中）
- 構成: 暗幕 `:720` → 箱 `:721` → 題名 `h3:722-724` → 本文 `p:725` → ボタン行 `:726-754`
- **ボタンは3つ**（ここが重要）:
  | 文言キー | 押したときの動作 |
  |---|---|
  | `translation.sendGuard.translateAndSend` | 確認を閉じて、下訳プレビューを開く |
  | `translation.sendGuard.sendAsIs` | 確認を閉じて、そのまま送信する（`submitSend()`） |
  | `translation.sendGuard.cancel` | 確認を閉じるだけ |
- CSS（`frontend/src/pages/inbox/InboxPage.css`）と今の見た目の値:
  | クラス | 行 | 値 |
  |---|---|---|
  | `.send-guard-overlay` | :1761-1769 | `position: fixed; inset: 0; z-index: var(--z-modal, 300)` |
  | `.send-guard-dialog` | :1770-1780 | `padding: var(--space-6); max-width: var(--modal-max-w-sm); width: 90%; border-radius: var(--radius-md); box-shadow: var(--shadow-md); gap: var(--space-4)` |
  | `.send-guard-title` | :1781-1786 | `font-size: var(--font-md); font-weight: 700` |
  | `.send-guard-body` | :1787-1791 | `font-size: var(--font-sm); color: var(--text-muted)` |
  | `.send-guard-actions` | :1792-1796 | `flex-direction: column; gap: var(--space-2)`（**縦積み**） |
  | `.send-guard-btn` | :1797-1820 | `padding: var(--space-3) var(--space-4); border-radius: var(--radius-sm); font-size: var(--font-sm); font-weight: 600` |
- 題名は `aria-labelledby="send-guard-title"` で結び付けてある（`:720`・`:722`）。Esc では閉じない。

## 2. 対象B: 送信下訳プレビュー

- 本体: `frontend/src/pages/inbox/OutboundTranslationPreview.tsx:83-188`
  （暗幕 `:83` → 箱 `:84` → ヘッダー `:85-95`（題名 `:86` ＋ ×ボタン `:87-94`）→ 原文 `:98-101` →
  読み込み中 `:104-108` → エラー `:111-115` → 下訳 `:120-160`（編集できる `TextareaControl` `:148-154`）→
  ボタン行 `:163-182`（戻る／確認して送信））
- props: `leadId` / `draftText` / `onConfirmedSend` / `onClose` / `disabled` / `targetLanguage?`
- 呼び出し: `frontend/src/pages/inbox/InboxMessageThread.tsx:704-716`
- CSS（同 `frontend/src/pages/inbox/InboxPage.css`）:
  | クラス | 行 | 値 |
  |---|---|---|
  | `.outbound-translation-overlay` | :1596-1607 | `position: fixed; inset: 0; z-index: var(--z-modal); padding: var(--space-4)` |
  | `.outbound-translation-modal` | :1608-1614 | `padding: var(--space-6); max-width: var(--modal-profile-max-w); max-height: 85vh; border-radius: var(--radius-lg); box-shadow: var(--shadow-lg); overflow-y: auto; overscroll-behavior: contain` |
  | `.outbound-translation-title` | :1618-1620 | `font-size: var(--font-sm); font-weight: 600` |
  | `.outbound-translation-actions` | :1657-1659 | `justify-content: flex-end; gap: var(--space-2)`（**横並び右寄せ**） |
- **既に自前のヘッダー（題名＋×）を持っている**＝寄せ替えで形が大きく変わるのは題名の文字サイズ程度。

## 3. 寄せ先の部品

- `frontend/src/components/Modal.tsx` の props: `open` / `onClose` / `title` / `size?`（sm・md・lg・xl、既定 md）/
  `dismissOnOverlay?`（既定 **true**）/ `children` / `footer?`
- Modal が自前で持つ振る舞い: Esc で閉じる（`:73-83`）・暗幕クリックで閉じる（`:95`）・
  フォーカストラップ（`:86`）・**背面スクロール固定（`:88` `useBodyScrollLock(open)`）**・
  `document.body` へポータル（`:92-129`）・開いたら最初の要素へ焦点（`:68-70`）・閉じたら元へ復帰（`:54-61`）
- Modal の見た目（`frontend/src/components/Modal.css`）:
  | セレクタ | 行 | 値 |
  |---|---|---|
  | `.comp-modal-dialog` | :35-46 | `max-height: calc(100vh - var(--space-8)); border-radius: var(--radius-lg); box-shadow: var(--shadow-modal)` |
  | `.comp-modal-dialog--sm` | :49 | `max-width: var(--modal-max-w-sm)` |
  | `.comp-modal-header` | :58-66 | `padding: var(--space-5) var(--space-6) var(--space-4); border-bottom: 1px solid var(--border-subtle)` |
  | `.comp-modal-title` | :68-74 | `font-size: var(--font-lg); font-weight: var(--font-weight-semi)` |
  | `.comp-modal-body` | :80-86 | `padding: var(--space-5) var(--space-6); overflow-y: auto; overscroll-behavior: contain` |
  | `.comp-modal-footer` | :92-101 | `flex-wrap: wrap; justify-content: flex-end; gap: var(--space-3); padding: var(--space-4) var(--space-6) var(--space-5); border-top: 1px solid var(--border-subtle)` |

### ConfirmModal は使えない

`frontend/src/components/ConfirmModal.tsx:37-52` は Modal の上に**取消＋確定の2つだけ**を並べる作り
（`:40` secondary のキャンセル、`:41-50` primary/danger の確定）。
対象Aは選択肢が**3つ**あるため入らない。ConfirmModal を3つ対応に改造する案は、
`frontend/src/pages/account-settings/SecuritySection.tsx` など5か所以上で使われている共通部品を
触ることになるので採らない（design.md §3）。

## 4. 前例（Modal に画面固有のモーダルを乗せる形）

- `frontend/src/components/FedExRateModal.tsx:172-177` — `<Modal open onClose title size="lg">` に中身を入れるだけ
- `frontend/src/components/MergeCompanyModal.tsx:152` — `<Modal open onClose title size="md">`
- どちらも footer を使わず本文の中にボタンを置いている（`.form-actions`）。
  ConfirmModal も同じ形（`:39` の `className="form-actions"`）。

## 5. 守り手（テスト）と見本

- `frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx` — 対象A・Bの開閉を
  実際にクリックで測る既存テスト（`:86-100` ほか）。前便で足した「背面が止まる」3本もここにある
- `frontend/src/components/Modal.test.tsx` — Modal 自体の M1〜M15（開閉・a11y・size・暗幕・Esc・footer・背面固定）
- ConfirmModal の単体テストは**存在しない**
- 見本（Storybook）: `frontend/src/components/Modal.stories.tsx`（Default / Sm / Lg / WithFooter / ResponsiveFooter）、
  `frontend/src/components/ConfirmModal.stories.tsx`（Default / Danger / CustomLabels / ConfirmLoading）

## 6. 背面スクロール固定の二重掛けになる点

`frontend/src/pages/inbox/InboxMessageThread.tsx:231` は前便 PR #6003 で入れた
`useBodyScrollLock(outboundConfirmOpen || lightboxUrl !== null);`。
対象A・Bを Modal に寄せると Modal 自身が `useBodyScrollLock(open)` を持つため、同じ画面で二重に掛かる。
正本は参照カウント方式なので**害は無い**が、条件が二重管理になるので整理が要る（design.md §2-4）。

## 7. 既存 ADR の検索

- `docs/adr/ADR-122-realpage-modal-standardization.md` — 本便の根拠。手書きモーダルを Modal へ順次置換。
  置換で Esc・フォーカストラップ・a11y 属性が標準化されると明記。
- `docs/adr/ADR-144-ui-component-governance.md` — 金型を先に確認する決まり。本便は新設せず流用。
- `docs/adr/ADR-027-ui-internationalization.md` — 文言は辞書経由。本便は既存キーをそのまま使う。
- `docs/adr/ADR-1015-autonomy-b-class-no-po-approval.md` — B 区分の進め方。
