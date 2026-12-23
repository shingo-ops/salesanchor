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
   高さは `--field-h-md` の下限に `--line-height-tight` を対で指定して 36px に決める
   （14.4px × 1.25 ＝ 18px ＋ 上下 padding 16px ＋ 枠 2px）。
   見た目は旧 `.inbox-filter-sheet-option` をそのまま移す。
   Button.css:175-178 の 44px 床は `.comp-btn` にしか掛からないので影響しない。
2. InboxPage.tsx（8個）・InboxThreadHeaderMobile.tsx（3個）の生 button を Chip に置換。
   両者は同じクラスを共有していたため、送信先言語の選択肢も同じ 36px になる。
   別扱いにすると見た目の正本が2つに割れるため、まとめる。
3. frontend/src/pages/inbox/InboxPage.css の `.inbox-filter-sheet-option` 系4ブロックを削除。
   `.inbox-filter-sheet` / `.inbox-filter-sheet-group`（並べ方）はページ側に残す。
4. Select.tsx の `SelectVariant` に `"filter"` を追加し、FormField.css に
   `.comp-select__control.comp-select--filter` を足す。詳細度 (0,2,0) で、
   モバイルの 44px 床 (0,1,0) に勝たせる。
   `min-height` だけでは 36px にならない（共通ベースの line-height 1.5 で自然な高さが
   39.6px になり、下限が効かない）ため、このファイルの他の4種類（karte / header / tabbar / tab）
   と同じ `min-height: 0` ＋ `height: var(--field-h-md)` ＋ `line-height: normal` の型に揃える。
   select の高さを数値の line-height で決めた前例がこのリポジトリに無く、
   Blink が select の line-height を高さに反映しない場合でも確実に 36px になるため。
   この 39.6px という計算は、実機スクショの実測 44.0px（39.6px が 44px の床に
   押し上げられた値）と一致する。独立審査の指摘・2026-12-23。

## §4 検査

- frontend/tests-e2e/visual-language/inbox-helpers.ts に `FILTER_CHIP_HEIGHT_PX = 36` と
  `HEIGHT_TOLERANCE_PX = 2` を足し、inbox-single-column.spec.ts の高さ検査を
  下限と上限の対に替える（下限だけだと 44px に戻っても緑のままになるため）。
  セレクタも `.comp-chip` へ替え、開いているシートの中に限定する。
  プルダウン（`.comp-select--filter`）の高さを測る検査も1組足す。
  `MIN_TOUCH_TARGET_PX = 44` は他の部品が使うので残す。
- Sheet.test.tsx に S10（開くと hidden・閉じると復帰）と S11（2枚重ねても最後の1枚まで解けない）。
- useBodyScrollLock.test.tsx を新設（参照カウント・アンマウント時の解放）。
- Chip.test.tsx を新設（aria-pressed・onClick）。

## §5 この便でやらないこと

- Modal / Drawer への背面固定の展開。
- 実機での目視確認（ADB が使えないため PO にお願いする）。
- Playwright の実行（この端末ではブラウザが入らない）。

## 外部・過去事例の参照と我々への応用

- 社内の先例: docs/handoff/drawer-inert-when-closed/design.md（宿題 D5）。
  Drawer / Sheet に inert を入れた便。あのとき「CSS に触らない」方針を取ったため
  スクロールは射程外のまま残り、今回の穴になった。応用として、今回は
  「金型が持つべき振る舞い」を金型側に入れ、使う側のページには残さない。
- 社内の先例: frontend/src/pages/inbox/useInboxState.ts:343-353（カルテパネルの iOS スクロール貫通対策）。
  同じ問題を1ページだけで解いた結果、正本が2か所に分かれていた。
  応用として、今回は参照カウント付きの共通フックに寄せ、2か所目を消す。
- 外部の作法: 背面固定（body scroll lock）は、重なりを数えずに
  overflow を直接書き戻すと「後から閉じた側が先の固定を消す」事故が起きることが知られている。
  応用として、acquire / release を参照カウントで対にし、frontend/src/hooks/useBodyScrollLock.test.tsx と
  frontend/src/components/Sheet.test.tsx の S11 でこの性質を固定する。
