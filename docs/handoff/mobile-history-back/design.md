<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ（ゲートが実在確認する）。
     このPRに含まれないファイル・リポジトリ外のパスはバッククォートを付けない。
     守り手: はファイルパスか「人手で守る」のみ -->
# Phase 3 設計 — スマホの画面遷移を履歴ベースにする（便1）

**対象ADR**: ADR-1104（関連: ADR-137・ADR-140・ADR-1089）
**recon**: docs/handoff/mobile-history-back/recon.md
**日付**: 2027-01-02
**担当**: Planner（Opus メインセッション）

---

## この便は何か（専門用語なしの1行）

スマホで会話を開いたあと、**画面を払う／端末の戻るで「会話 → 一覧」に戻れる**ようにする。見た目は一切変えない。

---

## 外部・過去事例の参照と我々への応用

数値はすべて一次情報（公式ページ・公式リポジトリ）を直接開いて確認した。全文は `docs/handoff/mobile-history-back/evidence-success.md` と `docs/handoff/mobile-history-back/evidence-failure.md`。

### 成功側（なぜやる価値があるか）

| # | 事例 | 数値 | 我々への応用 |
|---|---|---|---|
| 1 | Chrome 利用実測（web.dev/articles/bfcache） | 「1 in 10 navigations on desktop and **1 in 5 on mobile** are either back or forward」 | モバイルのページ移動の**5回に1回が戻る/進む**。そこが行き止まりである現状は小さくない損失 |
| 2 | Baymard Institute「Back Button Expectations」 | EC サイトの **59%** が戻るの期待を1つ以上裏切る。内訳は**オーバーレイ/ライトボックス 37%**・**絞り込み/並べ替え 27%**。違反は「the direct cause of abandonment」と記録 | 37%/27% が指す箇所は我々の**詳細ドロワー・カルテパネル・絞り込みシート**そのもの。便1.5 の優先順位の根拠にする |
| 3 | Yahoo! JAPAN News（web.dev 事例） | `unload` 撤去＋`no-store`→`no-cache` だけで、**2週間のA/Bテスト**でモバイル広告収益 **+9.0%**・PV +2.26%・bfcache ヒット率 0.04%→54.07%・戻り表示 **3.3秒→0.3秒** | 「戻る導線を正しくする」改善は測れる成果になりうるという傍証。ただし bfcache は MPA の技術で**我々の SPA には適用できない**。同じ数値が出るとは主張しない |
| 4 | Ray-Ban（EssilorLuxottica・web.dev 事例） | 「Back/forward navigation accounted for up to **40% of traffic**」 | 業種によっては戻るが全トラフィックの4割。戻るは主要導線という裏づけ |

**正直な限界**: 「swipe-back ジェスチャーを入れたら指標が上がった」という企業の一次情報は**1件も見つからなかった**。数値が公開されているのは bfcache / prerender / PWA 化 / 遷移アニメーションであり、ジェスチャー単独の A/B 結果は非公開。したがって本便の KGI は**外部数値の再現ではなく、我々の実機での動作**で置く。

### 失敗側（何を避けるか）

