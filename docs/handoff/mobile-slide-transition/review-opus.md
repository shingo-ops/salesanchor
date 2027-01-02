# Opus 審査記録 — mobile-slide-transition（便2）

**審査者**: Claude Opus 5（メインセッション）＋ 独立審査（opus・読み取り専用）
**日付**: 2027-01-02
**対象**: `release/mobile-slide-transition`

**審査の経緯**:

| 回 | 審査者 | 結果 | 指摘 |
|---|---|---|---|
| 1回目 | メインセッション（実装直後） | 指摘2件を出して修正を確認 | `<html>` の印が残る経路／1フレームでは短すぎて仕組みが無意味 |
| 2回目 | 独立審査（opus） | **REQUEST_CHANGES** | 止1〜止9（最重要は「滑りが見えない」） |

指摘はすべて**本審査者が現物で再確認してから**直した（報告を鵜呑みにしていない）。

---

## 審査の名義について（正直な申告）

規約（ADR-1029）は `subagent_type: reviewer`・model opus の審査役を求めるが、このセッションは開始地点が作業場所の外だったためプロジェクト用エージェントが読み込まれておらず `reviewer` 型を起動できない（ADR-1029 の関所フック自体もこの端末に未導入）。PO 決定（2027-01-02「独立審査の結果で進める・記録は正直に注記」）に基づき、**model opus の独立審査（読み取り専用）で代替した**。ADR-1105（便1）と同じ扱い。

---

## 1回目（メインセッション）の指摘と対応

| # | 指摘 | 対応 | 守り手が本物か |
|---|---|---|---|
| 1 | **タブを裏に回すと `<html>` の印が外れず残る**（`requestAnimationFrame` が走らないため。復帰後もスライドが無効のままになる再現しにくい不具合） | 後片付け・`visibilitychange`(hidden)・`pagehide` の3経路で外す | **外すと実際に落ちることを確認済み** |
| 2 | **1フレームでは短すぎて仕組み自体が無意味**（`popstate` → ルーターの location 更新 → React の再描画は後のフレームに回ることがあり、クラスが変わる前に印が外れる） | `requestAnimationFrame` を2回ネストしてクラス変更のコミットを覆う | **外すと実際に落ちることを確認済み** |

確認のたびに控えから復元し、`md5sum` でファイルが元どおりであることを検証している。

---

## 2回目（独立審査）の指摘と対応

### 止1【最重要・本番が壊れる】滑りが見えない

`transition: ... visibility 0s linear var(--duration-slow)` の**遅延は両方向に効く**。そのため**入ってくる側も滑っている間ずっと `visibility: hidden`** のままで、着いた瞬間にパッと現れる＝**この便の目的（横に滑る）が見た目として起きていなかった**。

**本審査者の再確認**: `frontend/src/pages/inbox/InboxPage.css` の該当規則を読み、`.inbox-wrapper.thread-open .inbox-center` が `transition` を上書きしていないこと（＝遅延がそのまま掛かること）を確認。**指摘は事実**。

**対応**: 見える側だけ遅延を打ち消す指定を足した。

```css
.inbox-wrapper:not(.thread-open) .inbox-left-panel,
.inbox-wrapper.thread-open .inbox-center { transition-delay: 0s; }
```

**守り手**: `frontend/src/pages/inbox/InboxPage.reducedMotion.test.ts` に、この指定が消えたら落ちる検査を置いた。**外すと実際に落ちることを確認済み**。

あわせて、同じ誤りを断定形で書いていた説明を4か所すべて直した（CSS のコメント・ADR-1106・design.md・recon.md）。

**画面検査が捕まえられなかった理由も記録する**: `boundingBox()` は `visibility: hidden` の要素にも箱を返すため、「見えないまま滑った」でも位置の検査は緑になる。検査に「滑っている最中に見えているか」の判定を足す必要がある（次便への申し送り 5）。

### 止2〜止9（記録の食い違い・検査の不足）

