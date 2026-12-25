# design: Modal と Drawer にも背面スクロール固定を入れる

起点 origin/main SHA: eec265fba（前便 PR #5969 のマージコミット）。
recon: docs/handoff/modal-drawer-scroll-lock/recon.md
前便の設計: docs/handoff/inbox-mobile-filter-ui/design.md（§5 で「Modal / Drawer への展開」を
本便送りにしたもの）。

## §0 KGI / この便で達成すること

Modal・Drawer を開いている間、スマホで背面（ページ全体）が動かないこと。
前便で Sheet 金型に入れた振る舞いを、残り2つの全面を覆う金型にも同じ正本で行き渡らせる。

## §1 区分と根拠

区分: B-1（不具合修正）。触る製品コードは8ファイル（`frontend/src/components/` の
`Modal.tsx` / `Modal.css` / `Drawer.tsx` / `Drawer.css` / `Sheet.css` / `MobileShell.tsx`、
`frontend/src/hooks/useBodyScrollLock.ts`、`frontend/src/mobile-shell.css`）とその単体テスト4つ。
危険パス・.sql・正本文書に当たらず、ファイル名に auth/session/permission/payment を含まない。
画面・API・表・金型を新設しない（前便で作った共通フックを呼ぶだけ）。
ADR-1015 により、B 区分は KGI・設計の PO 承認なしで PR まで進める。

CSS を触るため ADR-067（デザイントークン強制・ダークモード色規約）の対象でもある。本便で足すのは
`overscroll-behavior` と `touch-action` の2つのみで、色・px/hex の生の値は追加していない。
検査は CI の必須チェック「Lint & Dark Mode Check (ADR-067)」が緑であること（この便の CI 実測で緑）。

### B-1 に必要な「期待値」と「実際の挙動」

#### 期待値

ADR-144（UI 共通部品の遵守ガバナンス）§1。背面固定は「開いたら全面を覆う金型が持つべき振る舞い」
であり、使う側のページが各自で持つものではない。正本は前便で新設した
`frontend/src/hooks/useBodyScrollLock.ts`（参照カウントで重なりを数え、0→1 で `document.body` の
`overflow` を保存して hidden、1→0 で元へ戻す）。Sheet 金型は `frontend/src/components/Sheet.tsx:90` で
これを呼んでいる。

#### 実際の挙動

1. `frontend/src/components/Modal.tsx` は `useFocusTrap`(:84) までで、背面固定を呼んでいない
   （`useBodyScrollLock` の取り込みが無い）。`:88` で `document.body` へポータル描画する。
2. `frontend/src/components/Drawer.tsx` も同様（:114 フォーカストラップ・:116 無効化まで。背面固定なし）。
3. 中身がスクロールする箱（`Modal.css:73-77` の `.comp-modal-body`、`Drawer.css:97-101` の
   `.comp-drawer-body`。どちらも `overflow-y: auto`）に `overscroll-behavior` が無く、
   中身を下まで送り切るとスクロールが背面へ連鎖する。
4. `Drawer.css:14-19` の暗幕 `.comp-drawer-overlay` に `touch-action` が無い
   （Sheet は `Sheet.css:19-28` で `touch-action: none` ＋ `overscroll-behavior: contain`）。

背面が余る仕組みは前便と同じ（`frontend/src/index.css:449-451` の `#root { min-height: 100vh }` が
Android Chrome ではツールバーを隠した高さを指すため、ツールバー表示中は書類が縦に余る）。
PO が実機で Sheet について確認済み（2026-12-23）。Modal・Drawer は同じ土台に乗っており、
背面固定を持たない点だけが共通で残っている。

## §2 直し

0. `frontend/src/hooks/useBodyScrollLock.ts`（前便の正本）に、スクロールバーの幅ぶんの
   隙間を補う処理を足す。0→1 で `window.innerWidth - document.documentElement.clientWidth` を
   `body` の右余白に当て、1→0 で元の値へ戻す。差が0のとき（スマホ・`app-shell` の内側）と
   `documentElement.clientWidth` が 0 のとき（レイアウトを持たない試験環境）は何もしない。
   理由は「外部・過去事例の参照」の最後の項目（PC の横ずれ）。
   **測る順番**: 幅の差は `overflow: hidden` を当てる**前**に測る。`clientWidth` の読み取りは
   レイアウトの計算を強制するため、先に hidden にするとその時点でスクロールバーが消えて
   差が常に0になり、補正が一度も効かない。この順番の誤りは jsdom にレイアウトが無いため
   単体テストでは捕まえられないので、コードにコメントで残す（実装の見直しで発見・2026-12-24）。
