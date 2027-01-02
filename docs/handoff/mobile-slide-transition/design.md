<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ（ゲートが実在確認する）。
     このPRに含まれないファイル・リポジトリ外のパスはバッククォートを付けない。
     守り手: はファイルパスか「人手で守る」のみ -->
# Phase 3 設計 — スマホの受信箱で一覧↔会話を横に滑らせる（便2）

**対象ADR**: ADR-1106（関連: ADR-1105・ADR-137・ADR-140・ADR-067）
**recon**: docs/handoff/mobile-slide-transition/recon.md
**日付**: 2027-01-02
**担当**: Planner（Opus メインセッション）

---

## 外部・過去事例の参照と我々への応用

| # | 参照元 | 数値・事実 | 我々への応用 |
|---|---|---|---|
| 1 | 社内（`frontend/src/components/Drawer.css:45` ほか） | Drawer・Sheet・カルテパネルは**すべて** `transform: translateX(100%→0)` + `transition: transform var(--transition-slow)`。**直書きゼロ** | **これに倣う**。本便が独自の書き方をしない理由 |
| 2 | 社内（`frontend/src/tokens.css:157`） | `--transition-slow` の用途コメントが「ドロワー・モーダル展開」 | 用途が一致するのでそのまま使う。**新しい時間・曲線を足さない** |
| 3 | Ionic Framework（core/src/utils/gesture/swipe-back.ts ほか・便1の調査で原典を確認） | 起動域 50px／完走は速度 0.2 超または画面幅の半分超／**540ms**／`cubic-bezier(0.32,0.72,0,1)`／背面 -33% パララックス | **採用しない**。社内に確立した作法（#1・#2）があり、外から持ってきた数値の直書きは ADR-067 に反する。記録としてのみ残す |
| 4 | Telegram Web A / Telegram Web K（公式OSS・便1の調査で原典を確認） | 横スライドを素の CSS transform で実装。**iOS の端スワイプは検知するだけで拾わない**（`SAFARI_EDGE_BACK_GESTURE_LIMIT`・左端30pxを捨てる） | 「自前のスワイプ検出を作らない」という ADR-1105 の決定を裏づける。本便でも作らない |
| 5 | MDN `PopStateEvent.hasUAVisualTransition` | 「returns `true` if the user agent performed a visual transition for this navigation before dispatching this event」。**Baseline 2026年3月以降** | OS が既に動かしたときだけ自前の動きを止める。未対応環境では `undefined` になり従来どおり動く |
| 6 | 便1（ADR-1105）の外部調査 | Chrome 実測で「モバイルのページ移動の**5回に1回**が戻る/進む」 | 戻る導線の見た目を整える価値の裏づけ |

---

## 0. この便でやること / やらないこと

**やる**: スマホ幅（≤767px）の受信箱で、一覧↔会話の切り替えを**横に滑らせる**。
**やらない**: PC・タブレットの変更／自前のスワイプ検出／在庫表・カルテ（便1.5）／履歴の仕組みの変更。

## 1. 現物で確認した事実（すべて自分で開いて確認）

| # | 事実 | 出典 |
|---|---|---|
| 1 | **動きのトークンは既に完備**。`--transition-slow`（用途コメント「ドロワー・モーダル展開」。**変更前**は `280ms cubic-bezier(0.4, 0, 0.2, 1)` の直書きだった） | `frontend/src/tokens.css:157` |
| 2 | `--ease-standard: cubic-bezier(0.4, 0, 0.2, 1)`＝**#1 の曲線と完全に同じ文字列** | `frontend/src/tokens.css:160` |
| 3 | 既存のスライドは全部「`position` + `transform: translateX(100%→0)` + `transition: transform var(--transition-slow)`」。**直書きゼロ** | `frontend/src/components/Drawer.css:45-47`、Sheet.css、InboxPage.css のカルテパネル |
| 4 | スマホの一覧↔会話は**変更前は `display: none` の出し分け**で、動きの仕組みは一切無かった（**行番号は変更前のもの**。本PR適用後の同じ位置は transform の規則に置き換わっている） | 変更前の frontend/src/pages/inbox/InboxPage.css |
| 5 | **一覧と会話は常に DOM にある**（条件付きレンダリングではなく CSS で隠しているだけ） | `frontend/src/pages/inbox/InboxPage.tsx:202-210` |
| 6 | `.inbox-columns` は PC で `flex:1; display:flex; overflow:hidden`、スマホ幅で `flex-direction: column; overflow: hidden; min-height: 0` | `frontend/src/pages/inbox/InboxPage.css:75-79` とスマホ幅ブロック |
| 7 | `prefers-reduced-motion` は4ファイルで使用。**Drawer・Sheet・カルテパネルには無い** | loading-animations.css / AppUpdateNotice.css / HoverCard.css / source-raw-pane.css |
| 8 | `hasUAVisualTransition` は実装コードに**前例ゼロ** | grep 0 件 |
| 9 | 画面検査で動きを待つ既存の型は**固定時間待ちではなく `boundingBox()` のポーリング** | `frontend/tests-e2e/visual-language/viewer-helpers.ts:151` の `waitPanelSlidIn` |

