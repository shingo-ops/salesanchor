<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ（ゲートが実在確認する）。
     このPRに含まれないファイル・リポジトリ外のパスはバッククォートを付けない。
     守り手: はファイルパスか「人手で守る」のみ -->
# recon — スマホの画面遷移を履歴ベースにする（便1）

**仕事名**: mobile-history-back
**日付**: 2027-01-02
**対象ADR**: ADR-1104（関連: ADR-137・ADR-140・ADR-1089）
**担当**: architect

---

## 調べた問い

PO の問い「スマホとタブレットでセールスアンカーを操作するとき、スワイプで画面を戻す機能は実現できるか」に対し、**いま払っても戻らないのは何が原因か**を現物で特定する。

---

## file:line 引用表

> 行番号は本PRの最終 HEAD 時点のもの。**書いたあとに機械で全件照合している**（独立審査4回目の指摘 R1：当初5件がずれていた）。

| 引用先 `path:line` | 確認内容 |
|-------------------|---------|
| `frontend/src/pages/inbox/useInboxState.ts:274` | 会話の選択は `selectedLeadId` という局所 state で持つ。初期値は初回描画時の URL から作る（`:236` で読む） |
| `frontend/src/pages/inbox/useInboxState.ts:736` | 会話を開くときの URL 書き込み（`selectLead` は `:703`）。**変更前は `{ replace: true }`＝履歴を残さない指定**だった。本PRで `historyLayer.open(leadId)` に変更 |
| `frontend/src/pages/inbox/useInboxState.ts:740` | 一覧へ戻す `backToList`。**変更前も `{ replace: true }`** で、戻るの履歴を作っていなかった（本PRで `:751` の `historyLayer.close()` に変更） |
| `frontend/src/pages/inbox/useInboxState.ts:763` | 絞り込みを変えたときに選択を解く URL 書き込み（`onPageFilterChange`。`replace: true` のまま）。本便では触らない。ここがカルテを畳まない非対称は design.md の「便1.5 への宿題」N5 に記録した |
| `frontend/src/pages/inbox/InboxThreadHeaderMobile.tsx:130` | スマホの会話ヘッダーに可視の「←」ボタンが既にある（`aria-label` は `inbox.backToList`）。WCAG 2.5.1 の代替手段として残す対象 |
| `frontend/src/App.tsx:158` | `ShellSwitch` が `useIsMobile()` の結果で `MobileShell` / `DesktopShell` を DOM ごと切り替える（ADR-137） |
| `frontend/src/hooks/useIsMobile.ts:18` | 切替の判定は `window.matchMedia` による。CSS の `@media` と同じ切替点 |
| `frontend/src/constants/breakpoints.ts:19` | 切替点は `MOBILE_MAX: 767`。**768px 以上（タブレット含む）は DesktopShell** |
| `frontend/public/manifest.webmanifest:1` | 本番はホーム画面アプリとして配布（`"display":"standalone"`）。standalone では戻るボタンもアドレスバーも無い |
| `frontend/src/pages/inventory/InventoryPage.tsx:127` | 在庫表の詳細は `drawerRow` という局所 state のみで、URL にも履歴にも出ない（便1.5 の対象） |
| `frontend/vitest.unit.config.ts:34` | 単体試験の設定。`include: ['src/**/*.test.{ts,tsx}']` が対象 |
| `frontend/playwright.config.ts:118` | 画面検査の設定。`tests-e2e` 直下は `testIgnore: /visual-language\/.*\.spec\.ts/` の構成上、スマホ幅の検査は `visual-language/` 配下に置く必要がある |
| `docs/adr/ADR-140-mobile-nav-bottom-tabs.md:1` | スマホのナビは下部タブバー。会話を開いている間は隠れる仕様（戻ったら再表示されることを受け入れ基準 A8 に置いた） |

---

## grep で確認した「無いこと」

「無いこと」の確認は、外部の失敗事例（`docs/handoff/mobile-history-back/evidence-failure.md`）で判明した地雷に当たるかどうかの判定に使った。

| 何を探したか | 結果 | 意味 |
|---|---|---|
| `frontend/src/` 内の `ScrollRestoration` / `scrollRestoration` | **0 件** | 最大の地雷（iOS のスワイプ戻し中のプレビューが真っ白になる。nuxt/nuxt#27282 が約2年8か月未解決、withastro/astro#16058 は not planned）に**現状は該当しない**。本便でも追加しない（受け入れ基準 A9） |
| `frontend/src/` 内の `popstate` | **0 件** | 既存の履歴ハンドラは存在しない。本便が最初の1つになるので、他所との競合は考えなくてよい |
| `frontend/src/` 内の `CloseWatcher` | **0 件** | オーバーレイの閉じ操作は履歴と無関係。便1.5 で検討する余地がある |
| ジェスチャー系ライブラリ（`@use-gesture` / `hammerjs` / `swiper` / `react-swipeable`） | **0 件**（`frontend/package.json` に無し） | 自前のスワイプ検出は現状ゼロ。本便でも増やさない |
| `overscroll-behavior` | 覆い・シェル系の CSS に複数あり（例: `frontend/src/mobile-shell.css:52`） | 横方向は Safari 未対応（WebKit Bug 240183・2022-05 から NEW のまま）。横スクロール領域と OS の戻るの競合は対策不能として記録のみ |

