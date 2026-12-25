# 独立審査の記録（Modal / Drawer への背面スクロール固定）

審査役: Claude Opus（実装とは別セッション）。2026-12-24。
対象: ブランチ `release/modal-drawer-scroll-lock`（起点 origin/main eec265fba）の差分と design.md。

## 初回: REQUEST_CHANGES

審査役が自分で流して確かめたもの: 金型3本の単体テスト40件（緑）、Modal と Drawer が同居する
ページ16ファイル159件（緑）、CSS の関所6本（全緑）、`useBodyScrollLock(open)` の2行を外すと
新テスト4本が赤になること（4 failed | 25 passed ＝ 空振りではない）。

### 受け入れた指摘と直し

| # | 指摘 | 判定 | 直し |
|---|---|---|---|
| ① | 「PC では何も起きない」の論拠が事実誤認。`.app-shell` が付くのは `DesktopShell.tsx:209` の1か所だけで、`/login`（Modal 2つ）と `/viewer/`（Drawer 3つ）は shell の外。`scrollbar-gutter` はリポジトリに0件 | **正しい**（メイン側で現物照合） | design.md の該当段落を実測に書き換え。さらに `useBodyScrollLock.ts` にスクロールバーの幅ぶんの隙間を補う処理を入れ、構造として横ずれを起こさないようにした（§2-0） |
| ② | 金型を通らない全画面の暗幕を「3つ」としたが実測9つ。とくに `MobileShell.tsx` の「もっと」シート（スマホの全ページから開ける・`max-height:70vh; overflow-y:auto`）が設計書に1行も無い | **正しい**（`var(--overlay-bg)` ＋ `position:fixed; inset:0` を数え直して確認） | §3 を実測9件の一覧に差し替え。「もっと」シートは本便に含めた（§2-7）。残り4つの全画面ダイアログは §5 G2 |
| ③ | 同じ PR の中で判断が矛盾。Modal.css のコメントで「`overscroll-behavior` は暗幕には無意味」と断じながら、`.comp-drawer-overlay` には足している（死にコード） | **正しい** | 暗幕からは3つとも外す（§2-6）。スクロールする箱（`*-body` / `.mobile-more-sheet`）にだけ入れる |
| ④ | `touch-action: none` はその要素で始まる2本指の拡大まで禁止する。暗幕は全画面（タブレットでは画面の大半、`mobileInset` 時も左17%）なので目的外の副作用 | **正しい**（仕様で `none` と `pinch-zoom` は別物） | `pinch-zoom` に変更。前便で入れた `Sheet.css` も同時に揃えた（§2-3, §2-4）。PO の受け入れ項目に「2本指で広げられるか」を追加 |
| ⑤ | design.md §4 の「`beforeEach` で呼ぶ（`Sheet.test.tsx:17` と同じ）」が現物と不一致（実際は `afterEach`、reset は `:21`） | **正しい** | §4 を実態に修正 |
| ⑦ | 「`min-height: 100dvh` だから書類がスクロールする」は理由が違う。実際は高さの決まっていない縦 flex の中で `.mobile-content { flex:1; overflow-y:auto }` が内側スクロールにならず伸びるから | **正しい** | design.md を修正。`height: 100dvh` に変えるとロックが効かなくなる旨も将来の落とし穴として明記 |
| ⑧ | iOS Safari は `body { overflow: hidden }` だけでは背面が動く場合がある。Modal は暗幕に何も入れない判断のため守りが一枚薄い（審査役自身が「推測」と明記） | **保留**（この端末では実測不能） | §5 G4 として記録。PO が iPhone を持つ場合の確認項目にする |

### 受け入れなかった指摘

| # | 指摘 | なぜ受け入れないか |
|---|---|---|
| ⑥ | 「元の `overflow` 値の復元を1本も測っていない。`useBodyScrollLock.test.ts` を新設してフックの契約を固めるべき」 | **事実が違う**。前便で入った `frontend/src/hooks/useBodyScrollLock.test.tsx:24-33` の `restores the original overflow value when locked changes back to false` が、元の値 `"scroll"` からの開閉を既に測っている。新設も追加も不要（メイン側で現物を開いて確認）。ただし今回足す隙間の補正には守り手が無いので、そちらの試験は新設した |

## 審査役が実測で確かめ、問題なしとした点

- `touch-action` の仕様理解と DOM 構造の主張は正しい（Modal は暗幕がダイアログの**親**、Sheet と Drawer は**兄弟**）。
  Modal に `touch-action: none` を入れてはいけない、という本便の判断は妥当で、子孫側で打ち消す代案も仕様上ない。
- 参照カウントは狂わない。StrictMode の二重実行・Drawer と Modal の同時開き・`open=true` のままの
  アンマウント（ルート遷移）・元の値が非空の場合、の4ケースを使い捨ての試験で測って正しく取得・解放された。
- `document.body.style.overflow` を直接書くコードは共通フック以外に無い（正本1つ）。
- `ConfirmModal` は Modal 金型経由（`ConfirmModal.tsx:37`）なので自動で恩恵を受ける。
- 呼び出し側は Modal/ConfirmModal 77・Drawer 39、重複を除いて90ファイルで設計の数字と一致。
- CSS の関所6本すべて緑・生の値なし・新規文言なし（i18n 影響なし）。
- 引用した行番号は ⑤ を除きすべて現物と一致。

## 2回目の独立審査（2026-12-25・REQUEST_CHANGES）

コードの振る舞いの誤りは0件。止めた理由は PR 本文と設計書の記述。

| # | 指摘 | 受理・不受理 | 直し |
|---|---|---|---|
| 1 | PR 本文が実在する3ファイルを「削除するファイル」と宣言している | **不受理** | 関所 `scripts/check-process-artifacts.js` の定義が「丸ごと消したファイルだけでなく、1行でも削除・変更した行があるファイル」。`git diff --numstat` で削除行があるのは `Drawer.test.tsx`(1)・`Modal.test.tsx`(1)・`Sheet.css`(4)、および今回の直しでコメントを差し替えた `MobileShell.test.tsx`(1) の4つで、宣言と一致（4つ目は関所が実際に検出したので追記した）。丸ごと消したファイルは0件 |
| 2 | §3 の暗幕の数え落とし（9→12） | **受理** | 数え方を `position: fixed` ＋ `inset: 0` に変え12か所へ。`style` 属性のライトボックス1件も注記。ただし `.karte-overlay` は `useInboxState.ts:354` で既に共通フックを呼んでおり「取りこぼし」ではない（審査の「次便で取りこぼす」は半分誤り）。G2 の母数は7か所へ |
| 3 | テストの後始末の順番の説明が事実と違う | **受理** | `MobileShell.test.tsx` を `cleanup()` → reset の同一 hook へ揃え、コメントと §4 を直した |
| 4 | PR 本文の数が現物と合わない（14→15ファイル・テスト8→9本・利用ファイル数） | **受理** | PR 本文を 15ファイル（製品8・テスト4・文書3）／新テスト9本／Modal 90・Drawer 38・重複を除き103（テストを除く import 行の grep）に直した |
| 5 | 横ずれの言い切りが広すぎる | **受理** | 「`body` の中身については」に限定し、固定配置は対象外と明記した |

1回目の記録にある「Modal/ConfirmModal 77・Drawer 39・重複を除いて90」と数が違うのは、
数え方（grep の当て方）の違い。本便は `*.test.*` を除いた import 行で数え直し、
Modal/ConfirmModal 90・Drawer 38・重複を除いて103 とした。どちらも「呼び出し側の変更は0」という
結論は変わらない。
