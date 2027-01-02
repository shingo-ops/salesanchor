# 失敗事例・落とし穴（swipe-back / 履歴ベース遷移）

> 調査日: 2027-01-02 / 調査方法: 下記 URL をすべて実際に取得して本文を確認した（検索スニペットのみの記述はなし）。
> **数値は出典に書かれているものだけ**を記載した。出典に数値がない箇所は「数値なし」と明記している。
> GitHub の件数（コメント数・リアクション数・未解決期間）は、取得時点（2027-01-02）のページ表示に基づく。

---

## サマリ表

| # | 何が起きたか | どこで | 数値（件数・影響・期間など） | 出典 |
|---|---|---|---|---|
| 1 | iOS の PWA で Safari の戻るスワイプを止められず、自前の戻るアニメーションと**二重に**走る | Ionic Framework | 2020-10-12 起票・**現在も Open**（約6年3か月）／コメント31件／👍8 | [ionic#22299](https://github.com/ionic-team/ionic-framework/issues/22299) |
| 2 | 同上（「スワイプ戻しでアニメーションが2回走る」）。重複として閉鎖 | Ionic Framework | 2024-07-25 起票／コメント19件／👍6／Closed as duplicate | [ionic#29733](https://github.com/ionic-team/ionic-framework/issues/29733) |
| 3 | 「Web から OS のスワイプ戻しを無効化する手段がない」という**標準化要望が6年近く未解決** | W3C Pointer Events（元 CSSWG） | 2021-03-30 起票・**Open**（約5年9か月）／コメント20件／👍55／最終コメント 2024-03-12 | [w3c/pointerevents#358](https://github.com/w3c/pointerevents/issues/358) |
| 4 | `overscroll-behavior-x: contain` を付けても Safari は履歴ナビゲーション（戻る）を止めない＝仕様違反のまま | WebKit Bugzilla | 2022-05-06 報告・ステータス **NEW**（未解決、約4年8か月）／コメント6件／担当 "Nobody" | [WebKit Bug 240183](https://bugs.webkit.org/show_bug.cgi?id=240183) |
| 5 | `history.scrollRestoration = 'manual'` を入れると、iOS Safari がスワイプ戻し後に**2〜6秒フリーズ** | taion/scroll-behavior（React系で広く使われた） | 2018-02-03 起票／コメント11件／👍1／**「Safari freezes up for 2-6 seconds.」**／iOS 11.2.5 で確認 | [scroll-behavior#128](https://github.com/taion/scroll-behavior/issues/128) |
| 6 | 同じ `scrollRestoration = 'manual'` が原因で、iOS のスワイプ戻し中の**プレビューが真っ白**になる | Nuxt | 2024-05-20 起票・**Open**（約2年8か月）／コメント9件／👀2 | [nuxt#27282](https://github.com/nuxt/nuxt/issues/27282) |
| 7 | 同じ真っ白問題が View Transitions 実装でも再発し、**「ブラウザ別分岐なしには解決不能」として Closed as not planned** | Astro ClientRouter | 2026-03-24 起票／コメント8件／❤️1／not planned | [astro#16058](https://github.com/withastro/astro/issues/16058) |
| 8 | Safari のスワイプ戻しと自前 View Transition が二重になりチラつく → `hasUAVisualTransition` で自前側を**スキップする修正** | Astro | 2026-03-22〜23／Merged／コメント15件以上／コミット6件／関連 issue #16024・#10615 | [astro PR#16025](https://github.com/withastro/astro/pull/16025) |
| 9 | Android の端末「戻る」でモーダルが閉じずアプリ/ページから出てしまう（オーバーレイ全般） | Ionic Framework（集約 issue） | 2018-12-06 起票→2020-05-13 Closed（**約17か月**）／コメント31件／**👍55・🎉11・❤️12・👀9**／紐づく個別 issue **14件** | [ionic#16611](https://github.com/ionic-team/ionic-framework/issues/16611) |
| 10 | PWA では Ionic が Android 戻るを処理せず、戻るで**モーダルが開いたままページだけ戻る** | Ionic Framework | 2025-11-30 起票／コメント2件／Closed as duplicate of #28703／`experimentalCloseWatcher` 有効化＋Ionic 9.0.7 以降が必要 | [ionic#30821](https://github.com/ionic-team/ionic-framework/issues/30821) |
| 11 | 戻る時にスクロール位置が復元されない／復元が早すぎて飛ぶ | Next.js | 2017-11-17 起票→2023-08-02 ロック（**約5年8.5か月**）／コメント31件／**👍80+・👀12+** | [next.js#3303](https://github.com/vercel/next.js/issues/3303) |
| 12 | `getServerSideProps` のページに戻るとスクロール位置が先頭に戻る | Next.js | 2021-06-12 起票／コメント10件／👍6（本文）＋👍9（コメント）／**Closed as not planned** | [next.js#26031](https://github.com/vercel/next.js/issues/26031) |
| 13 | bfcache 復帰後に `scrollRestoration` が `auto` に戻ったままで、遷移前のページが**目に見えて飛ぶ** | react-router | 2026-08-13 起票→2026-08-19 Merged／コメント5件 | [react-router PR#15397](https://github.com/remix-run/react-router/pull/15397) |
| 14 | Android の戻るジェスチャーとサイドバーのスワイプ開閉が衝突し、メニューが**中途半端な状態で固まる** → **スワイプ開閉機能そのものを削除** | Home Assistant Frontend | 2022-11-28 起票→Closed／コメント14件／👍2／2023-06-01「swipe to open sidebar was removed」 | [home-assistant#14468](https://github.com/home-assistant/frontend/issues/14468) |
| 15 | `popstate` ハンドラ内で `pushState` したため Chromium の History Manipulation Intervention が発動し、**2回目の戻るで履歴が丸ごとスキップ**される | Home Assistant Frontend | 2026-12-30 起票・Open／**コメント0件**（未着手） | [home-assistant#57325](https://github.com/home-assistant/frontend/issues/57325) |
| 16 | iOS の全画面スワイプ戻しが横ドラッグ UI を中断し、**セッション/状態が失われる**。`touch-action: none` / `overscroll-behavior: none` / `preventDefault()` いずれでも止まらない | MetaMask Mobile（iOS アプリ内ブラウザ） | 2026-12-05 起票・Open（Backlog）／コメント1件 | [metamask-mobile#41366](https://github.com/MetaMask/metamask-mobile/issues/41366) |
| 17 | EC サイトの **59%** が「戻る」ボタンの期待を少なくとも1つ破っている | Baymard Institute | 59%／オーバーレイ 37%／絞り込み・並べ替え 27%（2020-07-20） | [Baymard](https://baymard.com/research-articles/back-button-expectations) |
| 18 | 商品ページから戻ったとき一覧の同じ位置に戻らないサイトが **13%** | Baymard Institute | 13%（2020-11-17） | [Baymard](https://baymard.com/blog/return-same-place) |
| 19 | 全画面オーバーレイをページと誤認し、戻るで**意図より深く戻されてしまう** | NN/g（モバイル実地テスト） | 参加者 **8名**（2022-09-18） | [NN/g](https://www.nngroup.com/articles/accidental-overlay-dismissal/) |
| 20 | スワイプは他の操作方法より**発見されにくい** | NN/g（モバイルユーザビリティ第2次調査） | テスト **8ラウンド・105名**・観察タスク **390件**／成功率 モバイルサイト64%・フルサイト58%・モバイルアプリ76%・デスクトップWeb 84%（2011-09-25） | [NN/g](https://www.nngroup.com/articles/mobile-usability-2nd-study/) |

---

## 事例ごとの 5W2H

### 事例1: iOS PWA で Safari のスワイプ戻しを無効化できず二重遷移になる（Ionic #22299）

- **When**: 2020-10-12 起票（原文表記 October 12, 2020）。取得時点（2027-01-02）で **Open のまま**。
- **Where**: `ionic-team/ionic-framework` Issue #22299。iOS の Safari / ホーム画面インストール済み PWA。
- **Who**: Ionic 利用者（報告者）と Ionic メンテナ（liamdebeasi）。liamdebeasi は WebKit チームに確認したと記載。
- **What**: `[swipeGesture]=true` のとき、Ionic のスワイプ戻しアニメーションに加えてブラウザ側の戻るも走り、**戻るが2回起きたように見える**。`[swipeGesture]=false` にしてもブラウザ側の戻るは止まらない。
- **Why**: スワイプ戻しは**ブラウザ（WebView）レイヤの機能**で、`-[WKWebView setAllowsBackForwardNavigationGestures:]` で制御されるため、JavaScript からは無効化できない。
- **How**: 回避策として記載されたのは (1) `history.pushState` ではなく `history.replaceState` を使って履歴を増やさない、(2) メモリ内ルーティング（ただしディープリンクが壊れる）、(3) ネイティブアプリなら Xcode で `webview.allowsBackForwardNavigationGestures = false`、(4) `createGesture()` で Ionic のジェスチャーを高優先度で上書き。
- **How much**: **コメント31件／👍8（W3C 要望へのコメントに対して）／2020-10-12 から未解決（約6年3か月）**。
- **出典**: https://github.com/ionic-team/ionic-framework/issues/22299
  > 「Swipe gesture cannot be disabled on native iOS or Android devices. When swiping back, if using `[swipeGesture]=true` the animation/back gesture will trigger in addition to browser navigation, resulting in what appears to be two simultaneous back navigation events.」

### 事例2: 「スワイプ戻しでアニメーションが2回走る」（Ionic #29733）

- **When**: 2024-07-25 起票。Closed as duplicate。
- **Where**: `ionic-team/ionic-framework` Issue #29733。iOS PWA。
- **Who**: Ionic 利用者。
- **What**: スワイプ戻しの際、WebKit 側の戻るアニメーションと Ionic 側のアニメーションが同時に走る。
- **Why**: プラットフォーム（Safari iOS）側の制約であり Ionic のバグではない、と議論で整理された。Web API から Safari のネイティブスワイプを無効化する手段がない。
- **How**: iOS かつ「戻る」方向のときだけ `IonRouterOutlet` に `animated={false}` を設定して自前アニメーションを止める。
- **How much**: **コメント19件／👍6**。数値的な影響ユーザー数は出典に記載なし。
- **出典**: https://github.com/ionic-team/ionic-framework/issues/29733
  > 「Swipe back runs the animation twice.」
  > 「When you navigate forward the page will animate, but when you manually go back in PWA mode, then WebKit's back animation will play, but Ionic's won't.」

### 事例3: 「Web から OS のスワイプ戻しを切る手段がない」標準化要望が未解決（w3c/pointerevents #358）

- **When**: 2021-03-30 起票（CSSWG drafts #6161 として起票 → 2021-04-04 に Pointer Events リポジトリへ移管）。取得時点で **Open**、最終コメント 2024-03-12。
- **Where**: `w3c/pointerevents` Issue #358。W3C の公開メーリングリストにも同日付でアーカイブあり。
- **Who**: 起票者は Liam DeBeasi（Ionic）。Ionic / PWA 開発者など複数の利害関係者が賛同。
- **What**: ホーム画面にインストールした Web アプリでも、OS の前後スワイプを開発者が無効化できるようにしたい、という機能要望。
- **Why**: 「WKWebView を直接使う場合は無効化できるが、ホーム画面インストール済み Web アプリでは同じことができない」ため。SPA の独自遷移アニメーションとネイティブの戻るスワイプが衝突する。
- **How**: 提案は `touch-action` に新しい値を追加し、**インストール済み Web アプリのときだけ**オプトアウトできるようにする（通常のブラウザではスパムサイトの悪用を防ぐため従来どおり）。
- **How much**: **コメント20件／👍55／2021-03-30 から Open（約5年9か月）／最終コメントから約2年10か月停止**。Apple が以前の議論（#295）でこの種の機能に難色を示した旨が言及されている。
- **出典**: https://github.com/w3c/pointerevents/issues/358 ／ https://lists.w3.org/Archives/Public/public-css-archive/2021Mar/0867.html
  > 「When using webviews like WKWebView directly, developers can disable this swipe gesture functionality, but it is not currently possible to do the same with web apps installed to the home screen.」
  > 「My initial thought is to add a new option to `touch-action`. When a web app is installed to the home screen, using this feature would disable the built-in swipe gestures that are found on iOS/Android.」

### 事例4: `overscroll-behavior-x: contain` が Safari の戻るを止めない（WebKit Bug 240183）

- **When**: 2022-05-06 報告。取得時点でステータス **NEW**（未解決）。
- **Where**: WebKit Bugzilla Bug 240183。Safari（iOS / macOS トラックパッド）。
- **Who**: 報告者一般ユーザー／開発者、コメント者に Bruno Stasse。担当は "Nobody"（未アサイン）。
- **What**: 横スクロールのカルーセル（`overscroll-behavior-x: contain` 指定済み）で左端の画像にいるとき右にスワイプすると、Safari が**戻るナビゲーションを実行してしまう**。
- **Why**: 仕様上 `contain` は「スクロール連鎖やナビゲーションなどの非ローカルな既定動作を行ってはならない」と定めているが、Safari がこれを尊重していない。Firefox / Chrome との相互運用性の問題になっている。
- **How**: 出典内に WebKit 側からの修正や公式回避策の提示はない。担当者未アサインのまま。
- **How much**: **コメント6件／2022-05-06 から NEW のまま（約4年8か月）**。影響ユーザー数の数値は出典に記載なし。
- **出典**: https://bugs.webkit.org/show_bug.cgi?id=240183
  > 「When you're on the left-most image and swipe to the right, Safari will perform a back navigation」
  > 「'contain': This value indicates that the element must not perform non-local boundary default actions such as scroll chaining or *navigation*.」
  > 「Safari not respecting this also causes interoperability issues with Firefox and Chrome.」（Bruno Stasse, Comment 1）

### 事例5: `history.scrollRestoration = 'manual'` が iOS Safari を 2〜6秒フリーズさせる（taion/scroll-behavior #128）

- **When**: 2018-02-03 起票。Closed。
- **Where**: `taion/scroll-behavior`（react-router 系で広く使われたスクロール復元ライブラリ）Issue #128。iPhone / iPad、iOS 11.2.5。
- **Who**: React ベースのサイトを運用していた開発者。
- **What**: iOS Safari でスワイプして戻ると **Safari が 2〜6秒フリーズ**し、画面更新もスクロールもできなくなる。
- **Why**: ライブラリが `window.history.scrollRestoration = 'manual'` を設定していたことが原因。その1行をコメントアウトするとフリーズが消える。
- **How**: iOS Safari だけを UA 判定で除外し、他ブラウザでは `manual` を維持する、というブラウザ分岐での回避。
- **How much**: **「Safari freezes up for 2-6 seconds.」／コメント11件／👍1／影響は iOS Safari のみ（iOS の Chrome や他ブラウザでは発生せず）**。修正に要した期間は出典に記載なし。
- **出典**: https://github.com/taion/scroll-behavior/issues/128
  > 「Safari freezes up for 2-6 seconds.」
  > 「tested on iPhone, iPad with current iOS 11.2.5」
  > 「If you comment out the line that sets window.history.scrollRestoration to 'manual', the iOS Safari freeze bug is gone.」

### 事例6: `scrollRestoration = 'manual'` で iOS のスワイプ戻しプレビューが真っ白になる（nuxt #27282）

- **When**: 2024-05-20 起票。取得時点で **Open**（約2年8か月）。
- **Where**: `nuxt/nuxt` Issue #27282。iOS Safari および Capacitor 利用時の WKWebView。
- **Who**: Nuxt 利用者。原因特定は コメント者 Sti3bas（2025-07-14）。
- **What**: ページをスクロールした後に iOS のネイティブスワイプ戻しをすると、**スワイプ中に出る前ページのプレビューが真っ白**になる。
- **Why**: 「Safari は `window.history.scrollRestoration` が `manual` のときスワイプ戻しのスナップショットを表示しない」。Nuxt の router プラグイン（該当行 79 行目と記載）がこれを設定している。
- **How**: Safari のときだけ、ルート遷移のたびに `window.history.scrollRestoration` を `"auto"` に戻すプラグインを入れる（提案者自身が副作用は不明としている）。
- **How much**: **コメント9件／👀2／2024-05-20 から Open（約2年8か月）／原因特定まで約1年2か月（2024-05-20 → 2025-07-14）**。
- **出典**: https://github.com/nuxt/nuxt/issues/27282
  > 「Safari doesn't show swipe-back snapshots when `window.history.scrollRestoration` is set to `manual`」

### 事例7: 同じ真っ白問題が View Transitions でも再発し「解決不能」として not planned（astro #16058）

- **When**: 2026-03-24 起票（PR #16025 の修正直後）。**Closed as not planned**。
- **Where**: `withastro/astro` Issue #16058。Astro ClientRouter、iOS Safari。
- **Who**: Astro 利用者とメンテナ。
- **What**: 「iOS Safari ではページがスクロールされているとき、スワイプジェスチャー中のプレビューが空白ページになる」。
- **Why**: ClientRouter 内の `history.scrollRestoration = 'manual'`。この設定はスワイプ以外の履歴移動でのビューポートの飛びを防ぐ一方、**Safari がスワイプ用スナップショットの正しいスクロール位置を記録できなくする**。
- **How**: メンテナは「ブラウザ別分岐なしには実行可能な解がない」と判断して not planned でクローズ。
- **How much**: **コメント8件／❤️1／起票から約2日でクローズ**。
- **出典**: https://github.com/withastro/astro/issues/16058
  > 「iOS Safari shows a blank page preview during swipe gesture navigation when the page has been scrolled.」
  > 「macOS and iOS use fundamentally separate implementations for scroll restoration, which likely causes the same scrollRestoration value to produce different behavior on each platform.」

### 事例8: Safari のスワイプ戻しと自前 View Transition の二重アニメーション（astro PR #16025 / MDN）

- **When**: 2026-03-22〜23（PR 作成・Merged）。関連 issue #16024「ClientRouter: flicker on Safari swipe back/forward gesture」。
- **Where**: `withastro/astro` PR #16025。Safari の前後スワイプジェスチャー。
- **Who**: 起票・実装 koji-1009、マージ martrapp。
- **What**: Safari のスワイプ前後移動のとき、ブラウザのネイティブ遷移アニメーションと Astro の `document.startViewTransition()` が衝突し、**二重アニメーション＝チラつき**が発生。
- **Why**: ブラウザが既に視覚的遷移を提供しているのに、著者側の遷移も重ねて実行していたため。MDN は「ユーザーエージェントと著者の遷移が衝突して訪問者を混乱させうる」と明記。
- **How**: `PopStateEvent.hasUAVisualTransition` が `true` のときは `document.startViewTransition()` を**スキップ**する。
- **How much**: **コメント15件以上／コミット6件／ハイブリッドビルドで +11.16% の効率改善が注記／関連 issue #16024・#10615／フォローアップ issue #16058 が発生**。`hasUAVisualTransition` 自体の可用性は **Baseline 2026 Newly available（2026年3月以降）** と MDN に記載＝それ以前のブラウザでは回避不能。
- **出典**: https://github.com/withastro/astro/pull/16025 ／ https://developer.mozilla.org/en-US/docs/Web/API/PopStateEvent/hasUAVisualTransition
  > 「Skip `document.startViewTransition()` when `PopStateEvent.hasUAVisualTransition` is `true`」（PR 本文）
  > 「User agents may provide a built-in visual transition when executing site navigations. If the site author also adds a visual transition, user agent and author transitions may conflict and confuse a visitor.」（MDN）
  > 「Baseline 2026 - Newly available - Since March 2026, this feature works across the latest devices and browser versions.」（MDN）

### 事例9: Android の端末「戻る」でオーバーレイが閉じずアプリから出る（Ionic #16611）

- **When**: 2018-12-06 起票 → 2020-05-13 Closed（**約17か月**）。
- **Where**: `ionic-team/ionic-framework` Issue #16611（集約 issue）。Android のハードウェア/ジェスチャー戻る、ブラウザ・Cordova・Capacitor すべて。
- **Who**: Ionic メンテナが多数の個別報告を集約。
- **What**: 「alert / popover / modal / actionsheet などのオーバーレイは、どの戻るボタンを押しても閉じるべき」という要件が満たされておらず、戻るでオーバーレイが閉じずに**ページ遷移やアプリ終了**が起きる。v2 の頃から続く問題として記載。
- **Why**: オーバーレイがナビゲーション/履歴スタックに積まれておらず、オーバーレイが開いている間に戻るイベントが横取りされないため（集約 issue 本文の記述）。
- **How**: 出典は「Android のハードウェア戻るで動作すべき機能の一覧」として必要仕様を列挙する形。
- **How much**: **コメント31件／👍55・🎉11・❤️12・👀9／紐づく個別 issue 14件／起票からクローズまで約17か月**。
- **出典**: https://github.com/ionic-team/ionic-framework/issues/16611
  > 「This is a list of functionality that must work with the Android hardware back button」

### 事例10: PWA では Android 戻るでモーダルが開いたままページだけ戻る（Ionic #30821）

- **When**: 2025-11-30 起票。Closed as duplicate of #28703。
- **Where**: `ionic-team/ionic-framework` Issue #30821。Android の PWA / ブラウザ。
- **Who**: 報告者と Ionic メンテナ。
- **What**: Android PWA でネイティブの戻るがカードモーダルを閉じない。戻るは**通常の history back を実行し、モーダルは開いたまま**。
- **Why**: メンテナ回答 ——「ブラウザまたはインストール済み PWA では、Ionic は `experimentalCloseWatcher` が Ionic config で有効なときだけ Android の戻るボタンを処理する」。
- **How**: `experimentalCloseWatcher` を有効化し、**Ionic 9.0.7 以降**に上げる。
- **How much**: **コメント2件／Closed as duplicate（#28703）／必要バージョン 9.0.7 以降**。👍数は出典に記載なし。
- **出典**: https://github.com/ionic-team/ionic-framework/issues/30821
  > 「in a browser or an installed PWA, Ionic only handles the Android back button when `experimentalCloseWatcher` is enabled in the Ionic config」

### 事例11: 戻るでスクロール復元が早すぎて飛ぶ（next.js #3303）

- **When**: 2017-11-17 起票 → 2023-08-02 ロック。**約5年8.5か月**。
- **Where**: `vercel/next.js` Issue #3303。Pages Router。
- **Who**: Next.js 利用者多数と Next.js コントリビュータ。
- **What**: `<Link />` で遷移した後、`getInitialProps` に時間がかかるページでブラウザ戻るを押すと、**前ページのレンダリング完了前にスクロール位置が復元される**。
- **Why**: Pages Router の構造上の制約（2023-07 のコントリビュータ記述）。App Router ではクライアントサイドキャッシュと React Transitions により解決したが、Pages Router には残る。
- **How**: App Router への移行が公式の解。
- **How much**: **コメント31件（ほか45件以上が折りたたみ表示）／👍80件以上・👀12件以上／未解決期間 約5年8.5か月**。
- **出典**: https://github.com/vercel/next.js/issues/3303
  > 「the scroll position of the previous will be restored before the previous pages gets rendered」

### 事例12: 戻るでスクロール位置が先頭に戻る（next.js #26031）

- **When**: 2021-06-12 起票。**Closed as not planned**。
- **Where**: `vercel/next.js` Issue #26031。`getServerSideProps` を使うページ。
- **Who**: Next.js 利用者、メンテナ smaeda-ks。
- **What**: 一覧を50件目までスクロール → 詳細へ → 戻る、で**一覧の先頭に戻ってしまう**。`getInitialProps` では再現しない。
- **Why**: 出典に明確な根因記述なし（`getServerSideProps` 経由のときのみ発生、という挙動の記述のみ）。
- **How**: メンテナが実験的オプション `scrollRestoration` を試すよう提案（2022-11）。
- **How much**: **コメント10件／本文に👍6・2021-07-07 のコメントに👍9／Closed as not planned／関連 issue #9989・#12530・#37893 が言及**。
- **出典**: https://github.com/vercel/next.js/issues/26031
  > 「Scroll down to the 50th post and click on it. 50th post opens up. Press the back button. Expectation is to return to the previous position (50th post). However due to the bug the scroll position returns to the top.」

### 事例13: bfcache 復帰後に手動スクロール復元が効かなくなる（react-router PR #15397）

- **When**: 2026-08-13 起票 → 2026-08-19 Merged。
- **Where**: `remix-run/react-router` PR #15397。`<ScrollRestoration>` コンポーネント。
- **Who**: 投稿者 Dante-Cho、react-router メンテナ。
- **What**: bfcache から復帰した後、`history.scrollRestoration` が `"auto"` のまま残り、**遷移先がレンダリングされる前にブラウザがスクロールを復元して、遷移元のページが目に見えて飛ぶ**。
- **Why**: マウント時の effect で `"manual"` に設定し、`pagehide` で `"auto"` に戻す実装だが、bfcache 復帰ではマウント effect が再実行されないため `"auto"` のままになる。
- **How**: `pageshow` リスナを追加し、`event.persisted` が true のとき `"manual"` に戻す。
- **How much**: **コメント5件（bot を除く）／起票からマージまで 6日**。
- **出典**: https://github.com/remix-run/react-router/pull/15397
  > 「window.history.scrollRestoration = "manual";」（マウント時 effect）／「window.history.scrollRestoration = "auto";」（pagehide ハンドラ）

### 事例14: Android の戻るジェスチャーとサイドバー・スワイプが衝突し、機能を削除（home-assistant #14468）

- **When**: 2022-11-28 起票 → Closed。2023-06-01 に「swipe to open sidebar was removed」。
- **Where**: `home-assistant/frontend` Issue #14468。Android のジェスチャーナビゲーション。
- **Who**: Home Assistant 利用者とチームメンバー。
- **What**: Android の戻るジェスチャーがサイドバーのスワイプ開閉と干渉。戻るジェスチャーをキャンセルしようとすると、**メニューが中途半端な状態で固まり、スクロールすらできなくなる**。
- **Why**: 画面端のスワイプ領域がシステムの戻るジェスチャー領域と重なるため（issue の記述）。
- **How**: **スワイプでサイドバーを開く機能そのものを削除**した。Android コンパニオンアプリ側で設定可能なスワイプジェスチャーを実装する案と、コミュニティ製 `hass-sidebar-swipe` が回避策として言及。
- **How much**: **コメント14件／👍2／起票から機能削除まで 約6か月（2022-11-28 → 2023-06-01）**。
- **出典**: https://github.com/home-assistant/frontend/issues/14468
  > 「This not only conflicts with the menu opening, but also makes the menu open/close state sit in a limbo where you can't even scroll.」

### 事例15: `popstate` 内の `pushState` で Chromium の履歴スキップが発動（home-assistant #57325 ＋ Chromium 公式ドキュメント）

- **When**: 2026-12-30 起票。Open。
- **Where**: `home-assistant/frontend` Issue #57325。Chrome / Chromium。`make-dialog-manager`。
- **Who**: Home Assistant 利用者。取得時点で**コメント0件＝メンテナ未応答**。
- **What**: ダイアログが2枚重なっているとき、2回目の戻るで**下のダイアログを飛ばして Home Assistant から完全に離脱**する。
- **Why**: 同一ドキュメントの戻る（popstate）の**ハンドラ内で `history.pushState()` を呼んでいる**ため。Chromium の History Manipulation Intervention が発動し、新しいユーザージェスチャーが来るまで同一ドキュメントの履歴エントリがすべてスキップ対象としてマークされ、2回目の戻るでは `popstate` すら発火せずに履歴が丸ごとスキップされる。
- **How**: ダイアログを**開くとき**（ユーザー操作の有効期限内）に各ダイアログごとに別々の履歴エントリを積む。1つのエントリを共有して巻き戻し時に `pushState` するのをやめる。
- **How much**: **コメント0件／👍数の表示なし／2026-12-30 から Open**。Chromium 公式ドキュメントには発生割合などの数値は**記載なし**。
- **出典**: https://github.com/home-assistant/frontend/issues/57325 ／ https://chromium.googlesource.com/chromium/src/+/main/docs/history_manipulation_intervention.md
  > 「Some pages make it difficult or impossible for the user to use the browser back button to go back to the page they came from. Pages accomplish this using redirects or by manipulating the browser history, resulting in an abusive or annoying user experience.」（Chromium 公式）
  > 「added history entries or redirected the user without ever getting a user activation」（発動条件）
  > 「only impacts the browser back/forward buttons and not the `history.back()/forward()` APIs」（影響範囲）

### 事例16: iOS の全画面スワイプ戻しが横ドラッグ UI を中断し、状態が失われる（metamask-mobile #41366）

- **When**: 2026-12-05 起票。Open（Backlog）。
- **Where**: `MetaMask/metamask-mobile` Issue #41366。iOS のアプリ内ブラウザ。
- **Who**: 報告者と atomico73（2026-12-10 のフォローアップ）。
- **What**: **画面のどこから始めても**右方向のスワイプが「戻る」を起こしうる。結果としてページから離脱し、「ユーザーの現在のセッション/状態が失われる」。
- **Why**: Web ページ側からは止められない。`touch-action: none` と `overscroll-behavior: none` を設定し、非パッシブリスナで `touchstart` / `touchmove` に `preventDefault()` を呼んでも、ジェスチャーは止まらない。
- **How**: 出典に有効な回避策の記載なし（Backlog 入り）。
- **How much**: **コメント1件／リアクションの記載なし／2026-12-05 から Open**。影響ユーザー数の数値は出典に記載なし。
- **出典**: https://github.com/MetaMask/metamask-mobile/issues/41366
  > 「touch-action: none and overscroll-behavior: none are set; preventDefault() is called on touchstart/touchmove (non-passive listeners)」
  > 「the user's current session/state is lost.」

### 事例17: EC サイトの 59% が「戻る」の期待を破っている（Baymard）

- **When**: 2020-07-20 公開。
- **Where**: Baymard Institute リサーチ記事。EC サイトのモバイル/デスクトップ・ベンチマーク。
- **Who**: 著者 Christian Holst（Research Director & Co-Founder）。
- **What**: 「戻る」ボタンの期待を破る 4 つのデザインパターン = (1) オーバーレイ・ライトボックス、(2) 絞り込み・並べ替え、(3) アコーディオン型チェックアウト、(4) 商品ページから商品一覧への復帰。
- **Why**: 知覚上は「新しいビュー」なのに履歴エントリが積まれていないため、戻るがユーザーの想定より深く戻る。
- **How**: 「知覚される新しいビューすべてについて HTML5 の `history.pushState()` を使い、ブラウザの挙動をユーザーの期待に合わせる」。
- **How much**: **EC サイトの 59% が少なくとも1つの中核的な「戻る」期待に違反／オーバーレイ・ライトボックスを正しく扱えていないサイト 37%／絞り込み・並べ替え 27%**。ユーザーテスト参加人数は出典に記載なし。
- **出典**: https://baymard.com/research-articles/back-button-expectations
  > 「I don't know how to get out of this…'Back' button? So that took me all the way back」（被験者発話）
  > 「Arhh no. Do I have to start over? Now I'm getting angry…Now I'm leaving. This isn't a serious store.」（被験者発話・離脱に直結）

### 事例18: 商品ページから戻ると一覧の位置が失われるサイトが 13%（Baymard）

- **When**: 2020-11-17 公開。
- **Where**: Baymard Institute。デスクトップ・モバイル両ベンチマーク対象サイト。
- **Who**: Baymard のユーザーテスト被験者。
- **What**: 商品ページから戻ったとき、一覧の元の位置ではなく**先頭に戻される**。
- **Why**: 出典はスクロール位置を保持していないことを問題として記述（技術的根因の記載なし）。
- **How**: 一覧の元の位置に戻す。
- **How much**: **13%（ベンチマーク対象サイトのうち、商品一覧の先頭に戻してしまう割合）**。対象サイトの総数は出典に明記なし。
- **出典**: https://baymard.com/blog/return-same-place
  > 「When I backtracked I got kicked way back up in the scroll…now I'm just scrolling fast to get back down to where I was.」

### 事例19: 全画面オーバーレイで戻るを押し、意図より深く戻される（NN/g）

- **When**: 2022-09-18 公開。
- **Where**: NN/g 記事「Accidental Dismissal of Overlays」。モバイルのユーザビリティテスト。
- **Who**: 著者 Raluca Budiu / Sana Behnam / Kate Moran。参加者 8 名。
- **What**: 全画面オーバーレイをページと誤認したユーザーがブラウザの戻るボタン（または横スワイプ）を使い、**オーバーレイからも、戻りたかったページからも出てしまった**。
- **Why**: オーバーレイは技術的には別ページではなく、戻るは「前のビュー」ではなく「前のページ」に戻すため、想定より遠くまで戻される。
- **How**: 「ブラウザまたは端末の戻るボタン/ジェスチャーを undo として機能させ、現在のビューから前のビューへ戻れるようにすべき」。
- **How much**: **参加者 8 名**。パーセンテージは出典に記載なし。
- **出典**: https://www.nngroup.com/articles/accidental-overlay-dismissal/
  > 「Another common scenario where users may use the wrong method is when overlays look like full pages. In that case, users may use the browser or phone's Back button, or the horizontal swipe gesture to go back to the previous view.」
  > 「Thus, you should allow users to use the browser or the phone's Back button or gesture to act as undo and move back from the current view to the previous one.」

### 事例20: スワイプは発見されにくい（NN/g モバイルユーザビリティ第2次調査）

- **When**: 2011-09-25 公開（Jakob Nielsen）。
- **Where**: NN/g「Mobile Usability Update」。米国5回・豪州/香港/英国各1回の計 8 ラウンド。
- **Who**: 参加者 105 名（男性53・女性52）、日記調査参加 27 名。
- **What**: スワイプはモバイルのコンテンツ操作手段の中で**発見されにくい**ため、可視の手がかりを出さないと「そもそも使われない」。
- **Why**: ジェスチャーは不可視でアフォーダンスがないため。
- **How**: スワイプ可能なことを示す可視のキューを添える。同一画面で同じスワイプ操作を別機能に割り当てない。
- **How much**: **8ラウンド／105名／観察タスク 390件（アプリ固有194・サイト固有154・Web横断42）／日記調査 27名・172人日／タスク成功率: 前回調査 59% → 今回 62%、モバイルサイト 64%、フルサイト 58%、モバイルアプリ 76%、デスクトップ Web 84%**。
- **出典**: https://www.nngroup.com/articles/mobile-usability-2nd-study/
  > 「Swiping is still less discoverable than most other ways of manipulating mobile content, so we recommend including a visible cue when people can swipe, or they might never do so.」

---

## 失敗要因の分類（出典に明記されたものだけ）

### A. OS/ブラウザのスワイプ戻しは Web から無効化できない

- **要因**: スワイプ戻しは WebView レイヤの機能で、JavaScript / CSS から制御する API が存在しない。
- **具体的にどう壊れるか**:
  - 自前の戻るアニメーションと二重に走る（ionic#22299、ionic#29733、astro#16024/#16025）。
  - 横ドラッグ UI が勝手に中断され、セッション・状態が失われる（metamask-mobile#41366）。
  - `touch-action: none` / `overscroll-behavior: none` / `preventDefault()` のいずれも効かない（metamask-mobile#41366）。
  - `overscroll-behavior-x: contain` を付けても Safari は戻るを実行する（WebKit 240183）。
- **回避策（出典が示すもの）**: (1) `PopStateEvent.hasUAVisualTransition` が true のとき自前の View Transition をスキップ（astro PR#16025 / MDN）。(2) iOS かつ戻り方向のときだけ自前アニメーションを無効化（`animated={false}`、ionic#29733）。(3) `pushState` を使わず `replaceState` で履歴を増やさない、もしくはメモリ内ルーティング（ただしディープリンクが壊れる）（ionic#22299）。(4) ネイティブアプリなら `allowsBackForwardNavigationGestures = false`（ionic#22299）。
- **出典**: https://github.com/ionic-team/ionic-framework/issues/22299 ／ https://github.com/ionic-team/ionic-framework/issues/29733 ／ https://github.com/w3c/pointerevents/issues/358 ／ https://bugs.webkit.org/show_bug.cgi?id=240183 ／ https://github.com/MetaMask/metamask-mobile/issues/41366 ／ https://github.com/withastro/astro/pull/16025 ／ https://developer.mozilla.org/en-US/docs/Web/API/PopStateEvent/hasUAVisualTransition

### B. 画面端のスワイプ領域とシステムジェスチャー領域の重なり

- **要因**: 画面端の一定幅は OS の戻るジェスチャーに予約されており、そこに自前のスワイプ UI を置くと OS に取られる。
- **具体的にどう壊れるか**: サイドバーのスワイプ開閉が Android の戻るジェスチャーと干渉し、メニューが開閉途中の「limbo」で固まりスクロールもできなくなる（home-assistant#14468）。
- **回避策（出典が示すもの）**:
  - Swiper は `edgeSwipeDetection` と `edgeSwipeThreshold`（**デフォルト 20px**）を用意し、「アプリ内のスワイプバックのために画面左端からの領域でタッチイベントを解放する」。`'prevent'` にするとシステムのスワイプバックを逆に抑止する。
  - Android ネイティブは `View.setSystemGestureExclusionRects()`（API 29〜）で除外領域を指定できる。ただし **「システムは考慮する除外領域の縦方向の範囲に 200dp の上限を置く」**。この上限は「ナビゲーションバーが sticky に隠れている間」「input method」「home activity」には適用されない。**このAPIはネイティブのみで、Web ページからは呼べない。**
  - Home Assistant は最終的に**スワイプ開閉機能自体を削除**した。
- **出典**: https://github.com/home-assistant/frontend/issues/14468 ／ https://swiperjs.com/swiper-api ／ https://learn.microsoft.com/en-us/dotnet/api/android.views.view.systemgestureexclusionrects?view=net-android-35.0 ／ https://developer.android.com/develop/ui/views/touch-and-input/gestures/gesturenav
  > 「Note: the system will put a limit of `200dp` on the vertical extent of the exclusions it takes into account.」（Android 公式 javadoc）
  > 「The new system gesture for back is an inward swipe from either the left or the right edge of the screen. This might interfere with app navigation elements in those areas.」（developer.android.com）

### C. `history.scrollRestoration = 'manual'` の副作用

- **要因**: 自前でスクロール復元するために `manual` にすると、ブラウザ側のスワイプ戻し用スナップショット機構を壊す。
- **具体的にどう壊れるか**:
  - iOS Safari がスワイプ戻し後に **2〜6秒フリーズ**（scroll-behavior#128）。
  - iOS のスワイプ戻し中のプレビューが**真っ白**（nuxt#27282、astro#16058）。
  - bfcache 復帰後に `auto` のまま残り、遷移元ページが目に見えて飛ぶ（react-router PR#15397）。
- **回避策（出典が示すもの）**: (1) iOS Safari だけ UA 判定で除外（scroll-behavior#128）。(2) Safari ではルート遷移ごとに `"auto"` へ戻す（nuxt#27282、副作用は未検証と明記）。(3) `pageshow` で `event.persisted` のとき `"manual"` に再設定（react-router PR#15397）。(4) Astro は「ブラウザ別分岐なしには解決不能」として **not planned** で打ち切った（astro#16058）。
- **出典**: https://github.com/taion/scroll-behavior/issues/128 ／ https://github.com/nuxt/nuxt/issues/27282 ／ https://github.com/withastro/astro/issues/16058 ／ https://github.com/remix-run/react-router/pull/15397

### D. 「モーダルを履歴エントリにする」手法そのものの構造的欠陥

- **要因**: オーバーレイの開閉を History API で表現すると、URL・`popstate`・`history.state` の性質と合わない。
- **具体的にどう壊れるか**（WICG/close-watcher の問題提起を原文で）:
  - 「the URL doesn't and shouldn't change when opening a component. When the page is reloaded or shared, web developers generally don't want to automatically re-open the same component.」
  - 「It's very hard to determine when the component's state is popped out of history, because both moving forward and backward through history emit the same `popstate` event.」
  - 「The `history.state` API...is rather fragile: user-initiated fragment navigation, as well as other calls to `history.pushState()` and `history.replaceState()`, can override it.」
  - 「History navigation is not cancelable. Implementing 'Are you sure you want to close this dialog without saving?' requires letting the history navigation complete.」
  - 「A shared component that attempts to use the history API...can easily corrupt a web application's router.」
  - 実害の例として「20項目のフォームの最後の項目がカスタム日付ピッカーのモーダル」で、戻るによって**入力中のデータを全部失う**ケースを挙げている。
- **回避策（出典が示すもの）**: CloseWatcher API（`experimentalCloseWatcher` として Ionic が採用。ブラウザ/PWA の Android 戻る処理はこれを有効化しないと動かず、Ionic 9.0.7 以降が必要）。
- **出典**: https://github.com/WICG/close-watcher/blob/main/README.md ／ https://github.com/ionic-team/ionic-framework/issues/30821

### E. Chromium の History Manipulation Intervention を自分で踏み抜く

- **要因**: ユーザー操作（user activation）を伴わずに履歴エントリを追加・リダイレクトすると、Chromium が該当エントリを「戻るボタンでスキップする」対象にマークする。
- **具体的にどう壊れるか**: `popstate` ハンドラ内で `pushState` した結果、2回目の戻るで**同一ドキュメントの履歴が丸ごとスキップされ、`popstate` すら発火せずアプリから離脱**（home-assistant#57325）。
- **回避策（出典が示すもの）**: ダイアログを**開くとき**（user activation が有効なうちに）各ダイアログごとの履歴エントリを積み、巻き戻し中に `pushState` しない（home-assistant#57325）。なお介入は「ブラウザの戻る/進むボタンにのみ影響し、`history.back()/forward()` API には影響しない」（Chromium 公式）。
- **出典**: https://github.com/home-assistant/frontend/issues/57325 ／ https://chromium.googlesource.com/chromium/src/+/main/docs/history_manipulation_intervention.md

### F. History API の呼び出しレート制限

- **要因**: `pushState` / `replaceState` を短時間に呼びすぎるとブラウザが拒否する。
- **具体的にどう壊れるか**: Safari は `SecurityError: Attempt to use history.replaceState() more than 100 times per 30 seconds` を投げる。Chrome は `Throttling navigation to prevent the browser from hanging.` を出す。Firefox は `Too many calls to Location or History APIs within a short timeframe.` を出す。MDN は `pushState()` の例外として「if the method is called too frequently」に `SecurityError` を投げると記載。
- **回避策（出典が示すもの）**: 出典（history-throttled）はスロットリングして呼び出し回数を抑えるライブラリとして存在。
- **出典**: https://github.com/joliss/history-throttled ／ https://developer.mozilla.org/en-US/docs/Web/API/History/pushState
  > 「SecurityError ... Thrown if the associated document is not fully active, or if the provided `url` parameter is not a valid URL, or if the method is called too frequently.」（MDN）

### G. View Transitions の「フリーズ期間」が INP を悪化させる

- **要因**: `document.startViewTransition()` のコールバック中、ページは描画されない。
- **具体的にどう壊れるか**: 「During the 'freeze period', the whole page is literally frozen to take a snapshot of the UI, which is needed to animate between the 'before' and 'after' states. This means the browser does not paint in that period.」「If a user interacts with the UI during the 'freeze period' of a view transitions, the reported INP can be high.」原因は (1) コールバック内でのデータ取得によるネットワーク待ち、(2) コールバック内の重い DOM 更新。
- **回避策（出典が示すもの）**: コールバック内での遅延を最小限にする。Chrome 公式ドキュメントも「The transition won't be started until the promise fulfills. During this time, the page is frozen, so delays here should be kept to a minimum.」と明記し、このフェーズでのネットワーク取得を避けるよう求めている。
- **数値**: **kurtextrem の記事・Chrome 公式ドキュメントとも、ミリ秒単位の具体的な計測値・フリーズ時間の上限・INP の退行値は記載なし。**（Framer の RUM で両パターンを観測したという記述のみで、数値は非公開）
- **出典**: https://kurtextrem.de/preview/improve-inp-vt （Jacob 'Kurt' Groß, 2024-08-08）／ https://developer.chrome.com/docs/web-platform/view-transitions/same-document

### H. オーバーレイ/絞り込み/フォームを「戻る」で扱えないこと自体が離脱要因

- **要因**: ユーザーは「知覚上の新しいビュー」から戻れることを期待する。期待が破られると離脱に直結する。
- **具体的にどう壊れるか**: EC サイトの **59%** が少なくとも1つの「戻る」期待に違反（オーバーレイ 37%、絞り込み・並べ替え 27%）。商品一覧の位置に戻さないサイトが **13%**。
- **回避策（出典が示すもの）**: 「知覚される新しいビュー」すべてに `history.pushState()` を使う（Baymard）。戻るボタン/ジェスチャーを undo として機能させる（NN/g）。
- **出典**: https://baymard.com/research-articles/back-button-expectations ／ https://baymard.com/blog/return-same-place ／ https://www.nngroup.com/articles/accidental-overlay-dismissal/

### I. 戻るボタンを奪うこと自体への明示的な禁止

- **要因**: ブラウザの戻るを無効化・乗っ取ると、ユーザーの制御と自由（ユーザビリティ原則）に反する。
- **具体的にどう壊れるか**: 「Never stop users from leaving your site by disabling the browser Back button.」「Some sites deliberately make their site sticky, preventing users from returning to the search engine.」フォームについては「build forms where users can use the browser's Back button」、不可能なら戻る操作時に警告してキャンセルできるようにする、と明記。
- **数値**: **この記事には数値の記載なし。**
- **出典**: https://www.nngroup.com/articles/user-control-and-freedom/ （Maria Rosala, 2020-11-29）

### J. ジェスチャーだけで操作させるとアクセシビリティ基準に抵触する

- **要因**: WCAG 2.2 成功基準 **2.5.1 Pointer Gestures（レベル A）**。
- **具体的にどう壊れるか**: 原文 ——「All functionality that uses multipoint or path-based gestures for operation can be operated with a single pointer without a path-based gesture, unless a multipoint or path-based gesture is essential.」横方向の「flick」で前後のページへ移動する実装は path-based gesture の例として明示されている。
- **回避策（出典が示すもの）**: 「Multipoint or path-based gestures can be used so long as the functionality can also be operated by another method, such as a tap, click, double tap, double click, long press, or click & hold.」カルーセルの例では「前へ/次へボタンを左右端に置き、タップ/クリック1回で移動できるようにする」。
- **あわせて**: NN/g は「スワイプは他の操作手段より発見されにくい」ため可視のキューを添えるべきとしている（8ラウンド・105名の調査）。
- **出典**: https://www.w3.org/WAI/WCAG22/Understanding/pointer-gestures.html ／ https://www.nngroup.com/articles/mobile-usability-2nd-study/

---

## 我々が踏みそうな地雷

前提構成: **React 18 + react-router-dom v7 の SPA を、スマホだけ履歴ベースにする**。
以下は「該当しうる」という適用判断だが、根拠はすべて上記の出典。

### 地雷1（最重要）: `<ScrollRestoration>` を入れた瞬間に iOS のスワイプ戻しプレビューが白くなる／フリーズしうる

- react-router の `<ScrollRestoration>` はマウント時に `window.history.scrollRestoration = "manual"` を設定し、`pagehide` で `"auto"` に戻す実装であることが、react-router 自身の PR で確認できる（https://github.com/remix-run/react-router/pull/15397）。
- 同じ `manual` 設定が原因で、**Nuxt では iOS のスワイプ戻しプレビューが真っ白になり（未解決・約2年8か月）**（https://github.com/nuxt/nuxt/issues/27282）、**Astro では「ブラウザ別分岐なしには解決不能」として not planned でクローズ**された（https://github.com/withastro/astro/issues/16058）。
- さらに古い React 系ライブラリでは **iOS Safari が 2〜6 秒フリーズ**した実績がある（https://github.com/taion/scroll-behavior/issues/128）。
- → スマホだけ履歴ベースにして独自スクロール復元も入れるなら、**iOS 実機でスワイプ戻し中のプレビュー**を必ず確認する必要がある。Safari では `auto` に戻す分岐が現実的な対処（ただし nuxt の提案者自身が副作用未検証と明記）。

### 地雷2: 自前の遷移アニメーションが iOS のスワイプ戻しと二重になる

- Ionic（#22299・#29733）と Astro（PR#16025 / issue#16024）で実証済み。React でも `startViewTransition` や CSS アニメーションを `popstate` 起点で走らせれば同じ構造になる。
- 対策 API は `PopStateEvent.hasUAVisualTransition`（https://developer.mozilla.org/en-US/docs/Web/API/PopStateEvent/hasUAVisualTransition）。ただし **Baseline Newly available は 2026年3月以降**＝それ以前のブラウザでは検出できない。
- iOS の PWA で OS 側のスワイプを切る手段は **2021-03 から標準化未了（w3c/pointerevents#358、Open・👍55）**。

### 地雷3: オーバーレイ/シート/ドロワーを `pushState` で「閉じられるようにする」と履歴が汚れる

- WICG/close-watcher が列挙した5つの構造的欠陥がそのまま当てはまる（URL が変わってしまう／`popstate` では前進と後退が区別できない／`history.state` は他の `pushState`・フラグメント遷移で上書きされる／履歴遷移はキャンセル不能＝「保存せずに閉じますか？」が作れない／共有コンポーネントがアプリのルーターを壊しうる）。https://github.com/WICG/close-watcher/blob/main/README.md
- とくに **「共有コンポーネントが History API を使うとルーターを壊す」** は、react-router の履歴を複数箇所から触る構成で直撃する。

### 地雷4: `popstate` ハンドラの中で `pushState` すると、2回目の戻るで履歴が丸ごと飛ぶ

- Chromium の History Manipulation Intervention の発動条件は「user activation を得ずに履歴エントリを追加した」こと。Home Assistant は重ねたダイアログの巻き戻しでこれを踏み、**2回目の戻るでアプリから離脱**した（https://github.com/home-assistant/frontend/issues/57325）。
- 介入は**ブラウザの戻る/進むボタンにのみ影響し `history.back()` には影響しない**（https://chromium.googlesource.com/chromium/src/+/main/docs/history_manipulation_intervention.md）＝**アプリ内の戻るボタンでテストしても再現せず、実機のジェスチャー/ボタンでだけ壊れる**。テスト計画に直結する。
- 回避の方向も出典にある: ダイアログを**開くとき**に（user activation 有効なうちに）エントリを積む。

### 地雷5: Android のシステム戻るジェスチャーは Web から除外できない

- Android が提供する除外 API は `View.setSystemGestureExclusionRects()`（API 29〜）で、しかも **縦方向 200dp の上限**がある（https://learn.microsoft.com/en-us/dotnet/api/android.views.view.systemgestureexclusionrects?view=net-android-35.0）。これは**ネイティブ View 向けで、ブラウザ上の Web ページからは呼べない**。
- Home Assistant は端のスワイプ UI とシステム戻るの衝突に対し、最終的に**スワイプで開く機能を削除**した（https://github.com/home-assistant/frontend/issues/14468）。
- → スマホで画面端からの自前スワイプ UI（サイドバー、カルーセル）を置く設計は、OS に勝てない前提で組むしかない。Swiper は端 **20px**（`edgeSwipeThreshold` 既定値）をシステムに譲る設計になっている（https://swiperjs.com/swiper-api）。

### 地雷6: 横スクロール領域で `overscroll-behavior-x: contain` は Safari に効かない

- WebKit Bug 240183 は **2022-05-06 から NEW のまま、担当 "Nobody"**（https://bugs.webkit.org/show_bug.cgi?id=240183）。横スクロールのカルーセル/テーブル/コードブロックが端に達したとき、Safari は戻るを実行する。
- 在庫表や受信箱の横スクロール領域を持つ画面では、仕様上の対策が存在しない。

### 地雷7: ジェスチャーだけの操作は WCAG 2.5.1（レベル A）違反になりうる

- 「スマホだけ履歴ベース＋スワイプ戻す」を**唯一の戻る手段**にすると、path-based gesture のみでの操作になる。WCAG 2.2 SC 2.5.1（レベル A）は、単一ポインタでパスを描かずに操作できる代替手段を要求する（https://www.w3.org/WAI/WCAG22/Understanding/pointer-gestures.html）。
- → 画面内に可視の「戻る」ボタンを必ず併置する。NN/g もスワイプの低い発見性を理由に可視キューを推奨（https://www.nngroup.com/articles/mobile-usability-2nd-study/）。

### 地雷8: `pushState` の呼びすぎで Safari が例外を投げる

- 「画面遷移のたび＋オーバーレイ開閉のたび＋フィルタ変更のたび」に履歴を積む設計だと、Safari の `SecurityError: Attempt to use history.replaceState() more than 100 times per 30 seconds` に触れうる（https://github.com/joliss/history-throttled、MDN の例外記載）。
- 受信箱のように連続操作が多い画面では実際に問題になりうる。

### 地雷9: App Router ではなく react-router v7 の SPA なので、Next.js #3303 が「App Router で解決した」話は適用できない

- Next.js #3303 は **Pages Router の構造的制約として約5年8.5か月未解決のまま、App Router（クライアントキャッシュ＋React Transitions）で解決**という結論になった（https://github.com/vercel/next.js/issues/3303）。
- react-router v7 の SPA では、戻ったときに遷移先がレンダリング完了する前にスクロールが復元されないよう、**自分でレンダリング完了を待つ責任がある**。react-router PR#15397 はまさにその取りこぼし（bfcache 復帰時）を修正したもの。

---

## 数値が取れなかった論点

- **Apple HIG（Human Interface Guidelines）の原文**: `developer.apple.com/design/human-interface-guidelines/gestures` および `.../navigation-and-search` は JavaScript レンダリングのため WebFetch ではタイトルしか取得できず、**原文引用が取れなかった**。Apple 公式のスワイプ戻し/システムジェスチャーに関する明文は未確認。
- **View Transitions の INP 退行の実測値**: kurtextrem の記事も Chrome 公式ドキュメントも、**ミリ秒単位の測定値・フリーズ期間の上限・INP の before/after を記載していない**。検索結果に「p75 INP 220ms→260ms」「低スペック端末で20〜40%遅い」「5000万遷移」などの数値を掲げるページが複数あったが、いずれも一次情報の出所が確認できない生成系ブログだったため**採用しなかった**。
- **Core Web Vitals（CrUX など）でのスワイプ戻し/履歴ベース遷移の影響**: 該当する公開データを発見できなかった。
- **Chromium History Manipulation Intervention の発動率・UMA メトリクス**: 公式ドキュメントに**数値の記載なし**。
- **Chromium issue tracker（issues.chromium.org/issues/332736072「Navigate forward gesture broken in Samsung OneUI 6.1」）**: サインインが必要で本文を取得できず、件数・状態を確認できなかった。
- **Safari の pushState レート制限の正確な現行値**: 取得できたのは**ブラウザが出すエラーメッセージ文字列**（「100 times per 30 seconds」）のみ。WebKit ソースや公式ドキュメントでの現行値は未確認（「100 per 10 seconds」と書く二次情報もあるが一次情報で裏が取れなかったため採用せず）。
- **Baymard のベンチマーク対象サイト総数**: 59% / 37% / 27% / 13% の母数となるサイト数が記事本文に明記されていない。
- **ionic#30821 のリアクション数**: ページに表示がなく取得できなかった。
- **home-assistant#57325 の👍数**: 表示なし。コメント0件のため、コミュニティ規模の裏づけとしては弱い。
- **企業の公式事後報告（ポストモーテム）**: 「スワイプ戻し/履歴ベース遷移を入れて失敗した」旨を公表した企業の事後報告記事は**発見できなかった**。本書の事例はすべて OSS の issue / 標準化団体 / UX リサーチ機関が出典。
- **影響ユーザー数**: 本書のどの GitHub issue にも、影響ユーザー数の実数は記載されていない。代替指標として 👍 数・コメント数・未解決期間を記録した。

---

## 付録: 本書で実際に WebFetch で開いて本文を確認した URL 一覧（36件）

1. https://github.com/ionic-team/ionic-framework/issues/22299
2. https://github.com/ionic-team/ionic-framework/issues/29733
3. https://github.com/ionic-team/ionic-framework/issues/16611
4. https://github.com/ionic-team/ionic-framework/issues/30821
5. https://github.com/w3c/pointerevents/issues/358
6. https://github.com/w3c/csswg-drafts/issues/6161 （#358 へ移管済み）
7. https://lists.w3.org/Archives/Public/public-css-archive/2021Mar/0867.html
8. https://bugs.webkit.org/show_bug.cgi?id=240183
9. https://github.com/taion/scroll-behavior/issues/128
10. https://github.com/nuxt/nuxt/issues/27282
11. https://github.com/withastro/astro/issues/16058
12. https://github.com/withastro/astro/pull/16025
13. https://github.com/withastro/astro/issues/7739
14. https://github.com/vercel/next.js/issues/3303
15. https://github.com/vercel/next.js/issues/26031
16. https://github.com/remix-run/react-router/pull/15397
17. https://github.com/home-assistant/frontend/issues/14468
18. https://github.com/home-assistant/frontend/issues/57325
19. https://github.com/MetaMask/metamask-mobile/issues/41366
20. https://github.com/algolia/instantsearch/issues/5174
21. https://github.com/WICG/close-watcher/blob/main/README.md
22. https://github.com/joliss/history-throttled
23. https://chromium.googlesource.com/chromium/src/+/main/docs/history_manipulation_intervention.md
24. https://developer.mozilla.org/en-US/docs/Web/API/PopStateEvent/hasUAVisualTransition
25. https://developer.mozilla.org/en-US/docs/Web/API/History/pushState
26. https://developer.chrome.com/docs/web-platform/view-transitions/same-document
27. https://developer.android.com/develop/ui/views/touch-and-input/gestures/gesturenav
28. https://learn.microsoft.com/en-us/dotnet/api/android.views.view.systemgestureexclusionrects?view=net-android-35.0
29. https://swiperjs.com/swiper-api
30. https://www.w3.org/WAI/WCAG22/Understanding/pointer-gestures.html
31. https://www.nngroup.com/articles/accidental-overlay-dismissal/
32. https://www.nngroup.com/articles/mobile-usability-2nd-study/
33. https://www.nngroup.com/articles/user-control-and-freedom/
34. https://baymard.com/research-articles/back-button-expectations
35. https://baymard.com/blog/return-same-place
36. https://kurtextrem.de/preview/improve-inp-vt

（取得を試みたが本文が取れなかった URL: https://developer.apple.com/design/human-interface-guidelines/gestures ／ https://developer.apple.com/design/human-interface-guidelines/navigation-and-search ／ https://issues.chromium.org/issues/332736072 ／ https://medium.com/androiddevelopers/gesture-navigation-handling-gesture-conflicts-8ee9c2665c69 ＝HTTP 403）
