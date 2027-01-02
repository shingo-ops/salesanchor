# 参考にできる実装と部品

調査日: 2027-01-02 / 調査者: recon（Web・OSS 調査）
対象スタック: React 18.3.1 + react-router-dom ^7.0.0、`<BrowserRouter>` + `<Routes>`（= react-router の「Declarative モード」。`/root/sa-main-ro/frontend/src/App.tsx:1,183` で確認）
既存の依存: アニメーション／ジェスチャー系ライブラリは **1つも入っていない**（`/root/sa-main-ro/frontend/package.json`、dependencies 19件を機械確認）

数値はすべて「実際に表示／実測された値」。取得できなかったものは「不明」と明記した。

---

## A. クローン/OSS 実装の調査

### A-1. 一覧表

star・pushed_at は GitHub API (`gh api repos/<owner>/<repo>`) の生値、2027-01-02 取得。

| リポジトリ | URL | star | 最終更新(pushed_at) | ライセンス | 一覧→詳細の方式 | 戻る方式 | 遷移アニメ | 該当ファイル |
|---|---|---|---|---|---|---|---|---|
| Ajaxy/telegram-tt (Telegram Web A・公式) | https://github.com/Ajaxy/telegram-tt | 3694 | 2026-12-28T16:43:49Z | GPL-3.0 | URL は `pushState` で自前管理（パス/ハッシュ）。React ではなく自作の React 互換層 Teact | `history.pushState` で積み、`popstate` を拾って `onBack` を呼ぶ。OS の戻るジェスチャーとボタンの両方が同じ経路 | CSS `animation` による横スライド。`--slide-transition` を OS 別に変える | `src/hooks/useHistoryBack.ts`（325行）/ `src/components/ui/Transition.tsx` / `src/components/ui/Transition.scss` / `src/styles/_variables.scss` / `src/hooks/animations/useViewTransition.ts` / `src/util/animations/viewTransitionTypes.ts` |
| morethanwords/tweb (Telegram Web K・公式) | https://github.com/morethanwords/tweb | 2780 | 2026-12-31T04:08:57Z | GPL-3.0 | 「タブ番号」(`APP_TABS`) + ハッシュ。Solid.js + Vite | `AppNavigationController` が `navigation` API（無ければ `popstate`）を使い、型付きの「戻り先スタック」を持つ | CSS `transition: transform var(--tabs-transition)`（既定 `.2s ease-in-out`）を handhelds 幅のカラムに掛ける | `src/components/appNavigationController.ts`（574行）/ `src/lib/appImManager.ts:3640-3692` / `src/scss/partials/pages/_chats.scss` / `src/scss/base.scss:78` / `src/components/swipeHandler.ts` / `src/helpers/dom/handleHorizontalSwipe.ts` / `src/helpers/dom/isSwipingBackSafari.ts` |
| ionic-team/ionic-framework | https://github.com/ionic-team/ionic-framework | 52895 | 2027-01-01T02:44:27Z | MIT | `ion-router-outlet` が「ページを DOM に残したまま」スタックとして積む | 戻るボタン + 左端スワイプ（`createSwipeBackGesture`）。どちらもルーターの戻りに接続 | JS 駆動の iOS 風トランジション（540ms / `cubic-bezier(0.32,0.72,0,1)` / 背面ページ -33% パララックス + opacity 0.8） | `core/src/utils/gesture/swipe-back.ts`（93行）/ `core/src/components/router-outlet/router-outlet.tsx` / `core/src/utils/transition/ios.transition.ts` |
| framework7io/framework7 | https://github.com/framework7io/framework7 | 18814 | 2026-12-30T17:42:34Z | MIT | `View` / `Router` がページ要素をスタックで保持 | 左端 30px からのスワイプ（`iosSwipeBackActiveArea: 30`）+ 戻るボタン | `translate3d` を指で追従させ、離した時に完走/巻き戻し | `src/core/modules/router/swipe-back.js`（327行） |
| nxtexe/react-motion-router | https://github.com/nxtexe/react-motion-router | 150 | 2026-11-01T16:15:31Z | リポジトリに LICENSE ファイル無し（API の license = none）。npm パッケージ側は Apache-2.0 | React 専用の「ページ遷移つきルーター」を名乗る。README は "Under Development 🧪" | ジェスチャー戻る（swipe direction / fling velocity の設定あり）を謳う | 未確認（ファイル名まで特定せず） |
| element-hq/element-web (Matrix公式) | https://github.com/element-hq/element-web | 13741 | 2027-01-01T06:19:16Z | AGPL-3.0 | ハッシュ型 URL。React 本体 | ブラウザの戻る | **スワイプ戻りは実装なし**（リポジトリ全ファイル名を `swipe|gesture` で機械検索し 0 件） | 該当なし |
| alii13/whatsapp-clone | https://github.com/alii13/whatsapp-clone | 99 | 2021-04-17T06:22:21Z | ライセンス無し | `<Route path="/rooms/:roomId">`（URL 駆動） | ブラウザの戻るのみ | 無し | `src/App.js:5,24-34` |
| joel-jaimon/whatsapp-clone | https://github.com/joel-jaimon/whatsapp-clone | 86 | 2021-11-19T20:11:26Z | ライセンス無し | 不明（`App.tsx` の raw 取得に失敗。`src/animations/` ディレクトリはモーダル用アニメのみ） | 不明 | モーダル用アニメのみ | `whatsapp-client/src/animations/*` |

