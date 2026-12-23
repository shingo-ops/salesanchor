# design: 受信箱スマホ版の絞り込みシート（背面固定・寸法36px）

起点 origin/main SHA: ac5532eb6。recon: docs/handoff/inbox-mobile-filter-ui/recon.md

## §0 KGI / この便で達成すること

スマホの受信箱で絞り込みシートを開いたとき、(1) 背面が動かないこと、
(2) 選択肢とプルダウンが詰まって見えること。

## §1 区分と根拠

区分: B-1（不具合修正）。`frontend/src/` とテストのみを触る。危険パス・.sql・正本文書・
ファイル名の auth/session/permission/payment いずれにも当たらない。新しい画面・API・表は足さない
（足すのは共通部品 1 つ）。

### B-1 に必要な「期待値」と「実際の挙動」

#### 期待値 1（背面を止める）

ADR-144（UI共通部品の遵守ガバナンス）§4。
`git show origin/main:docs/adr/ADR-144-ui-component-governance.md` の該当行（:59-63）:

> ### 4. 金型がない場合の手順
> 1. 実装を止め PO に報告する
> 2. PO 許可を得てから `components/` に金型を新設する

→ 背面固定は「金型（Sheet）が持つべき振る舞い」であり、使う側のページが各自で持つものではない。

ADR-067（デザイントークン強制）に連なる「正本1つ」の原則の実務面としては、
`document.body.style.overflow` の書き手が2か所に分かれている状態（recon §4）が、
同じ値を2か所で持つ状態に当たる。

#### 実際の挙動 1

frontend/src/components/Sheet.tsx（全136行）に背面を止める処理が無く、
frontend/src/index.css:449 の `#root { min-height: 100vh }` により
Android Chrome ではツールバー分だけ書類が縦に余るため、暗幕をなぞるとページ全体が動く。
PO が実機で「見出しと検索欄も一緒に動く」ことを確認（2026-12-23）。

#### 期待値 2（寸法）

frontend/src/tokens.css:170 の行:

> `  --field-h-md:         36px;   /* 入力部品 高さ金型 md */`

PO 決定（2026-12-23）: 絞り込みシートの選択肢とプルダウンは、見た目・押せる範囲ともに
この 36px にする。社内の 44px 基準（frontend/src/tokens.css:168 の
`--size-icon-btn-lg: 44px;  /* WCAG 2.5.5 タッチターゲット基準 */`）を
意図的に下回る判断であることを PO に提示したうえでの決定。

#### 実際の挙動 2

実機スクショの機械計測でチップもプルダウンも 44.0 CSS px（recon §5）。
すべてが最小寸法で揃っており密度が出ていない。

## §2 直し（背面固定）

1. frontend/src/hooks/useBodyScrollLock.ts を新設。
   `document.body.style.overflow` の正本を1か所にし、重なりを参照カウントで数える。
   0→1 で元の値を保存して hidden、1→0 で元の値へ戻す。
2. frontend/src/components/Sheet.tsx で `useBodyScrollLock(open)`。
3. frontend/src/pages/inbox/useInboxState.ts の直書き（recon §4）を削除し、
   `useBodyScrollLock(showKartePanel)` に置き換える。
   これをしないと、同じ画面（InboxThreadHeaderMobile.tsx も Sheet を使う）で
   Sheet を閉じたときにカルテパネルのロックが消える。
4. frontend/src/components/Sheet.css の `.comp-sheet-overlay` に
   `touch-action: none` と `overscroll-behavior: contain` を足す。
   暗幕はタップで閉じるだけで、なぞる操作を受け付ける必要が無い。

Modal / Drawer にも同じ穴があるが、本便の射程外（別便で PO に諮る）。

## §3 直し（寸法）

1. frontend/src/components/Chip.tsx + Chip.css + Chip.stories.tsx を新設（ADR-144 §4 の作法）。
   高さは `--field-h-md`。見た目は旧 `.inbox-filter-sheet-option` をそのまま移す。
   Button.css:175-178 の 44px 床は `.comp-btn` にしか掛からないので影響しない。
2. InboxPage.tsx（8個）・InboxThreadHeaderMobile.tsx（3個）の生 button を Chip に置換。
   両者は同じクラスを共有していたため、送信先言語の選択肢も同じ 36px になる。
   別扱いにすると見た目の正本が2つに割れるため、まとめる。
3. frontend/src/pages/inbox/InboxPage.css の `.inbox-filter-sheet-option` 系4ブロックを削除。
   `.inbox-filter-sheet` / `.inbox-filter-sheet-group`（並べ方）はページ側に残す。
4. Select.tsx の `SelectVariant` に `"filter"` を追加し、FormField.css に
   `.comp-select__control.comp-select--filter { min-height: var(--field-h-md); }` を足す。
   詳細度 (0,2,0) で、モバイルの 44px 床 (0,1,0) に勝たせる。

## §4 検査

- frontend/tests-e2e/visual-language/inbox-helpers.ts に `FILTER_CHIP_HEIGHT_PX = 36` を足し、
  inbox-single-column.spec.ts の2か所（:204 / :1182）をこれに替える。セレクタも `.comp-chip` へ。
  `MIN_TOUCH_TARGET_PX = 44` は他の部品が使うので残す。
- Sheet.test.tsx に S10（開くと hidden・閉じると復帰）と S11（2枚重ねても最後の1枚まで解けない）。
- useBodyScrollLock.test.tsx を新設（参照カウント・アンマウント時の解放）。
- Chip.test.tsx を新設（aria-pressed・onClick）。

## §5 この便でやらないこと

- Modal / Drawer への背面固定の展開。
- 実機での目視確認（ADB が使えないため PO にお願いする）。
- Playwright の実行（この端末ではブラウザが入らない）。