1. `Modal.tsx`: `useBodyScrollLock(open)` を `if (!open) return null`（:86）より**前**に置く
   （後ろに置くと呼び出し順が変わって React の決まりに反する）。
2. `Drawer.tsx`: `useBodyScrollLock(open)` を `if (!portalTarget) return null`（:118）より前に置く。
   Drawer は閉じていても DOM に残る作り（宿題 D5 の `useInertWhenClosed`）なので、
   引数は `open` でよい。
3. `Drawer.css` の `.comp-drawer-overlay` に `touch-action: pinch-zoom` を足す
   （暗幕はタップで閉じるだけで、1本指でなぞる操作を受け付ける必要が無い）。
   `none` ではなく `pinch-zoom` にする理由: `none` はその要素で始まる**2本指の拡大まで禁止する**。
   暗幕は `inset: 0` の全画面で、タブレットでは画面の大半、スマホでも `mobileInset` 指定時は
   左の約17%を占める（`frontend/src/pages/viewer/InventoryView.tsx:792` で実使用）。
   背面固定という目的に「拡大の禁止」は含まれない（§0）ので、止めたい1本指のパンだけを禁止する。
   独立審査の指摘・2026-12-24。
4. 前便で入れた `Sheet.css` の暗幕も同じ形へ揃える（`touch-action: none` → `pinch-zoom`）。
   金型ごとに拡大の可否が違う状態を作らないため。これは前便の直しでもある。
5. `Modal.css` / `Drawer.css` の本体（`.comp-modal-body` / `.comp-drawer-body`）に
   `overscroll-behavior: contain` を足す。中身を送り切ったときの背面への連鎖を止める。
6. 暗幕には `overscroll-behavior` を書かない。3つの金型の暗幕はいずれも `overflow` 指定を持たず
   スクロールコンテナではないため、このプロパティは効かない（仕様上スクロールコンテナにしか効かない）。
   前便で `Sheet.css` の暗幕に入れた分も、死にコードなので取り除く。
   「Modal には無意味だから書かない」と言いながら Drawer には書く、という矛盾を残さないため。
   独立審査の指摘・2026-12-24。
7. `frontend/src/components/MobileShell.tsx` の「もっと」シート（`:221-234`。スマホの下タブバーから
   開く、全画面の暗幕つき・`role="dialog" aria-modal="true"` のシート）にも
   `useBodyScrollLock(moreSheetOpen)` を足し、`frontend/src/mobile-shell.css:38-53` の
   `.mobile-more-sheet`（`max-height: 70vh; overflow-y: auto`）に `overscroll-behavior: contain` を足す。
   金型を通っていないが、**スマホの全ページから開ける**ため本便の KGI のど真ん中であり、
   フックを呼ぶ1行で済んで正本も1つのままなので、本便に含める。独立審査の指摘・2026-12-24。

### `.comp-modal-overlay` には touch-action を入れない（重要）

DOM の形が Sheet・Drawer と Modal で違う。

- Sheet（`Sheet.tsx:95-115`）・Drawer（`Drawer.tsx:121-130`）: 暗幕とパネルは**兄弟**。
- Modal（`Modal.tsx:88-123`）: 暗幕 `.comp-modal-overlay` が**ダイアログの親**
  （`Modal.css:13-22` が flex で中央寄せしているため構造上そうなっている）。

`touch-action` は「当たった要素から祖先へ遡った値の積」で決まる仕様のため、Modal の暗幕に
`touch-action: none` を書くと、その中のダイアログ本体（`.comp-modal-body`）を指でなぞって
スクロールできなくなる。Modal には入れない。背面を止めるのは §2-1 の本体ロックが担い、
連鎖止めは §2-4 が担うので、機能としては足りている。

`overscroll-behavior` はスクロールする箱にしか効かないため、スクロールしない暗幕
（`.comp-modal-overlay`）へ書いても働かない。Sheet の暗幕に入っている同プロパティも実質は
効いていない（効いているのは `touch-action: none` の方）。Modal の暗幕には両方とも書かない。

## §3 やらないこと