---

## 外部の一次情報（自分で URL を開いて確認した数値）

数値の全文と出典は `docs/handoff/mobile-history-back/evidence-success.md`・`docs/handoff/mobile-history-back/evidence-failure.md`・`docs/handoff/mobile-history-back/evidence-parts.md`。ここでは判断を変えた4点だけ。

| # | 確認内容 | 出典で確認した原文 |
|---|---|---|
| 1 | 戻るはモバイルの主要操作 | 「1 in 10 navigations on desktop and 1 in 5 on mobile are either back or forward」（web.dev/articles/bfcache） |
| 2 | 戻るの期待を裏切ると離脱する | 「59% of e-commerce sites gets at least one of these 4 user expectations wrong」。内訳はオーバーレイ 37%・絞り込み/並べ替え 27%。違反は「the direct cause of abandonment」（Baymard Institute） |
| 3 | iOS のスワイプ戻るは JS から止められない | 「The main way they know of disabling this gesture is at the webview level via `-[WKWebView setAllowsBackForwardNavigationGestures:]`」（ionic-team/ionic-framework#22299・2020-10-12 から Open・コメント31件） |
| 4 | 戻るボタンでの試験では壊れを見逃す | 「The intervention only impacts the browser back/forward buttons and not the `history.back()/forward()` APIs.」（Chromium docs/history_manipulation_intervention.md）＝**画面内の「←」で試しても Chromium の履歴スキップは再現しない** |

---

## 不明点リスト

| # | 不明点 | 解消方法 | 状態 |
|---|-------|---------|------|
| 1 | 会話を開いたとき履歴が積まれているか | `frontend/src/pages/inbox/useInboxState.ts` の URL 書き込みを現物で確認 | ✅ 解消済み（`replace: true`＝積まれていない） |
| 2 | 戻ったとき state が URL に追従するか | 同ファイルに URL→state の同期処理があるか確認 | ✅ 解消済み（同期は存在しない。`:274` の初期値のみ） |
| 3 | 本番がホーム画面アプリ（standalone）か | 本番 URL の manifest を直接取得して `display` を確認。リポジトリ側は `frontend/public/manifest.webmanifest:1` | ✅ 解消済み（standalone） |
| 4 | タブレットは一覧と詳細が同時に見えるか | `frontend/src/App.tsx:158` と `frontend/src/constants/breakpoints.ts:19` | ✅ 解消済み（768px 以上は DesktopShell＝横並び。「戻る先」が無いので便1の対象外、便1.5 の重なる画面で扱う） |
| 5 | 自前のスワイプ検出を足す必要があるか | iOS で OS のジェスチャーを無効化できるかを一次情報で確認 | ✅ 解消済み（無効化不可＝足すと二重反応。足さない） |
| 6 | 便2（横に滑るアニメーション）で react-router の View Transitions 支援が使えるか | 手元の `frontend/node_modules/react-router` を読んで確認 | ✅ 解消済み（`useNavigate()` は Data Router でないとき `useNavigateUnstable()` に落ち、`useViewTransitionState` は `RouterProvider` 外で例外。**`<BrowserRouter>` 構成では支援を受けられない**。便2 は素の CSS transform で行う） |
| 7 | スマホ実機で「直す前は戻らない」ことの実測 | Android 実機（SC-51G）で本番反映の前後を同手順で記録 | ⏳ 本番反映後に実施（受け入れ基準 A2）。コード上の原因は #1・#2 で確定済み |

**未解決ゼロ確認**: #1〜#6 は解消済み。#7 は本番反映後にしか測れない性質のもので、設計判断には影響しない（原因はコードで確定しているため）。

---

## 補足

- 本便は**スマホ幅（≤767px）の受信箱のみ**が対象。PC・タブレットは挙動を変えない。
- 便1.5（在庫表の詳細ドロワー・タブレットのカルテパネル）は、Baymard の内訳（オーバーレイ 37%・絞り込み 27%）が名指しする箇所なので優先度が高い。ただしオーバーレイを `pushState` で閉じる設計には構造的欠陥が報告されている（WICG/close-watcher）ため、同じやり方をそのまま広げない。