| # | 事例 | 数値 | 我々への適用 |
|---|---|---|---|
| 5 | nuxt/nuxt#27282・withastro/astro#16058・taion/scroll-behavior#128 | `history.scrollRestoration="manual"` により iOS のスワイプ戻しプレビューが真っ白（**約2年8か月未解決**）／Astro は **not planned でクローズ**／旧ライブラリでは iOS Safari が **2〜6秒フリーズ** | react-router の `ScrollRestoration` はマウント時にこれを設定する（react-router PR#15397）。**当リポジトリは現在 `scrollRestoration` を一切使っていない（recon で grep 済み）。本便でもスクロール復元を足さない** |
| 6 | home-assistant/frontend#57325＋Chromium 公式 docs | `popstate` 内で履歴を足すと Chromium の History Manipulation Intervention が発動し**2回目の戻るでアプリ離脱**。介入は**ブラウザの戻る/ジェスチャーにのみ効き `history.back()` には効かない** | **POP の処理では履歴を一切触らない**（state を合わせるだけ）。履歴を積むのは利用者がタップした瞬間だけ。**画面内の「←」で試しても再現しない**ため、試験はブラウザの戻る経路で行う |
| 7 | ionic-team/ionic-framework#22299（**2020-10-12 から Open・コメント31件**）＋ w3c/pointerevents#358（**2021-03 から Open・👍55**） | WebKit 回答「The main way they know of disabling this gesture is at the webview level via `-[WKWebView setAllowsBackForwardNavigationGestures:]`」＝**JS からは無効化できない** | **自前のエッジスワイプ検出を作らない**。OS のジェスチャーに乗る。便2 のアニメーションは `PopStateEvent.hasUAVisualTransition`（Baseline 2026-03 以降）で二重再生を避ける |
| 8 | WICG/close-watcher README | オーバーレイを `pushState` で閉じる設計の構造的欠陥を5点列挙（URL が変わる／`popstate` で前後を区別できない／`history.state` が上書きされる／履歴遷移はキャンセル不能＝「保存せず閉じますか？」が作れない／共有部品がアプリのルーターを壊す） | **便1 の対象は「一覧↔詳細」というページ的な遷移に限る**。モーダル・シート等のオーバーレイは履歴に載せず、便1.5 で CloseWatcher 系の手段を検討する |
| 9 | Safari の履歴 API 回数制限（joliss/history-throttled・MDN） | 30秒に 100 回超で `SecurityError` | 受信箱は絞り込み等でも URL を書く。**本便で URL 書き込みの回数を増やさない**（開く1回＝履歴1つ。同じ `lead_id` なら書かない） |
| 10 | W3C WCAG 2.2 SC 2.5.1 Pointer Gestures（レベルA） | パスを描くジェスチャーのみでの操作は不適合 | **画面内の「←」を残す**。ジェスチャーを唯一の手段にしない |
| 11 | WebKit Bug 240183（**2022-05-06 から NEW・担当 "Nobody"**） | `overscroll-behavior-x: contain` が Safari 未対応 | 横スクロール領域（受信箱・在庫表）が端に達すると Safari は戻るを実行しうる。便1 では対策不能として**記録のみ**、便2 で再評価 |

---

## KGI（定量・PO承認必須）

### KGI-1: スマホで「払って一覧に戻れる」

| 確認項目 | 期待値 |
|---|---|
| Android 実機（SC-51G）で会話を開き、システムの戻るを1回 | 一覧が表示される（受信箱の外へ出ない）。**本番反映前は一覧に戻らないことを同じ手順で記録し、前後2枚を証拠にする** |

### KGI-2: PC・タブレットが変わっていない

| 確認項目 | 期待値 |
|---|---|
| PC 幅で受信箱を開き、先頭会話の自動選択が働く／会話を切り替えても履歴が増えない | 現状と同一。単体試験で固定 |

### KGI-3: 往復しても履歴が増えない

| 確認項目 | 期待値 |
|---|---|
| 一覧→会話→「←」→会話→「←」を3往復し、最後に戻る | 受信箱に入る前の画面に1回で戻る（3回押す必要がない） |

---

## KPI / 検証方法

| 基準（KPI） | 目標値 | 検証方法 |
|---|---|---|
| 履歴の増え方 | 会話を1回開いて履歴 +1、往復しても +1 のまま | 単体試験（`frontend/src/hooks/useHistoryLayer.test.tsx`）。実物の `<MemoryRouter>` の上で `open()` の後に別インスタンスの `navigate(-1)` を呼び、1回で元のエントリに戻ることで「積んだのは1つだけ」を確かめる |
| PC 挙動の不変 | 履歴 +0 | 同上（PC 幅の回帰試験） |
| 追加した部品の数 | 0（標準の履歴 API のみ。ジェスチャー用ライブラリを足さない） | `frontend/package.json` の差分が空であること |
| 見た目の不変 | 画面検査の差分 0 | 画面検査（Playwright: `frontend/tests-e2e/visual-language/`） |

---

## 受け入れ基準