### A-2. 解説：真似できる点／できない点

**Telegram Web A (`useHistoryBack.ts`) — 今回いちばん価値が高い一次情報**

「履歴で戻す」を素の History API だけでやりきっている実装。React のフック形に畳まれているので、我々の React 18 にそのまま移植しやすい。

- 真似できる点 ①: **履歴レコードを自前のスタックで持つ**。`HistoryRecord = { index, shouldBeReplaced?, markReplaced?, onBack?, isClosed? }` という型を持ち、`history.pushState` / `replaceState` / `go` を直接叩く。react-router に頼らず、どの UI 要素（モーダル・メニュー・詳細画面）が「戻る1回ぶん」を占めているかを自分で管理している。
- 真似できる点 ②: **iOS Safari のエッジスワイプを「自分で拾わない」代わりに検知だけする**。
  ```ts
  const SAFARI_EDGE_BACK_GESTURE_LIMIT = 300;
  const SAFARI_EDGE_BACK_GESTURE_DURATION = 350;
  function handleTouchStart(event: TouchEvent) {
    const x = event.touches[0].pageX;
    if (x <= SAFARI_EDGE_BACK_GESTURE_LIMIT || x >= window.innerWidth - SAFARI_EDGE_BACK_GESTURE_LIMIT) {
      isSafariGestureAnimation = true;
    }
  }
  ```
  つまり「OS のスワイプが走っている最中」を知るためだけに touchstart を passive で見る。ジェスチャーそのものは OS に任せる。
- 真似できる点 ③: **Safari は1フレームに2回以上の履歴操作を嫌う**というコメント付きの遅延キュー。原文:
  > `// Unfortunately Safari doesn't really like when there's 2+ consequent history operations in one frame, so we need to delay them to the next raf`
  `deferHistoryOperation()` が `requestMeasure`（rAF）まで溜めて、`go` 系と `pushState` 系を分けて順序を保つ。手で `history.back()` を連打する実装だと iOS で崩れる、という一次証拠。
- 真似できない点: `teact`（自作 React 互換層）・`fasterdom`（`requestMeasure` / `requestNextMutation`）・`getActions()`（自作グローバルストア）に依存しているので、ファイルをそのままコピーはできない。ロジック（スタック設計・遅延キュー・iOS フラグ）だけを写すのが現実的。

**Telegram Web K (`isSwipingBackSafari.ts` + `handleHorizontalSwipe.ts`) — 「エッジは自前で拾うな」の最強の一次証拠**

- わずか5行のファイルで、左端 30px から始まったタッチを「これは Safari の戻りだ」と判定し、自分の横スワイプ処理を**降りる**:
  ```ts
  export default function isSwipingBackSafari(e: TouchEvent | MouseEvent) {
    return IS_MOBILE_SAFARI && 'touches' in e && e.touches[0].clientX < 30;
  }
  ```
  `handleHorizontalSwipe` の `verifyTouchTarget` でこれを呼び、true なら自分のハンドラを起動しない。
- さらに同ファイルに、**iOS ではイベントを食えない**という明示コメント:
  > `cancelEvent: false // cannot use cancelEvent on Safari iOS because scroll will be canceled too`
- Android 向けには逆に「passive にして OS のスクロールを止めない」最適化コメント:
  > `// Chrome on Android begins no scroll until the main thread has answered a touch listener that may cancel it. Told that the sideways pans are not its own, it needs no answer.`
  → `options.element.style.touchAction = 'pan-y pinch-zoom'` を付けて passive 登録。
- `AppNavigationController` 側も同じ関数で「今スワイプ中か」を覚えておき、`popstate` 受信時に `this.manual = !this.isPossibleSwipe;` として、**ジェスチャー由来の戻りとボタン由来の戻りでアニメーションの扱いを変えている**。touchend から 100ms のディレイでフラグを戻す。
- 真似できない点: Solid.js・`@components` 等のパスエイリアス・型付き `NavigationItem['type']`（40種類近い）という巨大な前提。考え方だけ写す。

**Ionic / Framework7 — 「完成品のスワイプ戻る」を使いたい場合の唯一の現実解**

