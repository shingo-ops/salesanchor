# 成功事例（swipe-back / 履歴ベース遷移・ページ遷移アニメーション）

> **この文書のルール**
> - ここに書いた数値は、すべて「出典URLを実際に開いて本文に書かれていたもの」だけです。推計・体感・伝聞は書いていません。
> - 検索結果のスニペットには本文に存在しない数値が混ざっていました（例: Yahoo! JAPAN News の「page views +13%」、NN/g の「thumb zone 96%」）。**本文で確認できなかったものは採用していません**。末尾の「数値が取れなかった論点」に理由を書きました。
> - 調査日: 2027-01-02

---

## 前提となる「土台の数字」（事例ではなく業界の一次データ）

| 項目 | 数値 | 出典 |
|---|---|---|
| Chrome で「戻る/進む」が全ナビゲーションに占める割合 | デスクトップ **10回に1回**、モバイル **5回に1回** | [web.dev/articles/bfcache](https://web.dev/articles/bfcache) 「1 in 10 navigations on desktop and 1 in 5 on mobile are either back or forward」（Philip Walton, Barry Pollard／2023-05-25 公開・2026-10-16 更新） |
| Ray-Ban 実測での「戻る/進む」の割合 | 自社トラフィックの **最大 40%** | [web.dev/case-studies/rayban-speculation-rules](https://web.dev/case-studies/rayban-speculation-rules) 「Back/forward navigation accounted for up to 40% of traffic」 |
| EC サイトが「戻る」の期待を1つ以上裏切っている割合 | **59%** | [baymard.com/blog/back-button-expectations](https://baymard.com/blog/back-button-expectations) |
| cross-document View Transitions の利用規模 | Chrome Platform Status で **約 10.782% of page loads**（Baseline Newly Available: 2026-12-08） | [web-platform-dx.github.io/.../cross-document-view-transitions/](https://web-platform-dx.github.io/web-features-explorer/features/cross-document-view-transitions/) |

**この土台が意味すること（出典の記述の範囲内）**: 「戻る」はモバイルで5回に1回使われる主要導線であり（Chrome 実測）、その体験を速く・滑らかにした企業が下表の成果を報告しています。

---

## サマリ表

| # | 組織 | 何をしたか | 数値で出た成果 | 出典 |
|---|---|---|---|---|
| 1 | Yahoo! JAPAN News | bfcache（戻る/進むの即時復元）を有効化＝`unload`撤去＋`Cache-Control: no-store`→`no-cache` | 広告収益 **+9%**（モバイル）／PV **+2.26%**（モバイル）／bfcache ヒット率 **0.04%→54.07%**／戻り表示 **3.3秒→0.3秒** | [web.dev](https://web.dev/case-studies/yahoo-japan-news-bfcache) |
| 2 | The Times of India | bfcache ＋ Speculation Rules（prefetch/prerender） | 広告収益 **+38%**／CTR **+242%**／CPM **+185%**／ビューアビリティ **+12%**／戻り時 CLS **-90%**・TTFB **-80%**・LCP **43〜45%改善** | [web.dev](https://web.dev/case-studies/times-of-india-bfcache-speculation-rules) |
| 3 | Ray-Ban（EssilorLuxottica） | Speculation Rules の prerender ＋ bfcache 対応（MPA） | CVR **+101.47%**（モバイル）／**+156.16%**（デスクトップ）／離脱率 **-13.25%**／セッションあたりPV **+51.95%**／bfcache ヒット率 **0.02%→72.90%** | [web.dev](https://web.dev/case-studies/rayban-speculation-rules) |
| 4 | Monrif（伊・新聞3紙） | Speculation Rules prerender（`eagerness: moderate`）＋ bfcache 対応 | エンゲージメント **+8.9% / +6.7% / +5.3%**（3紙）／LCP **-17.9% / -17.1% / -15.0%** | [web.dev](https://web.dev/case-studies/monrif-cwv) |
| 5 | redBus | View Transitions でページ間遷移を滑らかに ＋ INP 改善 | 売上 **+7%**（※両施策の合算として記載）／INP **72%改善**（局所） | [Chrome blog](https://developer.chrome.com/blog/view-transitions-case-studies) / [web.dev](https://web.dev/case-studies/redbus-inp) |
| 6 | Nikkei（日本経済新聞） | MPA型 PWA ＋ `<link rel=prefetch>` を動的挿入して次ページ先読み | セッションあたりPV **2倍**／有料会員転換 **+58%**／DAU **+49%**／オーガニック流入 **2.3倍**／prefetch で **75% 高速化** | [web.dev](https://web.dev/case-studies/nikkei) |
| 7 | Twitter Lite | PWA 化（アプリシェル＋Service Worker＋ホーム画面追加） | セッションあたりPV **+65%**／直帰率 **-20%**／ツイート送信 **+75%** | [web.dev](https://web.dev/case-studies/twitter) |
| 8 | QuintoAndar | Next.js 移行（自動コード分割＋リンク prefetch）＋画像/CLS最適化 | セッションあたりPV **+87%**／直帰率 **-46%**／CVR **+5%**／滞在時間 **+49%** | [web.dev](https://web.dev/case-studies/quintoandar) |
| 9 | Flipkart（Flipkart Lite） | PWA 化＋オフライン閲覧＋ホーム画面追加 | 滞在時間 **70秒→3.5分（3倍）**／再訪率 **+40%**／A2HS経由のCVR **+70%** | [web.dev](https://web.dev/case-studies/flipkart) |
| 10 | CyberAgent（Ameba / Ameba News） | MPA/SPA の View Transitions（一覧↔詳細、ヒーロー画像の要素遷移） | **数値なし**（定性のみ） | [Chrome blog](https://developer.chrome.com/blog/view-transitions-case-studies) |
| 11 | Nykaa / PolicyBazaar / Tokopedia | View Transitions（PDP↔PLP、見積り前導線、サムネ切替） | **数値なし**（定性のみ） | [Chrome blog](https://developer.chrome.com/blog/view-transitions-case-studies) / [Chrome blog](https://developer.chrome.com/blog/css-ui-ecommerce-vt) |
| 12 | 令和トラベル | Next.js App Router で `document.startViewTransition()` をラップした `useViewTransitionRouter` ＋ `view-transition-name` | **数値なし**（定性のみ） | [令和トラベル Engineering Blog](https://engineering.reiwatravel.co.jp/blog/view-transitions-api-20240926) |
| 13 | Baymard Institute（調査） | EC サイトの「戻る」期待の大規模ユーザビリティ調査 | **59%** のサイトが期待を1つ以上裏切る／オーバーレイ **37%**／絞り込み・並べ替え **27%**／モバイル商品ページでサブページ利用 **26%** | [Baymard](https://baymard.com/blog/back-button-expectations) / [Baymard](https://baymard.com/blog/avoid-using-subpages) |
| 14 | Nielsen Norman Group（調査） | モバイルのタスク成功率／オーバーレイ閉じ操作の観察 | 成功率 モバイルサイト **64%** / フルサイト **58%** / アプリ **76%** / デスクトップ **84%**（n=105）／オーバーレイ調査は **n=8** | [NN/g](https://www.nngroup.com/articles/mobile-usability-2nd-study/) / [NN/g](https://www.nngroup.com/articles/accidental-overlay-dismissal/) |

---

# 事例ごとの 5W2H

## 事例1. Yahoo! JAPAN News — bfcache で「戻る」を即時化

- **When（いつ）**: A/B テストは2週間。記事は web.dev 掲載（公開日の明記は取得できず／著者に Yuriko Hirota の関与が LinkedIn 投稿で確認できる）
- **Where（どこで/どの面）**: Yahoo! JAPAN News のモバイルウェブおよびデスクトップウェブ（MPA）
- **Who（誰が/誰に）**: Yahoo! JAPAN News 開発チーム。ユーザー規模の数値は**出典に記載なし**
- **What（何を）**: bfcache（back/forward cache）を有効化するためのブロッカー除去。具体的には ①`unload` ハンドラを `pagehide` に置換 ②レスポンスヘッダ `Cache-Control: no-store` を `no-cache` に変更
- **Why（なぜ）**: ニュース閲覧は「記事を読む→一覧に戻る→次の記事」という**戻る操作が主導線**。戻るたびに再読込が起き、スクロール位置も失われていた
- **How（どうやって）**: 交通量の多い URL パスに限定して適用し、2週間の A/B テストで効果測定
- **How much（どれだけ）**:
  - ① 効果: 広告収益 **+9%**（モバイル、bfcache 適用ページ vs 非適用）／デスクトップ **+0.6%**。PV **+2.26%**（モバイル）／**+0.65%**（デスクトップ）。bfcache ヒット率 モバイル **0.04% → 54.07%（+54.03ポイント）**、デスクトップ **0.02% → 47.30%**。戻り操作の所要時間 **3.3秒 → 0.3秒**
  - ② コスト: 工数・期間の数値は**出典に記載なし**（変更内容はヘッダ1行とイベント置換のみ）
- **出典**: https://web.dev/case-studies/yahoo-japan-news-bfcache
  - 原文引用: 「pages that use bfcache had a **9% increase in ads revenue**」／「A/B test for two weeks」

---

## 事例2. The Times of India — bfcache ＋ Speculation Rules で前後ナビを両方高速化

- **When（いつ）**: 計測の比較期間は **2025年4〜6月（ベースライン）vs 2025年12月〜2026年2月（施策後）**。記事公開 **2026-12-04**
- **Where（どこで/どの面）**: timesofindia.com（ニュース MPA、モバイル／デスクトップ）
- **Who（誰が/誰に）**: Danish Sahni, Saurabh Rajpal, Arpit Vishwakarma（著者）。ユーザー規模の数値は**出典に記載なし**
- **What（何を）**: ①bfcache 対応（戻る＝DOM のメモリスナップショットから復元）②`<script type="speculationrules">` を JS で動的注入し、ホーム上部のリンクのみ prefetch/prerender
- **Why（なぜ）**: 記事→一覧→記事の往復で毎回フルロードが発生し、広告の表示機会とレイアウト安定性を損なっていた
- **How（どうやって）**: Speculation Rules はホームページ最上部セクションに限定注入（全リンクに出さない）。ラボ計測は**各構成を7回連続実行して平均**
- **How much（どれだけ）**:
  - ① 効果: 広告収益 **+38%**／CTR **+242%**／CPM **+185%**／広告ビューアビリティ **+12%**。戻るナビ（bfcache）で CLS **-90%**、TTFB **-80%**、LCP **43〜45%改善**。進むナビ（Speculation Rules）で TTFB **-93%**、LCP **31〜33%改善**
  - ② コスト: 工数・バンドル増の数値は**出典に記載なし**
- **注意**: ビジネス指標は前後期間比較として記載されており、A/B テストである旨の明記は見つかりませんでした（ラボ計測のみ「7回実行」と明記）。因果の強さはこの点を割り引いて読む必要があります。
- **出典**: https://web.dev/case-studies/times-of-india-bfcache-speculation-rules
  - 原文引用: 「Instead of unloading a page when a user navigates away, the browser now pauses JavaScript and stores a complete in-memory snapshot of the DOM.」／「Each test configuration was run seven consecutive times.」

---

## 事例3. Ray-Ban（EssilorLuxottica）— 「戻る/進むが全体の最大40%」を起点にした投資

- **When（いつ）**: 公開 **2025-01-28**
- **Where（どこで/どの面）**: ray-ban.com の PLP（一覧）と PDP（詳細）、MPA 構成。モバイル／デスクトップ両方
- **Who（誰が/誰に）**: Daniele Merola, Giorgio Pellegrino, Hadyan Andika（著者）。規模は **年間 8,000万ユニークビジター**
- **What（何を）**: ①Speculation Rules API による prerender（デスクトップ＝商品タイルの hover で `moderate`、モバイル＝先頭4タイルに `immediate`）②bfcache 適格化（Permissions-Policy ヘッダ、`pagehide` での接続クローズ、不要な `Cache-Control: no-store` の撤廃）
- **Why（なぜ）**: 「**戻る/進むナビゲーションが自社トラフィックの最大40%**」を占めており、その復元が遅かった
- **How（どうやって）**: デバイス別に eagerness を出し分け、A/B テストで効果検証（Chrome 系ブラウザ対象）
- **How much（どれだけ）**:
  - ① 効果: CVR **+101.47%（モバイル）**／**+156.16%（デスクトップ）**。離脱率 **-13.25%（モバイル）**／**-13.18%（デスクトップ）**。セッションあたりページ数 **+51.95%（モバイル）**／**+65.30%（デスクトップ）**。LCP モバイル **4.69s → 2.66s（-43.28%）**、デスクトップ **3.03s → 1.74s（-42.57%）**。bfcache ヒット率 **0.02% → 72.90%**。INP **521ms → 395ms（-24.18%）**、CLS **0.46 → 0.08（-82.61%）**。prerender 発火率 モバイル **29%**／デスクトップ **50%**
  - ② コスト: 工数・期間の数値は**出典に記載なし**
- **出典**: https://web.dev/case-studies/rayban-speculation-rules
  - 原文引用: 「Back/forward navigation accounted for up to 40% of traffic」／「80 million unique visitors annually」

---

## 事例4. Monrif（Il Resto del Carlino / Il Giorno / La Nazione）— prerender ＋ bfcache

- **When（いつ）**: 施策は **2025年初頭**開始、効果計測は **2025年3〜6月**。記事公開 **2025-12-09**
- **Where（どこで/どの面）**: イタリアの新聞3紙のウェブ（デスクトップ／モバイル全ドメイン）
- **Who（誰が/誰に）**: Fabrizio Guerra, Gianni Onnis（著者）。ユーザー規模の数値は**出典に記載なし**
- **What（何を）**: Speculation Rules API の prerender を `"eagerness": "moderate"` で全ドメインに適用。`nofollow` リンクと `.no-prerender` クラスはセレクタで除外。あわせて bfcache 対応（`unload` リスナ削除→`pagehide`、`Permissions-Policy` ヘッダ、不要な `Cache-Control: no-store` 回避）
- **Why（なぜ）**: LCP 改善とナビゲーション遅延の削減
- **How（どうやって）**: 段階投入（3紙に順次）。prerender 発火のピークと性能改善の「時間的相関（temporal correlation）」で効果を確認
- **How much（どれだけ）**:
  - ① 効果: エンゲージメント **+8.9%**（Il Resto del Carlino）／**+6.7%**（Il Giorno）／**+5.3%**（La Nazione）。LCP **2419ms→1998ms（-433ms, -17.9%）**／**2379ms→2068ms（-407ms, -17.1%）**／**2333ms→2140ms（-350ms, -15.0%）**。広告ビューアビリティ デスクトップ **76.1%（通常）→84.1%（prerender）= +10.4%**、モバイル **66.6%→78.0% = +17.1%**。prerender 発生率 デスクトップ **13.9% of views**／モバイル **2.9%**
  - ② コスト: 工数・期間の数値は**出典に記載なし**
- **出典**: https://web.dev/case-studies/monrif-cwv
  - 原文引用: 「−433ms (−17.9%)」／「13.9% of web (desktop) views」

---

## 事例5. redBus — View Transitions でページ間遷移を滑らかに

- **When（いつ）**: 公開日は**出典に記載なし**（Chrome blog「Seamless navigation made possible with view transitions」, 著者 Yuriko Hirota / Saurabh Rajpal）
- **Where（どこで/どの面）**: redbus.in のバス予約ファネル（在庫一覧→決済）およびセルフヘルプ画面。SPA と MPA の混在、React と EJS
- **Who（誰が/誰に）**: redBus 開発チーム。ユーザー規模の数値は**出典に記載なし**
- **What（何を）**: ページ間ナビゲーションに View Transitions を適用（ログイン/サインインモーダルのフェード＋スライドを含む）
- **Why（なぜ）**: 「View Transition API 以前は、この種のアニメーションを自社のウェブ資産に実装するのが難しかった」
- **How（どうやって）**: `startViewTransition` を利用。INP 改善（結果取得を30件→10件に削減、reducer 最適化）と**同時期に**実施
- **How much（どれだけ）**:
  - ① 効果: **売上 +7%**。ただし原文は「view transitions を **INP 改善の取り組みとあわせて** 実施した結果 7% の売上増」であり、**View Transitions 単独の寄与は切り分けられていません**。INP 側の事例記事では同じ「約7%」が INP 改善の成果として記載され、INP は局所的に **72% 改善**、取得件数削減で **870〜900ms → 350〜370ms**
  - ② コスト: 工数・バンドル増の数値は**出典に記載なし**
- **出典**:
  - https://developer.chrome.com/blog/view-transitions-case-studies 原文引用: 「redBus chose to implement view transitions along with INP improvement efforts across their site, which led to 7% more sales」
  - https://web.dev/case-studies/redbus-inp 原文引用: 「By reducing fetches from 30 to 10 results, a reduction in INP ranges at 870 to 900 down to 350 to 370 were observed.」
  - https://developer.chrome.com/blog/css-ui-ecommerce-vt 原文引用: 「Prior to the View Transition API, implementing these animations on our web assets was challenging.」

---

## 事例6. Nikkei（日本経済新聞）— MPA型 PWA ＋ 次ページ先読み

- **When（いつ）**: 公開日は**出典に記載なし**。開発期間は「**フロントエンド中核エンジニア5名 × 1年**」
- **Where（どこで/どの面）**: 日経のモバイルウェブ（MPA型 PWA、Vanilla JavaScript）
- **Who（誰が/誰に）**: Nikkei フロントエンドチーム。ユーザー規模の数値は**出典に記載なし**
- **What（何を）**: ①MPA（マルチページアプリ）として再構築＝「フロントエンドの複雑さを下げる」②`<link rel=prefetch>` を `<head>` に動的追加し、**ユーザーがクリックする前に次ページを先読み** ③Service Worker の cache-first で中核リソースと主要記事を Cache Storage に保持
- **Why（なぜ）**: 「一貫してインタラクティブになるまで約20秒」かかっていた
- **How（どうやって）**: JS を Vanilla へ書き直し＋ルート単位のチャンク分割
- **How much（どれだけ）**:
  - ① 効果: セッションあたりPV **2倍**／有料購読転換 **+58%**／DAU **+49%**／オーガニック流入 **2.3倍**。Speed Index **2倍改善**、TTI **14秒短縮**、prefetch による **75% 高速化**、Lighthouse スコア **23 → 82**
  - ② コスト: **エンジニア5名・1年**。JS バンドル **300KB超 → 60KB（-80%）**
- **出典**: https://web.dev/case-studies/nikkei
  - 原文引用: 「Nikkei dynamically adds `<link rel=prefetch>` to the `<head>` and pre-fetches the next page before the user actually clicks.」／「Five core front-end engineers worked for a year」

---

## 事例7. Twitter Lite — PWA のアプリシェル型ナビゲーション

- **When（いつ）**: **2017年4月**にモバイルウェブの既定体験に
- **Where（どこで/どの面）**: mobile.twitter.com（PWA、Android/その他モバイルウェブ）
- **Who（誰が/誰に）**: Twitter。規模として「**1日25万のユニークユーザーがホーム画面から1日平均4回起動**」「**1日1,000万件超のプッシュ通知**」
- **What（何を）**: アプリシェル＋Service Worker によるオフライン対応、ホーム画面追加プロンプト、HTML ストリーミングによる段階表示、データセーバー
- **Why（なぜ）**: 低速回線・低容量端末でネイティブアプリ相当の体験を出すため
- **How（どうやって）**: Service Worker を「オフラインページ→静的リソース→アプリシェル」と**段階的に**拡張
- **How much（どれだけ）**:
  - ① 効果: セッションあたりページ数 **+65%**／ツイート送信 **+75%**／直帰率 **-20%**。3G で初回 **5秒未満**、再訪起動 **3秒未満**、TTI の99パーセンタイル **-50%**、平均ロード時間 **-30%**
  - ② コスト: 工数の数値は**出典に記載なし**。配信サイズは **600KB（ネイティブ Android アプリの 23.5MB に対して）**
- **出典**: https://web.dev/case-studies/twitter
  - 原文引用: 「65% increase in pages per session」／「20% decrease in bounce rate」

---

## 事例8. QuintoAndar — Next.js の自動 prefetch でセッションあたりPV +87%

- **When（いつ）**: 公開日は**出典に記載なし**
- **Where（どこで/どの面）**: quintoandar.com.br（不動産、モバイル中心）
- **Who（誰が/誰に）**: QuintoAndar エンジニアリングチーム。ユーザー規模の数値は**出典に記載なし**
- **What（何を）**: 独自 SSR から **Next.js へ移行**し、「automatic code splitting and prefetching」を標準で獲得。加えて未使用トラッキング削除、Brotli、画像最適化、CLS 対策
- **Why（なぜ）**: ページ性能がコンバージョンと回遊を制約していた
- **How（どうやって）**: **3フェーズの段階投入**＋SpeedCurve / Instana で本番監視
- **How much（どれだけ）**:
  - ① 効果: セッションあたりページ数 **+87%**／直帰率 **-46%**（有料検索流入では **-59%**）／滞在時間 **+49%**／検証フェーズで CVR **+5%**。LCP **2.41s→1.48s（-39%）**、TTI **12.16s→7.48s（-39%）**、CLS **0.0402→0.0093（-77%）**。フィールドで LCP **-26%**、FID **-72%**
  - ② コスト: 工数の数値は**出典に記載なし**。Brotli により **-24%**（CDN のみの圧縮比）
- **出典**: https://web.dev/case-studies/quintoandar
  - 原文引用: 「87% increase in pages per session」／「46% reduction in bounce rate」

---

## 事例9. Flipkart（Flipkart Lite）— PWA 化と滞在時間3倍

- **When（いつ）**: 公開日は**出典に記載なし**（Flipkart Lite は2015年発表のもの）
- **Where（どこで/どの面）**: flipkart.com のモバイルウェブ（PWA）
- **Who（誰が/誰に）**: Flipkart。規模として「**Flipkart Lite 利用者の63%が2G回線から到達**」「**全訪問の60%がホーム画面アイコン起動**」
- **What（何を）**: Service Worker によるオフライン閲覧（カテゴリ・過去検索・商品ページ）、2タップのホーム画面追加、回遊しやすいナビゲーション
- **Why（なぜ）**: 低速回線環境でネイティブアプリ級の体験を提供し、アプリ未インストール層を取り込むため
- **How（どうやって）**: 出典に段階投入の記載なし
- **How much（どれだけ）**:
  - ① 効果: 滞在時間 **70秒 → 3.5分（3倍）**／再エンゲージメント率 **+40%**／ホーム画面追加経由のCVR **+70%**／データ使用量 **1/3**
  - ② コスト: 工数・期間の数値は**出典に記載なし**
- **出典**: https://web.dev/case-studies/flipkart
  - 原文引用: 「Users time on site with Flipkart lite vs. previous mobile experience: 3.5 minutes vs 70 seconds.」

---

## 事例10. CyberAgent（Ameba / Ameba News）— View Transitions を本番で採用（数値なし）

- **When（いつ）**: 公開日は**出典に記載なし**
- **Where（どこで/どの面）**: Ameba ブログ（一覧↔詳細）、Ameba News（ニュースカテゴリ切替・記事詳細の展開）。**Next.js の SPA**
- **Who（誰が/誰に）**: CyberAgent Ameba 事業のテックリード Kazunari Hara 氏ほか。ユーザー規模の数値は**出典に記載なし**
- **What（何を）**: 一覧→詳細の遷移と、ヒーロー画像の要素間トランジション（shared element 的な遷移）
- **Why（なぜ）**: ブランド体験をタッチポイント横断で表現し、アニメーションをライブラリ依存から標準ブラウザ機能へ移すため
- **How（どうやって）**: Next.js SPA 上で View Transitions を適用
- **How much（どれだけ）**:
  - ① 効果: **数値なし**。定性的に「ブラウザ標準機能としてアニメーションを追加できるため、ライブラリ依存の方式より実装・保守が容易」「ブランド訴求に効く」と報告
  - ② コスト: 数値なし（ただし「ライブラリ依存のコードを減らせた」と定性記述）
- **出典**: https://developer.chrome.com/blog/view-transitions-case-studies

---

## 事例11. Nykaa / PolicyBazaar / Tokopedia — View Transitions 本番採用（数値なし）

- **When（いつ）**: 公開日は**出典に記載なし**
- **Where（どこで/どの面）**: Nykaa＝PDP↔PLP（React, Emotion CSS-in-JS）／PolicyBazaar＝見積り前導線の複数要素、投資商品一覧のヘルプチップ（Angular と React のハイブリッド）／Tokopedia＝商品サムネイル切替
- **Who（誰が/誰に）**: 各社フロントエンドチーム。規模の数値は**出典に記載なし**
- **What（何を）**: `document.startViewTransition` によるフェード／要素遷移
- **Why（なぜ）**: PolicyBazaar は「各状態のアニメーション管理のための反復的な CSS / JavaScript コードを排除するため」。Nykaa はデザイン責任者が「使いやすさ・エンゲージメント・満足度の向上」を挙げた
- **How（どうやって）**: 既存フレームワークのまま `startViewTransition` を差し込む
- **How much（どれだけ）**:
  - ① 効果: **数値なし**。Nykaa のアプリ責任者は最大の便益として「Perception of speed（速さの体感）」を挙げるにとどまる
  - ② コスト: 数値なし（PolicyBazaar は「重複コードを削減できた」と定性記述）
- **出典**: https://developer.chrome.com/blog/view-transitions-case-studies / https://developer.chrome.com/blog/css-ui-ecommerce-vt
  - 原文引用: 「By incorporating View Transitions, we eliminated repetitive CSS and JavaScript code responsible for managing animations across various states.」

---

## 事例12. 令和トラベル — Next.js App Router で自前の View Transition ルーター（数値なし）

- **When（いつ）**: **2024-09-26** 公開（著者: 福田／フロントエンドエンジニア）
- **Where（どこで/どの面）**: 自社 Engineering Blog の記事カード → 記事詳細ページの遷移
- **Who（誰が/誰に）**: 令和トラベル。ユーザー規模の数値は**出典に記載なし**
- **What（何を）**: **Next.js 14.2.3（App Router）** 上で `document.startViewTransition()` を呼ぶカスタムフック `useViewTransitionRouter` を実装し、`next/link` をラップした `ViewTransitionsLink` コンポーネントに統合。CSS の `view-transition-name` で対象要素を指定
- **Why（なぜ）**: 一覧のサムネイルと詳細のメイン画像を「紐づけられたように」見せ、遷移の連続性を出すため
- **How（どうやって）**: フレームワークのルーターを置き換えず、リンクコンポーネント層で吸収する方式（移行コストが小さい）
- **How much（どれだけ）**:
  - ① 効果: **数値なし**。「コンテンツの変更がスムーズで視覚的に自然に感じられる」という定性評価のみ
  - ② コスト: 数値なし
- **出典**: https://engineering.reiwatravel.co.jp/blog/view-transitions-api-20240926

---

## 事例13. Baymard Institute — 「戻る」の期待を外すと何が起きるか（調査）

- **When（いつ）**: back-button 記事は **2020-07-20** 公開。サブページ記事は公開日を本文から取得できず
- **Where（どこで/どの面）**: EC サイト（デスクトップ＋モバイル）のユーザビリティテスト
- **Who（誰が/誰に）**: Baymard Institute。被験者数の明示は**出典に記載なし**（「large-scale usability studies」とのみ）
- **What（何を）**: 「戻る」の期待を壊す4パターンの特定＝①オーバーレイ/ライトボックス ②絞り込み・並べ替え ③アコーディオン型チェックアウト ④商品一覧→商品ページの位置復元
- **Why（なぜ）**: ユーザーは「前のページ」ではなく「**自分が認識している前の画面**」に戻ることを期待するため
- **How（どうやって）**: 定性ユーザビリティテスト＋サイト実装のベンチマーク
- **How much（どれだけ）**:
  - ① 効果（＝問題の規模）: EC サイトの **59%** が4つの期待のうち少なくとも1つを外している。**37%** がオーバーレイ／ライトボックスを正しく扱えていない。**27%** が絞り込み・並べ替えで正しく戻せない。モバイル商品ページでサブページを使うサイトが **26%**（うちテスト対象4社中3社はデスクトップではサブページを使っていない）
  - ② コスト: 該当なし
- **出典**:
  - https://baymard.com/blog/back-button-expectations 原文引用: 「mobile users are more likely to use the 'Back' button to close overlays compared to desktop users, and it's even more important that their expectation of exiting the overlay is supported」
  - https://baymard.com/blog/avoid-using-subpages 原文引用: 「after tapping the browser 'Back' arrow she wound up back in the product list」

---

## 事例14. Nielsen Norman Group — モバイルのタスク成功率とオーバーレイ閉じ操作（調査）

- **When（いつ）**: モバイルユーザビリティ第2次調査 **2011-09-25**（Jakob Nielsen）。オーバーレイ誤操作の記事 **2022-09-18**（Raluca Budiu, Sana Behnam, Kate Moran）。iPhone X のジェスチャー論考 **2017-12-03**（Raluca Budiu）
- **Where（どこで/どの面）**: モバイルサイト／フルサイト／モバイルアプリ
- **Who（誰が/誰に）**: NN/g。第2次調査は **105名（男性53・女性52）**、米国5回＋豪州・香港・英国各1回の計8ラウンド、**390タスク**、日記調査27名・172人日。オーバーレイ記事は **8名**
- **What（何を）**: タスク成功率の計測と、オーバーレイをどう閉じるかの観察（閉じるボタン／外側タップ／下スワイプ／ブラウザの戻る／**横スワイプでの戻る**の5手段）
- **Why（なぜ）**: モバイルのナビゲーション破綻がタスク失敗に直結するため
- **How（どうやって）**: 対面ユーザビリティテスト＋日記調査
- **How much（どれだけ）**:
  - ① 効果（＝現状値）: 平均成功率 **62%**（第1次 **59%** から+3ポイント）。内訳は**モバイルサイト 64%／フルサイト 58%／モバイルアプリ 76%／デスクトップ 84%**。ガイドライン数は初版 **85** から **210** へ
  - ② コスト: 該当なし
- **関連する定性所見（数値なし）**:
  - 「オーバーレイは技術的には別ページではないのに、戻るボタンは前の**ページ**（前の**ビュー**ではなく）に戻すため、ユーザーは想定より遠くまで戻されてしまう」（2022）
  - ボトムシートを重ねた状態で下スワイプすると「スタック内のシートが全部閉じる」誤操作が観察された（2022）
  - 「ジェスチャーは覚えにくく使いにくい」「水平スワイプがページめくりかカルーセル移動か曖昧になる（swipe ambiguity）」（2017）
- **出典**: https://www.nngroup.com/articles/mobile-usability-2nd-study/ ／ https://www.nngroup.com/articles/accidental-overlay-dismissal/ ／ https://www.nngroup.com/articles/iphone-x/
  - 原文引用: 「we had 8 participants interact with a variety of mobile sites and applications that used overlays」

---

## 事例15（技術前提）. ブラウザ側の実装状況 — 「スワイプで戻る」をウェブが触れる範囲

数値つきの企業事例ではありませんが、設計判断に直結する一次情報なのでここに置きます。

- **When（いつ）**: View Transitions が Baseline **2025-10-14**、`active-view-transition-type` が Baseline **2026-01-13**、cross-document View Transitions が Baseline Newly Available **2026-12-08**
- **Where（どこで/どの面）**: Chrome 111+/Edge 111+/Firefox 144+/Safari 18+（same-document）、cross-document は Chrome/Edge 126（2024-06）、Safari 18.2（2024-12）、Firefox 162（2026-12）
- **What（何を）**:
  - cross-document View Transitions は `navigation` descriptor を `auto` にすることで **`traverse`（＝戻る/進む）・`push`・`replace`** のナビゲーション種別に適用される（※ただしブラウザ UI 起点の操作は除外）
  - Google Chrome チームの推奨実装は、遷移方向を検出して `document.startViewTransition({ update, types: [direction] })` に渡し、`active-view-transition-type` 擬似クラスで方向別 CSS アニメーションを当てる。未対応ブラウザでは `document.startViewTransition` が `undefined` になるので機能検出でフォールバック
  - **iOS の PWA（standalone）で Safari 自身のエッジスワイプ戻るは JS から無効化できない**。Ionic の `ion-router-outlet` の `swipeGesture` は「Ionic 自身のスワイプ戻るを止めるだけで、Safari/WKWebView のスワイプ戻るは止めない」（Ionic コントリビュータ liamdebeasi、2020-10-13）。WebKit チームへの確認でも「ジェスチャーはウェブプラットフォームの未解決問題」とされ、唯一の回避策は `pushState` の代わりに `replaceState` を使って履歴エントリを作らないこと（2020-10-14）
  - Capacitor 向けには `@capgo/capacitor-transitions` が「Capacitor が iOS ネイティブ実行を報告したときだけ」エッジスワイプ戻るを有効化する `swipe-gesture="auto"` を提供。**指の動きに追従し、離した時点で完了かキャンセルが決まる**。月間ダウンロード **134.9k**、GitHub スター **28**、リリース **58**
- **How much（どれだけ）**: cross-document View Transitions は Chrome Platform Status で **約 10.782% of page loads**（計測日は explorer 側に明記なし）。各社の導入効果は上記事例を参照
- **出典**:
  - https://developer.chrome.com/docs/web-platform/view-transitions/cross-document 原文引用: 「By setting `navigation` descriptor to `auto` you are opting in to allowing view transitions to happen for the following NavigationTypes: `traverse`, `push` or `replace`, if the activation was not initiated by the user through browser UI mechanisms.」
  - https://github.com/GoogleChrome/modern-web-guidance/blob/main/skills/modern-web-guidance/guides/ui-behaviors/directional-navigation-transitions.md
  - https://github.com/ionic-team/ionic-framework/issues/22299 原文引用: 「The `swipeGesture` property on `ion-router-outlet` does not disable Safari/WKWebView's swipe to go back gesture, it is only intended to disable Ionic Framework's swipe to go back gesture.」
  - https://capgo.app/plugins/capacitor-transitions/
  - https://web-platform-dx.github.io/web-features-explorer/features/cross-document-view-transitions/

---

# 成功要因（出典に明記されているものだけ）

> 「要因 / 根拠となる数値 / 出典URL」の3点セット。**推測は混ぜていません**。

### 要因1. 「戻る」操作そのものが主要導線である（だから投資対効果が大きい）
- 根拠となる数値: Chrome 実測で**モバイルの5回に1回が戻る/進む**。Ray-Ban では**自社トラフィックの最大40%**
- 出典: https://web.dev/articles/bfcache ／ https://web.dev/case-studies/rayban-speculation-rules

### 要因2. bfcache のブロッカー除去（`unload` 撤去 ＋ `Cache-Control: no-store` 回避）
- 根拠となる数値: Yahoo! JAPAN News で bfcache ヒット率 **0.04%→54.07%**、戻り表示 **3.3秒→0.3秒**、広告収益 **+9%**。Ray-Ban で **0.02%→72.90%**。The Times of India で戻り時 CLS **-90%**・TTFB **-80%**
- 出典: https://web.dev/case-studies/yahoo-japan-news-bfcache ／ https://web.dev/case-studies/rayban-speculation-rules ／ https://web.dev/case-studies/times-of-india-bfcache-speculation-rules

### 要因3. スクロール位置を正確に復元すること（出典が明示的に success factor として挙げている）
- 根拠となる数値: Yahoo! JAPAN News の成功要因として「Accurate scroll position restoration improved user experience」が記載（数値は上記の収益 +9%・PV +2.26% に内包）
- 出典: https://web.dev/case-studies/yahoo-japan-news-bfcache

### 要因4. 「次に行く先」を先読みする（prefetch / prerender）
- 根拠となる数値: Nikkei は `<link rel=prefetch>` の動的挿入で **75% 高速化**・セッションあたりPV **2倍**。QuintoAndar は Next.js の自動 prefetch を含む施策で PV **+87%**。Ray-Ban は prerender 発火率 モバイル **29%**／デスクトップ **50%** で CVR **+101.47%**
- 出典: https://web.dev/case-studies/nikkei ／ https://web.dev/case-studies/quintoandar ／ https://web.dev/case-studies/rayban-speculation-rules

### 要因5. 先読みは「全部」ではなく「絞って」やる
- 根拠となる数値: The Times of India は「ホームページ最上部セクションのみ」を対象に動的注入。Monrif は `eagerness: moderate` ＋ `nofollow`・`.no-prerender` を除外し、発火率はデスクトップ **13.9%**／モバイル **2.9%** に収まった。Ray-Ban はモバイルで **先頭4タイルのみ** `immediate`
- 出典: https://web.dev/case-studies/times-of-india-bfcache-speculation-rules ／ https://web.dev/case-studies/monrif-cwv ／ https://web.dev/case-studies/rayban-speculation-rules

### 要因6. アニメーションをブラウザ標準機能（View Transitions）に寄せると実装・保守コストが下がる
- 根拠となる数値: **数値なし**。CyberAgent が「ライブラリ依存の方式より実装・保守が容易」、PolicyBazaar が「各状態のアニメーション管理の重複 CSS/JS を排除できた」と定性的に報告
- 出典: https://developer.chrome.com/blog/view-transitions-case-studies ／ https://developer.chrome.com/blog/css-ui-ecommerce-vt

### 要因7. 段階投入と本番監視
- 根拠となる数値: QuintoAndar は **3フェーズ**に分けて投入し SpeedCurve / Instana で監視。Yahoo! JAPAN News は**交通量の多い URL パスに限定**して**2週間の A/B テスト**。Ray-Ban も A/B テストで検証
- 出典: https://web.dev/case-studies/quintoandar ／ https://web.dev/case-studies/yahoo-japan-news-bfcache ／ https://web.dev/case-studies/rayban-speculation-rules

### 要因8. 「前の画面」の単位をユーザーの認識に合わせる（オーバーレイも履歴に積む）
- 根拠となる数値: Baymard で EC サイトの **59%** が戻るの期待を外し、**37%** がオーバーレイで失敗。モバイル商品ページでサブページを使うサイト **26%** では「戻る」で一覧まで飛ばされる問題が観察された。NN/g（n=8）でも「戻るは前のビューではなく前のページに戻るため想定より遠くまで戻される」と観察
- 出典: https://baymard.com/blog/back-button-expectations ／ https://baymard.com/blog/avoid-using-subpages ／ https://www.nngroup.com/articles/accidental-overlay-dismissal/

---

# 数値が取れなかった論点（正直な記録）

1. **「swipe-back（エッジスワイプで戻る）をウェブアプリに入れたら CVR が上がった」という企業事例の数値** — 見つかりませんでした。今回見つかった数値つき事例はいずれも **bfcache / prerender（＝戻る・進むを速くする）** か **PWA 化** か **View Transitions（＝遷移アニメーション）** のいずれかで、「スワイプジェスチャー自体の導入」を単独で A/B テストして数値を公開した一次情報はありません。
2. **View Transitions 単独の効果数値** — redBus の「売上 +7%」は原文で「INP 改善の取り組みと**あわせて**」と書かれており切り分け不能。Nykaa・CyberAgent・PolicyBazaar・Tokopedia・令和トラベルはいずれも **数値なし**（定性のみ）。
3. **Yahoo! JAPAN News の「PV +13%」** — 検索結果のスニペットに出ましたが、**本文で確認できたのは PV +2.26%（モバイル）/ +0.65%（デスクトップ）だけ**でした。+13% は採用していません。
4. **NN/g の「thumb zone でのタップ精度 96% / stretch zone 61%」「ジェスチャー優先メールの完了率 78%」** — 検索結果のスニペットに出ましたが、NN/g の該当ページで確認できませんでした。出所は NN/g ではない可能性が高く、採用していません。
5. **「View Transitions API in production: UX data from three live sites」（8lab.com）の数値**（bounce 42%→38%、ATC +6%、articles/session 1.8→2.3 など） — 検索結果に出ましたが、**一次情報として検証できない個人/代理店ブログ**のため採用していません。必要なら別途現物確認が要ります。
6. **Ionic / Framework7 / Capacitor の swipe-back 採用による成果数値** — 見つかりませんでした。見つかったのは GitHub issue（iOS PWA で Safari のスワイプ戻るが無効化できない、2020年）と npm の配布数（`@capgo/capacitor-transitions` 月間 134.9k DL）だけです。
7. **The Times of India のビジネス指標が A/B テストによるものか** — 本文では 2025年4〜6月 vs 2025年12月〜2026年2月の期間比較として記載されており、A/B テストの明記は見つかりませんでした。
8. **GOV.UK の「モバイルユーザーは戻るボタンに強く依存する」という数値** — Design System の back-link / question-pages ページには定性記述（「some users do not trust browser back buttons when they're entering data」「do not break the browser back button」）のみで、**数値はありません**。
9. **Chrome Android の「スワイプ起点のページ遷移アニメーション」の正式提供状況** — `chrome://flags/#back-forward-transitions` の実験段階という二次情報は多数ありましたが、developer.chrome.com の一次ドキュメントでは確認できませんでした。

## 実際に開いた URL（WebFetch で本文確認済み・22件）

1. https://developer.chrome.com/blog/view-transitions-case-studies
2. https://developer.chrome.com/blog/css-ui-ecommerce-vt
3. https://developer.chrome.com/docs/web-platform/view-transitions/cross-document
4. https://web.dev/case-studies/yahoo-japan-news-bfcache
5. https://web.dev/case-studies/times-of-india-bfcache-speculation-rules
6. https://web.dev/case-studies/rayban-speculation-rules
7. https://web.dev/case-studies/monrif-cwv
8. https://web.dev/case-studies/redbus-inp
9. https://web.dev/case-studies/nikkei
10. https://web.dev/case-studies/twitter
11. https://web.dev/case-studies/quintoandar
12. https://web.dev/case-studies/flipkart
13. https://web.dev/articles/bfcache
14. https://web.dev/case-studies/llms.txt （全ケーススタディ一覧の棚卸し）
15. https://web.dev/case-studies （本文取得できず＝一覧は 14 で代替）
16. https://www.nngroup.com/articles/mobile-usability-2nd-study/
17. https://www.nngroup.com/articles/accidental-overlay-dismissal/
18. https://www.nngroup.com/articles/iphone-x/
19. https://baymard.com/blog/back-button-expectations
20. https://baymard.com/blog/avoid-using-subpages
21. https://design-system.service.gov.uk/components/back-link/
22. https://design-system.service.gov.uk/patterns/question-pages/
23. https://web-platform-dx.github.io/web-features-explorer/features/cross-document-view-transitions/
24. https://github.com/ionic-team/ionic-framework/issues/22299
25. https://github.com/GoogleChrome/modern-web-guidance/blob/main/.../directional-navigation-transitions.md
26. https://capgo.app/plugins/capacitor-transitions/
27. https://engineering.reiwatravel.co.jp/blog/view-transitions-api-20240926
28. https://thewebshowcase.withgoogle.com/deliver-app-like-navigations （**404**＝取得不可）

## 使った検索語（見つからなかったものの記録）

- "PWA case study mobile web conversion uplift navigation web.dev" → PWA 全般の数値は豊富、ナビゲーション単独の切り分けはなし
- "View Transitions API case study production results metrics" → 一次情報は Chrome blog の4社のみ、うち数値は redBus の 7%（合算）だけ
- "Nielsen Norman Group mobile gestures swipe back navigation usability study success rate" → スワイプ戻り単独の成功率データなし
- "Baymard Institute mobile UX back button navigation study percentage users" → 59% / 37% / 27% / 26% を取得
- "Ionic Framework swipe back gesture iOS native-like navigation case study enterprise" → 成果事例はゼロ、GitHub issue のみ
- ""swipe back" OR "swipe to go back" web app implementation History API case study results" → 実装解説のみ、成果数値なし
- ""view transitions" "swipe" back gesture implementation blog production web app iOS-like" → ライブラリ／プラグインのみ
- "View Transitions API 導入事例 効果 数値 サイバーエージェント Ameba" → 日本語圏も数値なし（令和トラベルは定性のみ）
- ""swipe back" PWA iOS Safari standalone mode missing gesture problem user complaints survey" → 定量調査なし、GitHub issue のみ
- "Chrome predictive back gesture web PWA back navigation developer.chrome.com animation" → Android ネイティブの話が中心、ウェブ向け一次情報は未確認