| 基準 | 検証方法 |
|------|---------|
| A1: スマホ幅で会話を開き、ブラウザの戻るで一覧に戻る | 画面検査（Playwright: `frontend/tests-e2e/visual-language/` のスマホ幅 `vl-mobile-390`、`page.goBack()` を使う） |
| A2: Android のシステム戻るで一覧に戻る | 実機（SC-51G）で `adb shell input keyevent KEYCODE_BACK` を送り、画面を撮って確認。本番反映前後の2枚を残す |
| A3: 画面内の「←」で戻っても履歴が増えない（往復できる） | 単体試験（`frontend/src/hooks/useHistoryLayer.test.tsx`）。`open()` が積むのは1つだけであること（`navigate(-1)` 1回で元へ戻る）と、`close()` が目印つきのとき `navigate(-1)` を通ること（＝履歴を足さない）の2本で担保する |
| A4: URL 直打ち・通知から直接開いた会話では「←」が replace で閉じる（アプリから出ない） | 単体試験（`frontend/src/pages/inbox/useInboxState.historyBack.test.tsx`：history state の目印が無いときの分岐） |
| A5: 同じ会話を連続で開いても履歴が増えない | 単体試験（同上） |
| A6: 払って戻ったときに下書きが消えない | 単体試験（POP 経路で `draft` が変化しないこと） |
| A7: PC・タブレット幅の挙動が完全に同一（自動選択が壊れない） | 単体試験（PC 幅で履歴 +0／POP 以外で `selectedLeadId` を消さない回帰試験） |
| A8: 会話を開いている間の下部タブバー非表示（ADR-140）が、戻ると元に戻る | 画面検査（Playwright: `frontend/tests-e2e/visual-language/`、戻った後に下部タブバーが見えること） |
| A9: スクロール復元機能を新たに追加していない | `frontend/src/` 全体で `scrollRestoration` / `ScrollRestoration` の grep が 0 件であること（地雷5 の回避） |
| A10: 可視の「←」ボタンが残っている（WCAG 2.5.1） | 画面検査で `aria-label` が `inbox.backToList` のボタンが存在すること |

---

## 技術 How・KPI

- KPI: 追加ライブラリ 0 件。バンドル増加は hook 1 本ぶん（目安 2KB 未満）。
- 技術選択: **標準の History API（react-router v7 の `setSearchParams` / `useNavigationType`）のみ**を使う。
  - 理由1: iOS のホーム画面アプリでは OS のスワイプ戻るを JS から止められないため（ionic#22299 の WebKit 回答）、自前のジェスチャー検出は二重反応になる。
  - 理由2: ジェスチャー用ライブラリ（swiper 等）は端 20px を OS に譲る設計で、そもそも OS と競合しない作りになっている＝我々が欲しいのはジェスチャーではなく**履歴**。
- 正本の置き場: `frontend/src/hooks/useHistoryLayer.ts` に1か所だけ。便1.5・便2 で使い回す。

---

## 弊害・トレードオフ

- 履歴が1段深くなる → 「←」を `navigate(-1)` にして往復で増えないようにする（A3）。
- 再読込・通知から直接開いた会話で払うとアプリから出る → 仕様として受け入れる（A4）。戻る先が存在しないため。
- スクロール位置は復元しない → 地雷5 を踏まないため意図的に見送る。必要なら別便で iOS 実機検証つきで行う。
- 横スクロール領域と Safari の戻るの競合（WebKit Bug 240183）は対策不能 → 記録のみ。

---

## 計画票

| ステップ | 内容 | 担当 |
|---------|------|------|
| 1 | 現物調査（履歴を積んでいないことの確認） | recon ✅ |
| 2 | 外部事例の数値エビデンス取得（成功・失敗） | 調査 ✅ |
| 3 | `frontend/src/hooks/useHistoryLayer.ts` 新設＋受信箱の接続 | Generator |
| 4 | 単体試験6本＋画面検査 | Generator |
| 5 | Opus 審査（`docs/handoff/mobile-history-back/review-opus.md`） | Opus |
| 6 | 本番反映後に実機で A2 を前後比較 | Opus + PO |

---

## 継続

- 完了後の監視: `frontend/src/hooks/useHistoryLayer.ts` を正本として固定。各ページが直接 `setSearchParams` で履歴を積む実装を足さない。
- 次フェーズへの引き継ぎ:
  - **便1.5** = 在庫表の詳細ドロワー（`frontend/src/pages/inventory/InventoryPage.tsx`）とタブレット幅のカルテパネル。Baymard の 37%/27%（オーバーレイ・絞り込み）が指す箇所なので優先度が高い。ただしオーバーレイは履歴に載せず CloseWatcher 系を検討する（地雷8）。
  - **便2** = 横に滑るアニメーション。`PopStateEvent.hasUAVisualTransition` で OS 側の遷移と二重にならないようにすることが必須条件。

---

## 維持の仕組み