- 金型を通さない独自の暗幕のうち、「もっと」シート（§2-7）以外。実測で12か所ある。
  数え方は `position: fixed` ＋ `inset: 0` を持つ CSS 規則の機械的な列挙（全19件）から、
  金型3つ（`.comp-modal-overlay` / `.comp-drawer-overlay` / `.comp-sheet-overlay`）、
  指を通す `pointer-events: none` の `.comp-popover-overlay`・`.sa-modal-wrap`、
  暗幕ではない `.comp-editor-page`（画面そのもの）・`.sa-splash`（起動画面）を除いたもの:
  `frontend/src/components.css:316 .modal-overlay` /
  `frontend/src/loading-animations.css:344 .sa-overlay`（`pointer-events: none` だが暗幕として数える） /
  `frontend/src/mobile-shell.css:30 .mobile-more-backdrop`（§2-7 で中身側だけ手当て） /
  `frontend/src/topbar.css:138 .user-drawer-backdrop` /
  `frontend/src/features/tcg-analysis-review/supplier-detail-view.css:117 .pmd-backdrop` /
  `frontend/src/features/tcg-distribution/distribution.css:190 .dist-drawer-backdrop` /
  同 `:342 .dist-dialog-backdrop` /
  `frontend/src/pages/inbox/InboxPage.css:936 .karte-overlay` /
  同 `:1619 .outbound-translation-overlay` /
  同 `:1778 .send-guard-overlay` /
  `frontend/src/pages/schedule.css:333 .schedule-popover-backdrop` /
  同 `:963 .schedule-dialog__backdrop`。
  前の版は「`var(--overlay-bg)` を持つもの」で数えて9か所としていたが、
  予定表の2つは `var(--schedule-overlay-scrim)` を使うため原理的に見つからず、
  受信箱の `.karte-overlay`（`var(--overlay-bg)` を持つ）も数え落としていた
  （独立審査の指摘・2026-12-25。数え方をトークン名に依存しない形へ直した）。
  この数え方にも穴がある: CSS を持たず `style` 属性で全画面を覆うものは入らない。
  実測で1件ある（`frontend/src/pages/inbox/InboxMessageThread.tsx:895-898` の画像ライトボックス）。
  12か所のうち `.karte-overlay` は `frontend/src/pages/inbox/useInboxState.ts:354` が
  既に共通フックを直接呼んでおり、背面は止まっている（金型を通っていないだけ）。
  `role="dialog" aria-modal="true"` の全画面ダイアログで金型にも共通フックにも通っていないのは
  `InboxProfileModal.tsx:73`（`.modal-overlay`）・`InboxMessageThread.tsx:720`（送信ガード・ADR-143）・
  同 `:895`（ライトボックス・`style` 属性）・`OutboundTranslationPreview.tsx:84` の4つ。
  受信箱はスマホの主戦場なので、次の便で扱う（§5 G2）。
- `frontend/src/components/EditorPage.tsx`（`position: fixed; inset: 0`）。
  これは画面そのものであり、背面に別の画面が無い。
- 実機での目視確認（ADB が使えないため PO にお願いする）。
- Playwright の実行（この端末にブラウザが入らない）。

## §4 検査

- `frontend/src/hooks/useBodyScrollLock.test.tsx` に隙間の補正を1本足す
  （`documentElement.clientWidth` を偽装して差を作り、ロック中は `body` の右余白に差が入り、
  解放で元へ戻ること。差が0・レイアウト無しのときは何もしないこと）。
  元の `overflow` 値の復元は同ファイルの既存テスト（`:24-33`「restores the original overflow value」）が
  既に測っているので足さない（独立審査はこれを「守り手が無い」と指摘したが、現物を見ると存在する）。
- `frontend/src/components/MobileShell.test.tsx` に「もっと」シートの1本（開くと hidden・閉じると復帰）。
- `frontend/src/components/Modal.test.tsx` に M14・M15 を足す。
  - M14: 開くと `document.body.style.overflow` が hidden、閉じると元へ戻る。
  - M15: Modal を2枚重ね、片方だけ閉じてもロックが解けない（参照カウント）。
- `frontend/src/components/Drawer.test.tsx` に同じ2本を足す（このファイルはテスト名に番号を
  振らない作法なので `describe("Drawer body scroll lock …")` の下に置く）。
  **テスト名は英語で書く**。pre-commit は変更したファイルに `eslint --max-warnings=0` を掛けるため
  （`frontend/package.json` の lint-staged）、日本語の文字列リテラルは警告1件で**コミットが止まる**
  （ADR-027 の `local/no-japanese-literal`）。このファイルの既存のテスト名も全て英語。
  日本語名で書いて警告4件で止まることを実測した（2026-12-24）。