- `@ionic/react-router@9.1.2`（2026-12-23公開, MIT）の peerDependencies は
  `"react": "^18 || ^19"`, `"react-router-dom": ">=6.4.0 <7 || >=7.15.0 <8"`
  → **React 18 + react-router-dom v7（7.15 以上）と互換**。つまり技術的には採用可能（週次DL: @ionic/react 171,015 / @ionic/react-router 101,759）。
- 真似できない点: `IonApp` / `IonPage` / `IonRouterOutlet` という「箱」に画面を入れ直す必要があり、既存の受信箱 UI の構造とCSSを大きく書き換えることになる。今回の目的（既存SPAに戻るとアニメだけ足す）には過剰。
- ただし **定数は真似できる**（下の C 節）。

**WhatsApp クローン群 — 参考にならない**

star 100 前後の WhatsApp クローンは全部 2021 年前後で止まっており、ライセンスも無い。レイアウトは「WhatsApp Web のデスクトップ版（サイドバー＋チャットの2ペイン）」で、**スマホの一覧↔詳細切り替え自体が存在しない**。`alii13/whatsapp-clone` が `/rooms/:roomId` を使っているのが唯一の学びだが、これは我々がすでに検討している当たり前の形。**模倣元としては却下**。

---

## B. 部品の比較表

### B-1. サイズは自分で測った（実測の方法を明記）

bundlephobia・packagephobia はどちらも Bot 対策（Cloudflare / Vercel Security Checkpoint）で API が HTML を返し、数値を取得できなかった。そこで **自分で実測**した:

1. `npm install <pkg>@<version>`（実際に入ったバージョンを `require('<pkg>/package.json').version` で確認）
2. 代表的な import だけのエントリを書く
3. `esbuild --bundle --minify --format=esm --define:process.env.NODE_ENV='"production"' --external:react --external:react-dom`
4. 出力を `gzip -9` と Node の `zlib.brotliCompressSync(quality 11)` で圧縮

→ 「React を除いた、本番ビルドで増える実バイト数」。作業ディレクトリ: `/tmp/claude-0/-root/d3bcc5ab-6952-4673-aee4-54c81e5a1843/scratchpad`

### B-2. 比較表

| ライブラリ | 用途 | サイズ(実測: min / gzip / brotli) | ライセンス | 最終更新 | 週次DL | React18 | 備考 |
|---|---|---|---|---|---|---|---|
| `@use-gesture/react@10.3.1` | 指の動きを数値で拾う（drag/pinch等）。アニメは**しない** | `useDrag` のみ: 20,399 / **6,902** / 6,275 B<br>`useDrag+useGesture`: 28,527 / 8,900 / 8,059 B | MIT | npm 公開 2024-03-21 / repo pushed 2024-07-15 | 7,933,607 | ○ (peer `react >= 16.8.0`) | **約2年9か月更新なし**。pmndrs/use-gesture は star 9,638・open issues 58。React 19 の明示サポートは peer 範囲に無い（`>= 16.8.0` なので形式上は通る） |
| `framer-motion@15.1.0` (= `motion` の React 向け別名) | 宣言的アニメ + `AnimatePresence`（退場アニメ） | `motion`+`AnimatePresence`: 151,738 / **54,242** / 48,635 B<br>`m`+`LazyMotion`+`AnimatePresence`: 23,018 / **9,453** / 8,656 B<br>`m`+`LazyMotion`+`domAnimation`: 98,095 / 37,556 / 34,396 B | MIT | 2026-12-31 | 61,776,229 | ○ (peer `react ^18.0.0 \|\| ^19.0.0`) | 公式は「LazyMotion + `m` で初期 **約5kb**、full は **約33kb**」と書いているが、我々の実測(gzip)は 9.45kB / 54.2kB。**公式数値と実測が合わない**（測り方が違う。公式の条件は未記載） |
| `motion@15.1.0` | 同上（新パッケージ名） | `motion/react` の `motion`+`AnimatePresence`: 162,971 / **58,882** / 52,927 B<br>`motion` の `animate` のみ(非React): 80,586 / 30,754 / 28,220 B | MIT | 2026-12-31 | 33,094,671 | ○ (peer `react ^18.0.0 \|\| ^19.0.0`) | repo は motiondivision/motion (star 38,062, pushed 2027-01-01, open issues 24)。`framer-motion` と同一バージョン・同時刻に公開されている＝同じ中身の別名 |
| `@react-spring/web@10.1.2` | バネ物理ベースのアニメ。`@use-gesture` と同じ pmndrs 製で併用前提 | `animated`+`useSpring`: 42,743 / **17,209** / 15,576 B | MIT | 2026-06-24 | 4,276,186 | ○ (peer `react ^16.8.0 \|\| ^17 \|\| ^18 \|\| ^19`) | pmndrs/react-spring star 29,431 / pushed 2026-12-30 / open issues 95 |
| `swiper@14.6.0` | カルーセル（横に並んだスライドを指で送る） | `swiper/react` の `Swiper`+`SwiperSlide`: 82,174 / **25,681** / 22,824 B | MIT | 2026-12-30 | 4,133,921 | peerDependencies **無し**（React 連携は `swiper/react` 経由） | star 41,955。**用途違い**：URL と連動した「画面スタック」ではなく「スライドの帯」。一覧と詳細を同じ帯に並べる構造になり、履歴・戻る・可変の詳細内容と相性が悪い |
| `react-swipeable@7.0.2` | スワイプ方向の検知だけ（`onSwipedLeft` 等）。アニメも座標追従もしない | `useSwipeable`: 3,736 / **1,458** / 1,334 B | MIT | 2024-11-04 | 804,859 | ○ (peer `react ^16.8.3 \|\| ^17 \|\| ^18 \|\| ^19`) | FormidableLabs/react-swipeable star 2,108 / pushed 2024-12-23。**最小**。ただし「指に追従するアニメ」はできない（離した後に方向が分かるだけ） |
| `vaul@1.1.2` | 下から出るドロワー（Drawer） | `Drawer`: 89,964 / **28,970** / 26,060 B | MIT | 2024-12-14 | 29,652,548 | ○ (peer `react ^16.8 \|\| ^17.0 \|\| ^18.0 \|\| ^19`) | **README 冒頭に作者本人の「このリポジトリはメンテしていない」宣言**:<br>「This repo is unmaintained. I might come back to it at some point, but not in the near future.」<br>star 8,907 / pushed 2026-12-23。**用途違い**（縦のドロワー。横の画面遷移ではない） |
| `react-router-dom@7.18.8` | ルーター（既に採用中） | `BrowserRouter,Routes,Route,useNavigate,useLocation`: 42,870 / **15,307** / 13,773 B | MIT | 2026-12-16 | 48,887,742 | ○ (peer `react >=18`) | **v8.5.5 は peer `react >=19.2.7`** なので、React 18 のままでは v8 に上げられない。v7 系は `latest` タグが 7.18.8 で生きている |
| `@react-motion-router/core@1.10.1` | React 専用「遷移つきルーター」 | 未計測 | Apache-2.0 (npm) | **npm 公開 2023-09-25**（repo は 2026-11-01） | **293** | ○ (peer `react ^18.2.0`) | 週次DL 293＝実質未採用。npm が3年以上前で止まっており、業務SPA には勧められない |
| `react-transition-group@4.4.5` | 旧来の入退場アニメ | 未計測 | BSD-3-Clause | 2022-08-01 | 未計測 | ○ (peer `react >=16.6.0` ) | 4年半更新なし。参考まで |