- 守り手: `frontend/src/hooks/useHistoryLayer.ts`（履歴の積み方・戻し方の正本を1か所に固定する）
- 守り手: `frontend/src/hooks/useHistoryLayer.test.tsx`・`frontend/src/pages/inbox/useInboxState.historyBack.test.tsx`（積む数・往復・PC幅の不変・POP 同期の範囲を機械で固定する）
- 守り手: `frontend/src/pages/inbox/inbox.types.ts`（URL のキー `LEAD_ID_PARAM` と履歴の目印 `INBOX_HISTORY_MARKER` の正本を1か所に固定する。直書きに戻すと同じ値が複数箇所に散るため）
- 守り手: `frontend/src/pages/inbox/inbox.types.test.ts`（**SSOT を機械で固定する**。`frontend/src` を走査して落とす。既存の `frontend/src/hooks/useFocusTrap.test.tsx` の C11 と同じ型）

  | # | 見るもの | 落とす書き方の例 |
  |---|---|---|
  | 1 | `LEAD_ID_PARAM` の定義が `inbox.types.ts` の1か所だけ | 別ファイルでの再定義 |
  | 2 | `INBOX_HISTORY_MARKER` も同様 | 同上 |
  | 3 | `lead_id` を引用符（`'` `"` バッククォート）で書いてよいのは `inbox.types.ts` だけ | `next.set("lead_id", x)` / `sp.get('lead_id')` / 別名の定数 / `` `lead_id` `` |
  | 4 | `lead_id=` と書いている箇所が無い | `` navigate(`/lead-chat?lead_id=${id}`) `` |
  | 5 | `setSearchParams` / `URLSearchParams` の引数に `lead_id` をキーとして直に書いていない | `setSearchParams({ lead_id: String(id) })` / `new URLSearchParams({ lead_id: x })` |
  | 6 | `inboxLayer` を書いてよいのは `inbox.types.ts` だけ（裸の識別子も含む） | `state: { inboxLayer: true }` / `location.state?.inboxLayer` |

  （`it` は6本。3と4と5は `lead_id` の別の見方、6は目印）

  - **この守り手の作り方**: 「呼び出しの形」ではなく「値そのもの」を見る。独立審査の2回目・4回目・5回目で、形に頼った検査も引用符だけの検査も現実的な書き方を素通りさせることが実地で確かめられたため。**上の表の各例を1つずつ実際に入れて、毎回落ちること**を確認し、確認後は控えから復元して `md5sum` で検証した。
  - **採用前の誤検出の確認**: 4・5・6 は広いパターンなので、採用前に `frontend/src` 全体（`.d.ts`・`.stories.tsx`・生成物 `api/generated/schema.d.ts` を含む）で誤検出 0 件であることを測ってから入れた。なお `lead_id:` だけで見る案は API 型・モック・生成物の **12 ファイル**を誤検出するため採らなかった。
  - **残る限界（機械では塞げないと判断したもの）**: 文字列の結合（`"lead" + "_id"`）。静的解析でしか追えないため対象外（実地で素通りすることを確認済み）。**これ以外の既知の抜け穴は 5 本目で塞いだ。**
  - **副作用として受け入れたこと**: `frontend/src` の `.ts`/`.tsx` では、引用符で囲んで `lead_id` と書けない（コメントの中でも同じ）。また**引用符が無くても `lead_id=` を含む言及はコメントでも落ちる**（4 本目）。引用符も `=` も無い言及（例: `frontend/src/hooks/useHistoryLayer.ts:98` の「URL に lead_id が載る経路」）は通る。
  - **将来の逃げ道**: 生成物 `frontend/src/api/generated/schema.d.ts` は `lead_id` を 131 件含むが、現在は引用符つきも `lead_id=` も 0 件なので緑。将来 openapi-typescript が引用符つきで出すようになったら 3 本目の許可リストにその1ファイルを足して逃がすこと（生成物を手で直してはいけない）。4 本目は許可枠が無い作りなので、その場合は許可リストを持つ形に変えること。

- 守り手: 人手で守る（理由: 「スクロール復元を足さない」「オーバーレイを履歴に載せない」という**足さない約束**は機械で検出しにくいため、ADR-1104 と本設計書に明記して審査で見る）

## 意図して「やらない」と決めたこと（独立審査で明文化を求められた点）