- 各テストの後始末は、**同じ `afterEach` の中で `cleanup()` → `__resetBodyScrollLockForTest()` の順**に
  呼ぶ（`Sheet.test.tsx:19-22` と同じ形。モジュール変数の持ち越しを断つ）。
  RTL の自動 cleanup との前後に寄りかからないこと。vitest の既定は `sequence.hooks: "parallel"` で
  （`node_modules/vitest/dist/chunks/cac.*.js` の既定値。`vitest.unit.config.ts` に指定なし）、
  hook 同士の前後は保証されないため。なお逆順でも実害は出ない
  （`useBodyScrollLock.ts:56` の `Math.max(0, lockCount - 1)` が負を防ぐ）が、
  保証されていない順番を前提にした説明を残さない。
- 退行の確認: Modal / Drawer を使うページの単体テスト（呼び出し側は重複を除き103ファイル。
  数え方は `*.test.*` を除いた import 行の grep＝Modal/ConfirmModal 90・Drawer 38）。
  本体ロックはモジュール変数を使うため、アンマウントし損ねたテストが
  `document.body.style.overflow` を hidden のまま次のテストへ持ち越す恐れがある。
  単体テスト全体を流して確かめる。

## 外部・過去事例の参照と我々への応用

- 社内の先例: docs/handoff/inbox-mobile-filter-ui/design.md（前便）。
  Sheet に同じ振る舞いを入れた便。あのとき §5 で「Modal / Drawer にも同じ穴がある」と
  書き残したものを、本便で閉じる。応用として、フックは作り直さず前便の正本をそのまま呼ぶ。
- 社内の先例: docs/handoff/drawer-inert-when-closed/design.md（宿題 D5）。
  Drawer / Sheet に `inert` を入れた便。`inert`（`frontend/src/hooks/useFocusTrap.ts:117-127` の `useInertWhenClosed`）は
  フォーカス・読み上げ・クリックを止めるが、属性を入れるだけで CSS には触らない方針のため（同:98-99）、
  スクロールは止まらず穴が残っていた。
  応用として、本便では「スクロールだけ」を足し、`inert` の範囲には触らない。
- 外部の作法: 背面固定で `body { overflow: hidden }` を使うと、縦スクロールバーが消えて
  中身が横にずれる事故が知られている。本リポジトリでの実測（独立審査の指摘・2026-12-24）:
  - `app-shell`（`frontend/src/sidebar.css:10-15` の `height: 100vh; overflow: hidden`）が付くのは
    `frontend/src/components/DesktopShell.tsx:209` の**1か所だけ**で、ログイン後の画面に限られる。
    ここでは書類自体がスクロールしないため、ロックは何も起こさない。
  - **shell の外にも Modal / Drawer を使う画面がある**。`/login`
    （`frontend/src/pages/login/LoginPage.tsx:602,636` に Modal 2つ。`.login-page` は
    `frontend/src/pages-layout.css:194-200` で `min-height: 100vh` のみ＝書類がスクロールしうる）と、
    別エントリの `/viewer/`（`frontend/src/pages/viewer/InventoryView.tsx:784,869,880` に Drawer 3つ。
    `viewer.css:2-6` も `min-height: 100vh` のみ）。
    viewer の3つは `isMobile &&` で囲ってあるので PC の広い窓では描かれないが、
    これは幅の囲いに助けられているだけで、`.app-shell` のおかげではない。
  - `scrollbar-gutter` はリポジトリ全体で0件＝横ずれの保険は無い。
  応用として、設計の主張を「PC では何も起きない」で済ませず、`useBodyScrollLock.ts` 側に
  **スクロールバーの幅ぶんの隙間を補う処理**（`window.innerWidth - documentElement.clientWidth` を
  `body` の右余白に当て、解放時に元へ戻す）を入れて、**`body` の中身については**構造として
  横ずれを起こさないようにした。`position: fixed` の要素（暗幕・ドロワーのパネル）は初期包含ブロック
  基準なので対象外＝スクロールバーが消えたぶん実際に広がる。隙間が出るのは `/login` と `/viewer/` だけで、
  そこで固定配置なのは「開いた瞬間に出てくる暗幕とパネル」だが、体感上の影響はこの端末では測れていない。
  スマホ・`app-shell` の内側では差が0なので何も起きない。
  スマホで書類がスクロールする理由は `.mobile-shell { min-height: 100dvh }`（`frontend/src/mobile-shell.css:9-13`）
  そのものではなく、高さが決まっていない縦 flex の中で `.mobile-content { flex: 1; overflow-y: auto }`
  （同:22-26）が内側スクロールにならず、`.mobile-shell` ごと伸びるため
  （`height: 100dvh` に変えるとロックは効かなくなる＝将来の落とし穴）。