### B-3. 「エッジスワイプを自前で拾うべきでない」について、各ソースが何と言っているか

一次情報から強い順に:

1. **Ionic 公式 Issue #22299（Open）**「bug: ios, cannot disable Safari swipe to go back when running as PWA」
   - liamdebeasi (Ionic, 2020-10-13): `ion-router-outlet` の `swipeGesture` は「**does not disable Safari/WKWebView's swipe to go back gesture, it is only intended to disable Ionic Framework's swipe to go back gesture**」
   - liamdebeasi が WebKit から得た回答 (2020-10-14): 「**Gestures are an unresolved problem with the Web platform.**」回避策として示されたのは「履歴スタックを `pushState` ではなく `replaceState` で積む」という**履歴側の工夫**であって、ジェスチャーの抑止ではない。
   - 2022-06-08 に W3C の Web App Manifest 仕様へ「disable built-in navigation gestures」の機能要望を提出した、という経過まで記載。
   - → **「OS の戻りジェスチャーは Web から止められない」が公式見解**。自前でエッジを拾うと二重反応になる。
2. **Telegram Web K のコード**（上記 A-2）：左端 30px は自分で拾わない（`isSwipingBackSafari`）。iOS では `cancelEvent` 自体が使えない（スクロールまで止まる）とコメント。
3. **Telegram Web A のコード**：エッジ 300px から始まったタッチは「OS の戻りが走っているかもしれない」フラグにするだけで、履歴操作の順序を守るために使う。
4. **@use-gesture 公式ドキュメント**（https://use-gesture.netlify.app/docs/gestures/ ・ /docs/extras/）
   - ドラッグはブラウザのスクロールと衝突するので「**need** to use the `touch-action` css property」と明記。
   - `touch-action: pan-y` + `{axis:'x'}` の組で「ブラウザ側が横方向の意図を検知して縦スクロールを自前でキャンセルし、こちらは横のロジックだけを走らせる」協調パターンを推奨。
   - 注意書き: この協調は「**ゆっくり横に動かしてから急に上下へ動かす**」と破れることがある。
   - Safari のアクセシビリティズームとの衝突には `document.addEventListener('gesturestart', e => e.preventDefault())` を案内。
   - **iOS の左端戻りジェスチャーについての記述は無し**（=「このライブラリでは解決しない」）。