## 2. トークンの扱い（PO 指示「金型登録のないハードコード禁止」への対応）

**新しい時間・曲線の値は足さない。** 既存の `--transition-slow` をそのまま使う。用途（パネルが画面に入る/出る）が一致し、Drawer・Sheet・カルテパネルと同じ作法になる。

ただし**1つだけ正本を直す**。現状 `--transition-slow` は `280ms` と曲線を**直に**書いており、`--ease-standard` と**同じ曲線が2か所に書かれている**（事実 #1・#2）。これは「正本が2か所にあると片方が黙って嘘になる」状態。そこで:

```css
--duration-slow: 280ms;                                  /* 新設（duration 単体。既存の duration 群と同じ並び） */
--transition-slow: var(--duration-slow) var(--ease-standard);  /* 値は従来と完全に同一 */
```

- **値は1文字も変わらない**（`280ms cubic-bezier(0.4, 0, 0.2, 1)` に解決される）。実装後、解決値が同一であることを機械で確かめる。
- `--duration-slow` は**便2で実際に必要**（下の 3-2 の `visibility` の遅延に、曲線なしの duration 単体が要る）。使わないトークンを足すのではない。
- **非色トークンなので `:root` のみに足す**（ADR-067 の手順。色トークンだけが index.css の `:root` と `:root.force-dark` の両方）。
- ADR-067 の「コンポーネントトークン」表にも追記する（手順4）。

## 3. 作り

### 3-1. 方式：2枚を重ねて横にずらす（スマホ幅だけ）

`display: none` をやめ、**両方を描画したまま `transform` でずらす**。既存の Drawer と同じ考え方を2枚に適用する。

```
.inbox-columns（position: relative; overflow: hidden）
  ├ .inbox-left-panel  …  通常 translateX(0)      / 会話を開くと translateX(-100%)
  └ .inbox-center      …  通常 translateX(100%)   / 会話を開くと translateX(0)
```

- 両方 `position: absolute; inset: 0` にし、`transition: transform var(--transition-slow)`。
- **スマホ幅（`@media (max-width: 767px)`）の中だけ**で行う。PC・タブレットの CSS は1行も触らない。
- 事実 #5 のとおり**両方とも既にマウントされている**ので、描画するものが増えるわけではない。

### 3-2. 隠れている側を「本当に隠す」（ここが肝）

ずらしただけでは、画面の外にあるパネルが**読み上げソフトから読める・タブ移動で入ってしまう**。さらに、画面検査の既存の判定（`toBeHidden()`）も通らなくなる。

そこで **`visibility` を遅らせて切り替える**。

```css
transition: transform var(--transition-slow),
            visibility 0s linear var(--duration-slow);   /* 滑り終わってから隠す */
```

**ただし遅延は両方向に効く**（独立審査が捕まえた実際の不具合。当初この設計書は「入ってくる側は遅らせない」と誤って書いていた）。そのため、**見える側だけ遅延を打ち消す**指定を必ず添える。

```css
.inbox-wrapper:not(.thread-open) .inbox-left-panel,
.inbox-wrapper.thread-open .inbox-center { transition-delay: 0s; }
```

- 出ていく側: 遅延が残るので、滑っている間は見えていて、**滑り終わった瞬間に `visibility: hidden`** になる。
- 入ってくる側: 上の指定で遅延が 0 になるので、**滑っている間ずっと見えている**。この指定が無いと滑りが見えない。
- 結果として、**落ち着いた後は `visibility: hidden`** なので
  - 読み上げ・タブ移動から外れる
  - **便1 の画面検査の `toBeHidden()` がそのまま通る**（`visibility: hidden` は「隠れている」と判定される）

