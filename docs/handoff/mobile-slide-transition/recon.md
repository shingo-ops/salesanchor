<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ（ゲートが実在確認する）。
     このPRに含まれないファイル・リポジトリ外のパスはバッククォートを付けない。
     守り手: はファイルパスか「人手で守る」のみ -->
# recon — スマホの受信箱で一覧↔会話を横に滑らせる（便2）

**仕事名**: mobile-slide-transition
**日付**: 2027-01-02
**対象ADR**: ADR-1106（関連: ADR-1105・ADR-137・ADR-140・ADR-067）
**担当**: architect

---

## 調べた問い

PO の指示「戻せるようになったら b の、画面が横に滑るアニメーションをつけて本格的なアプリ風にする」に対し、
**このリポジトリのデザイントークンとデザインシステムの決まりに従って**実装するには何に倣えばよいかを現物で確定する。

> 行番号は本PRの最終 HEAD 時点のもの。**書いたあとに機械で全件照合している**
> （ADR-1105 の便で file:line のずれを4回指摘された反省から、手順として固定した）。
> 照合は**実在・行の範囲・空行でないこと**に加え、**その行の中身が表の主張と合っているか**まで見る
> （便2 の4回目の審査で、実在だけを見る照合では CSS に行が挿入されたときのずれを捕まえられないと判明したため強化した）。

---

## file:line 引用表

| 引用先 `path:line` | 確認内容 |
|-------------------|---------|
| `frontend/src/tokens.css:151` | 本便で新設した `--duration-slow: 280ms`（duration 単体。既存の duration 群と同じ並びに置いた） |
| `frontend/src/tokens.css:157` | `--transition-slow` を `var(--duration-slow) var(--ease-standard)` に変更。**値は従来と同一** |
| `frontend/src/tokens.css:160` | `--ease-standard: cubic-bezier(0.4, 0, 0.2, 1)`。変更前の `--transition-slow` に直書きされていた曲線と**同じ文字列**＝正本が2か所にあった |
| `frontend/src/components/Drawer.css:45` | 既存のスライドの作法＝`transform: translateX(100%)` と、直後の `transition: transform var(--transition-slow)`。**直書きゼロ**。本便はこれに倣う |
| `frontend/src/components/HoverCard.css:69` | 動きを減らす設定（`@media (prefers-reduced-motion: reduce)`）の既存の書き方。本便はこれに倣う |
| `frontend/src/pages/inbox/InboxPage.tsx:174` | `selectedLeadId` の有無だけで `thread-open` クラスが付く。滑らせる向きの判定はこれ1つで足りる |
| `frontend/src/pages/inbox/InboxPage.tsx:203` | 一覧と会話を包む `.inbox-columns`。両パネルはこの直下の兄弟 |
| `frontend/src/pages/inbox/InboxPage.css:75` | `.inbox-columns` の基本定義（`flex:1; display:flex; overflow:hidden`）。本便ではスマホ幅でのみ `position: relative` を足す |
| `frontend/src/pages/inbox/InboxPage.css:1056` | 本便の肝（その1）。`transition: transform var(--transition-slow), visibility 0s linear var(--duration-slow);` ＝滑り終わってから隠す |
| `frontend/src/pages/inbox/InboxPage.css:1080` | 本便の肝（その2）。見える側だけ遅延を 0 に戻す規則。**これが無いと遅延が両方向に効いて滑りが見えない**（独立審査の指摘 止1） |
| `frontend/src/pages/inbox/InboxPage.css:1092` | 動きを減らす設定への対応（スマホ幅の中） |
| `frontend/src/pages/inbox/InboxPage.css:1105` | OS が既に画面を動かしたときだけ transition を止める指定（`html[data-ua-visual-transition]`） |
| `frontend/src/hooks/useHistoryLayer.ts:39` | 印の名前の正本 `UA_VISUAL_TRANSITION_ATTR`。CSS 側と JS 側で同じ値を2か所に書かないため export している |
| `frontend/tests-e2e/visual-language/viewer-helpers.ts:151` | 既存の「動きが収まるのを待つ」型＝固定時間待ちではなく `boundingBox()` のポーリング。本便の画面検査もこれに倣う |