5. （検証不足・採用しない情報）Web 検索では「非 passive な touchstart で端の座標なら preventDefault できる（iOS 13.4+）」という主張と、「WebKit はエッジスワイプをタッチハンドラから除外するので止められない」という主張の**両方**が出てきた。どちらも出典は個人リポジトリの Issue/PR で、WebKit 公式・MDN の裏取りは取れなかった（E 節に記載）。

---

## C. 定番パターンの手本

### C-1. Ionic Framework（`ion-router-outlet` / `ion-nav`）

何をしているか（ソース実測）:

- 画面を**破棄せずスタックに残す**。公式 (https://ionicframework.com/docs/api/router-outlet):
  > "The router outlet behaves in a similar way to Angular's built-in router outlet component and Vue's router view component, but contains the logic for providing a **stacked navigation**, and animating views in and out."
- React 版の公式説明 (https://ionicframework.com/docs/react/navigation):
  > "When a page is in an `IonRouterOutlet`, the container **controls the transition animation between the pages** as well as controls **when a page is created and destroyed**, which helps maintain the state between the views when switching back and forth between them."
- スワイプ戻るは**既定で iOS モードのみ ON**。公式 API (`swipeGesture`):
  > "If `true`, the router-outlet should allow navigation via swipe-to-go-back gesture. Defaults to `true` for `"ios"` mode and `false` for `"md"` mode."
  実装側も一致: `router-outlet.tsx` に `this.swipeGesture = config.getBoolean('swipeBackEnabled', this.mode === 'ios');`
- 判定のしきい値（`core/src/utils/gesture/swipe-back.ts`、原文コメント「Determine if a gesture is near the edge of the screen」）:
  - 起動可能域 `const threshold = 50;`（左端 50px、RTL では右端）
  - 指追従は `stepValue = deltaX / window.innerWidth`（0→1 の進捗値として `ani.progressStep(step)` に渡す）
  - 完走判定 `const z = width / 2.0; const shouldComplete = velocity >= 0 && (velocity > 0.2 || delta > z);`（速度 0.2 超 **または** 画面幅の半分超）
  - 残り距離から残時間を算出し `realDur = Math.min(dur, 540)` で上限
  - 他の横スワイプより優先 `gesturePriority: 101`（原文コメント「Swipe to go back should have priority over other horizontal swipe gestures. These gestures have a priority of 100 which is why 101 was chosen here.」）
- 見た目の定数（`core/src/utils/transition/ios.transition.ts`）: `DURATION = 540`、`EASING = 'cubic-bezier(0.32,0.72,0,1)'`、`CENTER='0%'`、`OFF_RIGHT='99.5%'`、`OFF_LEFT='-33%'`、`OFF_OPACITY=0.8`
  → **新しい画面は右端 99.5% から 0% へ、古い画面は 0% から -33% へ（=1/3だけ逆方向にパララックス）、同時に不透明度 1→0.8**。これが「iOS 風」の正体。

### C-2. Framework7（swipeback）

何をしているか:

- 公式 (https://framework7.io/docs/view.html) のパラメータ原文と既定値:
  - `iosSwipeBack` (boolean, 既定 `true`): "Enable/disable ability to swipe back from left edge of screen to get to the previous page. For iOS theme"
  - `iosSwipeBackActiveArea` (number, 既定 **30**): "Value in px. **Width of invisible left edge of the screen that triggers swipe back action.** For iOS theme"
  - `iosSwipeBackThreshold` (number, 既定 `0`): "Value in px. Swipe back action will start if 'touch distance' will be more than this value."
  - `iosSwipeBackAnimateShadow` (既定 `true`) / `iosSwipeBackAnimateOpacity` (既定 `true`)
  - `mdSwipeBack` (boolean, 既定 **`false`**)、`mdSwipeBackAnimateOpacity` (既定 `false`) — **Android 相当のテーマでは既定 OFF**
- 実装 (`src/core/modules/router/swipe-back.js`, 327行) の肝:
  - `touchstart` は **passive で登録**: `app.touchEvents.start === 'touchstart' ? { passive: true, capture: false } : false`
  - 起動判定は「左端からの距離」: `let notFromBorder = touchesStart.x - $el.offset().left > paramsSwipeBackActiveArea;`（これが true なら**起動しない**）
  - 縦優先の打ち切り: `!!(isScrolling || Math.abs(pageY - touchesStart.y) > Math.abs(pageX - touchesStart.x))`
  - 追従は2枚同時に `translate3d`: 現在ページと前ページをそれぞれ `$currentPageEl.transform(...)` / `$previousPageEl.transform(...)`
  - 完走判定は**時間で条件を変える**:
    ```js
    (timeDiff < 300 && touchesDiff > 10) ||
    (timeDiff >= 300 && touchesDiff > viewContainerWidth / 2)
    ```
    → 300ms 未満の素早い一振りなら 10px で完走、ゆっくりなら画面幅の半分必要。Ionic の「速度 or 距離」と同じ思想を時間で表現している。

### C-3. View Transitions API（同一ドキュメント）と react-router での扱い

何をしているか:

- MDN (https://developer.mozilla.org/en-US/docs/Web/API/View_Transition_API)：従来は「古い内容と新しい内容の読み込み・配置、古い内容への誤操作の防止、終了後の破棄まで、**significant CSS and JavaScript**」が必要だった。これを `document.startViewTransition()` 一発に畳む。擬似要素ツリーは `::view-transition` → `::view-transition-group()` → `::view-transition-image-pair()` → `::view-transition-old()`（"A static snapshot of the old view, before the transition"）/ `::view-transition-new()`（"A live representation of the new view, after the transition"）。
- 対応状況（caniuse.com/view-transitions、2027-01-02 の表示値）: **global usage 93.33%**。**Safari on iOS は 18.0 以降で対応**（17.7 以前は非対応）、Chrome for Android は 159+ と表示。
- Chrome 公式 (https://developer.chrome.com/docs/web-platform/view-transitions/same-document)：
  - 基本形 `document.startViewTransition(() => updateTheDOMSomehow());`
  - **進む/戻るで違うアニメにする方法** = 「pass `types` into the `startViewTransition` method」→ CSS 側は「use the `:active-view-transition-type()` selector. Pass the `type` you want to target into the selector.」（古いブラウザ向けは `html` に一時的にクラスを付ける旧手法）
  - **React では DOM 更新が同期でなければならない**: 「the key here is `flushSync`, which applies a set of state changes synchronously.」
  - `prefers-reduced-motion`: 「A preference for 'reduced motion' doesn't mean the user wants *no motion*... you could choose a more subtle animation, but one that still expresses the relationship between elements.」＝全部止めるのではなく控えめにする。
- **Telegram Web A は実際にこの型でやっている**（`src/hooks/animations/useViewTransition.ts` + `src/util/animations/viewTransitionTypes.ts`）:
  - `transition.types?.add(type)` で型を足し、同時に <code>classTarget.classList.add(`${VT_TYPE_CLASS_PREFIX}${type}`)</code> で**クラスのフォールバックも併用**
  - 型は「進む/戻る」を対で定義している: `VTT_PROFILE_NOTE_EXPAND` / `VTT_PROFILE_NOTE_COLLAPSE`、`VTT_NEWS_EXPAND` / `VTT_NEWS_COLLAPSE` 等
  - 1秒で諦める保険: `const SKIP_TIMEOUT = 1000;` → `if (!isReady) transition.skipTransition();`
  - 多重起動の禁止（`hasActiveTransition`）と、非対応時は**素通しでコールバックだけ実行**するフォールバック

- **react-router 側（ここが今回の最重要の落とし穴）**
  - 公式 How-to (https://reactrouter.com/how-to/view-transitions) は `<Link to="/about" viewTransition>` / `navigate("/about", { viewTransition: true })` / `useViewTransitionState(href)` を案内し、ページ上部のモード表記は Framework / Data / **Declarative** の3つに見える。
  - しかし **実際に入っている `react-router@7.18.8` の中身を読むと、Declarative モードでは効かない**。機械確認した根拠:
    1. 型定義 `node_modules/react-router/dist/development/index-react-server-client-DF1LPF_n.d.mts` の JSDoc は `useViewTransitionState` に `@mode framework` / `@mode data` のみ（`@mode declarative` は無い）。`Link`/`NavLink` の `viewTransition` も `[modes: framework, data]` と注記。
    2. `document.startViewTransition` の呼び出しは **Data Router 経路（`router.window.document.startViewTransition(...)`）にしか存在しない**（`chunk-RDDDY3DX.mjs` 内、4か所すべて `router.window` 前提）。
    3. Declarative の `useNavigate` は `useNavigateUnstable()` に落ち、最後は `(!!options.replace ? navigator.replace : navigator.push)(path, options.state, options)` を呼ぶだけ。**`viewTransition` は黙って無視される**。
    4. `useViewTransitionState` は外から呼ぶと invariant で**例外を投げる**:
       > "`useViewTransitionState` must be used within `react-router-dom`'s `RouterProvider`. Did you accidentally import `RouterProvider` from `react-router`?"
  - もう一点: `BrowserRouter` は location 更新を既定で `React.startTransition(() => setStateImpl(newState))` で包む（`useTransitions === false` を渡した時だけ同期）。View Transitions は「DOM 更新が同期であること」を要求するので、**自前で `startViewTransition` を書く場合はここも効いてくる**。

---

## D. 我々への推奨（根拠つき）

### D-1. 便A（履歴で戻せるようにする）で追加すべき部品 → **「なし」が正解**

結論: **新しいライブラリは要らない。react-router v7（導入済み）+ 標準 History API で足りる。**

根拠:

1. **OS のジェスチャーは Web から止められないので、「拾う」部品を入れる意味がない。** Ionic 公式 Issue #22299 で WebKit の回答が「Gestures are an unresolved problem with the Web platform.」、Ionic 側も「`swipeGesture` は Safari/WKWebView のジェスチャーを無効化しない」と明言。つまり便Aでやるべきことは「スワイプを拾うこと」ではなく「**OS が発行する戻るを正しく受けること**」＝ URL を1段増やすこと。
2. **公式2実装とも、戻りは標準 API だけでやっている。** Telegram Web A は `history.pushState` / `replaceState` / `go` と `popstate` のみ（`useHistoryBack.ts`）。Telegram Web K は `navigation` API、無ければ `popstate`（`appNavigationController.ts`：`export const USE_NAVIGATION_API = 'navigation' in window && !IS_FIREFOX;`）。**どちらもジェスチャーライブラリを使っていない。**
3. **すでに react-router-dom v7 が入っている。** `useNavigate()` / `<Route path=":id">` で URL を増やせば、戻るボタン・Android の戻る・iOS の端スワイプの3つが**同時に**効く。追加バイト 0。
4. **逆に「自前でエッジを拾う」と二重反応になる。** Telegram Web K はそれを避けるために、わざわざ左端 30px を**捨てる**コード（`isSwipingBackSafari`）を持っている。我々がエッジを拾えば、同じ問題を自分から作ることになる。

便Aで写すべき「部品ではない知恵」（いずれも一次情報）:

- 1フレームに履歴操作を2つ以上入れない（Safari 対策・Telegram Web A の `deferHistoryOperation` / rAF キュー）。
- 「戻る1回ぶん」を何が占めているかを自分で把握する（モーダルや添付プレビューも戻るを1段食う）。Telegram は `NavigationItem.type` を 40 種近く列挙して管理している。
- 置き換えで済む遷移は `pushState` ではなく `replaceState`（WebKit が Ionic に示した回避策そのもの）。

### D-2. 便B（横に滑るアニメーション）の選択肢

前提: 対象は**スマホ幅のみ**、一覧↔詳細の**2状態**、React 18 + `<BrowserRouter>`（Declarative）。

| | 案1: 素の CSS transform | 案2: View Transitions API（自前 `startViewTransition`） | 案3: framer-motion (`m` + `LazyMotion` + `AnimatePresence`) |
|---|---|---|---|
| 追加バイト（実測 gzip, React 除く） | **0 B** | **0 B** | **+9,453 B**（`m`+`LazyMotion`+`AnimatePresence`）／機能を `domAnimation` まで載せると +37,556 B／`motion` 本体を素で使うと +54,242 B |
| 実装難度 | 低。`transform: translateX()` + `transition` を2枚のパネルに掛けるだけ。手本が `tweb/src/scss/partials/pages/_chats.scss`（`transition: transform var(--tabs-transition)`, 既定 `.2s ease-in-out`）と `telegram-tt/src/components/ui/Transition.scss`（`animation: slide-in var(--slide-transition)`） | 中。`flushSync` が必須（Chrome 公式「the key here is `flushSync`」）、`BrowserRouter` の `startTransition` 包みと噛む、`types` で進む/戻るを出し分ける、`SKIP_TIMEOUT` 相当の保険がいる。手本が `telegram-tt/src/hooks/animations/useViewTransition.ts`（166行）にそのまま有る | 中。`AnimatePresence` は「Direct children must each have a unique `key` prop」が必須で、`<Routes>` と組むと `location` を key にする定型が要る。`LazyMotion` を使うなら `motion.div` ではなく `m.div` に統一する規律も要る |
| 対応ブラウザ | 全部 | **iOS Safari 18.0+ / Chrome for Android 159+**（caniuse 表示値、global 93.33%）。非対応は素通しフォールバック | 全部 |
| リスク | 2枚を同時に DOM に置く必要があり、詳細を閉じた後いつ unmount するかを自分で管理（Ionic が `ion-router-outlet` でやっていること） | 「DOM 更新が同期」の要求と React 18 の並行レンダリングが衝突しうる。react-router の `viewTransition` は**今の構成では使えない**ので全部自前 | 依存が1つ増える。`framer-motion`/`motion` は同一中身の別名で、どちらを入れるか決める必要 |
| 既存実装での採用例 | Telegram Web K（本番・スマホ）、Telegram Web A（本番・スマホ）、Framework7 | Telegram Web A（プロフィール/右カラム等の**部分的**な用途。メインの一覧↔チャットは CSS スライドのまま） | （今回の調査では、チャット系の本番 OSS で AnimatePresence を画面遷移に使っている例は見つからず） |

**推奨: 案1（素の CSS transform）。** 理由は数値で3点:

1. **追加バイト 0 に対し、案3 は最小構成でも +9.45 kB gzip**。受信箱の 429 対策（PR #6098）で通信量に敏感になっている現状で、見た目の演出に 9.45 kB を払う理由が弱い。
2. **本番で動いている公式2実装（Telegram Web A / K）が、スマホの一覧↔詳細をまさに CSS transform でやっている**。定数まで公開されている（Web A: 既定 `300ms cubic-bezier(0.25, 1, 0.5, 1)` / iOS `450ms cubic-bezier(0.25, 1, 0.5, 1)` / Android `350ms cubic-bezier(0.16, 1, 0.3, 1)`。Web K: `.2s ease-in-out`、JS 側の待ち時間は `(mediaSizes.isMobile ? 250 : 200) + 100` ms）。**再発明ではなく写経で済む。**
3. **案2 は「今の構成では react-router の支援が一切受けられない」**ことを中身で確認済み（C-3 の4点）。自前で `flushSync` + `types` + スキップ保険まで書くなら、得られるのは「クロスフェード自動」程度で、横スライドは結局 CSS を書く。iOS 18 未満が切り捨てになる点も含め、費用対効果が案1に劣る。

案2 を選ぶ価値があるのは「一覧の行と詳細のヘッダーを**同じ要素として繋げて飛ばす**（shared element）」をやりたい場合だけ。その時は Telegram Web A の `useViewTransition.ts` を型（`VTT_*_EXPAND` / `_COLLAPSE`）ごと写すのが最短。

補足（部品を1つだけ入れるなら）: 「指に追従して途中で止まる」までやりたくなった場合だけ `@use-gesture/react` の `useDrag`（実測 **6,902 B gzip**）が候補。ただし **npm 公開が 2024-03-21 で約2年9か月更新なし**、かつ公式ドキュメントは iOS の端戻りについて何も解決しないと明記（=エッジは結局 OS に譲る）。`react-swipeable`（1,458 B gzip）は「離した後に方向が分かる」だけで追従アニメはできないため、今回の用途には不足。`swiper` と `vaul` は用途違い（前者はカルーセル、後者は縦ドロワーかつ**作者が unmaintained を宣言**）。

---

## E. 確認できなかったこと

1. **bundlephobia / packagephobia の「表示値」そのもの**。両サイトとも API が Bot 対策ページ（Cloudflare "Just a moment..." / "Vercel Security Checkpoint"）を返し、数値が取れなかった。本書のサイズは**すべて自前実測**（B-1 に方法を明記）。公式サイトの表示値とは一致しない可能性がある。
2. **motion.dev 公式の「5kb / 33kb」と我々の実測（9.45 kB / 54.2 kB gzip）の差の原因**。公式が min か gzip か brotli か、どの import を含むか、React を含むかが明記されておらず、条件を揃えられなかった。
3. **GitHub の star 数は API の `stargazers_count`（生値）を採用**。各リポジトリの「最終コミット日」は API の `pushed_at`（最後の push 日時）であり、README 画面に表示される最新コミットの日付そのものではない。
4. **iOS の端スワイプを `{passive:false}` の `touchstart` + `preventDefault()` で本当に抑止できるか**。検索で肯定・否定の両主張が出たが、どちらも出典が個人リポジトリの Issue/PR で、WebKit 公式・MDN での裏取りができなかった。**実機 Safari で測らないと断定できない**（Ionic 公式 Issue #22299 は「止められない」側の一次情報）。
5. **`nxtexe/react-motion-router` の実装ファイル名**（ジェスチャー戻るの該当箇所）。リポジトリにライセンスファイルが無く、npm が 2023-09-25 で止まり週次DL 293 のため、これ以上掘らなかった。
6. **`joel-jaimon/whatsapp-clone` の `App.tsx`**。raw 取得に失敗（ブランチ名違いの可能性）。ただし 2021-11 で更新停止・ライセンス無しのため追わなかった。
7. **`@ionic/react` を採用した場合の実バンドル増加量**。Ionic は Stencil のランタイム遅延読み込みで部品を後から取るため、esbuild での静的計測が実態を表さず、計測を見送った。
8. **Telegram Web A（telegram-tt）のメイン一覧↔チャットが、どのファイルでスマホ時のカラム切替をしているか**。`Transition.tsx` / `Transition.scss` / `_variables.scss` のスライド定義までは特定したが、呼び出し側（`LeftColumn`/`MiddleColumn` 周辺）のファイル特定までは行っていない。
9. **`tweb` のスマホ時のカラム移動量（translateX の具体値）**。`_chats.scss` の `transition: transform var(--tabs-transition)` と `--tabs-transition: .2s ease-in-out`（`base.scss:78`）は確認したが、`translate` の値本体は `_leftSidebar.scss` 等の未取得ファイルにある。