- **POP（戻る操作）では、会話を選び直したときの副作用を走らせない。** `onHistoryPop` は `selectedLeadId` を合わせ、閉じるときにカルテを畳むだけで、`selectLead` がやっている段階別タブの初期化（ADR-1089）・添付のクリア・エラー回数のリセットは行わない。下書きを消さない（受け入れ基準 A6）ことと同じ考え方で、**戻るは「選び直し」ではなく「前の画面に戻るだけ」**と決めた。到達経路は「戻る→進む」か「別の会話への POP」に限られ、スマホでは会話のエントリが連続して積まれない作りのため実害は小さい。独立審査の指摘 F2（2027-01-02）。
- **PC・タブレットでは POP 同期そのものを動かさない。** `enabled` が false のときは `open()` が replace のままなのに加え、URL→state の同期も行わない。これを囲わないと「PC は一切変えない」という宣言と食い違う（PC でも明示的に会話を選ぶと URL に `lead_id` が載り、左のナビで `/lead-chat` を押すと `lead_id` 無しのエントリが push されるため、その後の戻るで表示が変わってしまう）。独立審査の指摘 F1（2027-01-02）。試験で固定済み。
- **画面内の「←」でもカルテを畳む。** `close()` が `navigate(-1)` した後の POP 同期は `next === value`（どちらも null）で早期 return するため `onHistoryPop` が走らず、カルテの覆いが一覧の上に残っていた。OS の戻るでは畳まれるため、同じ「戻る」で結果が2通りになっていた。`backToList` で `closeKartePanel()` を呼んで揃えた。独立審査の指摘 F3（2027-01-02）。試験で固定済み。

---

## 便1.5 への宿題（独立審査で洗い出した）

便1.5 で履歴レイヤーを在庫表・カルテパネルに広げるときに必ず再検討する。

| # | 何が揃っていないか | いまの状態（現物で確認した根拠） |
|---|---|---|
| N3 | スマホ幅とPC幅を行き来した瞬間（画面の回転など）、POP 同期が「幅が戻った時点」まで遅れて走る経路がある | **到達はする。ただし無害であることを確認済み**：追った全経路で最終状態は URL と整合し、二重実行も起きない（`enabled` の依存変化1回につき `onPop` は1回）。設計に記載の無い挙動なのでここに記録する |
| N5 | 絞り込みの変更（`frontend/src/pages/inbox/useInboxState.ts:763` の `onPageFilterChange`）は会話の選択を解くがカルテを畳まない（便1 で揃えた「←」との非対称が残る） | **会話を開いている間は到達しない**：絞り込みはスマホにも存在する（`frontend/src/pages/inbox/InboxConversationListMobile.tsx:197`）が、会話を開くと `frontend/src/pages/inbox/InboxPage.tsx:174` が付ける `thread-open` により `frontend/src/pages/inbox/InboxPage.css:1052` で一覧ごと `display: none` になり押せない |
| N6 | 会話の除外・削除・一括操作は選択を解くが URL と履歴エントリを残す | **会話を開いている間は到達しない**。ただし理由は2通りで、独立審査4回目の指摘 R3 で当初の記述（「入口はスマホ以外の分岐の中だけ」）が**一括操作については誤り**と判明したので訂正する：<br>・単体の除外・削除＝`frontend/src/pages/inbox/InboxMessageThread.tsx` の非スマホ側の分岐にしかなく、スマホのヘッダー（`InboxThreadHeaderMobile`）には渡していない<br>・**一括の除外・削除＝スマホ側の部品にある**（`frontend/src/pages/inbox/InboxConversationListMobile.tsx:161`・`:165`）。到達しないのは N5 と同じく、会話を開くと一覧ごと隠れるため |

---

## 追記（2027-01-02）PO 決定と、機械で取れた証拠

| 項目 | 決定・結果 |
|---|---|
| 「開いている会話」が state と URL の2か所にある件 | PO 決定「今のまま維持する」。既存の決定（審査 D3・機械試験で固定）であり、URL 単一正本にすると未読バッジの挙動が変わるため。詳細は ADR-1104 の追記 |
| スクロール位置の復元 | PO 決定「まず便1を本番で触ってから決める」。本便では復元しない |
| 受け入れ基準 A1（ブラウザの戻るで一覧に戻る） | **CI の実ブラウザで合格**。`vl-mobile-390`（390×844）で `frontend/tests-e2e/visual-language/inbox-history-back.spec.ts:40` が ✓、同 `frontend/tests-e2e/visual-language/inbox-history-back.spec.ts:76`（2回目の戻るでアプリ外＝履歴を1つしか積んでいない証拠）も ✓。全体 559 passed / 104 skipped / 0 failed |
| 受け入れ基準 A7（PC・タブレット不変） | 同 spec の `frontend/tests-e2e/visual-language/inbox-history-back.spec.ts:94` が `vl-tablet-768` と `vl-desktop-1280` の両方で ✓。加えて単体の回帰175本が緑 |
| デザイントークン・金型 | 該当なし（CSS 変更 0 件・色/寸法の直書き 0 件・新しい UI 部品 0 件を機械で確認） |
| DB / サーバー側の SSOT | 変更 0 件（`backend/`・`migrations/`・api-contract・`.sql` いずれも差分なしを機械で確認） |