---

## grep で確認した「無いこと」「在ること」

| 何を探したか | 結果 | 意味 |
|---|---|---|
| `frontend/src/tokens.css` の動きのトークン | **20個以上が整備済み**（duration 9・transition 6・easing 4・距離1） | **新しい時間・曲線を足す必要は無い**。外部調査で得た他社の実数値（Ionic の 540ms 等）は採らない |
| `--transition-slow` の用途コメント | 「ドロワー・モーダル展開」 | 本便の「パネルが画面に入る/出る」と用途が一致する |
| Drawer / Sheet / カルテパネルのスライド | いずれも `transform` + `transition: transform var(--transition-slow)`。**直書きゼロ** | 倣うべき作法が確立している |
| 一覧↔会話の出し分け（変更前） | `display: none` の切り替えのみ。動きの仕組みは**無かった** | 滑らせるには作りを変える必要があった |
| 一覧と会話のマウント | **条件付きレンダリングではない**（CSS で隠しているだけ） | `transform` 方式に変えても**描画する物は増えない** |
| `prefers-reduced-motion` | 4ファイルで使用。**Drawer・Sheet・カルテパネルには無い** | 本便で初めて受信箱に付ける。書き方は HoverCard に倣う |
| `hasUAVisualTransition` | 実装コードに**前例ゼロ** | 本便が最初。`useHistoryLayer` 1か所に集約する |
| `frontend/package.json` の差分 | **空**（追加ライブラリ 0） | 部品を足していない |

---

## 不明点リスト

| # | 不明点 | 解消方法 | 状態 |
|---|-------|---------|------|
| 1 | 動きのトークンを新設する必要があるか | `frontend/src/tokens.css` を現物で確認 | ✅ 解消済み（既存で足りる。新設は `--duration-slow` 1つだけで、これは `visibility` の遅延に実際に必要） |
| 2 | 既存のスライドはどう書かれているか | Drawer.css・Sheet.css・InboxPage.css のカルテパネルを確認 | ✅ 解消済み（`transform` + `--transition-slow`・直書きゼロ） |
| 3 | `--transition-slow` を書き換えて値が変わらないか | `--ease-standard` の中身と文字列比較 | ✅ 解消済み（同一。`280ms cubic-bezier(0.4, 0, 0.2, 1)` に解決される） |
| 4 | 両パネルを同時に描画すると重くならないか | InboxPage.tsx のレンダリングを確認 | ✅ 解消済み（**元から両方マウントされている**。CSS で隠していただけ） |
| 5 | 便1 の画面検査（`toBeHidden()`）が壊れないか | `visibility` を transition の遅延で切り替え、落ち着いた後は `hidden` になる設計にした | ✅ 設計で解消。ただし**当初の前提（hidden→visible は遅延が効かない）は誤り**で、独立審査の指摘 止1 により「見える側は遅延を 0 に戻す」指定を足して解決した。**ブラウザでの確認は CI の画面検査が初出**（B3） |
| 6 | 動きを減らす設定への対応に前例があるか | grep | ✅ 解消済み（4ファイルに前例。Drawer・Sheet には無いので受信箱が初） |
| 7 | iPhone で OS の動きと二重にならないか | `hasUAVisualTransition` を実装 | ⏳ **この端末では確認できない**（手元は Android のみ）。PO の iPhone が要る |

| 8 | この端末で画面検査（Playwright）を実行できるか | 実行を試みた | ❌ **動かない**（`ubuntu26.04-arm64` 非対応でブラウザを入れられない）。画面検査は**書いたが未実行**で、**CI で初めて走る** |

**未解決ゼロ確認**: #1〜#6 は解消済み。#7・#8 は**手元の機材では原理的に測れない**もので、設計判断には影響しない
（#7 は未対応環境では従来どおり動く作りにしてある。#8 は CI で走る）。

---

## 補足

- 本便は**スマホ幅（≤767px）の受信箱のみ**が対象。PC・タブレットの CSS は1行も触っていない。
- 在庫表の詳細ドロワー・タブレットのカルテパネル（便1.5）は本便の対象外。ADR-1105 の設計書に宿題として記録済み。
