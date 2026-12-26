# design: 受信箱の全画面ダイアログ4つにも背面スクロール固定を入れる

起点 origin/main SHA: cdda730c6
recon: docs/handoff/inbox-dialog-scroll-lock/recon.md
前便の設計: docs/handoff/modal-drawer-scroll-lock/design.md（§5 G2 に本便の宿題を残したもの）

## §0 KGI / この便で達成すること

受信箱で「連絡先カルテ」「送信下訳プレビュー」「送信ガード確認」「画像ライトボックス」の
どれかを開いている間、スマホで背面（ページ全体）が指で動かないこと。
前便 PR #5970 で金型3つ（Modal・Drawer・「もっと」シート）に入れた振る舞いを、
金型を通していない受信箱のダイアログにも**同じ正本**で行き渡らせる。

## §1 区分と根拠

区分: B-1（不具合修正）。触る製品コードは3ファイル
（`frontend/src/pages/inbox/useInboxState.ts` / `frontend/src/pages/inbox/InboxMessageThread.tsx` /
`frontend/src/pages/inbox/InboxPage.css`）とその単体テスト。共通クラスの
`frontend/src/components.css` は触らない（理由は §2-5）。
画面・API・表・金型を新設せず、前便で作った共通フック `frontend/src/hooks/useBodyScrollLock.ts` を呼ぶだけ。
危険パス・.sql・正本文書に当たらず、ファイル名に auth/session/permission/payment を含まない。
ADR-1015 により、B 区分は KGI・設計の PO 承認なしで PR まで進める。

ADR-122（実ページ標準部品化）は「raw div モーダルを Modal 部品へ順次置き換える（各PR個別）」ことを
既に決めており、連絡先カルテの `.modal-overlay` はその対象そのものである（recon §8）。
本便はその置き換えではなく**背面固定だけ**を入れる。置き換えは §5 G5（ADR-122 の続き）。

ADR-144（UI 共通部品の遵守ガバナンス）§1。「開いたら全面を覆うものは背面を止める」は部品側が持つべき
振る舞いである。本便の4つは金型を通していないため、**正本のフックを各ダイアログの開閉状態で呼ぶ**形で
同じ振る舞いを与える（フックは作り直さない＝正本は1つ）。金型そのものへの寄せ替えは §3・§5 G5。

CSS を触るため ADR-067（デザイントークン強制・ダークモード色規約）の対象でもある。
本便で足すのは `overscroll-behavior: contain` の3行だけで、色・px/hex の生の値は追加しない。

### B-1 に必要な「期待値」と「実際の挙動」

#### 期待値

前便で確立した正本 `frontend/src/hooks/useBodyScrollLock.ts`（参照カウントで重なりを数え、
0→1 で `document.body` の `overflow` を保存して hidden、1→0 で元へ戻す）を、全面を覆うものすべてが呼ぶ。

#### 実際の挙動（recon §2 で実測）

受信箱で `useBodyScrollLock` を呼んでいるのは `frontend/src/pages/inbox/useInboxState.ts:354`
（カルテパネル）の1か所だけ。本便の4つは1つも呼んでいない＝開いている間、背面が指で動く。
中身がスクロールする箱（`.inbox-profile-modal` / `.outbound-translation-modal` /
`.right-panel-tab-content`）にも `overscroll-behavior` が無く、送り切るとスクロールが背面へ連鎖する。

## §2 直し

### 2-1 カルテパネルの呼び出しに連絡先カルテを足す（1行）＋ 条件を描画と揃える

`frontend/src/pages/inbox/useInboxState.ts` の呼び出しを
`useBodyScrollLock(showKartePanel || (showProfileModal && leadDetail !== null));` にする。
2つは別々の state で排他になっていない（recon §5）＝同時に開きうるが、`||` なので
どちらかが開いている限り止まる。

**条件は描画側と必ず揃える**。描画は `frontend/src/pages/inbox/InboxPage.tsx:391` の
`{showProfileModal && leadDetail && (` なので、カルテが未取得・取得失敗（`leadDetail === null`）のときは
何も出ない。ロックを `showProfileModal` 単独にすると、**何も出ていないのに `document.body` だけ hidden**
になり、スマホには Escape が無いため逃げ道が消える（独立審査の指摘・2026-12-26）。
`leadDetail` の宣言はフック呼び出しより後ろにあるので、呼び出しを宣言の後ろへ移す
（どちらも無条件の呼び出しなのでフックの順序は壊れない）。

**なお連絡先カルテは、いまの製品コードからは開けない**（recon §9。開く入口はコミット `efbac8aa9` で
削除済み＝到達不能）。本便の 2-1 は「入口が戻ったときに正しく動く形」を置くもので、根拠は単体テストのみ。
受け入れ基準から実機確認を外してある。死んだ画面の扱いは §5 G7（PO 判断）。

### 2-2 スレッド側の3つを1行で足す