### 3-3. 動きを減らす設定への配慮

```css
@media (prefers-reduced-motion: reduce) {
  .inbox-left-panel, .inbox-center { transition: none; }
}
```
既存の HoverCard.css:69-73 と同じ書き方に倣う（Drawer・Sheet には前例が無いので、ここで初めて付ける）。

### 3-4. OS の戻るで二重に動かさない（`hasUAVisualTransition`）

iPhone のホーム画面アプリで端から払うと、**OS 側が既に画面を動かしている**。その上で我々の動きも走ると二重になる。

- 便1 の正本 `frontend/src/hooks/useHistoryLayer.ts` に、`popstate` を見て
  `event.hasUAVisualTransition === true` のときだけ**その1回だけ動きを止める**仕組みを足す。
- 仕組みは「`<html>` か受信箱の根に一時的な印を付け、次の描画で外す」形にし、**印が付いている間は `transition: none`**。
- この API は **2026年3月以降の Baseline**（MDN）。古い環境では `undefined` になるだけなので、**その場合は従来どおり動く**（壊れない）。
- **正本は `useHistoryLayer` 1か所**。各ページに同じ処理を散らさない。

## 受け入れ基準

| 基準 | 検証方法 |
|------|---------|
| B1: スマホ幅で会話を開くと、会話が右から滑って入る | 画面検査（`frontend/tests-e2e/visual-language/`）。`boundingBox()` をポーリングし、開始時に右端の外→最後に画面に収まる、を確かめる（既存 `frontend/tests-e2e/visual-language/viewer-helpers.ts:151` と同じ型） |
| B2: 戻ると一覧が左から滑って戻る | 同上（`page.goBack()` 後に一覧の位置が収まる） |
| B3: 落ち着いた後、画面外のパネルは隠れている | 便1 の既存検査（`toBeHidden()`）がそのまま通ること |
| B4: 便1 の戻る機能が壊れていない | 便1 の画面検査3本と単体試験が緑のまま |
| B5: PC・タブレットの見た目と挙動が変わらない | 画面検査（768px・1280px）で従来どおり。CSS の変更がスマホ幅の `@media` の中だけであること |
| B6: 新しい直書きの**設計値**を足していない | `frontend/src` の差分の追加行を機械で走査し、**設計値の直書きが `frontend/src/tokens.css` の `--duration-slow: 280ms;` の1行だけ**であること。`cubic-bezier` の新規追加は 0 件、距離の直書きも 0 件。**例外として認める3つ**: ①`visibility 0s`（遅延の有無を表す零）②`transition-delay: 0s`（同じく遅延なしを表す零。止1 の直しで追加）③`linear`（`frontend/src/loading-animations.css` に前例あり）。いずれも時間の設計値ではない。独立審査の指摘 止3 で明文化 |
| B7: `--transition-slow` の解決値が従来と同一 | 変更前後の値を機械で突き合わせる |
| B8: 動きを減らす設定で動かない | 単体試験（`frontend/src/pages/inbox/InboxPage.reducedMotion.test.ts`・3本）。①`@media (prefers-reduced-motion: reduce)` が在ること ②その中で両パネルの `transition: none` が効くこと ③**見える側の遅延を打ち消す規則が両方向とも在ること**（止1 の再発防止）を CSS の本文から確かめる。**ブラウザでの実動作は画面検査が CI で走って初めて確認できる**（この端末では Playwright が動かない） |
| B9: OS が既に動かしたときは我々の動きを止める | 単体試験（`popstate` に `hasUAVisualTransition: true` を載せて発火し、印が付くこと／`false` や未対応で付かないこと） |
| B10: 追加した部品は0個 | `frontend/package.json` の差分が空 |

## 5. 危ないところ（先に分かっているもの）

