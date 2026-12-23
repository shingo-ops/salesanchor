# recon: 受信箱スマホ版の絞り込みシート（背面スクロールと寸法）

実測時の origin/main SHA: ac5532eb6

## 1. 絞り込みシートの実装箇所

- 開閉の状態: frontend/src/pages/inbox/InboxPage.tsx:70 `const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false)`
- シート本体: frontend/src/pages/inbox/InboxPage.tsx:318-383（金型は frontend/src/components/Sheet.tsx）
- 開くボタン: frontend/src/pages/inbox/InboxConversationListMobile.tsx:83-92
- 選択肢（生 button）: frontend/src/pages/inbox/InboxPage.tsx:326-363（8個）
- 同じクラスの別用途（送信先言語）: frontend/src/pages/inbox/InboxThreadHeaderMobile.tsx:202-210（3個）
- 選択肢の CSS: frontend/src/pages/inbox/InboxPage.css:1928-1949

## 2. 背面スクロールを止める処理の有無

frontend/src/components/Sheet.tsx は全136行。背面スクロールを止める処理は**無い**。
入っているのは次の3つだけ。

- 暗幕: frontend/src/components/Sheet.tsx:93-99 ＋ frontend/src/components/Sheet.css:19-24
- フォーカストラップ: frontend/src/components/Sheet.tsx:84 `useFocusTrap(open, panelRef)`
- inert: frontend/src/components/Sheet.tsx:86 `useInertWhenClosed(open, panelRef, portalTarget)`

inert の実体は frontend/src/hooks/useFocusTrap.ts:117-127。
`el.inert = !open` をパネル自身に入れるだけで、スクロールには関与しない。

## 3. 書類（ページ全体）が縦に余る根拠

- frontend/src/index.css:449-451 `#root { min-height: 100vh; }`
- frontend/src/mobile-shell.css:9-13 `.mobile-shell { ... min-height: 100dvh; }`

どちらも min-height。Android Chrome の `100vh` はツールバーを隠したときの高さを指すため、
ツールバー表示中は書類がその分だけ縦に余る。

## 4. 同じことをしている2か所目（直書き）

frontend/src/pages/inbox/useInboxState.ts:343-353 にカルテパネル用の直書きがある。

```
  const openKartePanel = useCallback(() => {
    setShowKartePanel(true);
    document.body.style.overflow = "hidden";
  }, []);
```

frontend/src/pages/inbox/InboxThreadHeaderMobile.tsx も Sheet を使うため、
同じ画面でカルテパネルと Sheet が同時に存在しうる。

## 5. 寸法の実測（スクショの機械計測）

実機 1080x2340 / dpr=3（CSS 幅 360px）の本番スクショを PIL で測った値。

- 選択中チップ（青）: 幅 466 / 高さ 132 デバイス px = 高さ 44.0 CSS px
- プルダウン: 上辺 y=2115 / 下辺 y=2246 デバイス px = 高さ 44.0 CSS px
- チップの行間 24 デバイス px = 8 CSS px、グループ間 49 デバイス px ≒ 16 CSS px

コード上の根拠。

- frontend/src/pages/inbox/InboxPage.css:1929 `min-height: var(--size-icon-btn-lg);`（44px）
- frontend/src/components/FormField.css:612-617 `@media (max-width: 767px)` で `min-height: var(--comp-input-height-mobile);`（44px）
- frontend/src/tokens.css:168 `--size-icon-btn-lg: 44px;`
- frontend/src/tokens.css:545 `--comp-input-height-mobile: 44px;`
- frontend/src/tokens.css:170 `--field-h-md: 36px;`

## 6. 44px を前提にしている既存の検査

- frontend/tests-e2e/visual-language/inbox-helpers.ts:27 `export const MIN_TOUCH_TARGET_PX = 44;`
- frontend/tests-e2e/visual-language/inbox-single-column.spec.ts:204
- frontend/tests-e2e/visual-language/inbox-single-column.spec.ts:1182

frontend/tests-e2e/visual-language/inbox-baseline.spec.ts:107 も `MIN_TOUCH_TARGET_PX` を使うが、
値を記録するだけで assert しておらず、絞り込みシートも開かない。

## 7. 既存の金型

- frontend/src/components/Button.tsx / Button.css: size sm/md/lg/tap/auth。
  frontend/src/components/Button.css:175-178 でスマホ幅は `.comp-btn` の min-height が 44px に上がる。
- frontend/src/components/Select.tsx:16-18 size sm/md/lg、variant 7種。
- ピル型の選択肢に当たる金型は**存在しない**（components/ に Chip 相当は無い）。