`frontend/src/pages/inbox/InboxMessageThread.tsx` の既存 state の直後に
`useBodyScrollLock(outboundConfirmOpen || lightboxUrl !== null);` を置く。
`outboundConfirmOpen`（同 `:222`）は送信下訳プレビューと送信ガード確認をまとめた**既存の値**なので、
新しい状態は作らない（正本を増やさない）。

`useInboxState` 側（2-1）と `InboxMessageThread` 側（2-2）は別々の呼び出しになるが、
フックが参照カウント方式なので、カルテとスレッドのダイアログが同時に開いても、
片方を閉じただけではロックは解けない。これは前便で単体テストが守っている性質（M15・Drawer 2本目）。

### 2-3 中身がスクロールする箱に overscroll-behavior: contain（3行）

- `frontend/src/pages/inbox/InboxPage.css:1582-1588` `.inbox-profile-modal`（`height: 85vh; overflow-y: auto`）
- 同 `:1625-1631` `.outbound-translation-modal`（`max-height: 85vh; overflow-y: auto`）
- 同 `:1366` `.right-panel-tab-content`（`flex: 1; overflow-y: auto`。カルテパネルと連絡先カルテの共通の箱）

本体ロックが一の矢、これが二の矢（中身を送り切ったときの連鎖を止める）。前便と同じ置き方＝
**スクロールコンテナ自身にだけ**書く（暗幕には効かないことを前便で確認済み）。

### 2-4 touch-action は4つとも書かない（重要・前便と同じ理由）

4つとも**暗幕がダイアログの親**（flex で中央寄せ。recon §3）。`touch-action` は祖先との積で決まるため、
暗幕に `none` を書くと中身を指でスクロールできなくなる。とくに `.inbox-profile-modal` と
`.outbound-translation-modal` は実際にスクロールする箱なので、書くと目に見えて壊れる。
前便で Modal 金型に同じ判断をしてコメントを残してあるので、本便でも書かず、理由を CSS のコメントに残す。

### 2-5 `frontend/src/components.css` は触らない

連絡先カルテの暗幕 `.modal-overlay`（`frontend/src/components.css:316`）は受信箱だけでなく
アプリ全体で使われている共通クラスなので、本便では手を入れない（2-3 はダイアログ本体側だけで足りる）。

## §3 やらないこと

- **金型（Modal）への寄せ替え**。4つとも `open`/`onClose`/`title` を持つ金型の形に寄せられるが
  （recon §7）、幅・高さ・余白・タブの配置を作り直す必要があり、見た目が変わる危険が本便の目的
  （背面を止める）に対して大きすぎる。§5 G5 に回す。
- **残る暗幕7か所**（予定表2・上部バー1・在庫1・配送2・読み込み表示1）。画面がばらばらで、
  同じ便に混ぜると壊れた場所の切り分けが難しくなる。§5 G6 に回す。
- 画像ライトボックスの暗幕自体への `overscroll-behavior`。中身は `<img>` だけでスクロールしない
  （recon §4）ため、置いても効く場面が無い。
- 実機での目視確認（ADB が使えないため PO にお願いする）。
- Playwright の実行（この端末にブラウザが入らない）。

## §4 検査

`frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx` は、本物の
`InboxMessageThread` を描いて2つのダイアログを実際にクリックで開く既存テスト（recon §6）。
ここに守り手を足すのが最も安く、壊れたときに必ず赤くなる。

- 送信下訳プレビューを開くと `document.body.style.overflow` が `hidden`、閉じると元へ戻る（1本）
- 送信ガード確認を開くと同じく `hidden`、取り消すと戻る（1本）
- `useInboxState` 側は `renderHook` で2本（既存の
  `frontend/src/pages/inbox/useInboxState.karteTabFromUrl.test.tsx` と同じ型）。
  - カルテパネルの開閉で `hidden` → 元へ戻る（本便が触った呼び出しそのものを通す）
  - 連絡先カルテの旗を立てても、`leadDetail` が無い間は**ロックしない**（2-1 の条件が描画と
    揃っていることの守り手）。連絡先カルテが実際に開く経路の守り手は、入口が戻るまで置けない（§5 G7）
- 画像ライトボックス: 画像つきメッセージの型を組めるなら1本足す。組むのに大掛かりな下ごしらえが
  要る場合は**足さずに**、何が足りなかったかを計測した事実として §5 に書き残す（推測で「無理」と書かない）
- 後始末は前便と同じ形に揃える＝**同じ `afterEach` の中で `cleanup()` → `__resetBodyScrollLockForTest()`**
  （hook 同士の前後は vitest の既定 `sequence.hooks: "parallel"` では保証されないため）
- テスト名は英語で書く（`local/no-japanese-literal` が警告1件でコミットを止める。前便で実測）
- 退行の確認: 受信箱配下の単体テストを流す（起点 SHA で21ファイル＝拡張子 test.tsx が14・test.ts が7。
  本便の新規1ファイルを足して22ファイル）

## 外部・過去事例の参照と我々への応用

