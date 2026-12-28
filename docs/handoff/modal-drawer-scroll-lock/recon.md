# recon: Modal と Drawer の背面スクロール固定

実測時の origin/main SHA: eec265fba

## 1. 金型3つの背面固定の有無

- 正本（前便 #5969 で新設）: `frontend/src/components/Sheet.tsx:90` `useBodyScrollLock(open);`
  （コメント `:89` 「開いている間、背面のスクロールを止める」）
- `frontend/src/components/Modal.tsx` は呼んでいない。`:84` の `useFocusTrap(open, dialogRef);` までで、
  背面固定の呼び出しが無い。`:88` から `ReactDOM.createPortal(` が始まり `document.body`
  （同ファイル `:124`）へポータル描画する。
- `frontend/src/components/Drawer.tsx` も同様に呼んでいない。`:114` `useFocusTrap(open, panelRef);`・
  `:116` `useInertWhenClosed(open, panelRef, portalTarget);` までで止まる。
- 共通フックの正本: `frontend/src/hooks/useBodyScrollLock.ts`（参照カウント方式）。
  起点での製品コードの呼び出し元は**2か所**。金型では `frontend/src/components/Sheet.tsx:90` だけで、
  金型の外では `frontend/src/pages/inbox/useInboxState.ts:354`（受信箱のカルテパネル）が直接呼んでいる
  （起点 SHA の frontend/src 配下を拡張子 ts・tsx で網羅 grep して確認。§4 の `.karte-overlay` と同じ箇所）。

## 2. 中身がスクロールする箱と連鎖

- `frontend/src/components/Modal.css:73-77` `.comp-modal-body { flex: 1; overflow-y: auto; ... }`。
  `overscroll-behavior` は無い。
- `frontend/src/components/Drawer.css:97-101` `.comp-drawer-body { flex: 1; overflow-y: auto; ... }`。
  同じく `overscroll-behavior` は無い。
- 対して Sheet の暗幕は `frontend/src/components/Sheet.css:19-28` `.comp-sheet-overlay`。
  `touch-action: none`・`overscroll-behavior: contain` を前便で入れている。

## 3. 下タブの「もっと」シート

- 開閉と描画: `frontend/src/components/MobileShell.tsx`（`moreSheetOpen` の state とバックドロップ・
  シート本体の描画。`role="dialog" aria-modal="true"`）。
- CSS: `frontend/src/mobile-shell.css:30` `.mobile-more-backdrop`（`position: fixed; inset: 0;`）・
  同 `:38-53` `.mobile-more-sheet`（`max-height: 70vh; overflow-y: auto;` を含む）。
- スマホの全ページの下タブバーから開けるが、前便（#5969）の設計書には1行も載っていなかった。

## 4. 金型を通さない全画面の暗幕の全数

数え方: `position: fixed` ＋ `inset: 0` を持つ CSS 規則を機械的に列挙＝19件。
金型3つ（`.comp-modal-overlay` / `.comp-drawer-overlay` / `.comp-sheet-overlay`）、
`pointer-events: none` の `.comp-popover-overlay`・`.sa-modal-wrap`、
暗幕でない `.comp-editor-page`・`.sa-splash` を除いて12件（design.md §3 と同じ一覧。重複転記）。

- `frontend/src/components.css:316` `.modal-overlay`
- `frontend/src/loading-animations.css:344` `.sa-overlay`（`pointer-events: none` だが暗幕として数える）
- `frontend/src/mobile-shell.css:30` `.mobile-more-backdrop`（§3 で中身側だけ手当て）
- `frontend/src/topbar.css:138` `.user-drawer-backdrop`
- `frontend/src/features/tcg-analysis-review/supplier-detail-view.css:117` `.pmd-backdrop`
- `frontend/src/features/tcg-distribution/distribution.css:190` `.dist-drawer-backdrop`
- 同 `:342` `.dist-dialog-backdrop`
- `frontend/src/pages/inbox/InboxPage.css:936` `.karte-overlay`
- 同 `:1619` `.outbound-translation-overlay`
- 同 `:1778` `.send-guard-overlay`
- `frontend/src/pages/schedule.css:333` `.schedule-popover-backdrop`
- 同 `:963` `.schedule-dialog__backdrop`

CSS を持たず `style` 属性で覆うものはこの数え方に入らない。実測1件＝
`frontend/src/pages/inbox/InboxMessageThread.tsx:895-898`（画像ライトボックス。`style={{ position: "fixed", inset: 0, ... }}`）。

`frontend/src/pages/inbox/InboxPage.css:936` `.karte-overlay` は、
`frontend/src/pages/inbox/useInboxState.ts:354` `useBodyScrollLock(showKartePanel);` が
既に共通フックを直接呼んでいる＝背面は止まっている（金型を通っていないだけ）。

## 5. PC の横ずれの前提

- `.app-shell`（`frontend/src/sidebar.css:10-15`。`height: 100vh; overflow: hidden;`）が付くのは
  `frontend/src/components/DesktopShell.tsx:209` `<div className="app-shell">` の1か所だけ。
- shell の外にも金型を使う画面がある。
  - `/login`: `frontend/src/pages/login/LoginPage.tsx:602` と `:636` に `<Modal` が2つ。
    `.login-page` は `frontend/src/pages-layout.css:194-200` で `min-height: 100vh;` のみ
    （`min-height`/`display:flex`/`align-items`/`justify-content`/`background` のみで `height`/`overflow` は無い）。
  - `/viewer/`: `frontend/src/pages/viewer/InventoryView.tsx:784,869,880`（いずれも `{isMobile && (` の
    ガード行。直後の `:785,870,881` に `<Drawer` 3つ）。
    `.viewer-shell` は `frontend/src/pages/viewer/viewer.css:2-6` で `min-height: 100vh;` のみ
    （同じく `height`/`overflow` は無い）。
- `scrollbar-gutter` はリポジトリ全体で0件（`frontend/src/**/*.css` を grep しても1件もヒットしない）。

## 6. 書類が縦に余る仕組み

- `frontend/src/index.css:449-451` `#root { min-height: 100vh; }`
- `frontend/src/mobile-shell.css:9-13` `.mobile-shell { display: flex; flex-direction: column; min-height: 100dvh; }`
- 同 `:22-26` `.mobile-content { flex: 1; overflow-y: auto; padding-bottom: ...; }`

いずれも `min-height`。スマホで書類がスクロールするのは、高さの決まっていない縦 flex の中で
`.mobile-content` が内側スクロールにならず `.mobile-shell` ごと伸びるため。

## 7. テスト名を日本語で書けない制約

- `frontend/package.json:57-58`（`lint-staged`）: `"src/**/*.{ts,tsx}": ["eslint --max-warnings=0", ...]`
- `frontend/eslint.config.js:31` `'local/no-japanese-literal': 'warn',`（ADR-027）

変更したテストファイルに日本語の文字列リテラルがあると、lint-staged の `eslint --max-warnings=0` が
警告1件でも非ゼロ終了し、pre-commit でコミットが止まる。
