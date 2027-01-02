# ADR-1106: スマホの受信箱で一覧↔会話を横に滑らせる

| 項目 | 内容 |
|------|------|
| ステータス | Accepted |
| 決定日 | 2027-01-02 |
| 起案者 | Opus（メインセッション） |
| 承認 | Shingo 2027-01-02「まず、Aで進めて画面が戻せるようにして、戻せるようになったらbの、画面が横に滑るアニメーションをつけて本格的なアプリ風にする」 |
| 関連ADR | ADR-1105（便1: スマホの画面遷移を履歴ベースにする）・ADR-137（Adaptive Shell）・ADR-140（下部タブバー）・ADR-067（デザイントークンの強制） |
| 関連doc | `docs/handoff/mobile-slide-transition/design.md`・`docs/handoff/mobile-slide-transition/recon.md` |

---

## What（何をするか）

スマホ幅（≤767px）の受信箱で、一覧↔会話の切り替えを**横に滑らせる**。便1（ADR-1105）で「払って戻れる」ようにした続きで、その動きに見た目を付ける。

- `display: none` による出し分けをやめ、両方を描画したまま `transform: translateX()` でずらす。
- **PC・タブレット（768px 以上）は一切変えない**。変更は `@media (max-width: 767px)` の内側のみ。
- 自前のスワイプ検出は**引き続き作らない**（ADR-1105 の決定を維持）。

### 段階

| 便 | 範囲 | 本ADRでの扱い |
|---|---|---|
| 便2 | 受信箱のスマホ幅（一覧↔会話） | 本ADRで決定・実装 |
| 便1.5 | 在庫表の詳細ドロワー・タブレットのカルテパネル | 本ADRの対象外（ADR-1105 の宿題として別便） |

---

## Why（なぜこうするか）

### 動きを付ける理由

便1 で「戻れる」ようにはなったが、切り替わりが一瞬で入れ替わるため、どちらの向きに移動したのかが分かりにくい。PO の指示は「本格的なアプリ風にする」。

### 既存のトークンをそのまま使う理由（デザイントークン遵守）

`frontend/src/tokens.css` には**動きのトークンが既に整備されている**。とくに `--transition-slow` は用途コメントが「ドロワー・モーダル展開」で、今回の「パネルが画面に入る/出る」と用途が一致する。Drawer・Sheet・カルテパネルはすべてこのトークンで実装されており（`transform: translateX(100%→0)` + `transition: transform var(--transition-slow)`）、**直書きはゼロ**。本便もこの作法に倣う。

外部調査で得た他社の実数値（Ionic の 540ms / `cubic-bezier(0.32,0.72,0,1)` 等）は**採用しない**。このリポジトリには既に決まった作法があり、外から持ってきた数値を直書きすることは ADR-067 に反する。

### 1つだけ正本を直す

変更前の `--transition-slow` は `280ms cubic-bezier(0.4, 0, 0.2, 1)` と値を直に書いており、**同じ曲線が `--ease-standard` にも書かれていた**（正本が2か所）。本便では

```css
--duration-slow: 280ms;
--transition-slow: var(--duration-slow) var(--ease-standard);
```

に変え、**値は1文字も変えない**（`280ms cubic-bezier(0.4, 0, 0.2, 1)` に解決される）。`--duration-slow` は本便で実際に必要（下記「滑り終わってから隠す」の遅延に、曲線なしの時間が要る）。非色トークンなので `frontend/src/tokens.css` の `:root` のみに追加する（ADR-067 の手順）。

### 「滑り終わってから隠す」を採る理由

ずらしただけでは、画面の外にあるパネルが**読み上げソフトから読め、タブ移動でも入ってしまう**。そこで `visibility` を transition の遅延で切り替える。

```css
transition: transform var(--transition-slow), visibility 0s linear var(--duration-slow);
```

**遅延は両方向に効く**。そのため上の指定だけでは、入ってくる側も滑っている間ずっと `visibility: hidden` のままになり、着いた瞬間にパッと現れる＝**滑りが見えない**。これは独立審査（2027-01-02）が捕まえた実際の不具合で、当初この ADR は「hidden→visible は即座に適用される仕様」と誤って書いていた。

正しくは、**見える側だけ遅延を打ち消す**必要がある。

```css
.inbox-wrapper:not(.thread-open) .inbox-left-panel,
.inbox-wrapper.thread-open .inbox-center { transition-delay: 0s; }
```

この2つを合わせて初めて、**入ってくる側は滑っている間ずっと見えていて、出ていく側は滑り終わってから消える**という意図した動きになる。落ち着いた後は出ていった側が `visibility: hidden` になるため、読み上げ・タブ移動から外れ、**ADR-1105 の画面検査（`toBeHidden()`）もそのまま通る**。

### OS の動きと二重にしない

iPhone のホーム画面アプリで端から払うと、ブラウザ側が既に画面を動かしている。その上で自前の動きも走ると二重になる。`popstate` の `hasUAVisualTransition` が `true` のときだけ、`<html>` に一時的な印を付けて**その1回だけ** transition を止める。印の付け外しは `frontend/src/hooks/useHistoryLayer.ts`（便1 で作った履歴の正本）1か所に集約する。

この API は Baseline 2026年3月以降。未対応の環境では値が `undefined` になるだけで、従来どおり動く（壊れない）。

### スコープ外（意図的に除外）

- PC・タブレットの見た目・挙動。
- 在庫表の詳細ドロワー、タブレットのカルテパネル（便1.5）。
- 自前のスワイプ検出（ADR-1105 の決定を維持）。
- スクロール位置の復元（ADR-1105 で PO 決定により見送り中）。

---

## 弊害・トレードオフ

| リスク | 対策 |
|---|---|
| 画面外のパネルが読み上げ・タブ移動に残る | `visibility` の遅延切り替え。ADR-1105 の `toBeHidden()` 検査で機械的に固定 |
| `<html>` の印が外れず残り、動きが出なくなる | 後片付け・`visibilitychange`・`pagehide` の3経路で外す。守り手を単体試験に置く |
| 印が外れるのが早すぎて仕組みが効かない | フレームを2回ぶん覆う。守り手を単体試験に置く |
| `--transition-slow` の書き換えが Drawer・Sheet・カルテに波及 | 値が同一であることを機械で確認。画面検査も緑であること |
| **iPhone での見え方が確認できない** | この端末は Android のみ。**実機確認は PO の iPhone が要る**と正直に記録する |
| 動きを減らす設定の利用者に動きが出る | `@media (prefers-reduced-motion: reduce)` で `transition: none` |

---

## 維持の仕組み

- 守り手: `frontend/src/hooks/useHistoryLayer.ts`（OS の動きとの二重再生を避ける印の付け外しを1か所に固定する）
- 守り手: `frontend/src/hooks/useHistoryLayer.uaVisualTransition.test.tsx`（印が残らない・早く外れない・PC では張らないことを機械で固定する）
- 守り手: `frontend/tests-e2e/visual-language/inbox-slide-transition.spec.ts`（滑っていること・**滑っている最中に見えていること**・落ち着いた後に隠れていること・PC/タブレットが不変であることを実ブラウザで固定する）
- 守り手: `frontend/src/pages/inbox/InboxPage.reducedMotion.test.ts`（動きを減らす設定で動かないこと・**見える側の遅延を打ち消す規則が両方向とも在ること**を CSS の本文から固定する）
- 守り手: 人手で守る（理由: 「他社の実数値を直書きしない」「動きのトークンを新設しない」という**足さない約束**は機械で検出しにくいため、本ADRと設計書に明記して審査で見る）