- 外部の基準: WCAG 2.5.5（Target Size, AAA）は 44px、2.5.8（AA）は 24px。
  今回の 36px は AAA を下回り AA を満たす位置にある。PO にこのトレードオフを示したうえでの
  決定であり、社内トークン 44px の方針そのものは変えない（他の部品は 44px のまま）。

## 維持の仕組み

守り手: frontend/tests-e2e/visual-language/inbox-single-column.spec.ts と frontend/src/components/Sheet.test.tsx

- 寸法が元に戻る/ずれるのは、inbox-single-column.spec.ts の高さ検査が赤にする。
  下限だけでは 44px に戻っても緑のままなので、下限と上限を対にして測る
  （選択肢2か所・プルダウン1か所、各2本）。
  値の正本は frontend/tests-e2e/visual-language/inbox-helpers.ts の
  FILTER_CHIP_HEIGHT_PX と HEIGHT_TOLERANCE_PX の2つだけに置く。
- min-height は「下限」でしかないため、高さを決めるには line-height と対で書く必要がある。
  frontend/src/components/Chip.css と frontend/src/components/FormField.css の filter variant の
  どちらにも、その理由をコメントで残した（独立審査の指摘・2026-12-23）。
- 背面固定が外れる/重なりで壊れるのは、frontend/src/components/Sheet.test.tsx の S10・S11 と
  frontend/src/hooks/useBodyScrollLock.test.tsx が赤にする。
- 見た目の直書きが戻るのは、ADR-144 の関所（scripts/check-ui-governance.js）が
  pages 配下の生 button 増加として検出する。
- 生の数値・色が入るのは npm run check:css-values / check:css-colors が赤にする。

## 受け入れ基準

区分の判定は ADR-1015（危険でない変更（B 区分）は KGI・設計の PO 承認なしで PR まで進める）に従う。
本便は B-1。ADR-1015 §1 の A の条件（危険パス・ファイル名の語・正本文書・.sql・新機能・
新しい画面/API/表・ADR-1003 の7例外）にいずれも当たらないことを §1 で確認した。

| 基準 | 検証方法 |
|---|---|
| AC-1 Sheet を開いている間 document.body のスクロールが止まる | frontend/src/components/Sheet.test.tsx S10 |
| AC-2 Sheet が2枚重なっても最後の1枚が閉じるまで固定が解けない | frontend/src/components/Sheet.test.tsx S11 |
| AC-3 参照カウントがアンマウントでも必ず解放される | frontend/src/hooks/useBodyScrollLock.test.tsx |
| AC-4 カルテパネルの固定が共通フック経由になり直書きが0件 | grep -n "body.style.overflow" frontend/src/pages/inbox/useInboxState.ts が0件 |
| AC-5 絞り込みの選択肢の高さが36px（上下の幅つきで固定） | frontend/tests-e2e/visual-language/inbox-single-column.spec.ts の「選択肢の高さ（下限）／（上限）」2本 |
| AC-6 送信先言語の選択肢の高さが36px（上下の幅つきで固定） | frontend/tests-e2e/visual-language/inbox-single-column.spec.ts の送信先言語シートの「選択肢の高さ（下限）／（上限）」2本 |
| AC-7 選択肢の見た目の正本が Chip 金型1か所だけ | grep -rn "inbox-filter-sheet-option" frontend/src の結果が、由来を説明する Chip.tsx:5 と Chip.css:8 のコメント2件だけで、CSS 定義と className の使用が0件 |
| AC-8 プルダウンの高さがスマホ幅でも36px | frontend/tests-e2e/visual-language/inbox-single-column.spec.ts の「プルダウンの高さ（下限）／（上限）」2本（本物のブラウザで実測する。CSS ルールの存在確認では足りない） |
| AC-9 生の数値・色の直書きが無い | cd frontend && npm run check:all |
| AC-10 型が通る | cd frontend && npm run generate:api-types && npx tsc --noEmit |