| # | 指摘 | 再確認 | 対応 |
|---|---|---|---|
| 止2 | 引用先 `00-design-B.md` がリポジトリに存在しない（10か所。うち1つは恒久の ADR-067） | **事実**（`find` で0件） | 全10か所を `docs/handoff/mobile-slide-transition/design.md` に直した |
| 止3 | B6 の主張「直書きは1行だけ」が現物と食い違う（`visibility 0s` と `linear` がある） | **事実** | B6 を実態に書き換え、**`0s`（遅延の有無を表す零）と `linear`（前例あり）を例外として明記** |
| 止4 | **画面検査を書いたが実行していない**ことがどこにも書かれていない | **事実**（3文書に記載0件） | recon.md の不明点リストに #8 として追加し、design.md の「測れないこと」にも明記 |
| 止5 | B8（動きを減らす設定）に対応する試験が存在しない | **事実** | `frontend/src/pages/inbox/InboxPage.reducedMotion.test.ts` を新設（3本）。**外すと落ちることを確認済み** |
| 止6 | SSOT の主張「CSS 側と JS 側で同じ文字列を2か所に書かない」が誤り（CSS の属性セレクタには書かざるを得ない） | **事実** | 「JS はこの定数だけ／CSS は属性セレクタのため技術上避けられない／この2種類以外に増やさない」と正確に書き直した |
| 止7 | design.md の `path:line` 引用2件がずれ | **事実** | 直し、**引用19件を機械で全数照合して問題0件**を確認 |
| 止8 | バッククォート内に裸のファイル名が残っている（関所が赤にする） | **事実** | 両文書で0件にした |
| 止9 | 台帳の状態表記（「PR 起票」だが未起票／便1の行が「便2 未着手」のまま） | **事実** | `docs/specs/inbox/README.md` の2行を実態に直した |

---

## 独立審査が「合格」と確認した点（根拠つき）

- **トークン**: `--transition-slow` の解決値は**完全に同一**（`--duration-slow` と `--ease-standard` はいずれもリポジトリ全体で定義が1回だけ、下位スコープでの再定義なし）。`cubic-bezier` の新規追加 0 件、距離の直書き 0 件。ADR-067 の手順どおり（非色トークンを `frontend/src/tokens.css` の `:root` のみに追加、`frontend/src/index.css` は差分0、ADR の表に追記）。
- **CSS の検査**: `check:css-values` `check:css-colors` `check:dark-parity` `check:undefined-css-vars` `check:stylelint` ほか計11種が**すべて PASSED**。
- **範囲逸脱なし**: CSS の変更はすべて `@media (max-width: 767px)` の内側。`.inbox-center` は基本定義の `display: flex` を失っていない。高さも `.inbox-wrapper → .inbox-main-area → .inbox-columns` の連鎖で確定する。
- **変形による副作用なし**: 両パネルが `transform` を持つと `position: fixed` の子孫の包含ブロックになるが、受信箱で `fixed` なのはカルテパネルと暗幕の2つだけで、どちらも変形するパネルの**外**（兄弟）。パネル内の覆いは全部 `createPortal` で body 直下。
- **便1 を壊していない**: `useHistoryLayer.ts` の既存の効果は無改変（追加行のみ・削除行0）。便1 の画面検査は**無変更**。
- **退行なし**: `npx vitest run --config vitest.unit.config.ts src/hooks src/pages/inbox` が **40ファイル / 353試験すべて緑**。

---

## 残っているリスク（正直な申告）

1. **画面検査がこの端末で走っていない**。`ubuntu26.04-arm64` で Playwright のブラウザを入れられないため。**CI で初めて走る**。赤が出たら件数行を読んで原因を切り分ける。
2. **iPhone での見え方が確認できない**（手元は Android のみ）。OS の動きとの二重再生を防ぐ仕組みは入れ守り手も置いたが、**効き目の確認には PO の iPhone が要る**。
3. **「本格的なアプリ風か」は主観**。機械で測れるのは「滑っているか（位置が時間とともに変わるか）」まで。最終的な見た目の合否は PO の目視で決める。

---

## 次便への申し送り（差し戻し事由ではない）

1. `--inbox-center-min-h` がどこからも参照されなくなった（旧 `.thread-open .inbox-center` の `min-height` が唯一の利用者だった）。死んだトークンの掃除。
2. 単体試験の未カバー2点: `pagehide` 経路と、連続 `popstate` での `cancelPendingFrames()`。
3. rAF 2段でも原理的には取りこぼしうる（React のコミット順に依存）。iPhone 実機でしか確かめられないので、PO の確認の観点に入れる。
4. `useHistoryLayer` を `enabled=true` で同時に2か所使うと、片方のアンマウントがもう片方の印も消す。現状は受信箱1か所なので影響なし（便1.5 で広げるときに再検討）。
5. **画面検査に「滑っている最中に見えているか」の判定を足す**。`boundingBox()` は `visibility: hidden` でも箱を返すため、位置だけでは止1 の不具合を捕まえられない。