| リスク | 対策 |
|---|---|
| 画面外のパネルが読み上げ・タブ移動に残る | 3-2 の `visibility` の遅延切り替え。B3 で固定 |
| 便1 の画面検査が壊れる | 同上。`toBeHidden()` が通ることを B3 で明示的に確かめる |
| `position: absolute` にすると高さが出ない | `.inbox-columns` に高さを与える（既存の `flex:1` と `min-height: 0` を崩さない）。画面検査 B5 で PC 側の不変も見る |
| 滑っている最中に下部タブバーがちらつく | ADR-140 の下部タブバーは `selectedLeadId` 連動。便1 の A8 の検査がそのまま効く |
| iPhone で OS の動きと二重になる | 3-4。ただし**この端末は Android のみ**なので、iPhone での二重は**実機で確かめられない**。そう正直に記す |
| `--transition-slow` の書き換えが Drawer・Sheet・カルテに波及 | 値が同一であることを B7 で機械確認。画面検査（在庫表・受信箱）も緑であること |

## 6. 測れないこと（正直な申告）

- **iPhone（iOS）での見え方は、この端末では確かめられない**（手元にあるのは Android の SC-51G のみ）。
  `hasUAVisualTransition` の効き目も含め、iPhone での確認は PO の端末が要る。
- 「本格的なアプリ風かどうか」は主観。**機械で測れるのは「滑っているか（位置が時間とともに変わるか）」まで**。
  最終的な見た目の合否は PO の目視で決める。


---

## 技術 How・KPI

- KPI: 追加ライブラリ **0 件**（`frontend/package.json` の差分が空）。新設する動きのトークンは `--duration-slow` **1つだけ**で、これは `visibility` の遅延に実際に必要。
- 技術選択: 既存トークン `--transition-slow` と `transform` のみ。理由は上の外部事例 #1〜#4。
- 正本の置き場: 印の名前は `frontend/src/hooks/useHistoryLayer.ts` の `UA_VISUAL_TRANSITION_ATTR` に置き、**JS 側はここだけ**を参照する。
  ただし **CSS は属性セレクタに文字列を書かざるを得ない**ため、`frontend/src/pages/inbox/InboxPage.css` の
  `html[data-ua-visual-transition]` には同じ文字列が現れる（技術上避けられない。独立審査の指摘 止6 で明文化）。
  この2種類（JS の定数・CSS のセレクタ）以外に同じ文字列を増やさないこと。

---

## 計画票

| ステップ | 内容 | 担当 |
|---------|------|------|
| 1 | デザイントークン・既存の作法の調査 | recon ✅ |
| 2 | 設計（トークンを新設しない判断・滑り終わってから隠す方式） | Opus ✅ |
| 3 | 実装（CSS・hook・試験） | Generator ✅ |
| 4 | 審査の指摘（印が残る/効かない経路）の修正 | Opus + Generator ✅ |
| 5 | 独立審査 | Opus |
| 6 | 本番反映後に実機（Android）で滑りを確認 | Opus |
| 7 | iPhone での確認 | **PO の端末が要る** |

---

## 継続

- 完了後の監視: `frontend/src/hooks/useHistoryLayer.ts` を履歴と印の正本として固定。各ページに同じ処理を散らさない。
- 次フェーズへの引き継ぎ: **便1.5**（在庫表の詳細ドロワー・タブレットのカルテパネル）。ADR-1105 の設計書に宿題3件を記録済み。

---

## 維持の仕組み

- 守り手: `frontend/src/hooks/useHistoryLayer.ts`（印の付け外しを1か所に固定する）
- 守り手: `frontend/src/hooks/useHistoryLayer.uaVisualTransition.test.tsx`（印が残らない・早く外れない・PC では張らないことを機械で固定する。**いずれも直しを外すと実際に落ちることを確認済み**）
- 守り手: `frontend/tests-e2e/visual-language/inbox-slide-transition.spec.ts`（滑っていること・**滑っている最中に見えていること**・落ち着いた後に隠れていること・PC/タブレットが不変であることを実ブラウザで固定する）
- 守り手: `frontend/src/pages/inbox/InboxPage.reducedMotion.test.ts`（動きを減らす設定で動かないこと・**見える側の遅延を打ち消す規則が両方向とも在ること**を CSS の本文から固定する。3本）
- 守り手: `frontend/src/tokens.css`（時間と曲線の正本。`--transition-slow` が `--duration-slow` と `--ease-standard` を参照する形になったので、280ms も曲線も1か所でしか定義されない）
- 守り手: 人手で守る（理由: 「他社の実数値を直書きしない」「動きのトークンをむやみに新設しない」という**足さない約束**は機械で検出しにくいため、ADR-1106 と本設計書に明記して審査で見る）