- 外部の作法: `touch-action` は祖先との積で決まる（W3C Pointer Events）。
  応用として §2 の「Modal の暗幕には入れない」判断の根拠にした。

## 維持の仕組み

守り手: `frontend/src/components/Modal.test.tsx`（M14・M15）と
`frontend/src/components/Drawer.test.tsx`（背面スクロール固定の2本）。
どちらも `npm run test:unit` と pre-commit で毎回流れる。

- 金型から `useBodyScrollLock` の呼び出しが消えると M14 と Drawer 側の1本目が赤になる。
- 参照カウントを使わない素朴な書き戻しに退行すると M15 と Drawer 側の2本目が赤になる。
- 新しく Modal / Drawer を使う画面が増えても、金型が持っているので呼び出し側の作業は要らない。
- CSS（`overscroll-behavior` / `touch-action`）には機械の守り手が無い。
  これは Sheet（前便）も同じで、金型の CSS を指で触る検査が無いため。§5 の継続に記す。
- 隙間の補正も、**効く値になっているか**までは単体テストでは測れない（jsdom にレイアウトが無く、
  `clientWidth` を偽装して筋道だけを測っている）。本物のブラウザで測るなら §5 G1 の画面検査に含める。

## §5 継続（この便の後）

| # | 内容 |
|---|---|
| G1 | 金型の暗幕 CSS（`touch-action` / `overscroll-behavior`）に機械の守り手が無い。Sheet・Drawer・Modal の3つとも。画面検査（Playwright）で「暗幕をなぞっても背面の scrollY が変わらない」を測る便を立てる |
| G2 | 金型を通さない全画面ダイアログ4つ（`InboxProfileModal.tsx:73`・`InboxMessageThread.tsx:720`・同 `:895`・`OutboundTranslationPreview.tsx:84`）に背面固定を広げる。受信箱はスマホの主戦場なので優先。残る暗幕7か所（§3 の12か所から、本便で手当てした「もっと」・既に共通フックを呼んでいる `.karte-overlay`・上のダイアログ3つ分の暗幕を除いたもの）は金型へ寄せる |
| G4 | iOS Safari は `body { overflow: hidden }` だけでは背面が動く場合があると広く知られている（この端末では実測不能）。Sheet・Drawer は暗幕の `touch-action` が二の矢になるが、**Modal は暗幕に何も入れない判断のため本体ロック一本**。iPhone での実機確認が取れたら、赤なら `position: fixed` 方式を別便で検討する |
| G3 | 前便からの持ち越し: PO による実機での目視確認（絞り込みシートの背面固定と 36px） |

## 受け入れ基準

PO の作業は2つまで・声でできること。

| 基準 | 検証方法 |
|---|---|
| 「もっと」シートを開いている間、後ろの一覧を指でなぞっても背面が動かない | PO がスマホで `app.salesanchor.jp` を開いて実機確認（声で合否） |
| Drawer（右から出るパネル）・Modal（確認のポップアップ）を開いている間も同じく背面が動かない | PO が実機確認（声で合否） |
| 暗幕の上で2本指で広げると拡大できる（前便で拡大を禁止していたのを戻した） | PO が実機確認（声で合否） |
| 金型から `useBodyScrollLock` の呼び出しが消えたら赤くなる | `frontend/src/components/Modal.test.tsx`（M14）・`frontend/src/components/Drawer.test.tsx` の1本目。`npm run test:unit` と pre-commit で毎回流れる |
| 参照カウントを使わない素朴な書き戻しに退行したら赤くなる | `Modal.test.tsx`（M15）・`Drawer.test.tsx` の2本目 |
| 隙間の補正が「hidden の前に測る」順を保つ | `frontend/src/hooks/useBodyScrollLock.test.tsx` の4本（`clientWidth` を偽装して筋道を測る。実寸は jsdom では測れない） |
| CI の必須チェックが全部緑 | GitHub Actions（process-artifacts gate ほか） |

PO への頼み方: 上の表の実機確認3件をその場で見てもらい、合否を声で伝えてもらう。