- 社内の先例: `docs/handoff/modal-drawer-scroll-lock/design.md`（前便 PR #5970）。金型3つに同じ振る舞いを
  入れた便。応用として、フックは作り直さず正本をそのまま呼び、`touch-action` を暗幕に書かない判断と
  `overscroll-behavior` をスクロールコンテナにだけ書く置き方をそのまま引き継ぐ。
- 社内の先例: `docs/handoff/inbox-mobile-filter-ui/design.md`（前々便 PR #5969）。Sheet 金型に初めて
  この振る舞いを入れ、共通フックを新設した便。参照カウントはこのとき入れたもので、本便で
  「カルテ＋ダイアログの同時開き」を安全にしているのはこの仕組み。
- 外部の作法: `overscroll-behavior: contain` はスクロールの連鎖（scroll chaining）を止めるためのもので、
  スクロールコンテナ自身に書かないと効かない（W3C CSS Overscroll Behavior）。応用として 2-3 の置き場所を
  「実際に `overflow-y: auto` を持つ箱」に限定した。
- 外部の作法: `touch-action` は当たった要素から祖先へ遡った値の積で決まる（W3C Pointer Events）。
  応用として 2-4 の「書かない」判断の根拠にした。

## 維持の仕組み

守り手: `frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx` に足す2本と、
`useInboxState` 側に足す1本。どれも `npm run test:unit` と pre-commit で毎回流れる。

- 2-1・2-2 の呼び出しが消えると、対応する守り手が赤くなる。
- CSS（`overscroll-behavior`）には機械の守り手が無い。前便 §5 G1（暗幕をなぞる画面検査）と同じ宿題。
- 金型を通さない新しいダイアログが今後も増えうる点は、仕組みでは止められていない（§5 G5 で金型へ
  寄せるまでは、人が気づくしかない）。

## §5 継続（この便の後）

| # | 内容 |
|---|---|
| G5 | 受信箱の4つを Modal 金型へ寄せる（ADR-122 の続き。見た目の作り直しを伴うので独立した便にする）。寄せ切れば「金型が持つ振る舞い」に一本化でき、同じ穴が再発しない。ADR-122 が挙げた raw div モーダルは31件・標準部品の採用は0件だったので、受信箱の4つはその一部 |
| G6 | 残る暗幕7か所（`.schedule-popover-backdrop` / `.schedule-dialog__backdrop` / `.user-drawer-backdrop` / `.pmd-backdrop` / `.dist-drawer-backdrop` / `.dist-dialog-backdrop` / `.sa-overlay`）を金型へ寄せる。描画元のコンポーネントは未特定なので、recon から始める |
| G7 | **PO 判断**: 連絡先カルテ（`frontend/src/pages/inbox/InboxProfileModal.tsx`）は入口が `efbac8aa9` で削除され到達不能（recon §9）。①画面ごと消す（ADR-122 が数えた raw div モーダル31件を1件減らせる）②入口を戻す ③そのまま置く、のどれかを決める。消すなら state・描画・CSS・本便のテストもまとめて落とす |
| G1 | （前便から継続）暗幕 CSS に機械の守り手が無い。画面検査（Playwright）で「暗幕をなぞっても背面の scrollY が変わらない」を測る便 |
| G4 | （前便から継続）iOS Safari は `body { overflow: hidden }` だけでは背面が動く場合がある。iPhone での実機確認が取れたら `position: fixed` 方式を検討 |

## 受け入れ基準

PO の作業は2つまで・声でできること。

| 基準 | 検証方法 |
|---|---|
| 連絡先カルテは、カルテが届いていない間は背面を止めない（何も出ていないのに画面が固まらない） | `frontend/src/pages/inbox/useInboxState.bodyScrollLock.test.tsx` の2本目。※この画面自体は入口が削除済みで実機では開けないため、PO の実機確認の対象から外してある（recon §9） |
| 送信前の確認画面（下訳プレビュー／送信ガード）を開いている間も背面が動かない | PO が実機確認（声で合否） |
| カルテ（顧客の情報パネル）を開いている間も背面が動かない | PO が実機確認（声で合否）＋ `frontend/src/pages/inbox/useInboxState.bodyScrollLock.test.tsx` の1本目 |
| 画像をタップして大きく表示している間も背面が動かない | PO が実機確認（声で合否） |
| カルテと確認画面が重なって開いても、片方を閉じただけで背面が動き出さない | 単体テスト（参照カウント。前便の M15・Drawer 2本目が正本の守り手） |
| 下訳プレビュー・送信ガードを開くと `document.body` が hidden になり、閉じると元へ戻る | `frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx` に足す2本。`npm run test:unit` と pre-commit で毎回流れる |
| 連絡先カルテの開閉で同じことが起きる | `useInboxState` の `renderHook` テスト1本 |
| 既存の受信箱が壊れていない | 受信箱配下の単体テスト14ファイルと CI の必須チェック |

PO への頼み方: 上の実機確認3件をその場で見てもらい、合否を声で伝えてもらう。
