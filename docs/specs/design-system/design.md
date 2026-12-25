---
mode: handoff
---

# 理想の設計図（design-system・PO承認済 2026-07-04／2026-07-07改訂）

> この文書は何か（専門用語なしの1行）: 画面の色・部品の設計図を1ヵ所に集め、1ヵ所直せば全ページが変わる仕組みの作り方。この図だけで実装者が迷わず作れる粒度で書く（この文書以降で新たな仕様決定を発生させない）。

> 最新状態（2026-09-10）: 追加全体設計は末尾§AAで自己審査APPROVE。過去のREVISE記録は調査履歴。POの具体的ADR承認・製品実装結果とは区別する。

親（あるべき姿＋KGI）: [README.md](README.md)／現状実測: [full-recon.md](../../handoff/design-system-recon/full-recon.md)

## 0. この設計図の使い方（design定義・PO確定）
本設計図は「完成図」であり絶対の正とする。実装は本図とrecon差分に従うのみ。本図に無い仕様判断が実装中に生じたら、それは本図の不足であり、実装を止めて本図を先に直す（design.md以降で仕様決定を発生させない）。

## 1. あるべき姿
[ideal-state.md](ideal-state.md) を正本とする（PO自筆・書き換え禁止）。

## 2. KGI / 3. KPI
[kgi.md](kgi.md) の6項目。KPI: 達成KGI数 ◯/6。

## 4. recon（現状把握・完了）
現状は [full-recon.md](../../handoff/design-system-recon/full-recon.md) で網羅把握済（5問×3検品）。要点: 本物色36件(config21/RolesPage13/schedule-owner1/Dashboard1)・index.css色正本はADR-067準拠で0違反・TSXインライン0・素の<table>28・素の<h1>6・空状態独自3・共通部品は概ね金型あり・関所隙間5つ。

## 5. design（技術How・3層＋2つの支え）

### 5.1 参照の3層（一方向: パレット → 用途 → 部品 → ページ）
| 層 | 理想のルール | 素人向けに言うと |
|---|---|---|
| 層0 パレット | 色そのものに名前を付ける。--color-{色相}-{階調}（例: --color-red-50: #fef2f2）。値はhex直値。index.css の :root / :root.force-dark にペアで定義（ADR-067 dark-parity必須） | 絵の具に名前を付ける |
| 層1 用途トークン | 役割に色を割り当てる。--{役割}（例: --color-error-bg: var(--color-red-50)）。値はパレットへのalias参照。hex直値を用途トークンに書かない。:root / :root.force-dark ペア | 「アクセントは青」と決める 例外: 予定の画面（SchedulePageImpl の根と金型 EditorPage）だけは範囲の札 `.gcal-colors` で Google カレンダーの色に置き換える（ADR-1074）。ほかで使うと `frontend/src/components/gcalColorsUsage.test.ts` が止める。 |
| 層2 共通部品 | プルダウン・検索欄・ボタン・アイコン・テキスト書式・ページ骨格・カード・表・バッジ・空状態は1部品=1定義。差分はprops(variant/size)で吸収。色は用途トークンのみ参照 | 部品の金型は各1つ |
| 層3 ページ | 部品をimportして使うだけ。部品再定義・生値ベタ書き・パレット直参照を禁止（用途トークン経由のみ） | 画面は部品を並べるだけ |
| 支え1 カタログ | 全共通部品と使用例をStorybookに常備（KGI④） | 部品の見本帳 |
| 支え2 関所 | CIがページ側の生値ベタ書き・部品重複・パレット直参照を機械検出しfail（KGI⑤） | 直書きを止める見張り番 |

参照は常に一方向: パレット → 用途 → 部品 → ページ。逆流・飛び越し（ページが生値やパレットを直接持つ）を禁止。

### 5.2 命名規約（誰が付けても同じ名前になるルール）
- パレット層: --color-{色相}-{階調}。色相=blue/red/green/gray/amber/purple等の英名、階調=50〜900の百刻み。例: --color-red-600。
- 用途層: --{役割}。役割=accent/text-primary/border/danger/success/warning 等。既存の用途名があればそれを使う（新設しない）。
- 選択肢として並ぶ色群（役割色パレット・カレンダー種別色）: 用途接頭辞＋連番。役割色=--role-palette-{n}（n=1..）、カレンダー=既存 --calendar-* を踏襲。各連番はパレット層をalias参照。
- 禁止: 生値命名（--color-hex-1e3a8a のような値そのものを名前にする方式。便1旧版の失敗）。

### 5.3 追加するもの（recon差分＝理想に足りないもの・提案）
1. 用途トークン/パレットの新設: 本物色36件のうち既存トークンで吸収できない分を、5.2規約でパレット層＋用途層として新設（正確な新設数は便0.5で確定）。
2. 素の<table> 28件→DataTable金型へ寄せる。
3. 素の<h1> 6件→PageLayout・骨格CSS 2系統→1系統。
4. 空状態独自3件→EmptyState。
5. 検索欄・テキスト書式の共通金型化。
6. 関所隙間5つ（TS色定数/<h1>/<table>/空状態/visual gate範囲外）を領域ペアで塞ぐ。
（便への割当は [migration.md](migration.md) §2・§5）

### 5.3.1 便0.5-A確定表（本物色36件の振り分け・2026-07-08実測確定）

実測基準SHA: ab09284ef417f40dd6f1cb03b4f60b7835c859ee

| # | hex | ソース | トークン名候補 | 分類 | 根拠 |
|---|---|---|---|---|---|
| 1 | #1a73e8 | calendars.config.ts:23 | calendar-meeting.colorVar | a | 既存 --calendar-google-blue と一致 |
| 2 | #e8f0fe | calendars.config.ts:24 | calendar-meeting.tintVar | a | 既存 --calendar-google-blue-light と一致 |
| 3 | #174ea6 | calendars.config.ts:25 | calendar-meeting.textVar | b | calendar用途は既存だが値は新設 |
| 4 | #9333ea | calendars.config.ts:31 | calendar-personal.colorVar | b | 同上 |
| 5 | #f3e8ff | calendars.config.ts:32 | calendar-personal.tintVar | b | 同上 |
| 6 | #6b21a8 | calendars.config.ts:33 | calendar-personal.textVar | b | 同上（holidayと値重複→分割確定） |
| 7 | #0f9d58 | calendars.config.ts:39 | calendar-procurement.colorVar | b | 同上 |
| 8 | #e6f4ea | calendars.config.ts:40 | calendar-procurement.tintVar | a | 既存 --calendar-status-ok-bg と一致 |
| 9 | #166534 | calendars.config.ts:41 | calendar-procurement.textVar | b | calendar用途は既存だが値は新設 |
| 10 | #d93025 | calendars.config.ts:47 | calendar-shipping.colorVar | b | 同上 |
| 11 | #fce8e6 | calendars.config.ts:48 | calendar-shipping.tintVar | a | 既存 --calendar-status-error-bg と一致 |
| 12 | #b91c1c | calendars.config.ts:49 | calendar-shipping.textVar | a | 既存 --color-red-700 と一致 |
| 13 | #f29900 | calendars.config.ts:55 | calendar-billing.colorVar | b | calendar用途は既存だが値は新設 |
| 14 | #fef3c7 | calendars.config.ts:56 | calendar-billing.tintVar | b | 同上 |
| 15 | #92400e | calendars.config.ts:57 | calendar-billing.textVar | a | 既存 --color-amber-800 と一致 |
| 16 | #5f6368 | calendars.config.ts:63 | calendar-release.colorVar | b | calendar用途は既存だが値は新設 |
| 17 | #f3f4f6 | calendars.config.ts:64 | calendar-release.tintVar | a | 既存 --color-gray-100 と一致 |
| 18 | #374151 | calendars.config.ts:65 | calendar-release.textVar | a | 既存 --color-border-subtle と一致 |
| 19 | #7e22ce | calendars.config.ts:71 | calendar-holiday.colorVar | b | calendar用途は既存だが値は新設 |
| 20 | #f5f3ff | calendars.config.ts:72 | calendar-holiday.tintVar | b | 同上 |
| 21 | #6b21a8 | calendars.config.ts:73 | calendar-holiday.textVar | b | 同上（personalと値重複→分割確定） |
| 22 | #ef4444 | RolesPage.tsx:76 | role-palette-1 | c | role-palette体系は新設前提 |
| 23 | #f97316 | RolesPage.tsx:77 | role-palette-2 | c | 同上 |
| 24 | #eab308 | RolesPage.tsx:78 | role-palette-3 | c | 同上 |
| 25 | #84cc16 | RolesPage.tsx:79 | role-palette-4 | c | 同上 |
| 26 | #22c55e | RolesPage.tsx:80 | role-palette-5 | c | 同上 |
| 27 | #14b8a6 | RolesPage.tsx:81 | role-palette-6 | c | 同上 |
| 28 | #06b6d4 | RolesPage.tsx:82 | role-palette-7 | c | 同上 |
| 29 | #3b82f6 | RolesPage.tsx:83 | role-palette-8 | c | 既存--infoと値偶然一致だが独立新設（PO決定2026-07-08） |
| 30 | #6366f1 | RolesPage.tsx:84 | role-palette-9 | c | role-palette体系は新設前提 |
| 31 | #a855f7 | RolesPage.tsx:85 | role-palette-10 | c | 同上 |
| 32 | #ec4899 | RolesPage.tsx:86 | role-palette-11 | c | 同上 |
| 33 | #64748b | RolesPage.tsx:87 | role-palette-12 | c | 既存--neutral/--cal-holidayと値偶然一致だが独立新設（PO決定2026-07-08） |
| 34 | #6c757d | RolesPage.tsx:262 | role-palette-fallback | c | role-palette体系は新設前提 |
| 35 | #1a73e8 | schedule-owner.ts:34 | calendar-owner.default | a | 既存 --calendar-google-blue と一致 |
| 36 | #1e3a8a | DashboardPage.tsx:175 | dashboard.accent | a | 既存 --accent と一致 |

集計: a(既存吸収)=10件 b(新設パレット+既存用途)=13件 c(両新設)=13件

PO決定事項（2026-07-08）:
- #3・#6・#21（personal/holidayのtextVar、値重複#6b21a8）は `--calendar-personal-text` /
  `--calendar-holiday-text` に分割する。
- #29・#33（role-palette-8/12）は既存トークンとの値の偶然一致を無視し、独立パレットとして新設する。

新設対象（ダーク値算出が必要な件数）: b(13) + c(13) + 分割による追加1件 = 27件

### 5.3.2 便0.5-A ダーク値確定表（26件・2026-07-08実測確定）

算出方針: 既存 --cal-* のlight/dark対（21組）から抽出した傾向を目安に算出。
色相はほぼ維持（±10度以内）、主色系は明度+18〜31、薄色系は明度-76〜-80、
文字色系は明度+30〜51を目安とする（厳密な数式ではなく傾向レンジ）。

| # | トークン名 | ライト値 | ダーク値 | 備考 |
|---|---|---|---|---|
| 1 | calendar-meeting.textVar | #174ea6 | #93c5fd | |
| 2 | calendar-personal.colorVar | #9333ea | #c084fc | |
| 3 | calendar-personal.tintVar | #f3e8ff | #2d0e4e | |
| 4 | calendar-personal.textVar | #6b21a8 | #d8b4fe | |
| 5 | calendar-procurement.colorVar | #0f9d58 | #4ade80 | |
| 6 | calendar-procurement.textVar | #166534 | #86efac | |
| 7 | calendar-shipping.colorVar | #d93025 | #f28b82 | |
| 8 | calendar-billing.colorVar | #f29900 | #f8d66d | |
| 9 | calendar-billing.tintVar | #fef3c7 | #362a08 | |
| 10 | calendar-release.colorVar | #5f6368 | #94a3b8 | |
| 11 | calendar-holiday.colorVar | #7e22ce | #b771f4 | |
| 12 | calendar-holiday.tintVar | #f5f3ff | #1e1b4b | |
| 13 | calendar-holiday.textVar | #6b21a8 | #e9d5ff | 目安上限をわずかに超過（+52.4pt、許容） |
| 14 | role-palette-1 | #ef4444 | #fca5a5 | |
| 15 | role-palette-2 | #f97316 | #fdba74 | |
| 16 | role-palette-3 | #eab308 | #fde68a | |
| 17 | role-palette-4 | #84cc16 | #bef264 | |
| 18 | role-palette-5 | #22c55e | #86efac | |
| 19 | role-palette-6 | #14b8a6 | #5eead4 | |
| 20 | role-palette-7 | #06b6d4 | #67e8f9 | |
| 21 | role-palette-8 | #3b82f6 | #b1cdfb | |
| 22 | role-palette-9 | #6366f1 | #bcbdfb | |
| 23 | role-palette-10 | #a855f7 | #d8b4fe | |
| 24 | role-palette-11 | #ec4899 | #f9a8d4 | |
| 25 | role-palette-12 | #64748b | #94a3b8 | |
| 26 | role-palette-fallback | #6c757d | #a8b3c2 | |

### 5.3.3 便0.5-A 命名確定表（26件・2026-07-08確定）

5.2命名規約に基づき、層0パレット名・層1用途トークン名を確定する。
便0.5-B実装時はこの表のとおり定義するのみとし、命名判断は行わない。

| # | 用途層トークン名 | 層0パレット名 | ライト値 | ダーク値 |
|---|---|---|---|---|
| 1 | --calendar-meeting-text | --color-blue-800 | #174ea6 | #93c5fd |
| 2 | --calendar-personal-color | --color-purple-600 | #9333ea | #c084fc |
| 3 | --calendar-personal-tint | --color-purple-50 | #f3e8ff | #2d0e4e |
| 4 | --calendar-personal-text | --color-purple-800 | #6b21a8 | #d8b4fe |
| 5 | --calendar-procurement-color | --color-green-700 | #0f9d58 | #4ade80 |
| 6 | --calendar-procurement-text | --color-green-800 | #166534 | #86efac |
| 7 | --calendar-shipping-color | --color-red-600 | #d93025 | #f28b82 |
| 8 | --calendar-billing-color | --color-amber-500 | #f29900 | #f8d66d |
| 9 | --calendar-billing-tint | --color-amber-100 | #fef3c7 | #362a08 |
| 10 | --calendar-release-color | --color-slate-600 | #5f6368 | #94a3b8 |
| 11 | --calendar-holiday-color | --color-violet-700 | #7e22ce | #b771f4 |
| 12 | --calendar-holiday-tint | --color-violet-50 | #f5f3ff | #1e1b4b |
| 13 | --calendar-holiday-text | --color-violet-800 | #6b21a8 | #e9d5ff |
| 14 | --role-palette-1 | --color-red-500 | #ef4444 | #fca5a5 |
| 15 | --role-palette-2 | --color-orange-500 | #f97316 | #fdba74 |
| 16 | --role-palette-3 | --color-yellow-500 | #eab308 | #fde68a |
| 17 | --role-palette-4 | --color-lime-500 | #84cc16 | #bef264 |
| 18 | --role-palette-5 | --color-green-500 | #22c55e | #86efac |
| 19 | --role-palette-6 | --color-teal-500 | #14b8a6 | #5eead4 |
| 20 | --role-palette-7 | --color-cyan-500 | #06b6d4 | #67e8f9 |
| 21 | --role-palette-8 | --color-blue-500 | #3b82f6 | #b1cdfb |
| 22 | --role-palette-9 | --color-indigo-500 | #6366f1 | #bcbdfb |
| 23 | --role-palette-10 | --color-purple-500 | #a855f7 | #d8b4fe |
| 24 | --role-palette-11 | --color-pink-500 | #ec4899 | #f9a8d4 |
| 25 | --role-palette-12 | --color-slate-500 | #64748b | #94a3b8 |
| 26 | --role-palette-fallback | --color-gray-500 | #6c757d | #a8b3c2 |

### 5.4 優れて残すもの（理想図に明記なくとも採用・提案）
recon で確認した既存の優良資産は、作り直さず残して採用する:
1. index.css の色正本（ADR-067準拠・:root/:root.force-dark パリティ済・違反0）→ そのまま土台に使う。
2. Storybook 37ストーリー（カタログの器が既にある）→ 拡張して使う。
3. Card / Badge（独自CSS 0・既に金型化済）→ 追加作業不要、現状維持。
4. 用途トークンのalias参照パターン（--inbox-*-icon-color: var(--text-*)）→ 5.2の用途層alias方式の既存前例として踏襲。

## 6. 弊害・トレードオフ（空欄不可）
1. 自由度の低下: ページ固有の微調整がやりにくい。意図した制約。正当な例外は関所の許可リストで逃がす＝管理コスト発生。
2. 2段命名の手間: パレット＋用途の2段は定義が増える。ただし「色を1ヵ所で差し替え」の要件はこの2段でしか満たせない。
3. props肥大リスク: 1部品1定義に寄せすぎると引数が膨らむ。variant上限はmigration便で決める。
4. 移行コスト: 既存を金型へ寄せる作業量はmigration.md便構成で管理。

## 7. 外部・過去事例
デザイントークンの2段（パレット/用途）構造は Salesforce Lightning・W3C Design Tokens CG の標準。大規模FW導入はせず内製規模の最小構成。alias参照はリポジトリ内 --inbox-* に既存前例あり。

## 8. 受入基準（design定義⑤の自己検査）
KGI①〜⑥に加え、本設計図の完成条件として次を満たす:
- 実装者が本design.mdとfull-recon.md・migration.mdだけで、追加の仕様判断なしに各便を実装できること。
- 色の命名は5.2規約で一意に決まること（同じ色に二人が別名を付けない）。
- 「追加するもの」(5.3)と「残すもの」(5.4)がPO承認済みで、実装中に新たな取捨選択が発生しないこと。

## 9. 接触面分析（6面走査）
①人: PO承認＋各便の画面確認。②エージェント: 索引経由で全設計セッションへ周知。③機械: 領域ペア関所を順次新設。④データ: 影響なし。⑤本番: 便0.5〜7はUI直結（同値置換で緩和）。⑥外部: 影響なし。

## 維持の仕組み
- 守り手: `.github/workflows/design-token-guard.yml` / `scripts/check-design-token-ratchet.sh`（便0b稼働中）＋領域ペア関所（migration便1c/2/5/6-guard）＋部品台帳満数方式。
- 対象: 生値ベタ書き・部品重複・パレット直参照・素の<table>/<h1>/空状態の新規。
- 未確立（正直な明記）: 領域ペア関所は各guard便完了まで人が守る。

## 2026-09-10 統一定義・全体設計案（未承認）

この追補は、部品の色・形を一か所で直し、使う全画面に反映できるようにする設計案。
親: [README.md](README.md) / 根拠: [recon.md](../../handoff/design-system-recon/recon.md#2026-09-10-追加調査と訂正)。
既存の承認済み本文を上書きしない。以下は今回の設計担当の提案であり、PO承認済み決定・実装カードではない。

### A. 目的・範囲・成功条件

POの今回の言葉（チャット原文引用、GOではない）:
> 目指すのはボタンの色味や形やトグルやデータテーブルなど使い回すものは形を統一化させたい、なのでデザインシステムやデザイントークンを使って材料は一箇所にSSOTさせたいと考えている

対象はSales Anchorアプリのfrontend/src全体。pagesだけでなくfeatures、共通部品内部、アイコン・グラフ、明暗表示、画面幅別の表示も含む。部品の見本は同じ部品を参照する。
backend/API/DB/認証処理/課金処理/Webhook/本番環境/デプロイ/LPは対象外。APIを呼ぶ業務コールバックは変更しない。機能不足を補うためにAPI変更を暗黙に追加しない。

成功条件は既存kgi.mdの6項目を継承し、次で確認する。新しい達成宣言や分母縮小ではない。
1. 同じ用途・状態・画面幅で見た目を決める定義元が各1か所。
2. 対象部品の色・文字・余白・角丸・寸法・影・動きは正本トークン参照。ページで独自の組み合わせを再定義する箇所0。
3. トークンまたは部品を1か所変えた実験で、登録済みの全利用箇所に反映。反映数/対象数=100%。実験は検証環境だけで実施し、実験値を出荷しない。
4. 部品ごとの全許可種類・状態が見本帳に載る。掲載数/登録数=100%。
5. 禁止例を入れたチェックが失敗し、正しい例・正当な画面幅切替は通過する。
6. 文書・部品・使用箇所・検査の対応が索引から辿れる。

### B. なぜこの方式か（ADRのWhyへ渡す根拠）

基準SHAは6e133572。現行origin/main 87e5748bとの差分も確認し、frontendと既存design-system文書に変更なし（取得時点）。
- Button/Select/DataTable/Card/Tabs等の共通部品が既に実在する。新ライブラリへの全面移行を必須にする根拠はない。
- pagesに生button395箇所。ただし292は静的btn-*クラスを含む。見た目を共有する経路とReact部品を共有する経路を区別して移行できる。
- トグルは8 JSX箇所でtoggle-switchを使う。共通40×22px、設定ページ44×24px、予定ページ2.625rem×1.5remの別定義を確認。値のトークン化だけでは形の統一にならない実例。
- 共通Button自体もprimary/secondary/dangerがradius-sm、outlineがcomp-btn-radiusを使用。部品名の統一だけでは同じ形を保証しない。
- 既存10チェックexit0でも個別定義とSVG固定色2宣言が残る。既存検査の成功を統一完成と同一視できない。
- ソース全体は186 TSXファイル（テスト・見本除外）。featuresに生button34・table2。pagesだけの検査では利用経路が抜ける。

上記は構造と指定検査に関する事実。工数削減率・品質改善率は未測定であり数値を創作しない。

### C. 定義を置く場所と参照方向

| 管理対象 | 編集する正本 | 参照する側 |
|---|---|---|
| 色の素材と用途別の色 | 既存src/index.css | 部品のCSS、必要なJS変換口 |
| 文字・余白・角丸・寸法・影・動き | 既存src/tokens.css | 部品のCSS |
| アイコンの絵柄と用途名 | 既存src/constants/icons.tsx | 共通部品 |
| 各部品の見た目と状態 | 既存componentsの該当TSX/CSS | 業務部品・ページ |
| 各ページの内容・業務処理 | 既存pages/features | 共通部品へ値・処理を渡す |
| 部品の例・状態見本 | 既存stories | 実部品と実トークンを直接参照 |

SSOTは「全部を1ファイル」ではなく「同じ決定を手編集する場所が1か所」。現在のindex.css/tokens.cssの分担を維持し、別の手書きJSONトークン台帳を増やさない。
値→用途→部品→画面の一方向。例えば「主要操作色」と「危険操作色」は現時点で同じ色でも用途が違うため、名前まで統合しない。
明暗と画面幅による差は、正本内で条件を明示して管理する。レスポンシブな値の切り替えは重複違反に数えない。

JS側へ数値が必要な既存iconSizes.ts等は、正本CSSから生成する派生物へ移す案。手編集を禁止し生成差分を検査する。ブラウザーで値を取得するグラフは、テーマ切替を追跡する共通の読み取り口を設ける案。既存のgetChartColorsの固定色フォールバックと色文字列への40付加を各ページで複製しない。これらの具体的な生成方式・変換APIは個別仕様で確定するまで実装不可。

### D. 部品の形を一つにする

| 種類 | 定義元の案 | ページが選べるもの | ページが決めないもの |
|---|---|---|---|
| ボタン | 既存Button.tsx/Button.css、重複CSSを一本化 | 用途variant、size、disabled/loading、文字、実行処理 | 任意の色・角丸・字体・内側余白（shape は金型が持つ形の選択肢で、この禁止の例外ではなく金型の一部。使ってよい場所はログイン画面だけ） 例外: 金型 EditorPage の保存（ADR-1074）。 |
| 入力・プルダウン・複数行入力 | TextField/Select/TextareaとFormField.css | 入力値、label、size、状態、選択肢 | 枠線・背景・文字・矢印を自前描画 |
| トグル | 新規共通Toggle（既存同名部品なしを確認） | label、checked、disabled、変更処理 | ページ専用トラック・つまみ・移動量 |
| 表 | 既存DataTableとDataTable.css | 列・データ・並べ替え・選択・density・ページ送り | ヘッダー背景・行罫線・文字・角丸を個別上書き |
| カード・バッジ | 既存Card/Badge | 登録済みvariant/density、内容 | 色・形をpage CSSで再定義 |
| タブ | 既存Tabs | items、activeKey、切替、既存variant/size | page専用タブの外観定義 |
| モーダル・ドロワー・空状態 | 既存部品へ責務を集約 | 開閉・内容・サイズ・操作 | 別系統の同等部品を増設 |
| 見出し・操作台 | 既存PageLayout/ContentToolbar | 見出しと左右の内容 | 共通枠内部の余白・見出し位置の上書き |

現在components/loading配下にもModal/Drawer/EmptyStateが存在するが、同名だからと直ちに削除しない。import元・開閉仕様・フォーカス・使われ方を個別照合し、公開入口を既存正本へ接続する。

通常ボタンとカレンダーのセル・会話行のような別用途を同じ外観にしない。特殊用途も部品として登録し、外観定義をページへ逃がさない。例外には用途・所有部品・利用箇所・検証を記録する。

### E. 基準となる外観

確定値があるものは既存component-standard.mdと後続の承認済み子仕様を基準にする。
- 通常ボタン角丸は同文書の6px（comp-btn-radius）。shape="pill" はログイン画面だけで、完全に丸い（comp-btn-radius-pill）（login-round-inputs/design.md）。現行primaryの4pxとの差は「同値置換」ではなく、統一に伴う意図した変更として見本確認に出す。 例外: 金型 EditorPage の保存（ADR-1074）。
- カード角丸8px・標準内側余白24px、compact/mobile16pxを基準。業務ページが勝手に選ぶ独自寸法を残さない。
- 表のdensityは既存compact/default/relaxedを維持。列幅、長文、折返し、横スクロールを壊さない。行高トークンを長文を切り捨てる固定上限と解釈しない。
- トグルは44×24px（PO 2026-10-15 決定、幅 --size-toggle-w）。つまみ18px・余白3px・移動20px。操作領域44×44は未着手（§AY-3b）。最終仕様は見本・ラベル・キーボード確認後に確定する。
- 色の全面変更は行わず、既存の用途色と明暗定義を基準とする。個別部品で異なる色を採用する場合はその用途を説明して見本に出す。

ここは候補と確定値を区別する。未確定のトグル外観を「PO承認済み」と記録しない。

### F. ページからの上書きを防ぐ

1. 共通部品の見た目は部品自身で決める。任意style/classNameから内部の外観を変更する入口を、互換移行後に閉じる。
2. 外側の配置・伸縮はPageLayout/ContentToolbar等のコンテナで扱う。見た目の変更と外側の配置を混同しない。
3. データ由来の色や進捗率は登録済みの用途に限る。ユーザーが選ぶ色・グラフ値を固定トークンへ無理に変換しない。
4. field-sizeの高さ・幅は既存の独立選択を維持し、部品へ正式な指定方法として渡す。ページCSSによる内部上書きを許す理由にはしない。
5. 生タグの禁止は部品の実装本体を除外する。Button内部のbuttonやDataTable内部のtableまで禁止しない。

### G. 見本と検査

見本の正しさ:
- Storybookとアプリで必要なglobal CSS・フォント・テーマを揃える。現在preview.tsxはindex.cssだけを直接importし、アプリはcomponents.cssとloading-animations.cssも読み込む。実表示が同じかは未確認。
- 各部品のCSSは該当部品自身から到達させる。見本ページ専用の模倣CSSを作らない。
- 初回の基準画像はPOが見て承認し、未確認の現行画面を自動的に正解画像にしない。

検査対象: pages/features/業務用componentsを含むfrontend/src全体。デザイン見本も材料参照と部品参照の規則を守る。テストfixtureの意図的違反は専用の除外範囲で管理。
- トークン: CSS/TS/TSX/SVG/data URIを含め、生値・未定義参照・循環参照・同一条件内の多重定義を検査。色名やrgba、%23も扱う。明暗・media条件の違いは合法とする。
- 部品: 許可された実装元以外のnative要素、共通部品内部を対象にするpage CSS、任意の装飾styleを検査。
- 利用箇所: 単なる件数上限だけでなくファイル・要素・用途を記録。同数の別違反への入れ替えを見逃さない。
- 見本: components直下だけでなく登録部品と全状態を照合する。storiesのファイル存在だけを視覚合格にしない。
- 陰性/陽性ペア: 禁止例を入れて失敗することと、トークン参照・部品本体・正当なmedia切替で通ることを同じ検査で確認する。

既存違反を一度に全部ブロックして他セッションを止めない。未移行一覧を実測から固定し新規逸脱は拒否、移行した対象は再導入不可とする。例外の追加でKGIの分母を小さくしない。

### H. 段階的な移行・検証

| 段階 | 変更の単位 | 入る条件 | 終える条件 |
|---|---|---|---|
| 0 設計・見本の基準確定 | 共通部品の値と責務、見本の読み込み経路 | 現行の仕様・定義・使用箇所を照合 | 未確定の外観・矛盾が解決、見本確認済み |
| 1 材料・入口 | 色/非色/アイコン、検査の対象範囲 | 個別仕様と許可されたファイル一覧 | 手編集元各1か所、派生値一致、違反ペア検査通過 |
| 2 ボタン | 共通CSS経由292箇所から用途別に小分け | type/submit、disabled、loading、aria、処理の対応表 | 同一外観と操作を確認、移行範囲で再発拒否 |
| 3 トグル・入力 | トグル8箇所と個別入力 | Toggle仕様・操作領域・全状態、入力の対応表 | 開閉/入力/保存の動作維持、外観一元化 |
| 4 表・カード・タブ等 | 部品ごと、1ページ1部品 | 列固定・行選択・ページ送り等の互換確認 | データ・機能が同一、見た目が基準一致 |
| 5 全利用箇所の波及確認 | 全登録部品・全登録利用先 | 各移行範囲が検証済み | KGI6項目の実測記録とPO確認が揃う |

既存migration.mdの小口化に従う。残りを未調査のまま一枚の実装カードに詰めない。各段階の実装カードは対象ファイル・変更前後・保持する動作・試験を確定後に発行する。

見た目の検証条件案: light/dark × 390/767/768/1279/1280px。幅の境界は既存仕様、390pxは狭幅代表の提案。
通常・hover・focus-visible・disabled・loading・selected/on/offのうち部品が持つ状態を登録。非該当状態を水増しして試験数にしない。
日本語/英語、長文・空データ・多数行、keyboard/タッチ、画面の開く順番も確認する。

### I. 受入条件と確認方法

| 条件 | 検証 | 完了証拠 |
|---|---|---|
| 材料の手編集元各1 | 条件付き宣言を区別した定義表と生成差分検査 | 定義元一覧・検査出力 |
| 同用途の外観が同一 | 同じ状態・幅・テーマで計算済みスタイルと画像比較 | 比較対象一覧、差分結果 |
| 一括変更が届く | 検証環境でトークン/部品を1か所変更し全利用箇所を再取得 | 対象数と反映数が一致する記録 |
| 操作を壊さない | 既存E2E、変更した部品の操作試験 | 実行した試験結果と未実施の区別 |
| 新規逸脱を止める | 禁止例/正例のペア、同数置換も試験 | 期待したpass/failのログ |
| 全部品を見本確認 | 登録種類・状態とstoriesの対応を照合 | 未掲載0、POの実際の確認記録 |

### J. 代替案とリスク

| 案 | 採否案 | 理由・影響 |
|---|---|---|
| 値だけを変数へ置換 | 単独では不採用 | 個別selectとトグルの組合せが残り、形が揃わない |
| CSSの末尾から一括上書き | 不採用 | 定義元が増え、特殊操作や読み込み順へ影響する |
| 新UIライブラリへ全面移行 | 現段階では不採用 | 既存部品が実在。置換コストや機能互換の比較根拠がない |
| 既存部品とトークンを正本に一本化 | 推奨 | 現行設計を活かせる。個別機能の照合と段階移行は必要 |

一括変更の利点と同時に影響範囲も広がる。既存の外観と基準外観の差を明示し、変更範囲ごとの比較・操作試験で守る。失敗時は通常の修正PR/戻しPRで対応し、強制push・本番直編集をしない。

### K. 接触面と維持する担当

- 人: POが外観見本と実装結果を確認。設計担当が根拠を揃え、実装担当がレビュー済みカードを実行。
- エージェント: frontend限定。バックエンド担当へ変更を委ねる必要が出た時点で別設計。並行作業台帳を確認し同じファイルの変更を取り込む。
- 機械: 既存frontend-check、ui-governance、design-token-guardを活かし不足検査を追加する案。CIや保護設定は今回変更しない。
- データ: API契約・保存先・DBに変更なし。表示用propsと業務コールバックの接続維持を検証。
- 本番: UI移行の本番反映は別承認。設計合格・見本合格を本番GOと解釈しない。
- 外部: 既存外部APIを呼ぶ操作の意味を維持。新サービス契約・外部送信なし。

## 維持の仕組み（2026-09-10案）

守り手: `.github/workflows/frontend-check.yml`、`.github/workflows/ui-governance-gate.yml`、`.github/workflows/design-token-guard.yml`、既存component-standard.md、部品別計画と移行台帳。
不足する検査が実装されるまでは設計担当・Reviewerが変更差分と登録使用箇所を人手で照合する。現行CIだけで全保証できるとは記載しない。

### L. 公式資料・自己審査・未決事項

Context7 MCPはツール一覧から利用できなかった。起動指示の代替許可に従い2026-09-10に公式資料を直接確認。
- [Storybook Styling](https://storybook.js.org/docs/configure/styling-and-css): previewへのglobal CSS importとアプリのスタイル構成に合わせる説明。導入成功率の証拠ではない。
- [W3C Switch Pattern](https://www.w3.org/WAI/ARIA/apg/patterns/switch/): 二値の役割とlabel/keyboardの要件。Toggleの細部設計で照合する。
- [DTCG glossary](https://www.designtokens.org/glossary/): tokenとaliasの用語確認。新しい保存形式導入の根拠にしない。

Planner: 全体方式の草案作成済み。
Architect（同一AIによる自己審査）: REVISE。採用不可ではなく、以下を埋めるまで実装可能と判定しない。
1. 外観候補の実表示未確認。ブラウザー指定スキルはNode REPL js経由の接続を指定するが、そのツールがセッションにない。代替ブラウザーで制約を回避しない。
2. 全使用箇所の業務動作・例外と最終部品への対応表は未完成。292箇所も自動置換可能と断定しない。
3. トグルの最終外観と操作領域、JS派生値生成方法、移行対象ごとの検査仕様は詳細化が必要。
4. 新規カード未発行。ADR-113/正式カードチェックは具体的な実装カードの発行前に行う。

PO承認は未取得、文書はローカル草案、PR未提出、製品実装未着手。


### M. 外観見本とトグルの接続仕様（未承認追補）

[明暗の外観見本](../../handoff/design-system-recon/evidence-20260910/proposed-controls.svg.png)。既存トークン値を読み取って作成した静的提案。実部品のスクリーンショット・Storybook・全状態の合格画像ではない。PNGを目視し、左右の切れと文字の重なりがないことを確認。資料内の取引先と金額は架空。

見本の6px角丸、トグルは44×24px（PO 2026-10-15 決定、幅 --size-toggle-w）を表示。表は外観の方向を示すもので、行高・列幅・文字サイズを全用途の確定値として追加しない。実装時の見本帳は実部品を直接使用し、このSVGの模倣CSSを製品へ転記しない。

色の追加測定: [計算値](../../handoff/design-system-recon/evidence-20260910/contrast-proposal.json)。sRGBを0.04045の境界で線形化し、相対輝度の重み0.2126/0.7152/0.0722、(明るい輝度+0.05)/(暗い輝度+0.05)で算出。半透明・重ね合わせを含まない指定色2色の計算であり、全画面適合判定ではない。

| 指定色の組合せ | 比率 | 判定・提案 |
|---|---:|---|
| 現行dark主要: 白 / #5b8dd9 | 3.356 | 通常文字の4.5に未達 |
| 提案dark主要: #0f172a / #5b8dd9 | 5.319 | 通常状態の見本に採用する案 |
| 同じ文字と現行hover背景#4d7fc8 | 4.408 | 未達。全状態の色仕様は未確定 |
| 現行light危険色#e53e3e / 白 | 4.126 | 通常文字の4.5に未達 |
| 提案light危険文字#9b2c2c / 白 | 7.526 | 見本に採用する案 |

基準は[W3C Contrast Minimum](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)を2026-09-10に直接確認。表示は丸めているが判定は丸め前。無効状態の例外と通常文字を混同しない。根拠の色はsrc/index.css、主要ボタンの色参照はsrc/components.css:54。globalなon-accentを書き換えず、部品用途の前景色トークンを追加する案。hoverを含む色の組合せが全て確定するまでカード発行不可。

#### トグル8 JSX箇所の動作対応

行番号は基準6e133572のfrontend/src以下。繰り返し表示されるowner行も1 JSX箇所として数える。

| 使用元 | checkedの正本 | 変更時に維持する処理 |
|---|---|---|
| pages/account-settings/PreferencesSection.tsx:23 | themeがdarkか | changeThemeへdark/lightを渡す |
| pages/schedule/SchedulePageImpl.tsx:303 | draft.allDay | allDay変更と、on時startTime=00:00/endTime=23:59、off時既存時刻維持 |
| pages/schedule/ScheduleSettingsPage.tsx:162 | selfOwner.visible | selfOwner.staffIdでupdateOwner |
| pages/schedule/ScheduleSettingsPage.tsx:217 | owner.visible | 当該owner.staffIdでupdateOwner |
| pages/inbox/InboxSettingsModal.tsx:28 | showRightPanel | 同名設定更新 |
| 同:51 | defaultUnreadOnly | 同名設定更新 |
| 同:64 | browserNotifications | on時許可要求、denied時通知して更新せず戻る。それ以外は設定更新 |
| 同:82 | soundEnabled | 同名設定更新 |

Toggleの契約案: checked、onCheckedChange(nextChecked:boolean)、disabled、id/name、翻訳済みlabelを受け取る。内部に別のchecked状態を持たない。native checkboxにswitchの役割と入力自身の名前を与え、ネイティブのSpace操作を維持する。44×44px以上の操作領域を確保する案。外から色・角丸・styleを受け取らない。

通知許可のdefault結果でも現行は設定更新する。金型化のついでにgranted限定へ変えない。非同期処理の前に次のboolean値を確定し、await後のイベント再参照を避ける。API/保存処理はページ側の既存処理を接続する。

受入試験案: 各行のoff→on/on→offで対応処理が1回、owner IDと終日設定時刻が一致、許可deniedで更新0回、その他の既存分岐を保持。部品単体はlabelクリック・Space・disabled・親からのchecked変更・明暗と狭幅を検証。これらは未実行の試験設計。

#### 表の移行境界

既存DataTableは1段ヘッダー・1データ1行を描画する。products/ProductsPageのrowSpan、quote-detail/QuoteDetailPageとinvoice-detail/InvoiceDetailPageの合計colSpan、super-admin/ParseReviewPageの展開行を単純置換しない。共通外観は維持する方針だが、複雑な表の公開APIと全39 native tableの用途対応は未完。列結合・展開・編集の互換仕様がない表を実装カードへ入れない。

#### 追補後の自己審査

Planner: 8箇所の接続仕様と外観見本案を追加。
Architect（同一AI）: **REVISE継続**。通常状態の静的見本は確認済み、実画面未検証。hover色、複雑な表、全件移行表、JS生成方式・検査の詳細が残る。外観方向についてPO確認を求めるが、返答前に承認とは記録しない。製品実装・PR未着手。

### N. CIによる金型ルールの強制設計（2026-09-10・構築仕様草案）

PO応答原文: 「進める、CIでルールが守られる仕組みもなければ構築」。直前の外観方向確認への続行回答として記録する。外観方向で設計続行・CI不足分を構築対象へ追加。全状態・全体設計・実装開始・本番反映の承認とは記録しない。本セッションは設計担当を継続し、CIの製品設定変更は実装担当へ渡す。

#### 確認した現在地

- preflight成功。作業HEAD=6e133572、取得済みorigin/main=5386d664f40aa826e7e3d943b87bb65697d49165。frontend全体、以下の3 workflowと2検査スクリプトの差分0。未コミット設計文書は保持。
- `.github/workflows/ui-governance-gate.yml:6`は非必須と記載するが、GitHub `GET repos/shingo-ops/salesanchor/rules/branches/main`は`UI governance gate`をrequired_status_checksに登録済みと返した。実設定を優先。従来のbranch protection APIは404であり、保護なしとは解釈しない。
- [実設定の取得結果](../../handoff/design-system-recon/evidence-20260910/main-rules-20260910.json)。strict_required_status_checks_policy=true。Rulesetの例外権限まで監査した証拠ではない。
- 同workflowは全main PRで起動し、検査テストと本体を同じ必須jobで実行する。既存枠を拡張する案とし、新しい必須チェック名・Ruleset変更を必須にしない。
- `scripts/check-ui-governance.js:39`はpagesだけが対象。select/input一部/自作tabsの件数増加を検査し、button/table/textareaは対象外。`:51`と`:66`ではgit取得失敗を空結果にする経路がある。解析不能や取得失敗を「違反なし」にしてはならない。
- `scripts/check-design-token-ratchet.sh`はhex件数比較。`.github/workflows/design-token-guard.yml`の対象パスはfrontend/srcだけ。検査自身だけを変更するPRの起動条件も不足。
- `frontend/scripts/check-css-hardcoded-colors.js:24`はbasenameによる正本除外、変数定義行を除外。`frontend/scripts/check-stories-count.js`は直下の見本ファイル存在だけを見る。
- 今回実行した既存検査テストは22成功/0失敗。[出力](../../handoff/design-system-recon/evidence-20260910/ui-governance-recheck.txt)。以下の新規検査は未実装・未実行。

#### 検査の責務と配置案

既存`UI governance gate`を最終集約口とし、内部の責務を分ける。公開job名は維持する。CLI解析とfixture試験は既存Node/TypeScript/CSS解析依存を優先し、依存の直接宣言とlock一致を個別カード前に確定する。ライブラリ仕様未照合のまま実装可能とはしない。

| 層 | 検査するもの | 違反例 | 正当な例 |
|---|---|---|---|
| 材料 | 定義元、名前、参照、条件別の重複と循環 | pageに色値、SVG内%23固定色、別のindex.cssへ逃がす | 正本の素材値、用途別alias、明暗/media切替 |
| 金型 | nativeタグの所有元と利用先、装飾の上書き | featuresで生button、pageから内部radius変更 | Button本体のbutton、外枠の配置 |
| 派生物 | CSS正本から作るJS値の再生成差分 | TSだけ手で寸法変更 | 正本変更後の生成結果一致 |
| 見本 | 登録部品・許可variant・状態とstory対応 | 通常だけあってdisabled/loadingが欠落 | 部品が持つ全状態を登録 |
| 実表示 | 実部品の明暗/幅/操作/比較画像 | CSS読込漏れ、文字コントラスト未達、操作退行 | 基準画像と状態・操作が一致 |

対象はfrontend/srcのCSS/TS/TSX/JS/JSX/SVG、見本も含める。製品用静的assetがsrc外にある場合も読み込み経路から棚卸しして対象登録する。関係ない文章中の色名・ID・数値を装飾値として誤検出しない。字句検索だけで全保証を謳わず構文と装飾コンテキストを解析する。spread/動的class/動的styleが解決できないときは未確認として非ゼロで返し、手動登録された専用入口があるものだけ許可する。

正本の除外はbasenameでなくリポジトリ相対の完全パス＋宣言種別。index.css内の通常CSS宣言まで無条件免除しない。部品内部nativeタグの許可もファイル単位の全面免除でなく、登録部品と要素種別に限定する。

#### 既存違反を残しつつ新規違反を止める

移行中の違反一覧はルール・相対パス・包含コンポーネント・正規化した対象構文・出現数を識別情報とし、行番号は表示補助とする。空行で失効せず、別の要素や属性への変更は新規と判定する。動的処理の互換をこの識別情報だけで保証しない。

比較基準はPRのHEADで自由に増やせる許可一覧ではなく、BASE側の承認済み一覧。HEAD違反はBASE登録の同一項目・同数以内だけ暫定許容。同数でも別内容への置換は不合格。解消した項目をHEAD一覧から削除しなければ不合格。後から再導入するとBASEに項目がなく拒否される。renameは自動免除せず対応表を明示する。

初回一覧登録は現行全体の実測と対照し、件数・各項目の根拠・所有者・移行先をレビューする専用の導入便とする。チェック有効化時の自動baseline再生成は禁止。初回分母は残し、移行数と残数を別々に出す。

恒久例外は移行残件と別扱い。例: データ由来の色は専用部品の許可propsを通す。例外には用途/所有部品/試験/根拠を要求。ページの`ui-allow`コメント追加だけでは新規除外しない。正当な新例外・新部品の登録経路はルール変更のレビューとして扱い、一般PRが自己免除できる入口を作らない。

#### 必須jobの動作契約

1. main向け全PRでjob自体は必ず起動。対象差分0でも「解析対象なし」と明示した成功を返し、pathsで必須jobを消さない。検査・登録表・workflow・lockのみ変更したPRも検査する。
2. BASE/HEAD存在確認、対象ファイル列挙、構文解析を行う。欠損SHA/取得失敗/解析失敗/不正な登録表はexit2、違反はexit1、全条件を満たした場合だけexit0。削除ファイルと読み取りエラーを区別する。
3. fixture試験と実ソース検査のどちらも必須。同一PRの実際に検査したSHA、検査版、対象数、残件数、ルールID、ファイル行、推奨部品をログとJSONに残す。秘密情報・全ソースは出力しない。
4. continue-on-error、失敗の握り潰し、条件分岐による必須検査skipを禁止。期限切れ・欠落した画像比較環境を合格にしない。
5. 画像の基準更新は自動承認しない。意図した外観変更と比較画像をPO確認に出す。CI成功だけでPOの外観判断を代替しない。
6. 検査コード自体の無力化を同じ検査だけで完全防止とは称しない。既存Reviewerがworkflow/検査/許可一覧の差分とfixture結果を確認する。外部設定の保護強化が必要なら別承認の対象とする。

#### 実装後に必ず示す対照試験（まだ未実行）

| ID | 不合格を確かめる変更 | 合格を確かめる対照 |
|---|---|---|
| CI-01 | pages/features/業務components各1箇所へ生button追加 | 登録Button本体のbutton |
| CI-02 | 違反1件を別違反1件へ置換 | 同じ対象の前へ空行追加 |
| CI-03 | page CSSで共通部品の角丸を上書き | 外側コンテナの配置変更 |
| CI-04 | 生hex/rgb/色名/SVG %23色を装飾位置へ追加 | 正本alias/currentColor/文字列ID |
| CI-05 | 偽index.cssへ素材値追加・正本内重複・循環 | 正本の明暗/media条件差 |
| CI-06 | 派生TSだけ編集 | CSS変更と一致する再生成 |
| CI-07 | 入力SHA欠損・git失敗・CSS/TSX解析失敗 | 正常取得・解析、製品削除PR |
| CI-08 | HEADで例外追加して新違反を隠す | 登録済み例外の同一用途 |
| CI-09 | 消した違反を次PRで再導入 | 解消と一覧削除 |
| CI-10 | ネストした部品の必須story状態を削除 | 全状態登録・実部品参照 |
| CI-11 | 実部品のglobal CSS importを欠落 | アプリと見本の読込一致 |
| CI-12 | 色1か所変更で一部利用先が追従しない | 登録全利用先で変更反映 |

CI-01〜10は静的検査便、CI-11〜12は実表示便で成立させる。全部が実装済みになるまで全体の強制完成と宣言しない。単に既存22テストの成功を再掲して代用しない。

#### 構築順・受入・審査

第一便: 検査器の純粋関数化と新fixture、全体走査と初回一覧のレビュー。第二便: 既存必須jobへ接続し、実PRで意図的違反が赤になる証拠を取る。第三便以降: 部品移行に合わせ一覧を減らし、見本・実表示を必須jobに組み込む。既存チェックの削除は新旧対応と検出力を照合後、専用差分で扱う。

実装対象候補: scripts/check-ui-governance.js、scripts/tests/test-ui-governance.js、frontend/scriptsの既存token/story検査、frontend/package.jsonとlock、.github/workflows/ui-governance-gate.yml、および正式な違反一覧の保存先。保存先/解析依存/実表示実行基盤と各便の変更ファイルは個別設計で確定する。workflow-lint.yml/deploy.yml/Ruleset/secretsは対象外。

完了条件: 全対象種別の対照試験が期待通り、通常PRで必須jobが実行、違反PRで失敗、修正PRで成功、移行済み対象で再導入が失敗。そのPR URL・SHA・チェック結果を保存する。現在の設計文書保存をCI構築済みとはしない。

Planner: CI不足分の構築設計を追補済み。
Architect（同一AIによる自己審査）: REVISE。既存必須jobの拡張方針は実設定と整合する。解析依存・登録表形式の詳細・複雑な動的CSSの所有判定・実表示基盤が未確定で、実装カードは未発行。自動検査の保証範囲と人の承認を区別した。次は静的検査便の詳細仕様を確定する。


### O. CI第一便の設計確定

POの「合意進める」をCI補強方針への合意として記録。[第一便設計](ci-guard-design.md)をmode: handoffで作成。異常BASEと正常対照の両方が現行exit0となることを実行確認し、取得失敗をexit2にする仕様・16受入ID・2実装ファイルへ限定。同一AI自己審査APPROVEは第一便だけ。全体のREVISEを解除しない。正式カード未発行・実装未承認/未着手。

後続ではADR-144が現在許可するui-allowとpages限定を変更するため、既存ADRの承認済みDecisionを黙って上書きせず、後続ADR案または明示的改訂案を設計と一緒に審査する。方針合意だけで既存例外を即時失効させない。

### P. ボタンの状態別配色・読みやすさ（設計候補を更新）

§Mの通常状態見本をもとに、hover/active/selectedと背景を追加して計算した。見本方向の続行合意を、今回追加した全状態のPO承認と同一視しない。

根拠: [190組の指定色計算](../../handoff/design-system-recon/evidence-20260910/button-color-matrix.json)、[再計算手順](../../handoff/design-system-recon/evidence-20260910/button-color-matrix.py)。基準6e133572の保存済みCSS宣言表を入力とする。再測定時は宣言表も対象SHAに合わせて再取得する。

#### 状態と色の契約案

primary/secondary/ghost/danger/outline/tabの6種類、normal/hover/active、tabのみselected、light/dark、背景5種類（bg-primary/surface/subtle/hover/active）。計(6×3+1)×2×5=190組。重複色を含む「状態と背景の組合せ数」であり190画面の実測ではない。

| 用途 | 文字 | 通常背景 | hover背景 | active背景 |
|---|---|---|---|---|
| primary light | on-accent | accent | accent-hover | accent-hover |
| primary dark | #0f172aの素材参照 | accent | #7baee0の素材参照 | #7baee0の素材参照 |
| secondary | text-secondary | bg-surface | bg-subtle | bg-hover |
| ghost/outline | text-primary | 透明・親背景 | bg-subtle | bg-hover |
| danger | danger-text（両テーマ） | 透明・親背景 | danger-bg | danger-bg |
| tab未選択 | text-secondary | 透明・親背景 | bg-subtle | bg-hover |
| tab選択 | lightはaccent、darkはtext-primary | link-active-bg | 選択背景を維持 | 選択背景を維持 |

selectedはhover/activeより背景・文字の優先度が高い。通常ボタンの押下中activeとtabの選択済selectedを混同しない。disabled/loadingは操作可能な状態より優先し、hoverの色変更を無効にする。loadingはラベルとスピナーが読めるよう通常の組合せを維持する案。disabledを文字コントラストの適合件数に含めないが、識別可能な見本確認は別途必要。

#0f172aは現行darkのbg-primary、#7baee0は現行darkのlinkと同じ素材値。ボタンを「リンクの意味」に依存させないため、新しい素材名をindex.css内に各1か所置き、既存の用途名とボタン用途名がその素材を参照する。命名案: palette-ink-deep / palette-blue-soft。既存のlinkやbg-primaryの見た目はこのalias化で変えない。値をもう一つ手書きする案ではない。部品のCSSにhex値を置かない。

primaryの前景とhover背景には部品用途のtokenを追加する。全体on-accent/accent-hoverを書き換え、他部品の外観を一括で変えることはしない。ボタン全体の角丸は既定6px（shape="pill" はログイン画面だけ。完全に丸い）、通常/hover/activeで寸法を変えない。 例外: 金型 EditorPage の保存（ADR-1074）。

#### 計算結果と修正理由

初期案のdanger dark文字f87171は、親背景bg-hoverで3.743、bg-activeで2.739となり通常文字4.5に未達だった。現行danger-text=fecacaへ切り替えた候補では190/190が4.5以上、最小5.064879620284947。dark primaryの旧hover背景との4.408未達も、上表の素材へ変更した候補で解消。

通常文字の基準は[W3C Contrast Minimum](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)。指定色の相対輝度から計算、比較時の四捨五入なし。画像・任意背景・祖先のopacity/filter・半透明overlayは対象外で、これらの上に透明ボタンを置く場合は専用surfaceを定義して再検証する。全画面のWCAG適合を宣言しない。

#### 実装時の確認

- approved state表からCSSを作り、実部品の計算済み文字色/合成背景を取り出して同じ基準で再測定する。静的SVGだけで合格にしない。
- focus-visibleは全variantで見えること、選択済tabでhoverしても選択状態が消えないことを試験。focus ringの色・太さ・背景との関係は次の部品詳細で確定する。
- Button.tsxのloadingが使うSpinnerはonAccentによる白固定がある。primary darkの前景と矛盾しないようButton内ではcurrentColorに追従させる接続を設計し、Spinner全利用先を無断変更しない。
- 日英の長い文言、iconOnly、disabled、loadingのサイズ・ラベル・フォーカスを確認する。190組の計算は操作試験の代わりにしない。

自己審査: 配色候補の指定色条件では合格。Button全体はREVISE（実部品・focus・Spinner・全利用箇所の対応未完）。PO承認済みの最終画像としては未登録。

### Q. Buttonのfocus・loading契約案

基準6e133572のButton.tsx:73はnative button、disabledはdisabled||loading、aria-busyはloading時true。:81でSpinnerのonAccentをprimaryに指定する。Spinner.tsxは現行label既定値が英語Loading。loading-animations.css:66はaccent色、:95はon-accent色で描画し、:538でreduced-motion時に回転を止める。

#### キーボードとフォーカス

- native buttonを維持し、Enter/Space用の独自onKeyDownを重ねて発火回数を増やさない。type/name/value/formと既存onClickの動作は移行表で維持する。type未指定を一律buttonへ変えるとフォーム送信が変わるため、利用箇所ごとに明示する。
- 全variantでfocus-visibleに2pxの実線、外側offset2pxを設ける案。色は部品用途tokenからtext-primaryへ参照。幅とoffsetの定義元はtokens.css。既存outline以外のvariantにも同じ方式を適用する。
- [focus色の10背景組合せ](../../handoff/design-system-recon/evidence-20260910/focus-color-pairs.json)で指定色の比率は最小6.916973995632248。これは輪郭色と背景の計算で、輪郭が隣の要素やoverflowに隠れない証明ではない。
- 2pxの間隔部分に親surfaceが見える前提。部品の外側4pxを親で切り取らない。表のスクロール端・モーダル端・隣接ボタンでTab移動し、輪郭が欠けないことを実表示試験に含める。
- disabled/loading時のnative disabledは今回維持。処理開始時にフォーカスがどう変わるか、処理完了後にどこへ戻るかは現物試験に含める。非同期完了時の自動focus移動を共通Buttonへ追加しない。ダイアログ遷移等の責務は既存の呼出側に置く。
- Buttonのvariant=tabは現行aria-pressedを使う選択ボタン。外観名だけを理由にrole=tabへ変更しない。本物のタブへ移すときはTabsの操作契約と一緒に移行する。

#### 読み込み表示

Spinnerにtone=inheritとdecorative=trueの正式な指定を追加する案。既存の既定動作は維持し、Button内部だけが指定する。inherit時は色の正本をButtonのcurrentColorに限定し、枠の一部をtransparentにして回転を示す。Spinner独自のonAccent白固定をこのモードには併用しない。装飾表示ではrole=status/既定Loadingラベルを出さずaria-hidden=trueとし、Buttonの名前とaria-busyを使う。

loadingText未指定時は元のchildrenを維持。指定時は翻訳済み文言を使用する。iconOnlyは操作のaria-labelを維持し、busyをラベルの代わりにしない。loading中のクリック・Enter・Spaceで業務処理を追加実行しない。これはloadingがpropsへ反映された後の契約であり、反映前の連打対策・API冪等性をButtonが保証するという意味ではない。

reduced-motion時の既存回転停止を維持する。静止してもラベル/aria-busyで処理中と判別できる。スピナー用CSSが実部品から到達するようにし、Storybookだけ専用CSSを複製しない。

受入項目: 6variantのTab/Shift+Tab、Enter/Spaceで各1回、type=submit/buttonの区別、loading/disabled時0回、busyとaccessible name、明暗で前景追従、reduced-motionで回転なし、overflow境界で輪郭の欠けなし。テストは未実行。指定色計算の合格と操作試験の合格を分ける。

公式資料: Context7未提供のため許可済み代替で[W3C Button Pattern](https://www.w3.org/WAI/ARIA/apg/patterns/button/)と[Focus Visible](https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html)を2026-09-10に確認。2px/offset2pxは本設計案であり、Focus Visibleの基準本文が指定する唯一の寸法とは説明しない。

### R. 表の共通化方式と保持する機能

全srcのnative table39か所を構文で再走査。[構造一覧](../../handoff/design-system-recon/evidence-20260910/table-structures.json)。セル結合属性を持つtable16、tfootを持つtable2、native入力/ボタンまたは対象イベントを持つtable28。共通DataTable内部も含む。カスタム部品内部の動作まで追跡する検査ではない。colSpanは空状態にも使うため、16をそのまま複雑な表の件数とは呼ばない。

#### 推奨する構造

既存DataTableは「列とデータを渡す便利な入口」として維持。その下に、表・ヘッダー・行・セル・合計欄の共通表示部品を置く。複雑な表はその表示部品を直接組み合わせる。どちらも外観CSSとトークンは同じものを参照する。

候補の配置: components/table/Table.tsxとTable.css。新しいデザインシステムやライブラリを別立てにしない。DataTable.cssの表外観をここへ移し、DataTable側には並べ替えやページ送り等の固有操作だけ残す。移行途中に2つのCSS定義を手編集しない。class互換が必要な間も一方から参照する。

| 表示部品候補 | 受け取る情報 | 部品が決めること |
|---|---|---|
| Table | accessible label、density、children | 枠・基本文字・スクロール枠 |
| TableHead/TableBody/TableFoot | 内容 | 適切なthead/tbody/tfootと共通背景 |
| TableRow | selected、disabled表示、stripe、イベント | 選択・ゼブラ・無効時の用途色 |
| TableHeaderCell | rowSpan/colSpan/id/scope/headers、align、列幅 | 共通余白・文字・罫線 |
| TableCell | rowSpan/colSpan/headers、align、内容 | 共通余白・罫線・縦位置 |

列幅は内容上の必要に応じて渡せるが、任意の背景色・角丸・内側余白・style/classNameは公開しない。列幅に許す表現とstickyの境界は既存の各表との対応を確定してから公開APIを固定する。propsを渡せるだけで全互換と判定しない。

#### 維持する具体的な機能

| 代表箇所 | 実物の構造 | 維持する契約 |
|---|---|---|
| products/ProductsPage.tsx:286 | 2段ヘッダー・1商品2行、選択セルrowSpan2 | 商品単位の選択・ゼブラ・名前sort・編集権限判定・並べ替えdrag/dropを維持 |
| quote-detail/QuoteDetailPage.tsx:175 | tfoot内colSpan6 | 小計・重量・送料・税・合計の値、表示順、書式を変更しない |
| invoice-detail/InvoiceDetailPage.tsx:305 | 上記と同型、換算行が条件付き | JPY/USD換算行の表示条件・数値・通貨を維持 |
| super-admin/ParseReviewPage.tsx:494 | 入力・商品候補展開・メモ別行、colSpan7 | 展開状態・選択商品・入力draft・skipped/isFinalの編集可否を維持 |
| components/DataTable.tsx:168 | 1段ヘッダー、通常1データ1行 | sort/select/pageの制御型props、空状態colSpanを維持 |

商品2行のゼブラはDOMのnth-childではなく同じ商品グループのstripeを2行へ渡す。rowSpanのある行の移動やhoverで別商品に見えることを防ぐ。チェックボックスクリックの伝播停止、並べ替え中の編集遷移抑止を接続表に含める。

不規則ヘッダーは各セルと見出しの関係をscopeまたはid/headersで明示する。商品マスタは同じ列の上下が別項目なので、単純にcolgroupと断定せずセル別headersの対応表を作る。表instanceごとにIDを分け、同じ画面に2表置いても重複させない。native tableをrole=gridへ変更しない。

在庫表については[ADR-093 在庫表等再設計](../../adr/ADR-093-inventory-table-product-master-redesign.md)の列集約・狭幅表示を保持する。ADR一覧には別のADR-093もあるためファイル名で特定した。全ての表へDataTable既定min-widthを強制し、個別仕様の狭幅表示を壊さない。

#### 移行順と検証

1. 共通表示部品を導入し、既存DataTableのpropsを変えず内部を接続。通常/空/選択/sort/pageの比較を実施。
2. 見積と請求のtfootを移行し、同じfixtureで全表示値と結合セルの位置を比較。
3. 商品2行表示を移行。1/2/3商品、選択、sort、drag、権限なし、長文・狭幅で比較。
4. ParseReviewを移行。展開/折り畳み、入力値保持、final/skipped、メモ・商品選択を比較。
5. 残りは39件の構造一覧へ利用目的と移行先を追記して小口移行する。

既存E2Eにはfrontend/tests-e2e/super-admin-parse-review.spec.ts等が実在する。存在確認だけで十分な試験とはせず、上記操作とのアサーション対応を確定する。API/保存値を変更せず、UIで送る値も移行前後で比較する。

公式根拠: [W3C irregular table headers](https://www.w3.org/WAI/tutorials/tables/irregular/)を2026-09-10確認。既存39表の実測とDataTableの実装を根拠に、外観共通部品を下層へ置く案を選択。外部企業事例はこの互換性の証拠にならないため不要。

自己審査: REVISE。Buttonのfocus/loadingと表の方式・代表5箇所の保持条件は具体化済み。Table公開APIの列幅/sticky・全39件の操作対応・実表示試験が未完。第一便CI取得エラー修正の設計合格は維持する。製品コードは未変更。

### S. 表の幅・スクロール・固定ヘッダーの契約案

対応先は[migration.mdのTB-01〜39](migration.md#2026-09-10-表39か所の移行対応案)。表の操作属性をonSelectまで再走査し、39/39へ移行先と維持する処理を割り当てた。自動生成の一覧だけで業務互換を合格にしていない。

#### 方式の整理

既存38表をDataTableのcolumns形式へ変換する作業は初回統一の必須条件から外す。Table表示部品で行構造・イベントを維持して置換する。既存DataTableも同じTable表示部品を使う。これにより外観の編集元を一つにしながら、業務処理の移植量を抑える。将来のDataTableへの整理は必要になった時の別便。

#### 公開する配置指定

- Tableのdensityはcompact/default/relaxed。幅の方式はcontent（内容に合わせる、table-layout:auto）とfixed（列定義に従う）の2つ。全体幅は100%。既存DataTableはcontentと現在のcomp-table-min-width=480pxを維持する。
- 生tableからの移行は現在の幅指定を最初に記録。480pxを全てへ強制しない。minWidthは共通の登録値名を渡し、ページ独自の直接指定を増やさない。
- 列のwidth/minWidthは列データとして扱う。現在のDataTableColumn.width文字列の公開互換は第一移行で維持し、後続の型制限へ勝手に混ぜない。Table表示部品の新規入口は登録列幅tokenとautoを基本とする。データに由来する可変幅は所有部品登録が必要。
- 外側の余白・配置はページのコンテナで決める。内側の色/文字/罫線/角丸/セル余白はTable側だけが決める。任意のclassName/styleで内部へ上書きしない。

#### スクロール枠

TableViewport候補をTable表示部品群に含め、角丸・枠線・overflowをこの枠へ一度だけ置く。table自身にoverflow:hiddenを置かない。既にページに枠がある場合はその枠を置換し、スクロール枠を二重に増やさない。

- 通常: 横スクロールを必要時だけ許可。縦の高さは内容。
- 高さ制限あり: 外側レイアウトが使える領域を渡し、Viewportがその中でoverflow:autoを管理する。全ページ共通の固定高さにしない。
- 初期互換値: Productsはcomponents.css:293のmax-height calc(100vh - 18rem)、ParseReviewはParseReviewPage.css:117のcalc(100vh - 22rem)。この差は表示領域の差として登録し、ページCSSが表内部を上書きする理由にはしない。
- 18rem/22remは既存の予約領域であり、最適な画面高を実測した値とは称しない。小さい高さや拡大表示で領域が潰れる場合の対応は実表示の受入で判定する。

#### 固定ヘッダー

- TableHeadにsticky指定を公開し、TableViewportの上端へ固定。2段ヘッダーはthead全体を固定して、2段目のtop位置をページで手計算しない。
- 不透明な共通ヘッダー背景・共通のz-index・下辺の罫線をTableHead自身で定義する。表示行が透けたりdropdownより前へ出たりしないことを確認する。
- Productsの現行thead stickyとParseReviewの現行th stickyを共通契約へ揃える。ParseReviewでは実装方式が変わるため同値置換とは呼ばず、見出しの位置・罫線を画像で比較する。
- 縦スクロール開始前/途中/末尾で、ヘッダーがViewportをはみ出さず固定されることを確認。横スクロールでは見出しと列の位置が一致することを確認。
- 商品2行のrowSpanセル、長文ヘッダー、メニュー/入力のフォーカス、本文と表が並ぶParseReviewの左右配置を試験する。

[CSS Positioned Layout Level 3](https://www.w3.org/TR/css-position-3/#sticky-pos)のstickyとscroll containerの関係を2026-09-10に確認。参照した版はWorking Draftであり、これだけでブラウザー実装互換を証明しない。Context7未提供のため許可済み代替を使用。既存CSSの実物と実表示試験を併用する。

#### 自己審査

REVISE。39か所の移行先と操作属性の対応を保存し、既存構造を維持する移行方式・代表2表の固定表示契約を確定。全表の装飾属性→共通props対応、実表示、各便カードは未完。実装の範囲を曖昧なまま発行しない。第一便CI設計のAPPROVEは維持する。

### T. 表の装飾を共通指定へ移す契約案

根拠: [表内属性の記録](../../handoff/design-system-recon/evidence-20260910/table-appearance.json)。39個のnative table内のtable/thead/tbody/tfoot/tr/th/tdにはstyle180属性、className59属性。180はプロパティ数・違反数ではなく、外側配置・列幅・動的値も含む。data-testid28、商品stripe属性2は別集計。

追加経路: CompaniesPage.tsx:422とContactsPage.tsx:414がDataTable.rowClassNameでrow-pending-dedupを渡す。components.css:429付近で警告背景と左線、hover時は通常row-hoverへ戻る。native table39件だけでこの入口を見逃さず、2呼出しを対象に加える。

#### 基準案

component-standard.md §9の角丸8px、横余白16px、行高さ32/44/56pxを継承。高さは長文を切り捨てる上限にしない。本文font-base、見出しfont-sm・semiboldを共有する案。compact/default/relaxedの縦余白は4/8/12px。現行DataTable本文font-smと個別12/13/14px等からの差は意図した変更として比較画像へ出す。

背景bg-surface、見出し背景bg-subtle、罫線border、本文text-primary、補助と見出しtext-secondary。指定色と実表示の通常文字4.5以上を受入条件とし、現行text-mutedを無条件に正解にしない。値は色/非色token、見た目の組合せはTable共通CSSの一か所で管理する。

#### 共通指定

| 対象 | 許可する指定 | 現行から移す内容 |
|---|---|---|
| Cell/HeaderCell | align=start/center/end | 左/中央/右寄せ |
| Cell | emphasis=normal/strong/total/secondary | 太字・合計強調・補助文字 |
| Cell | tone=normal/success/warning/danger/critical | 正負差・未解決件数・診断の強調 |
| Cell | wrap=normal/nowrap/ellipsis | 折返し・1行・末尾省略。完全な値へ到達する表示手段を維持 |
| Cell | numeric=true | 桁揃え。丸めや通貨書式は既存処理を維持 |
| Row | state=normal/inactive/archived/skipped/zero-stock/pending-review | 無効・廃止・除外・在庫0・重複確認の外観 |
| Row | selected/stripe/clickable/draggable | 選択、商品単位ゼブラ、pointer/grab |
| Row | groupPart=single/start/middle/end | 商品2行・メモ行の区切り |
| Cell/HeaderCell | columnRole=selection/actions/content | 選択列幅・操作列nowrap。列幅詳細は§S |
| Empty | columns/children | 空状態colSpan・中央寄せ・余白 |

外側marginはレイアウトへ移す。内部styleのspread/関数戻り値は共通部品へ透過させない。id/headers/rowSpan/colSpan/aria/data-testidとイベントは維持する。セル内の画像・バッジ・入力の外観は各部品の責務にする。

#### 状態の優先度

操作禁止は既存input/buttonのdisabledと業務条件で維持。row.stateだけで操作禁止としない。
zero-stock/pending-reviewは用途背景を保持し、hoverで警告の意味を消さない。pending-reviewの現行hoverが通常色へ戻る点は変更として記録する。
selected単独はinfo-bg。状態背景と選択が重なる場合は状態背景を保ち、選択欄と先頭の共通選択線で示す。
inactive/archived/skippedは行全体opacityを使わず、共通の背景・文字・既存ラベルで区別する案。操作可能な子まで薄くして読みやすさを落とさない。新しい業務上の意味を勝手に追加しない。
複数行の同じ商品/明細はgroup状態を共有。start/middleは下罫線なし、endで区切る。隣接行を別の商品と誤認しない表示を試験する。

#### 意味と判定条件の保持

TcgParallelReportPage.tsx:106のdiffColorはdiff>0がsuccess、diff<-5がcolor-error、-5以上0未満がdanger、0がtext-secondary。toneへ移す場合も閾値を維持する。DiagnosticsDrawerはisHighlighted、TcgLineImportPageはunresolved_count>0の条件を保持する。
統合先を選ぶTB-04〜06は現行warning-bgだが、意味は選択なのでselectedへ統一する提案。TB-11はi<3の順位強調をstrongへ。合計はtotal、換算はsecondary。計算・表示順は変えない。

#### 上書き入口を閉じる手順

rowClassNameの2呼出しをrowState(row)のpending-reviewへ接続してからrowClassNameを外す。DataTable.classNameも利用先を照合し、配置は外側へ移す。旧CSSが内部を上書きできるままCIへ統一完了を登録しない。
各TBの旧style/classを上表prop/外側配置/列幅/専用子部品へ対応付ける。tone/stateの全値、選択との組合せ、明暗・長文・空状態を見本に載せる。

自己審査: REVISE。39表の装飾と追加2経路を確認し、共通props・意味・優先度を設計。DataTable外観入口の全利用先照合と各属性の対応・実表示は未完。第一便CI設計APPROVEを維持。製品未変更。

保存時の記録: 省略表示の候補名にDB命令と同じ単語があり、PreToolUseガードが拒否した。文書のprop候補名をellipsisへ変更。許可解除・DB操作・ガード変更なし。


### U. 表の装飾移管先と上書き入口の照合結果

[属性別の移管先239件](../../handoff/design-system-recon/evidence-20260910/table-appearance-mapping.json)を作成。TA-001〜239に元ファイル/行/属性/式と移管先案を記録。style180＋className59。省略表示・行状態等の提案であり、実装結果ではない。thStyle/tdStyleは実物の定義を読み、rowStyleは商品廃止時のopacity代入を確認して分類した。

Cell.valign=top/middleを許可し、上寄せがある取り込み履歴等を一律中央へ変更しない。ColumnSpecの列幅・本文の意味によるemphasisと、全表共通の文字/余白の基準を分ける。属性の移管先239/239は、値や動作の実表示検証239/239を意味しない。

既存のsrc直接DataTable参照23個の明示属性にはclassName/style指定0、rowClassName2を確認。2個はCompaniesPage/ContactsPageのpending_dedup_review条件。明示属性の照合であり、任意の動的spread・外部importからの参照を証明する値ではない。

移行便は次に分ける。
1. Table表示部品と全状態の見本を作り、DataTable内部だけ接続する。
2. 上記2画面をrowStateへ移し、rowClassNameの公開口を閉じる。classNameを公開APIから外す際はtscで全呼出しを検査し、動的な使用が出れば対応表に戻す。
3. TB-01〜39/TA-001〜239の対象を小口移行し、旧CSSと装飾styleがその範囲で0になったことをCIへ登録する。

実装前の確認カードは正式lint通過済み。design-partner.mdの事前実測手順は実装役からの確認結果を要求するため、同じ設計担当の再測定を他者の報告として代用しない。別AIはPOが委任するまで起動しない。

自己審査: 全件の移管先整理は完了。全体設計はREVISE（実表示・新しい部品propsの最終受入・後続ADR整合・CI登録変更の運用未検証）。第一便CIの設計APPROVEを維持。製品実装未着手。


### V. 最新の実施順序（PO指定）

全体設計を先に完成させる。共通定義・移行・受入方法の確定と設計審査の後に画面統一を実装し、CI追加・補強は最後に行う。CI誤合格防止の先行実装は行わない。§N以降の「第一便CI」は過去の順序であり、本節が実施順序を更新する。既存CIは維持する。根拠: EV-20260910-FRONTEND-MOLD-13。

PRマージ・デプロイまでの依頼は受領。未承認の外観案、実表示、全体設計審査の残件を推測で完了にせず、必要なPO判断を得てから進む。


### W. 材料の互換制約と委任の現在地

[アイコン・グラフ実物照合](../../handoff/design-system-recon/evidence-20260910/icon-chart-audit.md)を受領。ICONの5値はCSSを手編集元とし数値TSへ生成する設計を具体化する。PlatformIconの数値計算を保つため、ICON自体をCSS文字列へ変更しない。生成器の仕様は未確定で、実装可能とは判定しない。グラフの残量色はページで文字列加工せず用途色へ集約する案。テーマ切替の実表示・ライブラリの受入形式を確認してから方式を確定する。

POは実装・レビュー担当への委任と、検証後のマージ・デプロイまでの続行を許可した。これは未確認事項を完了にする許可ではない。全体設計が合格してから実装役を起動する。CIは最後。実表示を確認する指定ツールが未提供のため、代替のローカル検証経路を確認中。


### X. 画面確認と実装前の重複調査

PO指定により、目視確認は完成後にPOが実施する。ブラウザー指定ツール不在は実装前の停止理由から外す。自動検証とコードレビューを維持し、目視だけはPO確認待ちと記録する。

既存OPEN PR7件の調査により、色/アイコン/Select/色検査の既存案との対応が未整理と判明した。全体設計はREVISEを維持。既存PRの差分を再利用する範囲と今回案に置き換える範囲を確定後に実装カードを発行する。詳細: EV-20260910-FRONTEND-MOLD-15、overlapping-prs.json。


### Y. 統合範囲と原因を追えるマージ順（PO指定）

PO原文: 「今回のフロントエンドのSSOTに関するものはまとめられるものはまとめて良い、ただし不具合発生時に原因が分かるように分離したほうが良いものは分離して順番にマージしてくれ」。既存PR7件との重複を理由とする停止を解除し、差分採用の調査を進める。

採用判断はPRタイトルや古い承認表記だけで行わない。各PRのmerge-base→HEADの差分を特定し、現在mainの実物と比較する。現在mainと古いbranchのtree差分全体を適用しない。既反映の変更は重複適用しない。現在の別機能の修正・作業中の変更は保持する。

順序:
1. 調査・全体設計・移行の根拠を文書PRへ保存。未審査部分を承認済みとは表記しない。
2. 材料の編集元一本化。色の同値alias、用途色、非色token、数値アイコン生成を責任別に分ける。配色・意味を変える変更を同値aliasへ混載しない。
3. Button/リンク外観・Toggle・入力本体の共通化。入力値/ref/submit/イベントは保持。利用先移行は部品ごと小口PRに分ける。
4. Table表示部品・DataTable内部を接続し、39表の対応表で順次移行。行結合・選択・編集・並べ替えは保持。
5. Card/Badge/Tabs/overlay/空状態と特殊用途の所有元を集約。業務処理・フォーカス仕様の変更が必要なら別修正として扱い、外観集約へ混載しない。
6. 全対象のコード/自動検証結果を確認後、最後にCIを追加・補強。既存CIはそれまで維持。

各PRは変更前のmain SHA、採用した旧PRの差分、対象ファイル、維持する操作、検証コマンド/出力、戻し対象のcommitを記録する。前PRのレビューと必須チェックが通りマージされた後、そのmainから次PRを作る。マージ方法はmerge commit。旧PRのcloseは同等の変更の採用/不採用理由と後継PRが確定した後に行い、理由なく閉じない。

目視は完成後にPOが担当し、PO確認待ちを明記する。CI/自動テストをPO目視で代用しない。全体設計の自己審査REVISEは未調査の意味分類・公開API互換と旧PR採用表を詰めてから再判定する。


## 文書保存時の受け入れ基準

調査正本: docs/handoff/design-system-recon/recon.md。以下は調査・設計草案を保存する文書PRの受入条件であり、製品実装の合格とは区別する。全体設計の未決事項は残件として明記する。

| 基準 | 検証方法 |
|---|---|
| 根拠ファイルがPRに含まれる | git ls-treeと参照先の実在を照合 |
| 製品変更が混ざらない | mainとの差分でfrontend/backend/scripts/workflowsが0 |
| 台帳で最新の合意と未完を区別 | 最新の実施順序・PO目視移管・旧PR採否を照合 |
| 証拠の構造を壊さない | JSON解析とTSV全セルの読み戻し一致を確認 |

### Z. 実物照合後の共通部品契約（2026-09-10、設計担当案）

本節は§A〜Yの調査から導いた最新の実装契約案。PO発話の代筆ではない。全体設計の自己審査は末尾で別判定し、文書保存・個別仕様の確定を製品完成とはしない。基準main `d715d998877e899206ba9bb4f82c726fc3175b30`。`git diff --name-only 3bdf33d5 HEAD -- frontend scripts .github` の出力0で既存入力調査の製品基準との一致を確認。

#### 分離する理由と責任

材料値、部品の外観、画面の業務処理を別の責任にする。SSOTは全てを1ファイルに詰める意味ではなく、同じ値・同じ外観の手編集元を1つにする意味。色はindex.cssのテーマ別定義、寸法はtokens.css、アイコン名はconstants/icons.tsx、各部品の外観は各部品CSSを正本とする。ページは値の写しを持たず、用途名・部品propsを参照する。既存ファイルを活用し別のデザインライブラリは導入しない。

同値の色aliasとアイコン数値生成を別PRとし、配色変更はさらに分ける。Button本体と利用画面、入力本体と利用画面、Table本体と各表、Overlay外観と業務イベントを分ける。各PRで問題が起きた場合、そのPRのmerge commitと依存する後続便が戻し対象。前提を含むPRだけ単独で戻して後続を壊さない。変更対象を共有する便は並行マージしない。

#### 入力本体：DOMと値の互換

根拠: [全577要素・属性の調査](../../handoff/design-system-recon/evidence-20260910/input-semantic-audit.md)、同名JSON。実測577は共通部品内部3を含む。8か所のref、onChange566/onBlur39/onKeyDown10/onFocus6、全74selectのchildrenを記録した。

- TextField.tsx/Textarea.tsxに裸のTextFieldControl/TextareaControlを公開。Select.tsxの既存SelectControlを拡張。裸の部品は元と同じinput/select/textareaを1つ返し、div/labelを増やさない。既存ラベル付き部品はその本体を使用し、classNameが外側divに付く既存仕様を維持する。
- React18のforwardRefでnative DOM自体を返す。関数refも転送する。DataTableのindeterminate、検索欄のgetBoundingClientRect、添付のclick/files、送信欄のfocusを保存する。ImperativeHandleで別オブジェクトに置き換えない。
- native属性・イベント・value/defaultValue/checked/defaultCheckedを同じ要素へ渡す。未指定を空文字やfalseで補わない。typeのurl/text、email/text、number/text分岐は元の式を維持する。数値化・整形・API呼出しを共通部品へ移さない。
- SelectControlはoptionsモードとchildrenモードを排他的な型にする。既存options/placeholder処理は維持。childrenモードは元のReactNodeをそのまま出力し、選択肢・空値・disabled・順番・key・value・条件分岐を再生成しない。placeholderの選択肢も新設しない。
- size=sm/md/lgは部品寸法。input/selectのnative数値sizeはnativeSizeで受け、同要素のsizeへ渡す。textareaはnativeSizeを受けず、rows/colsを維持する。既存明示native sizeは0だが型の意味を混ぜない。
- CheckboxControl43とToggle8を区別する。RadioControl7、RangeControl1、FileInputControl4、ColorInputControl2は別の専用owner。ファイル入力へvalueを追加しない。色選択のデータ値はUI色トークンへ置き換えない。

#### 入力外観：上書き口を限定

色・枠・角丸・文字・focus/disabledはFormField.cssが所有する。角は1行の入力欄・選ぶ欄が完全に丸い（comp-input-radius=radius-full）、複数行の欄が12px（comp-textarea-radius）、チェック欄は6px（comp-checkbox-radius）。タブ型の選ぶ欄（tabbar・tab）と枠のない欄（embedded）は変えない。丸い欄の左右余白は最小12px（space-3）。ログイン画面（login variant）は高さ56px（comp-input-height-auth）・左右余白20px（login-round-inputs/design.md）。154のclass属性と60のstyle属性（138プロパティ）の移管先は入力JSONで追跡する。利用元の任意class/styleによる内部外観上書きを最終公開APIに残さない。 例外: 金型 EditorPage の中の欄は種類 `editor-filled`（角 `--radius-sm`・塗りの地・ADR-1074）。使う場所は `frontend/src/components/editorVariantUsage.test.ts` が止める。

| 本体props | 契約 |
|---|---|
| invalid?: boolean | 既存エラー条件のまま外観へ接続。aria-invalidは既存の明示属性を透過し、自動付与/上書きしない。TextFieldControl は AY-2x で実装（class comp-field__input--invalid、variant="standard" で保証）。:2369 の繰延分 |
| status?: normal/saved | 保存完了表示の既存条件を使用。invalid優先 |
| textStyle?: normal/secondary/code、emphasis?: normal/strong | 既存文字の用途を表す。任意font/color値は受けない |
| appearance?: standard/embedded | TextFieldControl/TextareaControlだけ。embeddedは親が枠を所有。本体に枠を重ねない。SelectControlの既存field/bareは別契約として維持 |
| leadingInset?: boolean | TextFieldControlだけ。既存の外側アイコン分の余白を確保し、input内にアイコンを描画しない。既存アイコンDOMは外側ownerに残す |
| emptyDatePlaceholder?: boolean | 空の日付だけ既存のネイティブ文字非表示を維持。値ありで非表示にしない |
| resize?: none/vertical/both | textareaだけ。未指定は現行本体の規則を維持 |
| visibility?: visible/sr-only/hidden | FileInputControlだけ。既存のsr-onlyとdisplay:noneを混同しない |

配置用の幅・最小高さ・余白・flexは元のDOM上で維持し、同値の名前付き配置tokenに移す。公開口は意味のある配置classの登録に限定し、登録CSSに色・枠・文字の宣言を禁止する。表の列幅は列の所有元へ接続し、入力ごとに列幅の写しを持たない。既存field-h-md/field-w-sm/mdの適用先が外側divかnativeかを変えない。定義のない旧classの見た目を名称から創作しない。

Checkboxのデータ由来accentColorは用途が限定されたdataColor入口へ移す。通常UIの固定色をこの入口で免除しない。Toggleは既存8件の状態式・通知許可・終日時間の処理をそのまま利用する。レール44×24px（PO 2026-10-15 決定、幅 --size-toggle-w）、つまみ18px、端の間隔3px、ON時移動20px。操作領域44×44は未着手（§AY-3b）。CheckboxControl は §AY-4a で新設（dataColor は AY-4c。AY-4c-2b で実装済み）。

#### ボタンの操作契約

根拠: [411件の分類・対応](../../handoff/design-system-recon/evidence-20260910/button-semantic-audit.md)。通常操作とタブ・絞り込み・会話選択・カレンダー座標操作を分類し、全native buttonを通常Buttonへ置換しない。

Buttonはnative buttonを維持し、forwardRefとnativeイベント属性を透過する。type省略143件へ一律type=buttonを追加しない。既存submit61、外部form4、stopPropagation18の契約を保持する。disabled/loadingや送信ガードを外観統一のために書き換えない。ButtonLinkはnative anchorの外観共有であり、href/target/rel/downloadと通常のリンク操作を保持する。anchorにbuttonのdisabled属性を付けて無効化できたとは扱わない。

Button外観はButton.cssを唯一の定義元にし、components.cssの重複btn宣言は利用先移行と整合して削除する。寸法mdはfield-h-md=36pxを用いる統一案で、既存btn-min-height-md=40pxと同値の移動ではない。iconOnlyは28/36/44pxの正方形、角丸6px（shape="pill" を除く）。通常lgのmin-height48pxがiconOnlyを押し広げないようmin-heightも同じ値にする。モバイルでは幅・高さ・最小高さをすべて44pxにする。通常ボタンとアイコンだけのボタンを同じ寸法計算で処理しない。

フィルターをTabsのroleへ変えない。Tabsはパネル切替だけ。再クリック解除するフィルターと解除しない選択を別の状態契約として維持する。FedexのcurrentTarget.closest、カレンダーのgetBoundingClientRect、DataTableのtarget.closestが依存するDOM・イベントを維持する。外側配置は入力と同様の限定された配置入口で扱う。

#### Overlay：共通の見た目と異なる開閉動作

通常Modal/Drawerとloading配下の同名部品を名前だけで置換しない。共通header/title/body/footerの外観をcomponents/Overlay.cssへ集約し、各既存CSSは位置・サイズ・アニメーション・モバイル配置を保持する。

通常Modalは閉じるとunmount、loading Modalは閉じてもmountする既存差を維持する。通常Modalのtitle:string必須とloading Modalの任意ReactNodeを維持する。通常Drawerのfooter/fullpage/testidとloading Drawerのaria-hidden/SSR guardを維持する。閉じるボタンの新設、focus trap、Esc、body lock、複数重なりの修正を外観PRへ混載しない。特殊ダイアログへ通常Modalの動作を自動注入しない。

#### アイコン数値生成の仕様

tokens.cssの--icon-sm/md/base/lg/xlを手編集正本にする。constants/iconSizes.tsは生成物とし、ICONの5キーとIconSize型を維持する。現行14/16/20/24/48の値を変更しない。PlatformIconのMath.roundによる比率計算を壊すためCSS文字列を渡す案は採らない。

生成器はfrontend/scripts/generate-icon-sizes.js。PostCSSを直接devDependencyへ宣言し、lock更新を同じPRに含める。トークン値はトップレベルの単独:root宣言に各1件、正の有限px数値だけを受理する。対象5名の欠落・重複・条件内再定義・別selector再定義・式/別単位・CSS解析失敗は非ゼロ、出力を書き換えない。全項目を検証した後に同一ディレクトリの一時ファイルへ一定順序・一定書式で書き込み、成功時だけrenameで置換する。同値なら書き込まない。

通常コマンドは生成、--checkは書き込まず完全一致を検査する。dev/buildの開始前に生成を接続し、開発中のtoken変更後は再生成して数値利用元を更新する。常駐watchは今回増設しない。最後のCI便で--checkを接続し、生成忘れを不合格にする。既存check-icon-syncは移行中維持し、未実装の--fixを生成済みと呼ばない。

生成器試験: 現行5値一致、同入力で同出力、値1つ変更で対応キーだけ変更、欠落、重複、条件再定義、rem/var/calc、壊れたCSS、出力不能、--check不一致で変更0。失敗時に以前の有効な生成物が残ることも確認する。

#### グラフ：用途色の直接参照

Dashboardの実績と残量は--chart-actualと--chart-remainingへ集約する案。実績はaccentのalias、残量は現行のalpha40相当をテーマ別の用途色として定義し、ページで文字列を連結しない。Bar.fillへvar(--chart-actual/remaining)を渡す。数値集計・tooltip・軸・ラベルは変更しない。

採用根拠はRecharts3.8.1実物のBar→RectangleのSVG props透過と公式同版ソース。DOMへfill文字列を透過する経路を確認したが、PO目視の代用とはしない。実装時は明暗切替でfill属性がCSS参照のまま、固定6桁色へ戻らないことをテストし、生成された画面の最終目視はPO確認待ちと記録する。

#### 資料と確認の限界

Context7 MCPは利用可能ツール一覧に存在しない。PO許可の代替として2026-09-10に[React forwardRef公式](https://react.dev/reference/react/forwardRef)、[PostCSS API](https://postcss.org/api/)、[Recharts3.8.1 Rectangle](https://raw.githubusercontent.com/recharts/recharts/v3.8.1/src/shape/Rectangle.tsx)を確認。Reactの現行文書は19の注記があるが本製品は18のためforwardRefを用いる。採用版を今回更新する判断ではない。企業の改善率は今回のDOM互換の証拠にならないため外部導入事例は使わない。

#### 今回の自己審査

REVISE。入力の全属性と参照先、ボタン分類、生成器の失敗条件、Overlayの既存動作を具体化した。残るCard/Badge/Tabs等の全公開API・全ボタン外観対応・最後のCI所有元と動的CSSの検査契約を照合中。未決を実装担当の独断へ渡さない。PO目視は完成後であり、目視待ち自体を設計停止理由にはしない。製品実装未着手。

#### Card・Badge・Tabs・EmptyStateの公開契約案

[実物照合](../../handoff/design-system-recon/evidence-20260910/remaining-components-audit.md)では既存製品使用はCard3/Badge10/Tabs0/EmptyState0。部品が存在するだけで旧class経路の移行が済んだとはしない。§A以前の「追加作業不要」という過去記載を全体完了の根拠にしない。

Cardはasをdiv/section/articleだけに限定し元のタグ・children・native属性/refを維持する。interactiveは外観であり、既存にないrole・tabIndex・キー操作を自動追加しない。状態付きカードは用途別adapterで条件を保持し、共通surfaceへtone/outlineToneを渡す。bottleneck/urgent/step done/completeを同じactiveに潰さない。既存Card3件のうち2件のmarginBottomは共通の配置入口へ移す。

Badgeはspanのままtitle/aria/data/events/refを透過。表示文字や業務ステータスを共通部品へ埋め込まない。同値移管の見た目は現在のbadgeVariantと実CSSの対応を使い、既存statusPresentationへ表示用写像を追加する。prospectRankの仮Cはbucket=neutralでも現行pendingがwarning色のため、warning表示を保持する。論理bucket/API/ラベルを変更しない。appearanceにplain（枠/背景なしの数値・注釈）とcount（未読数）を追加する案。未読数の絶対配置は利用先の配置責任、桁数増加を切り捨てない。role.color等のデータ色は専用adapterが既存の背景式とvar(--on-accent)の前景をdataBackground/dataForegroundへ渡し、Badge素材を利用する。前景の自動算出や値補正を新設しない。通常UIの固定色をdataColorに流して免除しない。

Tabsはパネル切替だけに使用。既存items/activeKey/onChangeとdisabled/count=0表示を維持する。onChange(key,event)へReact.MouseEvent<HTMLButtonElement>を変換せず第2引数で渡し（event.nativeEventへ変換しない）、既存のkeyだけを受けるcallbackも互換維持する。項目別onClickは追加しない。既存イベント処理とkey更新を利用元の1つのonChangeへ元と同じ順序で移し、1クリックにつき1回だけ呼ぶ。disabled時は呼ばない。aria-controls/panelIdは実在パネルと接続する場合だけ付ける。ページ移動・絞り込みは用途別adapterで既存nav/button/anchorの意味を保持して外観だけを共有する。新しい矢印キー選択やフォーカス自動移動をこの外観PRで追加しない。

EmptyStateはdiv本体のaria/data/testidを透過し、title/descriptionは既存string型とp要素を維持する。ブロックを含む既存詳細は新しいdetails?:ReactNodeをdiv内に出力する。pをtitle/descriptionへ入れず、元の詳細DOMをdetailsへ保持する。TableEmptyがtd/colSpanを所有し、その内側に表示を置く。loading配下の互換入口は旧truthy条件を維持し、通常部品の!=null条件との差を失わない。InboxKartePanelの同じright-panel-empty classでも会話未選択とloadingProfileは別の用途であり、後者は待機表示の共通部品を使う。

#### 最後のCIの方針更新

CIは全体の画面移行後に設置する。今回の合格条件は全対象に未移行0・検査不能0。一時的なbaselineや件数増加だけの判定で移行完了を示さない。所有元は完全moduleパスとexportとnative要素種類で限定し、componentsフォルダ丸ごとの免除はしない。装飾値の正本と部品の所有CSSへの参照を検査する。

旧check-ui-governance.jsの22ケースにはui-allow免除やtable非検出の期待が含まれる。したがってci-guard-design.mdの「旧22期待を維持して読取だけ修復する」案を最終CIへそのまま適用しない。最終全件検査で取得不能をexit2へする契約を継承し、旧期待の変更はADR-144改訂案と対照試験へ明記する。先行CI実装は行わない。

任意のJavaScriptの意味・全divがカードかをCIだけで完全判定するとは約束しない。公開API型、限定された構文検査、移行表、コードレビューを組み合わせる。動的座標・顧客色・HTML表示には既存用途の専用adapterを設けるが、新しい値補正・fallback・業務上の制限を外観統一へ混載しない。新しい本人認証APIや承認操作は今回増やさない。

上記は設計案の補完。特殊用途の全件写像とCIの有限な検査契約を照合中であり、全体自己審査REVISEを維持する。


#### CSSの限定照合による補完

[selector対応表](../../handoff/design-system-recon/evidence-20260910/selector-impact-audit.md)は今回変更するclass/nativeタグに該当する314候補・27 CSSファイルを対象とした。:not内のcheckbox/radio指定を肯定条件と取り違えた初版4件を、設計担当の指摘とselector構文の再解析で訂正。修正後の表を正本とし、無関係な全selector照合を完了条件に膨らませない。

- CSSI-0209: InboxのTextareaControlはembedded/resize=none。枠0・padding0・transparent・line-height1.4を共通入力用途へ、flex1/min-width0を同nativeの配置入口へ移す。
- CSSI-0231: 右パネルSelectControlはindicator=none。現行appearance:noneと矢印なしを維持し、矢印DOMや外側wrapperを追加しない。
- CSSI-0233: 右パネルTextareaControlはresize=none、最小高さは同nativeの配置入口で既存inbox-textarea-min-hを参照。
- CSSI-0038: DataTable選択欄の外観はCheckboxControlの所有へ移し、indeterminateと選択処理は保持。
- karte-toggle-btnの表示/非表示と1279px条件は同buttonの配置専用classに維持する。

状態Cardの追加契約: doneはemphasis=mutedで既存opacity-muted、urgentは左3px danger、completeは全周2px accent、bottleneckはwarning枠と既存hover/focus accentを保持。全て既存条件の写像であり、状態を統合しない。Table行のopacity変更案をCardへ流用しない。


#### 限定文書レビュー4指摘の修正

leadingInsetは余白だけでnative1要素契約を維持する。SelectControlのappearanceは既存field/bare、既定bareを維持し、fieldの既存wrapper幅/size条件とbareの幅autoを保存する。TextFieldControl/TextareaControlのstandard/embeddedをSelectへ横展開しない。Selectのindicator=noneは両appearanceで矢印を消す独立軸、未指定は各既存表示を維持する。

TabsのbuttonAttributesはnative属性からrole/type/aria-selected/disabled/className/style/onClickを除外する。これらは本体が所有する。onChange(key,event)だけがクリックの処理入口で、既存callback内のpreventDefault/stopPropagationをそのまま保存する。新たにdefaultPreventedでkey更新を自動抑止する仕組みを設けず、既存利用元の処理を一度だけ呼ぶ。aria-controlsとdata-testid等は項目属性で透過する。

配置入口はlayoutClassName?:stringに統一し、共通部品のclassName/styleを最終公開APIから外す。文字列の各classに対応する配置宣言が検査対象CSS内に存在し、配置の許可propertyだけであることを最後のCIが確認する。途中移行中のclassName互換口は全利用先移管後に閉じる。既存FieldのlayoutClassNameは外側div、裸Control/Button等は同nativeへ付ける。任意装飾classを配置名と言い換えて免除しない。

EmptyStateのdetailsはdescriptionの後・actionの前のdiv。未指定ならDOMを増やさない。既存string表示/条件を維持し、詳細ブロックがない移行先へ不要なdetailsを追加しない。


#### 動的な配置・色と最後の検査の責任

[最後のCI契約と27受入ID](../../handoff/design-system-recon/evidence-20260910/final-ci-contract-audit.md)、[動的指定172項目](../../handoff/design-system-recon/evidence-20260910/dynamic-style-fixed-audit.json)を設計入力とする。113は共通外観、38は既存の配置/幅/数値処理、13は利用者色の既存入口、8はカレンダー用途色に割当済み。172はstyle属性数や違反数ではない。位置計算を全て新しいadapterへ寄せず、元の関数・式を保持する。

共通部品への自由なstyle/classNameは移管後に閉じ、一般ページの配置styleは維持する。座標のclamp/fallback等を新設しない。既存のrole/owner色は実在する関数とpropertyを限定した名前付き入口で受ける。新たな独立ラッパーは不要。完全パス+exportName+必要な既存implementationBindingの登録で、同ファイルの別機能へ許可を広げない。

CheckboxControlの寸法は既存--size-checkbox=16px、smは--size-checkbox-sm=14pxを参照する。既存のnative選択挙動、indeterminate、入力name/valueを保持する。RadioControlはradioのnative挙動を維持し、チェックボックス/トグルへ置換しない。

各実装便の台帳には元の対応ID、最終module/export/必要なimplementationBinding、所有CSS、nativeTag/type、実行した検証を記録する。これは最終CI登録への入力であり、未移行を許すbaselineではない。最後に対応表の全IDと実装済み台帳を突合し、未移行0・対応なし0を確認してから登録表を確定する。実装前の設計段階に実行結果や生成後行番号を創作しない。


#### Icon/Spinner最終契約と名前の固定

[Icon/Spinnerの実物照合](../../handoff/design-system-recon/evidence-20260910/icon-props-final-audit.md)を受領。通常Iconの外部styleは1件だけで同SVGの配置classへ移す。外部color/ref/spreadは0だが既存forwardRef契約は保持。PlatformIconの数値sizeと丸め式、LeadChatIconの数値20は保持する。通常Iconのstyle/colorとSpinnerの未使用color入口は、全参照0確認後に閉じる。PlatformIcon内部のwidth/height計算は許可する名前付き所有元に残す。

mailのwhiteはindex.cssの新しい用途名--icon-platform-mailから既存--on-accent（両テーマ#ffffff）を参照する。調査案の--on-solidは現在存在しないため、その参照だけを追加する実装は採らない。画像URL/比率/altと既存DOMはこの同値移管で変えない。

Spinner tone=inheritはonAccentより優先し、全枠currentColor・上辺transparentで回転を示す。通常/onAccentのhead/track tokenは従来どおり。Button内だけdecorative=trueを使い、SaveIndicatorの既存sm/label/通常toneは維持する。調査案の「inheritでも旧trackを残す」は本契約で採用しない。

通常Iconのaria属性未転送の修正は、数値生成/同値材料PRへ混載せず、Icon公開APIの移行便に分ける。aria-hidden/aria-label/aria-labelledby/aria-describedby/role/focusableを必要な型で明示透過し、style/colorを復活させる汎用restは作らない。refは同SVGへ渡す。これは現在の出力との意図した属性変更としてDOM試験する。

トグルの正規名はcomponents/Toggle.tsxのToggle。調査表のSwitch表記は意味分類名であり別部品を新設しない。表の正規公開名はcomponents/table/Table.tsxからTableViewport、Table、TableHead、TableBody、TableFoot、TableRow、TableHeaderCell、TableCell、TableEmpty。TableViewportが外枠/スクロールを持ち、Tableはnative tableを返す。TableEmptyがtd/colSpanを持つ。

本物のTabsとページ移動/絞込みの外観共有はTabControl（Tabs.tsx）を内部の共通button表示ownerにする。role/ariaは用途側で既存に合わせて渡し、見た目が似ているだけでrole=tabを追加しない。既存Button variant=tabの互換APIは維持するが、新しい用途をこのARIA既定へ強制しない。

layoutClassNameの許可propertyと部品ごとの寸法禁止は[最終CI契約](../../handoff/design-system-recon/evidence-20260910/final-ci-contract-audit.md)の有限リストを正本とする。C26/C27で配置のみの許可と装飾・共通寸法上書きの拒否を対照する。一般ページの動的styleへ同じ制限を広げない。

### AA. 全体設計の自己審査（2026-09-10）

判定: **APPROVE（設計合格）**。Plannerとして作成後、同じ設計担当AIがArchitectとして審査した。独立した第二者による全体設計レビューではない。限定APIレビューは別担当の読み取り補助を使用した。

この判定の対象は§V以降の最新順序、§P/Qのボタン配色・操作、§R〜Uの39表/239属性、§Zの最新公開契約と対応表、最新CI契約およびADR-144改訂案。§A〜Yと§Z途中に残るREVISEは調査中の履歴であり、以下の解消記録をもって現時点の判定を更新する。過去のPO承認済本文を新しいPO発言として書き換えない。

| 審査項目 | 根拠と判定 |
|---|---|
| 入力のDOM・イベント・値 | 577要素の属性/ref8と全74select childrenを照合。裸本体・forwardRef・options/children排他・native type/sizeの責任を確定 |
| ボタンの用途と外観 | 411件の対応、type省略143/submit61/外部form4/stopPropagation18を保持。通常操作とタブ/絞り込み/カレンダーを区別 |
| CSS適用先 | 314候補/27ファイルを限定照合。:not誤分類4件を訂正、入力3契約とCheckbox所有移管を確定 |
| 表の構造と操作 | 39表と239属性の対応。rowSpan/colSpan/tfoot/編集/選択/並べ替えを保持し、DataTableと表示部品の外観を共有 |
| Card/Badge/空状態等 | 279候補を用途分類、動的Badge33箇所166状態を照合。仮Cのwarning表示とデータ色前景を保持、待機を空状態へ誤分類しない |
| 動的配置と色 | 172項目を113外観/38配置・数値/13利用者色/8用途色へ写像。位置計算の全面移動と新入力制約を採らない |
| 公開APIの矛盾 | leadingInset、Select field/bare、EmptyState detailsのdiv、Tabs単一callback/React.MouseEvent透過に修正。未実装テストを設計完了の前提にはしない |
| 材料の互換 | 数値ICON5キーはCSSから生成し既存数値計算を維持。DashboardはSVG fill透過経路を確認し用途色へ接続。未確認のcolor-mixへの置換は採らない |
| 旧PRの扱い | 7PRの採否表で既反映/再利用/不採用を区別。古いbranch全体を上書き適用しない |
| CI・ADR | 全UI移行後に27受入IDの限定検査。旧22期待維持案を後続全件検査へ読み替えず置換点をADR改訂案に明記 |

#### 実装の受け入れ条件

| 基準 | 検証方法 |
|---|---|
| 各材料は手編集元1つ、既存値の同値移管と配色変更を別PRで追跡 | token定義/参照の差分、ICON5値と生成物一致、用途色対応表 |
| 操作の式・DOM/ref/type/formが保持される | 対応IDごとの差分レビューと送信/選択/添付/ref/無効時の部品テスト |
| 共通部品の公開APIと全呼出しが一致する | TypeScript検査、既存check:all、対象部品の意味のあるunit/DOMテスト |
| 39表/411ボタン/577入力の移管結果を取りこぼさない | 初期対応IDと各便の実装台帳を突合。元の共通内部は違反数へ水増ししない |
| 明暗・状態・文字長の見本が同じ定義を読む | Storybookのglobal CSS読み込みを実アプリと一致、部品状態の見本/ビルド、指定色再計算 |
| CIが未移行と検査不能を合格にしない | 全移行後にC01〜C27の対照fixtureと実CI。既存必須チェックも維持 |
| POが完成画面を確認できる | 原因別PRの変更箇所一覧と見本/対象ページを提示。目視はPO確認待ちとして区別 |

実装カードはこの設計の限定範囲・ファイル所有・正確な手順・停止条件を記載し、正式card-lintと手作業チェックを通してから渡す。初回は既存5値を変えない数値アイコン生成、次に材料の同値alias、部品本体、利用画面、最後にCIの順。各PRの結果を確認し、先行PRマージ後のmainを次便の基準にする。

#### 状態と承認の区別

設計案作成済み・全体設計自己審査済み。POから実装担当への委任と順次マージの依頼を受領しているが、具体的なPR番号付きGOやADR改訂のPO自筆承認を創作しない。文書PR #3407はマージ済み、本節は次の文書PRへ保存する。製品実装・自動テスト・PO目視・製品PRマージ・デプロイは未実施。この設計合格をそれらの完了・承認の代わりにはしない。


### AB. 同値カラー材料便の確定範囲（2026-09-10）

全体自己審査§AA後、第1実装便PR3412はマージ済み。次便は既存migrationの旧PR採否に従い、[候補全件表](../../handoff/design-system-recon/evidence-20260910/color-source-audit.md)と[実測JSON](../../handoff/design-system-recon/evidence-20260910/color-source-audit.json)の7製品ファイルに限定する。基準4734fe7f。これは同値の定義移管で、部品のAPI/大きさ/操作/画面構造を変える便ではない。

- index.cssの既存9宣言を同値参照へ置換。indicator、sidebar active border、light active color、sidebar-bg、accent-bg。新しい固定色は追加しない。
- icon-action/action-hover/action-danger/empty/decorative/search/status-success/platform-mailの8用途名を明暗各1定義で追加。具体的参照先と明暗値は上記候補全件表のとおり。元の汎用tokenを値の正本とし、用途名はaliasだけにする。
- components.cssのicon-btn通常/hover/danger-hover、EmptyStateのアイコン、Dashboard装飾、Inbox検索/ロックを対応用途名へ移す。見出し全体の文字色や一般ナビ文字へ広げない。
- mail/emailのPlatformIconは既存EnvelopeIconのcolor属性whiteだけを除き、既存mailラッパーにcolor:var(--icon-platform-mail)を追加する。既存DOM、Math.round(size*0.7)、width/height、aria-hidden、他platform分岐を保持する。既存--on-accentを参照し、未定義--on-solidは使わない。
- calendar21用途、未使用token削除、影のcolor-mix化、リンク/背景/文字の配色変更、useEffect修正、Iconの汎用style/ref/API再編、CI変更は別便。新しい見た目の判断を混載しない。

受入: 候補全件の明暗解決値が変更前後一致、参照欠落/循環0、変更箇所のブラウザーcomputed colorを明暗と画面幅390/1280で比較する。icon-btnは通常/hover/danger-hover、mail/emailは実コンポーネントのSVG描画色と数値寸法/ARIAを確認。対応表の旧token利用と新alias利用を比較し、暗黙の黒fallbackを一致と誤認しない。ブラウザー比較は局所fixtureの技術試験で、全画面のPO目視完了とは称しない。

既存check:all、ビルド、必要な既存CIを実行し、新token本文の4項目は実施後に正規テンプレで記載する。新CIは設置しない。検証用原稿・前後比較結果を既存recon根拠へ保存し、検証失敗を隠さない。通常のCI成功だけを同値の証明としない。

Architect自己審査: APPROVE（この7ファイルの同値移管契約）。設計担当がPlanner記述後に同一AIとして審査し、候補9宣言・8用途・使用9記録、全50CSSで対象上書き0、静的API書込検出0と照合した。独立した第二者設計審査とは称しない。実ブラウザー比較・製品実装・製品第二レビューはこれから実行する受入条件で、設計合格をそれらの実行済みとしない。外部導入事例は不要（自社の既存色の同値移管を実物で比較する変更のため）。

### AC. 2026-09-11 読み取りやすさの追加方針と実装順序

PO原文「進める、離席するので最後まで完走させて結果を報告してくれ」を、直前に提示したカレンダー保留・共通部品先行の続行指示として受領。さらに「心理学、脳科学、認知科学的に人間がパット見て何が書いてあるかを理解しやすい表示にしてくれ」を受領。POの新しいGO番号や効果の実測値を生成しない。

既存のSSOT設計に、読み取りやすさの確認を加える。業務文言の意味、操作/保存条件、APIは維持。新しい装飾や字体の導入自体を目的にしない。

| 基準 | 検証方法 |
|---|---|
| 見出し・本文・補助情報の役割が揃う | 既存type/weight/spacing tokensと意味的見出しの使用を代表画面で確認。情報の序列をページ独自CSSで逆転させない |
| 操作・状態は色だけに依存しない | ボタンの翻訳済み動作文言、選択/処理中のaria属性、危険操作文言を確認。ラベル欠落0 |
| 有効な通常文字のコントラスト4.5:1以上 | 既存P/Qの状態表とブラウザーcomputed色で再測定。大文字例外3:1/非活性例外を通常文字の達成数へ混ぜない |
| 情報のまとまりと余白を揃える | 関連する見出し/入力/説明を同じ部品内に置き、間隔は既存spacing tokensで管理。200%拡大と390px表示で文字/操作の欠落0を確認 |
| 分かりやすさを実装検査だけで実証したと言わない | 完成後POが対象画面で目的・現在状態・次の操作を説明できるか確認。未実施はPO確認待ち。理解秒数/改善率/脳活動の効果は未測定 |

根拠（2026-09-11公式資料確認）: [W3C Cognitive Clear Content](https://www.w3.org/WAI/WCAG2/supplemental/objectives/o3-clear-content/)は短い文章・明確な文言・余白/前景分離の補助指針（規範のWCAG必須条項ではない）。[WCAG Contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)は4.5:1/大文字3:1と非活性等の例外を説明。[Use of Color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html)は色以外の手掛かりを要求。これは規格/指針の根拠で、Sales Anchorの理解速度改善を実測した事例ではない。外部導入の効果数値は採用しない。Context7は提供ツールに存在せず、必要なAPI確認は許可済み公式資料を代替使用する。

Planner追補後、同一AIがArchitectとして方針の整合を自己審査APPROVE。個々の部品実装の合格やPO完成画面確認とは区別する。既存全体設計Z/AA、P/QのButtonとSpinner契約を維持し、実物差分の再監査後に本体便をカード化する。カレンダーはMOLD-21の理由で保留、既存CIは維持し追加は最後。

### AD. Button機能契約と読み込み表示の先行便（2026-09-11）

57eb951eのButton再監査は実使用67箇所/18ファイル、className18、style/ref/spread各0、type明示26・省略41（stories/test/spec/design-preview除外、design-system含む）。CompanyDetailの6個はcompany-forms.cssのtab/activeに依存。外観全体の切替はこれらの移管と一緒に別便で行う。この便はQ/Zで承認設計済みのrefと読み込み表示に限定し、寸法/色/variantクラスを変えない。これは最終外観統一の完了ではなく、必要な機能契約を先に満たす段階。

所有製品: components/Button.tsx、components/loading/Spinner.tsx、loading-animations.css。新規検証: components/Button.test.tsx、components/loading/Spinner.test.tsx（すべてfrontend/src以下）。新CI/依存/翻訳/画面側変更なし。検証用ブラウザーfixtureは/tmpに限定。

ButtonはforwardRef<HTMLButtonElement, ButtonProps>で同じnative buttonへrefを渡す。propsからtypeの既定を足さず、className/style/nativeイベント/既存aria上書き順を維持。6variant、size、fullWidth、iconOnly、active、children/loadingText、disabled||loadingの条件を維持。Spinnerへtone=inherit、decorative=trueを渡し、loading時も翻訳済み既存の名前とaria-busyを保つ。新onKeyDownや自動focus移動を追加しない。

Spinnerにtone?:'default'|'inherit'とdecorative?:booleanを追加。従来のsize/onAccent/className/label/colorはこの互換便では維持。未使用color口を閉じるのは最終API移管便とし、未宣言の破壊的変更を混在させない。inheritはonAccent/colorより優先し、styleによる旧borderTopColor指定を使わない。CSSは全枠currentColor、上辺transparent。通常/onAccentは既存head/track tokenを保持。decorative時はaria-hidden=trueでrole/aria-labelなし。非decorativeの既定Loading/role=statusは維持し、新規UI文言は追加しない。Spinner自身から既存../../loading-animations.cssをimportし、アプリ/Storybookで同じ正本へ到達。既存main importは重複定義ではなく同モジュールの読み込みであり保持する。

| 基準 | 検証方法 |
|---|---|
| refが同buttonに到達、外部form/type/name/value/イベントの保持 | DOM unitでref.current、focus、form所属、click/submitとstopPropagationを検証 |
| busy時disabledで追加発火0、元名/指定loadingText/アイコン操作名を保持 | DOM unitと実ブラウザーでclick/Enter/Space、props反映後を検証 |
| inheritは全枠前景色・上辺透明、onAccent/colorより優先 | DOM props試験と実ブラウザーcomputed border色を明暗で比較、通常/onAccentを対照 |
| decorativeは読み上げ重複なし、通常Spinner/SaveIndicator互換 | role/label/aria-hiddenと既存使用先差分0を確認 |
| reduced-motion時回転停止、6variant操作回数1/無効0 | 実ブラウザーでprefers-reduced-motionとnative keyboard操作。外観全体/コントラスト190組は後続外観便 |
| 既存UI/依存/CI変更0 | diff範囲5ファイル、check:all/build/unit/Storybookと既存CIを実施 |

React公式forwardRef/APIとW3C Button Patternを2026-09-11確認。React19のref-as-propへ独断移行せず、実repo React18契約を維持する。外部の理解速度改善事例は不要（ネイティブ操作/読み上げの既存設計契約を具体化する便）。

6面: 人=読み込み状態の重複読み上げと視認性、エージェント=固定5ファイル所有と実検査、機械=既存CI維持、データ=DB/API非接触、本番=通常PR経由で部品反映、外部=外部API非接触。守り手は新規unitと既存check:all/build/CI、表示は局所ブラウザー比較と完成後PO。Planner作成後に同一AI Architect自己審査APPROVE。操作契約は既存設計の具体化であり、新規事業判断/PO最終目視を代替しない。


### AF. Icon便の前提となる接続状態通知の依存修正（2026-09-11）

既存Icon公開契約便の保存前検査でGoogleCalendarStatusBar.tsxのuseCallback依存不足が発覚。変更前main76c6dff9でもeslint --max-warnings=0が同警告1件でexit1となることを実測した。POに「この既存不備を別PRで先に修正してよいですか」と提示後、原文「次を進める」を受領した。番号付きGOやPRマージ済みの記録とは区別する。

目的: 親から通知関数onSyncStatusChangeが差し替えられた場合に、checkStatusが古い通知関数を使い続けないようにする。見た目やIcon契約の変更とは別PRとする。

基準コード: frontend/src/components/GoogleCalendarStatusBar.tsxのcheckStatus内でonStatusChange/onSyncStatusChangeを参照するが、useCallbackの依存は[onStatusChange]のみ。effectはcheckStatusを依存にして初回状態確認と30_000ms間隔の定期確認を登録、cleanupはclearInterval。部品の参照は現在storiesだけで本番利用0。APIは既存GET /google-calendar/status、結果のconnected/configured判定を維持する。

実装範囲は同TSXの依存配列1行を[onStatusChange, onSyncStatusChange]へ変更することと、新規同名GoogleCalendarStatusBar.test.tsxの回帰試験。CSS、Icon、翻訳、通信仕様、状態の分岐、タイマー間隔、再接続のfinally処理、依存manifest/lock/CIは変更しない。先行Icon便の未保存変更を持ち込まない。

変更後は通知関数の同一性が変わるとcheckStatusが更新され、旧intervalを解除して状態の再取得とinterval1本の再登録を行う。これが意図した動作差であり、単なる無挙動の警告抑止とは説明しない。依存が同じ再描画では余計な初回再取得やinterval増殖を起こさない。既に進行中の非同期取得を取消す機能は今回追加しない。アンマウント後の未解決リクエストまで通知0と保証しない。

| 基準 | 検証方法 |
|---|---|
| 通知関数の差替えが最新通知へ届く | 新規DOM回帰試験を変更前コードへ先に実行し失敗を確認、1行修正後に成功。旧通知が差替え後の新しい取得結果を受けないことを確認 |
| 既存3状態・boolean通知の意味を保持 | connected/configuredの既存3分岐と通知の引数をmock GETで検証。callback省略でも動作 |
| 定期取得を増殖しない | fake timersで依存不変rerenderはGET増加0、依存変更後intervalは1本、30秒ごとGET1回。解決済み状態でunmount後timer0/追加定期GET0 |
| 再接続後の状態再取得を保持 | 再接続をクリックし、onReconnect完了後のGETと最新通知、処理中disabled/終了後復帰を確認 |
| 保存前検査と既存品質検査を通す | 対象2ファイルeslint --max-warnings=0、既存unit/check:all/build、必要なCI。新チェックの設置や警告抑止なし |

代替案: 警告無効化/コミットhook迂回は採らない。通知関数をrefへ退避してeffectの再取得を抑える案は既存通知側2関数の扱いを分け、新しい契約を増やすため採らない。今回の1行依存修正を外観便へ混載しない。

根拠: React公式useCallbackは関数内で参照するreactive値を依存へ含める契約、useEffectは依存変更時に古いcleanup後に新しいsetupを実行する契約。Context7 MCPは利用可能一覧0のため起動指示の許可に従い公式資料を直接確認。https://react.dev/reference/react/useCallback / https://react.dev/reference/react/useEffect （2026-09-11確認）。現行資料のReact Compiler/useEffectEvent等は導入せずrepo React18.3.1/既存hooksを維持する。

外部導入事例は不要（自社の既存警告と古いcallbackの参照を回帰試験で確認する限定修正）。守り手は新規回帰試験・既存frontend-check.yml・保存前eslint。API/DB/backendは非接触、画面配色/心理学的効果は本便の対象外。Planner作成後、同一AIがArchitectとして既存仕様・実物・検証可能性を自己審査APPROVE。独立した第二者の設計審査とは称しない。製品実装・試験結果・PR番号付きGOは後続の実績として別記する。


### AE. 通常Iconの公開入口を限定する便（2026-09-11）

対象は§Zの通常Icon契約。PR #3423のButton機能便（merge76c6dff98e3fa68f47c381d044e86fd0564d9509、CI38成功/8対象外）後のmainを基準とする。新しい画面配色・大きさ・業務動作は本便に含めない。カレンダー用途色移管は引き続き保留、全体移行後にCIを設置する。

目的: 各画面から通常Iconへ任意の色・styleを渡す入口を閉じ、既存の用途CSSと共通の寸法定義へ揃える。既存の読み上げ属性が共通アダプターで消える問題も同じ公開API内で修正する。利用者の理解速度や脳活動への効果は未測定。

変更範囲はfrontend/src/constants/icons.tsx、components/GoogleCalendarStatusBar.tsx、新規components/GoogleCalendarStatusBar.css、新規constants/icons.test.tsxの4ファイル。後者CSSは既存配置2宣言の所有元であり、新たな値の保管庫を作らない。Spinner、Button、PlatformIcon実装、LeadChatIcon実装、依存、CI、翻訳、API/DBは対象外。

通常IconPropsからcolorとstyleだけを除く。size number|string、既定24、weightの受理と無視、className、既存exportとforwardRefを保持する。SVGPropsのPickでaria-hidden、aria-label、aria-labelledby、aria-describedby、role、focusableだけを追加し、hiから明示転送する。任意rest転送は禁止。aria-hiddenは未指定/undefinedならtrueを明示し、既存Heroiconsの装飾扱いを保持する。falseおよび文字列falseはそのまま渡す。ラベルからhiddenを自動反転しない。role/labelを使う意味のある画像は呼出側がaria-hidden=falseを指定する契約で、全アイコンへの説明の自動追加はしない。

GoogleCalendarStatusBarの唯一のIcon.style（marginRight=var(--space-2)、flexShrink=0）は同じSVGのclassNameへ移す。新規GoogleCalendarStatusBar.cssを当該TSXからimportし、.google-calendar-status-icon-layoutでmargin-right:var(--space-2); flex-shrink:0のみ所有する。size14/weight/aria-hidden、親のcfg.color、status文言、操作、通信とタイマーを維持。wrapperを増やさない。既存周囲のstyleは本便で変更しない。

受入条件:
- 通常Iconの外部style/color指定はともに0。型経由/動的Iconの利用を含め再照合し、対象名を保存する。
- unitでdefault24/数値/文字列size、同SVG ref、currentColor継承、許可ARIA6属性、未指定/undefined/true/falseのhidden、再renderで属性解除を確認する。型検査でstyle/colorの拒否、size/refの互換を確認する。
- 実ブラウザーで明暗×幅390/1280×接続/切断の8条件を変更前後比較。実Iconと実CSSで幅/高さ/右余白/flex-shrink/親からの色継承/装飾hiddenが一致する。全ページ目視とは区別する。
- 既存unit/check:all/build/Storybookを実行、製品差分4ファイル、依存/CI/固定色変更0を確認する。aria属性の出力修正は意図した差分として同値比較から区別する。

代替案: 汎用rest転送はstyle/color入口を再開するため不採用。未指定aria-hiddenをundefinedのまま転送するとHeroicons既定を消すため不採用。すべてのIconを読み上げ対象へ変える案は既存装飾を重複読み上げさせるため不採用。classNameの全面閉鎖は既存用途CSS全移管を要するため本便では行わず、全SSOT完了とは称しない。

Context7 MCPは利用可能一覧に存在しないため、PO起動指示の代替許可でReact公式common componentsとHeroicons公式v2.2.0生成コードを参照する。React現行資料をrepoのReact18.3.1/lockのHeroicons2.2.0および配布物へ照合し、依存更新はしない。公式生成物URLの404は仕様根拠にせず、取得できたscripts/build.jsと配布実物を使う。外部導入事例は不要（既存props/出力/配置の限定契約を実物比較する変更のため）。

根拠URL: https://react.dev/reference/react-dom/components/common / https://github.com/tailwindlabs/heroicons/blob/v2.2.0/scripts/build.js （2026-09-11確認）。守り手は当該unitと既存check/build/CI、配置同値は局所ブラウザー比較。既存移行表への実装所有元登録は検収後に記録する。Planner作成後、同じroot AIによるArchitect自己審査APPROVE。限定読み取り担当の最新型照合152 JSX/実運用分類118箇所39ファイル、style1/color0/ref0/spread0、hidden86件true、その他対象ARIA0を根拠とする。独立した第二者の全体設計審査とは称しない。唯一styleのCalendarStatusBarは現在storiesからのみ参照されるため、今回の配置移管を本番画面の見やすさ改善済みと説明しない。PO自筆承認/番号付きGOは創作しない。


#### AE提出時の実行条件差し戻し（2026-09-11）

AE実装/ローカル検証/限定第二レビューは完了したが、保存前eslintが既存GoogleCalendarStatusBarの依存不足警告で停止。基準mainでも再現し今回導入ではない。全体check:allの警告許容だけでは提出可能性の証明にならなかった。便の提出条件はREVISE、実装を退行/検査迂回させない。詳細と別PR修正の未承認案は[検収記録](../../handoff/design-system-recon/evidence-20260910/icon-contract-implementation.md)。依存配列修正はAEの対象外につき、混載せずPOへ順序判断を戻す。全体設計の自己審査と本便提出条件を区別する。


#### AE再開時の整合確認（2026-09-11）

AFの前提修正PR #3426はmerge5de8afa1f97b67ebaebe186fed3d9751bbf2fcd7、PO原文GO #3426受領後の最終CI38成功/8対象外を経てマージ済み。これを本Icon便のGOへ流用しない。最新mainに未保存のIcon変更を復元し、StatusBarが旧Icon実装にcallback依存修正1行だけを加えた内容と完全一致することをroot確認。製品競合0、文書4競合はmain本文と元base以降の追補を両方保持した。

AEの4ファイル契約自体は変更しない。mainの並行進捗表示修正も保持し、新main5de8afa1を基準に利用監査を再取得する。元の0件監査を採用せず、型宣言元で前後両方を追跡する。既存全検査/厳格保存前lint/明暗幅状態8条件の再実行と限定第二レビューを受けて提出する。設計担当による同一AI整合自己審査APPROVE、実装再検収はこれから。全画面統一やPO認知評価は未完。


AE再検収完了: 基準5de8afa1で厳格lint/179試験/既存check/build/Storybook成功、前後152→163の欠落0、局所8表示同値を確認。旧提出条件REVISEの原因は先行PR3426で解消、当該便の提出条件をAPPROVEへ更新する。同一AIによる設計自己審査と限定コード第二レビューを区別。根拠: docs/handoff/design-system-recon/evidence-20260910/icon-contract-implementation.md 最新基準節。新番号付きGO/全画面完了を意味しない。


### AG. Button外観と既存70利用の統一（2026-09-11）

PO原文「GO」は直前の次便Button外観開始への続行指示。新PR番号付きGOを創作しない。基準main e81dd3ec、前b16a4224とのfrontend差分0。Icon便PR3427はb16a4224でマージ済み。目的は共通Buttonの色/形/状態をButton.cssへ集約し、ページからの装飾上書きを閉じる。全体設計§P/Q/Z/AAを限定実装へ落とす。

根拠: docs/handoff/design-system-recon/evidence-20260910/button-appearance-usage.md / JSON。現行Button70 JSX/18files（旧67から進捗パネル3追加）、class18/style/ref/spread0、type26明示/44省略。raw btn-*352 JSX/89filesは旧外観のまま後続へ残す。新Buttonへ一括で外観を適用しない。comp-btnのraw利用0、旧btn-tabのraw0。既存CompanyDetailの6classはCompany側raw3でも使うためcompany-forms.cssは変更しない。

方式: Buttonは既存native button/ref/events/disabled/Spinnerを保ち、基底comp-btnとcomp-btn--<variant>へ切替。旧btn-*を出力しない。Button.cssは新外観の唯一の編集元。components.cssは未移行rawの互換外観のみ残し、後続移行完了時に削除する。互換を新しい第二のデザイン基準とはしない。Button.cssの旧mobile btn5種類のmin-height44px宣言はcomponents.cssへ同値移管し旧利用を保持。未使用comp-btn__spinnerとkeyframesは削除し、実Spinnerの定義には触れない。

公開API: className/styleをOmitしlayoutClassName?:stringのみ同buttonへ付与。標準native残余propsの順序は維持。ページ実運用のclassName/style残0、fixtureの旧style試験は配置classと禁止型契約試験へ更新。layoutは今回既存margin-left:auto2件だけ。CompanyDetail6はvariant=tab・active既存条件・aria-pressed={undefined}で元属性なしを維持、switchTab/未保存確認は変更しない。dashboardのnowrap3を基底へ移して旧class除去、左auto2はlayoutClassName。Schedule7のclassは除去し共通角丸6pxと寸法へ。createはfullWidth、中央揃えの標準mdを採用（旧丸薬/左揃え/48pxとは意図的に異なる）。他6は既存size/iconOnly維持。検索の現在onClickなしも維持。

寸法: 基底inline-flex/中央揃え/gap space-2/nowrap/box-sizing border-box、角丸comp-btn-radius=6px（shape=pillはログイン画面だけ・comp-btn-radius-pill=完全に丸い）、font-weight-medium、line-height-tight。sm=min-height field-h-sm28/padding space-1 space-3/font-xs、md=min-height field-h-md36/padding space-2 space-5/font-base、lg=min-height新comp-btn-height-lg48/padding space-3 space-6/font-md。auth（ログイン画面だけ）=min-height新comp-btn-height-auth52/padding space-3 space-5/font-md。ログイン画面の寸法（ChatGPT実測。login-round-inputs/design.md §7.4）: 中身の幅384px（card-login-max-w=464）、欄高56px・左右余白space-5、ボタン高52px、小見出しfont-3xl/400（role-auth-title-*）、見出し→欄・欄→欄・欄→ボタンの間space-5。tabは以前同様size修飾を受けずmd、選択時font-weight-semi。枠は全variant1px、secondary/outlineのみborder色、他transparent。iconOnlyはpadding0、幅/高/最小高をsm28/md36/lg44へ、mobile≤767pxは全部44。通常mobileの最小高44、lg48を縮めない。fullWidthはwidth100%。focus-visibleは2px実線/offset2px（tokens.cssにcomp-btn-focus-width/offset）、色comp-btn-focus-color→text-primary。通常hover/activeはenabledのみ、selectedはhover/activeより優先。loadingは通常色/opacity1を保持、disabledは通常色+opacity-disabled、操作disabled条件は維持。 例外: 金型 EditorPage の保存（ADR-1074）。

配色は§Pの190組。index.cssでcomp-btn-primary-text/primary-hover-bg/tab-selected-text/focus-colorを両テーマに定義。素材palette-ink-deep/palette-blue-softを両テーマ各1定義へ（既存パリティ要件）。同ファイルの既存dark bg-primary/tooltip-text/calendar-today-textの同値ink3箇所とlinkのsoft1箇所を素材参照へ移す。4既存用途の色は変えず、hex数も増やさない。以前の『各1箇所』はテーマ別正本という意味へ具体化、素材を新しいファイルへ増殖させない。部品内直色禁止。非色48px/2pxはtokens.cssのみ。全体on-accent/accent-hoverは変更しない。

所有製品14ファイル: frontend/src/components/Button.tsx、Button.css、Button.test.tsx、Button.stories.tsx、frontend/src/components.css、tokens.css、index.css、pages/company-detail/CompanyDetailPage.tsx、pages/dashboard/PriorityProspectsSection.tsx、WeeklyAdvisorSection.tsx、PriorityProspectsSection.css、WeeklyAdvisorSection.css、pages/schedule/SchedulePageImpl.tsx、pages/schedule.css。CSS削除は対象Buttonから除いたクラスの利用0を全srcで確認してから限定削除。旧company-formsとraw互換は保持。HeaderButton/ButtonLink/raw352/他部品/新CI/backend/依存/業務処理は対象外。

| 基準 | 検証方法 |
|---|---|
| 70利用の既存操作を保持、装飾入口0 | 型宣言元の前後監査、type/イベント/aria差分照合、Company6はaria-pressed未出力、対象操作回帰 |
| 配色190組が4.5以上、focus見える | 実Button+実CSS Chromiumで明暗/5背景/normal-hover-active-selectedを取得し背景合成後比率、focus輪郭と境界を測定 |
| 寸法/disabled/loading/selectedが契約どおり | 390/767/768/1279/1280px、3size/6variant/長い日英文言、iconOnly各辺、selected hover維持、loading通常色、Tab/Enter/Space検査 |
| raw互換と素材aliasの既存用途同値 | raw btn6種と小サイズ複合の前後computed比較（幅/明暗）、既存4用途色の前後一致 |
| 既存品質と維持の仕組み | 対象eslint警告0、unit/checkall/build/Storybook、保存前/既存CI、hex増加0。新CIは全画面移行後 |

代替: raw352の外観同時変更は操作/画面検証を混載し大き過ぎるため後続へ分離。旧classの上に新色を重ねる案はページの上書きが残るため採らない。Buttonのみの独立classと全70のAPI移管を同便にする。リスクは見た目の意図的変化、長文/狭幅/focus外周の欠け。実部品見本・対象操作・raw同値比較で検証し、PO目視は完成後。心理学的効果数値は未測定。外部事例は不要（既存契約と実部品の測定が根拠）。Context7ツール0を今回確認、既読React18/公式W3C資料の契約と現物を継承、新ライブラリなし。

Planner作成後に同じAIがArchitectとして仕様/実物/既存CIを自己審査APPROVE。限定利用監査担当の段階移管指摘（70件/ariaなし/旧tab残置/raw44px）を反映済み。独立した第二者による全体設計審査とは称しない。実装/表示検証/新PRは未完、失敗時は根拠を補い提出前に再審査する。


#### AG見本の補足・修正条件

限定コード第二レビューでStorybook見本2件が同一documentのforce-darkを変更し干渉する問題を検出。設計側の隔離指定不足として補う。LightStates/DarkStates各storyにparameters.docs.story.inline=falseとheight="600px"を明示し、Docsでも別iframe内に実CSSを読む。controlsのDocs内反映制約は固定見本に影響しない、操作用Canvasは別途使用。rootが公式 https://storybook.js.org/docs/api/doc-blocks/doc-block-story とinstalled @storybook/addon-docs10.4.1 dist/blocks.js getStoryPropsのdocs.story.inline参照を確認（2026-09-11、Context7利用不可の許可済み公式代替）。実際のDocs同時表示で2iframeの別document/明暗/親document非変更を検証する。

さらに実装のuseEffect cleanupがclassList.toggleのbooleanを返しtsc TS2345で停止。cleanupはブロック本体でvoidを返すよう同ファイルのみ修正する。実装不備の修正で仕様/React版を変えない。旧失敗ログは保存し、新build/Storybook/ブラウザー結果を別ログにする。コード判定REVISE、修正/測定後に再審査。先行unit189/checkall/厳格lint成功と未完の表示検証を混同しない。


AG実装検収の保存先: [Button検収記録](../../handoff/design-system-recon/evidence-20260910/button-appearance-implementation.md)。Story修正後の限定コード審査APPROVE、14hash一致。実Reactによる配色190/寸法1080/raw440同値は成功。raw遷移中の初回差と補助期待色の誤転記は検証原稿の不備として補正し、失敗証跡を保存。全画面/200%/PO目視とは区別し、新CIは最後のまま。

AG補助検収完了: alias8同値・loading12・focus72ほか成功、製品14hash一致。限定証跡審査APPROVE。現在の提出条件をAPPROVEへ更新する。保証は局所部品と既存利用の差分に限り、全本番画面やloading後のfocus復帰を保証しない。PR/番号付きGOは未完。


### AH. 共通6部品の旧ボタン16利用を移管（2026-09-11）

PO原文「次を進める」を受領。既存全体設計Z/AAとButton外観AGの利用先移行を続行する。基準7606ca9a（PR3432マージ、最終CI38成功/8対象外）。本便の新PR番号付きGOは未受領。

目的: 確認画面・担当者報酬・顧客優先度・売上/仕入/発送の共通編集パネルで、通常操作16箇所を既に検収済みのButtonへ移す。色・角丸・寸法の正本はButton.cssとtokens/indexであり、各パネルに外観を作らない。

観測訂正: 旧広域監査352/89filesは正規表現がdist-btn等にも一致していた。先頭btn-*クラスは332、専用クラス20。全352を旧components.css利用とする解釈を取り消す。raw-shared-raw-audit.json/mdと再現原稿に全対象を保存。タグbutton344/a7/Link1。全native button数や通常操作の総数とは区別する。

| 既存ID | 実装先（frontend/src/components） | 移管先 |
|---|---|---|
| BSA-005/006 | ConfirmModal.tsx（2） | secondary/md、既存danger条件のdanger又はprimary/md。autoFocus・type=button維持 |
| BSA-002/003/004 | CommissionPanel.tsx（3） | secondary/sm、primary/md、secondary/md。担当role引数・disabled・再計算・close維持 |
| BSA-027/028/029 | PriorityScoreOverride.tsx（3） | secondary/sm、secondary/md、primary/md。起動type省略、cancel type=button、submit維持 |
| BSA-025/026 | OrderFinancialPanel.tsx（2） | secondary/md、primary/md。cancel/submitとsaving維持 |
| BSA-030/031/032 | PurchaseDetailPanel.tsx（3） | secondary/md、secondary/md、primary/md。外部form=purchase-detail-form、確認条件と処理維持 |
| BSA-033/034/035 | ShippingDetailPanel.tsx（3） | secondary/md、secondary/md、primary/md。外部form=shipping-detail-form、CSV出力条件と処理維持 |

全16は旧BSAの原文と空白を除き一致、追加class/style/ref/spread各0。普通btnのclassNameをvariant/sizeへ、tagをButtonへ、Button importを追加するだけ。mdは省略可だが設計上md。単独btn-sm2件は既存BSAのsecondary/sm選択に従う。変数式dangerの分岐条件を変えない。type省略1/submit4/外部form2/autoFocus1をそのまま残す。onClick・disabled・title・data-testid・childrenの翻訳/保存中条件を保持し、loading propへ置換して新Spinnerを追加しない。

製品の許可範囲は上記6TSXと新規SharedButtonMigration.test.tsx（7ファイル）。その他のCSS/部品/Button本体/Modal本体/翻訳/依存/CI/backend/API/認証/課金は変更しない。API呼出し本文、条件分岐、catch/finally、数値変換、CSV処理は無変更。テストと局所fixtureの通信は完全にモックし本番・実APIへアクセスしない。

CSS照合: form-actions（components.css、company-forms.css）とModal footerは親配置の所有元で、対象16に追加外観上書きなし。限定読み取り担当は固定SHAの6ソースで厳格eslint6/6成功。Modalの初回focus移動・trap・元要素復帰とConfirm autoFocusの相互作用は現物前後比較し、新しいfocus制御は足さない。

| 基準 | 検証方法 |
|---|---|
| 16対象の欠落0・業務本文不変 | BSA ID対応を全件保存。Button import追加/tag/class→variant/sizeだけを許容した構文前後比較で、残りの全属性/children/関数本文が一致 |
| 共通部品へ16移行、旧332から316 | 同じ固定SHA/抽出規則で前後比較し対象名も記録。専用20とリンク8の変化0、既存共通Button70→86（実運用分類） |
| native操作互換 | 実6部品の回帰試験。Confirmのconfirm/cancelとdanger分岐、Priority起動/cancel/save/権限なし、Commission解除role/再計算、売上submit、仕入/発送の外部form submitとdisabled/既存なし条件を検証。mock APIのURL/引数/回数、close/onSavedの結果を元コードと照合 |
| 外部フォームと表示領域 | 実部品と実Modalをブラウザーで表示し、明暗×幅390/767/768/1279/1280の各6部品を確認。部品内だけでなく画面/モーダル内のボタンラベルの欠け、footer端、focus輪郭が切れないことを測る。元からの問題と今回差を区別し、問題があれば製品を独断修正せず設計へ戻す |
| 操作と可視状態 | Tab/Shift+Tab、Enter/Space、disabled中の追加動作0、既存保存中文言、Confirmの前後focus観測、CSVは実通信なしのモックで確認。200%相当狭幅と長い日英文言は別記し、全画面PO評価とは称しない |
| 既存品質・維持 | 厳格対象lint、unit/coverage、check:all、build、Storybook、PR既存CI。新CIは最後。7製品hashと限定レビュー対象を一致させる |

変更前後: 旧btn-smの独自色等と通常ボタン旧寸法から、AGの共通variant/sizeへ意図して揃える。見た目を前後同値とは呼ばない。原色/寸法の変更元を増やさずButton.cssを参照するだけなので、新色トークンは不要。ロール割当ボタンは1JSXが5ロールへ繰返され、16は画面上の実DOM個数ではなくソース利用数。

代替: 332全部を同時に移す案はリンク・専用操作・外部装飾の条件が異なり原因切分けを妨げる。通常6部品を同便へまとめ、リンク8・DataTableのページ送り/ソート・送信ガード・タブ/絞込みは別便とする。旧CSSは未移行316に必要なため削除しない。幅不足が出た場合、Modal共通CSS変更を本便へ自動混載しない。

接触面: 人=同じ操作を共通形で表示、エージェント=この16ID/7fileカードを利用、機械=既存lint/unit/CI、データ=送信内容無変更、production=本便は承認後PRマージまで、外部=API/CSV実呼出し本文を保持し検証はモック。rollbackは本PRのmerge単位で、前提PR3432だけを戻さない。検収後にmigration.mdへID/owner/native/type/検証結果を記録する。

外部事例は不要（既存16原文と実部品比較が直接根拠）。新ライブラリ/API仕様の調査・変更なし。既読React18/native契約とAGを継承。Context7依存の未確認仕様へ新たに依存しない。

Planner作成後、同じroot AIがArchitectとして既存BSA/AG/実物/限定CSS照合/保存前lintを自己審査APPROVE。これは全体設計の独立第二者レビューではない。限定コードレビュー・実装検収・新PR・番号付きGOは未完。狭幅で問題が見つかればその前提を補い再審査する。


#### AH提出条件の差し戻し

16移管の作業中、rootが実Modal・実Button・実翻訳を使った発送footer局所fixtureで狭幅を測定。390pxでは旧rawの先頭左端24px、移管後は日本語-30.140625px/英語-20.484375pxとなり、Modalのoverflow:hiddenで欠ける。実発送ページ全体の操作試験ではなく同じfooter構造の局所再現。ボタン単体の内部scrollWidthだけを測ると見落とすことも記録する。根拠raw-shared-footer-probe-result.json/mjs。

AHの提出条件をREVISE。Generatorは6TSX16移管＋回帰test原稿配置までで停止、試験実行/検収/commit/PRは未完。これら7ファイルをhash付きで/tmpへ退避してから先行の共通footer配置便へ切り替え、混載しない。保存した案は未検証として保持する。先行便のマージ後に最新mainでAHを再検証する。新CIの先行導入は行わない。

### AI. 共通Modal footerの折返しを先行（2026-09-11）

親はZ/AAの配置owner分離とAHの安全な移管。目的は複数ボタンが画面外へ押し出されることを防ぐ。POの次便続行・原因別に分離して順番にマージする指示の範囲で、前提修正だけを独立PRにする。新PR番号付きGOは創作しない。

方式: frontend/src/components/Modal.cssの唯一の.comp-modal-footerへflex-wrap: wrap;を追加する。既存display:flex/align-items:center/justify-content:flex-end/gap/padding/border/flex-shrinkは維持。折返しが必要なときだけ次行を使い、DOM順・フォーカス順・外部form・API処理を変えない。Buttonの文字や寸法を小さくして収める案は採らない。非色の配置宣言なので新トークン不要。

製品範囲はModal.cssとModal.stories.tsxの2ファイル。後者へResponsiveFooter見本を追加し、既存Button3つと既存shipping/common翻訳を使って幅が足りないときの折返しを再現する。既存4storyやModal.tsx/全利用ページは変えない。見本のonClickは開閉だけで外部通信0、明暗クラスを同一documentで勝手に切り替えない。新規値・新規翻訳キーなし。

静的影響: 通常Modal44 JSX利用中footer指定5（実運用3/見本2）。実運用はPurchaseDetailPanel（3button）、ShippingDetailPanel（3button）、PurchaseOrdersFormModal（marginRight:autoの金額span＋2button）。loading配下の別Modalは対象外。footerclassの追加上書き0。根拠raw-shared-modal-footer-audit.md/json。折返しでfooterが高くなるため本文の残り高さが小さくなる。既存bodyのoverflow-y:autoを使い、短い画面でも本文とボタンへ到達できることを検証する。

事前実測: 製品CSS変更0のブラウザー試験で、実Modalにwrapだけを注入した発送footerは旧raw/移管後Button×日英×7幅320/390/640/767/768/1279/1280の28条件で全buttonがfooter左右内・ボタン内文字欠け0。raw-shared-footer-wrap-probe-result.json。これは3実利用全部や縦方向/キーボードの最終合格ではない。

| 基準 | 検証方法 |
|---|---|
| 2製品のみ・操作無変更 | CSS差分はfooterのwrap1宣言、既存story本文は不変で新見本と必要importだけ追加。保留中AH7ファイルを退避hash照合後に基準へ戻し、本便差分へ含めない |
| 発送/仕入/発注footerを保持 | 実3部品の実Modal・実CSSとモックデータで明暗/日英/320・390・767・768・1279・1280幅を確認。発注の金額0・通常値・大きな金額、保存中・既存なし状態を含め、元からの不具合と本変更を区別 |
| 画面外/重なり/文字欠け0 | 各footer子要素のrectがdialogとviewport内、scrollWidth等だけでなく座標も比較。折返し行の上下非重複、順序を確認。1行に収まる条件では元と同じrect/色/寸法 |
| 高さ・focus・外部form | 短い高さ360pxと通常900px、200%相当の640px幅を区別して測る。本文をスクロール可能、footer操作は表示可能、Tab/Shift+Tab順と輪郭/親境界、button.formの同一ID/submit1回を検証（通信はモック） |
| 次便前提の解消 | 保留中の発送Button3個に相当する局所fixtureで390px日英の欠け解消を再測定。16移管を本PRへ含めない |
| 維持 | ResponsiveFooter story buildと局所ブラウザー証跡、既存lint/checkall/build/coverage/CI。新CI追加なし、既存閾値変更なし |

代替とリスク: モバイル固定縦積みは幅が足りる時にも高さを増やすため、必要な場合の折返しを選択。各ページ固有CSSはSSOTを分散させるため採らない。任意長の単一footer子要素を折る保証はこの1宣言にはなく、実データ・既存文言の範囲で確認する。金額span全体等が単独で幅を超える場合は追加設計が必要。DOM/API/業務本文無変更、data/backend/secrets/本番操作への追加影響なし。rollbackは本PR単位、AHが後続依存するのでAH反映後に本PRだけを戻さない。

Context7 MCP提供0をroot確認し、PO許可の代替でW3C CSS Flexible Box Layout Module Level 1 §5.2 https://www.w3.org/TR/css-flexbox-1/#flex-wrap-property とMDN flex-wrapを2026-09-11確認。nowrapは単行、wrapは複数行。仕様説明と実際の3footer確認を区別する。外部企業事例は不要（現物の欠けと局所再現が直接根拠）。

Planner追補後、同一AIがArchitectとして既存配置ownerと静的影響/実測28条件を自己審査APPROVE。限定コード/実3部品ブラウザー検収は未完、実装後に審査する。全画面統一・PO目視・AH再開・新PR番号付きGOを完了扱いしない。

#### AI検証条件の明確化（製品設計変更なし）

CARD01の比較原稿は、beforeのnowrap表示が1行かつdialog内であれば座標同値を要求していた。実320x360英語Purchaseの先頭left6.3125はfooter padding24へ侵入し、内容領域に収まっていないため、その判定は誤分類。CARD02では内容領域をfooter rect＋border＋paddingで求め、全子要素がその左右内に収まるbeforeに限り同値検査する。afterには全条件で内容領域内・dialog/viewport内・文字欠け0・重なり0を要求する。高さが異なる金額spanもあるためtop完全一致だけを行判定に使わない。原失敗modal-browser.log/resultを保持し、別v2で再実行。製品2差分は無変更。root自己審査APPROVE（検査期待の訂正）、最終検収未完。

#### AI検査棚卸し・最終分類（CARD03、上記CARD02分類を置換）

v2はbeforeが内容領域内でもflex-shrinkによりボタン内部折返し高さ62/62/60pxとなったため、内容領域内だけでは同値条件にできなかった。製品afterは44pxで2行。2度の分類不足を受け、逐次全件試験を止め測定方式を棚卸しした。Context7提供0を再確認しW3C Flex §9.3 https://www.w3.org/TR/css-flexbox-1/#algo-line を直接確認。行分割は縮小前寸法で決めるため、before実DOMの子flex-grow:0/basis:autoを確認して、別測定中だけshrink:0で必要幅を測る。子border-box幅＋固定margin＋gap（auto marginは0）の合計が内容幅内の条件だけ同値比較。測定前後でstyleと通常rectを復元照合し、フォントと有限遷移完了後の値を使う。afterは全条件で従来の領域内/文字欠け/非重複を検査する。

また保存中のdisabled又は文言一致という原稿の偽陽性を廃止。実物Purchase:264-295、Shipping:340-368、PurchaseOrdersFormModal:129-143に基づき、保存中はcancel/submitがtrue、既存のconfirm/CSVはfalse、newでは先頭がtrueであることと、前後disabled配列一致・再クリック送信追加0を測る。原ログv1/v2は保持。root同一AIの自己審査APPROVE（検査設計の補正）、限定readonly担当の仕様/実物照合も採用。限定5条件の測定分類・復元を先に検算してから全条件へ。製品差分2は変更なし。

#### AI実測方式の分離（CARD04、縮小前の分類原理はCARD03を継承）

rootのdiagnostic/diagnostic2/diagnostic3実行では、通常rectは完全一致だが、style属性がnullから空文字へ変わり完全復元検算に失敗。原因未確定のため成功とは扱わない。比較対象DOMを一時変更する方式を廃止し、同じbefore fixtureを第3隔離pageへ表示して必要幅だけを測る。変更前referenceとbeforeの子属性/文言/状態/寸法/色/内容幅一致、reference測定前後に本比較beforeの属性/rect不変を要求。referenceにも外部通信遮断を適用し毎条件fresh mount。本比較before/afterは無変更のまま検収する。旧復元assertを外すのは使い捨てreferenceだけで、本比較の不変検査へ置換する。root自己審査APPROVE、限定readonly審査も3条件付きAPPROVE、未検証のため限定5条件から再開。製品2差分無変更。

#### AI実装検収結果

CARD04方式で全560組成功（reference一致/本比較不変560、自然幅同値448・折返し112）。輪郭448・Enter/Space6・外部form3・future2・Story4成功。root品質5項目exit0（22files189tests）、限定readonly最終レビューAPPROVE、製品hash2/2一致。詳細は [検収記録](../../handoff/design-system-recon/evidence-20260910/modal-footer-implementation.md)。新PR番号付きGO/マージ/PO目視は未完。AH16移管は保留、新CIは最後。

AI関連ADR照合: ADR-067の既存トークン参照、ADR-073のStorybook見本・既存checkall運用、ADR-113の設計持ち込み契約を維持。本便はADR-073全5評価軸の100%達成を主張せず、CI新設はPO指定の全画面移行後とする。


### 2026-09-11 AH再開（PR3435マージ後）

先行PR #3435は2026-09-11T09:07:09Zにmerge adc8bc4d67a94e8ede45a1e9c0ee9f28d28bb70bでマージ済み。rootがGitHub APIのMERGEDと最終HEAD9780f1dcのCI38成功/8対象外を直接確認。PO目視・本番反映は未確認。

PO原文「進めてくれ」を受領し、同mergeを起点にrelease/frontend-shared-button-migrationを公式手順で作成。AHの6TSXは退避基準7606ca9aから差分0、Button本体とModal.tsxも差分0、Modal.cssは先行wrap1行だけを確認。再監査でも旧先頭btn332/専用20、AH16原文一致。7退避案は未検証扱いで復元後の操作/表示検収へ進む。新CIは全画面統一後、最後。

CARD-RAW-SHARED-RESUME-02は正式card-lint exit0（長行警告のみ）。Generatorは6TSXと回帰試験の7製品のみ、rootは設計・検収・記録を担当する。AHの製品契約変更なし。Planner追補後、同一AI Architectとして再開前提の整合を自己審査APPROVE。AHの提出合格は実検証と限定第二レビュー後に別途判定し、現時点で未完。新PR番号付きGOは未受領。


### AJ. AHを13利用へ分割し、報酬表3利用は表統一便へ（2026-09-11）

根拠: 390px/英語の実CommissionPanelでは旧から横overflowがあり、body clientWidth390に対してscrollWidth528→537。解除ボタンの初期左417.46875は前後同値、右487.5→496.90625。native scrollIntoView後の右389.5→389.90625と、新Buttonの輪郭2px+offset2pxは画面端で切れる。別inventoryの強制中心寄せ後の失敗0は初期欠けの解消を示さず、提出合格に採用しない。実fixture・通信mock・画像・祖先rectを保存し、rootと限定読み取り担当が照合した。

POの原因別分離・順次移行という既存許可に従い、BSA002/003/004のCommissionPanel3利用を本便から外し、後続の表統一と一緒に再設計する。表CSS/横スクロール修正をボタン移管へ混載しない。残るBSA005/006、025–035の13利用を先行する。全体の目標とCI最後は変更しない。

製品許可はConfirmModal.tsx、PriorityScoreOverride.tsx、OrderFinancialPanel.tsx、PurchaseDetailPanel.tsx、ShippingDetailPanel.tsx、SharedButtonMigration.test.tsxの6ファイル。CommissionPanel.tsxは退避hashを照合して基準adc8bc4dの原文へ戻し、最終製品差分0にする。既存Commission操作試験は未移管の対照として残せるが、移管済みと数えない。

| 基準 | 検証方法 |
|---|---|
| 13利用だけ移管、共通Button70→83、旧btn332→319 | 同じ構文監査を再実行。専用20・リンク8不変、Commission製品差分0。残5TSXは許可import/tag/class以外のAST差分0 |
| 操作維持・試験の型互換 | 5実部品の既存/新規保存、確認/取消、外部form、disabled、CSV、初回focusと復帰を測定。既存型にテストを合わせ、型設定/期待条件は緩和しない |
| 画面からの欠けを検出 | 明暗×日英×幅390/767/768/1279/1280、別記640pxの200%相当狭幅。初期横overflowと各対象ボタンの到達後表示を別々に記録。明示対象13の欠落0。実クリップ祖先/viewportの上下左右と輪郭を検査し、測定直前の強制中心寄せで初期問題を隠さない |
| 長文・キーボード | Confirm実呼出しの最長ラベル組を日英で確認。実Tab/ShiftTab/Enter/Spaceの操作を検証し、programmatic focus/scrollだけの測定と区別する |
| 最終品質 | 厳格対象lint、単独操作試験、全体coverage、既存checkall/build/Storybook/PR CI。失敗原ログを保持し、対象外不備を勝手に修正しない |

現時点: 追加20操作試験の単独実行成功、全体coverageは時間超過等でexit1（11files failed、21tests failed/188passed、worker未起動2）、rootcheckall0、build2でテスト型不適合4件、Storybook未実行。これらを環境要因だけと断定せず再検証する。root観測load averages84.34/81.91/76.48は同時刻の事実で、失敗の原因証明ではない。

代替は報酬表の配置修正を先行することだが、表の共通化を扱う既存計画と責務が重なるため本便への追加は採用しない。13移管を先に保存し、報酬3は表の移行台帳に保留と明記して抜けを防ぐ。担当はroot設計/台帳、Generator6製品、既存Reviewerの限定検収。外部導入事例は不要（自社実物の前後比較が直接根拠）。API/DB/backend/新CI/本番は非接触、rollbackはこの移管PR単位。Planner作成後に同一AI Architect自己審査APPROVE（分割設計）。実装の提出合格・新PR番号付きGO・PO目視は未完。


### AK. 会社・連絡先・仕入先のフォーム操作12利用（2026-09-13草案）

**状態: Planner設計案。今回範囲のPO承認・実装承認は未取得。設計審査は末尾に別記。** 上位のPO承認済み設計を継承する追加便であり、文書タイトルの承認を本節の承認へ読み替えない。前便GO #3442を再利用しない。

目的: 会社・連絡先・仕入先の登録/編集画面下部で、取消と登録/更新が既存の標準ボタン形状になる。送信内容と操作結果を保持する。POの「残る旧ボタンの次便を進める」依頼をこの対象選定案へ具体化したもので、12件をPO発言として代筆しない。

固定基準: 739f772d4cf55c1b3972c02c086a7c77b807d293。前便マージ/本番反映はPR3442の実測欄で確認済み。[調査と12原文](../../handoff/design-system-recon/evidence-20260910/ak-page-form-buttons.md)、[構文監査](../../handoff/design-system-recon/evidence-20260910/ak-form-button-audit.json)。新規ADR不要: ADR-113のhandoff手順、ADR-067の共通外観、ADR-027の翻訳、ADR-073の既存チェックを継承し契約を追加しない。

#### 対象・変更の契約

製品変更許可候補はCompaniesPage.tsx、ContactsPage.tsx、SuppliersPage.tsxの3ページと、新しいfrontend/src/components/PageFormButtonMigration.test.tsxのみ。いずれもfrontend/src配下。既存.form-actions直属12件（上記監査AK-01〜12）だけをbutton→Buttonへ変え、各ページへ既存../../components/Buttonのnamed importを追加する。cancel6=variant secondary、submit6=primary、size mdを明示。旧className10件を除去。クラスなし取消2件にも同じsecondaryを適用し、単なる旧btn10件の移管とは区別する。

type=button6/submit6、children翻訳/条件式、onClick、disabled、form/onSubmit、DOM順、wrapper、hooks/API本文は元のまま。loading/loadingText/new disabled/aria-busy/fullWidth/layoutClassName/style追加禁止。CSS、Button/Modal/Drawer本体、フォーム入力、翻訳JSON、route、権限、backend/DB、CI、依存は変更対象外。

一覧の新規起動・行編集/削除・リンク・ページ送り、専用編集ページ、会社のタブ、連絡先重複確認は後続。報酬3件は表統一便、カレンダー色は保留、新CIは全画面移行後を維持する。

#### Why・代替案

フォーム内12件はtype明示12/12、style/ref/form属性の追加対応0、同じform-actionsの既存配置6か所で成立する。構文上API本文を触らず移管でき、配置予備192組は欠け0。この直接根拠を既存ADRのWhyへ接続できる。通常操作319件一括は表/リンク/タブを混ぜ失敗原因の切分けを難しくするので不採用。旧btn10件だけでは同じ登録フォームの取消2件が旧外観に残るため不採用。フォームCSS先行改修は現予備調査で必要性を観測していないため不採用。

#### 受入条件

| 基準 | 検証方法 |
|---|---|
| 対象12/12のみ・旧10+裸2 | 同じ監査で共通84→96、旧319→309、専用20/リンク8不変。全体値はこの固定SHA限定で、別便が進んだら対象要素の一致と別便増減を分けて再計算 |
| 業務本文・属性変更0 | 対象import/tag/classNameとvariant/size以外を正規化しAST完全一致。対象3ファイルの原hashは監査JSON。テストを除く他製品diff0 |
| 6フォームの送信・取消保持 | 合成データで会社/連絡先/仕入先のcreate/editを実ページから開く。各フォームで有効入力の送信method/url/body/対象ID、成功close/reload、失敗メッセージ/入力保持、取消の書込リクエスト0を個別検証。before/after同じデータを使用 |
| 既存の制御を保持 | 会社create電話検証・連絡先create会社必須で書込0。会社/連絡先createのpending時2ボタンdisabled、保存中文言、重複送信0、失敗後復帰を確認。仕入先create/各editへ新たな送信ロックを追加せず、前後状態が同じことを確認 |
| 実ページの画面内表示 | 6フォーム×6幅×ja/en×light/dark=144組。さらに会社/連絡先createのpending48組。入力欄あり実Modal/Drawerで初期horizontal overflow、スクロール到達後の文字/本体/フォーカス輪郭欠け0、前後順序一致。data/fieldsetを省いた予備原稿で代替しない |
| キーボード・閉じる動作 | 各フォームでTab/ShiftTabにより12対象へ到達。取消/送信のEnterとSpace、入力内Enter、Esc/閉じる/再度開くを実ページで確認。programmatic focusだけをTab成功としない。変更前からのfocus不備は別記し、今回差分と混ぜない |
| 最終品質 | 対象strict eslint、新規ページ回帰試験、既存test:coverage/check:all/build/build-storybook、最新PRの必須CIをすべて成功。既存E2Eの古い前提を流用しない。新しいCI設定は作らない |

#### リスク・担当・停止条件

本体paddingは外観として標準化される。form-actionsはwrapなしなので予備欠け0を実ページ全体の保証としない。実ページで幅不足・フォーカス欠けが出た場合は該当移管を提出不合格とし、測定原稿の誤りか配置ownerの前提かを調査して設計へ戻す。CSSを同便へ追加しない。既存APIの送信ロック不足は今回改善せず別課題として区別する。

人=12通常操作の外観、エージェント=AK監査/カード、機械=既存CI、データ=payload不変、production=別途承認後のPR単位、外部=テストは通信mockで実書込0。維持担当はフロントエンドの既存Button owner、ページ回帰試験と既存CI。rootが設計/台帳、今後明示されたGeneratorが4製品、レビュー担当が差分・操作検収。自己審査を独立第二者レビューと称しない。

rollbackは本便PRのmerge単位。前便3442や共通Button本体を単独で戻す依頼ではない。実装カード草案は正式card-lint実施後に保存し、POの今回実装承認を受けるまでは発行/実行しない。製品実装、PRマージ、本番GOは未着手。


#### AK Architect整合審査（Planner作成後、同一AIによる自己審査）

判定: **APPROVE（設計合格のみ）**。独立した第二者レビューではない。今回12件のPO承認・実装開始・PR・本番GOを兼ねない。

- 既存仕様/ADR: Z/AA/AGのownerと公開Button契約、ADR-113/067/027/073に整合。今回の新仕様/依存/CIなし。
- 範囲: 原文12件を3ファイルSHA256と照合、旧10/裸2を区別。対象外ページ・表・APIをカード禁止へ反映。最新共通84は別便の追加1件を含むことを確認した。
- 根拠: 構文監査、CSS9hash、archive8hash、192前後組の局所配置を直接確認。初回原稿の不備144件と修正結果を別保存し、実ページ試験へ成功を拡張しない。
- 検証可能性: 6フォームのpayload/取消/失敗/既存pending差、12対象のキーボード・実クリップ条件を明示。既存E2Eの古い編集Modal前提を流用しない。
- 維持/戻し方: 既存Button owner・新規ページ回帰・既存CI、本便単位のrollback、前提不成立時の設計戻しを明記。
- 機械確認: validateDesignDoc（ADR配列指定）、validateMaintenanceSection、recon引用パス検査は各エラー0。card-lint exit0（長行警告2件）、task-state/diff-check成功、製品diff0。

設計合格を妨げる未解決前提なし。未実施は今回のPO承認・実装・実ページ検収・製品CIであり、各段階の着手/完了を今は宣言しない。カードは草案として保存済み・未発行。次の一手はPOへ対象12件を提示して今回の実装承認を受けること。


### 2026-09-13 AK実装承認・検収

PO原文「進める」（12件の実装承認質問への返信）を受領。CARD-AK-PAGE-FORMS-01を既存担当へ発行。製品3ページ12個とページ試験1ファイルを実装。共通96/旧309/専用20/リンク8、業務本文差分0。root直接ブラウザーは通常144・pending48・操作36・再開6の前後組全成功。実装担当品質254試験/checkall/build/Storybook成功を原ログ確認。実装検収APPROVE、詳細はak-page-form-implementation.md。今回PR/新番号GO/マージ/本番は未実施。

### AL. 連絡先・仕入先の専用編集画面4ボタン（2026-09-13設計案）

状態: POの続行指示に基づく設計案。今回4件の実装承認は未受領。先行AKはPR3457本番成功、結果文書PR3460もmain統合済み。PO原文「進める」を4件の承認や新GOへ読み替えない。

目的: 専用編集ページの取消と更新も既存の共通Buttonの外観に揃え、送信内容と移動先を保持する。既存の段階移行方針を継承する対象選定案であり、新しいPOの発言を創作しない。基準9e0406eeb5fa804dd678874c395fe66d906faafa。

#### 調査・対象と対象外

根拠は [4対象の原文とhash](../../handoff/design-system-recon/evidence-20260910/al-fullpage-button-audit.json)。ContactEditPage.tsx:209/210、SupplierEditPage.tsx:79/86のform-actions直属4件だけ。両ページに既存Buttonのnamed importを追加し、button開始/終了tag、旧className除去、variant secondary/primaryとsize md追加のみを許可候補とする。製品はこの2ページと新規frontend/src/components/FullPageFormButtonMigration.test.tsxの3ファイル。

取消2件type=button、更新2件type=submit、type明示4/4。既存onClick/childrenとform/onSubmit、DOM順、maxWidthは保持。対象4件にdisabled/ref/style/form属性なし。ContactEditPage:101〜127は会社必須・PATCH /contacts/:id・成功/contactsへ遷移。SupplierEditPage:50〜67はPATCH /suppliers/:id・空文字null化・成功/suppliersへ遷移。両ページとも通常更新のsubmitting制御はないので追加しない。

連絡先の重複確認2ボタン（:198/:201）、status/PATCH、入力、Select、一覧/Drawer、会社詳細、Staff/Botsは対象外。Button.tsx:41〜93のnative属性転送を使用。CSS/Button/Modal/Drawer/入力/翻訳/route/API/DB/依存/CIは変更しない。表/報酬3/カレンダー色保留、新CI最後を維持。

#### Why・代替と影響

4件全てが既存Buttonのnative属性で表現でき、業務本文の編集を必要としない。components.css:46〜51のform-actionsはflex右寄せ・gap・wrapなし、Button.css:2〜17はnowrapと標準padding。外観幅が変わるので、前便AKの192表示前後組成功を専用ページの検収成功には転用しない。専用ページは実表示の検証を別途必須とする。

次便としてStaff/Botsを混ぜる案は、別領域の登録やキー発行を検証対象へ増やすため不採用。重複確認まで同時に変える案も状態変更の責務を混ぜるため不採用。全309旧利用一括ではなく、今回4件が成功すれば共通96→100、旧prefix309→305（他便変更がなければ）と段階移行する。全体件数はAK監査を継承した期待値で、本便で全件再監査した実測値ではない。

外部導入事例/新しいライブラリ仕様の調査は不要: 新APIを導入せず、リポジトリ実物のnative button契約と自社回帰試験が直接根拠。新ADRは不要、ADR-113/067/027/073の既存方針を継承。

#### 受入条件と検証

| 判定項目 | 必須の検証と合格条件 |
|---|---|
| 4対象だけ移管 | 監査JSONと照合4/4。許可import/tag/class/variant/sizeを逆変換すると2ページが基準と全バイト一致。製品差分は2ページ+試験のみ |
| 送信と取消 | 実2ページをルータへmount、通信のみ合成mock。各ページのclick送信/入力EnterでPATCH URL/ID/payloadと成功遷移を確認。取消で書込0・一覧へ遷移。失敗では遷移せず入力/エラー保持 |
| 連絡先状態 | 会社未選択でPATCH0。active/pending_dedup_review両方の更新payload、重複確認の成功/失敗と既存disabled復帰を照合。重複確認未変更2要素は構文上も一致 |
| ロックを追加しない | 通常更新中の4対象のdisabled/aria-busy/文言が前後同一。既存の二重送信防止不足を今回修正したとは称しない |
| 実ページ表示 | 連絡先active/pending_dedup_reviewと仕入先の3状態×幅390/640/767/768/1279/1280×日英×明暗=72前後組。入力欄を含め、初期横overflow増加0、実Tab/ShiftTab到達後の対象文字/本体/輪郭欠け0、配置順序前後同一 |
| キーボード | 3状態で取消/更新のEnter/Spaceと入力Enterを前後比較。取消は書込0、更新は同一payload。textarea Enterは改行のまま。Escは専用ページの既存動作を保持しDrawerの閉じる仕様を流用しない |
| 品質 | 対象strict eslint、新規意味的ページ試験、既存coverage/check:all/build/Storybook、最新PR必須CIを成功。新CI追加なし |

APIをmockした実ページ検証であり、本番認証や実データ送信の検証とは区別する。640pxは狭幅であり実200%ズームではない。表示欠け/属性差/失敗があれば未合格として原ログを保存し、対象外CSS追加で解決しない。

#### 維持・担当・停止・戻し方

外観のownerは既存Button.tsx/Button.css、配置は既存components.css/PageLayout。Generatorは指定3製品と検証、設計担当は照合/カード/記録、POは今回の実装と新番号GOを判断する。実装承認後に担当を確定し、この草案でサブエージェントを起動しない。既存CIと実ページ試験で維持する。差異発生時は設計へ戻す。戻す場合は本移管PR単位で、DB復元を伴わない。

#### Architect自己審査（Planner作成後）

判定: APPROVE（設計合格）。同一AIの自己審査であり独立した第二者レビューではない。
根拠: 対象4件のtype/属性/配置ownerと2つのPATCH・遷移先を実物照合、共有Buttonのnative属性転送で表現可能。対象外の重複確認と未導入の送信ロックを明示、72前後表示組と操作/API内容の合否を実装検収へ設定。過去実測の適用限界を明示し、新たな外観保証を創作していない。
設計上の未解決前提なし。今回の実装承認・実装・表示検収は未実施。設計合格はそれらやGOの代わりではない。カードは別添草案、正式チェック後もPO承認までは未発行。

AL形式検査: validateDesignDoc/validateMaintenanceSectionエラー0、task-state成功、diff-check成功。card-lint初回L29（読んだ節の記載欠落）1件を実際のguards確認後に修正し再実行exit0、L24長行警告2のみ。カード草案はal-fullpage-button-card.txt、未発行。製品diff0。

2026-09-13 AL実装承認: 今回4件の実装承認質問へのPO原文「進めてくれ」を受領。既存button_generatorへCARD-AL-FULLPAGE-01を発行。設計担当は製品を編集せず検収/記録を担当する。新GO/本番操作は未承認。

2026-09-13 AL実装検収済み: PO原文「進めてくれ」で実装承認。4ボタン移管、root逆変換2ページ一致・実表示72前後組/操作24前後組成功、実装担当266試験/品質成功を原ログ確認。共通100/旧305。根拠: docs/handoff/design-system-recon/evidence-20260910/al-fullpage-implementation.md。PR3461実装更新へ、今回番号付きGO/マージ/本番未実施。

### AM. スタッフの登録・簡易編集・専用編集6ボタン（2026-09-13設計案）

状態: PO原文「進める」に基づく次便設計。今回6件の実装承認は未受領。既存のあるべき姿/KGIを継承し、6件という対象選定は設計担当案。ALは製品PR3461本番反映済み、結果文書PR3463もmainへ統合済み。基準af269ae20ed2f52e6cd49ba0403ad7799e3a3870。

目的: スタッフを登録・編集する3フォームの取消/登録/更新を共通Buttonへ揃え、保存内容・完了後の動作を保持する。成功は対象6/6移管・業務本文差分0・各フォームの検証成功で判定する。今回6件をPO発言として代筆せず、実装前にPOの判断を受ける。

#### 実物調査と対象

[対象6原文・2ページと共有7ファイルのhash](../../handoff/design-system-recon/evidence-20260910/am-staff-button-audit.json)。TypeScript構文再測定で共通100/旧prefix305（button/Link/aを含む実運用母数）。6件成功後の期待値は106/299。検査対象除外はstories/test/spec/design-previewで既存と同じ。

| 対象 | 実物の行 | 固有の保持条件 |
|---|---|---|
| StaffPage 登録2件 | :299〜302 | POST /staff、submitting時の取消/登録disabled、登録中文言、連投防止、staff_code空ならpayloadから除外/指定時trim |
| StaffPage 簡易編集2件 | :321/322 | PATCH /staff/:id、6項目のみ。成功でDrawerを閉じ一覧再取得。通常編集の保存ロックなし |
| StaffEditPage 専用編集2件 | :225/226 | PATCH /staff/:id、全項目とui_preferences6個。本人を編集したときだけ設定再取得を待ち、/staffへ遷移 |

StaffPage:147〜176の登録payloadとStaffPage:179〜198の簡易編集payloadは異なる。StaffEditPage:121〜145の全項目編集も別契約。本人条件はselfStaffId !== null && Number(id) === selfStaffId。UiPrefsContext:83〜126は実API /staff/meを取得し、失敗を内部で捕捉してdefaultへ戻す。Providerなしでは:154〜165のdefault/no-opに落ちるため、それだけで本人refresh成功としない。表示テーマは同:128〜130でThemeContextへ委譲されているので、ui_preferences.dark_mode保存を即時テーマ切替の保証としない。

#### 実装契約・対象外

候補製品はfrontend/src/pages/staff/StaffPage.tsx、frontend/src/pages/staff/StaffEditPage.tsx、新規frontend/src/components/StaffFormButtonMigration.test.tsxの3ファイル。既存../../components/Buttonのnamed importを各ページへ追加し、監査AM-01〜06だけbutton開始/終了tagをButtonへ、旧classNameを除去、取消3=secondary、登録/更新3=primary、全size md明示。

type明示6/6、disabled既存2/6、対象ボタンへのstyle/ref/form属性追加対応0。type/onClick/disabled/children/条件式、DOM順、form/onSubmit、wrapper/maxWidth、hooks/全payloadを逐語保持。Button.tsx:41〜93のnative属性転送を利用し、loading/loadingText/新disabled/aria-busy/fullWidth/style/layoutClassNameを追加しない。

スタッフの権限判定、role_id・Firebase UID・UI設定の扱いは変更しない。一覧の新規起動/編集/削除/本人削除制約、行クリック/リンク、Bot、他ページ、共有部品/CSS/入力/翻訳/認証/API/DB/依存/CIは対象外。表/報酬3/カレンダー色保留、新CI最後。新規認可やアカウント変更の仕様を設計・実装しない。

#### Why・代替とリスク

同一スタッフ領域の3フォームで、既存Buttonへ転送できるnative属性6/6に限定し、送信処理を変更せず外観を一箇所へ寄せられる。form-actionsの配置ownerはcomponents.css:46〜51、Button.css:2〜17のnowrap/標準paddingを使用。ALの72表示組・24操作組成功はこのスタッフ画面の検収ではない。Modalの長い登録フォームと本人設定再取得は本便で個別に検証する。

専用編集2件だけ先行する案は同じスタッフ編集の簡易画面に旧外観が残るので不採用。Botの6件も混ぜる案はキー発行/別payloadの責務を増やすため不採用。CSS拡張案は移管以外の影響を増やすため不採用。幅不足やfocus欠けが出たら該当移管を未合格として設計へ戻し、本便へCSS修理を加えない。

外部導入事例や新ライブラリ仕様の調査は不要。新APIを導入せず、自社の原文6件・共有Button・既存状態管理と前後検証が直接根拠。新ADR不要、ADR-113/067/027/073と既存Modal/Drawer方針を継承。このWhyを既存ADRへ接続できる根拠として残す。

#### 受入条件

| 基準 | 検証方法 |
|---|---|
| 対象6/6・業務差分0 | import/tag/class/variant/size逆変換で2ページが基準と全バイト一致。監査JSONのtype/disabled/children一致。製品差分3ファイルのみ |
| 3フォームの保存/取消 | 実ページ・実入力・実Modal/Drawerをmountし全通信を合成mock。クリック/入力EnterでPOST/PATCHのURL・ID・全payloadと成功close/reload/遷移を確認。取消書込0、失敗時入力/エラー保持、再度開いた際の入力状態を前後比較 |
| 登録制御 | staff_code空時のキー不在とtrim済指定値、空文字null化、role_id数値化、6設定booleanを検証。姓/名/メール/役割requiredの無効入力で送信0。登録pending中disabled2・文言維持・連投0・失敗後復帰 |
| 本人更新の設定再取得 | 実UiPrefsProviderを使用し認証入口とAPIのみmock。初回/staff/meと更新後再取得を区別。専用編集のself/other/nullで追加再取得1/0/0を確認。selfでは完了を待って一覧へ移動。再取得失敗時もProviderが既存どおり内部捕捉して遷移することを確認。簡易編集へ本人refreshを追加しない |
| 通常編集制御 | 簡易/専用編集へ新たな保存ロックを導入しない。pending時の対象disabled/aria-busy/文言が前後同一 |
| 実表示 | 登録/簡易/専用の3フォーム×6幅390/640/767/768/1279/1280×日英×明暗=72前後組。さらに登録pending24組。計96組。入力を省かず実Tab/ShiftTabで対象へ到達、文字/本体/輪郭の4辺欠け0、初期横overflow増加0、並び順一致 |
| キーボードと終了 | 各フォームの取消/送信Enter/Space、入力Enter、Escを前後比較。Modal/Drawerの閉じる/再開とfocus復帰、専用編集の一覧遷移を別々に確認。programmatic focusだけをTab成功としない |
| 品質 | 対象strict eslint、新規ページ回帰、既存coverage/check:all/build/Storybookと最新PR必須CIを成功。新CIは作らない |

96表示組は実装後の計画で、実行済みではない。ローカル合成データの検証は本番認証・実アカウント更新の検証と区別する。640pxは狭幅であり実200%zoomではない。本番のスタッフ権限/Firebase UIDを試験目的で書き換えない。

#### 維持・担当・停止・戻し方

外観は既存Button、配置は既存form-actions/Modal/Drawerが所有する。Generatorは指定3製品と試験、設計担当は実物照合/カード/実ページ検収/台帳、POは今回6件の実装と将来の番号付きGOを判断する。承認後に担当を確定し、この草案だけで新AIを起動しない。維持は新規ページ回帰と既存CI。本便単位で戻せる変更としDB復元なし。原hash差異/契約外修正/検証失敗は記録して設計へ戻す。

#### Architect自己審査（Planner作成後）

判定: APPROVE（設計合格）。同一AIの自己審査であり、独立した第二者レビューではない。
根拠: 6原文のnative属性と共有Buttonを照合し、3種のpayload/登録ロック/本人refresh差を検証可能な形に分離。Provider外no-opの誤検収を排し、認証/APIのmock境界と実部品の検収条件を明示。権限/認証の仕様変更は含まれない。過去成功の適用限界と不成立時の停止を明記。
設計上の未解決前提なし。今回のPO実装承認、実装、96組の実表示検収、製品CIは未実施。カードは未発行草案で、形式検査成功も実装開始承認とはしない。

AM形式検査: validateDesignDoc/validateMaintenanceSectionエラー0、task-state/diff-check成功、card-lint exit0（長行警告1のみ）。未発行カードam-staff-button-card.txt。製品差分0。

2026-09-13 AM実装承認: 今回6件の実装承認質問へのPO原文「進める進める」を受領。既存button_generatorへCARD-AM-STAFF-01を発行。rootは製品を編集せず検収/記録を担当、新GO/マージ/本番は未承認。


2026-09-13 AM実装検収: PO原文「進める進める」で承認、6ボタン移管。root逆変換2ページ/共有7hash一致、96表示/29操作前後組成功。担当32新規/298全体試験と品質成功を原ログ確認。共通106/旧299（最新main統合前）。根拠: docs/handoff/design-system-recon/evidence-20260910/am-staff-implementation.md。実装検収APPROVE。PR3468実装更新・統合後品質/CIへ、今回番号付きGO/マージ/本番未実施。


2026-09-13 統合後確認: main b52a4defを通常merge（ad093b7b）。台帳末尾競合は両側の記録を保持し、完全同文の重複1件だけ整理。製品3hash/共有7hash不変。root直接実行で28files/311tests（coverage statements15.1%）、check:all（218warnings/0errors）、build、Storybookすべてexit0。ログはcheckpoint内am-integrated-*.log。merge時フックの対象外ItemComparison/reviewIssues既存59warningsは記録し、チェック無効化/製品修正なし。統合後の構文母数はmain108/305→本便114/299（本便+6/-6、他便追加8）。元の106/299検収結果を上書きしない。PR3468へ保存、最新GitHub CIと今回番号付きGO待ち。マージ/本番反映は未実施。


## GO #3468受領（2026-09-13 15:26 JST記録）

PO原文「GO #3468」を今回チャットで受領。承認時HEAD1c5cccf2、対象はスタッフ3フォーム6ボタンのPR3468マージと自動本番反映・反映後確認。PO本人のGOであり、未有効のAI委任による発行ではない。
最新main c22ad508を通常統合（89d4a624）、台帳末尾競合は両側の根拠を保持。製品3/共有7hashは検収版と一致。新規API/DB/CI変更0、他便を本PRの変更と扱わない。CIが最新HEADで成功後、公式merge wrapperを使用。配備時新規backup/HEAD/health/公開6ボタンを確認する。現時点でマージ/本番未実施、反映結果はPR3468の本番反映欄へ保存する。


## AM本番反映完了（2026-09-13）

PO原文「GO #3468」に基づき、最新HEAD0829affdのCI38成功/8対象外・CLEAN、mainとの差分先行0、製品3/共有7hash一致を確認。公式wrapperでPR3468をmerge commitし本番反映を完了した。

- PR: https://github.com/shingo-ops/salesanchor/pull/3468 （MERGED、2026-09-13T06:32:24Z）
- merge: c50d719b2505c3e1d1977c4f36bdae39f14dae22
- deploy: https://github.com/shingo-ops/salesanchor/actions/runs/34742996601 （SUCCESS、job103685769339）
- root原ログ確認: salesanchor_db_20260913_153301.sql.gz 7.6M新規取得、配備HEAD c50d719b一致、Finalize/Verify成功。バックアップ復元試験は未実施。
- root直接公開確認: App/公開JS/API /api/healthすべてHTTP200、database/redis/celery connected。公開/assets/index-An53UlbI.jsの3フォーム6件に取消secondary/送信primary/size md、登録disabled2・pending文言、専用編集取消先/staffを確認。SHA256 ff0f29a262ab54b44330959f9d98b49a3f0c82563183374d2734c7baca236d26。

根拠と再現検査器: docs/handoff/design-system-recon/evidence-20260910/am-production-verification.json。初回ローカルPython CA不足は検証を無効化せずsystem curlへ、見出し数固定の検収器仮定は取消先との一意対応へ修正。失敗履歴をJSONに残し製品は変更していない。
設計自己審査・PO実装承認・root検収・GO受領・実装保存・マージ・本番反映済み。本番認証付きフォーム送信とPO目視は未実施。LINE再解析/3シート配信は本便対象外。残存旧299の次便選定は別の設計作業、表/報酬3/カレンダー色保留、新CI最後。


### AN. Bot管理3フォーム6ボタン（2026-09-13・未承認案）

#### 目的・既存の合意

親ideal-state.mdのPO原文「統一感のあるフロントエンドのUI/UXを実現したい」と承認済kgi.mdの共通部品一元管理を継承する。前便AMはPR3468本番反映済み、結果PR3478 main統合済み。今回「進める」は次便の調査・設計として受領し、AN製品実装承認・GOとは扱わない。
Bot登録・簡易編集・専用編集の取消/送信6件を共通Buttonへ寄せる案。成功条件は対象6/6の移管、業務本文差分0、表示96前後組・操作契約の合格。全体KGIを6件だけで達成済みとしない。

#### 観測事実と変更前後

固定1a8eed69a8d4e1c17cefc7dcef579f63493b17dd。TypeScript構文測定で共通114、旧299。旧はbutton/Link/aを含みstories/test/spec/design-previewを除外。成功後の期待は120/293。原文・行・2ページhash・共有10hashはdocs/handoff/design-system-recon/evidence-20260910/an-bot-button-audit.json。

| 対象 | 実物 | 保持する契約 |
|---|---|---|
| AN-01/02 登録 | BotsPage.tsx:259/260 | type button/submit、submitting時2件disabled、common.submitting/bots.registerIssueKey分岐 |
| AN-03/04 簡易編集 | BotsPage.tsx:281/282 | cancel closeDrawer、submit PATCH、保存ロックなし |
| AN-05/06 専用編集 | BotEditPage.tsx:88/95 | cancel /bots、submit PATCH、保存後/botsへ移動、保存ロックなし |

BotsPage.tsx:121〜145のPOST /botsはdisplay_name/purpose/status/discord_user_id/sender_email/owner_staff_idの6項目、bot_code非空trim時だけ追加。空discord/emailはnull、ownerはparseInt。成功でcreated.api_keyをnewApiKeyへ設定、Modal閉鎖・入力リセット・一覧とstaff再取得。:208〜213のキー表示/確認ボタンは変更しない。UIの確認で表示を消すだけであり、永続保存や再取得不可をフロントだけから保証しない。
簡易編集:149〜166と専用編集:61〜77のPATCH /bots/:idは同じ6項目。bot_code/api_keyを送らない。簡易は閉じてloadAll、専用は/botsへ遷移。Staff版の本人設定refreshは存在しない。エラー保持/通常編集pending時の有効状態を維持。
BotFormFields.tsx:33〜95でdisplay_name/purpose/owner_staff_idがrequired、sender_emailはemail型。登録はBotsPage:224〜256の実input/selectで同条件を持つ。英語登録ラベルはen.json bots.registerIssueKey = Register (Issue API Key)で前便より長く、狭幅の確認が必要。
Button.tsx:38/49〜87はnative属性を転送。対象6件すべてtype明示、既存disabled2件、style/ref/form指定0。Button.css:2〜17はnowrap、components.css:46〜51は右寄せflexで折返し指定なし。

#### 実装範囲・対象外

製品の許可候補はfrontend/src/pages/bots/BotsPage.tsx、frontend/src/pages/bots/BotEditPage.tsx、新規frontend/src/components/BotFormButtonMigration.test.tsxのみ。既存../../components/Buttonのnamed importを追加し、監査6件の開始/終了tagをButtonへ、classNameを除去、取消3 secondary/登録更新3 primary、size md明示。type/disabled/onClick/children/条件式・form・順序・wrapper・処理本文を逐語保持。逆変換で2ページの全バイト一致を確認する。
loading/loadingText/新disabled/aria-busy/fullWidth/style/layoutClassNameを足さない。登録のネイティブselect/既存英語直書き/インラインstyleは別の移行課題として維持し今回修正しない。
対象外5ボタン（新規起動、キー表示の確認、行編集、キー再発行、削除）とConfirmModal2個、rotate-key/delete処理、権限条件・行クリック、共有10ファイル、翻訳/認証/API/DB/secrets/CI/依存lockは変更禁止。キー発行/再発行の仕様変更と実キー発行操作は本便に含めない。

#### Why・選択理由・代替・リスク

3フォームが同じnative属性の共通Buttonへ転送可能（type6/6、直接style0/6）。原文逆変換で副作用処理の非変更を全バイト判定でき、1つの外観定義に6件を追加できる。登録だけは新規キー表示への遷移があるため、合成キーを返す試験でフローを独立検証する。
編集4件だけの案は登録の旧外観が残るため、まず同じ3フォーム6件を一組とする。登録ラベルが96表示組で収まらない場合は本案をREVISEへ戻し、編集4件の先行案へ分離する。CSS拡張/文言短縮を実装役の判断で追加しない。キー再発行/削除ボタンも一括移行する案は副作用の対象を増やすので今回不採用。
外部事例と新ライブラリ/API仕様調査は不要。既存自社部品の属性契約・対象原文が直接根拠で、AMの96組成功をAN成功の証明には使わない。新APIは導入しない。ADR-113/067/027/073を継承し、実Modalの方針はADR-122参照。新ADRは不要、Whyの根拠はこの節と監査JSONへ接続する。

#### 受入条件・検証方法

| 基準 | 検証方法 |
|---|---|
| 6件移管、本文差分0 | 原文6件の属性/条件式一致、2ページ逆変換全バイト一致、共有10hash不変。製品差分は指定3ファイルのみ |
| 登録payload/キー表示保持 | 実ページ/入力/Modalをmount、POST /botsの全payloadとbot_code空時キー不在・指定時trim、null化/owner数値化を照合。成功で合成APIキー表示、Modal閉鎖、reset、bots/staff追加GET各1。確認ボタンで表示消去、再開時入力初期値を確認。実キーを使用・保存しない |
| 登録必須/連投/失敗 | required3条件と不正emailは送信0。pendingでdisabled2・文言保持・連投0、拒否後エラー/入力保持・解除・再試行成功。Esc/ヘッダXを独断でロックせず前後比較 |
| 編集payload/遷移 | 簡易・専用PATCH URL/ID/6項目全一致、bot_code/api_key送信0、キー発行POST0/rotate0/delete0。成功は簡易close+一覧再取得、専用/bots遷移。失敗入力保持、保存中のdisabled/aria-busy/文言が前後同一、設定refresh追加0 |
| 権限と非対象の保持 | 実usePermissionsをAPI合成で使用しbots.create/update/deleteの許可/拒否を確認。対象フォーム操作で再発行/削除通信0。非対象5ボタン/ConfirmModal2個は逆変換全文一致で保持を保証し、実副作用は実行しない |
| 実表示96前後組 | 3フォーム×6幅390/640/767/768/1279/1280×日英×明暗=72組＋登録pending24組。入力を省かず実Tab/ShiftTab到達、文字/本体/フォーカス輪郭の四辺欠け0、初期横overflow増加0、順序一致。登録長ラベルを省略しない。disabledは通常状態でTab/輪郭を検証 |
| キーボード/終了 | 全3フォーム取消/送信Enter/Space、入力Enter、Escを前後比較。Modal/Drawerのclose/reopenとfocus復帰、専用編集の一覧遷移を検査。合成キー表示/確認の操作も前後比較 |
| 品質 | 対象3strict eslint、新規回帰、既存test:coverage/check:all/build/build-storybookと最新PR必須CI成功。失敗は原因と原ログを保存し、品質条件を弱めない |

試験は実ページ/入力/Select/Button/Modal/Drawer/Router/翻訳を使い、認証入口・APIだけ合成する。全外部通信を遮断。本番Bot・実APIキー・Discord連携を試験用に操作しない。96組は実装後の計画で未実行。本番認証/全App/sidebar/PO目視とローカル検証を区別し、640pxを実200%zoomとはしない。

#### 維持・担当・戻し方

外観ownerはButton、配置ownerはform-actions/Modal/Drawer、回帰は新規Botページ試験と既存CI。設計担当がカード・逆変換・表示操作検収・台帳、承認後の実装担当が指定3ファイルと品質検証を担う。未承認草案だけで既存担当を起動せず新AIも起動しない。原文/hash差異・範囲外修正・検証失敗は停止し設計へ戻す。戻しは本便の製品差分revert、DB変更なし。表/報酬3/カレンダー色保留、新CIは最後。

#### Architect自己審査（Planner作成後）

APPROVE（AN設計合格）。同一AIによる自己審査であり独立第二者レビューではない。対象6件/共有10ファイル/3送信契約/権限とキー表示の境界が実物で特定でき、逆変換・96表示組・API合成検証で受入を○×判定できる。長い登録ラベルの未検証と失敗時のREVISE条件を明示し、既存キー発行ロジックの変更を禁止した。
設計上の未解決仕様なし。POの今回6件実装承認、製品実装、AN表示検証は未実施。カードは未発行草案。設計合格はPO承認/実装/GO/本番反映の承認を兼ねない。

AN形式検査: validateDesignDoc/validateMaintenanceSectionエラー0、task-state/diff-check成功、card-lint exit0（長行警告1のみ）。2ページ/共有10hash不変、製品差分0。カードは未発行草案。

2026-09-13 AN実装承認: 今回6件への実装承認質問にPO原文「進める」を受領。CARD-AN-BOTS-01を既存button_generatorへ発行。rootは検収/記録、製品実装へ自動切替しない。新GO/マージ/本番未承認。

AN試験前提の補足（2026-09-13）: 初回回帰32中4失敗を停止・再調査。root変更前後8観測で用途selectは非空4候補、selectedIndex=-1の負例はnative invalid/送信0、DrawerはDOM常設/権限拒否でopenクラスなしを確認。通常UIで用途を空にできるとはしない。必須属性/負例検査は維持し、DOM不存在の誤期待を開閉状態へ修正。CARD-AN-TEST-02を発行。製品変更追加0、受入条件の緩和なし。


2026-09-13 AN実装検収: PO原文「進める」で6件実装承認。root逆変換2ページ/共有10hash一致、最終96表示・24操作+6閉鎖再開前後組成功。試験前提8観測で初回4失敗を試験のみ補正、担当32新規/343全体試験・品質成功を原ログ確認。共通120/旧293。根拠docs/handoff/design-system-recon/evidence-20260910/an-bot-implementation.md。実装検収APPROVE、PR3480実装更新と最新main/CIへ、今回番号付きGO/マージ/本番未実施。

### AO. チーム3フォーム6ボタン移管案（2026-09-13）

状態: 設計草案。今回PO原文「進める」はAN完了後の次便調査・設計の続行。AO6件の実装承認は未受領。既存の全体目的は再承認対象にしない。mode: handoffを継承する。

#### 目的・実物根拠

PO合意済みの「1ヵ所直せば全ページが変わる」目的に沿い、チーム登録Modal・簡易編集Drawer・専用編集の取消/送信6件を既存Buttonへ集約する。操作と業務処理を維持し、6件移管/本文差分0を○×判定する。
基準116b1cf667addd0b6d3b68a574641e0081dc4517。AN結果文書PR3485 merge87d29d72以後のfrontend差分0を直接確認。構文測定で共通Button120/旧btn293、期待126/287。旧母数はbutton/Link/aのbtn-*、stories/test/spec/design-preview除外。原文6件・2ページ/共有12hash・対象外6原文はdocs/handoff/design-system-recon/evidence-20260910/ao-team-button-audit.json。

| 対象 | ファイル・開始行 | 変更後 |
|---|---|---|
| AO-01/02 登録取消/作成 | frontend/src/pages/teams/TeamsPage.tsx:200/203 | Button secondary/primary、size md |
| AO-03/04 簡易取消/更新 | frontend/src/pages/teams/TeamsPage.tsx:221/224 | 同上 |
| AO-05/06 専用取消/更新 | frontend/src/pages/teams/TeamEditPage.tsx:67/74 | 同上 |

TeamsPage.tsx:95〜128のPOST /teamsとPATCH /teams/:idはname原値、leader_idの非空Number変換/空null、description原値/空nullの3項目のみ。作成成功はModal閉鎖・emptyFormへ初期化・GET /teams再取得、簡易成功はcloseDrawer・GET再取得。TeamEditPage.tsx:26〜55はGETでnullを空文字へ整形し、同じ3項目PATCH成功で/teamsへ戻る。全3フォームにsubmitting/保存中disabled/連投防止なし。Bot便の連投抑止を誤って追加しない。
TeamFormFields.tsx:25〜47はname必須、leader_idは任意number/min1、descriptionはtextarea。textarea内Enterは改行のまま、入力欄Enter送信とは分ける。既存name/descriptionのtrimなしも保持する。
TeamsPage.tsx:177/281/295はcreate/update条件、行クリックはupdateで制限。280のメンバー一覧起動はupdate条件の外、238/252のメンバー追加/削除はteams.manage_members条件。App.tsx:231〜232に専用routeがあり、TeamEditPage自身にusePermissions条件はない。新しい認可仕様を本便で加えない。
Button.tsx:38/49〜87はnative属性を転送。対象type明示6/6、disabled/style/ref/form指定0/6。Button.css:2〜17はnowrap、components.css:46〜51は右寄せflex。TeamsPage.cssはメンバー追加formの下余白のみ。Modal.tsx:112は閉鎖時DOMなし、Drawer.tsx:130〜136はDOM常設/openクラスで判定する。既存Bot回帰は構成参考のみ、Team専用回帰はgit grepで該当0（新規追加する）。

#### 実装範囲・対象外

製品許可候補はTeamsPage.tsx、TeamEditPage.tsx、新規frontend/src/components/TeamFormButtonMigration.test.tsxの3件のみ。2ページへ../../components/Buttonのnamed import追加、監査AO-01〜06の開始/終了tagだけButtonへ、旧className除去、取消secondary/送信primary/size mdを明示。type/onClick/children/条件式/改行と残り本文は逐語保持。逆変換で2ページ全バイト一致を判定する。
loading/loadingText/disabled/aria-busy/fullWidth/style/layoutClassNameやpending stateを追加しない。form順序・wrapper・入力・共有12ファイル・翻訳・依存lockは不変。対象外6ボタン（新規起動、メンバー追加、メンバー削除、メンバー一覧、行編集、チーム削除）とメンバーModal、ConfirmModal、権限/認証/route、API/DB/secrets/CIは変更禁止。実チーム/メンバー/外部APIへの書込操作も禁止。

#### Why・代替・リスクと対処

3フォームともnative属性6/6が既存Buttonに転送でき、共有入力は同じ1ファイル、送信は同じ3項目である。原文逆変換とAPI合成試験で、外観移管と業務処理維持を別々に判定できる。Teams6件は同じ編集対象・フォーム契約で完結する。リード等の別画面やメンバー管理まで広げる案は追加の送信契約を含むため後便、専用編集2件だけの案は同じチーム画面の旧外観4件を残すため今回は採用しない。
保存中の連投防止が無い点は観測事実であり、この見た目移管便では仕様変更しない。合成APIのpending2回送信で前後の送信回数が同じことを確認し、本番で連投試験はしない。新たなロック追加が必要なら別の目的・設計・承認で扱う。
狭幅やfocus欠けが発生したら設計をREVISEへ戻す。CSS拡張/文言短縮/入力省略/成功条件緩和で通さない。Drawer閉鎖をDOM不存在と誤判定しない。APIの非同期完了後の再取得も待って回数を比較する。
外部事例・新ライブラリ/API仕様調査は不要。今回の根拠は既存社内部品と6原文の直接照合であり、ANの343試験/96表示成功をAO成功の証明へ転用しない。ADR-113/067/027/073/122の既存決定を継承し、新ADRは不要。後続ADRが必要になればこのWhyと監査JSONを根拠にする。

#### 受入条件・検証方法

| 基準 | 検証方法 |
|---|---|
| 6件移管・業務本文差分0 | 全原文/属性照合、2ページ逆変換全バイト一致、共有12hash一致、対象外6原文一致。製品差分は指定3ファイルのみ。共通126/旧287（基準更新時は他便増減と分ける） |
| 3フォームpayload維持 | 実ページとTeamFormFieldsをmount、POST/PATCH URL/ID/3項目を照合。leader空null/数値42、description空null/非空、name/descriptionの前後空白保持、is_active/member_count等の追加0。入力Enter/送信クリックで成立 |
| 入力制約 | 各3フォームのname空、leader0、leader負数はnative invalid・送信0。leader空はvalid。textarea Enterは改行・書込0。試験はinput/textareaを実物使用 |
| 成功・取消・失敗 | 作成close/reset/GET teams追加1、簡易close/reset/GET追加1、専用/teams遷移。取消は書込0、閉じて再開時の値/焦点を前後比較。失敗は入力・フォームを保持しエラー表示、再試行成功 |
| pending契約保持 | 全3フォームで2ボタン有効・文言不変・新aria-busyなし。独立ケースでpending中に送信2回した前後の同一通信回数2を合成APIだけで照合。ロック追加0。取消/Esc/ヘッダX閉鎖・再開も既存挙動を比較 |
| 権限と範囲外通信0 | 実usePermissionsに合成/me/permissionsを与えcreate/update許可拒否と行クリックを確認。Drawer拒否時はopenクラスなし。対象操作でmembersパスへの全通信0・DELETE0・/staff/meへの書込0。フルページに新permission fetch/新ガードを追加しない |
| 実表示144前後組 | 3フォーム×6幅390/640/767/768/1279/1280×日英×明暗=通常72組＋全3フォームpending72組。入力を省略せず実Tab/ShiftTab、文字/本体/focus輪郭4辺欠け0、初期横overflow増加0、順序一致。640pxを実200%zoomと称さない |
| 操作30前後組以上 | 各3フォームの取消Enter/Space、送信Enter/Space、入力Enter、Esc、pending、失敗の24組＋Modal/Drawerの通常X・pendingEsc・pendingX各3で6組。textarea EnterとDrawerフルページ遷移は別途試験。focus/閉鎖/再開/遷移/通信回数を同時比較 |
| 品質 | 対象3ファイルstrict eslint、Team新規回帰、既存test:coverage/check:all/build/build-storybook、最新PR必須CI成功。未実行を合格と記録しない |

実ページ/入力/Button/Modal/Drawer/Router/翻訳/usePermissionsを使用し、認証入口とAPIだけ合成。表示検収は実UiPrefsProvider使用。全外部通信を遮断し、本番書込・実認証操作なし。全App/sidebar・PO目視・本番認証付き送信とは区別する。144組と品質検証は実装後の計画で現時点未実行。

#### 維持・担当・戻し方

外観の担当はButton、配置はform-actions/Modal/Drawer、操作の維持は新規Team回帰と既存CI。設計担当が草案/審査/カードと直接照合、PO承認後の実装担当が指定3ファイルと品質検証を担う。カードは未発行草案、承認前の担当起動・新サブエージェント起動なし。基準原文/hash不一致、範囲外変更、検証失敗で停止し設計へ返す。本便差分revertで戻せDB復元不要。表/報酬3/カレンダー色保留、新CIは全画面統一後の最後。

#### Architect自己審査（Planner草案作成後）

APPROVE（AO設計合格）。同一AIの自己審査であり独立第二者レビューではない。実物再照合で原文6/type明示6/対象外6、2ページ・共有12hashが一致。3送信契約、ロック不在とメンバー操作の境界が明確で、逆変換・144表示組・合成API回帰で受入を○×判定できる。ADR-113のhandoff様式・既存Button/Modal/Drawer契約・既存品質チェックとの矛盾なし。設計/維持様式エラー0、task-state成功。
設計上の未解決前提なし。AO実表示・操作検証は未実行で、失敗時は設計へ差し戻す。POの今回6件実装承認/製品実装/今回GOは未取得。設計合格をこれらの承認に代えない。

AO審査追記: 同一AIによる設計自己審査APPROVE。原文6/type6/対象外6・2ページ/共有12hash一致、製品差分0。design/maintenanceエラー0、task-state/diff-check成功、未発行カード草案のcard-lint exit0（長行警告1のみ）。実装承認待ち、実装/144表示組未実行。


AO実装承認・担当引き継ぎ: 2026-09-13 22:34 JST、今回6件の実装承認質問へのPO原文「進める」を受領。AOの製品3ファイル・品質検証を承認済み。最新main1021268623f2dba566d953fea056ff548ae28f3aまでfrontend差分0、対象2ページ/共有12hash一致を直接確認。collaboration.list_agentsではrootのみで、従前の実装担当は現存しない。起動指示の新サブエージェント暗黙起動禁止に従い、新担当1名の委任確認待ち。rootは製品実装へ切替しない。カードは担当確定後の正式発行待ち、製品変更0。今回番号付きGO/マージ/本番承認は含まない。

AO担当委任承認: 新しい実装担当1名への委任質問にPO原文「進める」を受領。CARD-AO-TEAMS-01をteam_button_generatorへ発行し、製品3件と品質検証を委任する。rootは直接照合・実表示操作検収・文書を担当。新番号GO/マージ/本番の承認は含まない。


AO実装検収完了: POの実装/新担当1名の委任承認後、6ボタン移管と34回帰を実装。root逆変換2ページ/共有12hash一致、144表示・37操作前後組全成功。担当377試験・品質成功の原ログを確認。起動前EPERMと利用上限の中断履歴を保持。共通126/旧287。根拠docs/handoff/design-system-recon/evidence-20260910/ao-team-implementation.md。PR3487へ保存・最新main統合/CI確認、今回GO/マージ/本番未実施。

### AP. リード3フォーム6ボタン移管設計（2026-09-14）

状態: 調査・設計。PO原文「推測は禁止して事実確認を怠らずに確実性を重視して最も効果があり、現状把握の粒度が細く、精度が高いエビデンスを確立して安全に進めてくれ、確立したなら進める」を受領。条件付き続行指示として扱う。全体目的は既存合意を継承し再承認対象にしない。新担当への委任、今回番号付きGOは未受領。rootは設計担当を継続する。mode: handoff。

#### 目的・選定と事実根拠

既存の「1ヵ所直せば全ページが変わる」目的に沿い、リード登録Modal・簡易編集Drawer・専用編集の取消/送信を既存Buttonへ移管する。KGIは対象6/6移管、業務本文の逆変換差分0、対象外6/6保持、共有21ファイルhash不変、表示・操作の受入違反0。利用頻度・工数短縮・売上効果は未測定で、最大の事業効果を証明したとはしない。

基準e39fa65abb83837a7909290b993a8cd363a11ef9。専用worktreeとorigin/main一致、preflight成功、作成時未保存0。構文監査は共通131/旧287、期待137/281。前回AO126からの共通+5はPR3492の商品詳細Drawerの追加5件で、リード2ページ/Button2は前回結果文書merge7b3aea8cから差分0。原文/共有hash/候補比較は[ap-lead-button-audit.json](../../handoff/design-system-recon/evidence-20260910/ap-lead-button-audit.json)、再測定は同ディレクトリap-lead-audit.cjs。行番号は基準時の案内で、置換条件には原文を使う。

| 候補 | 直接確認した範囲 | 選定理由・制約 |
|---|---|---|
| リード6件 | 2ページ、同一リードの3フォーム、POST1/PATCH2契約 | 今回採用。1領域で登録/簡易/専用を揃える。失注条件と実時間更新の検証は追加必須 |
| Badges/Buddy/Shifts/StaffReports | 各1ページ1フォーム2件、合計8件 | 4領域をまたぎ、数値変換・終了処理・時刻・報告期間など別契約。別便へ。簡単さや優先度を利用実績なしで断定しない |
| Notifications | 1ページ1フォーム2件 | Webhook URL登録を含むため今回混ぜない。実Webhookの試験は禁止 |
| 専用リード編集2件のみ | 1ページ1フォーム | 4件を残す。今回の3フォーム全体を揃える目的に対して採用しない |

#### 変更内容・許可ファイル

| 対象 | 基準のfile:line | 変更後 |
|---|---|---|
| AP-01/02 登録取消/登録 | frontend/src/pages/leads/LeadsPage.tsx:439/440 | Button secondary/primary、size md |
| AP-03/04 簡易取消/更新 | frontend/src/pages/leads/LeadsPage.tsx:540/541 | 同上 |
| AP-05/06 専用取消/更新 | frontend/src/pages/leads/LeadEditPage.tsx:289/290 | 同上 |

製品許可は上記2ページと新規frontend/src/components/LeadFormButtonMigration.test.tsxの3ファイルのみ。2ページに../../components/Buttonのnamed importを追加。監査原文6件の開始/終了tagだけをButtonへ、classNameを取消variant="secondary"/送信variant="primary"とsize="md"へ置換する。type/onClick/children/条件式と残り本文は逐語保持。importと6件を逆変換し、元2ページとの全バイト一致で判定する。

loading/loadingText/disabled/aria-busy/fullWidth/style/layoutClassName/pending stateを追加しない。type明示6/6、保存中ロックなしが現行。入力・wrapper・Select/Combobox・Modal/Drawer・権限・SSE・route・翻訳・依存・API/DB/CI変更禁止。対象外6原文は新規起動1、案件化Modal2、行内案件化/統合/削除3。MergeLeadModal、ConfirmModal、スコアも対象外。本番リード・外部通信・実Webhook・secretsに触れない。

#### 3送信契約・読み取り境界

LeadsPage.tsx:187〜215登録POST /leadsは15項目。customer_name/statusは原値、company_name/email/phone/channel_type/initiative/type/temperature/estimated_scale/customer_type/response_speed/notes/countryは空文字のみnull、monthly_forecastは非空Number/空null。成功はModal閉鎖・emptyCreateFormへreset・一覧再取得。登録にはLostReasonFieldsもclose_reasons送信もない。status=lostを選べる現状を編集契約で上書きしない。

同:218〜244簡易PATCH /leads/:idはcustomer_name/email/phone/status/type/notes/countryの7項目＋失注時2項目。customer_name/status原値、残り5項目は空null。id/formが無ければ送信しない。成功はcloseDrawer/reset/一覧再取得。LeadEditPage.tsx:129〜160専用PATCHは登録と同じ15項目＋失注時2項目、成功は/crm/leadsへ移動。

LeadFormFields.tsx:44〜56のhelperはstatus!=lostで追加キー0、lostならclose_reason_memo（空null/原値）とclose_reasons（選択なし[]、選択あり[{reason_id:Number(id),is_primary:true}]）を追加。LeadsPage.tsx:100〜110とLeadEditPage.tsx:84〜105は既存失注理由を入力へ復元せず空で初期化する。これは変更前の観測であり、保存によるDB上の実際の消去を今回実測したとはしない。今回の見た目変更で修正せず、空の再送信を含む前後のpayload一致を検査する。必要なら別テーマで検討する。

LeadsPage.tsx:145〜184はstatus絞込GET /leads、GET /close-reasons?type=lost、fetch型SSE /api/v1/leads/stream。SSEのevent:updateで一覧再取得、pingは無視（useSSE.ts:75〜90）。合成ストリームと認証入口だけを置き換え、hook本体は使用する。通常の再取得件数検証ではイベントを送らず、SSE再取得は別ケースで明示イベントを送る。

CountryCombobox.tsx:35/113/180、ChannelTypeCombobox.tsx:35/113/180はGET /countries・/channel-masters、active絞込、文字入力はqueryのみ更新、候補クリックでcode/platform確定。入力だけでpayloadに反映されたと誤判定しない。候補確定・クリア・未選択文字入力後blurを実部品で検査する。

LeadsPage.tsx:312/520はcreate権限で起動、update権限で行クリック。App.tsx:163は専用route、専用ページ独自のusePermissions条件はない。認証/認可の新仕様を加えない。取得失敗・失注候補取得失敗は既存エラー表示のまま（専用取得処理:84〜123）。

#### 受入条件・検証方法

| 条件 | 必須検証 |
|---|---|
| 原文・範囲 | 2ページ逆変換全バイト一致、対象外6原文/共有21hash一致。製品差分3件のみ。共通137/旧281。他便増減は再測定して分離 |
| payload | 実3フォーム状態でPOST/PATCH URL/ID/全キー/値一致。空null、前後空白保持、monthly空/0/42、簡易への15項目流入0。編集2フォームlostの選択あり/空/非lost復帰で17/9または15/7キー、登録lostでも15キー。未編集再保存の理由空も保持 |
| 入力制約 | 3フォームcustomer_name空と不正emailはnative invalid/送信0。登録/専用monthly負値・小数はinvalid、0/空はvalid。textarea Enterは改行/送信0。国/チャネルは実候補クリック・クリア・未確定文字列を操作 |
| 成功/取消/失敗 | 登録close/reset/GET追加1、簡易close/reset/GET追加1、専用一覧遷移。取消書込0。失敗は入力保持と既存エラー、再試行成功。Modal/Drawer閉鎖と再開・focus復帰、Drawerから専用へのURL/ID一致 |
| pending | 全3フォームの2ボタン有効・文言/aria状態維持。合成APIで独立2回送信の回数が前後2。取消/Esc/X閉鎖も前後一致。連投防止を無断追加しない |
| 権限/更新 | 実usePermissions+合成/me/permissionsでcreate/update許可拒否。Drawer拒否はopenクラスなし。SSE update1回でGET追加1、pingで0、フォーム入力が前後同じ。対象操作でDELETE/convert/merge/スコア書込0 |
| 実表示240前後組 | 登録通常・簡易非lost/lost・専用非lost/lostの5構成×6幅390/640/767/768/1279/1280×日英×明暗×通常/pending=240組。実UiPrefsProvider・全入力を使用。Tab/ShiftTabで到達、文字/本体/focus輪郭の四辺欠け0、初期横overflow増加0。狭幅で下部まで実scrollする。640pxを実200%zoomとは呼ばない |
| 操作 | 3フォーム×取消Enter/Space・送信Enter/Space・入力Enter・Esc・pending・失敗の24前後組＋Modal/Drawerの通常X/pendingEsc/pendingXの6組。textareaEnter各3、Drawer専用遷移1、SSE update/ping、国/チャネル、lostの追加ケースを別に照合 |
| 品質 | 対象3strict eslint、新規実ページ回帰、既存LeadFormFields試験、test:coverage/check:all/build/build-storybook、最新PR必須CI成功。既存部品試験3件だけでページ送信合格としない |

実ページ/実入力/Select/Combobox/Button/Modal/Drawer/Router/翻訳/usePermissions/useSSEを使用。認証入口・API・SSE transportのみ合成し、外部通信を遮断する。実認証・全App/sidebar・本番送信・PO目視は別であり未実施。240表示組と新規回帰は実装後の計画、実行済みではない。

#### Why・リスク・接触面と維持

Button.tsx:38/49〜87はnative属性を転送でき、対象6件に特殊属性はない。6件移管を逆変換で隔離し、3種類のpayloadとlost分岐を実ページで照合できるため、見た目の集約と業務挙動の維持を個別に判定できる。AOの成功件数をAP成功へ転用しない。外部導入事例・新ライブラリ調査は不要（既存社内部品への機械的移管）。ADR-113/067/027/073/122を継承、リード状態はADR-109、統合はADR-119の境界に従う。新ADR不要、将来のWhyには本監査と上記代替比較を利用できる。

リスクは長いフォーム/失注分岐によるfocus欠け、SSEでGET回数を誤計数、Combobox未確定値の誤期待。失敗時はREVISEに戻し、CSS拡張・ラベル短縮・入力省略・機能修正で通さない。既存pending連投と理由空初期化は観測/維持するが、業務上の妥当性を本便で承認したとはしない。

接触面6面: ①利用者は3フォームの外観、操作契約は維持。②設計担当が監査/カード/検収、実装担当は明示委任後の3ファイルのみ。③既存frontend品質CIを使用し新CI追加0。④合成データのみ、DB/テナント書込0。⑤マージ/配備は別の番号付きGOと既存経路、今回実行0。⑥外部API通信0、国/チャネル/SSEはローカル合成。

外観ownerはButton、配置はform-actions/Modal/Drawer、回帰の守り手は新規Leadページ試験とfrontend/vitest.unit.config.ts/既存CI。設計担当がhash/逆変換/表示操作を人手確認する。製品差分revertで戻せDB復元不要。未解決仕様・原文/hash差異・範囲外変更・検証失敗は停止して設計へ返す。表/報酬3/カレンダー色は保留、新CIは全画面移管後の最後。


#### Architect自己審査（Planner設計後・2026-09-14）

APPROVE（AP設計合格）。同一AIによる自己審査であり、独立した第二者レビューではない。原文6/type6/対象外6の各1回出現、2ページ/共有21hashを再照合して一致。3送信契約とlost追加2、Combobox確定、SSE更新、権限/非対象処理の境界を実物で特定し、逆変換・実ページ回帰・240表示組で○×判定できる。ADR-113 handoff/既存Button/既存unit configとの矛盾なし。既存失注3試験はroot直接実行で成功し、実ページ回帰が未整備である点を受入条件へ補った。

設計上の未解決仕様なし。設計/維持形式エラー0、正式card-lint exit0（長行警告3、停止条件なし）。条件付き続行指示の範囲で文書保存へ進む。実装担当への本便委任は未確定、カードは未発行。新規回帰/240表示/製品実装/今回番号GO/マージ/本番反映は未実施。設計合格はこれらの完了や承認を兼ねない。


2026-09-14 AP実装委任承認: 直前の「既存の実装担当1名へ、この6件の実装・検証を委任してよいですか？」にPO原文「進める」を受領。CARD-AP-LEADS-01を既存team_button_generatorへ発行。対象は指定製品3ファイルと品質検証、rootは表示/操作検収と文書を担当。新AI起動なし。発行直前の最新main 59f644cd545d9481ed3460ad5c1dfeefd8c2df56と2ページ/共有21hash一致。今回番号付きGO/マージ/本番反映の承認は含まない。


AP検証前提の実測補足: 初回390px/en/lightの20観測中、専用非lostの通常/pendingで2失敗。担当を停止し、rootが390/1280×前後の4ケースを測定した。390pxは変更前後とも自然TabでscrollY486/max518、ボタン下端899.875/viewport900でfocus輪郭が欠け、実wheelで下端までscrollY518にすると下端867.875となり輪郭が収まる。1280pxは前後とも自然Tab時点で収まる。根拠ap-focus-precondition-probe.json。これは変更前からある自然Tabの表示上の制約で、本番App全体での実測ではない。

分類: root検収手順の不足（設計APの「下部まで実scroll」を未実施）と既存挙動の観測。製品変更なし。受入条件の四辺欠け0は実scroll後に検査する指定を維持し、自然Tabの前後観測も保存して新規欠け0を追加検査する。既存の自然Tab欠けを解消済みとは記録しない。CSS/ラベル/入力/製品範囲の変更0。初回失敗ログを残し、手順補正後の結果と分ける。


AP実装検収: POの明示委任後6件移管・新規67回帰を実装。root逆変換2/共有21/対象外6一致、最終240表示・47操作前後組成功。担当70/451試験と品質原ログを確認。初回表示2・unit45・追加操作4失敗の前提補正を履歴保存し、自然Tabの既存欠けは残存として区別。共通137/旧281。根拠docs/handoff/design-system-recon/evidence-20260910/ap-lead-implementation.md。PR3497へ保存・更新し最新CI確認、今回番号GO/マージ/本番未実施。


### AQ. スタッフ日報フォーム2ボタン移管（2026-09-28）

mode: handoff。既存の「1か所直せば全ページが変わる」目的の延長。POは根拠確立後の続行・Astra設計/Sol調査実装・PR/配備までの進行を明示し、画面確認は省略と指示。目視合格とみなさない。代理GO有効化や番号原文の創作ではない。

#### Planner: 目的・実物根拠・範囲

基準4bad43a4dca6368ffa7370792a3c912e90bba521、公式専用worktree release/frontend-next-button-batch、preflight成功。Solが旧候補5ページのhash5/5・ボタン原文10/10を再照合、ページ直接回帰試験は検索0。親AstraがStaffReportsPageとButton実物を読み、構文監査を実行。根拠aq-staff-report-audit.json/cjs。StaffReportsPage.tsx:93/94の取消/追加だけを対象とする。起動:68と日報一覧/絞込/入力を対象外とする。

全体は同一構文定義で共通Button201・旧btn296（TSX、stories/test/spec/design-preview除外）。本便期待203/294。AP時点137/281との差は他便の変化であり、本便の改善へ加算しない。KGI: 対象2/2、逆変換でページ全byte一致、対象外1原文一致、共有14hash不変、送信契約の回帰違反0。最大の利用頻度/売上効果は未測定。

候補比較: Badges2は2取得と数値変換、Buddy2は終了操作、Shifts2は日時/非reset/削除、Notifications2はWebhook情報を扱う。StaffReportsは単一GET・5項目POST・削除なしなので、事業価値の順位ではなく検証接触面が最小という理由で先行する。全10件の一括は失敗原因の切分け範囲を広げるため採らない。表/報酬3/カレンダー色は別設計、新CIは全画面移管後。

変更: named import Buttonを追加し、2つの開始/終了タグだけをButtonへ。取消variant secondary、追加primary、いずれもsize md。旧classNameを外し、type/onClick/childrenを逐語保持。Button.tsx:38/49-87のnative属性転送を利用。新しいCSS/トークン/文言/金型登録は0。loading/disabled/aria-busy/fullWidth/style/layoutClassName/stateを追加しない。

変更禁止: API/DB/認証/権限/入力/翻訳/依存/共有部品/CI、TYPE_LABELSの既存Daily/Weekly/Monthly、エラー表示、対象外の起動ボタン、テーブル。外観の正本はButton.tsx/Button.css、配置は既存form-actions。データは既存/staff-reportsへだけ送り、新たな保存先/複製は作らない。実DB/本番への書込は検証で0。

#### 受入条件と検証

| 基準 | 検証方法 |
|---|---|
| 機械的移管だけ | named importと2タグ/propsを逆変換して基準ページ全byte一致。対象外1/共有14hash維持、製品差分はページ1件と新規試験1件の合計2ファイルだけ |
| 送信全5キー保持 | 実ページ/実Modal/実Select/実Button/実usePermissionsと合成認証/APIを使用。POST /staff-reportsでreport_type/period/review原値、goals/challenges空null、非空/空白保持。daily/weekly/monthlyを操作 |
| 取消・終了 | 取消で書込0・close。取消後再開では既存入力保持。X/Escは既存Modalの閉鎖・focus復帰を検証。新規初期化を加えない |
| 成功と失敗 | 成功close、5項目既定へreset、GET追加1。失敗は入力保持・既存エラー、再送成功。filter GETクエリ維持 |
| 入力 | period/review必須不成立は送信0、textarea Enterは改行。新しい必須/数値/形式制約を追加しない |
| pending | 取消/追加は有効・文言不変・aria-busyなし。独立2回送信は2回を維持。pending取消可、連投防止を無断追加しない |
| 権限 | staff_reports.create許可で起動、拒否で起動なし。許可契約はusePermissions実物と合成/me/permissionsで検証 |
| 品質 | 対象strict ESLint、新規ページ回帰/既存Button試験、全体coverage/check:all/build/build-storybook、PR必須CI。ネットワークは合成API以外拒否 |

PO指示により本番実認証操作/目視・ブラウザー画面検査は省略し、寸法/切れ/画面品質を検証済みとは主張しない。自動DOM/操作回帰・構文/共有hash・既存品質チェックは省略しない。画面検査省略で幾何的な保証が弱まる制約を明記し、共有CSSは不変で影響を2ボタンに限定する。

#### Why・影響・維持

既存Buttonのnative属性契約をそのまま使い、業務本文の逆変換差分0と実ページの5キーpayloadを独立検証するため、見た目の正本集約と業務維持を切り分けられる。新ライブラリ/外部導入事例は不要（既存金型への限定移管で、外部事例で成功を保証しない）。関連ADR-113/067/027/073/122、親README/recon/migrationを継承。新ADR不要。

Astraが設計・自己審査・差分検収、Solが製品2ファイルと自動試験を担当。他者変更は戻さない。守り手は追加StaffReportFormButtonMigration.test.tsxと既存Button.test.tsx/vitest.unit.config.ts、frontend品質CI。新CI追加0。リスクは既存pending連投・取消入力保持を意図せず変えることと画面検査省略。前者は回帰で固定し後者は未検証を明記。違反時はREVISEへ戻し、CSSや文言変更で通さない。製品差分のrevertで戻せ、DB復元は不要。

#### Architect自己審査

APPROVE（設計合格）。Planner作成後に基準実物・既存Button契約・共有14/対象2/対象外1・CIと照合。上記受入は自動回帰と逆変換で判定可能。同じAstraによる自己審査であり独立審査とは称さない。実装/試験は未実施、画面品質は省略・未検証。POの条件付き続行/担当委任指示に基づき、正式カード検査成功後にSolへ実装を委任する。設計合格を新PRの番号付きGO原文に転用しない。


AQ設計根拠のSol追加照合: 主要業務契約の矛盾0。ファイル数の表現を明確化。pending取消後のPOST成功はreset/GET、失敗は入力保持/エラーという実物契約も自動回帰で確認する（機能追加ではない）。Astraは設計合格を維持。


### AR — nativeフォーム・検索28ボタン一括移管（2026-09-28）

mode: handoff。対象ADR: ADR-113/067/027/073/122。recon: docs/handoff/design-system-recon/recon.md。

PO原文「次を進める、もっと幅広く一気に実装は出来る？」とAstra設計/Sol調査実装・根拠確立後の続行を受領。成功条件は14製品ファイルの指定28件を既存Buttonへ寄せ、旧294→266・共通203→231にすること（AQ2件と同じPRならmain基準で計30件）。営業成果や体感速度の改善量は測定しておらず主張しない。

#### 範囲・採用理由

固定基点99899eb824234c7158c14855301c9412f440db2d。詳細監査はar-button-audit.json、操作契約はar-contracts.md。Notifications/Badges/Shifts/Buddy/OrdersFormModal/LeadsPage/RolesPage/KnowledgeAliasesTab/MasterListEditorの10 nativeフォーム20件＋権限割当の非form Modal操作2件と、MasterListEditor/Units/ProductCategories/Suppliers/Conditions/StatusMasterの検索submit6件。計14ファイル28件。取消/保存/検索のnative buttonで、既存type/handler/childrenを保持できる同型群をまとめる。少数ずつのPRより確認・配備回数を減らせるが、実際の工数削減率は未測定。

代替は全旧294件の一括変換と2件ずつの継続。前者はLink/a、bare btn-smのvariant未確定、独自CSS、loading/外部効果、削除actionが混在するため不採用。後者は同一契約の検査を共通化できる28件の実物が揃ったため採らない。対象外の旧266件、表、報酬3件、カレンダー色、CI追加は別便。

#### 実装契約

raw btn-secondary→Button variant=secondary size=md、raw btn-primary→Button variant=primary size=md。検索のfield-h-mdもsize=mdへ吸収する。field-size.css:8とButton.cssのmin-height/box-sizingが同じトークンを参照することを確認。既存金型の外観を採用するのでpixel完全同一とは呼ばない。

各ファイルのnamed import追加と指定JSXタグ/className→variant/size置換だけ。type/form/disabled/data-testid/onClick/childrenは原文保持、元の暗黙typeは明示値を勝手に追加しない。loading/aria-busyを新設しない。API URL/method/payload、権限、business handler、state/reset、通信回数、配線/DBのSSOTは変更しない。共有15hash（AQ共有14＋field-size.css）不変、対象外button原文維持。逆変換で各ページ/部品全文が基点とbyte一致することを必須とする。新CSS・トークン・ハードコード・金型・依存は追加しない。

#### 受入と検証方法

| 基準 | 検証方法 |
|---|---|
| 機械変換28件・対象外保持 | 固定監査JSONのraw JSX/各hashと前後照合、14ファイル逆変換byte一致、AST共通231/旧266、共有15hash一致 |
| 10フォームと1操作群の動作維持 | 実ページ/共通部品をrenderし成功・取消・失敗/再試行・pendingを各契約別に検証。X/Escape/焦点は9つのModal formのみ。inline MasterListはadd/edit/cancel/required/grid、Roles割当はtype=button/onClick/disabled/PUTと閉鎖reset。APIはmock、実通信拒否 |
| 送信・権限分岐 | 契約表のcreate/edit method/URL/全payload/required/数値変換/null/空白保持/権限/disabled/reset/再GETを期待値として照合。対象外の削除/終了を起こさない |
| 検索6系統 | MasterListのlocalfilter1件はclick/Enter/trim/clear・追加通信0。GET検索5件はclick/Enterのquery/encoding/page1/clearを照合しwrite0。type=submit/data-testid維持 |
| 全体品質 | 変更ファイルstrict ESLint、対象unit/既存Button、全体coverage/check:all/build/Storybook、diff/task-stateチェック |
| 描画確認の限界 | PO指示で画面/実ログイン/本番フォーム/PO目視は省略・未検証と明記。DOM動作成功を表示合格や実DB成功に読み替えない |

#### リスクと維持

広域変更のリスクは画面ごとの副作用・検証fixtureの取り違え。固定原文の逆変換とhandler契約別試験、独立Sol差分レビューで検査する。fixture補正は実物根拠を残し初回ログを保存、試験skip/既存期待値変更で合格にしない。共有部品変更は行わず、製品差分のrevertで戻せる（DB復元不要）。守り手は追加/既存unitと既存品質CI、API/DB SSOTに別データを作らない。新CI追加は最後の方針を保持。

外部・過去事例は該当なし。自社既存部品への限定移管であり、原文と自動回帰が直接の根拠となる。ライブラリ/API新仕様の採用はない。

#### 設計審査の状態

Planner案作成済み。詳細28件監査・契約表の照合とSol read-only第二照合後にArchitect判定を確定する。現時点は実装カード未発行。Astra自身の設計審査と独立Sol照合を区別する。PR起票手順は別担当release/pr-lifecycle-gatesが同領域変更中で、担当確認待ち。本ARからガードや外部設定を変更しない。番号付きGO原文の創作、代理制度の有効化はしない。

AR設計レビュー修正: Solの実物照合で11フォーム分類を10フォーム＋1非form操作群へ訂正。検索もlocal1/GET5に分離、inlineに存在しないX/Escapeの試験期待を削除した（製品挙動変更ではなく実装前の契約訂正）。初期調査報告を正とせず実ソースを正とする。

AR Architect確定: APPROVE（限定設計合格、2026-09-28）。Astraが正式監査の14hash/28原文/対象外53/共有15を直接照合して一致。Planner作成後に実物・既存金型・受入/所有18ファイルを整合審査した同一AI自己審査である。別Solのread-only照合も修正後APPROVE。初回の分類違いとカード検索文の曖昧さを正式資料で訂正し、正式card-lint最終exit0（長行警告2）。POの広域移管/担当委任/続行指示に基づきCARD-AR-NATIVE-BUTTONS-01を発行する。実装/試験/PR/配備の完了ではない。


### AS. 静的primary/secondary 34ボタンの共通金型移管（2026-09-28）

mode: handoff。目的は既存合意「1か所直せば全ページが変わる」の継続。POは根拠確立後の続行・Astra設計/Sol調査実装・サブエージェント分担を明示。本設計はその範囲内の限定移管であり、PO本人の設計文言や番号付きGOを代筆しない。画面確認の省略指示を維持し、画面品質を検収済みとはしない。

#### Planner: 事実・選定・対象外

基準1675bfa0275a1ac76210ae489abbcb818287da02、公式worktree release/frontend-action-button-batch。preflight成功、作成時未保存0。本店の他者未保存18件は変更しない。調査固定49970e337から基準までfrontend差分0。AS AST直接再測定: 共通231/旧266、対象34/25ファイル、対象外232、共有15hash。原文と逆変換仕様は[as-button-audit.json](../../handoff/design-system-recon/evidence-20260910/as-button-audit.json)。callback/親/Modal追跡はas-static-contracts.md/json、既存実操作テスト照合はas-test-plan.md。外部事例は不要（新技術導入ではなく既存社内部品への限定移管）。利用頻度・事業価値順位・売上効果は未測定であり、最大効果とは断定しない。

Sol暫定候補85を審査し、bare btn-sm42は色の対応未確定、動的4は個別仕様が必要と判明。静的39からghost3/danger1/btn-smとfield-h-md併用1を除き、色・寸法の対応が定義できる34件を採用する。85調査と非reload34案は履歴資料で、最終対象はas-button-audit.jsonのみ。競合中InvoicesPageは対象外。旧全266を一括変更すると未確定の色/動的条件/書込系が混ざるため採らない。34件はクリック起因GET7・状態/親callback/内部遷移27、直接write/外部送信0。GETは在庫ページ送り2、見積読込1、発注Modal catalog取得1、Dex検索1、Knowledge検索2。

#### 変更仕様と所有

各監査原文の開始/終了buttonだけをButtonへ、classNameだけをvariant primary/secondaryとsize mdへ置換。btn-smを含むものはsize sm、単独field-h-mdはmdへ吸収。Button未importのファイルだけ既存部品へのnamed import1行追加。type（省略を含む）/disabled/onClick/children/その他属性・業務本文は逐語維持。loading/追加disabled/aria-busy/style/layoutClassNameを導入しない。

製品所有と全34原文はas-button-audit.json。Sol1: 16製品/21件＋CommerceNavigationButtonMigration.test.tsx。Sol2: 9製品/13件＋IntegrationLaunchButtonMigration.test.tsx/PurchaseAdminEditorButtonMigration.test.tsx。rootは正式文書/監査/台帳/検収。既存試験はread-only、対象外担当ファイルを相互編集しない。製品/新規試験計28ファイル以外の製品変更は禁止。DB/API/配線/権限/翻訳/ルート/依存/共有部品/トークン/CSS/CI変更0。データ正本は既存API/DBのまま、新保存先/複製0。

既存金型採用のため外観完全同一は約束しない。smは旧padding4/10・radius3・最低高なしに対し既存Buttonがpadding4/12・radius6・最低高28、モバイル最低高44。mdのfield-h-mdは既存最低高に吸収。新金型/ハードコード追加は不要。配置wrapperと文言は維持する。根拠as-button-contract-research.mdの実物行番号。

#### 受入条件・検証

| 基準 | 検証方法 |
|---|---|
| 対象と本文保持 | 対象34/34、25ファイルをimport/タグ/属性だけ逆変換し基準全byte一致。対象外232rawの出現数・原文一致、共有15hash不変。共通265/旧232。他便差分が入った場合は別計数し根拠を更新 |
| 既存10件 | 既存6suite（as-test-plan.md）を再実行。表示/クラスだけを被覆と数えず操作と状態/API/遷移結果を確認 |
| 未被覆24件 | 3新規suite、実ページ/Router/Modal/Button/usePermissions使用。認証/API境界のみ合成。対応するcallbackの状態変化、正確な遷移先、GETクエリ/回数、disabled、取消時書込0。具体的24件契約はas-test-plan.md |
| GET/失敗/pending | 在庫page境界とGET、Invoice見積読込のID/状態/失敗再試行/disabled、DexとKnowledge検索条件、発注catalog取得。deferredは全settleし既存のロックだけを維持。外部実通信0 |
| 品質 | 全変更TSX strict ESLint、新規3＋関連既存6＋Button、全体coverage/check:all/build/Storybook、doc/task-state/card-lint/diff、最新PR必須CI成功。初回失敗も保存し、合格のためskip/ガード解除/仕様変更は禁止 |
| 画面確認の境界 | PO指示で本番認証操作/目視/ブラウザー画面検査は省略・未検証。DOM合格を画面の欠け/寸法/本番送信の合格へ読み替えない |

#### Why・影響と維持

選択根拠は対象34の静的variant/size対応、実callback34とGET7の追跡、既存10被覆と不足24の特定、対象原文34と全byte逆変換で変更境界を証明できること。将来ADRのWhyにはこの実測と候補比較を使用する。ADR-113 handoff、ADR-067/027/073/122と既存金型を継承、新ADR/ライブラリ仕様調査不要。

接触面: 利用者は34ボタン外観、実装者は分離所有、CIは既存経路、API/DBは追加変更0、運用は番号付きGO/公式merge/deploy経路、外部送信は試験で0。リスクは既存sm寸法差、非同期fixtureの誤判定、同時作業の衝突。画面保証の制約を記録し、合成APIの開始回数/全settle/権限待機、逆変換と最新main差分で監査する。未知の仕様・範囲外・競合・検証失敗は該当操作停止、必要調査を補い設計へ戻す。画面や製品仕様の独断補正禁止。

維持担当は共通Buttonが外観、各既存ページが業務配線、既存CI＋3新規/6既存suiteが操作回帰、rootが原文/hash/状態台帳を管理。戻す場合は本便製品差分revert、DB復元不要。表/報酬3/カレンダー色、未確定bare/dynamic、残旧232は次便へ、新CIは全画面移管後。

#### Architect自己審査（Planner作成後）

APPROVE（限定設計合格）。Astra自身による審査であり独立した第二者設計レビューではない。別Sol2名のread-only調査で対象原文/処理契約/既存被覆を照合し、AstraがAST34/25・全legacy266・対象外232・共有15hashと固定frontend差分0を直接確認した。85暫定案の不足を34静的対応へ修正。受入方法・所有分離・既存ADR/金型/CI整合を確認し、未解決の対象仕様なし。正式カードlint成功後に発行する。製品実装・試験・番号付きGO・マージ・配備完了とは区別する。


AS設計訂正（実装中の既存回帰照合）: rootが関連7suite/130試験を直接実行し129成功/1失敗。StaffReportFormButtonMigration.test.tsx:269-270にAQ便の対象外起動ボタンを旧classのまま維持する期待が残っていた。今回その起動はAS対象なので古いスコープ期待と矛盾する。契約を緩和せず、この既存試験1件の題名と旧class断定2行のみ共通金型のprimary断定へ変更を許可する。filter GET/回数/権限などその他期待は逐語維持。所有はSol1、これ以外の既存試験はread-only。製品25＋新規3＋限定既存1の計29ファイルに修正する。新規重複試験は追加しない。Astra自己再審査APPROVE、初回失敗原ログ03-existing-regressions.logを保存。これは動作の不良を隠す期待値変更ではなく、旧便の対象外判定を今回明示対象に合わせる設計訂正。


2026-09-28 AS実装検収: 34件/25製品移管、共通265/旧232。逆変換25・対象外232・共有15一致。新規24/既存130/全体606試験成功、check:all/build/Storybook/strict成功。Sol相互レビュー指摘修正後APPROVE。日報旧スコープassert限定訂正と初回失敗を保存。根拠as-implementation.md/as-validation-logs.tar.gz。画面省略・未検証。PR/最新CI/番号付きGO/マージ/本番反映は次段階。

### AT. 既存フォーム11ボタンの共通金型移管（2026-09-28）

mode: handoff。ADR-113/067/027/073/122を継承。recon: docs/handoff/design-system-recon/recon.md。POの根拠確立後の続行・Astra設計/Sol調査実装・PR/配備までの指示に基づく。番号付き本人GOの代筆、代理GO有効化はしない。本番画面・ログイン操作・PO目視は既存の省略指示を維持し未検証として扱う。

#### Planner: 目的・事実・選定

目的は既存合意「1か所直せば全ページが変わる」の継続。利用者の保存・行追加操作を維持し、既存Buttonの外観へ統一する。固定基準a1cd9ea379cc7d85b797cca6b1cc092192296bc3のAST実測は共通265、旧232（native224/link8）。明示色158、bare btn-sm60、動的6。11件/9製品を対象に共通276/旧221へ移管する。使用頻度・売上効果・工数短縮は未測定で最大効果とは断定しない。

根拠はat-button-inventory.md/json、at-button-audit.json、at-form-contract-research.md、at-commerce-test-plan.md、at-admin-test-plan.md（docs/handoff/design-system-recon/evidence-20260910/）。対象全11原文、9file hash、対象外221原文、共有18hashを固定。候補数36/13などは調査途中の案で最終scopeはauditのみ。bare btn-smの色を推測する案は却下、Invoice submitは非JPY時の外部FX参照、Roles saveは認可変更として除外。InvoicesPage/SuppliersPageは他便所有のため除外。QuoteCreateはPR #3084の実変更/正式設計対象外、同ブランチworktreeなしを確認し競合なし。古いIN_PROGRESSを現在の作業事実と扱わない。

対象: Profile submit1、Company Basic/Channels submit2、Invoice add1、Quote add/submit2、Product submit1、PO submit1、Dex edit submit1、TCG type/series submit2。全11が明示primary/secondary、md対応、inline style/追加独自classなし。全232件一括は未確定variant・リンク・外部副作用・権限操作が混在するため採らない。小分けより同型契約を一つの検証便にまとめられる11件を選ぶ。

#### 変更仕様・所有・データの正本

auditに示す原文のbutton開始/終了タグをButton、classNameをvariant/sizeへ置換。named importがない場合だけ独立1行追加。type/form/disabled/onClick/children/全その他属性、handler本文を逐語保持。loading/aria-busy/追加disabled/レイアウト/CSS/トークン/i18n/依存/CI/route変更0。既存Buttonのtype既定値は未設定であり、勝手にtypeを補わない。field-h-mdはmdへ吸収。既存金型採用なのでpixel完全同一とは呼ばない。

Sol1所有: InvoiceCreatePage、QuoteCreatePage、ProductEditPageの3製品4件とCommerceSubmitButtonMigration.test.tsx。
Sol2所有: ProfileSection、CompanyBasicTab、CompanyChannelsTab、PurchaseOrdersFormModal、DexTab、TcgSeriesTabの6製品7件とAccountCompanySaveButtonMigration.test.tsx/AdminMasterSaveButtonMigration.test.tsx。
Astra所有: 正式設計/監査/台帳/審査/検収。既存試験はread-only、他者変更を戻さない。製品9+新規試験3以外の製品変更は禁止。API/DB/配線の変更・新保存先・データ複製追加0。

サーバー追跡でProfileは認証本人の7項目、Companyはcustomers.updateとtenant会社/販路、POはpurchase_orders.createと既存public supplier参照・必要時tenant supplier複製を伴う既存処理を確認。後者は既存動作で、本便で複製を追加/変更しない。Dex/TCGはrequire_super_admin下のpublic共通マスタ更新で全tenantに関係する。Quote/Productは既存tenant商品/見積のDB・監査・cache処理。これらの実保存を本番試験で発火させない。変更境界はフロント原文逆変換とbackend差分0、動作は合成APIで全payload/URLを確認する。

#### 受入条件と検証

| 基準 | 検証方法 |
|---|---|
| 対象11と範囲保持 | 9fileをimport/タグ/variant/size逆変換し固定基準と全byte一致。対象外221原文・共有18hash不変、共通276/旧221。並行main追加は別計数して記録 |
| APIと保存状態 | 3新規suiteの実ページ/handlerで全キー完全一致、method/URL、成功後遷移またはGET増分、失敗時入力保持/再試行/成功処理0を確認。試験APIはmockで実通信0 |
| Profile/Company | 本物UiPrefsProvider/patchMyProfile/useCompanyDetail使用。Profile7項目と成功refresh GET+1、Company基本14項目と販路区切り正規化、成功company/contacts各GET+1。権限待機・dirty/native required・pendingクリック重複0 |
| Commerce | Invoice/Quote行追加で行数増分+1かつwrite0。Quote contact/item guard、全payload/null/数値変換、/quotesへ遷移。Product POST/PATCH全34キー、外置form参照、required/loading/pending/失敗保持とnavigate(-1) |
| PO/Dex/TCG | PO全payload/2items/required/pending/成功onCreated→onClose。Dex pokemon/trainer両schemaの全payloadと正確な再GET。TCG type/series作成更新の全payload・trim/null/required/再GET/reset。Dex/TCGに現存しないpendingロックを要求せず繰返し送信可を保持 |
| 品質 | strict ESLint、関連既存unit、全体coverage/check:all/build/Storybook、diff/task-state/card checks、Sol相互read-onlyレビュー、最新PR CI。失敗ログも保存、skip/ガード迂回禁止 |
| 検証限界 | DOM成功は本番DB保存や画面品質の検収ではない。認証付き本番フォーム/ブラウザー/目視は省略・未検証。サーバー権限をfrontend mockだけで合格としない |

#### Why・リスク・維持の仕組み

11の静的対応と実callback/API追跡、固定原文の全byte逆変換、従来試験の保存処理未被覆を補う契約試験が採用根拠。ADRのWhyにはこの実測を使用し、架空の外部効果数値を使わない。外部・過去事例は不要（既存社内部品への限定移管で新ライブラリ仕様採用なし）。

リスクは保存先/値の取り違え、実UiPrefsをmockしてrefreshを見逃すこと、合成fixture誤り、他便競合。実handler・全キー・GET初期回数分離・deferred全settle・最新main差分で検査する。fixture補正は実物根拠と初回失敗を残す。既存の多重送信可能なDex/TCGに機能追加せず維持する。未知の業務判断はPOへ戻し、独断仕様変更は禁止。

守り手は既存Buttonとトークン、既存品質CI、追加3suite。rootはaudit/根拠/進捗、Solは限定実装と相互レビュー。回帰時は本便製品差分revertで戻しDB復元不要。新CI、残旧221、表/報酬3/カレンダー色は別便。

#### Architect自己審査（Planner作成後）

APPROVE（限定設計合格）。Astra自身の自己審査であり独立した第二者レビューではない。直接ASTで共通265/旧232/対象11/構文エラー0、商品payload34キーを再確認。対象9と全原文/18共有hash、実サーバー副作用、所有分離、受入/既存CI/ADR整合を確認。Solのrawとcallback追跡の誤記（Buttonのtype既定値、商品33キー報告）を実物に基づき訂正。API/DB変更なしで検証可能、対象仕様の未解決なし。正式card-lint成功後に委任する。設計合格は実装/検証/番号付きGO/マージ/本番反映完了を意味しない。


2026-09-28 AT実装検収: 11件/9製品を共通Buttonへ移管。対象9逆変換/対象外221/共有18一致、API/DB/配線変更0。最新main638cc6f9由来Button1件を別計数し共通277/旧221。47files634試験（maxWorkers=1）、check:all/build/Storybook成功、Sol相互レビューAPPROVE。統合初回タイムアウト3件・初回型エラーなど原ログ保持。根拠docs/handoff/design-system-recon/evidence-20260910/at-implementation.md。画面省略・未検証。PR/本人番号GO/マージ/本番反映は次段階。


2026-09-29 AT本番反映完了: 本人GO #3839、merge a5547fb7、Deploy36488806931 success。11件を共通金型へ移管、統合版共通280/旧221。root本番HEAD/公開asset hash/HTTP200/接続3項目一致を直接確認。根拠docs/handoff/design-system-recon/evidence-20260910/at-implementation.md、at-production-verification.json。画面/本番フォーム/PO目視は省略・未検証。

### AU. 残る旧ボタン221件の全数移管（2026-09-29）

mode: handoff。親: docs/specs/design-system/README.md。recon: docs/handoff/design-system-recon/recon.md。ADR-113/067/073/122/144を継承。

#### Planner: 目的・根拠・範囲

PO原文「個別に作られたボタンを全て共通部品に置き換える」、続いて旧方式221個を対象として明示。最新のAstra設計/Sol調査実装・PRマージ/デプロイまでの依頼を受領。これは実施範囲の承認であり、PO本人の番号付きGOやOpus委任を創作しない。画面/本番フォーム/PO目視は既存省略指示を維持する。

公式作業台release/frontend-all-buttons、基準303c3cfe756b1d82c042cba342c3a3150fc5ab8c。preflight成功、本店の他者未保存変更は不変。AST実測221件/71ファイル＝native213、Router Link1、anchor7、動的class6、構文エラー0。別のnative180は今回の221母数に含まれず、タブ等を一律Buttonへ変えない。初回226はbtnをsuffixとして含む5件の誤検出、境界修正で221を確定。全原文・属性・行はau-inventory.json、部品/CSS契約はau-button-contracts.md。使用頻度・売上改善は未測定。

根拠: Button.tsx:38/49/75（native属性/type/ref透過）、Button.test.tsx:23/52（form/submitter/propagation）、components.css:54/68/81/95/107/127（既存各色）、pages-layout.css:262/546（login幅/btn-block）、本設計§Z（ButtonLinkの既存承認設計）。Context7は提供ツール0件、PO許可代替のReact Router公式 https://reactrouter.com/7.18.4/api/components/Link を2026-09-29直接確認。導入版7.18.0の実コード/型も実装時照合し、version差の新機能を持ち込まない。外部事例は新技術採用ではなく既存金型への移管のため不要。

#### 変更契約・設計判断（PO発言の代筆ではない）

- native213はButton、Link/a8は新登録ButtonLink。既存Button.cssのみを外観正本とする。native/Router/anchorの意味を変えない。全type（省略含む）/form/disabled/name/value/ARIA/data/ref/handler/子内容/親DOMを逐語保持。API・payload・認可・DB・翻訳・依存・CI変更0、新保存先0。loadingや新たな送信抑止を追加しない。
- 明示primary/secondary/ghost/danger/outlineは同名variant、btn-smはsize sm、他はmd。bare btn-smは既存の補助操作金型secondary smを採用する設計判断。旧中性色のpixel再現ではなく共通部品へ統一する目的を優先。primaryへ推測変換しない。定義のないbtn-danger-link2件は既存削除操作にdanger smを採用、新しいlink色金型は作らない。
- 動的6件は元の条件式を保持してvariant primary/secondaryへ写像し、tab/aria-pressedを新設しない。共通サイズは元のbtn-smの有無、field-h-md併用はsize sm + layoutClassName field-h-mdとし、既存の最小高さを維持する。
- btn-block/width100%はfullWidth。login2件はprimary lg fullWidth、Channelsの明示font-md+space3/6はlg。ProductMastersTabのspace1/3はsm。text-xsのCSS定義は実物確認し、存在しないなら独立の意味を付加せず除去し元variantの既定サイズへ。
- 登録3ページの言語切替はghost md（font-size-sm定義なしのinline上書きは除去）、登録submitはprimary md fullWidth。これらは新しい動作や色の選択を追加しない。
- inline外側余白は共通Button.css内の登録配置classへ移す: comp-btn-layout--mt-2=margin-top var(--space-2)、--ml-2=margin-left var(--space-2)、--ml-3=margin-left var(--space-3)、--ml-auto=margin-left auto。色/枠/字体/paddingは配置classで上書き禁止。Inboxのvar(--spacing-1)は定義がないため効果を創作せず当該無効margin宣言だけ除去する。gs-save-btnはalign-selfのみ、gs-advisor__run-btnはmin-height/nowrapのみなので同じDOMのlayoutClassNameで維持可。carrier-env-card__delete-btnはdanger md + --ml-autoへ（元の削除色と配置）、独自外観classは渡さない。
- ButtonLinkをcomponents/ButtonLink.tsxへ登録。to必須のRouter branch/href必須のanchor branchの排他的型、forwardRef<HTMLAnchorElement>、元のLink/aそのまま。variantはtab以外、size/fullWidth/layoutClassNameを共有。disabled/loading/className/styleを受け付けない。Buttonのクラス組立をbuttonAppearance.tsへ抽出しButtonとButtonLinkで1定義のみ利用、既存Button出力/属性順/disabled式は完全維持。link専用CSSはButton.cssの下線除去のみ、色や寸法の重複定義0。
- 全利用移管後にcomponents.cssの旧btn-primary/secondary/ghost/sm/danger/outline定義、旧header修飾、旧mobile定義とpages-layout.cssのlogin旧ボタン/btn-block定義を除去する。icon-btn等の対象外は保持。旧classに依存する試験の外観assertのみ新classへ更新し、操作期待を弱めない。

登録: componentId=button-link、module=frontend/src/components/ButtonLink.tsx、exportName=ButtonLink、native=a/Router Link、story=ButtonLink.stories.tsx、test=ButtonLink.test.tsx、外観owner=Button.css + buttonAppearance.ts、承認設計=本節。配置class4件も同ownerへ登録。新規の機械台帳体系は作らずcomponent-standard.mdと既存移行台帳へ追記する。

#### 受入・検証と限界

| 条件 | 検証 |
|---|---|
| 全数 | 基準221原文全てを変換、残旧0。Button213追加・ButtonLink8追加、native対象外180と業務本文不変。固定全71fileを変換記録から逆変換し全byte一致（import変更含む）。CSS/共有部品は別監査 |
| 配線/データ | handler・条件・非外観属性・子内容のAST/原文一致、backend/API/DB差分0。共有Buttonのイベント/form/ref/disabled試験、全体既存操作回帰。実サービスへ送信せずAPI/Auth境界を合成 |
| リンク | href/to/target/rel/download、mailto、Router通常/修飾クリック、preventDefault/stopPropagation、ref、型禁止を試験。Button+navigate代用0 |
| 実操作 | 実LoginでsignIn/reset引数・pending・成功/失敗、動的variantの条件切替、削除確認の取消/実行で呼出回数と対象ID、invoice外部操作の境界を合成して検証。不足は報告し補完 |
| 品質 | Button既存試験、ButtonLink新規試験、移管の実操作試験、全体coverage maxWorkers1、check:all/build/Storybook、strict変更箇所、doc/task-state/card/diff、Sol相互レビュー、最新CI |
| 本番 | 正式PR/merge経路、バックアップ確認、通常Deploy、配備HEAD/公開asset hash/HTTP200/DBRedisCelery接続を確認。画面・本番実書込・人の目視は省略・未検証 |

代替: 小口移管は残件を残すため今回不採用。一律タグ置換はリンクや外側配置を壊すため不採用。外観の完全互換は金型が二重化するため採用せず、既存共通外観を採用。サイズ/背景/枠/角丸は変化する（bare smは背景と枠も変わる）。利用者の意味・操作維持と外観同一を混同しない。表の狭幅表示や報酬欄は過去に幅課題があり、画面未検証という限界を隠さない。

担当: root Astraは設計/審査/公式文書/検収/保存。Sol sharedは共有部品/CSS/専用試験/Storybook、Sol pagesは71利用ファイル/操作試験。所有はカードで列挙。他者未保存や先行PRとの衝突は差分確認後に調整し、無断上書き禁止。新仕様不明・検証失敗は該当操作停止。失敗ログ保持、skip/ガード解除なし。

#### Architect自己審査

REVISE（実装前）。全221原文と既存部品/CSSを照合済み。上記mappingは統一の具体策であって旧外観と同一とはしない。残る調査: OPEN PR/実作業との衝突、全221変換予定と不明0の確認。これを補った後にAPPROVE/カード発行する。同一Astraによる自己審査であり独立第二者レビューとは称しない。

#### 維持の仕組み

守り手: frontend/src/components/Button.test.tsx、ButtonLink.test.tsx（本便作成）、既存frontend品質CI、保存するau監査。外観はButton.css、業務処理は元ページ/API。再発防止は既存移行計画どおり最後のCI補強へ、今回はCI設定を変更しない。切戻しは本PRの製品差分revertでDB復元不要。


AU共有部品先行審査: APPROVE（共有部分のみ、Astra自己審査）。既存Button契約試験のform/ref/event/disabled/ARIA、§ZのButtonLink、導入Router7.18.0実在、外側余白4個のtoken定義を照合。共有部品と専用試験は利用ページの並行PRから独立するため先行可。全数移管の審査は利用側の競合確認までREVISEのまま。CARD-AU-SHARED-01正式card-lint exit0。


AU全数設計最終審査: APPROVE（Astra自身の自己審査）。全221変換計画resolved221/blocked0、非外観属性と子内容を保持、71fileの逆変換計画を照合。Carrier削除variantの計画ghost誤記をdangerへ訂正して再生成した。OPEN PR6件を実diff照合: #2685 FX/null guard、#2668 Select、#2667 callback prop、#2401/#2362 header/Tabsは対象ボタン変更0。#2656は4openingの整形とCard wrapperがあるがhandler/disabled/class/children不変。将来text競合はあり得るため当該PRを無断統合/変更/終了しない。対象ファイルは本店/公式作業台/実在する4関連作業台で未保存0、2PRには該当作業台なし。古い日時のみを非活動の根拠にしない。今回独立作業台の最新main本文だけを外観変換し、他作業を上書きしない。証跡au-overlap-evidence.json。CARD-AU-PAGES-01は初回停止経路不足L15を補い再lint成功（長行警告のみ）。


AU間接依存の追加発見と設計追補（実装中・削除前停止）: HeaderButton.tsx:17-19はclassName={VARIANT_CLASS[variant]}経由で旧btn3variantを参照し、221のliteral監査では捕捉しない。SolがCSS撤去前に発見、当該削除を停止した。これを「全旧CSS利用0」と誤認しない。HeaderButtonは公開API/固定type=buttonを維持しtext3variantだけButton(size md)へ委譲、icon branchは従来native icon-btnのまま残す。ここで追加される共有Button利用1件は213利用側移管と別計数。対象外native180のうちHeaderButton1定義のみ、この共有実装の意図した変更として別監査する。HeaderButton試験を新設して4variantのtype/event/disabled/aria/dataとicon外観classを確認。原文監査はこの共有定義を対象外nativeの不変検査から明示的に区別し、他179定義は不変とする。

旧CSS削除の前提として3カタログstory（AccountSettings2/ContentToolbar2/PageLayout2）の旧raw6件もButtonへ移す。既存文言/他のstory機能は維持。原則の221実運用対象の完了数には算入しない。共通外観/依存の整理に必要な限定追加として同じユーザー依頼内で実施。API/DB/配線変更0。Astraの追補自己審査APPROVE、HeaderButton全文とCSS参照と3storyを直接確認、CARD-AU-SHARED-02正式lint成功。


AU品質ゲート補正: 変更対象GoalSettingPage.tsx:225の既存「おすすめ」直書き1件でstrict ESLintが失敗。放置/ルール緩和をせず、同ファイルAdvisorMetricRowで既存useTranslationを利用、goals.advisorRecommendedをja/enへ各1key追加する（ja=おすすめ {{value}}、en=Recommended {{value}}）。既存数値整形/null分岐/処理は不変、日本文言を保持し英語を翻訳する。これは全byte逆変換の例外2コード差分として機械的に許可しlocale差分を各1keyで監査する。Astra設計追補自己審査APPROVE。CARD-AU-PAGES-02正式lint成功。DB/API/配線変更0、i18n以外の警告を独断で直さない。


### AV. 入力本体の再棚卸しと SelectControl 本体拡張（2026-10-02）

mode: handoff。親: docs/specs/design-system/README.md。recon: docs/handoff/design-system-recon/recon.md。ADR-113/067/073/122/144を継承。§Y順序3「Toggle・入力本体」の着手便。§Zの入力契約（:798-826, :895-910, :921, :936）の実装第1段。

#### Planner: 目的・根拠・範囲

PO原文（2026-10-01）「フロントエンドのSSOTをcodex二依頼していたのでキャッチアップして続きを再開してくれ」「フロントエンドのパーツもデザイントークンとデザインシステムを遵守して、金型登録のないハードコードを禁止する」「配線とDBのSSOTは遵守してデータを分散させることは禁止」。PO回答（2026-10-02、本セッション）: Checkbox/Toggle/Radio の新規金型登録を「許可する」（§Z :807/:826/:921/:936 の仕様どおり）。番号付きGO・Opus委任の有効化は創作しない（docs/handoff/go-record-transcription/opus-delegation.md 不在＝委任は有効化待ち）。

引継ぎ時点の事実: 最終完了便はAU（PR #3855 merge 85af04d5、Deploy 36522989354 success、旧ボタン221→0）。§AU後の設計節・進行中便は無し。tasks/todo.md:19 の残件は「表/報酬3/カレンダー色保留、新CI最後」。§AA以降に入力の実装節は無く、§Y順序3のToggle/入力本体は未着手（Toggle は 2026-10-15 に §AY-3b で実装）。

公式作業台release/frontend-input-av1-design、基準55d99a97e441b4c0604f2b8f42418d2a7bc8ffab。preflight成功。作業台確保のため2026-10-02にPO本人がreaper --execute（マージ済み2件）と release/frontend-next-form-design の worktree remove を実行（後者の未push記録26be82bafは `git cherry` で main 同等、PR #3514で反映済みと照合）。

再棚卸し（AV-0）: 初回は origin/main 946e6dbcdffa7e314b119cb9cd67b400182a679a の snapshot、基準55d99a97eで再実行し全599行・select80詳細・集計が一致（両SHA間の frontend/src 差分0）。TypeScript 5.9.3 AST、対象TSX 275（stories/test 103除外）、構文エラー0。native入力599＝input461/select81/textarea57（金型内部各1を含む）。ページ側: select80、textarea56、input460（omitted150/text97/checkbox72/number65/email23/date11/tel8/radio7/file6/password6/time4/dynamic3/url2/search2/color2/range1/datetime-local1）。ui-allow付き21/無し578。9/10監査（3bdf33d55、577）との照合: 1対1対応556、旧のみ21、新のみ43（場所一覧は av0-input-audit.md。差の原因は推定しない）。全行・属性は av0-input-audit.json。

select80の詳細（av1-select-detail.json、属性有無は av0-input-audit.json の has/hasStyle/attrNames）: ref0、style5（InventoryPage.tsx:477、ParseReviewPage.tsx:575/596/617/638。AV-2で配置/外観へ仕分け）、multiple/size0、spread0、option disabled0。children＝配列map41（map単独19、map＋固定option22）、固定optionのみ32、option＋式7（ProductEditPage.tsx:231/255/278/285/346/353/360 の renderAttrOptions）。onChangeは e.target.value 読取76、カリー化4（TenantPolicyPage 167/266/283、TenantProfilePage 234）、selectedOptions0、Number変換5。option表示がt()経由56、生文字を含む23（記号片を含む）。ラベル紐付け12。

既存金型の実物（frontend/src/components/Select.tsx）: SelectControl(:34) は options 配列モードのみ（:59-63）、children モード無し、forwardRef無し、矢印は FormField.css:74-83 の背景SVG固定。TextField.tsx:29/Textarea.tsx:28 はラベル付きdiv包みのみで、裸Control・forwardRef無し。金型の単体テストは0件（stories のみ）。既存 SelectControl/Select 利用33ファイル、TextField 48、Textarea 5（origin/main の import 文を git grep で数えた実測）。ui-allow 8件（StatusMasterPage.tsx:259/273、ConditionsMasterPanel.tsx:321/337/392/408、StatusMasterPanel.tsx:310/324）の理由は「option map を持つ SelectControl variant が無い」であり、childrenモードで解消対象になる。

競合確認: 同領域のOPEN PRは #2668（release/morimoto/select-control-bare-select、draft、最終更新2026-06-28）のみ。Select.tsx/FormField.css/Select.stories.tsx は origin/main と差分0、`git cherry` で patch 同等＝既反映。本便と金型ファイルの競合なし。#2668 を無断で変更・closeしない。

#### 便の分割（1便1目的、原因切り分け優先）

| 便 | 内容 | 画面の見た目 |
|---|---|---|
| AV-1 本体 | SelectControl に children モード・forwardRef・indicator を追加、Select.test.tsx 新設、stories 追加。利用ページ変更0 | 変化なし |
| AV-2 利用 | ページの生select80 → SelectControl。ページCSSの装飾宣言は FormField.css へ集約（§Z :811/:824、CSSI表）、配置宣言のみ layoutClassName として残す | 変化あり（前後表を事前提示しPO確認） |
| AV-3以降 | TextFieldControl/TextareaControl 本体 → 利用、Checkbox/Toggle/Radio 新規金型 → 利用、その他type | 便ごとに提示 |

本節で実装可とするのは AV-1 本体のみ。AV-2以降は各便の設計追補・前後表・カード後に判断する。

#### 変更契約（AV-1、PO発言の代筆ではない）

対象ファイル（これ以外は変更しない）:
- frontend/src/components/Select.tsx
- frontend/src/components/FormField.css
- frontend/src/components/Select.stories.tsx
- frontend/src/components/Select.test.tsx（新規）

1. 型: SelectControlProps を排他 union にする。
   - optionsモード: `options: SelectOption[]`、`placeholder?: string`、`children?: never`（既存と同じ）。
   - childrenモード: `children: ReactNode`、`options?: never`、`placeholder?: never`。
   - 共通: size/fullWidth/appearance/indicator と `Omit<SelectHTMLAttributes, own keys>`。
2. 出力: optionsモードは現行 :52-64 と DOM・属性順・placeholder option 生成を完全維持。childrenモードは `<select>` 1個に children をそのまま入れ、option・空値・key・順番・条件式を再生成しない。placeholder option を新設しない。
3. ref: `forwardRef<HTMLSelectElement, SelectControlProps>` で native select を返す。オブジェクトref・関数refとも同要素へ。ImperativeHandle を使わない。displayName="SelectControl"。
4. indicator?: "default" | "none"（既定 "default"）。none は両 appearance で矢印背景を消す独立軸（§Z :906、CSSI-0231）。class は `comp-select--no-indicator`。
5. CSS（FormField.css、var()のみ・新規トークン0）:
   - `.comp-select--no-indicator { background-image: none; padding-right: var(--space-3); }`（md の左余白 :52 と同値）
   - sm 時 `padding-right: var(--space-2)`（:137 と同値）、lg 時 `var(--space-4)`（:162 と同値）。既存 :142-146/:167-171 の select 再指定より後に置き、詳細度は既存規則（ファイル冒頭 :5-13）に従う。
   - 既存宣言・既存の %23888 矢印は本便で変更しない（後述の残件）。
6. Select（ラベル付き）: 公開APIは変更しない（optionsモードのみ）。内部の SelectControl 呼出しは型変更後も同出力であることをテストで固定。
7. 変更しないもの: 利用ページ全件、TextField/Textarea、i18n、API/DB/backend、CI設定、依存、トークン定義。

#### 受入・検証

| 基準 | 検証方法 |
|---|---|
| optionsモードの出力が不変 | Select.test.tsx: 既存 props 組合せ（placeholder有無・required・size sm/md/lg・appearance field/bare・fullWidth・disabled option）の DOM を変更前実装で取得した期待値と一致 |
| childrenモードが children を再生成しない | 固定option／map／option＋式／空値option の4型で、出力 option の value・text・順番・disabled が入力と一致 |
| 型の排他 | `// @ts-expect-error` で options+children 同時指定、children+placeholder を拒否。frontend の型検査成功（実在する script 名はカード作成時に frontend/package.json で照合） |
| ref が native select に届く | オブジェクトref・関数ref の双方で HTMLSelectElement、value 読取・focus() 可 |
| イベント・値の透過 | value/defaultValue/onChange/onBlur/name/id/disabled/required/aria-* が同要素に付き、onChange で e.target.value を受ける |
| indicator=none | class 付与と、appearance field/bare 双方で付くこと。CSS は var() のみ（check:all の CSS 検査成功） |
| 既存利用33ファイルの無影響 | 利用ページ差分0（git diff --stat）、型検査・全体テスト・build 成功 |
| 品質 | `npm run check:all`、build、build-storybook、全体 vitest、ESLint、ui-governance 差分検査、design-token ratchet |

#### 代替と不採用理由

- 本体とページ移行を同一PRにする案: 不具合時に原因（部品か画面か）を分離できないため不採用（PO原文「原因が分かるように分離」§Y :760）。
- Select（ラベル付き）にも children を同時追加する案: 現時点の利用予定が未確定のため本便では行わない。AV-2 の前後表で必要が確定した場合に追補する。
- 矢印SVGの %23888 をトークン化する案: 見た目変化を伴い得るため本便に混載しない（残件）。

#### Architect自己審査

APPROVE（AV-1本体のみ）。§Zの契約（:802-806, :906）と実物 Select.tsx/FormField.css を照合し、追加は3点（childrenモード・forwardRef・indicator）に限定。値の保存先・API・配線を変えず、新規トークン0、既存出力をテストで固定する。競合PR #2668 は既反映で衝突なし。同一AI（Opus）による自己審査であり独立第二者レビューではない。AV-2 は見た目の変化を伴うため本審査の対象外（REVISE: 前後表とPO確認待ち）。

#### 維持の仕組み

守り手: frontend/src/components/Select.test.tsx（本便新設）、既存 frontend-check（check:all/coverage/storybook）、ui-governance-gate（差分検査）、design-token-guard。対象: SelectControl の公開契約と出力。守っていないもの: ページ側の生select 80件（AV-2で移管、最後のCIで未移行0を強制）。切戻し: 本PRの merge commit を revert（DB・データ影響なし）。

#### 残件（本便では扱わない・事実のみ）

- FormField.css:80 と components.css の page-header-select 矢印に `%23888`（URLエンコードの固定色）。ADR-067 の検査（check-css-hardcoded-colors）は %23 を検出しない旨が FormField.css:73 に記載。色トークン化は別便で設計。
- 作業台上限: 他作業で worktree が上限100付近に常駐（本便確保時 100→101）。次便の作業台確保時に再び不足し得る。
- 証跡: evidence-20260910/ の av0-input-audit.{cjs,json,md}、av0-compare.cjs、av1-select-detail.{cjs,json,md}、av1-select-detail-md.cjs、av1-summary.json、av1-css.cjs、av1-css-rules.md、av1-css-mapping.md（後者は snapshot 946e6dbc 生成の写し、frontend/src 同一）。


### AW. ページの生 select の移管方針と SelectControl の用途別種類（2026-10-05）

mode: handoff。親: docs/specs/design-system/README.md。recon: docs/handoff/design-system-recon/recon.md。ADR-067/073/108/110/113/144を継承。§AV（AV-1 本体拡張、PR #3931 本番反映済）の続き。

#### AV-1 の結果（記録）

PR #3931 は 2026-10-05T02:09:48Z に merge 4a54206dd125d1add4d526814b63d53edd39accc（必須13/13成功）、Deploy 37254291709 success（headSha 4a54206dd、02:12:17Z）。本番の公開 asset は index-DwU5mfH_.js→index-BVLZdWZ6.js、index-Dvi2zDph.css→index-DQ5Tuc_9.css に変化し、両方に comp-select--no-indicator が1件ずつ含まれる。app 200、api /api/health 200。GO記録は PR #3931 本文（GO原文「GO #3931」、PO本人がpermit-dangerチケットを発行し、本文反映と merge-safe を本人が実行）。実装記録は evidence-20260910/av1-implementation.md。画面目視は未実施。

#### Planner: 目的・根拠・範囲

PO回答（2026-10-05、本セッション）: 当初の「全件を標準に統一」案に対し「統一しないほうが良いか？特別な見た目に意図があるのであれば金型を追加したほうが良いとお考えるがどうか？」。設計担当が意図の有無を資料で照合し、次の方針案を提示、PO は「この方針で進める」を選択: ①カルテ・ヘッダー・タブバーの3種類を金型に登録して今の見た目を保つ ②一般フォームは標準に統一 ③商品編集9か所は「枠が薄い」問題があるため保留して別に確認。番号付きGOは各PRで別途受領する。

基準 origin/main 3210edeea250e269102bedd3546ebc48ddb89b77（公式作業台 release/frontend-select-av2-design の HEAD 3f4dbbdf95d406b97062ea2da74d25c4eadecdf6 と frontend/src 差分0）。証跡スクリプトは scratchpad の絶対パス定数を含む生成時のままで、再実行時は ROOT/NM の調整が要る。AST再計測でページ側の生 select は76（§AVの80から ParseReviewPage.tsx の4件がファイル削除 d010d6700 で消滅、追加0）。全76の適用CSSを静的解析（postcss、祖先はJSX木で解決）。証跡 evidence-20260910/av2-select-mapping.{json,md}、av2-recon2.{json,md}。

意図の照合（判断の根拠）:

| まとまり | 件数 | 意図の資料 | 判断 |
|---|---:|---|---|
| 受信箱カルテ `.right-panel-field`（InboxKartePanel 5、InboxProfileModal 4） | 9 | ADR-108:7・ADR-110:7 が karte_reference.html を見た目の正本と規定。tokens.css:311「見本 karte_reference.html 準拠・4pxグリッド非準拠例外」。InboxPage.css:1205「見本: select はネイティブ▼なしのプレーン箱」 | 種類 karte を登録 |
| ダッシュボード上部 `.page-header-select`（DashboardPage 2） | 2 | components.css:584「ヘッダーアクションエリア内のドロップダウン共通スタイル (SSoT: ここのみ定義)」、:589「btn-ghost / icon-btn と高さを統一 (36px)」、tokens.css:95 radius-pill「入力欄の角丸（意味的例外トークン）」 | 種類 header を登録 |
| 受信箱タブ横 `.inbox-platform-select`（InboxPage 1、InboxMessageThread 1） | 2 | InboxPage.css:68「タブバー右端」、height は tokens.css:271 --height-tab-item「受信箱タブボタン高さ」。文字の小ささ・色の意図資料はなし | 種類 tabbar を登録（高さ整合の意図に基づく） |
| 一般フォーム・その他（.form-group / .form-row / .filter-bar / .schedule-input / .gs-select / .account-settings-lang-select / .inbox-page-filter-select / .inbox-settings-select / InventoryPage inline / 装飾なし） | 55 | docs/adr・docs/specs・docs/handoff に見た目の意図記載なし（av2-recon2.md R4）。角丸 sm/md・枠 border/border-strong が不統一 | 標準に統一 |
| 商品編集 `.product-edit-form .form-group select`（ProductEditPage 9） | 9 | company-forms.css:258「入力枠が薄くて見えない問題の解消（--border → --border-strong）」 | 保留（標準枠の濃さを全体で判断する別便）→ AY-3a（2026-10-15）で種類 product-edit へ移管（現行の規則は company-forms.css:234 だった） |
| 報酬 CommissionPanel.tsx:205 | 1 | §AJ :1252-1270 の 390px 横 overflow 保留（表統一便） | 保留（表統一便）→ AY-2w（2026-10-14）で SelectControl size="sm" へ移管 |

#### 便の分割

| 便 | 内容 | 画面 |
|---|---|---|
| AW-1 部品 | SelectControl に `variant?: "standard" \| "karte" \| "header" \| "tabbar"` を追加し、各種類の外観を FormField.css に定義。ページ変更0 | 変化なし |
| AW-2 利用 | 66件（76−商品編集9−報酬1）を SelectControl へ移管。ページの外観宣言は削除し、配置宣言（layoutClassName 許可 property のみ）を同じ要素の配置classに残す。裸 select のページ規則10件のうち9件を削除し、商品編集の外観は `.product-edit-form .form-group select` 1規則へ集約（値は現行のまま） | カルテ/ヘッダー/タブバーは不変、一般は標準化 |

#### AW-1 変更契約（PO発言の代筆ではない）

対象: frontend/src/components/Select.tsx、FormField.css、Select.stories.tsx、Select.test.tsx、新規の外観同等性検証スクリプト（evidence-20260910 配下、製品外）。

1. variant は options/children 両モード共通の任意 prop。既定 standard は現行出力と完全一致（class 追加なし）。karte/header/tabbar は select に `comp-select--{variant}` を付ける。appearance="field"（ラベル付き Select）での利用は本便では対象外（型で bare 時のみ許可）。
2. 各種類の外観は FormField.css のみに置き、値は既存トークンのみ（新規トークン0、色・px直書き0）。宣言は現行ページCSSの値を写す:
   - karte: InboxPage.css:1196-1207 の select 適用分（背景 --karte-field-bg、枠 0.5px solid --karte-field-bd、角丸 --radius-md、余白 --karte-field-py/px、文字 --font-sm、矢印なし、focus は枠 --accent のみ）。
   - header: components.css:585-607（高さ --size-icon-btn、余白 space-1/5/1/3、角丸 --radius-pill、矢印あり、hover 背景 --bg-hover・枠 --border-strong、focus は現行どおり）。
   - tabbar: InboxPage.css:69-86 の外観分（高さ --height-tab-item、余白 0 space-2、角丸 --radius-sm、文字 --font-xs・色 --text-secondary、ネイティブ矢印、focus 枠 --accent・文字 --text-primary）。margin-left/flex-shrink は配置なので利用側に残す。
   - 金型の既定宣言（line-height、min-height のモバイル規則、focus の影、disabled）と現行値が異なる項目は、各種類の規則で現行値に合わせる。どの項目が異なるかは実測で決め、推測で書かない。
3. 外観同等性の検証（受入の中心）: Playwright（chromium、手元キャッシュの実行ファイルを executablePath 指定。新規ダウンロード・依存追加なし）で、現行のページclassを付けた select と新 variant の select を同じページに置き、getComputedStyle を比較する。条件: 通常/focus/hover/disabled × 幅1280/390 × light/force-dark。比較項目: padding 4辺、border 各辺の幅・色・style、border-radius 4角、font-size/family/weight、line-height、color、background-color/image/position/repeat、height/min-height、box-shadow、outline、appearance、cursor、transition。差分0を合格とし、差分が出た項目は値の対で報告して設計者が判定する。
   - 変更前の実測基準（evidence-20260910/aw1-baseline.{cjs,json,md}、Chromium 147.0.7727.15、80条件で hover/focus の状態一致を確認）: light/1280/通常で karte=padding 7/9・角丸6px・13.6px・高さ32・矢印なし、header=padding 4/20/4/12・角丸20px・13.6px・高さ36・矢印あり、tabbar=padding 0/8・角丸4px・12px・高さ36・ネイティブ矢印。金型 md=高さ40、sm=高さ30。390px では金型だけ min-height 44px。hover で変化するのは header のみ、disabled で変化するのは金型のみ。
   - 実測で判明した既存の癖（現行どおり再現するか PO 確認事項）: header の font-family が Arial（select が body の書体を継承していないため）、karte は暗い表示でも背景・枠が明るい色のまま。
4. 試験: variant ごとの class 付与、standard で class 非付与、options/children 両モードで同じ、ref・属性透過の既存試験を維持。
5. Story: 3種類の見本を追加（新しい寸法直書きなし）。

#### AW-2 変更契約（概要、詳細はAW-1後に追補）

- 移管先: カルテ9→variant="karte" fullWidth、ヘッダー2→variant="header"、タブバー2→variant="tabbar"＋配置class（margin-left:auto/flex-shrink:0）、一般55→standard（文字 --font-base の群は md、--font-sm/--font-xs の群は sm）。
- children モードで options/条件分岐/key/value/onChange を再生成しない（§AV契約）。Number 変換・カリー化 handler は元の式のまま。
- ui-allow（10件）は、移管で不要になるものだけ除去。
- 一般フォームの見た目の変化（角丸、矢印が端末標準→共通、右余白、枠の濃さ）と、ページ規則削除で標準に戻る既存金型利用（確定7・未確認9: CompanyAddressModal、NoteMaster、ProductFormats/Lines、TypeMaster、FormSection、RuleCreateDrawer 等、av2-recon2.md R1）を前後表で PR に明記する。
- 生 option 文字（23件）の翻訳化は本便の対象外（別便）。

#### 受入・検証

| 基準 | 検証方法 |
|---|---|
| 3種類が現行と同じ見た目 | AW-1 の computed style 比較で全条件差分0（差分は値の対で報告し設計者判定） |
| standard は既存出力不変 | 既存 Select.test.tsx 92 試験＋innerHTML 一致試験が成功 |
| 新規トークン・直書き 0 | check:all、check:new-tokens、design-token ratchet、ui-governance、diff の目視 |
| 移管で操作・値が変わらない | AW-2 で各 select の onChange/value/options を原文一致で照合、全体試験（maxWorkers=1） |
| 保留10件が不変 | 商品編集9・報酬1の DOM/CSS 差分0 |

#### 代替と不採用理由

- 全件を標準に統一: ADR-108/110 の見本正本に反し、ヘッダー整列の SSoT 記載にも反するため不採用（PO も意図尊重を指示）。
- 特殊な見た目をページCSSに残したまま class だけ部品にする: 外観の手編集元が2か所になり SSOT に反するため不採用。
- 商品編集を標準へ統一: 「枠が薄くて見えない」問題の再発リスクがあるため保留。

#### Architect自己審査

AW-1: APPROVE（実装可）。根拠はADR/トークン注記/CSS注記の実物照合。外観の同等性は推測でなく computed style 比較で判定する設計で、ページ変更0。AW-2: REVISE（AW-1 の実測結果と、移管ごとの前後表の確定後に再審査）。同一AI（Opus）の自己審査であり独立第二者レビューではない。

#### 維持の仕組み

守り手: Select.test.tsx、外観同等性検証スクリプト（evidence に保存、AW-2・最後のCIで再利用）、既存 frontend-check・ui-governance・design-token-guard。外観の正本は FormField.css の種類別規則のみ。守っていないもの: 未移管の生 select（AW-2で移管、最後のCIで未移行0を強制）。切戻し: 各PRの merge commit を revert（DB影響なし）。

#### 残件（事実のみ）

- Playwright 1.60.0 は chromium rev1223 を要求し手元は rev1217 のみ（既定起動不可、executablePath 指定で起動可を確認）。
- 既存金型利用数は R1 実測で 86（Select 66・SelectControl 20）。§AV 時点の「91」と差5、原因未確認。
- 商品編集9の枠の濃さ、報酬1の表 overflow、生 option 文字23の翻訳化は別便。


#### AW-1 結果と AW-2a 追補（2026-10-07）

AW-1: PR #3996 merge 57090e4576e8cdcd7c66cdcb17958c188ac28e86（2026-10-06T23:18:24Z、必須15/15成功）、Deploy 37545822874 success（headSha 57090e45、23:20:55Z）。本番 CSS index-DTCDnOLp.css に comp-select--karte/header/tabbar が各2行。app 200、/api/health 200。外観同等性は evidence-20260910/aw1-equivalence.md（computed 42項目×36条件 差分0、DPR2 ピクセル比較18件 差分0、disabled は対象13件で未使用のため判定外）。GO #3996 は PO 本人の発言、本文反映とマージは PO 本人の端末操作。運用上の事実: merge-safe は BEHIND で停止し自動追従しないため、main が数時間で20件超進む日は、担当が最新化と push、PO が checks 待ち＋merge-safe を1行で実行する分担でマージした（停止3回）。

AW-2 は原因切り分けのため2便に分ける。AW-2a＝見た目を変えない13件、AW-2b＝標準へ統一する一般フォーム（見た目が変わる、前後表を別途 PO 提示）。

AW-2a 対象（origin/main 57090e45、evidence: 本便で保存する aw2a-recon.md）:

| 種類 | 場所 | 移管後 |
|---|---|---|
| karte | pages/inbox/InboxKartePanel.tsx 447/514/527/541/557、InboxProfileModal.tsx 161/200/215/226 | `SelectControl variant="karte" fullWidth`、children モードで既存 option をそのまま |
| header | pages/dashboard/DashboardPage.tsx 412/441 | `SelectControl variant="header"`（412 の monthOptions.map もそのまま） |
| tabbar | pages/inbox/InboxPage.tsx 92、InboxMessageThread.tsx 409 | `SelectControl variant="tabbar" className="inbox-platform-select"`（配置 margin-left:auto / flex-shrink:0 のみ残す） |

変更契約:
- 置換は開始/終了タグ名と className の変更、import 追加だけ。value/onChange/onBlur/aria-label/children は逐語保持。13件の祖先経由規則は0件（av2-select-mapping）。
- CSS: components.css の `.page-header-select` 3規則は利用0になるため削除。InboxPage.css の `.inbox-platform-select` は配置2宣言だけ残し外観宣言と `:focus` 規則を削除。`select.right-panel-field` 1規則と直前の見本コメントを削除（`.right-panel-field` 本体は input/textarea 等約30箇所が使うため保持）。
- tests-e2e/scene1-dashboard.spec.ts:367 の locator `.page-header-select` を `.comp-select--header` に変更（e2e は e2e.yml:104 で停止中だが意図を保つ）。frontend/scripts/check-page-header-actions.js は CSS の他ファイル再定義のみ検査し未配線のため影響なし。
- 本便で新規トークン・色/px 直書き0、Select 本体と FormField.css は変更しない。

受入:

| 基準 | 検証方法 |
|---|---|
| 13件の非外観属性・children が不変 | 変更前後の JSX を AST で比較し、タグ名・className・import 以外の差分0を機械照合（スクリプトを evidence に保存） |
| 見た目が不変 | AW-1 の同等性（差分0）＋祖先規則0件。CI の Karte Visual Gate（.inbox-right-panel のスクリーンショット比較）が合格 |
| 使われなくなった CSS だけを削除 | 削除前に3クラスの全利用箇所を grep で列挙し、残る利用が想定どおり（page-header-select 0、inbox-platform-select は2 select のみ、right-panel-field の select 0） |
| 品質 | tsc、eslint、check:all、test:coverage（maxWorkers=1）、build、build-storybook |

Architect 自己審査（AW-2a）: APPROVE。外観は AW-1 の実測で同等、配置は残し、未使用規則のみ削除。同一AI の自己審査であり独立第二者レビューではない。AW-2b は REVISE のまま。


#### AW-2a 結果と AW-2b 追補（2026-10-08）

AW-2a: PR #4016 merge 5bc79ef9710133af21bef437423ab0d02ecfda60（2026-10-07T13:16:48Z、必須15/15成功、Karte Visual Gate 合格）、Deploy 37627254081 success。本番 CSS index-C71hvLDM.css で page-header-select 0・select.right-panel-field 0・comp-select--karte 2、残る `.inbox-platform-select{flex-shrink:0;margin-left:auto}`。app/api 200。GO 原文は PO 本人の「GO #4016GO #4016」。マージは main の strict 必須チェック（strict_required_status_checks_policy=true、必須15）と merge-safe の CLEAN 要件により、main が短時間に連続で進む時間帯（2026-10-07 05:26〜05:37Z に6件、各マージ後に台帳自動DONE化PRが1件続く）は BEHIND で繰り返し停止した。運用の改善（待ち行列等）は別テーマとして PO 判断待ち。

AW-2b 対象: origin/main c0936057e の生 select 63 から保留10（ProductEditPage 9、CommissionPanel 1）を除く53。証跡 evidence-20260910/aw2b-plan.{json,md}、aw2b-css-verbatim.md。サイズは文字の大きさの既存トークンで md 45・sm 8、幅いっぱい（fullWidth）38。

移管規則（PO 方針「一般フォームは標準に統一」による。見た目は標準の金型になる）:
- 全件 `SelectControl`（children モード、option・式・value・onChange・aria・disabled・required は逐語保持）。size は aw2b-plan の値、width:100% が効いていたものは fullWidth。
- className は配置だけの class（field-w-sm、gs-select、account-settings-lang-select）を残し、外観・寸法の class（field、field-h-md、search-input、schedule-input、inbox-page-filter-select、inbox-settings-select、conv-logs-filter-select、manual-record-select）は外す。ただし e2e/単体試験が参照している class は残す（実装時に grep で確認）。
- InventoryPage の inline style（装飾のみ）は削除。移管した select に付く ui-allow 9行は削除。

CSS:
- components.css の `.form-group select` と `.form-group select:focus` を選択子リストから外す（input/textarea の規則は不変）。
- company-forms.css の `.form-grid > .form-row select`、`.modal-content(-wide) .form-row select` と各 `:focus` を選択子リストから外す。
- 保留中の商品編集9件の見た目を保つため、company-forms.css の商品編集専用規則から select を独立させ、これまで `.form-group select` から受けていた宣言を同じ値で写す。focus 時も現行の計算値（後段の商品編集規則が枠色を上書きしている）と一致させる。一致は Chromium 実測で確認する。
- `.gs-select` は `flex: 1` のみ、`.account-settings-lang-select` は `min-width` のみ残し、`:focus` は削除。`.inbox-page-filter-select` と `.inbox-settings-select` は削除。`.schedule-input`（input 6件が使用）、`.field-*`、`.filter-bar select`（生 select の利用0、既存金型の未確認利用あり）は本便で変更しない。

変わる見た目（PR に前後表を載せる）: 一般フォームの選択欄は、右余白が広がり（矢印の場所）、角丸が金型の値になり、矢印が共通の形になる。商品マスタ等の既存金型8件も、これまで上書きで消えていた矢印が表示されるようになる。小さい文字（font-xs）だった受信箱のページ絞り込みと在庫の「その他」は font-sm になる。

受入:

| 基準 | 検証方法 |
|---|---|
| 53件の非外観属性・children が不変 | AST 照合（タグ名・className・size/fullWidth・style・ui-allow 以外の差分0） |
| 保留10件の見た目が不変 | Chromium 実測で商品編集 select（通常・focus）と CommissionPanel の computed style を変更前後で比較し差分0 |
| 変わる見た目を事前に提示 | 代表グループごとに変更前後の computed style（px）を実測し PR に表で記載 |
| 新規トークン・直書き 0 | check:all、check:new-tokens、design-token ratchet、ui-governance、目視 |
| 品質 | tsc、eslint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI の Karte Visual Gate |

Architect 自己審査（AW-2b）: APPROVE（PO 方針どおり標準へ統一、保留10件は実測で不変を確認する設計、配線・データ不変）。同一AI の自己審査であり独立第二者レビューではない。


#### AW-2b 結果（2026-10-09）

PR #4033 merge de8ca6275a5906ae0cdb7c46521f23b747ea6d50（2026-10-08T22:31:24Z、必須15/15成功）、Deploy 37854006957 success（headSha de8ca627、22:31:26Z〜22:34:04Z）。本番 CSS index-BI9wWxUm.css（HTML が参照する唯一の CSS）で `comp-select__control.field-w-sm/md/lg` 各1、`form-group select` 2（いずれも `.product-edit-form .form-group select` と同 `:focus`、汎用規則0）、`inbox-page-filter-select` 0、`inbox-settings-select` 0、`comp-select--header` 2。app 200、`https://api.salesanchor.jp/api/health` 200（`/health` と `/` は 404 で、監視の固定URLは backend/app/main.py:220-221 の `/api/health`）。GO 原文は PO 本人の「GO #4033」、本文反映とマージは PO 本人の端末操作。マージ待ちで merge-safe が BEHIND/UNKNOWN により計12回停止し、担当の最新化 push 2回の後に成立した。同 Deploy の「Post-deploy smoke tests (SA-19)」は skipped で、理由は未調査（本便の変更との関係も未確認）。残る保留: 商品編集9・報酬1・カレンダー色・生 option 文字23の翻訳化・`.filter-bar select`。


### AX. TextareaControl 本体（2026-10-09）

mode: handoff。親: docs/specs/design-system/README.md。recon: docs/handoff/design-system-recon/recon.md。ADR-067/073/108/110/113/144を継承。§AV の便分割（:1973「AV-3以降 TextFieldControl/TextareaControl 本体 → 利用」）のうち textarea の本体便。§Z 入力契約（:802-806, :818, :821, :895, :897）の textarea 部分の第1段。

#### Planner: 目的・根拠・範囲

PO原文（2026-10-09、本セッション）「次を進める」「フロントエンドのパーツもデザイントークンとデザインシステムを遵守して、金型登録のないハードコードを禁止する」「確立したなら進める」。番号付きGO・Opus委任の有効化は創作しない（docs/handoff/go-record-transcription/opus-delegation.md 不在＝委任は有効化待ち）。

現在地（origin/main 0f5d7e53774ec0ccffc68a5372288afe0c265a9a、TypeScript 5.9.3 AST、対象TSX 275、構文エラー0。証跡は本便で保存する evidence-20260910/ax0-textarea-inventory.{cjs,json,md}、ax0-textarea-css.md。inventory.cjs は生成時のまま typescript を手元の絶対パスで require しており、再実行時はその1行の調整が要る）:
- 生 `<textarea>` 54＝金型内部1（Textarea.tsx:63）＋ページ側53（ui-allow 2: ConditionsPage.tsx:340/350）。既存 `<Textarea>` 利用13。
- §AV の textarea56/57 との差3はすべて照合済み: ParseReviewPage.tsx の2件はファイル削除（d010d6700）、DiscordConfigPage.tsx の1件は `<Textarea>` へ移管済（e95f856b2）。他は行ずれのみ。
- 属性: value/onChange 53、rows 21、placeholder 16、className 18、onBlur 8、disabled 7、id 6、style 6、maxLength 5、aria-label 4、data-testid 4、onKeyDown 2、ref 1（InboxMessageThread.tsx:736）、required 1。
- 外観の出所: textarea を含む選択子または自 class の規則34（components.css:19/31/39 の `.form-group textarea` 系が約27件、company-forms.css の `.form-row textarea` 系、InboxPage.css の `.inbox-textarea`/`.right-panel-field`/`.outbound-translation-edit`、schedule.css、WeeklyAdvisorSection.css、supplier-detail-view.css）。CSS 定義の無い class（DiscordAnnouncePage の `input w-full resize-y`、ManualRecordSection の `manual-record-textarea`）と規則の当たらない3件がある（いずれも祖先照合は近似）。
- 既存金型 Textarea（Textarea.tsx:28-74）はラベル付き div 包みだけで、裸の部品と ref 転送が無い。単体テスト0（stories のみ）。このため ref を使う送信欄や、div を増やせない右パネル等へ移管できない。
- ガード: scripts/check-ui-governance.js は textarea を検出しない（select/input/tab のみ）。frontend/eslint.config.js:107/209 は minHeight 数値の禁止のみ。
- 競合: active-work.d に textarea/AV-2 の進行中0。

本便の範囲（見た目の変化0・利用ページ変更0）:
1. Textarea.tsx に `TextareaControl` を追加: `forwardRef<HTMLTextAreaElement, TextareaControlProps>`、`TextareaControlProps = { size?: TextareaSize } & Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "size">`。`<textarea>` を1つだけ返し div/label を増やさない。class は `comp-field__textarea`、size が md 以外なら `comp-field__textarea--${size}`、最後に className（移行中の互換口。§Z :910 の layoutClassName 統一は全移管後）。ref・native 属性・イベント・value/defaultValue は同じ要素へそのまま渡し、未指定を補わない。id は個別に受けて className より前に出力する（既存 Textarea の出力属性順 `id`→`class` を保つため。実装時に固定試験が属性順の差で失敗したことによる設計者判断、2026-10-09）。
2. 既存 `Textarea` の `<textarea id={fieldId} className="comp-field__textarea" {...rest} />`（:63）を `<TextareaControl id={fieldId} {...rest} />` に置換（size は渡さない＝出力 class は `comp-field__textarea` のまま）。既存13利用の DOM は不変。
3. FormField.css: :148 の選択子リストに `.comp-field__textarea--sm` を、:158-161 の lg リストに `.comp-field__textarea--lg` を追加（宣言・値は既存のまま。新規トークン0）。どちらも基本規則（:47-68）より後ろにあり、同じ specificity (0,1,0) で後勝ち。
4. Textarea.test.tsx を新設し、Textarea.stories.tsx に TextareaControl の見本（通常・sm/md/lg・disabled）を追加。

変更しないもの: 利用ページ全件、ページ CSS、トークン定義、i18n、API/DB/backend、CI 設定、依存、Select/TextField。appearance（embedded）・resize・invalid は次便（AX-2）で前後表とともに設計する（送信欄 CSSI-0209、右パネル CSSI-0233）。

#### 受入

| 基準 | 検証方法 |
|---|---|
| 既存 Textarea の出力が不変 | 実装前の現行コードで Textarea（label・required・helperText・error・size sm/lg・fullWidth・className・id）の outerHTML を固定する試験を先に書いて通し、置換後も同じ試験が通る |
| 裸の部品が1要素だけ返す | TextareaControl の container 直下が textarea 1つ、class が `comp-field__textarea`（md）/`--sm`/`--lg`、className が末尾 |
| ref 転送 | オブジェクト ref と関数 ref の両方が HTMLTextAreaElement 本体を受け取る |
| 属性・イベントの透過と未補完 | value/onChange/onKeyDown/onBlur/rows/maxLength/disabled/placeholder/aria-label/data-testid/id/required が同要素に届く。未指定の rows/value/placeholder は属性として現れない。Enter の keydown は既定動作を妨げない |
| 寸法が既存金型と一致 | Chromium 実測で TextareaControl sm/md/lg と ラベル付き Textarea sm/md/lg の textarea の computed style（padding・font-size・min-height・border・radius・resize・line-height）が一致（スクリプトと結果を evidence に保存） |
| 新規トークン・直書き 0 | check:all、ui-governance、design-token-guard、差分の目視 |
| 品質 | tsc、eslint、check:all、test:coverage（maxWorkers=1）、build、build-storybook（端末の空きが不足する場合は CI の Storybook build check で確認と明記） |

#### 代替案

- ラベル付き Textarea に ref と裸モードを足す: 1つの部品に div 有無の2出力が混ざり、§Z :802 の「裸の部品を公開し、既存ラベル付き部品はその本体を使用」と食い違うため不採用。
- 本体と利用ページを同じPRで変える: 見た目の変化と部品の不具合を切り分けられないため不採用（§Z :796、§AV の便分割）。
- appearance/resize を今入れる: 利用側の実測前に値を決めることになるため次便へ。

外部事例: 新技術の採用ではなく既存金型（SelectControl の forwardRef、Select.tsx:63）と同じ型の追加のため不要。React 18.3.1（frontend/package.json:83）の forwardRef は導入済みの SelectControl で実利用中。

#### Architect 自己審査（AX-1）

APPROVE（実装可）。§Z 契約・実物 Textarea.tsx/FormField.css・SelectControl の先例と照合し、追加は裸の本体・ref・寸法 class の3点に限定。既存13利用の DOM 不変を試験で固定し、値の保存先・配線・API は不変、新規トークン0。同一AI（Opus）の自己審査であり独立第二者レビューではない。AX-2（利用ページ53件）は見た目が変わるため本審査の対象外（REVISE: 前後表と PO 確認待ち）。

#### 維持の仕組み

守り手: Textarea.test.tsx（本便新設）、外観一致スクリプト（evidence）、既存 frontend-check（check:all/coverage/storybook）、design-token-guard。守っていないもの: ページ側の生 textarea 53（AX-2で移管、最後のCIで未移行0を強制。現行 ui-governance は textarea を検出しない）。切戻し: 本PRの merge commit を revert（DB・データ影響なし）。


#### AX-1 結果と AX-2 追補（2026-10-09）

AX-1: PR #4049 merge dfcd31c050e42cb1f5f4d40683b44146d9b12fc1（2026-10-08T23:23:00Z、必須15/15成功）、Deploy 37859121945 success（headSha dfcd31c0、23:23:03Z〜23:25:30Z）。本番 CSS index-K8aAD44G.css（前回 index-BI9wWxUm.css から変化）に `.comp-field__textarea--sm` 1・`--lg` 1。app 200、/api/health 200。GO 原文は PO 本人の「GO #4049」、本文反映とマージは PO 本人の端末操作。merge-safe は worktree の `.pr-number` 不在で6回停止し、担当が `.pr-number` を作成、BEHIND を最新化 push した後に成立（今後の便は PR 作成直後に `.pr-number` を作る）。

AX-2 の方針（PO 回答 2026-10-09「y」。設計者が提示した案: 一般フォームは標準の金型の見た目に統一、受信箱の送信欄・カルテ右パネル・ダッシュボードの入力欄・予定の入力欄のように見た目に意図がある欄は現在の見た目を金型の種類として登録して保持、商品編集は保留）。

現在地（origin/main dfcd31c05、証跡は本便で保存する evidence-20260910/ax2-inventory.json、ax2-applied-css.{json,md}、ax2-baseline.{cjs,json,md}、ax2-intent.md、ax2-test-refs.md、ax2-handlers.md、ax2-shared-rules.md）: ページ側の生 textarea 53（ax0 と行番号まで一致）。各 textarea に実際に当たる CSS 規則を postcss と JSX 祖先で静的に解決し、Chromium 147（幅1280・light）で現在の computed style と、標準の TextareaControl に替えた場合の差を全件実測した。

分類（事実と規則）:

| 区分 | 件数 | 場所 | 根拠 |
|---|---|---|---|
| 種類 karte | 8 | InboxKartePanel.tsx 484/503/537/588、InboxProfileModal.tsx 181/191/210/265 | PO 提示案「カルテ右パネル」。CSS コメント「見本 .fbox」、見本 docs/adr/karte_reference.html:48、専用トークン --karte-field-*（tokens.css:314/315/323/324）・--inbox-textarea-min-h（:309）、PR #1971。選択欄の karte 種類（§AW）と同じ見本 |
| 種類 embedded | 1 | InboxMessageThread.tsx:736 | PO 提示案「受信箱の送信欄」。§Z :818/:895 CSSI-0209（embedded＝親が枠を所有）。親 .send-input-wrap の「Meta実測」コメント（InboxPage.css:621） |
| 種類 composer | 2 | PriorityProspectsSection.tsx:410、WeeklyAdvisorSection.tsx:381 | PO 提示案「ダッシュボードの入力欄」 |
| 種類 schedule | 1 | SchedulePageImpl.tsx:378 | PO 提示案「予定の入力欄」 |
| 標準 | 40 | 下記 AX-2b | PO 方針「一般フォームは標準」 |
| 保留 | 1 | ProductEditPage.tsx:309 | PO 方針「商品編集は保留」（選択欄と同じ「枠が薄くて見えない」対策の規則 company-forms.css:254 が当たる）→ AY-3a（2026-10-15）で種類 product-edit へ移管（現行の規則は company-forms.css:213 だった） |

PO 提示案に名前の無かった欄の扱い（設計者判断。規則: 意図の記録が設計書・ADR・CSS コメント・専用トークンのいずれにも無いものは一般として標準）: 送信下訳の編集欄（OutboundTranslationPreview.tsx:147、記録0）、手動記録（ManualRecordSection.tsx:159、CSS 定義0でブラウザ既定）、Discord 告知（DiscordAnnouncePage.tsx:98、CSS 定義0でブラウザ既定）、解析レビュー（ItemComparison.tsx:27/34、規則0でブラウザ既定）は標準。商品マスタ修正ドロワー（ProductMasterDrawer.tsx:217/221）は専用トークン --pmd-textarea-min-h（supplier-detail-view.css:113、「--textarea-min-h:80px より小さい専用値」、parity03 design.md:35）があるが、意図の記録は最小高だけで標準との差は color・outline-color の2項目のため、標準にして最小高だけ配置規則として残す。抽出プロンプト（ExtractionPromptConfigTab.tsx:222）の等幅は §Z :817 の textStyle=code（登録済み契約）に当たるため、標準＋textStyle=code とし枠・余白は標準になる。これらは AX-2b の前後表で PO に示し、GO 前に変更できる。

便の分割（原因切り分けのため2便。§AW と同じ型）:

| 便 | 内容 | 見た目 |
|---|---|---|
| AX-2a | TextareaControl に種類 karte/embedded/composer/schedule を追加し、該当12件を移管。ページ CSS の外観宣言を金型へ写し、ページ側は配置宣言だけ残す | 変化0（変更前後の computed style 差分0で判定） |
| AX-2b | 標準40件の移管、祖先の旧規則（components.css `.form-group textarea` 系、company-forms.css `.form-row textarea` 系）の撤去、textStyle=code の追加 | 変化あり（前後表を PR に載せ PO の GO 前に確認） |

AX-2a 変更契約:
1. Textarea.tsx: `TextareaVariant = "standard" | "karte" | "embedded" | "composer" | "schedule"`。TextareaControl に `variant?`（既定 standard）。standard 以外では size を受けない型（`{ variant?: "standard"; size?: TextareaSize } | { variant: Exclude<TextareaVariant, "standard">; size?: never }`）。class 順は `comp-field__textarea`、size 修飾、`comp-textarea--${variant}`（standard 以外）、className。id→class の属性順（§AX）は維持。ラベル付き Textarea は種類を受けず出力不変（既存の固定試験9件がそのまま通ること）。
2. FormField.css: 種類ごとに `.comp-field__textarea.comp-textarea--<種類>`（0,2,0）と `:focus`/`:disabled`（0,3,0）の規則を追加する。宣言は現行ページ規則の値を写し、金型の基本規則（:47-68、:95-112）が与えて現行には無い宣言は、変更前の実測値に戻す打ち消し宣言を置く（既存トークンまたは CSS キーワードのみ。現行ページ CSS にある数値（例 inbox-textarea の line-height:1.4）は同値の既存トークンが無ければその値を写し、写した値を PR に列挙する）。karte の枠幅は §AW の karte と同じく金型の 1px（出典 0.5px。DPR1/DPR2 の描画同一を本便でも実測）。
3. ページ: 12件を `<TextareaControl variant=...>` に置換（開始/終了タグ、className、import のみ。value/onChange/onBlur/onKeyDown/ref/rows/placeholder/disabled は逐語保持）。className: karte・composer・schedule は外す。embedded は `inbox-textarea` を残す（e2e 4ファイル27行が参照、配置 flex:1/min-width:0 の入口）。
4. ページ CSS: InboxPage.css の `textarea.right-panel-field` 規則を削除（`.right-panel-field` 本体は input24/a1/button1 が使うため保持）、`.inbox-textarea` は `flex: 1; min-width: 0;` だけ残し `.inbox-textarea:disabled` を削除。schedule.css は `.schedule-input, .schedule-textarea` の選択子リストと focus リストから `.schedule-textarea` を外し、`.schedule-textarea` 単独規則を削除（`.schedule-input` は input が使うため不変）。WeeklyAdvisorSection.css の `.db-weekly-composer-input` は input2件が使うため不変。
5. 変更しないもの: 標準40件と保留1件、components.css/company-forms.css、トークン定義、i18n、API/DB/backend、CI、依存。

AX-2a 受入:

| 基準 | 検証方法 |
|---|---|
| 12件の見た目が不変 | ax2-baseline と同じ方式で、12件の実 DOM 相当（祖先 class・属性込み）の computed style を変更前（旧 class）と変更後（金型の種類 class）で比較し、通常・focus・disabled（属性があるもの）で差分0。項目に transition と placeholder の色も含める |
| karte の細枠 | DPR2 のスクリーンショットを変更前後で比較し差分0（§AW の aw1-equivalence と同じ方式） |
| 非外観属性が不変 | AST 照合（タグ名・className・variant・import 以外の差分0） |
| 既存 Textarea の出力不変 | Textarea.test.tsx の固定試験9件が期待値を変えずに成功 |
| 種類の契約 | 試験: 各種類の class、standard 以外で size が型エラー（@ts-expect-error）、ref・onKeyDown（Enter 既定動作を妨げない）が embedded でも透過 |
| 使われなくなった CSS だけを削除 | 削除前に `right-panel-field`・`inbox-textarea`・`schedule-textarea`・`db-weekly-composer-input` の全利用を grep で列挙し、残る利用が想定どおり |
| 品質 | tsc、eslint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI の Karte Visual Gate |

Architect 自己審査（AX-2a）: APPROVE（PO 方針の提示案どおりの4種類、外観は実測で差分0を判定、配置と試験の参照 class は保持、配線・データ不変）。AX-2b は REVISE（AX-2a 反映後の前後表と PO 確認待ち）。同一AI（Opus）の自己審査であり独立第二者レビューではない。

代替案: ページ CSS を残して class だけ金型にする案は外観の手編集元が2か所になり SSOT に反するため不採用。§Z :818 の appearance/resize を個別 prop にする案は、現行の見た目を写すには組合せが4種類で固定のため、§AW の select と同じ種類（variant）に揃える。外部事例: 既存金型の型の踏襲のため不要。

維持の仕組み: 守り手は Textarea.test.tsx、ax2a 外観一致スクリプト（evidence）、CI の Karte Visual Gate・frontend-check・design-token-guard。外観の正本は FormField.css の種類別規則のみ。守っていないもの: 未移管の生 textarea（AX-2b で移管、最後の CI で未移行0を強制）。切戻し: 各 PR の merge commit を revert（DB 影響なし）。


#### AX-2a 結果と AX-2b 追補（2026-10-09）

AX-2a: PR #4052 merge 9ab9177487f59c0723598a4d0973a1b32260dca0（2026-10-09T00:55:38Z、必須15/15成功）、Deploy 37867230468 success（headSha 9ab91774、00:55:42Z〜00:58:29Z）。本番 CSS index-BdhhxOiC.css に comp-textarea--karte 3・embedded 3・composer 2・schedule 1、`textarea.right-panel-field` 0、`schedule-textarea` 0、`.inbox-textarea{flex:1;min-width:0}` 1。app 200、/api/health 200。GO 原文は PO 本人の「GO #4052」。マージは main の連続進行（12分に3件）で merge-safe が BEHIND 停止を4回繰り返したため、PO 端末で `gh pr update-branch`（GitHub 側の merge commit、force/rebase なし）→ 手元 fast-forward → checks 待ち → merge-safe を最大5周自動で繰り返す1行に改め、1周目で成立。merge-safe の検査（scripts/dev/check-pr-merge-ready.py:85-101/177-197、PR作者・HEAD一致・CLEAN・必須checks・GO記録）は GitHub 側の merge commit を拒否しないことを実物で確認済み。

AX-2b 対象（origin/main 9ab917748。証跡 evidence-20260910/ax2b-visual.{cjs,json,md}、ax2b-inline-facts.md、ax2b-shared.md）: ページ側の生 textarea 41 から保留の商品編集1（ProductEditPage.tsx:309）を除く40。G1 `.form-group` 26、G2 `.form-row` 6、G3 送信下訳1（OutboundTranslationPreview.tsx:147）、G4 商品マスタドロワー2（ProductMasterDrawer.tsx:217/221）、G5 CSS 定義なし4（ManualRecordSection.tsx:159、DiscordAnnouncePage.tsx:98、ItemComparison.tsx:27/34）、G6 抽出プロンプト1（ExtractionPromptConfigTab.tsx:222）。

移管規則（PO 方針「一般フォームは標準」）:
- 全件 `TextareaControl`（standard・md）。value/onChange/onKeyDown/onBlur/rows/placeholder/maxLength/disabled/required/aria/data-testid/id は逐語保持。
- className: 外観または CSS 定義の無い class（outbound-translation-edit、manual-record-textarea、`input w-full resize-y`、`field field-h-md`）は外す（試験参照0を grep で確認済み）。
- inline style（ax2b-inline-facts.md の実測）: ConditionsPage.tsx:340/350 の `height:80px; resize; width` と ConditionsMasterPanel.tsx:367/380 の `width; resize` は外す（直前の ui-allow 2行も、理由「TextField が textarea 種類を持たない」が解消するため削除）。ExtractionPromptConfigTab.tsx:222 の inline は外し `textStyle="code"` を付ける。StaffReportsPage.tsx:90 の `minHeight: 'var(--textarea-min-h-lg)'` は配置（最小高 120px）として残す（ADR-067 Phase 5 と frontend/eslint.config.js:107 が案内する既存の書き方。寸法 class field-h-* に同値の段は無い）。
- 金型: TextareaControl に `textStyle?: "normal" | "code"`（§Z :817 の契約。既定 normal）を追加し、code は class `comp-textarea--code`、FormField.css に `.comp-field__textarea.comp-textarea--code { font-family: monospace; }`。等幅のトークンは存在しない（tokens.css/index.css に --font-mono 定義0、現行も var(--font-mono, monospace) のフォールバック monospace で描画）ため、CSS の総称フォント名キーワード monospace を使い新規トークンは作らない。文字の大きさは標準（現行 inline の font-sm は外観のため外す）。

CSS（ax2b-shared.md の15規則。選択子リストを共有する input 側は不変で、同じ祖先の input 70条件の前後差分0を実測済み）:
- components.css: `.form-group textarea` と `.form-group textarea:focus` を選択子リストから外し、`.form-group textarea`（min-height/resize）単独規則を削除。
- company-forms.css: `.form-grid > .form-row textarea`、`.modal-content(-wide) .form-row textarea` と各 `:focus` を選択子リストから外し、textarea 単独規則（:113、:169）を削除。商品編集規則（:254）から textarea を外し、保留1件の見た目を保つ独立規則 `.product-edit-form .form-group textarea`（旧 `.form-group textarea` の宣言を同値で写し border は `1px solid var(--border-strong)`、min-height/resize も写す）と `:focus`（outline none、border-color var(--border-strong)、box-shadow var(--focus-ring-shadow)。現行は :254 の border ショートハンドが focus の枠色を上書きしているため）を追加。
- InboxPage.css: `.outbound-translation-edit` と `:focus` を削除。
- supplier-detail-view.css: `.pmd-field input, .pmd-field textarea` から textarea を外し、`.pmd-field textarea` は `min-height: var(--pmd-textarea-min-h);`（配置）だけ残す。

変わる見た目（実測、Chromium 147・幅1280・light。全表は ax2b-visual.md）:

| グループ | 主な変化（変更前 → 変更後） |
|---|---|
| G1 フォーム内 26 | 角丸 4→6px、書体 等幅（ブラウザ既定）→アプリ書体、行の高さ normal→21.6px、rows=3 等4件の高さ 80→82.83px、StaffReports の1件は最小高 120px を保持 |
| G2 会社・連絡先フォーム 6 | 枠色 rgb(203,213,224)→rgb(226,232,240)、行の高さ normal→21.6px |
| G3 送信下訳 1 | 余白 12→8/12px、角丸 4→6px、文字 13.6→14.4px、背景 透明→白、最小高 auto→80px |
| G4 商品マスタドロワー 2 | 余白 8→8/12px、文字 13.6→14.4px・太さ 500→400、文字色 黒→標準、focus は端末標準の青い輪→共通の focus 輪。最小高 72px は保持 |
| G5 装飾なし 4 | ブラウザ既定の見た目（余白0・灰色枠・角丸0・13.3px 等幅・斜めリサイズ）→金型の見た目 |
| G6 抽出プロンプト 1 | 余白・枠・角丸が金型に、文字 13.6→14.4px（等幅は保持）、16行の高さ 242→約364px |
| 既存金型 Textarea 1（MergeCompanyModal.tsx:246） | 枠色 rgb(203,213,224)→rgb(226,232,240)（祖先の旧規則が外れるため）。他の12件は差分0 |
| 保留 商品編集 1 | 差分0（通常・focus） |
| disabled のもの | 背景 白→rgb(226,232,240)、不透明度 1→0.5、カーソル 禁止 |

受入:

| 基準 | 検証方法 |
|---|---|
| 40件の非外観属性が不変 | AST 照合（タグ名・className・style・textStyle・ui-allow・import 以外の差分0） |
| 保留の商品編集と既存金型12件が不変 | 実装後のコードで ax2b-visual を再実測し、商品編集（通常・focus）と MergeCompanyModal 以外の既存 Textarea 12件の差分0 |
| 変わる見た目が事前提示と一致 | 実装後の実測値が ax2b-visual.md の after と一致（差があれば停止） |
| 共有規則の input が不変 | 同じ祖先の input 70条件の前後差分0 |
| 新規トークン 0・直書き 0 | check:all、ui-governance、design-token-guard、目視（monospace は CSS キーワード） |
| 品質 | tsc、eslint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI |

Architect 自己審査（AX-2b）: APPROVE（PO 方針どおり標準へ統一、保留は実測で不変、配置は保持、配線・データ不変）。名前の無かった欄（G3〜G6）の扱いは設計者判断のため PR の前後表で PO に示し、GO 前に変更できる。同一AI（Opus）の自己審査であり独立第二者レビューではない。

維持の仕組み: 守り手は Textarea.test.tsx、ax2b-visual・ax2b-ast-check（evidence）、CI の frontend-check・Karte Visual Gate・design-token-guard。守っていないもの: 保留の商品編集1（生 textarea）と、ui-governance が textarea を検出しない点（最後の CI 便で強制）。切戻し: 本PRの merge commit を revert（DB 影響なし）。

実装時の変更（2026-10-09、設計者判断）: commit 時の pre-commit（frontend/package.json:53-58 の lint-staged `eslint --max-warnings=0`、frontend/.husky/pre-commit:43）が ProductMasterDrawer.tsx の既存警告63件（`local/no-japanese-literal` 62・不要な eslint-disable 1。origin/main の同ファイルでも同数、他32ファイルは0）で停止した。62件は i18n の手作業（t() 化と ja/en キー追加）で本便の目的外のため、G4 商品マスタドロワー2件（ProductMasterDrawer.tsx:217/221）を本便から外して保留に加え、supplier-detail-view.css も変更しない（同2件は現行の見た目のまま）。本便の移管は38件、保留は商品編集1＋商品マスタドロワー2の計3件。商品マスタドロワーは同ファイルの i18n 化と同時に移管する（別便）。検査の素通り（--no-verify）・閾値の変更はしない。

AX-2b 結果: PR #4058 merge 4330a64f73521e2734af5b685dbb6b337317f53d（2026-10-09T01:49:08Z、必須15/15成功）、Deploy 37871601811 success（headSha 4330a64f、01:49:11Z〜01:51:34Z）。本番 CSS index-Cm1Iv8nm.css で `comp-textarea--code` 1、`form-group textarea` 2（`.product-edit-form` の本体と `:focus` のみ）、`form-row textarea` 0、`outbound-translation-edit` 0、`pmd-field textarea` 2（保留のため残存）。app 200、/api/health 200。GO 原文は PO 本人の「GO #4058」（前後表の提示後）。マージは PO 端末の1行（`gh pr update-branch` → 手元 fast-forward → checks 待ち → merge-safe、最大5周）の1周目で成立。画面の目視は未実施。未決: ダッシュボード入力欄（composer）は旧規則の `--border-subtle` が未定義のため枠なしのまま写している（枠を付けるかは別判断）。


### AY. TextFieldControl 本体（2026-10-09）

mode: handoff。親: docs/specs/design-system/README.md。recon: docs/handoff/design-system-recon/recon.md。ADR-067/073/108/110/113/144を継承。§AV の便分割（:1973「AV-3以降 TextFieldControl/TextareaControl 本体 → 利用」）のうち一行入力の本体便。§AX（TextareaControl）と同じ型。

#### Planner: 目的・根拠・範囲

PO原文（2026-10-09、本セッション）「次を進める」（一行入力の部品化の提示に対して）。番号付きGO・Opus委任の有効化は創作しない（opus-delegation.md 不在）。

現在地（origin/main f0f7ef8c7d89c97d42950e0ab111644b316dd99d、TypeScript 5.9.3 AST、TSX 275、構文エラー0。証跡は本便で保存する evidence-20260910/ay0-input-inventory.{cjs,json,md}、ay0-input-refs.md、ay0-input-css-top.md、ay0-diff-av0.md）:
- 生 `<input>` 449＝金型内部1（TextField.tsx:64）＋ページ側448。type 別: 省略150・text87・search2・email23・number63・tel8・url2・password6・date11・time4・datetime-local1（以上の text 系360）、checkbox72・radio7・file6・color2・range1・dynamic3。§AV（55d99a97e）の input460 との差 −12 は ay0-diff-av0.md で全件照合済み: 旧のみ13（DiscordConfigPage.tsx の text 8 が e95f856b2 で TextField へ移管、ParseReviewPage.tsx の checkbox1・number2・text2 がファイル削除 d010d6700）、新のみ1（UnitIgnorePhrasesPanel.tsx:169 の checkbox、49c628361 で追加・ui-allow #4032）。
- text 系360の属性: ref 2（InventoryPicker.tsx:218、InventorySearchBar.tsx:273。getBoundingClientRect と contains に使用）、onKeyDown 7、autoFocus 0、spread 0、style 43、className 96。
- 既存金型 TextField（TextField.tsx:29-75）はラベル付き div 包みだけで、裸の部品と ref 転送が無い。利用220件、ref を渡す利用0。単体テスト0（stories のみ）。
- ガード: scripts/check-ui-governance.js は pages 配下の生 input のうち type 省略/text/search の増加だけを検出（:183/:213-218/:332-342）。

本便の範囲（見た目の変化0・利用ページ変更0。§AX AX-1 と同じ型）:
1. TextField.tsx に `TextFieldControl` を追加: `forwardRef<HTMLInputElement, TextFieldControlProps>`、`TextFieldControlProps = Omit<InputHTMLAttributes<HTMLInputElement>, "size"> & { size?: TextFieldSize }`。`<input>` を1つだけ返す。class は `comp-field__input`、size が md 以外なら `comp-field__input--${size}`、最後に className。id は個別に受けて className より前に出力（既存 TextField の属性順 id→class を保つ。§AX と同じ）。ref・type・native 属性・イベント・value/defaultValue は同じ要素へそのまま渡し、未指定を補わない（type の既定値も付けない）。native の数値 size は受けない（§Z :806 の nativeSize は利用0のため本便では追加しない）。
2. 既存 `TextField` の `<input id={fieldId} className="comp-field__input" {...rest} />`（:64）を `<TextFieldControl id={fieldId} {...rest} />` に置換（size は渡さない＝出力不変）。既存220利用の DOM は不変。
3. FormField.css: sm の選択子リスト（:134-140）に `.comp-field__input--sm` を、lg のリスト（:158-165）に `.comp-field__input--lg` を追加（宣言・値は既存のまま。新規トークン0）。基本規則（:47-62）より後ろで同じ specificity (0,1,0) のため後勝ち。
4. TextField.test.tsx を新設（既存出力の固定試験＋本体契約）、TextField.stories.tsx に本体の見本を追加。

変更しないもの: 利用ページ全件、ページ CSS、トークン定義、i18n、API/DB/backend、CI、依存、Select/Textarea。種類（variant）・textStyle・invalid・leadingInset・emptyDatePlaceholder は利用側の実測後の便（AY-2 以降、type・用途ごとに分割）で設計する。

受入:

| 基準 | 検証方法 |
|---|---|
| 既存 TextField の出力が不変 | 実装前の現行コードで TextField（label・required・helperText・error・size sm/lg・fullWidth・className・type 各種・value/onChange 等）の innerHTML を固定する試験を先に書いて通し、置換後も期待値を変えずに通る |
| 裸の部品が1要素だけ返す | container 直下が input 1つ、class が md/sm/lg で期待どおり、className が末尾 |
| ref 転送 | オブジェクト ref と関数 ref が HTMLInputElement 本体を受け取り、getBoundingClientRect が呼べる |
| 属性・イベントの透過と未補完 | type/value/onChange/onKeyDown/onBlur/placeholder/maxLength/min/max/step/disabled/readOnly/required/aria-label/data-testid/id/autoComplete が同要素に届く。未指定の type/placeholder/id は属性として現れない |
| 寸法が既存金型と一致 | Chromium 実測で TextFieldControl sm/md/lg と ラベル付き TextField sm/md/lg の input の computed style が通常・focus・disabled で一致（幅1280・375）。例外は実測で原因を確認した2点のみ: ①幅375の sm は、モバイルのタッチ領域規則（FormField.css の @media (max-width: 767px) `.comp-field__input` min-height: var(--comp-input-height-mobile)、WCAG 2.5.5）が (0,1,0) の `.comp-field__input--sm` より後ろにあるため裸の本体は 44px になる。本番の SelectControl も同じ構造（`.comp-select__control--sm` (0,1,0) と同 @media の `.comp-select__control`）で裸の sm は 44px のため、裸の部品どうしの挙動をそろえ、詳細度は上げない（設計者判断 2026-10-09）。ラベル付き TextField の sm は `.comp-field--sm .comp-field__input` (0,2,0) がモバイル規則に勝つ既存挙動のまま。②幅1280の md の min-height の計算値 auto/0px は、ラベル付きの input が flex 子であることによる表示上の差で height は一致 |
| 品質 | tsc、eslint、check:all、test:coverage（maxWorkers=1）、build、build-storybook |

Architect 自己審査（AY-1）: APPROVE（§AX AX-1 と同型、既存220利用の DOM 不変を試験で固定、配線・データ不変、新規トークン0）。AY-2 以降は見た目が変わるため対象外（REVISE: 実測と前後表、PO 確認待ち）。同一AI（Opus）の自己審査であり独立第二者レビューではない。外部事例: 既存金型の型の踏襲のため不要。

維持の仕組み: 守り手は TextField.test.tsx（本便新設）、外観一致スクリプト（evidence）、既存 frontend-check・design-token-guard・ui-governance。守っていないもの: ページ側の生 input 448（AY-2 以降で移管）。切戻し: 本PRの merge commit を revert（DB 影響なし）。


#### AY-1 結果と AY-2 追補（2026-10-09）

AY-1: PR #4063 merge 08f59418c772fab0bed6137e818d5e87de5c91f2（2026-10-09T03:41:02Z、必須15/15成功）、Deploy 37880393776 success（headSha 08f59418、03:41:05Z〜03:43:34Z）。本番 CSS index-D3AhIMnh.css に `.comp-field__input--sm` 1・`--lg` 1。app 200、/api/health 200。GO 原文は PO 本人の「GO #4063」。

AY-2 の方針（PO 回答 2026-10-09「y」。設計者の提示案: 一般フォームは標準の見た目、見た目に意図がある欄（カルテ・検索バー・送信欄など）は現在の見た目を金型の種類として登録して保持、商品編集は保留）。

現在地（origin/main 08f59418c、証跡は本便で保存する evidence-20260910/ay2-inventory.json、ay2-applied-css.json、ay2-groups.{md,json}、ay2-baseline.{cjs,json,md}、ay2-intent.{md,json}、ay2-test-refs.md、ay2-handlers.md、ay2-eslint.md、ay2-hold.txt）: ページ側の生 text 系 input 360。実際に当たる CSS 規則の集合（静的解決、祖先未確定の規則は別掲）で 47 グループ。主なもの: G01 `.form-group input` 136、G02 規則なし（ブラウザ既定）61（登録画面 41 は CSS 定義の無い class `input`）、G03/G05 `.form-row input` 48、G04/G38/G39 カルテ `.right-panel-field` 24、G06 商品編集 14、G07 商品マスタドロワー 7、G08 `.schedule-input` 6、G11 ログイン `.login-card .form-group input` 3、G15 `.db-weekly-composer-input` 2、G32 受信箱検索 `.search-input-field` 1、他は inline style 主体の 1〜6 件の組。

分け方（原因切り分けのため複数便。各便で前後表または差分0の実測と PO の GO）:

| 便 | 内容 | 見た目 |
|---|---|---|
| AY-2a | 種類 karte・search・schedule・composer を TextFieldControl に登録し、該当 33 件（G04 22・G38 1・G39 1・G32 1・G08 6・G15 2）を移管 | 変化0（実測で差分0を判定） |
| AY-2b 以降 | 一般（G01・G03・G05 のフォーム、G02 等のブラウザ既定、inline style の組）を領域ごとに標準へ。ログイン（G11）は `.form-group input` の撤去と同じ便で種類として登録（祖先規則 `.login-card .form-group input` (0,2,1) が種類 (0,2,0) より強く、撤去前は移管の効果が無いため） | 変化あり（前後表） |
| 保留 | 保留なし（商品編集 14 は AY-2z で種類 product-edit へ移管。ProductMasterDrawer.tsx 7 と SourceRawPane.tsx 1 は AY-2y で i18n 化と同時に移管済み） | 不変 |

報酬（CommissionPanel.tsx）の保留は select 1件（§AW、表の overflow）だけで、同ファイルに生 input は無い（ay2-hold.txt）。一行入力では報酬関連の保留を設けない。

AY-2a の根拠（ay2-intent.md）:
- karte: 専用トークン --karte-field-*（tokens.css:314-324）、CSS コメント「見本 .fbox」、見本 docs/adr/karte_reference.html。select・textarea の karte 種類（§AW・§AX）と同じ見本。G38 は日付の空表示を隠す `karte-field-empty`（InboxPage.css の `input[type="date"].karte-field-empty:not(:focus)::-webkit-datetime-edit`）を条件付きで持つ。G39 は `sales-form-other-input` を併せ持つ。
- search: components.css:62 のコメント「Search Input Field (Single Source of Truth) … すべてのページでこのクラスを使う」、専用トークン --search-focus-glow、PR #661。
- schedule・composer: PO 提示案の「予定の入力欄」「ダッシュボードの入力欄」（§AX の textarea 種類と同じ画面）。

AY-2a 変更契約:
1. TextField.tsx: `TextFieldVariant = "standard" | "karte" | "search" | "schedule" | "composer"`。TextFieldControl に `variant?`（既定 standard）。standard 以外は size を受けない型（§AX と同形）。class 順は `comp-field__input`、size 修飾、`comp-input--${variant}`、className。ラベル付き TextField は種類を受けず出力不変。
2. FormField.css: 種類ごとに `.comp-field__input.comp-input--<種類>`（0,2,0）と `:focus`/`::placeholder`/`:disabled`（必要なもの）を追加。宣言は旧ページ規則を写し、金型の基本規則が与える宣言は変更前の実測値に戻す打ち消しを置く（既存トークンと CSS キーワードのみ）。モバイル幅のタッチ領域規則（@media (max-width: 767px) の `.comp-field__input` min-height）は (0,1,0) のため種類 (0,2,0) が min-height を持てば種類が勝つ。旧ページの入力はこの規則の対象外だったため、種類は変更前の実測の min-height を明示する（幅375でも差分0を実測で判定）。
3. ページ: 33 件を `<TextFieldControl variant=...>` に置換（開始タグと自己終了、className、import のみ。type/value/onChange/onBlur/onKeyDown/ref/placeholder/disabled/min/max/step 等は逐語保持）。className: 種類の外観 class（right-panel-field、search-input-field、schedule-input、db-weekly-composer-input）は外す。配置・状態・試験参照の class（inbox-search-input の配置宣言、karte-field-empty、sales-form-other-input 等）は、規則の宣言が配置/状態か外観かを実物で分類し、外観宣言は種類へ移し、配置/状態の宣言だけ残す（分類表を evidence に保存）。試験・コードが参照する class は残す（grep で確認）。
4. ページ CSS: 移管後に利用0となる規則だけ削除。`.right-panel-field` は a1・button1 が使うため本体を保持（input 専用の宣言が無いことを確認）。`.search-input-field` は他の利用（TextField の className・他要素）を grep し、利用0なら削除、残る利用があれば保持。`.schedule-input` と `.db-weekly-composer-input` は利用0になれば削除。
5. 変更しないもの: 残る 327 件（保留 22 を含む）、components.css の `.form-group input` 系、company-forms.css、トークン定義、i18n、API/DB/backend、CI、依存。

AY-2a 受入:

| 基準 | 検証方法 |
|---|---|
| 33 件の見た目が不変 | ay2-baseline と同じ方式で、33 件の実 DOM 相当（祖先 class・type・属性込み）の computed style を変更前と変更後で比較し、幅1280・375 × 通常・focus・disabled（属性があるもの）で差分0。項目に transition・placeholder 色・cursor・opacity・height・min-height を含める。G38 は空値の日付表示（::-webkit-datetime-edit の color/visibility 等）も比較 |
| 細枠・見本の描画 | karte 1 件と search 1 件の DPR2 スクリーンショットを変更前後で比較し差分0 |
| 非外観属性が不変 | AST 照合（タグ名・className・variant・import 以外の差分0） |
| 既存 TextField の出力不変 | TextField.test.tsx の固定試験 11 件が期待値を変えずに成功 |
| 種類の契約 | 試験: 各種類の class、standard 以外で size が型エラー、ref・onKeyDown が種類でも透過 |
| 削除は利用0の規則だけ | 削除前に各 class の全利用を grep で列挙 |
| pre-commit を通る | 変更する .tsx の eslint 警告0を事前に確認（ay2-eslint.md で対象ファイルは警告0） |
| 品質 | tsc、eslint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI の Karte Visual Gate |

Architect 自己審査（AY-2a）: APPROVE（PO 提示案と証跡のある4種類、外観は実測で差分0を判定、配置・試験参照 class は保持、配線・データ不変）。AY-2b 以降は REVISE（各便の前後表と PO 確認待ち）。同一AI（Opus）の自己審査であり独立第二者レビューではない。外部事例: 既存金型の型（§AW・§AX の種類）の踏襲のため不要。

維持の仕組み: 守り手は TextField.test.tsx、ay2a 外観一致・AST 照合スクリプト（evidence）、CI の Karte Visual Gate・frontend-check・design-token-guard・ui-governance。外観の正本は FormField.css の種類別規則のみ。守っていないもの: 未移管の 327 件（保留 22 を含む）。切戻し: 本PRの merge commit を revert（DB 影響なし）。


#### AY-2a 結果と AY-2b 追補（2026-10-09）

AY-2a: PR #4067 merge fb036a2388c2ac5bd53c0fc217c7c943efc54ff0（2026-10-09T07:09:44Z、必須15/15成功）、Deploy 37897451382 success（headSha fb036a23、07:09:47Z〜07:12:18Z）。本番 CSS index-DQT7U6Pg.css に comp-input--karte 3・search 3・schedule 1・composer 2、`.search-input-field`・`.schedule-input`・`.db-weekly-composer-input` 0。app 200、/api/health 200。GO 原文は PO 本人の「GO #4067」。作業記録: 実装担当が自作の一時ファイル（sed の .bak）1個を rm -f で削除（カード違反、製品・証跡への影響なし、自己申告）。

AY-2b 対象（origin/main fb036a238、証跡 evidence-20260910/ay2b-members.json、ay2b-rule-users.md、ay2b-visual.{cjs,json,md}、ay2b-unresolved-trace.md、ay2b-nontext-keep.{cjs,json}、ay2b-eslint.md、ay2b-test-refs.md）: `.form-group input`（components.css:19/30）と `.login-card .form-group input`（pages-layout.css:246/255）が実際に当たる text 系の生 input 143（G01 136、G28〜31 4、ログイン G11 3）。ファイルの静的解決で祖先が確定しなかった 28（text 系 18・非 text 10）は描画元を全件たどり、いずれも `.form-group`/`.login-card` の下に無いことを確認（うち 21 は試験からしか参照されない、または参照0のコード。ay2b-unresolved-trace.md）。本便の対象外。

規則の扱い:
- `.form-group input` と `:focus` は型の指定が無く、非 text の input（checkbox 4・radio 2・range 1・file 2）にも当たっている。外すと checkbox の操作域が行幅から 13px に縮む等の変化が出るため、Checkbox/Radio 等の金型（§AV の後続便）まで現状を保つよう、選択子を `[type="checkbox"]`・`[type="radio"]`・`[type="range"]`・`[type="file"]` に絞った同じ宣言の規則へ置き換える（同位置。実測 102 条件で差分0）。
- ログインは見た目に意図がある欄として種類 login を登録する。根拠: pages-layout.css:245 のコメント「Meta 風ログインフォーム — 入力欄（.login-card スコープ限定）」、同:193「Login (ADR-030: アプリ本体デザインと整合)」、導入 021e6b261「fix: meta-style login form inputs」。ADR-030 のファイルは存在せず ADR-033 からの参照のみ（事実として記録）。旧規則 (0,2,1) は種類 (0,2,0) より強いため同じ便で撤去する。宣言は実測で差分0となる組（候補B、ay2b-visual.md）。
- 保留の商品編集 14 は独立規則 `.product-edit-form .form-group input:not([type="checkbox"]):not([type="radio"])`（width・padding・radius・font-size・color・background・box-sizing）と `:focus`（outline none・box-shadow）で現状を保つ（実測で 14/14 差分0、幅1280・375）。

移管規則（PO 方針「一般フォームは標準」）:
- 140 件（G01・G28〜31）を TextFieldControl（standard・md）へ、ログイン 3 件を `variant="login"` へ。type・value・onChange・onKeyDown・onFocus・ref・placeholder・min/max/step・disabled・required・aria・data-testid・id・autoComplete は逐語保持。
- className: CSS 定義の無い `input` 等は外す（試験・コード参照0を grep で確認）。
- inline style: 配置（width・min-width・flex）は残し、外観（padding 等）は外す（G28 InventoryPicker.tsx の padding はこの規則で外れ、標準の余白になる。前後表に記載）。

変わる見た目（実測、Chromium 147・light。全表は ay2b-visual.md）:

| 対象 | 主な変化（変更前 → 変更後） |
|---|---|
| フォーム内の一行入力 140 | 角丸 4→6px、書体 Arial（または等幅）→アプリ書体、行の高さ normal→21.6px、高さ 34→39.6px（幅375では金型のタッチ領域規則で 44px） |
| 入力できない状態のもの 4 | 背景 白→rgb(226,232,240)、不透明度 1→0.5、カーソル 禁止 |
| 既存金型 TextField のうち `.form-group` 内 99 | 角丸 4→6px のみ（旧規則が金型の外観を上書きしていたため） |
| 在庫選択欄（InventoryPicker）1 | 上記に加え inline の余白 6/8px → 標準の 8/12px |
| ログイン 3 | 変化なし（種類 login） |
| 保留 商品編集 14 | 変化なし |
| checkbox・radio・range・file 9 | 変化なし（絞り込んだ規則で保持） |

受入:

| 基準 | 検証方法 |
|---|---|
| 143 件の非外観属性が不変 | AST 照合（タグ名・className・style の外観宣言・variant・import 以外の差分0） |
| 実装後の見た目が事前提示どおり | 実装後のコードで ay2b-visual を再実測し、事前の after と一致（InventoryPicker は padding 変更を反映） |
| 変化なしの対象が不変 | ログイン 3・商品編集 14・非 text 9 の前後差分0（幅1280・375、通常・focus・disabled） |
| 既存 TextField の変化が角丸だけ | `.form-group` 内の既存 TextField 代表で、角丸以外の差分0 |
| pre-commit を通る | 対象 .tsx の eslint 警告0（ay2b-eslint.md で確定対象のファイルは警告0） |
| 新規トークン 0・直書き 0 | check:all、ui-governance、design-token-guard |
| 品質 | tsc、eslint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI |

Architect 自己審査（AY-2b）: APPROVE（PO 方針どおり標準へ、意図の証跡があるログインは種類で保持、保留と非 text は実測で不変、配線・データ不変）。同一AI（Opus）の自己審査であり独立第二者レビューではない。

維持の仕組み: 守り手は TextField.test.tsx、ay2b-visual・ay2b-ast-check（evidence）、CI の frontend-check・design-token-guard・ui-governance。守っていないもの: 残る生 text 系 input（`.form-row` 系、規則なし・inline 系、保留）と、非 text 用に残した絞り込み規則（Checkbox 等の金型便で撤去）。切戻し: 本PRの merge commit を revert（DB 影響なし）。

#### AY-2b 実装結果（2026-10-09）

- 置換: 143 件（G01 136・G28〜31 4・ログイン 3）が全件 TextFieldControl。AST 照合（ay2b-ast-check.cjs after）は 174 要素・対象 143・差分 0（外観 inline の除去は InventoryPicker.tsx:217 の `padding` 1 件のみで設計どおり）。再計測（ay0-input-inventory.cjs、TSX 277、構文エラー 0）でページ側の生 text 系 input は 327→184。
- 外観再実測（ay2b-visual.cjs after-real、Chromium 147、幅 1280・375）: (1) text 系 140 は事前予測 after と差 0（280 測定）、(2) ログイン 3 は変更前と差 0（6 測定）、(3) 商品編集 14 は差 0（28 測定）、(5) `.form-group` 内の既存 TextField 代表 12 は角丸以外の差 0。
- 非 text input の実装後実測（nontext-after、追補2026-10-09）: 絞り込み規則は詳細度が (0,1,1)→(0,2,1)（:focus は (0,2,1)→(0,3,1)）に上がるため、競合しうる規則を全 CSS から列挙した（ay2b-nontext-competing-rules.md、範囲内 23 規則）。JSX の字面と部品の再帰たどり（ay2b-nontext-ancestry.md、ay2b-nontext-reach.md）で、競合クラスと .form-group が同じ input の祖先に並ぶ実在の組み合わせは RolesPage.tsx の `.color-swatch`（radio 2 件）だけ、.form-group の内側に部品経由で到達する 20 ファイルに競合クラスと非 text input は 0 件。実測は origin/main 92db2c38b と PR HEAD の全 CSS 68 ファイルを、18 通りの読み込み順 × 幅 1280・375 × normal・focus で比較（8136 比較、594 項目）。実在の 9 件（A）は差 0。仮想の組み合わせ 104 要素（B）で差が出たのは `.form-group` と `.toggle-switch`／`.inbox-toggle`／`.topbar-search` が同じ input の祖先に並ぶ場合だけで（旧 (0,1,1) の `.toggle-switch input {opacity:0; width:0; height:0}` 等が新 (0,2,1) に負ける）、実在はしない。将来 `.form-group` の内側にこれらの部品を置くと見た目が変わる点を記録する。検出力は、after の規則を意図的に変えると差が出ることで確認。
- 限界（事実）: (5) の既存 TextField 代表 12 は ay2b-visual.json の moldUsers 6 代表から入力を再構成（祖先は先頭 5 段まで、詳細は ay2b-after-check.md の注）。非 text の ay2b-visual (4) は未使用で、上の nontext-after が代替。
- 品質（frontend）: tsc 0、lint 0、check:all 0、build 0、build-storybook 0。単体試験は coverage 付き 1 回目で 1 件が 5000ms のタイムアウト（RoleKnowledgeButtonMigration.test.tsx、他の測定と同時実行の負荷下。単独実行は 19/19 成功）。負荷なしの全件再実行（coverage 付き、maxWorkers=1）は 74 ファイル・955 件すべて成功（終了コード 0）。

#### AY-2b 本番反映（2026-10-09 記録）

AY-2b: PR #4078 merge 468d49eddad56800ce305e4d41ac7ea221b27be3（2026-10-09T11:23:27Z、必須15/15成功）、Deploy 37923425874 success（headSha 468d49edd、11:23:30Z〜11:25:58Z）。本番 CSS index-DCunA6lC.css に `comp-input--login` 2・`.form-group input[type=checkbox]` 2、`.login-card .form-group input` 0・`.form-group input{` 0・`.form-group input:focus` 0。app 200、/api/health 200。GO: POの委任に基づくClaude Opus発行（ADR-1003、PR本文の GO記録）。Reviewer APPROVE（LOW 3: CarrierCredentialForm.tsx:95/:121 の ui-allow 残置、商品編集保持規則の試験なし、非 text 絞り込み規則の詳細度上昇＝実在0件）。

#### AY-2c `.form-row` の一行入力の標準化（2026-10-09）

mode: handoff。§AY 追補の便分割「AY-2b 以降」の第2便。PO 方針回答（2026-10-09「y」: 一般フォームは標準の見た目）の範囲内。PO 原文（2026-10-09、本セッション）「次を進める」「確立したなら進める」「PRマージ、デプロイまで完走させてくれ」。GO は ADR-1003 の委任に基づく Claude Opus 発行。POのGO原文は創作しない。

現在地（origin/main c6c4fdc5118425c9aee8e70f292b1dde013864ac、証跡は本便で evidence-20260910/ に保存する ay2c-*）:
- ページ側の生 text 系 input 184（ay0-input-inventory.cjs、TSX 277、構文エラー0）。
- 規則（frontend/src/company-forms.css）:
  - :100 `.form-grid > .form-row input:not([type="checkbox"]):not([type="radio"])` (0,4,1) と :147-148 `.modal-content(-wide) .form-row input:not(..):not(..)` (0,4,1)。宣言は同じ: padding var(--space-2) var(--space-3)、border 1px solid var(--border-strong)、radius var(--radius-md)、font-size var(--font-base)、background var(--bg-surface)、color var(--text-primary)、width 100%、box-sizing border-box、font-family inherit。
  - :113 `.form-grid > .form-row input:focus` (0,3,1) と :163-164 `.modal-content(-wide) .form-row input:focus` (0,3,1)。宣言は outline none、border-color var(--accent)、box-shadow var(--focus-ring-shadow)。金型の focus（FormField.css:95、0,2,0）と同じ値。
  - 現行の不具合（実測）: 基本規則 (0,4,1) が focus 規則 (0,3,1) より強いため、focus 時の枠色が accent に変わらずリングだけ出ている。
- 金型標準（FormField.css:47-62）との差: 枠色 --border-strong(#cbd5e0)→--border(#e2e8f0)、line-height 未指定→1.5、transition、disabled 規則、幅767px以下の min-height 44px。padding・角丸・文字・色・幅・書体は同値。
- 対象: 生 text 系 49 件（ay2c-targets.tsv。CompaniesPage.tsx 24、CompanyBasicTab.tsx 11、ContactsPage.tsx 8、CompanyDiscordTab.tsx 4、CompanyChannelsTab.tsx 1、MergeLeadModal.tsx 1）。type は省略44・email2・number2・text1。className・style・ui-allow・ref・onKeyDown は0。disabled（動的）16。祖先未確定0（部品経由の再帰たどり済み）。保留ファイル該当0。6 ファイルの eslint 警告0。
- 同じ規則に当たる他の要素: checkbox 5 件（ContactChannelForm.tsx:227、CompanyAddressModal.tsx:147、CompanyContactsTab.tsx:206、CompanyDiscordTab.tsx:42、ContactsPage.tsx:332。基本規則は :not で除外、focus 規則だけ当たる）。既存金型 TextField 13 件（MergeCompanyModal.tsx:158、CompanyAddressModal.tsx:96〜142 の12件。基本規則 (0,4,1) に上書きされて枠色が --border-strong）。range・file・color・radio は0。
- 試験: `.form-row`/`.form-grid` の class を参照する試験0。tests-e2e/ui-companies-edit-modal-i18n.spec.ts:97（`.modal-content-wide` 内の input first）と PageFormButtonMigration.test.tsx:28（label の親から input を探す）は DOM 構造依存で、移管後も構造は同じ。

代替案と選択:
- 案1 基本規則に `:not(.comp-field__input)` を足して残す: 移管後に当たる生 input が0になるため残す意味が無く、詳細度がさらに上がる。不採用。
- 案2（採用）基本規則 :100 と :147-148 を削除し、focus 規則 :113 と :163-164 は残す: 生 text 系49件を金型へ移すと基本規則が当たる生 input は0（checkbox は :not で元から除外）。focus 規則は checkbox 5 件のフォーカス表示（リング）を保ち、金型に当たっても金型の focus と同じ値のため金型の見た目を変えない。

AY-2c 変更契約:
1. frontend/src/company-forms.css: :100 の規則（`.form-grid > .form-row input:not([type="checkbox"]):not([type="radio"])` の宣言ブロック全体）と :147-148 の規則（`.modal-content .form-row input:not(..)…, .modal-content-wide .form-row input:not(..)…` の宣言ブロック全体）を削除。:113 と :163-164 の focus 規則は残し、直前にコメント「一行入力は金型（FormField.css）が正本。この focus 規則は .form-row 内の checkbox のフォーカス表示を保つために残す（§AY AY-2c）」を置く。それ以外の行は変更しない。
2. ページ: ay2c-targets.tsv の49件の `<input` を `<TextFieldControl`（standard・size 指定なし）に置換（自己終了の形を保つ）。type・value・onChange・disabled・required・placeholder・name・min・max・step・autoComplete 等の属性は逐語保持。import に `TextFieldControl` を追加。
3. 整理（コメントのみ）: CarrierCredentialForm.tsx:95 と :121 の ui-allow コメント2行を削除（AY-2b で対象が金型になり、理由が実態と合わなくなったため。Reviewer LOW L1）。
4. design.md: 本節（AY-2b 本番反映を含む）と実装結果を追記。
5. 変更しないもの: FormField.css・tokens.css・TextField.tsx、既存 TextField 利用、checkbox 5 件、company-forms.css の他の規則、保留ファイル、i18n、API/DB/backend、CI、依存、e2e。

前後表（実測。ay2c-visual.md。Chromium 147、幅1280・375、light）:

| 対象 | 変わる項目（これ以外は差分0） |
|---|---|
| 移管 49 件 | 枠色 #cbd5e0→#e2e8f0（少し薄い灰）、フォーカス時の枠色 #cbd5e0→#1e3a8a（focus の色が本来どおり出る）、line-height normal→21.6px、高さ 35→39.6px（幅375では 44px）、transition、disabled 16件は背景 白→#e2e8f0・不透明度 1→0.5・カーソル禁止 |
| 既存 TextField 13 件 | 枠色（通常・disabled #cbd5e0→#e2e8f0、focus→#1e3a8a）、disabled の背景 |
| checkbox 5 件 | 変化0（focus 規則を残すため。案2での実測で判定） |

受入:

| 基準 | 検証方法 |
|---|---|
| 変化は前後表の項目だけ | 実装後のコードの実 CSS で ay2c-visual を再実測（before は origin/main c6c4fdc51）。移管・既存 TextField は表の項目以外差分0。checkbox 5 件（C1〜C3 の代表と5件全件）は normal・focus・disabled 全項目差分0 |
| 非外観属性が不変 | AST 照合で49件のタグ名・import 以外の差分0 |
| 置換漏れ0 | 再計測でページ側の生 text 系 184→135、`.form-row` 祖先の生 text 系 0 |
| 削除は当たる生 input 0 の規則だけ | 削除前に :100・:147 が当たる要素を再列挙し、移管対象49件以外の生 input が0であること |
| 既存 TextField の出力不変 | TextField.test.tsx 成功 |
| 品質 | tsc、eslint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI 必須全成功 |
| 本番 | Deploy 成功、本番 CSS に `.form-grid>.form-row input:not(` 0 件・`.form-row input:focus` 残存、app 200・/api/health 200 |

Architect 自己審査（AY-2c）: APPROVE。根拠: 対象49件・副作用の既存金型13件・不変の checkbox 5件を file:line で確定、祖先未確定0、見た目の変化は PO 方針（一般フォームは標準）の範囲で前後表に限定し実測で判定、focus 規則を残して checkbox を不変に保つ、削除規則は移管後に当たる生 input 0、配線・データ・トークン不変、新規トークン0。同一AI（Opus）の自己審査であり独立第二者レビューではない。外部事例: 既存金型の型（AY-2a・AY-2b）の踏襲のため不要。dark テーマは未測定（トークンのライト/ダーク同値は tokens.css で確認できる範囲のみ）。

維持の仕組み: 守り手は TextField.test.tsx、ui-governance、design-token-guard、frontend-check、ay2c 実測・AST 照合スクリプト（evidence）。外観の正本は FormField.css。守っていないもの: 残る生 text 系 135（保留 22 を含む）、`.form-row input:focus` 規則（checkbox の金型便で撤去）。切戻し: 本PRの merge commit を revert（DB 影響なし）。

次便: AY-2d 規則なし・inline の組（登録画面 41 件の CSS 定義の無い class `input` を含む、領域ごと）。

#### AY-2c 実装結果

実測判定（evidence-20260910/ay2c-visual-after.md、実装後の実 CSS、Chromium 147、幅1280・375、light）: PASS。移管 T1〜T7 と既存 TextField M1・M2 は前後表の項目以外の差分 0。checkbox C1〜C5（5 件全件の祖先連鎖）は normal・focus・disabled 全項目で差分 0。事前模擬との差は、模擬が focus 規則まで除去していたため（実装は focus 規則を残す）。

件数:
- 置換 49 件（CompaniesPage 24、CompanyBasicTab 11、ContactsPage 8、CompanyDiscordTab 4、CompanyChannelsTab 1、MergeLeadModal 1）。AST 照合（ay2c-ast-check.md）: タグ名・import 以外の差分 0。
- 削除前の再列挙（ay2c-rule-users.md）: :100・:147-148 が当たる生 input は 49 件のみ（checkbox 5 件は :not で除外）。
- 再計測（ay2c-inv-after.md）: ページ側の生 text 系 184→135、`.form-row` 祖先の生 text 系 0。
- ui-allow コメント 2 行削除（CarrierCredentialForm.tsx）。

コマンド結果（frontend、worktree。生成物は generate:icon-sizes・generate:api-types 後、git 管理外）:
- `npx tsc --noEmit`: 終了 0
- `npm run lint`: 終了 0（0 error、139 warning は既存、変更 8 ファイルの warning 0）
- `npm run check:all`: 終了 0
- `vitest run --config vitest.unit.config.ts --project unit --coverage --maxWorkers=1`: 終了 0、963 件成功
- `npm run build`: 終了 0
- `npm run build-storybook`: 終了 0

限界: dark テーマ未測定、fixture は祖先連鎖の近似。切戻し: 本PRの merge commit を revert。

#### AY-2c 本番反映（2026-10-09 記録）

AY-2c: PR #4081 merge afa02b990cb9b371a5cadc1ab4ba881c88e6bf3a（2026-10-09T11:51:01Z、必須15/15成功）、Deploy 37926270574 success（headSha afa02b990、11:51:04Z〜11:53:39Z）。本番 CSS index-BJW2PBHr.css に `form-row input:not(` 0 件、`.form-row input:focus` 3（残置した focus 規則）。app 200、/api/health 200。GO: POの委任に基づくClaude Opus発行（ADR-1003、PR本文の GO記録）。Reviewer APPROVE（LOW 2: 残置 focus 規則が error 状態の金型の focus 枠色を accent にする＝該当利用0件、コメント文言）。

#### AY-2d 登録画面の一行入力の標準化（2026-10-09）

mode: handoff。§AY 追補の便分割「AY-2b 以降」のうち「G02 等のブラウザ既定 → 標準」の第1便（領域: 登録画面）。PO 方針回答（2026-10-09「y」: 一般フォームは標準の見た目）の範囲内。PO 原文（2026-10-09、本セッション）「次を進める」。GO は ADR-1003 の委任に基づく Claude Opus 発行。POのGO原文は創作しない。

現在地（origin/main 70f607abf、frontend は f0d710185 と差分0。証跡は本便で evidence-20260910/ に保存する ay2d-*）:
- ページ側の生 text 系 input 135（ay0-input-inventory.cjs）。当たる規則の集合で32グループ（ay2d-groups.md、全件 ay2d-rows.tsv）。保留22（ProductEditPage 14・ProductMasterDrawer 7・SourceRawPane 1。AY-2y で後2者を移管し、残りは14）を除く113のうち、規則なし104・規則あり9。領域別は登録画面45、super-admin 17、請求書作成7、見積作成7、在庫6、他（ay2d-areas.md）。
- 登録画面 45 件（frontend/src/pages/register/ の RegisterPage.tsx・RegisterAddressPage.tsx・RegisterChangeBillingPage.tsx・CountryCombobox.tsx）: 全件 className="input"。`.input` を含む CSS 規則は全 CSS で0件、pages/register に CSS ファイル・CSS import は0（ay2d-register-css-grep.txt）。見た目の出所は `*` リセット（index.css:419: margin 0・padding 0・box-sizing border-box）とブラウザ既定だけ。tel 4件だけ inline style `{ flex: 1 }`（配置。電話の国番号と並ぶ行）。disabled・ref・onKeyDown・ui-allow は0。eslint 警告0。
- 実測（ay2d-visual.md、fixture）: 現状はブラウザ既定の素の入力（padding 0、枠 2px inset、角 0、Arial 13.33px、高さ約19px、幅は内容なり約149px、focus はブラウザの outline）。標準にすると padding 8px 12px、枠 1px solid var(--border)、角 6px、アプリ書体 14.4px、高さ約40px（幅375で44px）、幅は親の100%、focus は accent 枠＋リング。
- 試験: class `input` を参照する試験0。tests-e2e/register-form-ux.spec.ts は label 内の input と `input[type=email|tel]` で探す（class・style 非依存）。

選択: 領域ごとに分ける方針（§AY 追補）に従い、件数が最大で、規則・直書き inline が無く、見た目が明らかに未整備（ブラウザ既定）の登録画面を本便とする。super-admin・請求書・見積・在庫などの inline style 混在の組（直書き px を含む G08・G19〜G24・G29〜G32 等）は、配置と外観の仕分けが要るため次便以降。

AY-2d 変更契約:
1. ページ: 登録画面の45件（ay2d-register-targets.tsv）の `<input` を `<TextFieldControl`（standard・size 指定なし）に置換（自己終了の形を保つ）。`className="input"` は外す（CSS 定義0・参照0）。tel 4件の `style={{ flex: 1 }}` は配置のため残す。type・id・name・value・onChange・required・placeholder・autoComplete・pattern・maxLength 等は逐語保持。import に `TextFieldControl` を追加（pages/register/CountryCombobox.tsx は相対パスに注意）。
2. CSS・トークン・金型本体の変更なし。
3. design.md: 本節（AY-2c 本番反映を含む）と実装結果を追記。
4. 変更しないもの: 登録画面の select・textarea・checkbox など input 以外と非 text の input、他領域の生 input（90件、保留22を含む）、FormField.css・tokens.css・TextField.tsx、i18n、API/DB/backend、CI、依存、e2e。

前後表（実測。ay2d-visual.md と実画面スクリーンショット）:

| 対象 | 変わる項目 |
|---|---|
| 登録画面 45 件 | 素の入力欄（枠 2px のくぼみ・余白なし・角なし・小さい文字・高さ約19px・内容幅）→ 標準の入力欄（枠 1px の薄い灰・余白 8px/12px・角 6px・アプリ書体 14.4px・高さ約40px（幅375で44px）・横幅いっぱい・focus は濃い青の枠とリング） |
| その他 | 変化0 |

受入:

| 基準 | 検証方法 |
|---|---|
| 実画面で崩れが無い | 変更前後のアプリ（vite build→preview、ログイン不要の登録画面3種）を Chromium で幅1280・375 の全画面スクリーンショット（DPR2）。入力欄が横にはみ出さない（document.scrollWidth ≦ clientWidth）、要素の重なり0（入力欄の bounding box どうし・ラベルとの重なりを計測）、tel 行は国番号と電話欄が1行に並ぶ。画像は PR に添付し、設計者が目視確認 |
| 外観が前後表どおり | 実画面で45件の computed style を変更前後で採取し、前後表の項目以外（色 text-primary・背景 bg-surface 等）に想定外の差が無い |
| 非外観属性が不変 | AST 照合で45件のタグ名・className 削除・import 以外の差分0 |
| 置換漏れ0 | 再計測で pages/register の生 text 系 0、ページ側の生 text 系 135→90 |
| 試験 | register-form-ux.spec.ts のセレクタが移管後 DOM に一致（構造確認）。frontend 単体試験全件成功 |
| 品質 | generate:icon-sizes・generate:api-types の後 tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI 必須全成功 |
| 本番 | Deploy 成功、本番の登録画面（/register）が 200、app 200・/api/health 200 |

Architect 自己審査（AY-2d）: APPROVE（条件: 実画面の崩れ0を実装後に確認）。根拠: 対象45件を file:line で確定、CSS 規則0・試験の class 依存0、変化は PO 方針（一般フォームは標準）の範囲、配置の inline（flex:1）は保持、配線・データ・トークン不変、新規トークン0。同一AI（Opus）の自己審査であり独立第二者レビューではない。外部事例: 既存金型の踏襲のため不要。dark テーマは未測定。

維持の仕組み: 守り手は TextField.test.tsx、ui-governance、design-token-guard、frontend-check、ay2d 実測・AST 照合・スクリーンショット（evidence）。外観の正本は FormField.css。守っていないもの: 残る生 text 系 90（保留22を含む）。切戻し: 本PRの merge commit を revert（DB 影響なし）。

次便: AY-2e super-admin 等の規則なし・inline の組（配置と外観の仕分け、直書き px の除去）。

#### AY-2d 実装結果

実装: 登録画面の生 text 系 input 45 件（RegisterPage 23・RegisterAddressPage 11・RegisterChangeBillingPage 10・CountryCombobox 1）を `<TextFieldControl`（standard）へ置換し `className="input"` を削除。tel 4 件の `style={{ flex: 1 }}` は保持。import 4 行追加。CSS・トークン・金型本体・i18n の変更なし。置換は AST スクリプト（evidence-20260910/ay2d-apply.cjs）。

実画面（evidence-20260910/ay2d-after-check.md、ay2d-screens/）: 登録画面3種 × 幅1280/375（DPR2、Chromium headless shell 1217、vite build→preview）。API は page.route で `/api/v1/public/register` を同一 JSON でモック、Firebase 初期化は VITE_FIREBASE_* ダミー値でビルド（before/after 同一）。/register は「別の配送先を登録」選択で全入力を表示。結果: document.scrollWidth = clientWidth（全6件）、入力欄どうしの重なり before 1〜2 → after 0（before の重なりは国番号欄 149px が親 140px を超えて tel 欄に 9px かかっていたもの）、ラベル文字との重なり 0、横はみ出し 0、tel 行は国番号欄と同一行。computed style の差は border（2px inset 灰 → 1px solid var(--border)）・角 6px・padding 8/12・font-size 13.33→14.4px・アプリ書体・line-height・color（黒 → text-primary）・height（約19 → 39.6、幅375で44）・width（内容幅149 → 100%、tel は flex:1 のまま・国番号欄は 140px）のみ。

AST 照合（ay2d-ast-check.md）: 45/45 PASS（タグ名・className="input" 削除・import 追加以外の差分0）。再計測（ay2d-inv-after.json）: ページ側の生 text 系 135 → 90、pages/register は 0。

品質: tsc 0、lint 0（警告139・errors 0・pages/register の警告0）、check:all 0、test:coverage --maxWorkers=1 0（74 files・963 tests 成功）、build 0、build-storybook 0。e2e register-form-ux.spec.ts は label/fieldset/`input[type=email]` で探し class・style 非依存。

限界: dark テーマ未測定。登録画面は 375 幅でページ余白が 0（既存。before も同じ x=0）で、入力欄が左右いっぱいに広がる。モック応答での採取であり実トークンでの送信は未確認。切戻し: 本PRの merge commit を revert。

#### AY-2d 本番反映（2026-10-09 記録）

AY-2d: PR #4087 merge 1245dbac66d581a9344f648fa081e999aee66c9b（2026-10-09T12:48:32Z、必須15/15成功）、Deploy 37932481186 success（headSha 1245dbac6、12:48:35Z〜12:51:09Z）。本番の JS（index と遅延読み込みの全チャンク）で `className:"input"` 0 件。/register 200、app 200、/api/health 200。GO: POの委任に基づくClaude Opus発行（ADR-1003）。Reviewer APPROVE（LOW 2）。PO 決定（2026-10-09）: スマホ幅の見た目（登録画面の幅375で左右余白0 等）は、別途スマホ版（レスポンシブ）を作るときに対応する。金型移管の便では扱わず既知として記録するだけにする。

#### AY-2e 規則なしの一行入力（画面に出るもの）の標準化（2026-10-09）

mode: handoff。§AY 追補「G02 等のブラウザ既定 → 標準」の第2便。PO 方針（一般フォームは標準の見た目）の範囲内。PO 原文（2026-10-09、本セッション）「次を進める」。GO は ADR-1003 の委任に基づく Claude Opus 発行。

現在地（origin/main 12fd0a35d、証跡は evidence-20260910/ay2e-*。調査 /tmp/CC報告ファイル/ssot-ay2e/）:
- ページ側の生 text 系 90（保留22）。規則なし・inline style なしの組（G01）の残り20件。
- うち13件は製品の画面から開けない（事実）: DexTab.tsx・TcgSeriesTab.tsx・LLMBudgetTab.tsx・ProductMastersTab.tsx（→ MasterListEditor.tsx）は試験以外から import されておらず、`/super-admin/masters` の Route も App.tsx に無い（App.tsx:341-361 は `/super-admin/masters/*/import` のみ）。ItemComparison.tsx:29 は `!readOnly` のときだけ描画され、唯一の呼び出し SupplierDetailView.tsx:116 は readOnly={true}。これらは本便の対象外（扱いは PO 判断事項として別に記録）。
- 画面に出る6件（5ファイル）。全件 CSS 規則0（className の `input`・`w-full`・`qty-input`・`manual-record-datetime`・`channel-masters-add-form` 等はどれも CSS 定義0）。現状はブラウザ既定（約149×19px・余白0・枠 2px のくぼみ）。eslint 警告0。
  | # | file:line | type | 置き場所（事実） |
  |---|---|---|---|
  | 1 | pages/admin/DiscordAnnouncePage.tsx:81 | text | 単独の行。className="input w-full"（CSS 0） |
  | 2 | pages/inbox/ManualRecordSection.tsx:148 | datetime-local | label と並ぶ行。同じ欄の他の行は金型（TextareaControl 等）でラベルの下に入力 |
  | 3, 4 | pages/admin/ChannelMastersPage.tsx:115, :123 | text | 見出し h3 の下で、入力2つと「追加」ボタンが内容幅で横に並ぶ |
  | 5 | pages/commission-settings/CommissionSettingsPage.tsx:220 | number | 表のセル内の常時入力欄（data-testid=settings-value-${role}、E2E 依存） |
  | 6 | pages/inventory/OwnInventoryPage.tsx:232 | number | 確認モーダル内で「数量」の文字と同じ行。className=qty-input（CSS 0） |

設計判断（設計者、2026-10-09）: 金型移管は「入力欄の見た目」をそろえる作業で、画面の並び（横並び・表のセル）は変えない。標準の金型は横幅100%のため、現在内容幅で横に並んでいる欄（#3〜#6）には配置の指定 `style={{ width: "auto" }}`（CSS キーワード。外観ではなく配置）を付けて並びを保つ。単独の行（#1）とラベルの下に入れる形がそろっている欄（#2）は標準の横幅100%にする。

AY-2e 変更契約:
1. 6件の `<input` を `<TextFieldControl`（standard・size 指定なし）に置換。#3〜#6 に `style={{ width: "auto" }}` を付ける（既存の style があれば無い。事実: 6件とも style 0）。className は CSS 定義0のもの（`input w-full`、`manual-record-datetime`、`qty-input`）を外す（試験・コードの参照0を grep で確認してから。参照があれば残す）。type・id・value・onChange・placeholder・aria-label・disabled・min・step・data-testid は逐語保持。import 追加。
2. CSS・トークン・金型本体の変更なし。
3. 変更しないもの: 到達不可の13件（DexTab・TcgSeriesTab・LLMBudgetTab・MasterListEditor・ItemComparison）、他の生 input、保留、i18n、API/DB/backend、CI、依存、e2e。
4. design.md: 本節と実装結果を追記。

前後表（予定。実画面で確定）:

| 対象 | 変わる項目 |
|---|---|
| #1 #2 | 素の入力欄 → 標準（薄い灰の枠・余白 8/12px・角 6px・アプリ書体・高さ約40px・横幅いっぱい）。#2 は入力欄がラベルの下の行になる（同じ欄の他の行と同じ形） |
| #3〜#6 | 素の入力欄 → 標準の見た目（枠・余白・角・書体・高さ約40px）。横の並び・表の列は保つ（幅は内容幅のまま） |
| その他 | 変化0 |

受入:

| 基準 | 検証方法 |
|---|---|
| 実画面で並びが保たれる | 開発モードの build（`vite build --mode development`。偽ログインは DEV のみ有効: firebase-auth.ts:25・firebase.ts:23）→ preview、tests-e2e/utils/auth.ts の偽ログインと page.route の API モックで5画面を開き、幅1280 で変更前後の全画面スクリーンショット（DPR2）。#3/#4 は入力2つとボタンが1行、#5 は表の列幅が大きく変わらず行の崩れ0、#6 はモーダルを開いて「数量」と入力が1行。はみ出し0・要素の重なり0を計測。画像は設計者が目視。表示できない画面はその事実と止まった出力を記録し、同じ祖先構造の再現 fixture（実 CSS）で代替した旨を明記 |
| 外観が前後表どおり | 6件の computed style を前後で採取し、表の項目以外に想定外の差が無い |
| 非外観属性が不変 | AST 照合で6件のタグ名・className 削除・style 追加・import 以外の差分0 |
| 置換漏れ0 | 再計測でページ側の生 text 系 90→84 |
| 試験 | 既存単体試験全件成功。order-commission.spec.ts:396,402 の data-testid が保持されていること |
| 品質 | generate 後の tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI 必須全成功 |
| 本番 | Deploy 成功、app 200・/api/health 200、本番 JS で className "input w-full"・"qty-input"・"manual-record-datetime" 0 |

幅375 は PO 決定によりスマホ版で扱うため判定対象外（撮影は記録として残してよい）。

Architect 自己審査（AY-2e）: APPROVE（条件: 実画面の並び保持を実装後に確認）。根拠: 対象6件を file:line・置き場所つきで確定、CSS 規則0・試験の class 依存0、到達不可13件を事実で除外、並びを保つ配置指定は CSS キーワードのみ、配線・データ・トークン不変。同一AI（Opus）の自己審査であり独立第二者レビューではない。外部事例: 既存金型の踏襲のため不要。

維持の仕組み: 守り手は TextField.test.tsx、ui-governance、design-token-guard、frontend-check、ay2e のスクリーンショット・AST 照合（evidence）。守っていないもの: 残る生 text 系 84（保留22・到達不可13を含む）。切戻し: 本PRの merge commit を revert（DB 影響なし）。

#### AY-2e 実装結果

実装: 画面に出る規則なし一行入力6件（DiscordAnnouncePage 1・ManualRecordSection 1・ChannelMastersPage 2・CommissionSettingsPage 1・OwnInventoryPage 1）を `<TextFieldControl`（standard・size 指定なし）へ置換。#3〜#6（ChannelMasters 2・Commission 1・OwnInventory 1）に `style={{ width: "auto" }}` を付与。className は `input w-full`・`manual-record-datetime`・`qty-input` を削除（frontend/src・tests-e2e の参照は各自の定義行のみ、試験・CSS 参照0を grep で確認: evidence-20260910/ay2e-class-refs.txt）。CSS・トークン・金型本体の変更なし。

実画面（evidence-20260910/ay2e-after-check.md、ay2e-screens/）: 開発モード build（偽ログインは DEV のみ）→ vite preview、Chromium headless shell 1217、幅1280（判定）・375（記録のみ）、DPR2。API は page.route で ay2e-mocks.json を before/after 同一応答で返却。判定（幅1280）: #3/#4 入力2つの top が同じ（213.13）でボタンと中心差 0.69px の1行、#5 は td の幅・表の列幅の変化0（194.8/292.19/292.19/194.83）、#6 は「数量」文字と入力が1行（y 中心 469.98/470.79）、#1 は入力幅 1178＝親 1178、#2 は入力幅 361＝親 361 でラベルの下の行。全5画面で scrollWidth＝clientWidth（1280）、操作要素の重なり0、入力と文字の重なり0。computed style の差は padding・border・角・font-size・font-family・line-height・color・height・width の14項目のみ（前後表の範囲内）。

AST 照合（ay2e-ast-check.md）: 6/6 PASS（タグ名・className 削除・style 追加・import 以外の差分0）。再計測（ay2e-inv-after.json）: ページ側の生 text 系 90 → 84。

品質: tsc 0、lint 0、check:all 0、test:coverage --maxWorkers=1 0（74 files・963 tests 成功）、build 0、build-storybook 0。

限界: 画面再現はモック応答での採取（受信箱の手動記録欄は channel-masters モックで manual チャネルとして表示）。dark テーマ未測定。幅375 は PO 決定により判定対象外（記録のみ）。1280 の全画面スクリーンショットのうち 500KB 超の6枚（discord-announce・channel-masters・commission の before/after）は repo に入れず /tmp のみ。到達不可13件（DexTab・TcgSeriesTab・LLMBudgetTab・MasterListEditor・ItemComparison）は対象外。切戻し: 本PRの merge commit を revert。

#### AY-2e 本番反映（2026-10-09 記録）

AY-2e: PR #4092 merge 0caa64700137385bd45341e460b63cf772cd2a3b（2026-10-09T13:41:55Z、必須15/15成功）、Deploy 37938703727 success（headSha 0caa64700、13:41:58Z〜13:44:32Z）。本番の JS で `input w-full`・`qty-input`・`manual-record-datetime` 0 件。app 200、/api/health 200。GO: POの委任に基づくClaude Opus発行（ADR-1003）。Reviewer APPROVE。

#### AY-2f スーパー管理の使われていない部品の削除（2026-10-10）

mode: handoff。PO 原文（2026-10-10、本セッション）: 「5. どこからも使われていない部品→消す」。対象は直前の棚卸し（/tmp/CC報告ファイル/super-admin-menu/report.md）で「どこからも使われていない」と示した6部品。GO は ADR-1003 の委任に基づく Claude Opus 発行。POのGO原文は創作しない。

現在地（origin/main c59e0fe02。調査 /tmp/CC報告ファイル/super-admin-menu/）:
- 試験からしか参照されない4部品（App.tsx に `/super-admin/masters` の Route は無い。:341-361 は `/super-admin/masters/*/import` のみ）:
  - frontend/src/pages/super-admin/DexTab.tsx（354行）
  - TcgSeriesTab.tsx（376行）
  - LLMBudgetTab.tsx（248行）
  - ProductMastersTab.tsx（135行）
- 参照0件の2部品:
  - components/RuleCreateDrawer.tsx（305行）。呼び出し箇所は 7a3f62c1b（2026-09-25、ルール編集 Drawer）で無くなった。
  - components/StatusMasterPanel.tsx（374行）。中身は 155a01e45（2026-09-26）で RuleManagementPanel に統合済み。RuleManagementPanel.tsx:5 のコメントに名前が出るだけ。
- 連鎖して不要になるもの: frontend/src/components/master-list-editor/（MasterListEditor.tsx 226行・index.ts 2行）。本番コードからの参照元は ProductMastersTab.tsx:18 だけ。ほかに試験 MasterSearchButtonMigration.test.tsx:7 が直接 import している。
- 6部品専用の CSS・hook・api 関数・型は無い。className の CSS 定義も0件。共用部品はすべて他から使われている。
- 試験（部分編集。ファイルは残す）:
  - AdminMasterSaveButtonMigration.test.tsx: it :39〜:66 の7本（Dex・TCG）
  - PurchaseAdminEditorButtonMigration.test.tsx: it :76〜:94 の4本（Dex・LLM予算・TCG種別）
  - AllLegacyButtonDynamicMigration.test.tsx: it :58 の1本（ProductMasters）。describe 名 "six" は "five" に直す。
  - MasterSearchButtonMigration.test.tsx: MasterList 系（:62 以降の3グループ）と :7 の import
- e2e: tests-e2e/super-admin-masters.spec.ts（3 test）と super-admin-llm-budget.spec.ts（3 test）。どちらも存在しない `/super-admin/masters` を開き、src に無い testid `super-admin-tab-*` を前提にしている。今の画面では成り立たない。CI では実行していない（e2e.yml:103-105 の playwright job は `if: false`）。
- i18n: 6部品と MasterListEditor を消すと、次の名前空間は使われなくなる。名前空間ごと消してよいかは、実装時に動的キー（テンプレート文字列の接頭辞）も含めて参照0件を確認してから決める。
  - `superAdmin.dex.*` 16
  - `superAdmin.tcg.*` 16
  - `superAdmin.llmBudget.*` 13
  - `superAdmin.attrMasters.*` 22
  - 未使用キーを検出する CI は無い。消し漏れがあっても落ちない。逆に、使っているキーを消すと check-i18n-missing-keys で落ちる。
- backend: 変更しない。画面から呼ばれなくなる API は dex・tcg/series・llm-budget・product-masters の4系統で、扱いは別途判断する。tcg/types と status-master は他の画面が使っている。

AY-2f 変更契約:
1. 次のファイルを削除する:
   - pages/super-admin の DexTab.tsx・TcgSeriesTab.tsx・LLMBudgetTab.tsx・ProductMastersTab.tsx
   - components/RuleCreateDrawer.tsx・components/StatusMasterPanel.tsx
   - frontend/src/components/master-list-editor/ の2ファイル
   - frontend/tests-e2e/super-admin-masters.spec.ts・super-admin-llm-budget.spec.ts
2. 試験4ファイルから、削除する部品の it・import・固定値・モック分岐だけを取り除く。残る it の中身は1文字も変えない（AllLegacy の describe 名だけは "five" に直す）。
3. RuleManagementPanel.tsx:5 の、消える StatusMasterPanel に触れたコメント行を削除する。コードは変えない。
4. ja.json・en.json: 上の4名前空間のうち、src 全体（試験を含む）で参照0件と確認できたキーだけを削除する。ja と en は同じキー集合を保つ。
5. 変更しないもの:
   - 5ページ（tcg-sold-out・tcg-product-master・tcg-parallel-report・tcg-supplier-quality・supplier-master）。PO の判断待ち。
   - ItemComparison、backend、CSS、トークン、金型、CI、依存
   - docs/ の過去の記述（migration.md TB-27/31/33/39 など）。本節で削除を記録する。
6. design.md: 本節と実装結果を追記する。

前後表:

| 対象 | 変わる項目 |
|---|---|
| 画面 | 変化0（削除するのはどの画面からも開けない部品だけ） |
| コード | 8ファイル（約2,020行）と e2e 2 spec を削除。試験は it が12本と MasterList 系が減る |
| 生 input 件数 | ページ側の生 text 系 84 から、実測した分だけ減る（実装後に ay0-input-inventory で確定する。§AY-2e で「到達不可13」とした数は再計測で確定し、違えばここに訂正を書く） |

受入:

| 基準 | 検証方法 |
|---|---|
| 消した部品が参照されていない | 削除後に `git grep` で8部品名と `master-list-editor` の参照0件 |
| 画面の変化0 | `vite build` の成果物で、ルートの一覧（App.tsx の Route）とメニュー定義ファイル（DesktopShell/MobileShell/AnalysisRulesSidebar）の差分0 |
| 残る試験の中身が不変 | 試験4ファイルで、残した it の本文が変更前と1文字も違わないことを差分で示す |
| i18n | check-i18n-missing-keys 成功、ja/en のキー集合が一致、削除したキーの src 参照0件（テンプレート接頭辞を含む） |
| 品質 | generate 後の tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI 必須全成功 |
| 本番 | Deploy 成功、app 200・/api/health 200、本番 JS で `super-admin-dex-tab`・`super-admin-llm-budget-tab` 0 件（本番でも元から0の可能性がある。そのときは0のままであることだけを記録する） |

Architect 自己審査（AY-2f）: APPROVE。根拠は次のとおり。同一AI（Opus）の自己審査で、独立した第二者のレビューではない。外部事例は不要（使われていないコードの削除のため）。
- 削除対象と連鎖を file:line で確定した。
- 本番コードからの参照は0件。
- CI のベースライン（ui-governance・token ratchet）は差分比較で、削除では落ちない。
- 画面・配線・データ・backend は不変。
- PO の明示指示の範囲内。

維持の仕組み: 守り手は tsc（参照が残れば落ちる）、check-i18n-missing-keys、frontend-check。守っていないものは次の2つ。切戻しは本PRの merge commit を revert する（DB 影響なし）。
- 未使用 i18n キーの検出
- 画面から呼ばれない backend API 4系統

#### AY-2f 実装結果

実装: 変更契約1〜4のとおり。削除は src 8ファイル（DexTab・TcgSeriesTab・LLMBudgetTab・ProductMastersTab・RuleCreateDrawer・StatusMasterPanel・MasterListEditor・master-list-editor/index.ts）と e2e 2 spec。試験4ファイルは削除した部品の it・import・固定値・モック分岐だけを取り除いた。RuleManagementPanel.tsx の StatusMasterPanel に触れたコメント行（:5）を削除。ja.json・en.json から superAdmin.dex 16・tcg 16・llmBudget 13・attrMasters 22 の計67キーを、ja・en とも同じ集合で削除した。

変更契約の補足（設計者指示）: SuppliersPage.tsx :58 と :154 のコメントにあった「（MasterListEditor パターンと統一）」の語句だけを削除した（消える部品名に触れていたため）。コードは変更なし。

事実（設計の想定との差）: MasterSearchButtonMigration.test.tsx の MasterList 系は、設計では「:62 以降の3グループ」としていたが、実際は 4 ブロック（:62 it.each・:79 it・:99 it.each・:111 it.each）だった。4 ブロックすべてが MasterListEditor 専用のため全て削除した。残った it は :44 の it.each(remoteCases) の 1 本。削除した it は AdminMasterSave 7・PurchaseAdminEditor 4・AllLegacy 1・MasterSearch 4 ブロック。

計測（evidence-20260910/ay2f-*）:
- 生 input（ay0-input-inventory）: ページ側の生 text 系 84 → 70（差14: MasterListEditor 3・DexTab 5・TcgSeriesTab 5・LLMBudgetTab 1）。ページ側の生 input 全体 172 → 155。AY-2e で「到達不可13」とした数は再計測で14だったため、ここに訂正する（ay2f-inv-before.json / ay2f-inv-after.json）。
- 参照0件: 8部品名・master-list-editor・MasterListEditor・super-admin-dex-tab・super-admin-llm-budget-tab の git grep（frontend・.github・docs/ai-agents）は0件（ay2f-grep-diff.txt）。
- 画面不変: App.tsx・DesktopShell.tsx・MobileShell.tsx・AnalysisRulesSidebar.tsx の git diff origin/main は差分0（ay2f-grep-diff.txt）。
- 残した it の本文: 試験4ファイルで、残した 11 本（2+4+4+1）すべてが変更前と同一（ay2f-it-compare.txt、変更前の原本は ay2f-orig-tests/）。
- i18n: 削除キーの src 参照0件（テンプレート接頭辞を含む）を確認。残したキーは0。削除キー一覧は ay2f-removed-keys/。
- 品質（ay2f-quality.txt・ay2f-test-counts.txt）: generate:icon-sizes・generate:api-types 後に tsc 0、lint 0、check:all 0、test:coverage --maxWorkers=1 0（74 files・944 tests 成功。AY-2e 時点は963）、build 0、build-storybook 0。frontend/coverage は worktree 外へ移動。

限界: 本番反映後の確認（Deploy・app 200・本番 JS の testid 0件）は merge 後。backend の4系統 API（dex・tcg/series・llm-budget・product-masters）は変更しておらず、扱いは別途判断。切戻し: 本PRの merge commit を revert（DB 影響なし）。

#### AY-2g LINE解析と重複するスーパー管理3ページの削除（2026-10-10）

mode: handoff。PO 決定（2026-10-10、本セッション）: 「同じものが別にある3ページを削除して、取り込み後の戻り先を LINE解析の『商品マスタ』『仕入元マスタ』に変えてよいですか」への回答「y」。GO は ADR-1003 の委任に基づく Claude Opus 発行。POのGO原文は創作しない。

現在地（origin/main c59e0fe02。調査 /tmp/CC報告ファイル/super-admin-menu/。本番アクセスは prod-access-30d.md）:
- 対象3ページと、LINE解析の中で同じ働きをする画面（AnalysisRulesPage の ?section=）の対応:
  - TcgSupplierQualityPage.tsx（59行） → section=accuracy-management（AccuracyManagementPanel）
    - 3コンポーネントをそのまま共有している。AnalysisRulesPage.tsx:56 に「TcgSupplierQualityPage の内容を移植」とある。
  - TcgProductMasterPage.tsx（95行） → section=product-master（ProductMasterPanel）
    - 同じ API と Drawer を使う。ProductMasterPanel.tsx:4 に「ページの内容を PageLayout なしで抽出」とある。
  - SupplierMasterPage.tsx（462行） → section=supplier-master（SupplierMasterPanel）
    - 同じ API を使う。違いは行ごとの編集ボタンだけで、Panel でも行をクリックすれば編集できる。
- 3ページだけが使う子ファイル・CSS・api 関数・型は0件。どれも Panel 側が使っている。
- ?section= の読み取り:
  - AnalysisRulesPage.tsx:101-104 が、初回表示のときに1回だけ読む。
  - 3つの key は AnalysisRulesSidebar.tsx の :13、:20、:24 で有効。
  - 既存の実例がある: tests-e2e/analysis-rules-line-guide.spec.ts:142 と LineWorkflowGuidePanel.test.tsx:14。
- 本番の直接アクセス（直近30日・重複を除いた概数）:
  - product-master 約37回（最後は 9/25頃）
  - supplier-quality 約3回（最後は 10/1頃）
  - supplier-master 約2回（最後は 9/18頃）
  - ブックマークがある可能性があるため、古い URL は移し先へ転送する。
- 古い URL の参照:
  - App.tsx: :300、:314-316、:333-335。import は :90、:93、:98。
  - 取り込み画面: TcgProductImportPage.tsx:13-14、SupplierImportPage.tsx:131-132。
  - e2e: tcg-product-detail.spec.ts:43、tcg-product-import.spec.ts:40、:77、:114、:152。
  - routeTitles・メニュー・backend・通知での参照は0件。
- Navigate の書式: react-router の `Navigate` の `to` は string | Path を受け取る（Context7 /remix-run/react-router の docs/api/components/Navigate.md）。navigate("/some/route?search=param") の例が公式にある。App.tsx の前例は `<Route path="/leads" element={<Navigate to="/crm/leads" replace />} />`。
- 試験:
  - TcgProductMasterPage.test.tsx（174行、it 9本）はページを直接描画している。ProductMasterPanel の単体試験は0件。
  - e2e は CI で実行されていない（e2e.yml:105 `if: false`）。

AY-2g 変更契約:
1. App.tsx:
   - 3つの import を削除する。
   - 3つの Route の element を Navigate に置き換える。path はそのまま残す。
     - `/super-admin/tcg-supplier-quality` → `<Navigate to="/super-admin/analysis-rules?section=accuracy-management" replace />`
     - `/super-admin/tcg-product-master` → `<Navigate to="/super-admin/analysis-rules?section=product-master" replace />`
     - `/super-admin/supplier-master` → `<Navigate to="/super-admin/analysis-rules?section=supplier-master" replace />`
   - 前例の1行形に揃える。残すルート（:301 の tcg-product-master/import、:341 の masters/suppliers/import）は変えない。
2. 取り込み画面の戻り先（完了時と「戻る」の2か所ずつ）を変える:
   - TcgProductImportPage.tsx:13-14 → `/super-admin/analysis-rules?section=product-master`
   - SupplierImportPage.tsx:131-132 → `/super-admin/analysis-rules?section=supplier-master`
   - ほかの取り込み画面は変えない（PO 決定の範囲外）。
3. 削除するファイル: TcgSupplierQualityPage.tsx、TcgProductMasterPage.tsx、SupplierMasterPage.tsx。
4. 試験:
   - TcgProductMasterPage.test.tsx を ProductMasterPanel.test.tsx に移す。
     - 描画する対象を ProductMasterPanel に替えるのに必要な最小限だけを直す。PageLayout の見出しに関する検査は、Panel に該当するものが無いので外す。
     - :48 の非管理者の it は外す。管理者かどうかの判定は AnalysisRulesPage 側にあるため。
     - 外した it と、その理由を記録する。
     - 残す it の検査内容（expect）は変えない。
   - e2e: tcg-product-detail.spec.ts と tcg-product-import.spec.ts の一覧への goto を、新しい URL に変える。
     - :147-155 の非管理者の test は、古い URL を開くと analysis-rules?section=product-master に移り、AnalysisRulesPage の非管理者表示（superAdmin.supplierQuality.superAdminOnly の文言）が出ることを確かめる形に直す。
   - 古い URL から移り先へ転送されることを確かめる単体試験を1つ追加する（App のルートか MemoryRouter で、3つの URL それぞれ）。
5. i18n: nav.superAdminTcgProductMaster、nav.superAdminTcgSupplierQuality、nav.superAdminSupplierMaster を ja と en から削除する。実装時に、試験を含めて参照0件を再確認する。
6. 変更しないもの:
   - AnalysisRulesPage と Panel 本体、メニュー、ほかの取り込み画面
   - tcg-sold-out と tcg-parallel-report（PO の判断待ち）
   - backend、CSS、トークン、CI、依存
7. design.md: 本節と実装結果を追記する。docs/handoff/analysis-rules-master-panels/design.md:33-34 の旧基準「スタンドアロンが引き続き動作する」は、本節で上書きされたことを記録する（旧文書は書き換えない）。

前後表:

| 対象 | 変更前 | 変更後 |
|---|---|---|
| 古い3つの URL を開く | 単独ページ | LINE解析の該当画面へ自動で移る |
| 商品の取り込みの完了・戻る | 単独の商品マスタページ | LINE解析の「商品マスタ」 |
| 仕入元の取り込みの完了・戻る | 単独の仕入元マスタページ | LINE解析の「仕入元マスタ」 |
| メニュー・LINE解析の中 | — | 変化0 |

受入:

| 基準 | 検証方法 |
|---|---|
| 転送 | 追加した単体試験で、3つの URL がそれぞれ移り先の URL（パスと ?section=）になる |
| 戻り先 | 2つの取り込み画面の試験（既存があれば）、または実画面で、完了・戻るの遷移先が新しい URL になる |
| 実画面 | 開発モードの build と preview に偽ログインと API モックを使い、古い3つの URL を開く。移り先の画面で、該当のサイドバー項目が選ばれ、中身が表示されることをスクリーンショットで確かめる（設計者が目視） |
| 試験の移設 | 移した it の expect が元と同じであることを差分で示す。外した it と理由を一覧にする |
| 参照0 | 3ページの部品名と、3つの nav キーの参照が0件 |
| e2e | 書き換えた2 spec を、ローカルでその spec だけ実行して結果を記録する。実行できなければ、止まった出力をそのまま記録する |
| 品質 | generate を実行したあとの tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI の必須チェックがすべて成功する |
| 本番 | Deploy 成功。本番で古い3つの URL を開くと、アプリが 200 を返す（SPA）。app 200、/api/health 200 |

Architect 自己審査（AY-2g）: APPROVE。同一AI（Opus）による自己審査であり、独立した第二者のレビューではない。外部事例は不要（既存の Panel への一本化で、転送は既存の前例の型を使う）。
- 根拠:
  - 重複していることと、3ページだけが使う部品が0件であることを file:line で確かめた。
  - 古い URL は転送するので、ブックマークが壊れない。
  - 戻り先は PO 決定どおり。
  - 単体試験は Panel へ移すので、0件にならない。
  - 配線・データ・backend は変えない。
- 残るリスク（LOW）: ?section= に知らない値が入ると、右側の画面が空になる。既存の挙動で、本便では触らない。

維持の仕組み:
- 守り手: tsc、追加する転送試験、ProductMasterPanel.test.tsx、check-i18n-missing-keys、frontend-check。
- 守っていないもの: e2e（CI で停止中）。
- 切戻し: 本 PR の merge commit を revert する（DB への影響なし）。

#### AY-2f 本番反映

AY-2f: PR #4098 は merge 99a9705455958e7f32de48b2ea977069cf19b1e8 で main に入った（2026-10-09T22:26:25Z）。必須チェックは15件すべて成功。Deploy 37999224968 も success だった（headSha 99a970545、22:26:28Z〜22:28:58Z）。

本番の確認結果:
- 本番 JS（index-Bb9fxssm.js）で `super-admin-dex-tab`・`super-admin-llm-budget-tab`・`superAdmin.llmBudget` はいずれも0件。
- `attrMasters` は2件残っている。これは旧 `/super-admin/masters` ページのタブ見出し `superAdmin.tabs.attrMasters` の文言（ja.json:2423・en.json:2423）で、AY-2f で削除した `superAdmin.attrMasters.*` とは別のキー。`superAdmin.tabs.*`・`superAdmin.title`・`subtitle`・`accessDenied` を参照するコードは、git grep の範囲では見つからなかった。扱いは別途決める。
- app 200、/api/health 200。

GO: POの委任に基づくClaude Opus発行（ADR-1003）。Reviewer の判定は APPROVE（LOW 1）。

#### AY-2g 実装結果

実装: 変更契約1〜6のとおり。App.tsx の3 Route は Navigate に置き換え（App.tsx:297・:310・:326）、3つの import を削除した。取り込み画面2つ（TcgProductImportPage.tsx・SupplierImportPage.tsx）の戻り先（完了と「戻る」の各2か所）を `/super-admin/analysis-rules?section=product-master` と `?section=supplier-master` に変えた。TcgSupplierQualityPage.tsx・TcgProductMasterPage.tsx・SupplierMasterPage.tsx を git rm した。nav.superAdminTcgProductMaster・nav.superAdminTcgSupplierQuality・nav.superAdminSupplierMaster を ja.json と en.json から削除した（各3行）。

変更契約の補足（設計者指示）:
- ProductMasterPanel.test.tsx の it「R10 export failure permits retry and denied users cannot export」から、denied 部分（元の :44-46、cleanup から getBlob の回数を確かめる expect まで）だけを外した。前半の expect は変えていない。外した理由は、管理者判定が AnalysisRulesPage.tsx:124 側にあるため。it の題名は内容に合わせて「R10 export failure permits retry」に直した。
- AnalysisRulesPage.tsx:56、ProductMasterPanel.tsx:4、SupplierMasterPanel.tsx:4 のコメントだけを「旧スタンドアロンページ（AY-2g で削除）の内容を移植／抽出」の趣旨に書き換えた。コードは変えていない（消える部品名に触れていたため）。
- 管理者でない人の拒否を守る既存の単体試験は git grep で見つからなかった（AnalysisRulesPage の試験は0件）。AnalysisRulesPage.test.tsx を1本追加した。isSuperAdmin:false で ?section=product-master を描画したとき、superAdminOnly の文言が出ること、「Export update CSV」ボタンが無いこと、api.get が呼ばれていないことを確かめる。api.get が呼ばれない点は、先に実物で通ることを確かめてから expect にした。

試験の移設:
- TcgProductMasterPage.test.tsx を git mv で components/ProductMasterPanel.test.tsx に移した。変えたのは import 行・vi.mock のパス・描画する対象（`<ProductMasterPanel />`）と、上の外し方だけ。残した it の expect は変えていない（差分は ay2g-test-move-diff.txt）。
- 外した it と理由:
  - 「does not request or expose import for non-admin」（元の :48-52）。理由: 管理者判定は AnalysisRulesPage.tsx:124 側にあり、ProductMasterPanel は useSuperAdmin を使わない。
  - 「R10 export failure permits retry and denied users cannot export」の後半（元の :44-46）。理由は同じ。
  - PageLayout の見出しに関する検査: 元の試験に該当する it は無かったので外したものは0本。
- 追加した試験: legacyPageRedirects.test.tsx（3つの古い URL がそれぞれ移り先のパスと ?section= になる。App.tsx と同じ3つの Route を MemoryRouter で描画し、App.tsx の行番号を冒頭コメントに書いた。App 全体は描画していない）、AnalysisRulesPage.test.tsx（上記）。移り先の URL 文字列は legacyPageRedirects.test.tsx の定数に1回だけ書いた。新しい共有モジュールは作っていない。
- e2e: tcg-product-detail.spec.ts の goto 1か所と tcg-product-import.spec.ts の goto 3か所を新しい URL に変えた。非管理者の test は、古い URL を開くと analysis-rules?section=product-master に移り、「super_admin」を含む文言が出て tablist が無いことを確かめる形に直した。

計測（evidence-20260910/ay2g-*）:
- 参照0件（ay2g-ref-zero.txt）: 3ページの部品名と3つの nav キーは frontend/src と backend で git grep 0件。docs/ 配下の過去文書には名前が残る（書き換えない）。
- 試験の差分（ay2g-test-move-diff.txt）: 上記のとおり。
- 実画面（ay2g-realscreen.json、ay2g-*.png。開発モード build と vite preview、偽ログインと API モック、Chromium、幅1280）:
  - /super-admin/tcg-product-master → /super-admin/analysis-rules?section=product-master、サイドバー「商品マスタ」が選択、右に商品マスタのパネル。
  - /super-admin/tcg-supplier-quality → /super-admin/analysis-rules?section=accuracy-management、サイドバー「解析精度管理」が選択。
  - /super-admin/supplier-master → /super-admin/analysis-rules?section=supplier-master、サイドバー「仕入元マスタ」が選択、右に仕入元マスタの表。
  - 取り込み画面2つで「戻る」（管理者）を押した先は /super-admin/analysis-rules?section=product-master と ?section=supplier-master。非管理者の「戻る」も同じ URL。
  - 取り込み完了後の onDone は実画面で通していない（コミット操作のモックが重いため）。「戻る」と同じ onDone 関数に同じ URL を渡している。
- e2e（ay2g-e2e-run.txt）: 書き換えた2 spec をローカルで実行して 22 本中 7 本成功、15 本失敗。変更前の origin/main（99a970545）で同じ2 spec を実行すると同じ 15 本が失敗し、同じ 7 本が成功した（ay2g-e2e-baseline-main-99a970545.txt、失敗した題名の集合は完全に一致）。失敗は行の Enter で詳細 Drawer が開かない・R10 の download が取れない、など。今回の変更が原因ではない（e2e は CI で停止中、e2e.yml:105 `if: false`）。非管理者の2 test は成功。
- 品質（ay2g-chk-*.txt）: tsc 0、lint 0（警告139・エラー0）、check:all 0、test:coverage --maxWorkers=1 0（77 files・951 tests 成功。AY-2f 時点は74 files・944）、build 0、build-storybook 0。frontend/coverage は worktree 外へ移動した。

限界: 本番反映後の確認（Deploy・古い3つの URL が 200・/api/health 200）は merge 後。ProductMasterPanel 本体は、管理者判定を持たない（AnalysisRulesPage が持つ）。?section= に知らない値が入ると右側が空になる既存の挙動は未変更。切戻し: 本PRの merge commit を revert（DB 影響なし）。

変更契約の補足（設計者指示・レビュー対応）:
- 転送の対応表を frontend/src/pages/super-admin/legacyPageRedirects.ts の `LEGACY_SUPER_ADMIN_REDIRECTS`（3組）に1か所へまとめた。App.tsx は、この配列を map した Route（`<Route key={r.from} path={r.from} element={<Navigate to={r.to} replace />} />`）に置き換えた（3行の Navigate Route を1行の map にし、位置は tcg-product-master の位置）。legacyPageRedirects.test.tsx は同じ配列を import し、(a) 配列が期待する3組と完全一致すること（期待値は直書き）、(b) 各 from を MemoryRouter（配列の map と、残すルート tcg-product-master/import を含む）で開くと to の pathname と search に移ることを確かめる。tcg-product-master/import との一致は、React Router がパスの具体性で順位を決めるため並び順に依存せず、(b) と実画面（取り込み画面の表示）で確認した。取り込み画面2つの戻り先 URL は配列と共有していない（対象外）。
- AnalysisRulesPage.test.tsx に肯定の対照を1本追加した。isSuperAdmin:true で ?section=product-master を描画すると「Export update CSV」ボタンが出て、superAdminOnly の文言は出ない（api.get のモック値は ProductMasterPanel.test.tsx と同じ形。実際に動かして通ることを確認してから expect にした）。
- 再計測: tsc 0、lint 0、check:all 0、test:coverage --maxWorkers=1 0（77 files・953 tests 成功）、build 0。開発モード build と preview で、古い3つの URL の転送・戻る の先を再記録した（ay2g-realscreen.json。結果は前回と同じ）。


#### AY-2g 本番反映（2026-10-10 記録）

AY-2g の PR #4101 は、merge 58dd91233660e172e299416c0f3cfa478cb5a8e4（2026-10-09T23:05:10Z）で main に入った。
- マージ前の状態: HEAD 9d49b10b6（main を取り込んだ後）で、全46件中 pass 38・skipping 8・fail 0。
- Deploy 38002629531 は success（headSha 58dd91233、23:05:13Z〜23:07:42Z）。
- 本番 JS の確認: nav キー3つ（superAdminTcgProductMaster・superAdminSupplierMaster・superAdminTcgSupplierQuality）は0件。`section=accuracy-management` は1件、`section=product-master` は3件。
- 本番の応答: 旧 URL 3つ、app、/api/health はすべて 200。
- GO: POの委任に基づくClaude Opus発行（ADR-1003）。Reviewer の判定は APPROVE（MEDIUM 1・LOW 1 は対応済み）。

#### AY-2h 比較レポート画面（tcg-parallel-report）の削除（2026-10-10）

mode: handoff。PO の決定（2026-10-10、本セッション）は次のとおり。
- 設計者の問い: 「直近30日で一度も開かれていない『比較レポート』（tcg-parallel-report）を削除してよいですか。y：ページを削除し、古い URL は LINE解析のダッシュボードへ移します」
- PO の回答: 「y」

GO は ADR-1003 の委任に基づき、Claude Opus が発行する。POのGO原文は創作しない。

現在地（実装時に実物で確定させる。調査は /tmp/CC報告ファイル/super-admin-menu/ にある）:
- ページ: frontend/src/pages/super-admin/TcgParallelReportPage.tsx
  - Route は App.tsx の `/super-admin/tcg-parallel-report`。
  - 画面の役割: 冒頭のコメントは「並行運用比較レポート MIG-04 Phase 4」。比較対象は compat-v1 と name-first-v1。読み取り専用で、書き込みは無い。
  - 呼び出す API は GET /tcg/parallel-report（backend: tcg_parallel_report.py:66）。
- 本番の利用状況（直近30日、Loki）: ページを直接開いた回数は0、API の呼び出しも0。画面の中にこのページへのリンクは無い。
- 転送の対応表 frontend/src/pages/super-admin/legacyPageRedirects.ts（AY-2g）は、App.tsx と試験が共有している。

AY-2h 変更契約:
1. TcgParallelReportPage.tsx を削除する。あわせて、このページだけが使っていたものを削除する（連鎖をたどって、ページ以外からの参照が0件のもの）。
   - 対象: 子部品、CSS、api 関数、型、試験。
   - 判定: git grep で、試験以外の参照が0件であることを確かめてから消す。参照が残るものは消さない。
2. App.tsx から import と Route を削除する。古い URL は、legacyPageRedirects.ts の配列に `{ from: "/super-admin/tcg-parallel-report", to: "/super-admin/analysis-rules" }` を1件追加して転送する。
   - section を付けない理由: ダッシュボードは初期表示の画面だから（AnalysisRulesPage.tsx の `|| "dashboard"`）。
   - legacyPageRedirects.test.tsx の期待値（直書き）に、上の1件を追加する。
3. i18n: このページだけが使うキーを ja と en から削除する。
   - 判定: 完全キーとテンプレート接頭辞の両方で、参照0件を確かめたキーだけを消す。
   - 制約: ja と en は同じキー集合を保つ。
4. 変更しないもの:
   - backend。GET /tcg/parallel-report は画面から呼ばれなくなる。消すかどうかは別途判断する。
   - tcg-sold-out（PO の判断待ち）
   - そのほかの画面・メニュー・CSS・トークン・CI・依存
5. design.md に、本節と実装結果を追記する。

前後表:

| 対象 | 変更前 | 変更後 |
|---|---|---|
| /super-admin/tcg-parallel-report を開く | 比較レポート | LINE解析のダッシュボードへ自動で移る |
| メニュー・LINE解析の中 | — | 変化0（もともと、このページへの導線は無い） |

受入:

| 基準 | 検証方法 |
|---|---|
| 転送 | legacyPageRedirects.test.tsx で、4件の配列が期待値と完全に一致する。開いたとき、移った先が /super-admin/analysis-rules になる |
| 参照0 | git grep で、ページ名・消した部品名・消したキーの参照が0件（frontend/src、tests-e2e） |
| 実画面 | 開発モードで build し、偽ログインと API モックを使って古い URL を開く。移った先の URL と、ダッシュボードが選ばれていることを記録する（JSON） |
| 品質 | generate を実行したあと、tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook がすべて成功。CI の必須チェックもすべて成功 |
| 本番 | Deploy が成功。旧 URL・app・/api/health が 200 |

Architect 自己審査（AY-2h）: APPROVE。同一AI（Opus）による自己審査であり、独立した第二者のレビューではない。外部事例は不要（AY-2g と同じ型）。
- 根拠: PO の明示決定であること。直近30日の利用0（ページ・API とも）。転送は既存の対応表を1か所だけ増やす。配線・データ・backend は不変。

維持の仕組み:
- 守り手: tsc、legacyPageRedirects.test.tsx、check-i18n-missing-keys、frontend-check。
- 守っていないもの: backend の GET /tcg/parallel-report（画面から呼ばれなくなる）。
- 切戻し: 本 PR の merge commit を revert する（DB への影響なし）。


#### AY-2h 実装結果

実装: 変更契約1〜5のとおり。TcgParallelReportPage.tsx を git rm した。App.tsx から import と Route を削除した。legacyPageRedirects.ts の配列に `{ from: "/super-admin/tcg-parallel-report", to: "/super-admin/analysis-rules" }` を1件追加し（App.tsx はこの配列を map して Route にしているため、App.tsx の転送コードは変更なし）、legacyPageRedirects.test.tsx の期待値（直書き）に同じ1件を足した（題名は「four expected pairs」に変更）。i18n は ja.json・en.json から nav.superAdminTcgParallelReport（各1行）と tcgParallelReport ブロック（各20行）を削除した。

連鎖の調査（実物）:
- TcgParallelReportPage.tsx の import は、icons（TABLE_ICONS）・useSuperAdmin・PageLayout・api の4つ。いずれも他の画面が使う共用部品で、ページ専用の子部品・CSS・api 関数・型・試験は0件。型（EngineStats・CompatEngineStats・SupplierRow・ReportSummary・ParallelReportResponse）はページ内に定義されており、ページと一緒に消えた。
- 参照元: frontend/src では App.tsx、ja.json・en.json（nav キーと tcgParallelReport ブロック）、ページ自身のみ。tests-e2e・試験・docs/ai-agents・.github・scripts からの参照は0件。backend の参照は backend/app/main.py:122・:724、backend/app/routers/tcg_parallel_report.py、backend/app/services/tcg_parallel_report_svc.py（変更しない）。
- docs 配下の過去文書（docs/specs/design-system/design.md・migration.md、docs/handoff/ 配下）には名前が残る（書き換えない）。

計測（evidence-20260910/ay2h-*）:
- 参照0（ay2h-ref-zero.txt）: frontend/src・tests-e2e で、ページ名・nav キー・i18n ブロック名の参照は、転送の対応表と、その期待値（legacyPageRedirects.ts:7・legacyPageRedirects.test.tsx:20）の URL 文字列のみ。
- 転送の試験（ay2h-test-legacy.txt）: legacyPageRedirects.test.tsx 5本成功。
- 実画面（ay2h-realscreen.json、ay2h-redirect-parallel-report-1280.png。NODE_ENV=development の build と vite preview、偽ログインと API モック、Chromium、幅1280）: /super-admin/tcg-parallel-report を開くと /super-admin/analysis-rules に移り、サイドバー「ダッシュボード」が選択された。GET /tcg/parallel-report は呼ばれなかった。ダッシュボードの API（/tcg/analysis-dashboard/*）はモックで 500 を返したので、パネルには「データの取得に失敗しました」と出ている（転送先と選択項目の確認が目的）。
- 品質（ay2h-chk-*.txt）: tsc 0、lint 0、check:all 0、test:coverage --maxWorkers=1 0（80 files・987 tests 成功）、build 0、build-storybook 0。frontend/coverage は worktree 外へ移動した。

限界: 本番反映後の確認（Deploy・旧 URL・app・/api/health が 200）は merge 後。backend の GET /tcg/parallel-report は画面から呼ばれなくなる（消すかは別途判断）。

#### AY-2h 本番反映（2026-10-10 記録）

AY-2h の PR #4107 は、merge f913ace80（2026-10-09T23:27:25Z、HEAD 4fde752df）で main に入った。
- Deploy 38004511182 は success（23:27:28Z〜23:29:58Z）。
- 本番 JS の確認: tcgParallelReport 0件、superAdminTcgParallelReport 0件、"tcg-parallel-report" 1件（転送表の1行）。
- 本番の応答: 旧 URL、app、/api/health はすべて 200。
- GO: POの委任に基づくClaude Opus発行（ADR-1003）。Reviewer の判定は APPROVE（指摘0件）。

#### AY-2i 完売の結果（tcg-sold-out）を LINE解析の左メニューへ移す（2026-10-10）

mode: handoff。PO 決定（2026-10-10、本セッション）:
- 設計者の問い: 「『完売の結果を見る画面』（tcg-sold-out）を、LINE解析の左メニューに『完売の結果』として載せてよいですか。y：LINE解析の中のメニューに載せ、URL を打たなくても開けるようにします」
- PO の回答: 「y」

GO は ADR-1003 の委任に基づき Claude Opus が発行する。POのGO原文は創作しない。

現在地（origin/main 8fab3d397。調査全文は /tmp/CC報告ファイル/super-admin-menu/sold-out-recon.md）:
- ページ本体 frontend/src/pages/super-admin/TcgSoldOutPage.tsx（101行）。PageLayout は :76-78 で使う。見出しは nav.superAdminTcgSoldOut、説明文は soldOut.subtitle（「保存された解析結果の売り切れ判定を確認できます。現在の在庫数・反映状況を示す一覧ではありません。」）。
- 部品はすべて既存の金型（Button / Select / TextField / ContentToolbar / DataTable）を使う。専用の CSS は無い。ただし :28 にインライン style が1つある（既存のもの）。
- API は features/tcg-sold-out/soldOutApi.ts の fetchSoldOut で、GET /tcg/sold-out-results を呼ぶ（backend tcg_analysis_review.py:195、require_super_admin、読み取り専用）。
- 参照:
  - App.tsx:92（import）、App.tsx:296（Route）
  - config/routeTitles.ts:14
  - TcgSoldOutPage.test.tsx（it 8本。:89 は routeTitles を、:95 は PageLayout の見出しを検査する）
  - メニュー（Desktop / Mobile）からの参照は0件。e2e も0件。
- LINE解析:
  - AnalysisRulesSidebar.tsx の Key の union は :10-36。グループ「解析状況」は :80-90 で、最後の項目は error-log。ラベルのキーは analysisRules.sidebar.*。
  - AnalysisRulesPage.tsx:
    - :101-104 で ?section= を初回表示のときに読む。
    - :124-132 が非管理者の表示。
    - :162-193 の analysis-panel-content の中で、`activeSection === "x" && <Panel/>` と並ぶ。
  - 前例: ProductMasterPanel.tsx（AY-2g。PageLayout を外して名前付き export にした）。
- 本番の利用（直近30日）:
  - ページを直接開いた回数: 9/16 に4、9/25 に2（nginx と frontend の二重記録なので、約3回）。
  - API の呼び出し: 9/16、9/19、9/21、9/25。

AY-2i 変更契約:
1. 新規 frontend/src/pages/super-admin/components/SoldOutResultsPanel.tsx（名前付き export `SoldOutResultsPanel`）。中身は TcgSoldOutPage.tsx からの移設で、変えるのは次の点だけ。
   - PageLayout の import と包みを外す。
   - :76 は `<p role="status">{t("common.loading")}</p>` にする。
   - :77 は `<p role="alert">{t("soldOut.denied")}</p>` にする。
   - 本体の先頭に `<p>{t("soldOut.subtitle")}</p>` を置いて、説明文を残す（要注意の文言なので消さない）。兄弟のパネルに説明文用の既存クラスがあれば、それを使う。無ければ素の p にする。
   - 冒頭のコメント: 「旧スタンドアロンページ（AY-2i で削除）の内容を PageLayout なしで移設」。
   - そのほか（SourceDetail・列・ページ送り・:28 のインライン style）は1文字も変えない。
2. AnalysisRulesSidebar.tsx:
   - Key の union に "sold-out-results" を追加する。
   - グループ「解析状況」の error-log の次に `navItem("sold-out-results", t("analysisRules.sidebar.soldOutResults"))` を追加する。ほかの項目と同じ書き方に合わせる。
3. AnalysisRulesPage.tsx: analysis-panel-content の中に `{activeSection === "sold-out-results" && <SoldOutResultsPanel />}` を追加する。
4. 古い URL: legacyPageRedirects.ts に `{ from: "/super-admin/tcg-sold-out", to: "/super-admin/analysis-rules?section=sold-out-results" }` を追加する（5件目）。
   - App.tsx からは import :92 と Route :296 を削除する。
   - legacyPageRedirects.test.tsx の直書きの期待値に、この1件を追加する。
5. 削除するもの:
   - TcgSoldOutPage.tsx
   - routeTitles.ts:14 の1行
   - i18n の nav.superAdminTcgSoldOut（ja と en。削除後に参照0件であることを確かめる）
   - soldOut.* は全部残す（パネルが使う）。
6. i18n の追加: analysisRules.sidebar.soldOutResults（ja「完売の結果」、en "Sold-out results"）。ja と en に、同じ位置で追加する。
7. 試験:
   - git mv で TcgSoldOutPage.test.tsx を components/SoldOutResultsPanel.test.tsx に移す。描画対象を SoldOutResultsPanel に替える。
   - 外すのは2つだけ。外した it と理由は記録する。
     - :89 の routeTitles を検査する部分（キーを削除するため）
     - :95 の PageLayout 見出しを検査する部分（Panel には見出しが無いため）
   - 残す it の expect は変えない。:114 の DesktopShell の it も、そのまま残す。
   - AnalysisRulesPage.test.tsx に it を1本追加する。管理者が ?section=sold-out-results で開くと、analysis-subnav-sold-out-results が active になり、パネルが描画されることを確かめる。
8. 変更しないもの: backend、soldOutApi.ts、ほかのパネル・メニュー、MobileShell、CSS、トークン、CI、依存。
9. design.md に、AY-2h の本番反映の記録、本節、実装結果を追記する。

前後表:

| 対象 | 変更前 | 変更後 |
|---|---|---|
| LINE解析の左メニュー「解析状況」 | エラーログで終わる | エラーログの下に「完売の結果」がある |
| 「完売の結果」を押す | — | 右側に、検索・絞り込み・一覧・ページ送りが出る（中身は旧ページと同じ） |
| /super-admin/tcg-sold-out を開く | 単独ページ | LINE解析の「完売の結果」へ自動で移る |

受入:

| 基準 | 検証方法 |
|---|---|
| 転送 | legacyPageRedirects.test.tsx で、5件の配列が期待値と完全に一致する |
| メニュー | AnalysisRulesPage.test.tsx の追加 it が成功する |
| 中身が同じ | 旧ページと新パネルの差分を `git diff -M` で示す。違いは契約1の点だけ |
| 試験の移設 | 移した it の expect が元と同じであることを差分で示す。外した2つと理由を一覧にする |
| 参照0 | TcgSoldOutPage と nav.superAdminTcgSoldOut の参照が0件（frontend/src、tests-e2e） |
| 実画面 | 開発モードの build と preview で、偽ログインと API モックを使って古い URL を開く。移った先で「完売の結果」が選ばれ、一覧が出ていることをスクリーンショットで記録する（設計者が目視で確かめる） |
| 品質 | generate を実行したあとの tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook と、CI の必須チェックがすべて成功する |
| 本番 | Deploy が成功する。本番 JS に analysisRules.sidebar.soldOutResults のラベルがあり、nav.superAdminTcgSoldOut が0件。旧 URL、app、/api/health が 200 |

Architect 自己審査（AY-2i）: APPROVE。同一AI（Opus）による自己審査であり、独立した第二者のレビューではない。外部事例は不要（AY-2g と同じ型）。
- 根拠:
  - PO の明示の決定がある。
  - 部品はすべて既存の金型で、新しい見た目は作らない。
  - API・DB・backend は変えない。
  - 古い URL は転送するので、ブックマークが壊れない。
- 残るリスク（LOW）: :28 の既存インライン style をそのまま持ち込む。check:all が新しいファイルとして止めた場合は、担当が止まって報告し、設計者が対処を決める。

維持の仕組み:
- 守り手: tsc（Key の union）、legacyPageRedirects.test.tsx、SoldOutResultsPanel.test.tsx、AnalysisRulesPage.test.tsx、check-i18n-missing-keys、frontend-check。
- 切戻し: 本 PR の merge commit を revert する（DB への影響なし）。


#### AY-2i 実装結果

実装: 変更契約1〜9のとおり。旧ページ本体は git で SoldOutResultsPanel.tsx に移設し（git diff -M で rename 検出、similarity 85%）、契約1の差分だけを入れた。旧ページの試験は components/SoldOutResultsPanel.test.tsx へ git mv（similarity 77%）。

検証（生出力は docs/handoff/design-system-recon/evidence-20260910/ay2i-*）:
- generate（icon-sizes と api-types）: exit 0（ay2i-chk-generate.txt）。generate 後も git の差分に生成物は出ない。
- tsc --noEmit: exit 0（ay2i-chk-tsc.txt）。
- lint: exit 0（0 errors, 138 warnings。ay2h と同数。ay2i-chk-lint.txt）。
- check:all: exit 0（ay2i-chk-check-all.txt）。SoldOutResultsPanel 内のインライン style（pre）は止められなかった。
- test:coverage --maxWorkers=1: exit 0（80 files・989 tests 成功。ay2h の 987 から +2 = AnalysisRulesPage の追加 it と、legacyPageRedirects の it.each が5件目で1本増。ay2i-chk-coverage.txt）。frontend/coverage は worktree 外へ移動した。
- build: exit 0（ay2i-chk-build.txt）。build-storybook: exit 0（ay2i-chk-storybook.txt）。
- 参照0（ay2i-ref-zero.txt）: frontend/src と tests-e2e で、旧ページ名・nav.superAdminTcgSoldOut は0件。tcg-sold-out の文字列は、転送の対応表とその期待値（legacyPageRedirects.ts:8、legacyPageRedirects.test.tsx:21）と、features/tcg-sold-out の import パスのみ。
- 実画面（ay2i-realscreen.json、ay2i-sold-out-panel-1280.png。開発モード build と vite preview、偽ログイン、API モック、Chromium、幅1280）: /super-admin/tcg-sold-out を開くと /super-admin/analysis-rules?section=sold-out-results に移り、サイドバー「完売の結果」が選択され、GET /tcg/sold-out-results が1回呼ばれ、一覧に2行（ダミー）が出た。

外した試験: it ではなく、1つの it（旧 "keeps Japanese and English navigation and title aligned and formats date in JST"）の中の expect を3か所外し、it の題名を "formats date in JST" に変えた。外した各 expect と理由（3つ目は設計者承認済み）:
1. routeTitles を検査する expect（旧 :89）。理由: routeTitles.ts の当該行と nav.superAdminTcgSoldOut を削除するため。
2. PageLayout の見出し（en）を検査する expect（旧 :95）。理由: パネルには見出しが無いため。
3. ja に切替えて nav.superAdminTcgSoldOut の見出しを検査する2行（旧 :98-99。changeLanguage と heading の expect）。理由: 検査対象が削除したキーの見出しのため。
- 残した日付 JST の expect は元と同じ。ほかの it の expect は変えていない。DesktopShell の it も同じ。
- 追加: AnalysisRulesPage.test.tsx に it を1本（?section=sold-out-results で analysis-subnav-sold-out-results が active、パネルが描画される）。legacyPageRedirects.test.tsx の期待値は5件に更新。

git diff -M の旧→新（本体 SoldOutResultsPanel.tsx。全文は ay2i-move-diff.txt）:
- 冒頭にコメント追加。
- import の相対パスを ../../ から ../../../ に変更。PageLayout の import を削除。
- export を `export default function TcgSoldOutPage()` から `export function SoldOutResultsPanel()` に変更。
- 読み込み中: PageLayout 包みを `<p role="status">` に。非管理者: PageLayout 包みを外して `<p role="alert">` のみ。
- 本体: PageLayout を Fragment に替え、先頭に `<p>{t("soldOut.subtitle")}</p>` を追加。
- SourceDetail・列・ページ送り・インライン style は変更なし。

#### AY-2i 本番反映（2026-10-10 記録）

AY-2i の PR #4112 は、merge 7477019c3（2026-10-10T12:39:27Z、HEAD 4a083e895）で main に入った。
- 必須チェック: 15件すべて pass。
- Deploy 38052758953: success（12:39:31Z〜12:42:23Z）。
- 本番 JS の検索結果:
  - soldOutResults: 3件
  - superAdminTcgSoldOut: 0件
  - 「完売の結果」: 1件
  - tcg-sold-out: 1件（転送表の1行）
- 本番の応答: 旧 URL・app・/api/health はすべて 200。
- GO: POの委任に基づくClaude Opus発行（ADR-1003）。Reviewer の判定は APPROVE（LOW 2件）。

#### AY-2j 完売の結果：原文を Drawer で開く・列の整理（2026-10-10）

mode: handoff。PO の決定（2026-10-10、本セッション）は次の2件。
- 設計者の問い1: 「一覧の『原文表示』を、押すと右から画面がスライドして出る方式に変えます。中身は今と同じ（商品名・状態・メモの原文、投稿の全文、該当行に色）。閉じ方は ×・Esc・外側クリック」。PO の回答: 「y」
- 設計者の問い2: 「1.『原文表示』列をなくし、行のどこを押しても原文がスライドで出る。2.『判定』列をなくす（全行が『売り切れ』の固定表示）。3. 商品名の列に幅の上限を付ける（表の部品の既存の幅機能を使う）」。PO の回答: 「y」
- 背景: PO のスクリーンショット（2026-10-10 22:03）では、仕入元・判定・原文の状態・原文表示の各列が2行に折り返していた。

GO は ADR-1003 の委任に基づき Claude Opus が発行する。POのGO原文は創作しない。

現在地（origin/main 7477019c3。調査全文は /tmp/CC報告ファイル/super-admin-menu/sold-out-drawer-recon.md）:
- SoldOutResultsPanel.tsx の各部分:
  - :17-39 SourceDetail。`<details>` と summary の中に、dl（rawName・rawState・rawMemo）、invalidSpan の p、`<pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>`（該当行は `<mark>`）がある。
  - 列は8本。:78 が source 列、status 列の renderCell は `() => t("soldOut.soldOut")` で、常に固定の文言を返す。
  - :96-97 の DataTable には onRowClick が無い。
- Drawer 金型（components/Drawer.tsx）:
  - props（:22-30）: open・onClose・title・children・onOpenFullPage?・footer?
  - Esc で閉じる（:69-80）。外側クリックで閉じる（:117-122）。× ボタンは aria-label が common.close（:150-159）。
  - 本文は .comp-drawer-body（:164）。パネルは常にマウントされており、開くと comp-drawer-panel--open が付く（:128）。
  - 前例: NoteMasterPanel.tsx:230 `<Drawer open={showForm} …>`、NeedsReviewTabsPanel.tsx:145・:465 `onRowClick={setDrawerItem}`。
- DataTable 金型:
  - 列の width?（:34-35）は th の style.width に入る（:190）。前例は AnalysisDashboardPanel.tsx:708 他の `width: "80px"` など。
  - onRowClick は行を tabIndex=0 にし、Enter と Space にも反応する（:248-258）。セルの中のボタンでは発火しない（:93-98）。
  - 見出し（th）は white-space: nowrap（DataTable.css:37）。データのセルには nowrap が無い。日本語はどの文字の間でも折り返せるので、列が細くなると折り返す。
- PO の画面幅の推定（推定。実測ではない）: スクリーンショットの横幅は1999px。左のアイコン列と LINE解析のサイドバーが占める割合は約17.5%。開発での実画面（幅1280）では、同じ部分が約20%（254px）だった。この比から、PO の表示幅は CSS 換算で約1450px と推定した。このため、検証は幅1280と幅1440の2つで行う。
- 試験 SoldOutResultsPanel.test.tsx:
  - :36-39 は列の位置で検査している。cells[3]="BOX"、cells[6]="Past sources"。
  - :40-45 は details の summary を押して、mark・script・memo を検査している。
  - :84-85 は、全行の SourceDetail が常に DOM にある前提で、"Invalid source position" が2件あることを検査している。
- インライン style: eslint（eslint.config.js:40-115）が検査するのは、色・opacity・zIndex・寸法の数値リテラルだけ。whiteSpace と overflowWrap は対象外で、既存の書き方のまま CI を通っている。

AY-2j 変更契約（SoldOutResultsPanel.tsx と、その試験だけを変更する）:
1. 列（columns）:
   - status 列と source 列を削除し、6本にする。並びは product_title・provider・raw_quantity・raw_price・line_posted_at・source_is_active。
   - product_title 列に `width` を指定する。値は前例と同じ px 文字列とし、受入の「1行判定」を満たす最大の値を、実測で決める（候補の初期値は "240px"）。決めた値と、その実測の根拠を design.md に記録する。
   - ほかの列の定義は変えない。
2. Drawer:
   - `const [sourceItem, setSourceItem] = useState<SoldOutItem | null>(null);` を置く。
   - DataTable に `onRowClick={setSourceItem}` を付ける。
   - パネルの末尾に `<Drawer open={sourceItem !== null} onClose={() => setSourceItem(null)} title={t("soldOut.source")}>{sourceItem && <SourceDetail item={sourceItem} />}</Drawer>` を置く。
   - 一覧を再取得するとき（q・scope・offset・reload が変わったとき）は、sourceItem を null に戻す。既存の useEffect の中で、setData(null) と同じ場所で行う。
3. SourceDetail:
   - `<details>` と `<summary>` を外す。中身（dl、invalidSpan の p、pre と mark）は、1文字も変えずにそのまま返す（fragment で包む）。
   - 新しい CSS・クラス・トークン・i18n キーは追加しない。title は既存の soldOut.source を使う。
4. 試験（SoldOutResultsPanel.test.tsx）:
   - :36-39 の列の位置は、列の削除に合わせて番号だけを直す（BOX→2、Past sources→5）。期待する値は変えない。
   - :40-45: 行を押すまでは mark が無いことを検査する。行（"Shared" を含む行）を押したあとは、role=dialog の中に次の3点があることを検査する。
     - mark の textContent が "<script>private</script>" であること（元と同じ値）
     - script 要素が無いこと
     - "Possibly more tomorrow" があること
   - :84-85: 1行目を押したあと、"Invalid source position" が1件、mark が null であることを検査する。2行目に切り替えたときも同じであることを検査する。
   - 追加の it:
     - 見出しに "Status" と "View source" が無いこと
     - Escape と × ボタン（data-testid="drawer-close"）で閉じること（comp-drawer-panel--open が外れる）
     - Enter キーで開くこと
   - 変えた expect と、その理由を一覧にする。
5. 変更しないもの: Drawer・DataTable の金型、CSS、トークン、i18n、soldOutApi.ts、backend、ほかの画面、CI、依存。
6. design.md に、AY-2i の本番反映の記録、本節、実装結果を追記する。

前後表:

| 対象 | 変更前 | 変更後 |
|---|---|---|
| 一覧の列 | 8本（判定・原文表示を含む） | 6本 |
| 原文を見る | 行の中で開き、行が縦に伸びる | 行を押す（Enter でも可）と、右から原文が出る。×・Esc・外側クリックで閉じる |
| 原文の中身 | 原文の商品名・状態語・備考と全文、該当行に色 | 同じ |
| 短い列 | 2行に折り返す | 幅1280と幅1440で1行 |

受入:

| 基準 | 検証方法 |
|---|---|
| 1行判定 | 開発モードの build と preview に、偽ログインと API モックを使う（実データに近いダミー5行: 長い商品名「ワンピースカードゲーム ブースターパック 蒼海の七傑【OP-14】BOX」等、仕入元「提供者I 太郎」、価格「¥174,000」、数量「none」、状態は有効と過去の両方）。幅1280と幅1440それぞれで、各行の provider・raw_quantity・raw_price・line_posted_at・source_is_active のセルについて、Range.getClientRects() の行数（同じ top の矩形をまとめた数）が1であることを JSON に記録する。商品名の列だけは折り返してよい |
| Drawer | 同じ環境で行を押すと、dialog（comp-drawer-panel--open）に原文が出て mark で強調され、Esc で閉じることを JSON に記録する。幅1440で、開いた状態のスクリーンショットと一覧のスクリーンショットを撮る（設計者が目視） |
| 試験 | 契約4の差分。変えた expect と理由の一覧 |
| 品質 | generate を実行したあとの tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook と、CI の必須チェックがすべて成功 |
| 本番 | Deploy が成功。本番 JS に comp-drawer があり、SoldOutResultsPanel の変更が入っている（"soldOut.status" の参照が1件減ったことを、可能な範囲で確かめる）。app と /api/health が 200 |

Architect 自己審査（AY-2j）: APPROVE。同一AI（Opus）による自己審査であり、独立した第二者のレビューではない。外部事例は不要（社内の金型 Drawer と、その onRowClick の前例をそのまま使うため）。
- 根拠:
  - PO の明示の決定が2件ある。
  - 部品は既存の金型だけを使い、新しい CSS・トークン・キーは0。
  - 列の幅は金型の既存の機能を使い、前例と同じ書き方にする。
  - データ・API は変えない。
- 残るリスク（MEDIUM）: 幅の上限だけでは、画面幅によって短い列が1行に収まらないことがある。幅1280か幅1440で1行判定を満たせない場合、担当は止まって実測を報告する。次の手（例: 金型 DataTable に列単位の nowrap を追加する）は、設計者が決める。
- 残るリスク（LOW）: 「原文表示」の列が無くなるので、行を押せることが見た目では分かりにくくなる。行にマウスを乗せたときの表示は、金型の既存の挙動に従う。

維持の仕組み:
- 守り手: SoldOutResultsPanel.test.tsx（列の数、Drawer の開閉、Enter、Esc）、Drawer と DataTable 金型の既存の試験、frontend-check。
- 切戻し: 本 PR の merge commit を revert する（DB への影響なし）。


#### AY-2j 実装結果

実装: 変更契約1〜4のとおり。変更したファイルは SoldOutResultsPanel.tsx とその試験だけ。

決めた width: product_title 列は "250px"。実測（開発モード build と vite preview、偽ログイン、API モック、Chromium、DPR1。ダミー5行。5行目は設計の受入表に追加した、より長い仕入元「株式会社トレジャーアイランド販売部」）。仕入元・数量・価格・投稿日・原文の状態のセルの最大行数（ay2j-oneline.json は250px の最終結果）:

| width | 幅1280 | 幅1440 |
|---|---|---|
| 240px | 1 | 1 |
| 250px | 1 | 1 |
| 260px | 2 | 1 |
| 270px | 2 | 1 |
| 280px | 2 | 1 |
| 320px | 2 | 1 |
| 360px | 2 | 1 |
| 400px | 3 | 1 |
| 480px | 9 | 2 |

10px 刻みで測り、幅1280・1440 の両方で最大行数が1になる最大値は 250px。250px のとき、幅1280 の th 幅は 250・248・121・104・145・108（商品名・仕入元・数量・価格・投稿日・状態）、scrollWidth と clientWidth は 1280 と 1280。幅1440 は 250・302・148・126・177・132、1440 と 1440。商品名セルの行数は 2・2・4・2・2（折り返し可）。

検証（生出力は docs/handoff/design-system-recon/evidence-20260910/ay2j-*）:
- generate: exit 0（ay2j-chk-generate.txt）
- tsc --noEmit: exit 0（ay2j-chk-tsc.txt）
- lint: exit 0（ay2j-chk-lint.txt）
- check:all: exit 0（ay2j-chk-check-all.txt）
- test:coverage --maxWorkers=1: exit 0、80 files・990 tests 成功（ay2i の 989 から +1 = 追加した it 1本。ay2j-chk-coverage.txt）。frontend/coverage は worktree 外へ移動した。
- build: exit 0（ay2j-chk-build.txt）。build-storybook: exit 0（ay2j-chk-storybook.txt）。
- 実画面（ay2j-oneline.json、ay2j-drawer.json、ay2j-list-1440.png、ay2j-list-1280.png、ay2j-drawer-1440.png）: 行を押す前は dialog が閉じていて mark が0件。行を押すと comp-drawer-panel--open が付き、role=dialog、タイトル「原文表示」、mark に該当行（背景 rgb(255, 255, 0)）が出た。Esc で閉じた（幅1280・1440 とも）。GET /tcg/sold-out-results は各幅で1回。

変えた expect と理由（差分は ay2j-test-diff.txt）:
1. cells[3] の "BOX" を cells[2] に（期待値は同じ）。理由: 判定列の削除で列の位置が1つ前にずれた。
2. cells[6] の "Past sources" を cells[5] に（期待値は同じ）。理由: 判定列と原文表示列の削除で位置が1つ前にずれた。
3. details の open が false、summary を押す、detail 内の script が無い、の3つを、「押す前は mark が無い」「"Shared" を含む行を押す」「dialog の中の mark の textContent が "<script>private</script>"」「dialog の中に script が無い」に置き換えた。理由: details と summary を外し Drawer に移したため。mark・script・memo の期待値は元と同じ。memo は dialog の中で検査する。
4. "Invalid source position" が2件ある、の検査を、1行目と2行目を順に押して、dialog の中に1件で mark が無い、に変えた。理由: Drawer は押した行の原文だけを出す（設計の契約4）。
- 追加した it（1本）: 見出しに "Status" と "View source" が無いこと、Enter で開くこと、Escape と × ボタンで閉じること。
- ほかの it の expect は変えていない。

#### AY-2j 本番反映（2026-10-10 記録）

AY-2j の PR #4119 は、merge c035c440b（2026-10-10T13:32:39Z、HEAD e5f0d3ae5）で main に入った。
- 必須チェック: 15件すべて pass（全体 pass 39・skipping 8）。
- Deploy 38056123526: success（13:32:42Z〜13:35:12Z）。
- 本番 JS: 商品名の列の width `250px` あり、Drawer の title は soldOut.source、soldOut.status の参照0件。
- 本番の応答: app・/super-admin/analysis-rules・/api/health はすべて 200。
- GO: POの委任に基づくClaude Opus発行（ADR-1003）。Reviewer の判定は APPROVE（LOW 2件）。
- PO の本番確認（2026-10-11）: 「成功」。
- 既知: 数量・価格の列に出る「none」は、解析（指示書）が「原文に記載なし」を表す文字として保存した値で、画面・API は変換していない（調査 /tmp/CC報告ファイル/super-admin-menu/sold-out-none-recon.md）。扱いは PO の指示により別セッションで対応する。

#### AY-2k 請求書作成・見積作成の明細入力欄の標準化（2026-10-11）

mode: handoff。§AY の一行入力を金型 TextFieldControl へ移す便の続き。PO 方針（一般フォームは標準の見た目）の範囲内。PO 原文（2026-10-11、本セッション）「金型整備に戻る」。GO は ADR-1003 の委任に基づき Claude Opus が発行する。

現在地（origin/main 994543744。調査全文は /tmp/CC報告ファイル/ssot-ay2k/recon.md）:
- 対象は14件。請求書作成 frontend/src/pages/invoice-create/InvoiceCreatePage.tsx:343,350,368,372,385,388,391 の7件と、見積作成 frontend/src/pages/quote-create/QuoteCreatePage.tsx:192,199,217,221,234,237,240 の7件。2画面は共有部品ではなく複製で、明細の7件は同じ形（data-testid の接頭辞だけが invoice-／quote- で異なる）。
- 14件とも明細の表（table.data-table）のセルの中にある。className なし。CSS 規則0（bare input・`.data-table input` の規則も0）で、今はブラウザ既定の見た目（くぼんだ枠・余白ほぼ0）。
- インライン style はすべてトークン（px 直書き0）。
  | 欄 | 配置 | 外観 |
  |---|---|---|
  | name_en（英語名・主） | width 100%、minWidth var(--input-width-product-name) | fontWeight var(--font-weight-semi) |
  | product_name（日本語名・参考） | width 100%、minWidth 同、marginTop var(--space-1) | fontSize var(--font-sm)、color var(--text-secondary) |
  | condition・unit | width var(--input-width-weight) | なし |
  | quantity（number, min=1） | width var(--input-width-qty) | なし |
  | unit_price（number, min=0, step=0.01） | width var(--input-width-year) | なし |
  | weight（number, min=0, step=0.001） | width var(--input-width-weight) | なし |
- 金型 frontend/src/components/TextField.tsx: TextFieldControl は forwardRef（:41）。variant（:33）、size sm|md|lg（standard のみ、:35-39）、style は素通し（:52）。外観は frontend/src/components/FormField.css:47-62（width 100%・padding var(--space-2) var(--space-3)・枠 1px var(--border)・角 var(--comp-input-radius)・文字 var(--font-base)）、sm は :133-140（padding var(--space-1) var(--space-2)・文字 var(--font-sm)・min-height var(--comp-input-height-sm)）。inline の width は金型の width 100% に勝つ。
- 試験依存: CommerceSubmitButtonMigration.test.tsx:67-68,:100-101,:111,:113,:120,:126（testid と、spinbutton の並び順 [0]=数量・[1]=単価）、tests-e2e/quote-create-inventory-search.spec.ts:137,:143（quote-item-row-1-name の値）。class 名の参照0。
- 別枠（本便の対象外）: 共有の InventorySearchBar.tsx:272（1件、両画面に出る。inline の padding を持つ）、見積のみ FedExRateModal.tsx:176,193,210,239（4件、px 直書きの外観あり）。外観の直書きの整理が要るため、それぞれ別の便にする。
- ページ側の生 text 系の総数: 70（groups.cjs で origin/main を再計測）。

設計判断（設計者、2026-10-11）:
- 大きさは size="sm" にする。理由: 1行に入力が7つ並ぶ明細の表で、幅は 70〜90px（数量・単価・重量・状態・形態）。標準 md は左右の余白が var(--space-3) ずつで、数量の欄では数字の見える幅が狭くなり、行の高さも大きく増える。sm は金型に登録済みの大きさで、文字の大きさも今の既定に近い。前例の表のセル（AY-2e #5、1行に1欄）とは並ぶ数が違うため、この判断を変える根拠にはしない。スマホでの 44px の触れる高さは金型の既存規則に従う（PO 決定によりスマホ幅は本便の判定対象外）。
- inline style はすべて残す。配置（width・minWidth・marginTop）は並びを保つため。外観の3つ（name_en の太字、product_name の小さい文字と薄い色）は「英語名が主・日本語名が参考」という意図した区別で、値はすべてトークンのため金型の規則外の直書きには当たらない。product_name の fontSize は sm と同じトークンで、結果は変わらない。

AY-2k 変更契約（2ファイルとその試験以外は変えない）:
1. 14件の `<input` を `<TextFieldControl size="sm"` に置換し、閉じタグの形はそのまま（自己終了）。type・value・onChange・placeholder・min・step・style・data-testid・onChange の中身は逐語で保持。属性の順も変えない（size は最初に置く）。
2. 両ファイルに `import { TextFieldControl } from "../../components/TextField";` を追加（既存の import の並びに合わせる。実際の相対パスは置換前に確認）。
3. CSS・トークン・金型本体・i18n・API・backend・試験・e2e・ほかの画面・InventorySearchBar・FedExRateModal は変更しない。既存の試験が落ちた場合は、試験を直さずに止まって報告する。
4. design.md に、AY-2j の本番反映の記録、本節、実装結果を追記する。

前後表（予定。実画面で確定）:

| 対象 | 変わる項目 |
|---|---|
| 14件 | ブラウザ既定の入力欄 → 金型の標準 sm（薄い灰の枠 1px・余白 var(--space-1) var(--space-2)・角 var(--comp-input-radius)・アプリ書体・文字 var(--font-sm)・背景 var(--bg-surface)・フォーカス時の枠色） |
| 各欄の幅・並び | 変化なし（inline の width・minWidth・marginTop を保持） |
| 英語名の太字、日本語名の小さい文字と薄い色 | 変化なし |
| その他 | 変化0 |

受入:

| 基準 | 検証方法 |
|---|---|
| 並びが保たれる | 開発モードの build と preview に、偽ログインと API モック（明細2行が入る状態）を使い、/invoices/new と /quotes/new を幅1280・1440で、変更前と変更後の全画面スクリーンショットを撮る（DPR2、設計者が目視）。各明細行の14件について getBoundingClientRect の width が前後で ±2px 以内、明細の表の幅が前後で ±2px 以内、表の横はみ出し0（scrollWidth ≤ clientWidth、または変更前と同じ）を JSON に記録する |
| 外観が前後表どおり | 14件の computed style（border・padding・font-size・font-family・border-radius・background・height）を前後で採取し、前後表の項目以外に差が無い。name_en の font-weight と product_name の color・font-size は前後で同じ |
| 非外観属性が不変 | 差分の照合で、14件のタグ名の置換・size="sm" の追加・import の追加以外の差分が0 |
| 置換漏れ0 | groups.cjs の再計測で、ページ側の生 text 系が 70→56 |
| 試験 | 既存の単体試験が全件成功（CommerceSubmitButtonMigration.test.tsx の testid と spinbutton の順を含む）。e2e の testid（quote-create-inventory-search.spec.ts:137,:143）が保持されていることを grep で確認 |
| 品質 | generate を実行したあとの tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook と、CI の必須チェックがすべて成功 |
| 本番 | Deploy が成功。本番 JS の請求書作成・見積作成のチャンクに comp-field__input--sm（または金型の sm のクラス）が入っている。app と /api/health が 200 |

幅375 は PO 決定によりスマホ版で扱うため、判定の対象外（撮影は記録として残してよい）。

Architect 自己審査（AY-2k）: APPROVE（条件: 実画面で並びと幅の保持を実装後に確認）。同一AI（Opus）による自己審査であり、独立した第二者のレビューではない。外部事例は不要（既存の金型を前例どおり使うため）。
- 根拠: 対象14件を file:line・置き場所・style つきで確定。CSS 規則0・class 依存0。inline はすべてトークン。試験の依存（testid・number の順）は属性の逐語保持で守れる。データ・配線・トークンは変えない。
- 残るリスク（MEDIUM）: 金型の枠と余白が付くため、狭い欄（数量 var(--input-width-qty)）で数字の見える幅が今より狭くなる。幅1280・1440のスクリーンショットで、4桁の数量と「12345.67」の単価が欄の中で切れずに見えるかを確かめ、切れる場合は担当は止まって実測を報告する（次の手は設計者が決める）。
- 残るリスク（LOW）: 行の高さが少し増える（min-height var(--comp-input-height-sm)）。

維持の仕組み:
- 守り手: frontend/src/components/TextField.test.tsx、CommerceSubmitButtonMigration.test.tsx、ui-governance、design-token-guard、frontend-check、ay2k のスクリーンショットと計測 JSON（evidence）。
- 守っていないもの: 残るページ側の生 text 系 56（InventorySearchBar 1・FedExRateModal 4・保留22を含む）。
- 切戻し: 本 PR の merge commit を revert する（DB への影響なし）。

#### AY-2k 契約改訂（2026-10-11、実装中の実測を受けた設計者判断）

- 設計判断（追記）: 実画面の計測で単価欄（90px）の値 12345.67 が金型 sm の余白と枠で 2px 切れた（scrollWidth 90 / clientWidth 88）。--input-width-year は他の4か所が使うため値を変えず、単価用のトークン --input-width-price（120px）を登録して単価欄2件だけに使う。単価列が 30px 広がり、商品名の列が同じだけ縮む。
- 契約1b: frontend/src/tokens.css の --input-width-year の次の行に `--input-width-price: 120px;` を追加。請求書・見積の unit_price（type=number step=0.01）2件の style だけを `{ width: "var(--input-width-price)" }` に変える。他の12件・他の属性は逐語保持。
- 契約2（実物との食い違いの記録）: TextFieldControl の import は両ファイルに既存（frontend/src/pages/invoice-create/InvoiceCreatePage.tsx:27、frontend/src/pages/quote-create/QuoteCreatePage.tsx:32）。追加0行。
- 契約3の改訂: トークン登録先 docs/adr/ADR-067-design-token-enforcement.md のトークン表に1行追記（ADR を変更したため node scripts/generate-adr-index.js を実行、docs/adr/README.md に差分なし）。対象ADRに ADR-067 を含める。
- 前後表（追加）: 単価欄の幅 90px → 120px。商品名の列（name_en・product_name）の幅 -30px。ほかの欄の幅・表の幅は変化0。
- 受入（追加・変更）: 単価欄の幅は 90→120px。表の幅は前後 ±2px、横はみ出しは前と同じかそれ以下。単価以外の欄の幅は前後 ±2px（商品名の列は縮み分を除く）。12345.67 でフォーカス無し・有りの両方で scrollWidth <= clientWidth（参考値 123456.78 も記録、合否に含めない）。
- 触るファイル（追加）: frontend/src/tokens.css、docs/adr/ADR-067-design-token-enforcement.md。

#### AY-2k 実装結果（2026-10-11、基準 origin/main 34da7b297）

計測（開発モード build + preview、偽ログイン + API モック、DPR2、明細2行、1行目 数量1234・単価12345.67・長い英語名。前 evidence-20260910/ay2k-measure-before.json、後 ay2k-measure-after.json）:
- 各欄の幅（前→後）: 状態 80→80、形態 80→80、数量 70→70、単価 90→120、重量 80→80。商品名の列 1280幅 325.4→295.4、1440幅 485.4→455.4（-30、単価列の広がり分）。
- 表の幅: 1280幅 1130→1130、1440幅 1290→1290（差0）。document scrollWidth/clientWidth: 1280/1280→1280/1280、1440/1440→1440/1440（横はみ出し 0、前後同じ）。
- 行の高さ: 全欄 19px→30.39px。外観: 枠 2px inset→1px solid rgb(226,232,240)、padding 0→4px 8px、角 0→6px、font 13.33px Arial→13.6px アプリ書体。name_en の font-weight 600→600、product_name の color rgb(74,85,104)・font-size 13.6px→同じ。
- 単価の切れ判定（4画面とも）: 12345.67 フォーカス無し 118/118、有り 118/118（OK）。参考 123456.78 も 118/118。数量 68/68、重量 78/78。初回実装（単価90px）では単価 90/88 で不合格だったため契約1bで改訂した。
- 商品名欄（長い英語名・日本語名のテスト値）は前後とも幅を超える場合は切れる（前 626/321 → 後 652/293、1280幅）。
- 変更前は元々 name_en が切れる状態。

品質（すべて exit 0。evidence-20260910/ay2k-chk-*.txt）: tsc 0、lint 0、check:all 0、build 0、build-storybook 0、unit 試験（npx vitest run --config vitest.unit.config.ts --project unit --coverage --maxWorkers=1）80 files・990 tests 全件成功 exit 0。素の `npx vitest run --coverage` は storybook ブラウザ project が playwright の chromium_headless_shell 未導入で起動失敗（環境要因、ay2k-chk-vitest-all-projects-env-fail.txt）。
置換数: groups.cjs targets 70→56（nested css rules 0、css files 70）。変更した expect 0件。e2e の testid（frontend/tests-e2e/quote-create-inventory-search.spec.ts:137,:143）は保持。
差分: git diff origin/main -- frontend/src は 3 files（14 `<input`→`<TextFieldControl size="sm"` 置換 14行、単価2件の style のトークン変更を同じ行に含む、tokens.css +1）。import 追加 0行。

#### AY-2k 本番反映（2026-10-11 記録）

AY-2k の PR #4125 は、merge 113def4b5（2026-10-10T22:50:36Z、HEAD 7d3f9e4b5。実装 HEAD 5898033009 に、CI に更新後の PR 本文を読ませるための空コミットを足したもの）で main に入った。
- 必須チェック: 15件すべて pass（全体 pass 39・skipping 8）。
- Deploy 38092915511: success（22:50:39Z〜22:53:17Z）。
- 本番: CSS に `--input-width-price:120px`、JS に invoice-item-row・quote-item-row と var(--input-width-price)。app・/invoices/new・/quotes/new・/api/health はすべて 200。
- GO: POの委任に基づくClaude Opus発行（ADR-1003）。Reviewer の判定は APPROVE（LOW 2件）。
- 学び: 新しいトークンを足すと check-new-tokens.js が PR 本文の「### デザイントークン変更時」を求める。frontend-check は PR 本文をイベント時点で読むため、本文を直したあとの再実行では読み直さない。


#### AY-2l 発注管理（/purchase-orders）ページの削除（2026-10-11）

mode: handoff。PO 原文（2026-10-11、本セッション）「https://app.salesanchor.jp/purchase-ordersだが使っていないページなので削除してくれ」。GO は ADR-1003 の委任に基づき Claude Opus が発行する。

範囲の判断（設計者）: PO の指示は「ページ」の削除。画面（frontend）だけを消し、backend の API・DB の表（tenant_xxx.purchase_orders / purchase_order_items）・権限シード・openapi・ダッシュボードの po_pending_count は変えない。データを消す操作は含まない（不可逆のため、別の判断事項として扱う）。

現在地（origin/main 1af58612e。調査全文は /tmp/CC報告ファイル/po-remove/recon.md）:
- Route: frontend/src/App.tsx:53（import）、:264-265 `/purchase-orders`、:393 `/management-center/purchase-orders`（同じページ）。詳細・新規作成のルートは無い（新規作成はモーダル）。
- 入口: frontend/src/components/DesktopShell.tsx:277-286（サイドバー「発注管理」、purchase_orders.view で表示）、:183-188（管理センターのリンク表示条件の OR に purchase_orders.view）、frontend/src/pages/management-center/ManagementCenterPage.tsx:57（左メニュー）、frontend/src/config/routeTitles.ts:27、frontend/src/constants/icons.tsx:268（NAV_ICONS.purchaseOrders。参照は DesktopShell.tsx:283 と試験のモック DesktopShell.test.tsx:77・MobileShell.test.tsx:106 だけ）。モバイルの項目なし。他画面からのリンク 0。
- 専用ファイル: pages/purchase-orders/PurchaseOrdersPage.tsx、PurchaseOrdersFormModal.tsx、tests-e2e/po-pdf-mail.spec.ts、components/AdminMasterSaveButtonMigration.test.tsx（it 2本とも発注）。components/PurchaseAdminEditorButtonMigration.test.tsx は発注の it 3本と import 2行だけが発注（:59 の役割の試験は残す）。
- 削除で孤立する部品: components/InventoryPicker.tsx と InventoryPicker.stories.tsx（import 元は発注モーダルだけ）。
- 残すもの: 共有の金型（Select・Textarea・TextField・ConfirmModal・DataTable・ContentToolbar・Modal）、utils/statusPresentation.ts:108-115 の purchaseOrder 定義（statusPresentation.test.ts:98 と design-preview/StatusSection.tsx:18 が参照）、トークン（すべて他でも使用）、tests-e2e/utils/common-mocks.ts。
- i18n: purchaseOrders は ja・en とも 36 キー。動的キー 0。status_draft/ordered/received/cancelled/error の5キーは statusPresentation が参照するので残す。
- 旧 URL: App.tsx に `path="*"` の受け皿は無い。削除後の /purchase-orders は、ほかの存在しない URL と同じ表示になる（実画面で確認して記録する）。

AY-2l 変更契約:
1. 削除: PurchaseOrdersPage.tsx、PurchaseOrdersFormModal.tsx、InventoryPicker.tsx、InventoryPicker.stories.tsx、tests-e2e/po-pdf-mail.spec.ts、components/AdminMasterSaveButtonMigration.test.tsx。
2. 編集:
   - App.tsx: import 1行と Route 2本（:264-265 の要素一式、:393）を削除。
   - DesktopShell.tsx: サイドバーの発注管理ブロック（直前のコメント行を含む）を削除。showManagementCenter の hasAny から "purchase_orders.view" だけを除く（他の権限・順は保持）。
   - ManagementCenterPage.tsx:57 の発注の項目を削除。
   - routeTitles.ts:27 を削除。
   - icons.tsx:268 の purchaseOrders を削除し、試験のモック DesktopShell.test.tsx:77・MobileShell.test.tsx:106 の purchaseOrders 行も削除。ReceiptOutline の import が他で使われていなければ import からも外す。
   - PurchaseAdminEditorButtonMigration.test.tsx: 発注の it 3本と、それだけが使う import を削除。
   - NavDropdown.stories.tsx:32 は、発注の画面・キー・アイコンを参照していれば同じく直し、ただのサンプル文字列なら触らない（どちらかを記録）。
   - ja.json・en.json: 削除後に参照 0 になる purchaseOrders.* キー、nav.purchaseOrders、products.unitPrice、quotes.selectProduct を両方から同じだけ削除。statusPresentation が参照する5キーは残す。削除前後でキー数が ja=en であること。
3. 変更しない: backend・DB・migrations・openapi・api 型・権限・statusPresentation・トークン・CSS・金型・common-mocks.ts・他の画面。
4. design.md に、AY-2k の本番反映の記録、本節、実装結果を追記。

受入:

| 基準 | 検証方法 |
|---|---|
| 入口が消える | 開発モードの build と preview（偽ログイン・API モック、purchase_orders.view を含む権限）で幅1280。サイドバーに「発注管理」が無い、管理センターの左メニューに発注が無いことを、変更前後のスクリーンショットと DOM の文字列検索（t("nav.purchaseOrders") の訳語の件数 前1以上→後0）で記録 |
| 管理センターの表示条件 | purchase_orders.view だけを持つ権限で、変更前は管理センターのリンクが出て、変更後は出ないこと。ほかの権限（例 staff.view）では前後とも出ること |
| 旧 URL | /purchase-orders と /management-center/purchase-orders を開いた結果を前後で記録し、変更後は /no-such-page と同じ表示であること（例外・白画面のエラーが出ないこと、console error を記録） |
| 参照漏れ0 | `git grep -n "PurchaseOrders\|purchase-orders\|InventoryPicker\|purchaseOrders\." -- frontend/src frontend/tests-e2e` の残りが、statusPresentation の5キー関連・backend 向けでない記述だけであることを列挙 |
| i18n | ja・en のキー数が一致、削除したキーの一覧と、各キーの参照 0 を grep で示す |
| 品質 | generate 後の tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI 必須がすべて成功 |
| 本番 | Deploy 成功。本番 JS に PurchaseOrders のチャンク・"purchase-orders" の Route 文字列が無い（/api/v1/purchase-orders の API 文字列も 0 になる見込み）。app と /api/health が 200 |

Architect 自己審査（AY-2l）: APPROVE。同一AI（Opus）による自己審査であり、独立した第二者のレビューではない。外部事例は不要（前例 #4098・#4107 と同じ削除の型）。
- 根拠: 専用ファイルと入口を git grep で全件確定。共有部品・データ・API・DB は変えない。旧 URL は他の未知 URL と同じ扱いで、実画面で確認する。
- 残るリスク（LOW）: 発注の権限だけを持つ利用者は、管理センターへのリンクが出なくなる（中身が無くなるため意図どおり）。
- 未処理として残すもの（別の判断事項）: backend の発注 API 10本・DB の表2つ・権限シード・ダッシュボードの po_pending_count。

維持の仕組み:
- 守り手: DesktopShell.test.tsx・MobileShell.test.tsx・ManagementCenter の既存試験、i18n のキー一致検査、frontend-check。
- 切戻し: 本 PR の merge commit を revert する（データへの影響なし）。

#### AY-2l 実装結果

基準 origin/main 1af58612e。実画面の計測は開発モード build と preview（偽ログイン・API モック）、幅1280、同じスクリプトを前後で実行（ay2l-measure-before.json、ay2l-measure-after.json）。権限モック (a) purchase_orders.view を含む20権限、(b) purchase_orders.view だけ、(c) staff.view だけ。

| 項目 | 前 | 後 |
|---|---|---|
| (a) サイドバーの「発注管理」件数 | 1 | 0 |
| (a) 管理センター左メニューの「発注管理」件数 | 1 | 0 |
| (b) 管理センターのリンク | 有り | 無し |
| (c) 管理センターのリンク | 有り | 有り |
| /purchase-orders の本文先頭 | 発注ページ（「発注書の作成から受取まで管理します。」） | 空（/no-such-page と同じ） |
| /management-center/purchase-orders の本文先頭 | 管理センター | 空（/no-such-page と同じ） |
| console error（3 URL） | 0 | 0 |

- スクリーンショット: docs/handoff/design-system-recon/evidence-20260910/ay2l-sidebar-before.png、ay2l-sidebar-after.png、ay2l-mc-before.png、ay2l-mc-after.png、ay2l-old-url-after.png。
- 品質（ay2l-chk-*）: tsc・lint・check:all・build・build-storybook・単体試験（79 files・988 tests、coverage、maxWorkers=1）すべて exit 0。
- 削除したファイル 6 本: PurchaseOrdersPage.tsx、PurchaseOrdersFormModal.tsx、InventoryPicker.tsx、InventoryPicker.stories.tsx、po-pdf-mail.spec.ts、AdminMasterSaveButtonMigration.test.tsx。
- 編集: App.tsx、DesktopShell.tsx、ManagementCenterPage.tsx、routeTitles.ts、icons.tsx（purchaseOrders と、これだけが使っていた ReceiptOutline とその import）、DesktopShell.test.tsx、MobileShell.test.tsx、PurchaseAdminEditorButtonMigration.test.tsx（発注の it 3 本・import 2 行に加え、これだけが使う within の import と deferred ヘルパーも除去）、ja.json、en.json。
- i18n: 削除 34 キー（purchaseOrders.* 31、nav.purchaseOrders、products.unitPrice、quotes.selectProduct）。ja・en とも 4693→4659。purchaseOrders ブロックは 36→5（status_draft・ordered・received・cancelled・error。statusPresentation が参照）。各削除キーの参照 0 は ay2l-i18n.txt。
- 参照漏れ grep の残り（ay2l-grep-after.txt）: statusPresentation.ts の 5 キー、locales の purchaseOrders ブロック（その 5 キー）、PurchaseAdminEditorButtonMigration.test.tsx:22 の api モック応答（ロールの試験が使う無害な分岐。契約外のため残した）、NavDropdown.stories.tsx:32 のサンプル文字列。
- NavDropdown.stories の扱い: activePaths のただのサンプル文字列で、発注の画面・キー・アイコンを参照していないため触らない。
- 変更していないもの: backend・DB・migrations・openapi・api 型・権限・statusPresentation・トークン・CSS・金型・common-mocks.ts。

#### AY-2l 本番反映（2026-10-12 記録）

AY-2l の PR #4134 は、merge 2605f6696（2026-10-11T04:55:02Z、HEAD 73f951cdb）で main に入った。
- 必須チェック: 15件すべて pass（全体 pass 39・skipping 8）。
- Deploy 38113097391: success（04:55:04Z〜04:57:40Z）。
- 本番 JS（index-BKWmxAOj.js）: "/purchase-orders"・nav.purchaseOrders・PurchaseOrders・purchase_orders.view の一致0件、purchaseOrders.status_draft 1件（statusPresentation 用に残したキー）。
- 本番の応答: app・/purchase-orders（SPA の外枠）・/api/health はすべて 200。
- GO: POの委任に基づくClaude Opus発行（ADR-1003）。Reviewer の判定は APPROVE（LOW 3件）。

#### AY-2m FedEx 送料比較モーダルの入力欄の標準化（2026-10-12）

mode: handoff。§AY の一行入力を金型へ移す便の続き。PO 原文（2026-10-11、本セッション）「一旦金型登録に戻るページの統合は後で行う」。GO は ADR-1003 の委任に基づき Claude Opus が発行する。

現在地（origin/main 8fa6deb41。調査全文は /tmp/CC報告ファイル/ssot-ay2m/recon-raw.md）:
- 対象は frontend/src/components/FedExRateModal.tsx の生 `<input` 4件（:176 発送元国コード、:193 宛先国コード、:210 重量 kg、:239 宛先郵便番号）と、それぞれの `<label>`（:170-175、:187-192、:204-209、:233-238）。
- 4件の input の style は px 直書き（:183,:200,:217,:246 `width: 80px|80px|100px|160px, padding: "6px 8px", border: "1px solid var(--border)", borderRadius: "4px", fontSize: "13px"`）。label の style も px 直書き（:172,:189,:206,:235 `display:block, marginBottom:4px, fontWeight:500, fontSize:13px`）。
- 入力欄を囲む枠の余白も px 直書き（:167 `marginBottom: 12px`、:168 `gap: 16px, flexWrap: wrap, marginBottom: 8px`、:232 `marginBottom: 16px`）。
- CSS ファイル・className なし（全部 inline）。Modal・Button の金型は使用済み（:20-21）。
- 使用元は見積作成 QuoteCreatePage.tsx:289 の1か所だけ。
- 試験の依存: FedExRateModal.test.tsx:73,:124,:134 は getByLabelText（ラベルの文字と htmlFor の結び付き）、:78-79 は getByDisplayValue と `input.id === "fedex-dest-cc"`。e2e の参照 0。
- 金型 frontend/src/components/TextField.tsx:57-103 の TextField は、ラベル（comp-field__label、htmlFor=id）と TextFieldControl を comp-field（縦並び、gap var(--space-1)、margin-bottom var(--space-4)）で包む。id を渡すとそのまま input の id になる（:68,:92）。style は input に素通し。
- トークン（frontend/src/tokens.css）: --input-width-weight 80px（:425、請求書・見積の明細で sm と組み合わせて使用）、--input-width-price 120px（:427）。80px・100px・160px の「国コード」「郵便番号」用のトークンは無い。

設計判断（設計者、2026-10-12）:
- 金型は TextField（ラベル付き）・大きさは標準 md にする。理由: ここは表のセルではなくモーダルの一般フォームで、PO 方針「一般フォームは標準の見た目」に当たる（AY-2k の sm は1行に7欄並ぶ表のための例外）。ラベルも金型のラベルに変わり、ラベルの px 直書き4件が消える。
- 幅は金型の外側の配置なので、style の width に残し、値はトークンにする（幅の数値は今と同じ。並びを変えない）。md は左右の余白が var(--space-3) ずつで今（8px）より広いため、文字が欄の中で切れないかを実画面で確かめる（受入）。
  - 郵便番号（160px）は、幅金型の正式な段 --field-w-sm（160px）を使う。新しいトークンは作らない。
  - 国コード（80px）と重量（100px）は、同じ値で用途が合う既存トークンが無い。既存の候補は次の理由で使わない。
    - --input-width-weight（80px）は明細の重量用で、国コードとは用途が違う。値も重量の 100px と合わない。
    - --field-w-sm（160px）・--min-width-input-sm（120px）は値が違い、並びが変わる。
  - そのため、新しいトークンを2つ登録する。
    - `--input-width-country-code:    80px;  /* 国コード入力フィールド (FedEx 見積) */`
    - `--input-width-shipping-weight: 100px; /* 発送重量入力フィールド (FedEx 見積) */`
- 囲む枠の px 直書きはトークンに置き換える: :167 の 12px → var(--space-3)。:168 の gap 16px → var(--space-4)、marginBottom 8px は削除（金型の comp-field が下に var(--space-4) を持つため）。:232 の外側の div は削除し、TextField 1つにする（金型の margin-bottom var(--space-4) が今の 16px と同じ）。

AY-2m 変更契約:
1. FedExRateModal.tsx の4組（`<div>` の中の `<label>` と `<input>`）を、それぞれ1つの `<TextField>` に置き換える。
   - label={t("fedexRateModal.originLabel")} など、ラベルの文字は今と同じ t() のキー。
   - id・type・value・maxLength・min・step・placeholder・onChange は逐語で保持（属性の順も保つ）。size は渡さない（md）。
   - style は `{{ width: "var(--input-width-country-code)" }}`（:176,:193）、`{{ width: "var(--input-width-shipping-weight)" }}`（:210）、`{{ width: "var(--field-w-sm)" }}`（:239）だけにする。
   - 3つ並びの組では、外側の `<div>`（:169,:186,:203 の各ラッパー）も TextField に置き換える（TextField 自身が包みの div を持つ）。:232-248 の郵便番号の外側の div も削除し、TextField 1つにする。
   - import に `import { TextField } from "./TextField";` を追加。
2. :167 `marginBottom: "12px"` → `"var(--space-3)"`。:168 → `{{ display: "flex", gap: "var(--space-4)", flexWrap: "wrap" }}`。
3. tokens.css の --input-width-price の次の行に上記2トークンを追加する。
   - docs/adr/ADR-067-design-token-enforcement.md のトークン表に2行を追加する。書き方は AY-2k の --input-width-price と同じにする。
   - ADR-067 を変えたあと、`node scripts/generate-adr-index.js` を実行し、docs/adr/README.md に差分が出たかどうかを記録する（差分があればコミットに含める）。
   - PR 本文には、作成する時点で「### デザイントークン変更時」の節を入れ、check-new-tokens.js が求める4項目を `- [x]` で書く。「既存トークンで代替できないか確認」の項目には、上記の不採用の理由を書く。色のトークンではないので、色の項目はチェックボックスにしない（AY-2k の前例どおり）。
4. 変えないもの: FedExRateModal.tsx の :250 以降（結果の表・バッジ・エラー表示の px 直書きは次の便で扱う）と :1-159 のロジック、Modal・Button、i18n、API、試験、QuoteCreatePage、InventorySearchBar（別の便）、金型本体、backend。既存の試験が落ちたら試験を直さずに止まって報告する。
5. design.md に、AY-2l の本番反映の記録、本節、実装結果を追記。

前後表（予定。実画面で確定）:

| 対象 | 変わる項目 |
|---|---|
| 入力欄4件 | 余白 6px 8px→var(--space-2) var(--space-3)、文字 13px→var(--font-base)、角 4px→var(--comp-input-radius)、背景 var(--bg-surface)、フォーカス時の枠色。幅は今と同じ数値 |
| ラベル4件 | 文字 13px→var(--font-sm)、色→var(--text-secondary)、太さ 500 は同じ（var(--font-weight-medium)） |
| 入力欄と「見積を取得」ボタンの間 | 8px → var(--space-4)（16px） |
| その他（結果の表など） | 変化0 |

受入:

| 基準 | 検証方法 |
|---|---|
| 金型に変わる | 開発モードの build と preview（偽ログイン・API モック）で /quotes/new を開き、FedEx のモーダルを開く。幅1280・1440で変更前と変更後のスクリーンショット（DPR2）。4件の input に class comp-field__input、ラベルに comp-field__label があることを DOM で記録 |
| 文字が切れない | 発送元「JP」、宛先「USA」、重量「12.345」、郵便番号「SW1A 1AA」を入れ、各 input の scrollWidth ≤ clientWidth を前後で JSON に記録する（この4つで合否を決める。切れる場合は担当は止まって実測を報告する）。郵便番号に20文字の値を入れた結果は参考値として記録するだけで、合否に使わない |
| 並び | 3つの欄が1行に並ぶこと（3つの getBoundingClientRect の top が同じ）を前後で記録 |
| 直書き0 | 変更後の FedExRateModal.tsx の、`<Modal` の開始行から `{/* API エラー` のコメントの直前の行までの範囲で、`[0-9]+px` の一致が0件（その範囲を切り出した grep の生出力） |
| 試験 | FedExRateModal.test.tsx が無修正で全件成功。単体試験の全件成功 |
| 品質 | generate 後の tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI 必須がすべて成功 |
| 本番 | Deploy 成功。本番の JS か CSS に --input-width-country-code の参照がある。app と /api/health が 200 |

外部事例: 不要（既存の金型 TextField を前例どおり使う）。

維持の仕組み:
- 守り手: FedExRateModal.test.tsx、TextField.test.tsx、design-token-guard（check-new-tokens.js）、ui-governance、frontend-check。
- 守っていないもの: FedExRateModal.tsx の :250 以降の px 直書き、InventorySearchBar の生 input 1件、ほかの残り。
- 切戻し: 本 PR の merge commit を revert する（DB への影響なし）。

Architect 審査（AY-2m）: 1回目 REVISE（Fable、2026-10-12）。指摘への対応:
- HIGH（20文字の値を合否に使うかが不明）: 合否は4つの値で決め、20文字は参考値にした。
- MEDIUM（--field-w-sm を使わない理由が無い）: 郵便番号に --field-w-sm を採り、新しいトークンは2つにした。
- MEDIUM（直書き0 の範囲の決め方）: 範囲を行番号ではなく、目印になるコードで決めるようにした。
- MEDIUM（PR 本文のトークンの節が契約に無い）: 契約3に追加した。
- LOW（トークン名）: 重量のトークン名を --input-width-shipping-weight にした。コメントには用途を書いた。
- LOW（ADR の索引）: generate-adr-index の実行と、差分の記録を契約3に追加した。
- LOW（ダークテーマ）: 前例と同じく測らない。
Architect 審査（AY-2m）: 2回目 APPROVE（Fable、2026-10-12）。Fable は AI の審査で、PO 承認や人のレビューではない。残った指摘は LOW の2件。
- PR 本文の色の項目に「色トークンは」という文字列を含めない。AY-2k の PR #4125 と同じ書き方にする。
- 日本語のラベルは 80px より広いため、ラベルの幅で枠の幅が決まる。今も同じ決まり方なので、並びは変わらない。並びは受入の「並び」の項目で確かめる。

#### AY-2m 実装結果（2026-10-13）

基準 origin/main 0f3ce723a。実画面の計測は開発モード build と preview（偽ログイン・API モック）、幅1280・1440、同じスクリプト（ay2m-measure.cjs）を前後で実行（ay2m-measure-before.json、ay2m-measure-after.json）。値は1280・1440で同一。入力値は「JP」「USA」「12.345」「SW1A 1AA」。

| 項目 | 前 | 後 |
|---|---|---|
| 入力欄の class | なし（4件） | comp-field__input（4件） |
| ラベルの class | なし（4件） | comp-field__label（4件） |
| 幅（発送元・宛先・重量・郵便番号） | 80・80・100・160 | 80・80・100・160（同じ） |
| 高さ | 29 | 39.609375 |
| 余白 | 6px 8px | 8px 12px |
| 文字 | 13px | 14.4px |
| 角 | 4px | 6px |
| 背景 | rgb(255,255,255) | rgb(255,255,255) |
| scrollWidth/clientWidth（発送元・宛先・重量・郵便番号） | 78/78・78/78・98/98・158/158 | 78/78・78/78・98/98・158/158（すべて scrollWidth ≤ clientWidth） |
| 参考: 郵便番号20文字 | 189/158 | 210/158（参考値・合否に不使用） |
| 発送元・宛先・重量の top | 453・453・453 | 438.390625・438.390625・438.390625（同一） |
| ラベルの文字 | 13px | 13.6px |
| ラベルの色 | rgb(26,32,44) | rgb(74,85,104) |
| ラベルの太さ | 500 | 500 |
| 入力欄の行の下端と「見積もりを取得」ボタンの上端の距離 | 8 | 16 |

- 変更後の郵便番号の枠色は rgb(30,58,138)。入力直後でフォーカスが残っていたため（フォーカス時の枠色）。
- 直書き0: `<Modal` から `{/* API エラー` の直前までの62行で `[0-9]+px` の一致0件（ay2m-px-grep.txt）。
- 変更ファイル: FedExRateModal.tsx、tokens.css（--input-width-country-code 80px・--input-width-shipping-weight 100px）、ADR-067 のトークン表（2行）。
- generate-adr-index: 実行（166件）、docs/adr/README.md の差分なし。
- 品質（ay2m-chk-*）: tsc・lint・check:all・build・build-storybook は exit 0。FedExRateModal.test.tsx は無修正で成功。
- test:coverage（maxWorkers=1）は exit 1。最終実行は `Test Files 3 failed | 80 passed (83)`、`Tests 7 failed | 996 passed (1003)`（ay2m-chk-test-coverage-final.txt）。落ちたのは LeadFormButtonMigration 2件、RoleKnowledgeButtonMigration 4件、StaffFormButtonMigration 1件で、いずれもタイムアウト系。1回目の実行は 3 failed（RoleKnowledgeButtonMigration 2件・SubMenu 1件。ay2m-chk-test-coverage.txt）。
- 不安定な試験の切り分け（ay2m-chk-flaky-isolation.txt）: 落ちた試験から FedExRateModal・tokens.css・input-width・field-w-sm への参照は0件。変更を stash した変更前でも RoleKnowledgeButtonMigration の2件が落ちた。RoleKnowledgeButtonMigration と SubMenu の2ファイルだけを maxWorkers=1 で3回続けて実行すると、3回とも 21 passed。実行時の負荷は load averages 27.49 20.81 18.13。CI の結果を最終の判定にする。
- 証跡: docs/handoff/design-system-recon/evidence-20260910/ay2m-before-1280.png・ay2m-before-1440.png・ay2m-after-1280.png・ay2m-after-1440.png、ay2m-measure-before.json、ay2m-measure-after.json、ay2m-px-grep.txt、ay2m-diff.txt、ay2m-chk-*.txt。

#### AY-2m 本番反映の記録（2026-10-13）

- PR #4181、merge b718adf5b（2026-10-12T17:34:22Z）、PR の HEAD 093afa4c6。必須チェック 15/15。
- Deploy 38285107337 success（17:34:25Z〜17:36:57Z）。
- 本番の CSS/JS に新トークン2件（--input-width-country-code、--input-width-shipping-weight）あり。app と /api/health は 200。
- GO は ADR-1003 の委任（Claude Opus が発行）。Reviewer（Fable）APPROVE。


#### AY-2n 在庫検索バー（InventorySearchBar）の入力欄の標準化（2026-10-13）

mode: handoff。§AY の一行入力を金型へ移す便の続き。PO 原文（2026-10-13、本セッション）「後で反映させるので並行して進めている金型の部品に置き換える作業を進めてくれ」。GO は ADR-1003 の委任に基づき Claude Opus が発行する。

現在地（origin/main 5cb680d05。調査全文は /tmp/CC報告ファイル/ssot-ay2n/recon-raw.md）:
- 対象は frontend/src/components/InventorySearchBar.tsx:272-287 の生 `<input type="text">` 1件。請求書作成（InvoiceCreatePage.tsx:410-414、testIdPrefix="invoice-add-search"）と見積作成（QuoteCreatePage.tsx:259-263、"quote-add-search"）の2画面に出る共有部品。2画面とも外側の div で幅 `min(100%, 40rem)`。
- input の style は :285 `{ flex: 1, minWidth: "var(--min-width-input-sm)", padding: "var(--space-6px) var(--space-2)" }`（px 直書き0、トークンのみ）。className なし。
- ref: inputRef（:119）を :126-127 で getBoundingClientRect（候補一覧の位置と幅）、:152 で contains（外側クリック判定）に使う。
- 金型: TextFieldControl（frontend/src/components/TextField.tsx:41-54）は forwardRef で ref を input に渡せる。ラベル付きの TextField（:57）は ref を受けないため使えない。
- variant: "search"（FormField.css:359-377）は左に虫眼鏡アイコンを重ねる前提の左余白（約 36px）を持つ。InventorySearchBar にはアイコンが無い。既存の search 利用は InboxConversationList.tsx:75 だけで、アイコンを `.inbox-search-icon` で重ねている。
- 試験: 単体試験の参照0。e2e tests-e2e/quote-create-inventory-search.spec.ts:94-133 が testid（-input・-op-and・-op-or・-result-N）、placeholder 属性、aria-pressed、fill に依存。stories 3件は testid 非依存。
- 横の AND/OR の切り替え（:288-330、生 `<button>` 2つ）は、2択切り替えの金型が無く、check-ui-governance.js も `<button` を検出しない（:332 は select・input・tab）。

設計判断（設計者、2026-10-13）:
- 金型は TextFieldControl の standard・md（size 指定なし）。理由: 一般フォームは標準の見た目（PO 方針、AY-2m と同じ）。search 変種はアイコン前提の左余白を持つため、アイコンの無いこの欄では余白だけが広がる。アイコンを足すのは見た目の追加になるので本便ではしない。
- inline style は配置の `flex: 1` と `minWidth: "var(--min-width-input-sm)"` だけ残し、外観の `padding` は消す（金型の余白に任せる）。
- AND/OR の切り替えは本便の対象外（2択切り替えの金型の新設は PO 許可が要る＝docs/CC_UI_GOVERNANCE.md:14。CI の検出対象でもない）。残件として記録する。
- 候補一覧（portal）・ドロップダウンの位置計算・JS 内の px 計算（:363-368）も対象外。

AY-2n 変更契約:
1. InventorySearchBar.tsx:272 の `<input` を `<TextFieldControl` に置換（自己終了の形はそのまま）。ref・type・value・onChange・onFocus・onKeyDown・disabled・placeholder・data-testid・aria-label は逐語で保持し、属性の順も変えない。style は `{{ flex: 1, minWidth: "var(--min-width-input-sm)" }}` にする（padding を削除）。
2. import に `import { TextFieldControl } from "./TextField";` を追加（既存の並びに合わせる）。
3. 変えないもの: AND/OR の切り替え、候補一覧、位置計算、InvoiceCreatePage・QuoteCreatePage、金型本体、CSS、トークン、i18n、試験・e2e、backend。既存の試験が落ちたら試験を直さず止まって報告。
4. design.md に AY-2m の本番反映の記録、本節、実装結果を追記。

前後表（予定。実画面で確定）:
| 対象 | 変わる項目 |
|---|---|
| 検索欄 | 余白 var(--space-6px) var(--space-2) → var(--space-2) var(--space-3)、文字 → var(--font-base)、枠 1px var(--border)・角 var(--comp-input-radius)・背景 var(--bg-surface)・フォーカス時の枠色（金型の standard） |
| 欄の幅・並び・候補一覧の幅 | 変化なし（実測で確認） |
| AND/OR の切り替え・候補一覧 | 変化0 |

受入:
| 基準 | 検証方法 |
|---|---|
| 金型に変わる | 開発モードの build と preview（偽ログイン・API モック）で /quotes/new と /invoices/new を幅1280・1440で開き、検索欄に class comp-field__input があることを DOM で記録。変更前と変更後のスクリーンショット（DPR2、検索欄と AND/OR と候補一覧が見える状態） |
| 並び・幅 | 検索欄と AND/OR の切り替えの getBoundingClientRect（top・left・width・height）を前後で JSON に記録。検索欄の幅の差が ±2px 以内、AND/OR の位置の差が ±2px 以内（高さは金型の余白で変わってよい。値を記録） |
| 候補一覧 | 「ポケモン」等の2語を入力して候補一覧を開き、一覧の left・top・width を前後で記録。left と width の差 ±2px 以内、top は検索欄の下端+2px のまま（:126-127 の計算どおり） |
| 外側クリック | 候補一覧を開いた状態で検索欄の外を押すと閉じ、検索欄の中を押しても閉じないこと（前後で同じ） |
| 試験 | 単体試験の全件成功。e2e quote-create-inventory-search.spec.ts を実行（実行できない場合は理由を記録）し成功。testid・placeholder・aria-pressed の保持を grep で確認 |
| 品質 | generate 後の tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI 必須がすべて成功 |
| 本番 | Deploy 成功。本番 JS の該当チャンクに comp-field__input と testIdPrefix の "-input" がある。app と /api/health が 200 |

外部事例: 不要（既存の金型 TextFieldControl を前例 AY-2k・AY-2m と同じ型で使う）。

維持の仕組み:
- 守り手: tests-e2e/quote-create-inventory-search.spec.ts、TextField.test.tsx、scripts/check-ui-governance.js、frontend-check。
- 守っていないもの: AND/OR の生 button 2つ（2択切り替えの金型が無い）、FedExRateModal の API エラー以降の px 直書き。
- 切戻し: 本 PR の merge commit を revert（DB 影響なし）。

改訂 1（2026-10-13、Fable 設計審査 REVISE への対応。上の記述より優先）:
- HIGH（受入の AND/OR の位置）: 金型の余白で検索欄の高さが約 29→約 39.6px に変わり、親が alignItems:center のため AND/OR の top は下がる（設計どおり）。受入の「並び・幅」を次に書き換える: 検索欄の left・width と AND/OR の left・width の差が ±2px 以内。AND/OR の縦の中心と検索欄の縦の中心の差が前後とも ±2px 以内（中心がそろったまま）。top と height は値を記録するだけ。
- MEDIUM（AND/OR を対象外にする理由）: 「2択切り替えの金型が無い」は不正確。Button の variant="tab"（Button.tsx:7,30,55,65、active で aria-pressed。用途は表示切替・ソート＝page-header-v2/design.md:15,50）がある。AND/OR に使うと切り替えの見た目が変わる（枠で囲んだ2つ並びから tab の見た目へ）ため、前後表と PO の確認が要る別の便とする。本便では触らない。
- MEDIUM（e2e が CI で動かない）: .github/workflows/e2e.yml:207 で Playwright のジョブは `if: false`、:104-105 に arm64 で chromium が動かない記載。受入に preview での代替の観測を足す: 2語を入力して AND を押すと and の aria-pressed=true・or=false、候補を1つ選ぶと見積の明細（quote-item-row-1-name）に値が入る（請求書は invoice-item-row-1-name 相当の testid を実物で確認して同じ観測）。e2e は手元で実行できれば実行し、できなければ理由を記録する。
- LOW（方針との対応）: design.md:2391「一般フォームは標準・検索バーは種類登録」は、AY-2a（:2411-2412）で search 変種を受信箱の検索（G32 .search-input-field）に限ったもの。InventorySearchBar はその組に無く、アイコンも無いので standard にする。
- LOW（前後表）: 前後表に font-family（ブラウザ既定→inherit）、line-height（normal→var(--line-height-base)）、高さ（約29→約39.6px、実測で確定）を足す。
- 受入の前提（再審査 r2 の注記）: /invoices/new は既定 mode="quote"（InvoiceCreatePage.tsx:75）で検索欄が出ない（:252）。`data-testid="invoice-mode-inventory"`（:239）を押してから観測する。候補選択の観測は引き継ぎなし（空行1件）で開く前提で、選んだ候補は見積は `quote-item-row-1-name`、請求書は `invoice-item-row-1-name`（InvoiceCreatePage.tsx:355）に入る。

Architect 審査（AY-2n）: 1回目 REVISE（Fable、HIGH 1・MEDIUM 2・LOW 2）→ 改訂1 → 2回目 APPROVE（2026-10-13）。Fable は AI の審査で、PO 承認や人のレビューではない。

#### AY-2n 実装結果（2026-10-13）

基準 origin/main 28c3e8e8f。実画面の計測は開発モード build（NODE_ENV=development、VITE_FIREBASE_* はダミー値を前後同じ）と preview（偽ログイン・API モック。在庫検索 API は GET /inventory/search を3候補で返す）、幅1280・1440、DPR2、同じスクリプト（ay2n-measure.cjs）を前後で実行（ay2n-measure-before.json、ay2n-measure-after.json）。/quotes/new と /invoices/new（invoice-mode-inventory を押してから）の4通りで値は同一。入力は「ポケモン カード」。

| 項目 | 前 | 後 |
|---|---|---|
| 検索欄の class | なし | comp-field__input |
| 検索欄の left・width（4通りとも） | 102・355.625 | 102・355.625（差 0） |
| 検索欄の高さ | 31 | 39.609375 |
| 検索欄の top | 564.84375（quote 1280） | 564.84375（差 0） |
| AND の left・width | 466.625・128.125 | 466.625・128.125（差 0） |
| OR の left・width | 594.75・146.25 | 594.75・146.25（差 0） |
| AND/OR の top（quote 1280） | 565.84375 | 570.140625（高さ29のまま。中心がそろったまま下がった） |
| 検索欄と AND/OR の縦中心の差 | 0 | -0.0078（AND・OR とも） |
| 候補一覧の left・width | 102・720 | 102・720（差 0） |
| 候補一覧の top − 検索欄の下端 | 2 | 2 |
| 余白 | 6px 8px | 8px 12px |
| 文字 | 13.3333px | 14.4px |
| font-family | Arial | 金型の inherit（システムフォント） |
| line-height | normal | 21.6px |
| 枠 | 2px inset rgb(118,118,118) | 1px solid rgb(226,232,240) |
| 角 | 0px | 6px |
| 背景 | rgb(255,255,255) | rgb(255,255,255) |

| 判定基準（改訂1） | 結果 |
|---|---|
| 検索欄 left・width の差 ±2px | 差 0（4通り）合格 |
| AND/OR の left・width の差 ±2px | 差 0 合格 |
| 縦中心の差が前後とも ±2px | 前 0、後 -0.0078 合格 |
| 候補一覧 left・width の差 ±2px、top は検索欄下端+2px | 差 0、+2 合格 |
| 検索欄に class comp-field__input | 4通りとも あり 合格 |
| 検索欄内クリックで閉じない／外側クリックで閉じる | 前後とも 閉じない（true）／閉じる（false） 合格 |
| AND 押下 | 前後とも and aria-pressed=true・or=false（押下前は false・true） |
| 候補選択 | 前後とも quote-item-row-1-name・invoice-item-row-1-name の value が「ポケモンカード テスト箱A」 |
| 検索 API の呼び出し | 前後とも op=or の後に op=and（同じ URL） |

- top・height は値の記録のみ（検索欄の高さ 31→39.609375、AND/OR の top は +4.3、候補一覧の top は +8.61。検索欄の高さの増加分）。
- スクリーンショット: ay2n-before-{quote,invoice}-{1280,1440}.png、ay2n-after-{quote,invoice}-{1280,1440}.png。after-quote-1280 を目視し、検索欄・AND/OR・候補一覧に崩れなし。
- 変更ファイル: frontend/src/components/InventorySearchBar.tsx（import 1行、<input → <TextFieldControl、style の padding 削除）だけ。
- 保持の grep（ay2n-grep.txt）: data-testid={`${testIdPrefix}-input`}（:285）、placeholder={placeholderText}（:284）、aria-pressed 2件（:306,:322）。
- 品質（ay2n-chk-*）: generate:icon-sizes・generate:api-types の後、tsc・lint・check:all・build・build-storybook は exit 0。
- test:coverage（maxWorkers=1）は exit 1。`Test Files 7 failed | 81 passed (88)`、`Tests 24 failed | 1013 passed (1037)`（ay2n-chk-test-coverage.txt）。落ちたのは LeadFormButtonMigration 14件、BotFormButtonMigration 4件、StaffFormButtonMigration 1件、AllLegacyButtonOperationMigration 1件、UnitIgnorePhrasesPanel 1件、AnalysisRulesPage 2件、ManagementCenterPage 1件。理由は「Test timed out in 5000ms」で、実行時の load averages は 83〜105。落ちた試験に InventorySearchBar の参照は0件。この7ファイルだけを maxWorkers=1 で再実行すると 6 passed、1 failed（ManagementCenterPage の1件がタイムアウト。load 約34、ay2n-chk-rerun-7files.txt）。その1ファイルだけを再実行すると 6 passed（ay2n-chk-rerun-mgmt.txt）。CI の結果を最終の判定にする。
- e2e quote-create-inventory-search.spec.ts: 手元で実行を試みたが、3件とも起動前に失敗（ay2n-chk-e2e.txt）。原文: `browserType.launch: Executable doesn't exist at .../chromium_headless_shell-1217/chrome-headless-shell`（手元の Playwright のブラウザは 1248 のみ）。.github/workflows/e2e.yml:207 で CI の Playwright ジョブも `if: false`。代わりに上の preview での観測（AND の aria-pressed、候補選択で明細に値）を前後で行った。
- 残件: AND/OR の生 button 2つ（Button variant="tab" 化は見た目が変わるため、前後表と PO の確認が要る別の便）。（設計時に挙げた InventoryPicker.tsx:218 は AY-2l 7a2f39c20 で削除済みのため残件ではない。Fable コード審査 MEDIUM-1）
  - 解消済み（AY-2q、下記「AY-2q 実装結果」）。
- 証跡: docs/handoff/design-system-recon/evidence-20260910/ay2n-*。

#### AY-2n 本番反映の記録（2026-10-13）

- PR #4223、merge 701566a9f（2026-10-13T09:28:35Z）。
- Deploy 38376575372 success（09:28:38Z〜09:31:13Z）。
- 本番 main JS assets/index-DHS-HzYc.js で旧 padding の文字列が 0。app と /api/health は 200。
- GO は ADR-1003 の委任（Claude Opus が発行）。Reviewer（Fable）APPROVE。


#### AY-2o 請求書詳細と報酬の入力欄6件の標準化（2026-10-13）

mode: handoff。§AY の一行入力を金型へ移す便の続き。PO 原文（2026-10-13）「後で反映させるので並行して進めている金型の部品に置き換える作業を進めてくれ」、同日の離席時の一任「フロントエンドのパーツもデザイントークンとデザインシステム を遵守して、金型登録のないハードコードを禁止する。…PRマージ、デプロイまで完走させてくれ」。GO は ADR-1003 の委任に基づき Claude Opus が発行する。

現在地（origin/main 0aef04b30。調査全文は /tmp/CC報告ファイル/ssot-ay2o/recon-raw.md と recon-b.md）:
- 生のテキスト系 input は金型本体を除き 51 件（保留 22）。今回の6件は保留ではなく、ページ側の ref 使用0、ui-allow なし。
- A1 frontend/src/pages/invoice-detail/InvoiceDetailPage.tsx:241 `<input readOnly value={invoice.paypal_approval_url} style={{ flex: 1, padding: "var(--space-2)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border)", fontSize: "var(--font-sm)" }} />`。PayPal の顧客支払い URL の読み取り専用表示。親 :236 は flex・gap space-2・alignItems center、兄弟は :242 ButtonLink size="md"（h36）。表示条件は paypal_approval_url が真かつ status≠paid。試験の参照0。
- A2 同 :290-291 `<input style={{ width: "100%", padding: "var(--space-2)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border)" }} value={voidReason} onChange={…} placeholder={t("invoices.voidReasonPlaceholder")} />`。無効化理由の入力（無効化ボタンで開くフォーム）。親は block。試験 frontend/src/components/CommerceNavigationButtonMigration.test.tsx:98-102 が placeholder で参照。
- B1/B2 frontend/src/pages/commissions/CommissionsPage.tsx:141,153、B3/B4 frontend/src/pages/commission-settings/CommissionSettingsPage.tsx:277,289。`<label>年:<input type="number" … style={{ width: "var(--input-width-year)", marginLeft: "var(--space-2)" }} data-testid="…"/></label>`（月は --input-width-month）。月次集計の年・月。親 label、その親は flex・gap space-2・alignItems center。testid は commissions-year/-month、monthly-year/-month（参照0）。同じ設定ページの表 :208 SelectControl・:221 TextFieldControl type=number はどちらも金型 md（h39.6）。
- 6件に当たる CSS 規則は0（祖先に .form-group 等なし）。現状の見た目は A がブラウザ既定 Arial＋inline、B がブラウザ既定（padding 0・2px inset・角0・Arial 13.33px・h19）。
- A1/A2 の `1px solid var(--border)` は金型を通らない枠の直書き（px 1件ずつ）。
- トークン: --input-width-year 90px（tokens.css:429）、--input-width-month 60px（:433）。

設計判断（設計者、2026-10-13）:
- 6件とも TextFieldControl の standard・md（size 指定なし）。理由: 一般フォームは標準（PO 方針、AY-2m・AY-2n と同じ）。B3/B4 は同じ画面の表の入力（:208・:221）が md なので、同画面で高さがそろう。B1/B2 は B3/B4 の複製なので同じ扱い。
- inline style は配置だけ残し外観を消す（AY-2e・AY-2n の規則）:
  - A1: `{{ flex: 1 }}`（padding・borderRadius・border・fontSize を削除）
  - A2: `{{ width: "100%" }}`（padding・borderRadius・border を削除）
  - B1〜B4: 変更なし（width トークンと marginLeft はどちらも配置）
- 新トークンなし。i18n・testid・属性は逐語保持（A1 に aria-label を足すことはしない＝i18n キー追加になり本便の範囲外）。
- 月の欄 60px は md だと内容幅 34px（左右余白 12px×2＋枠 2px）。値「12」が切れないことを実測で確認する。切れた場合は実装を止めて報告（幅トークンの変更は並びを変えるので設計者が判断し直す）。

AY-2o 変更契約:
1. InvoiceDetailPage.tsx:241 の `<input` を `<TextFieldControl` に、style を `{{ flex: 1 }}` に。readOnly・value は逐語、属性の順も変えない。
2. InvoiceDetailPage.tsx:290 の `<input` を `<TextFieldControl` に、style を `{{ width: "100%" }}` に。value・onChange・placeholder は逐語、順も変えない。
3. CommissionsPage.tsx:141,153 と CommissionSettingsPage.tsx:277,289 の `<input` を `<TextFieldControl` に。type・value・min・max・onChange・style・data-testid は逐語、順も変えない。
4. import: 3ファイルに TextFieldControl の import が無ければ既存の並びに合わせて追加（CommissionSettingsPage.tsx と InvoiceDetailPage.tsx は既に import 済みか実物で確認し、重複させない）。
5. 変えないもの: 上記以外の要素、ButtonLink・Button、label、親の div、CSS、トークン、i18n、試験・e2e、backend。既存の試験が落ちたら試験を直さず止まって報告。
6. design.md（docs/specs/design-system/design.md）に AY-2n の本番反映の記録、本節、実装結果を追記。recon.md・design.md を docs/handoff/sales-doc-commission-inputs/ に置く（AY-2n の docs/handoff/inventory-search-input/ と同じ型）。

前後表（予定。実画面で確定）:
| 対象 | 変わる項目 |
|---|---|
| A1・A2 | 余白 8px → 8px 12px、文字 Arial 13.6/13.33px → inherit 14.4px、line-height normal → 1.5、角 4px → var(--comp-input-radius)、高さ 33 → 約39.6。枠の色・太さは同じ値（1px var(--border)）だが金型経由になる |
| B1〜B4 | 余白 0 → 8px 12px、枠 2px inset → 1px solid var(--border)、角 0 → var(--comp-input-radius)、文字 Arial 13.33px → inherit 14.4px、高さ 19 → 約39.6。幅 90/60px は変化なし |
| 並び | A1 と ButtonLink、B の年・月と label の文字は横に並んだまま（縦中心の差 ±2px 以内） |

受入:
| 基準 | 検証方法 |
|---|---|
| 金型に変わる | 開発モードの build と preview（偽ログイン・API モック、/tmp/CC報告ファイル/ssot-ay2o/ay2o-measure.cjs）で /invoices/3・/commissions・/commission-settings を幅1280・1440、DPR2 で開き、6件に class comp-field__input があることを DOM で記録。前後のスクリーンショット |
| 幅・並び | 6件の left・width の差 ±1px 以内（A1 は flex なので兄弟 ButtonLink の left・width も ±1px）。A1 と ButtonLink、B の各欄と親 label の縦中心の差が after で ±2px 以内。top・height は記録のみ |
| 文字が切れない | B の年に 2026・月に 12、A1 に既定のダミー URL、A2 に 30 文字の理由を入れ、scrollWidth ≤ clientWidth。月の欄は focus・hover 状態（数字の上下ボタンが出る状態）のスクリーンショットも撮り、設計者が目視で「12」が欠けないことを確認 |
| 動作 | A2: 無効化ボタンで開き、文字を入れて値が入る、キャンセルで閉じる（前後同じ）。B: 年・月を変えると月次集計の API 呼び出しの query が変わる（前後同じ URL） |
| 横はみ出し | document の scrollWidth == clientWidth（前後とも） |
| 試験 | 単体試験の全件成功（CommerceNavigationButtonMigration.test.tsx を含む）。testid・placeholder の保持を grep で確認 |
| 品質 | generate 後の tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI 必須がすべて成功 |
| 本番 | Deploy 成功。本番 JS に該当画面の testid（commissions-year・monthly-year）と comp-field__input、旧 inline の `border:"1px solid var(--border)"` を持つ input 定義が 0。app と /api/health が 200 |

外部事例: 不要（既存の金型 TextFieldControl を前例 AY-2k・AY-2m・AY-2n と同じ型で使う）。

維持の仕組み:
- 守り手: CommerceNavigationButtonMigration.test.tsx（A2 placeholder）、TextField.test.tsx、scripts/check-ui-governance.js（pages の生 input の増加を検出。ただし number 型は検出対象外＝:87-90）、frontend-check。
- 守っていないもの: type=number の生 input は check-ui-governance.js が検出しない（別便で検出範囲の拡張を検討）。一覧画面の検索欄5件（search 変種か standard かの方針判断が要る）、AND/OR の生 button、保留 22 件。
- 切戻し: 本 PR の merge commit を revert（DB 影響なし）。

改訂1（2026-10-13、Fable 設計審査1回目 REVISE への対応。本文と食い違う所は改訂1が優先）:
- LOW-1 行番号の訂正: A1 の親の flex div は InvoiceDetailPage.tsx:240（:236 は表示条件）。number 型を検出しない根拠は scripts/check-ui-governance.js:213-218 isDetectableInput（:87-90 ではない）。トークンは frontend/src/tokens.css:429・:433。
- LOW-2 import の確定: CommissionsPage.tsx だけに `import { TextFieldControl } from "../../components/TextField";` を追加する（既存 import 文の並びに合わせ、実際の相対パスは同ファイルの他の components import と同じ書き方に従う）。InvoiceDetailPage.tsx:19 と CommissionSettingsPage.tsx:18 は import 済みなので触らない。
- HIGH-1 計測手順の固定（before もこの手順で取り直す）:
  1. 計測スクリプト /tmp/CC報告ファイル/ssot-ay2o/ay2o-measure.cjs を複製して ay2o-measure2.cjs を作り、次を足す。
     - B の4欄: 年に fill("2026")、月に fill("12") を入れてから scrollWidth・clientWidth・getBoundingClientRect を記録。
     - 月の欄: focus 状態と hover 状態のそれぞれで、欄の周り（要素の矩形＋上下左右 8px）を切り出したスクリーンショットを撮る（幅1280・1440、DPR2）。
     - A2: 無効化ボタンで開き、30 文字の理由（例「テスト用の無効化理由です。三十文字ちょうどになるように調整す」＝30文字。実際の文字数を記録）を fill、scrollWidth・clientWidth・value を記録。その後キャンセルで閉じ、A2 が DOM から消えたことを記録。
     - API の記録: page.route で記録する URL を pathname だけでなく pathname＋search（query 込み）にする。B は年・月を変えた後に呼ばれた月次集計 API の URL を記録。
  2. 実装担当は、新しい作業ツリーで「変更前のコード」のまま build・preview して before を取り、次に変更を入れて同じスクリプトで after を取る。出力先は /tmp/CC報告ファイル/ssot-ay2o/before2/ と after/。
  3. 判定: 月「12」・年「2026」・A2 の30文字・A1 の URL で scrollWidth ≤ clientWidth（A1 だけは URL の長さ次第で切れて表示されるのが readOnly の一行欄の通常動作なので、before と after で scrollWidth>clientWidth の真偽が同じであることを基準にする。before の実測では 1020/1020・1180/1180 で切れていない）。月 focus/hover の画像で「12」の2文字が欠けずに見えることを設計者が目視で判定。API の URL（query 込み）が before と after で同一。
  4. 分岐（LOW-3）: 月「12」が after で切れた場合は実装を commit せずに止めて報告する。設計者が次のどちらかを選び直す — (a) 月だけ size="sm"（同じ画面の md と高さがそろわなくなる）、(b) --input-width-month を広げる（前後表と並びが変わる）。担当は自分で選ばない。
- MEDIUM-1 本番の判定文字列の差し替え: 本番の main JS で (1) `padding:"var(--space-2)",borderRadius:"var(--radius-sm)",border:"1px solid var(--border)"` の並びが 0 件（現在 frontend/src では :241・:290 の2件だけがこの並び。実装後に git grep で 0 件を確認してから本番でも 0 件を確認）、(2) `commissions-year`・`monthly-year`・`comp-field__input` がそれぞれ1件以上。3画面は App.tsx で静的 import なので main chunk で判定できる。
- LOW-4 記録: A1 は readOnly のまま。金型に readonly 専用の見た目は無く、前後とも通常の入力欄と同じ見た目（変化なし）。
- 基準 SHA: 実装時に origin/main を取り直して記録する。

Architect 審査（AY-2o）: 1回目 REVISE（Fable）→ 改訂1 → 2回目 APPROVE（2026-10-13）。Fable は AI の審査で、PO 承認や人のレビューではない。

#### AY-2o 実装結果（2026-10-13）

基準 origin/main 37194570b。実画面の計測は開発モード build（NODE_ENV=development、VITE_FIREBASE_* はダミー値を前後同じ）と preview（ポート 4180、偽ログイン・API モック）、幅1280・1440、DPR2、同じスクリプト（ay2o-measure2.cjs）を前後で実行（ay2o-measure-before2.json、ay2o-measure-after.json）。計測内容は改訂1の手順1どおり（年 2026・月 12 を fill、月の欄の focus・hover 切り出し、A2 に30文字を fill してからキャンセル、API は pathname＋search を記録）。

幅 1280（left / width / height / scrollWidth÷clientWidth / 親 label（A は兄弟 ButtonLink）との縦中心の差）:

| 対象 | class 前 → 後 | left 前 → 後 | width 前 → 後 | height 前 → 後 | sw/cw 前 → 後 | 縦中心の差 前 → 後 |
|---|---|---|---|---|---|---|
| A1 | なし → comp-field__input | 91 → 91 | 1022.22 → 1022.22 | 33 → 39.61 | 1020/1020 → 1020/1020 | 0 → 0.01 |
| A2 | なし → comp-field__input | 94 → 94 | 1146 → 1146 | 33 → 39.61 | 1144/1144 → 1144/1144 | - → - |
| B1 年 | なし → comp-field__input | 129.22 → 129.22 | 90 → 90 | 19 → 39.61 | 86/86 → 88/88 | 0.7 → 0 |
| B2 月 | なし → comp-field__input | 254.44 → 254.44 | 60 → 60 | 19 → 39.61 | 56/56 → 58/58 | 0.7 → 0 |
| B3 年 | なし → comp-field__input | 107.22 → 107.22 | 90 → 90 | 19 → 39.61 | 86/86 → 88/88 | 0.7 → 0 |
| B4 月 | なし → comp-field__input | 232.44 → 232.44 | 60 → 60 | 19 → 39.61 | 56/56 → 58/58 | 0.7 → 0 |

幅 1440（left / width / height / scrollWidth÷clientWidth / 親 label（A は兄弟 ButtonLink）との縦中心の差）:

| 対象 | class 前 → 後 | left 前 → 後 | width 前 → 後 | height 前 → 後 | sw/cw 前 → 後 | 縦中心の差 前 → 後 |
|---|---|---|---|---|---|---|
| A1 | なし → comp-field__input | 91 → 91 | 1182.22 → 1182.22 | 33 → 39.61 | 1180/1180 → 1180/1180 | 0 → 0.01 |
| A2 | なし → comp-field__input | 94 → 94 | 1306 → 1306 | 33 → 39.61 | 1304/1304 → 1304/1304 | - → - |
| B1 年 | なし → comp-field__input | 129.22 → 129.22 | 90 → 90 | 19 → 39.61 | 86/86 → 88/88 | 0.7 → 0 |
| B2 月 | なし → comp-field__input | 254.44 → 254.44 | 60 → 60 | 19 → 39.61 | 56/56 → 58/58 | 0.7 → 0 |
| B3 年 | なし → comp-field__input | 107.22 → 107.22 | 90 → 90 | 19 → 39.61 | 86/86 → 88/88 | 0.7 → 0 |
| B4 月 | なし → comp-field__input | 232.44 → 232.44 | 60 → 60 | 19 → 39.61 | 56/56 → 58/58 | 0.7 → 0 |

- 変更ファイル: frontend/src/pages/invoice-detail/InvoiceDetailPage.tsx（A1・A2、style を `{ flex: 1 }`・`{ width: "100%" }` へ）、frontend/src/pages/commissions/CommissionsPage.tsx（import 1行と `<input` → `<TextFieldControl` 2件）、frontend/src/pages/commission-settings/CommissionSettingsPage.tsx（同 2件）。diff は ay2o-diff.txt。
- 6件とも class comp-field__input（前は class なし）。padding 8px 12px、font 14.4px（前は A: 8px・13.6/13.33px Arial、B: 0・13.33px Arial）。
- 判定基準（改訂1 手順3）:

| 判定基準 | 結果 |
|---|---|
| 6件の left・width の差 ±1px 以内 | 差 0（上の表）合格。A1 の兄弟 ButtonLink も left 1121.22・width 121.78（1440 は left 1281.22）で前後同じ |
| 縦中心の差 ±2px 以内（A1 と ButtonLink、B と親 label） | A1 前 0・後 0.01、B 前 0.7・後 0 合格 |
| 月「12」・年「2026」が切れない（scrollWidth ≤ clientWidth） | 月 58/58、年 88/88（3画面×2幅とも）合格。月の focus・hover 画像（ay2o-after-*-month-focus.png・month-hover.png）で「12」の2文字が見える（設計者 Opus が after の commission-settings-w1280-month-focus・commission-settings-w1440-month-hover・commissions-w1440-month-focus を目視、実装担当が commissions-w1280-month-hover を目視。いずれも「12」と上下ボタンが欠けずに表示） |
| A2 の30文字 | 値と文字数 30（期待30）、scrollWidth 1144/1144（1280）・1304/1304（1440）、前後同じ。キャンセルで A2 が DOM から消える（前後とも） |
| A1 の URL | scrollWidth÷clientWidth 1020/1020（1280）・1180/1180（1440）で前後同じ（切れていない） |
| API の URL（query 込み） | 前後同じ: `GET /commissions/monthly?year=2026&month=10` 2回の後、月を12にして `GET /commissions/monthly?year=2026&month=12`（3画面とも）。/commission-settings は `GET /tenant-commission-settings` も前後同じ |
| 横はみ出し | document の scrollWidth == clientWidth（3画面×2幅、前後とも。1280/1280・1440/1440） |
| 保持の grep | testid（commissions-year・commissions-month・monthly-year・monthly-month）と placeholder（invoices.voidReasonPlaceholder）が残っている。旧 padding の並び（`padding: "var(--space-2)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border)"`）は frontend/src で 0 件（ay2o-grep.txt） |

- top・height は値の記録のみ（height は A 33→39.61、B 19→39.61。A1 の top は 205.48→203.98、ButtonLink の top は 203.98→205.78 で、親が alignItems:center のため中心はそろったまま）。
- A1 は readOnly のまま。金型に readonly 専用の見た目は無く、前後とも通常の入力欄と同じ見た目。
- スクリーンショット: ay2o-before2-*.png、ay2o-after-*.png（ページ全体＋月の focus・hover の切り出し＋ A2 入力後）。
- 品質（ay2o-chk-quality.txt）: generate:icon-sizes・generate:api-types・tsc・lint・check:all・build・build-storybook は exit 0。test:coverage（maxWorkers=1）は exit 1: `Test Files 1 failed | 86 passed (87)`、`Tests 1 failed | 1026 passed (1027)`。落ちたのは CommerceNavigationButtonMigration.test.tsx の「paginates inventory with exact GETs and disabled pending boundaries」1件で、原文は `Test timed out in 5000ms`（全件実行中の負荷）。同じファイルを単体で再実行すると 11/11 成功（ay2o-chk-rerun-commerce.txt）。A2 の placeholder を使うテストは成功。
- 残件: type=number の生 input を check-ui-governance.js が検出しない（:213-218）、一覧画面の検索欄5件、AND/OR の生 button。
- 証跡: docs/handoff/design-system-recon/evidence-20260910/ay2o-*。

#### AY-2o 本番反映の記録（2026-10-14）

- PR #4229、merge 47cb55852。
- Deploy 38396603666 success。
- 本番 JS で確認済み。
- GO は ADR-1003 の委任（Claude Opus が発行）。

#### AY-2p 一覧画面の検索欄5件の標準化（2026-10-14）

mode: handoff。§AY の一行入力を金型へ移す便の続き。PO 決定（2026-10-13）: 一覧画面の検索欄5件は「普通の入力欄の型（TextFieldControl standard・md）」にそろえる（検索用の型 variant="search" は使わない）。PO の y 回答による。GO は ADR-1003 の委任に基づき Claude Opus が発行する。

現在地（origin/main d39e251。調査全文は /tmp/CC報告ファイル/ssot-ay2p/recon-raw.md・recon-fieldw.md・recon-searchbar.md、実測は before/measure-before.json と before-table.txt）:
- S1 frontend/src/pages/companies/CompaniesPage.tsx:387-393 `<input type="text" className="search-input field-h-md field-w-md" placeholder={t("companies.searchPlaceholder")} value onChange>`（ContentToolbar left 内）。TextFieldControl import 済み（:30）。
- S2 frontend/src/pages/contacts/ContactsPage.tsx:282-288 `<input type="text" … className="search-input field-h-md field-w-sm">`。直前 :276 に SelectControl field-w-sm。import 済み（:33）。
- S3 frontend/src/pages/inventory/InventoryPage.tsx:384-395 `<input type="search" className="field-h-md field-w-md" data-testid="inventory-search" … onKeyDown>`。兄弟は Button sm ×3。import なし。
- S4 frontend/src/pages/orders/OrdersFilterBar.tsx:32-40 `<input type="search" className="field-h-md field-w-md" aria-label={t("orders.title")} placeholder={t("common.search")} data-testid="orders-search-input">`。e2e 6件が testid で参照（orders-list.spec.ts:154,222 他）。import なし。
- S5 frontend/src/pages/products/ProductsPage.tsx:218-219 親 `<div className="search-bar" style={{display:"flex",gap:"var(--space-4)",alignItems:"center"}}>`、`<input className="field-h-md field-w-sm" type="text" placeholder={t("common.search")} value onChange>`。import なし。
- 5件とも ref・ui-allow なし。`.search-input` に当たる CSS 規則は0（死にクラス）。
- 変更前の見た目: S1〜S4 はブラウザ既定（padding 0・2px inset・角0・13.33px）、高さ 36（field-h-md の min-height）。S5 は components.css:56-65 `.search-bar input`（1px・角4px・min-width 280px）で幅 280（field-w-sm 160 は min-width に負けている）。
- 重要な事実: TextFieldControl は className を input 自身に付ける（TextField.tsx:43-50）。`.comp-field__input{width:100%}`（FormField.css:47-62）は field-size.css より後に読み込まれ詳細度が同じ (0,1,0) なので、`field-w-*` が負ける。実測で `comp-field__input field-w-md` の幅は 301.8（280 にならない）。SelectControl は前例 AW-2b（#4033）の複合セレクタ `.comp-select__control.field-w-*`（field-size.css:13-16）で同じ問題を解決済み。TextFieldControl に field-w-*/field-h-* を渡す既存箇所は 0 件（325 タグ走査）。
- `.search-bar` は ProductsPage の div と、ConditionsPage・ProductCategoriesPage・StatusMasterPage・SuppliersPage・UnitsPage の form（計6）で使う共有クラス。規則は components.css:50-65 のみ（margin-bottom space-4 と `.search-bar input` の外観）。`.search-bar input` は (0,1,1) で `.comp-field__input` に勝つ。

設計判断（設計者、2026-10-14）:
1. 5件とも TextFieldControl standard・md（size 指定なし）。PO 決定どおり。
2. 幅を守るため field-size.css の幅規則に `.comp-field__input.field-w-sm/md/lg` を併記する（AW-2b #4033 の `.comp-select__control.field-w-*`（選択欄）と同じ型を入力欄へ新設。既存の利用0なので影響は本便の5件だけ）。新トークンなし。
3. S5 は親 div の className "search-bar" を外し、input の幅クラスを field-w-sm → field-w-md にする。理由: `.search-bar input` が金型の外観（角4px 等）を上書きするため金型に移らない。共有の components.css は他5画面が使うので触らない。field-w-md（280）にすると現在の実幅 280 が保たれる。外した結果 margin-bottom space-4 も消える（ツールバー内の縦位置が変わる。現状の右スロットとの縦中心差 8px が縮む見込み。実測で記録）。
4. その他の属性は逐語保持（`search-input`・`field-h-md` も残す。どちらも after では効果なし＝死にクラス・min-height 36 < 39.6 だが、外す変更は本便の範囲外）。type="search"・data-testid・aria-label・onKeyDown も保持。
5. 高さは 36 → 39.6 に変わる。兄弟のボタン（28/36）とは高さがそろわないが、同じ行の SelectControl は既に 39.6 で同じ状態。縦中心は flex center でそろう（受入で確認）。

AY-2p 変更契約:
1. frontend/src/components/field-size.css の幅3規則のセレクタ列に `.comp-field__input.field-w-sm`・`…-md`・`…-lg` を追加。12行のコメントに「TextFieldControl の width:100% より優先（§AY AY-2p）」を足す。値・他の規則は変えない。
2. S1〜S4: `<input` を `<TextFieldControl` に。属性・順は逐語。S3・S4・S5 のファイルに `import { TextFieldControl } from "<既存 components import と同じ相対パス書式>/components/TextField";` を既存の並びに合わせて追加（S1・S2 は import 済みなので触らない）。
3. S5: :218 の div から `className="search-bar"` だけ削除（style は残す）。:219 を `<TextFieldControl className="field-h-md field-w-md" type="text" placeholder={t("common.search")} value=… onChange=… />`（field-w-sm→md 以外は逐語）。
4. 変えないもの: components.css、FormField.css、TextField.tsx、tokens、i18n、試験・e2e、兄弟要素、他の5画面の search-bar、backend。既存試験が落ちたら試験を直さず止まって報告。
5. docs: docs/specs/design-system/design.md に AY-2o 本番反映の記録と本節・実装結果を追記。recon.md・design.md を docs/handoff/list-search-inputs/ に置く（AY-2o と同じ型）。証跡は docs/handoff/design-system-recon/evidence-20260910/ay2p-*。

前後表（予定。実画面で確定）:
| 対象 | 変わる項目 |
|---|---|
| S1〜S4 | 余白 0 → 8px 12px、枠 2px inset → 1px solid var(--border)、角 0 → var(--comp-input-radius)、文字 13.33px → 14.4px、高さ 36 → 39.6。幅（280/160/280/280）は変化なし |
| S5 | 角 4px → var(--comp-input-radius)、高さ 36 → 39.6、ツールバー内の縦位置（margin-bottom 消失）。幅 280・余白・枠は同じ値 |

受入:
| 基準 | 検証方法 |
|---|---|
| 金型に変わる | 開発モード build＋preview（偽ログイン・API モック、/tmp/CC報告ファイル/ssot-ay2p/ay2p-measure.cjs、before と同じスクリプト）で5画面×幅1280・1440・DPR2。5件に class comp-field__input があることを DOM で記録。前後のスクリーンショット（設計者が目視） |
| 幅 | 5件の width が before と ±1px（280/160/280/280/280）。left も ±1px（S5 は margin 消失で left は不変の見込み、top は記録のみ） |
| 並び | 各欄と同じ行の兄弟（ボタン・select）の縦中心差が after で ±2px 以内（S5 の右スロットは記録し、before 8.00 からの変化を報告） |
| 動作 | 文字入力で value が入り、一覧 API の URL（pathname+search）が before と同一。S3 は Enter で検索が走る（before と同じ URL） |
| 横はみ出し | document の scrollWidth == clientWidth（前後とも） |
| 他画面に影響なし | field-size.css 変更の影響確認として SelectControl の field-w-sm（連絡先 select 160）が after も 160。git grep で `.comp-field__input` と field-w-* を併用する箇所が本便の5件だけ |
| 試験 | 単体試験の全件成功。e2e の orders-search-input（6件）の testid・placeholder（/検索/）を grep で保持確認。horizontal-overflow.spec.ts の対象 /inventory・/orders は計測の横はみ出しで代替 |
| 品質 | generate 後の tsc、lint、check:all、test:coverage（maxWorkers=1）、build、build-storybook、CI 必須がすべて成功 |
| 本番 | Deploy 成功。本番 CSS に `.comp-field__input.field-w-md`、本番 JS に `orders-search-input` と `inventory-search` があり comp-field__input と同じ要素定義。app と /api/health が 200 |

外部事例: 不要（既存の金型 TextFieldControl と field-size の複合セレクタを、前例 AW-2b・AY-2k〜2o と同じ型で使う）。

維持の仕組み:
- 守り手: TextField.test.tsx、e2e orders-*.spec.ts（testid）、horizontal-overflow.spec.ts、scripts/check-ui-governance.js（pages の生 input 増加の検出）、frontend-check。
- 守っていないもの: `.search-bar input`（components.css:56-65）を使う他5画面の form 内入力は生 input/旧外観のまま（別便）。死にクラス search-input と効果のない field-h-md の除去（別便）。→ 前2つは AY-2r で解消。type=number の生 input は check-ui-governance.js:213-218 が検出しない。
- 切戻し: 本 PR の merge commit を revert（DB 影響なし）。

改訂1（2026-10-14、Fable 設計審査 r1 APPROVE の MEDIUM/LOW 反映。本文と食い違う所は改訂1が優先）:
- MEDIUM-1: 幅 768px 未満では FormField.css:443-448 の min-height 44px が field-h-md に勝つため、S1〜S5 の高さは 36→44 になる（打ち消さない＝金型のモバイル既定どおり）。前後表に追記扱い。受入に幅375・DPR2 で5画面の検索欄 height を前後記録する（after は 44±1 を合格、横はみ出し scrollWidth==clientWidth も幅375で前後記録）。
- MEDIUM-2: S1・S3 は左スロットに 39.6 の select が無く、ContentToolbar（ContentToolbar.css:12 min-height 36）が 36→約39.6 に伸び、表の開始位置が約3.6px 下がる見込み。受入に5画面の .content-toolbar の height と一覧（表）先頭の top を前後記録し、差を報告する（S2・S4 は差 ±1px、S1・S3 は +4px 以内、S5 は margin 消失分を記録のみ）。
- LOW-2: 本番の判定を一義にする。本番 JS で生 input のまま残る形 `"input",{type:"search",className:"field-h-md field-w-md"` が 0 件（before の build で S3・S4 の2件あることを実装担当がローカル build で先に確認し、after build で 0 件を確認）。加えて `.comp-field__input.field-w-md` が本番 CSS に1件以上。
- LOW-3: S3・S4・S5 の import は `import { TextFieldControl } from "../../components/TextField";`（S4 は frontend/src/pages/orders/ 配下で同じ深さであることを実物で確認）。
- 基準 SHA: 実装時に origin/main を取り直して記録する。

改訂2（2026-10-14、実装時の想定外1件への設計者判断。根拠 /tmp/CC報告ファイル/ssot-ay2p/w375-cause.md）:
- 事実: 幅375で S2 149→160、S3 149→192。原因は CSS 宣言値ではなく flex の自動最小幅（min-width:auto）で、金型の余白・文字サイズにより入力欄の内容ベースの床が 149→192 になったため（実験: comp-field__input を外すと 149、min-width:0 で 56）。S3 の「詳細フィルタ」は変更前から右端が切れており（可視 47.5/92.5）、変更後は可視 4.5。どちらも祖先 .page-layout-content（frontend/src/pages-layout.css:90 overflow auto）の横スクロールで全体が見え、document の横はみ出しは前後とも無し。幅375でも同じ InventoryPage（App.tsx:206、ShellSwitch の Outlet）。
- 判断: 許容して進める。理由: (1) ボタンが画面に収まらないのは変更前からある在庫ツールバーのスマホ幅の不具合で、本便の変更が原因ではない（変更前も切れていた）。(2) 代わりの対処の min-width:0 は検索欄が 56px まで縮み入力できる幅でなくなるので採らない。(3) ツールバーをスマホ幅で折り返す等の直し方は配置の設計変更で本便の範囲外。
- 維持の仕組みの「守っていないもの」に追加: 在庫一覧のツールバーは幅375でボタンが画面に収まらない（変更前から。別便で折り返し等を設計）。
- 受入の補足: 幅375の width は記録のみ（基準外）。本番判定の JS 文字列はバッククォート形 `` `input`,{type:`search`,className:`field-h-md field-w-md` `` で 0 件（build 出力の書式に合わせる。改訂1 LOW-2 を差し替え）。S3 の Enter 検索は onKeyDown を逐語保持（diff）で確認し、実画面の前後比較は未実施として記録する。

Architect 審査（AY-2p）: Fable 設計審査 r1 APPROVE（MEDIUM 2・LOW 3 を改訂1 に反映、2026-10-14）。Fable は AI の審査で、PO 承認や人のレビューではない。

#### AY-2p 実装結果（2026-10-14）

基準 origin/main 6c8a5955a。実画面の計測は開発モード build（NODE_ENV=development、VITE_FIREBASE_* はダミー値を前後同じ）と preview（ポート 4181、偽ログイン・API モック）、幅1280・1440・375、DPR2、同じスクリプト（ay2p-measure2.cjs）を前後で実行（ay2p-before2-measure.json、ay2p-after-measure.json）。

| 画面 | 幅 | width 前→後 | left 前→後 | 検索欄 height 前→後 | toolbar height 前→後 | 一覧先頭 top 前→後(差) | scrollW/clientW 前→後 | 縦中心差 最大|abs| 前→後 | comp-field__input |
|---|---|---|---|---|---|---|---|---|---|
| companies | 1280 | 280.0→280.0 | 278.0→278.0 | 36.00→39.61 | 36.00→39.61 | 204.1→207.7 (+3.6) | 1280/1280→1280/1280 | 0→0.01 | True |
| companies | 1440 | 280.0→280.0 | 278.0→278.0 | 36.00→39.61 | 36.00→39.61 | 204.1→207.7 (+3.6) | 1440/1440→1440/1440 | 0→0.01 | True |
| companies | 375 | 221.7→221.7 | 24.0→24.0 | 36.00→44.00 | 44.00→44.00 | 342.3→342.3 (+0.0) | 375/375→375/375 | 0→0 | True |
| contacts | 1280 | 160.0→160.0 | 450.0→450.0 | 36.00→39.61 | 39.61→39.61 | 207.7→207.7 (+0.0) | 1280/1280→1280/1280 | 0.01→0.01 | True |
| contacts | 1440 | 160.0→160.0 | 450.0→450.0 | 36.00→39.61 | 39.61→39.61 | 207.7→207.7 (+0.0) | 1440/1440→1440/1440 | 0.01→0.01 | True |
| contacts | 375 | 149.0→160.0 | 137.0→137.0 | 36.00→44.00 | 44.00→44.00 | 342.3→342.3 (+0.0) | 375/375→375/375 | 0→0 | True |
| inventory | 1280 | 280.0→280.0 | 78.0→78.0 | 36.00→39.61 | 36.00→39.61 | 126.0→129.6 (+3.6) | 1280/1280→1280/1280 | 0→0.01 | True |
| inventory | 1440 | 280.0→280.0 | 78.0→78.0 | 36.00→39.61 | 36.00→39.61 | 126.0→129.6 (+3.6) | 1440/1440→1440/1440 | 0→0.01 | True |
| inventory | 375 | 149.0→192.0 | 24.0→24.0 | 36.00→44.00 | 44.00→44.00 | 134.0→134.0 (+0.0) | 375/375→375/375 | 0→0 | True |
| orders | 1280 | 280.0→280.0 | 270.0→270.0 | 36.00→39.61 | 39.61→39.61 | 145.6→145.6 (+0.0) | 1280/1280→1280/1280 | 0.01→0.01 | True |
| orders | 1440 | 280.0→280.0 | 270.0→270.0 | 36.00→39.61 | 39.61→39.61 | 145.6→145.6 (+0.0) | 1440/1440→1440/1440 | 0.01→0.01 | True |
| orders | 375 | 280.0→280.0 | 16.0→16.0 | 36.00→44.00 | 44.00→44.00 | 350.0→350.0 (+0.0) | 375/375→375/375 | 0→0 | True |
| products | 1280 | 280.0→280.0 | 78.0→78.0 | 36.00→39.61 | 55.61→39.61 | 145.6→129.6 (-16.0) | 1280/1280→1280/1280 | 8→0.01 | True |
| products | 1440 | 280.0→280.0 | 78.0→78.0 | 36.00→39.61 | 55.61→39.61 | 145.6→129.6 (-16.0) | 1440/1440→1440/1440 | 8→0.01 | True |
| products | 375 | 280.0→280.0 | 24.0→24.0 | 36.00→44.00 | 60.00→44.00 | 150.0→134.0 (-16.0) | 375/375→375/375 | 8→0 | True |

- 変更ファイル: frontend/src/components/field-size.css（幅3規則に `.comp-field__input.field-w-*` を併記）、frontend/src/pages/companies/CompaniesPage.tsx・contacts/ContactsPage.tsx（`<input` → `<TextFieldControl`）、inventory/InventoryPage.tsx・orders/OrdersFilterBar.tsx（同＋import 1行）、products/ProductsPage.tsx（同＋import 1行、親 div の className "search-bar" 削除、field-w-sm→md）。diff は ay2p-diff.txt。
- 判定: 幅（1280・1440）は5件とも差 0、縦中心差は after で全件 0.01 以内（S5 は前 8.00）、API URL（pathname+search）は15シナリオとも前後一致、document の横はみ出しなし、幅375 の検索欄高さは 36→44、toolbar 高さ・一覧先頭 top は S1・S3 が +3.6、S2・S4 が 0、S5 が -16（margin 消失）。詳細は ay2p-acceptance.md。
- 本番 JS の判定文字列: build 出力はバッククォートで出るため、生 input のまま残る形は `` `input`,{type:`search`,className:`field-h-md field-w-md` `` で判定する（前 dev build 2件、後 dev・本番 build とも 0件）。dist CSS に `.comp-field__input.field-w-md` が1件。
- 幅375 の観測と判断（改訂2、根拠 w375-cause.md）: 検索欄 width は S2 149→160、S3 149→192（他は不変）。原因は CSS の宣言値ではなく flex の自動最小幅（min-width:auto）で、金型の余白・文字サイズにより内容ベースの床が 149→192 になったため（`comp-field__input` を外すと 149、min-width:0 で 56）。S3 の「詳細フィルタ」は変更前から右端が切れており（可視 47.5/92.5）、変更後は可視 4.5。どちらも祖先 `.page-layout-content`（frontend/src/pages-layout.css:90）の横スクロールで全体が見え、document の横はみ出しは前後とも無し。幅375 でも同じ InventoryPage（frontend/src/App.tsx:206、ShellSwitch の Outlet）。設計者判断: 許容（変更前からの在庫ツールバーのスマホ幅の不具合で本便が原因ではない。min-width:0 は検索欄が 56px になり採らない。折り返し等は別便）。
- S3 の Enter 検索: onKeyDown を diff で逐語保持していることを確認した。実画面の前後比較（Enter 単独）は未実施。
- 守っていないもの（追記）: 在庫一覧のツールバーは幅375 でボタンが画面に収まらない（変更前から。別便で折り返し等を設計）。
- 品質（ay2p-quality-exitcodes.txt）: generate・tsc・lint・check:all・test:coverage（maxWorkers=1、Test Files 90 passed・Tests 1052 passed）・build・build-storybook はすべて exit 0。
- 残件: `.search-bar input`（frontend/src/components.css:56-65）を使う他5画面の form 内入力、死にクラス search-input と効果のない field-h-md の除去。→ 解消済み（AY-2r で `.search-bar input` 規則を撤去し、5画面に field-w-md を付け、CompaniesPage・ContactsPage の search-input と field-h-md を除去）。
- 証跡: docs/handoff/design-system-recon/evidence-20260910/ay2p-*（受入判定 ay2p-acceptance.md、幅375 原因調査 ay2p-w375-*）。

#### AY-2p 本番反映の記録（2026-10-14）

- merge d3e832701（2026-10-13T16:42:46Z）、HEAD 28a963d4f。
- Deploy run 38432750689 success（16:45:42Z）。
- 本番 JS（index-BP-20Axk.js）の生 search input（`` `input`,{type:`search`,className:`field-h-md field-w-md` ``）は0件。本番 CSS（index-CTwzgdx9.css）に `.comp-field__input.field-w-md` が1件。
- app と health は HTTP 200。
- GO は ADR-1003 の委任（Claude Opus が発行）。

#### AY-2q 在庫検索バーの AND/OR を金型 Button variant="tab" に置換（2026-10-14）

- 設計: docs/handoff/ay2q-inventory-search-op-tab/design.md（recon.md 併置）。Fable 設計審査 r1 REVISE → r2 APPROVE。PO 決定 2026-10-14「y」。

#### AY-2q 実装結果（2026-10-14）

- 変更ファイル: frontend/src/components/InventorySearchBar.tsx のみ（import 追加、rowRef 追加と候補一覧 top の行基準化（r3）、行 div と群 div に flexWrap:"wrap"、群 div の role を radiogroup から group へ、群 div の opacity 削除、AND/OR を `<Button variant="tab" active disabled onClick data-testid>` へ）。diff は ay2q-diff.txt。
- 設計外の追加: Button に `type="button"` を付けた。Button は type の既定を持たず、InventorySearchBar は QuoteCreatePage.tsx:145 と InvoiceCreatePage.tsx:290 の `<form>` の中にあるため。元の生 button の属性の維持で、無いと押下でフォーム送信になる。
- 見た目の前後（見積作成・実測、dev build、preview。請求書作成も同じ結果）:

| 項目 | 変更前 | 変更後 |
|---|---|---|
| 選択中 | rgb(30,58,138) 背景・白文字・weight 400 | rgb(235,239,248) 背景・rgb(30,58,138) 文字・weight 600 |
| 未選択 | 透明・rgb(26,32,44)・400 | 透明・rgb(74,85,104)・500 |
| hover（1280・1440） | 変化なし | rgb(247,250,252) |
| 高さ（1280 / 375） | 29 / 71 | 36 / 44（375 は縦2段で群 90） |
| padding | 4px 10px | 8px 20px |
| 文字 | 13.33px | 14.4px |
| focus | rgb(0,95,204) auto 1px | rgb(26,32,44) solid 2px、offset 2px |
| 無効時 | 群 opacity 0.6・ボタン 1 | 群 1・ボタン 0.6（枠線は減光しない） |
| 群の幅（1280） | 276.4（検索欄 355.6） | 323.7（検索欄 308.3） |

- 受入結果（全て○）: class は初期 AND=`comp-btn comp-btn--tab`、OR=`... comp-btn--active`。aria-pressed は初期 AND=false・OR=true で、押下で反転。1語以下は両方 disabled、2語で有効。API は op=and / op=or に追従。scrollWidth==clientWidth は 1280/1440/375 で成立し、群 right ≤ 行 right も成立（1280・1440 は 742≤742、375 は 327≤327）。
- 分岐: B1 群 div の opacity を削除（二重減光なし）。B2 行と群の両方に flexWrap（1280・1440 は1行、375 は群が下の行で AND/OR 縦2段、枠は行幅いっぱい・ボタン左寄せ）。B3 型エラーなし。B4 title は群 div に残した。
- B5（設計外の発見・r3 で解消済み）: 幅375 で候補一覧が AND/OR 群に重なっていた。行 div に rowRef を付け、候補一覧の top だけを行の bottom+2 にして解消（left・width は input のまま）。実測（ay2q-after-r3.json）: 幅375 で候補 top が群 bottom 以下（quote 752.84 / invoice 824.84）、AND 中心の最前面は AND 自身、hover は rgb(247,250,252)。幅1280・1440 の候補 top は変更前（input.bottom+2）と差 0。固定値は変更前コードの式からの算出で、変更前ビルドでの再測定はしていない。
- 品質: r2 時点は generate・tsc・lint・check:all・build・build-storybook が exit 0、test:coverage は StaffFormButtonMigration.test.tsx の2件がタイムアウトで 2 failed（単体再実行は 43 passed）。r3 実装後は tsc・lint・check:all・build が exit 0、test:coverage（maxWorkers=1）は 91 files・1054 tests 全て passed で exit 0。
- 品質の証跡の注記: evidence-20260910/ay2q-chk-coverage-tail.txt は r2 時点（2件タイムアウト）の記録。r3 の test:coverage（91 files・1054 tests 全て passed）の末尾は evidence-20260910/ay2q-chk-coverage-r3-tail.txt。
- e2e（quote-create-inventory-search.spec.ts）: 手元で実行不可（`browserType.launch: Executable doesn't exist`、chromium_headless_shell-1217 が無く 1248 のみ）。CI も e2e.yml:207 で `if: false`。aria-pressed の検証は preview 実測を正とした。
- 守っていないもの: check-ui-governance.js は生 `<button>` を検出しない（別テーマ）。
- 証跡: docs/handoff/design-system-recon/evidence-20260910/ay2q-*（ay2q-before-after.md、ay2q-before.json、ay2q-after.json、ay2q-measure.cjs、スクリーンショット）。

#### AY-2q 本番反映の記録（2026-10-14）

- merge 84eda6a4b（2026-10-13T21:56:13Z）、HEAD 5c811b955。
- Deploy run 38474249560 success（21:59:03Z）。
- 本番 JS（index-73R0M4eu.js）で AND/OR は variant `tab`・role `group`。生 op の style 文字列は0件。
- app と health は HTTP 200。
- GO は ADR-1003 の委任。根拠 /tmp/CC報告ファイル/ssot-ay2q/prod/checks.txt。

#### AY-2r 検索フォームの CSS 整理（`.search-bar input` 撤去・死にクラス除去）（2026-10-14）

- 設計: docs/handoff/ay2r-search-bar-css/design.md（recon.md 併置）。Fable 設計審査 r1 APPROVE（改訂1反映）。PO 決定 2026-10-14「金型への登録を全権限委譲」、前例は AY-2p。
- 変更ファイル: frontend/src/components.css（`.search-bar, .filter-bar` と `.search-bar input, .filter-bar select` と stylelint の disable/enable を、`.search-bar { margin-bottom: var(--space-4); }` のみに）、ConditionsPage・ProductCategoriesPage・StatusMasterPage・SuppliersPage・UnitsPage の TextField に `className="field-w-md"`、ContactsPage の `search-input field-h-md field-w-sm` → `field-w-sm`、CompaniesPage の `search-input field-h-md field-w-md` → `field-w-md`。field-size.css・tokens.css・TextField.tsx・FormField.css は触らない。
- 見た目の前後（実測、dev build、preview、幅1280/1440/375）:

| 項目 | 変更前 | 変更後 |
|---|---|---|
| 5画面の検索欄 width | 280 | 280（rect 差 0） |
| 5画面の radius | 4px | 6px（金型標準） |
| 5画面の computed min-width | 280px | auto（規則削除の帰結。描画幅は不変） |
| 5画面の検索欄と検索ボタンの縦中心差 | 7.99（375 は 8） | -0.01（375 は 0） |
| 5画面の height / padding / border / font / color / bg | 39.61（375 は 44）/ 8px 12px / 1px / 14.4px | 同じ |
| Contacts・Companies の rect | — | 差 0 |
| Contacts・Companies の computed min-height（1280・1440） | 36px | auto（field-h-md 除去の帰結。描画高は不変） |
| 検索送信時の一覧 API の search パラメータ（7画面×3幅） | — | 前後一致 |
| scrollWidth / clientWidth（検索欄・document） | 一致 | 一致 |

- 判定の詳細: docs/handoff/design-system-recon/evidence-20260910/ay2r-acceptance.md、ay2r-diff.md、ay2r-before.json、ay2r-after.json。
- 余白が 0 になる理由: 5画面の form は ContentToolbar 内にあり、既存の `.content-toolbar .field-w-md { margin-bottom: 0 }`（frontend/src/components/field-size.css:26-28）が効く。
- 解消したもの: 検索欄と検索ボタンの縦中心差（約8px → 0.01 以内）、検索欄の角丸 4px → 6px（金型標準への統一。見た目が変わる点として記録）。
- 残件: `--input-select-min-w`（frontend/src/tokens.css:355）は本便で参照元 0 の孤児になった（tokens.css は触らない。削除は別便で判断）。→ AY-2u で削除。

#### AY-2r 本番反映の記録（2026-10-14）

- PR #4253、merge 268f02d47c484e0777fda6f35e74bb17813c3522（2026-10-14T00:45:51Z）、最終 HEAD 9602e0118。
- Deploy run 38491999410 success（2026-10-14T00:48:35Z）。
- 本番 CSS index-B9HW14c1.css で `.search-bar input` の規則 0 件、`.content-toolbar .field-w-md` 1 件。app は HTTP 200、health は HTTP 200。
- GO は ADR-1003 の委任。根拠 /tmp/CC報告ファイル/ssot-ay2r/prod/checks.txt。

#### AY-2s 生 input（数量・価格・検索）の TextFieldControl 化（2026-10-14）

- 設計: docs/handoff/ay2s-raw-inputs-mold/design.md（recon.md 併置）。前例は AY-2n・AY-2p。
- 対象6個: InventoryFilterPanel の数量・価格 4個（inventory-qty-min・inventory-qty-max・inventory-price-min・inventory-price-max）、KnowledgeAliasesTab の rules 検索・aliases 検索 2個。いずれも金型 TextFieldControl に置換。値は文字列のまま（onChange 逐語）、type 省略・min="0" は逐語維持。
- 見た目の前後（実測、dev build、preview、幅1280/1440/375）:

| 項目 | 変更前 | 変更後 |
|---|---|---|
| 枠 | 2px inset | 1px solid rgb(226, 232, 240) |
| 角 | 0 | 6px |
| 高さ | 19 | 39.61（375 は 44） |
| 文字 | 13.33px | 14.4px |
| 幅 | 96 / 112 / 480（375 の検索は 327） | 同じ（前後差 0） |
| 一覧 API・検索 API のパラメータ（3幅） | — | 前後一致 |
| scrollWidth / clientWidth（document） | 一致 | 一致 |
| console errors | 0 | 0 |

- C3 の判定（設計者 Opus）: 375 の knowledge-aliases で検索欄と兄弟ボタンの縦中心差が 39.5 → 52 になったが、375 ではボタン群が入力の次の行に折り返している（前後とも）。入力下端からボタン上端までの間隔は前後とも 8px。中心差は入力の高さ増（19 → 44）を反映しただけで、同じ行の整列悪化ではないため停止条件に該当しない。1280/1440 の同一行の差は 0 → -0.01。詳細は docs/handoff/ay2s-raw-inputs-mold/design.md の「r2 追補」。
- 判定の詳細: docs/handoff/design-system-recon/evidence-20260910/ay2s-acceptance.md、ay2s-diff.md、ay2s-before.json、ay2s-after.json。
- 残件:
  - 6個の入力欄に label の関連付けが無い。文言追加＝i18n キー新設を伴う別テーマ。
  - 375 の inventory-qty-min・inventory-price-min の left が -11.83 になる。変更前から同値の既存事象で、本便で新たに生じたものではない。
  - type=number の生 input は check-ui-governance.js の検出対象外（:213-217 isDetectableInput）のまま。

#### AY-2s 本番反映の記録（2026-10-14）

- PR #4254、merge 0661b6e5f8e27a9614cb60cca9cdaf8d2892331f（2026-10-14T01:11:40Z）、最終 HEAD 4f72e3f92。
- Deploy run 38494371702 success（2026-10-14T01:14:23Z）。
- 本番 JS index-QiwA8Abk.js で inventory-qty-min・inventory-price-max が TextFieldControl（生 `input` ではない）で描画される。app は HTTP 200、api/health は HTTP 200。
- GO は ADR-1003 の委任。根拠 /tmp/CC報告ファイル/ssot-ay2s/prod/checks.txt。

#### AY-2t 目標設定ページの数値入力の TextFieldControl 化（2026-10-14）

- 設計: docs/handoff/ay2t-goal-inputs-mold/design.md（recon.md 併置）。前例は AY-2p（複合セレクタで順序依存を避ける）・AY-2s。
- 対象3種: GoalSettingPage の行入力（GoalInputRow、最大16個）、週次指標（AdvisorMetricRow）、月次 KGI（goal-advisor-monthly-kgi）。基底クラス `.gs-input` を撤去し、見た目の正本を金型 FormField.css に一本化。
- 保存済みの見た目は `.comp-field__input.gs-input-saved` と `.comp-field__input.gs-input-saved:focus`（frontend/src/pages/goal-setting/GoalSettingPage.css）で維持。focus 中も枠は success（読み込み順に依らない）。
- 見た目の前後（実測、dev build、preview、幅1280/1440/375・ダーク1280）:

| 項目 | 変更前 | 変更後 |
|---|---|---|
| 背景（未保存） | #f5f7fa（ダーク rgb(15,23,42)） | #fff（ダーク rgb(30,41,59)）＝金型標準 |
| 文字 | 13.6px | 14.4px |
| 行入力の高さ | 33 | 39.61（375 は 44） |
| 月次 KGI・週次指標の高さ | 44 | 44 |
| focus | 枠 accent のみ（週次指標はリングあり） | 枠 accent ＋金型 focus リング |
| 保存済み（focus 中も） | 枠 success・背景 success-bg-subtle | 同じ |
| 幅・角・枠・padding | — | 前後差 0 |
| POST /goals の body・週次指標の自動入力 | — | 前後一致 |
| scrollWidth / clientWidth（document） | 一致 | 一致 |

- 判定の詳細: docs/handoff/design-system-recon/evidence-20260910/ay2t-acceptance.md、ay2t-cmp.txt、ay2t-before.json、ay2t-after.json。
- 残件: GoalInputRow の label に htmlFor が無く入力と関連付いていない（既存事象。別テーマ）。

#### AY-2t 本番反映の記録（2026-10-14）

- PR #4256、merge 23b8292f38f3c82a54c596336f73be399979026a（2026-10-14T01:59:08Z）、最終 HEAD b9561708f。
- Deploy run 38498635643 success。
- 本番 CSS index-DHY1Ra-y.css で `.comp-field__input.gs-input-saved` が 2 件、`.gs-input{` が 0 件。app は HTTP 200、api/health は HTTP 200。
- GO は ADR-1003 の委任。根拠 /tmp/CC報告ファイル/ssot-ay2t/prod/checks2.txt。

#### AY-2u 参照元 0 のトークン `--input-select-min-w` の削除（2026-10-14）

- 設計: docs/handoff/ay2u-orphan-token/design.md（recon.md 併置）。AY-2r で参照元が 0 になった残件（上記 AY-2r の残件行）の解消。
- 変更: frontend/src/tokens.css の `--input-select-min-w: 280px;` 1 行の削除のみ。変更前の `git grep input-select-min-w -- frontend scripts .github` は tokens.css の 1 件だけ（再定義・参照なし）。
- 判定: `audit:unused-tokens`（scripts/check-unused-tokens.js）の件数が 31→30、差分は当該 1 行のみ（evidence-20260910/ay2u-audit.diff）。dev build の CSS 差分は当該 1 行のみ（ay2u-css.diff）。
- 対象外: 残る未使用トークン 30 件の整理（PO 判断事項として残件に残す）。→ PO 2026-10-14「y」で AY-2v へ。

#### AY-2u 本番反映の記録（2026-10-14）

- PR #4257、merge 3829d3f579d72b59a596d60c41a17ccf86fd467d（2026-10-14T03:04:50Z）、最終 HEAD 3d90920bb。
- Deploy run 38504385868 success。
- 本番 CSS index-G2qsX5Ms.css で `input-select-min-w` が 0 件。app は HTTP 200、api/health は HTTP 200。
- GO は ADR-1003 の委任。根拠 /tmp/CC報告ファイル/ssot-ay2u/prod/checks.txt。

#### AY-2v 参照 0 の未使用トークン 18 件の削除（2026-10-14）

- PO 決定: 2026-10-14「y」（未使用トークン 30 件を、参照が 0 件と 1 件ずつ確かめたうえで消す）。
- 設計: docs/handoff/ay2v-unused-tokens/design.md（recon.md 併置）。Fable 設計審査 r1 REVISE → r2 APPROVE。
- 「参照 0」の範囲: frontend（src・tests-e2e・eslint.config.js・scripts）、lp、scripts、.github、docs/specs、docs/adr、DesignSystemPage.tsx の実行時参照。名前境界付き grep（`<name>([^A-Za-z0-9_-]|$)`）で判定。docs/handoff・docs/audits は過去の作業記録として参照に数えない（名前は残る）。
- 削除した 18 件（tokens.css 15 行・index.css 8 行＝:root と :root.force-dark の対）: --cat-import / --cat-discord / --cat-distribution / --cat-inventory / --max-width-modal-sm / --inbox-collapsed-panel-w / --karte-ok-bg / --topnav-email-max-w / --schedule-cell-icon-size / --schedule-min-h / --schedule-mini-col-min-w / --schedule-slot-h（2 か所）/ --schedule-nav-btn-size / --schedule-row-height-compact / --color-blue-100 / --color-amber-50 / --calendar-today-text / --calendar-today-cell-bg。
- 判定: 監査件数 30→12（消えた名前は 18 件と一致、evidence-20260910/ay2v-audit.diff）。dev build の整形 CSS 差分は 23 行の削除のみ（ay2v-css.diff）。画面の見た目は変わらない。
- 残した 12 件と理由（残件）:
  - 実行時参照: --bg-disabled、--accent-bg（DesignSystemPage.tsx の COLOR_TOKENS と check-color-token-sync.js が掲載を要求）。check-unused-tokens.js の EXEMPT_NAMES への追加は別テーマ。
  - ADR-067 の登録表: --modal-commission-w、--modal-detail-max-w、--table-col-min-width（後者は eslint.config.js のエラー文も推奨）。
  - 仕様書: --color-blue-700（本書 §5.1 の命名例）、--size-avatar-sm（visual-language の whatsapp-reproduction-spec.md）、--color-gray-100 / --color-gray-600 / --color-red-700 / --color-amber-800 / --color-border-subtle（docs/specs/design-tokens-ssot/color/calendar/design.md が参照先に指定。計画の現行性は未確認）。
  - index.css の FedEx バッジ色ブロック（ADR-125）の見出しと中身のずれ（残る 7 名のうち 6 名は calendar 計画書由来）。

#### AY-2v 本番反映の記録（2026-10-14）

- PR #4264、merge f353bb437df44fb51fdf891adc59c018b2236d3b（2026-10-14T06:18:27Z）、最終 HEAD bb8718070。
- Deploy run 38521442586 success（2026-10-14T06:21:06Z）。
- 本番 CSS index-2VvoALe1.css で削除した 18 名が 0 件、残す 12 名と --calendar-today-bg・--schedule-allday-row-h は存在。app は HTTP 200、api/health は HTTP 200。
- GO は ADR-1003 の委任。根拠 /tmp/CC報告ファイル/ssot-ay2v/prod/checks.txt。

#### AY-2w 報酬パネルの担当者選択を SelectControl へ移管（2026-10-14）

- PO 決定: 2026-10-14「y」（表の見た目統一と切り離して select だけ先に金型へ）。B1 停止後に 2026-10-14「y」（390px の横 overflow +23px を受け入れる）。
- 設計: docs/handoff/ay2w-commission-select/design.md（recon.md 併置）。Fable 設計審査 r1 REVISE → r2 APPROVE。
- 変更: frontend/src/components/CommissionPanel.tsx の生 `<select>` を `<SelectControl size="sm">`（children モード、属性・選択肢は逐語）へ。import 1 行。試験 1 件を frontend/src/components/SharedButtonMigration.test.tsx に追加（class と、選択時の割り当て API 呼び出し staff_id／空選択で null を固定）。
- 判定: DOM の aria-label・data-testid・value・disabled・option は 8 条件（390/1280 × ja/en × ライト/ダーク）で差分 0。select の見た目は金型 sm（1280px で高さ 19→30.39px、390px で 44px）。
- B1: 390px でモーダル本文（comp-modal-body、overflow-x:auto）の横 overflow が en 263→286px・ja 162→185px（+23px）。英語では select 右端が初期表示で 9.6px 見切れる（新規）。1280px は変化なし。数値は evidence-20260910/ay2w-acceptance.md。
- 残件: 390px の報酬表の横 overflow と見切れ（§AJ 以来の既存＋本便の +23px）は表統一便で直す。scripts/check-ui-governance.js は frontend/src/pages/ 配下のみ検出し components/ の生 select は検出しない（CI 検出範囲は PO 判断事項）。

#### AY-2w 本番反映の記録（2026-10-14）

- PR #4270、merge 2337378c6（2026-10-14T11:30:14Z）。
- Deploy run 38557035113 success（2026-10-14T11:33:13Z）。
- 本番 JS index-BWNDl7Dr.js で、担当者欄（commission-staff-）は SelectControl の呼び出し（size `sm`）。担当者欄の直前に生 select は無い。app は HTTP 200、api/health は HTTP 200（/health は元々その経路が無く 404）。
- 出典 /tmp/CC報告ファイル/ssot-ay2w/prod/checks.txt。

#### AY-2x 配信先フォームの text 入力3件と TextFieldControl の invalid（2026-10-14）

- PO 決定: 2026-10-14「y」（赤枠の機能を足して3つの入力欄を移す。文字 13.6→14.4px・選択中の枠が共通の見た目になる。チェックボックスとボタンは別便）。
- 設計: docs/handoff/ay2x-dist-form-invalid/design.md（recon.md 併置）。Fable 設計審査 APPROVE（/tmp/CC報告ファイル/ssot-ay2x/design-review.md）。
- 変更: frontend/src/components/TextField.tsx の TextFieldControl に `invalid?: boolean`（class comp-field__input--invalid だけを付け、DOM 属性には出さない。aria-invalid は :815 の契約どおり自動付与せず、呼び出し側の明示属性を通す）。frontend/src/components/FormField.css の §5・§7 の selector 一覧に `.comp-field__input.comp-field__input--invalid`（と `:focus`）を足した。frontend/src/features/tcg-distribution/DistributionTargetForm.tsx の生 input 3件（dist-name・dist-spreadsheet-id・dist-sheet-name）を `<TextFieldControl invalid={Boolean(errors.X)}>` へ。frontend/src/features/tcg-distribution/distribution.css の `.dist-input`・`.dist-input:focus`・`.dist-input--error` を削除。試験・story を追加。
- invalid の外観は variant="standard" で保証する。variant が standard 以外のときは、用途別の規則（FormField.css の `.comp-field__input.comp-input--*`）が §5 より後ろにあるため、非 focus 時は variant の border-color が勝つ（focus 時だけ danger）。横展開時は variant ごとに設計する。
- 実測（390/1280 × ja/en × ライト/ダーク、通常・focus・エラー）: 文字 13.6→14.4px、高さ 1280px で 39.75→39.61px・390px で 39.75→44px、focus は outline 2px → box-shadow 3px のリング、エラー枠は #b91c1c（rgb(185, 28, 28)）→ --danger（ライト rgb(229, 62, 62)、ダークは前後とも rgb(248, 113, 113)）。DOM 属性（class 以外）は差分 0、invalid 属性は出ない、ドロワー本文の横 overflow は前後とも 0。数値は docs/handoff/design-system-recon/evidence-20260910/ay2x-acceptance.md。
- 横展開はしない: Select.tsx・Textarea.tsx の invalid、checkbox、ボタンは別便。

#### AY-2x 本番反映記録（2026-10-14）

- PR #4279 merge c1fc79f12（14:06:17Z）。deploy 38577549205 success（14:09:05Z）。
- 本番 CSS index-BGBdy_e3.css に invalid の規則があり、`.dist-input` は 0 件。app は HTTP 200、/api/health は HTTP 200。
- 出典 /tmp/CC報告ファイル/ssot-ay2x/prod/checks.txt。

#### AY-2y 商品マスタ引き出し・原文欄の i18n 化と金型移管（2026-10-15）

- PO 決定: 2026-10-15「y」。Fable 設計審査 r2 APPROVE（/tmp/CC報告ファイル/ssot-ay2y/design-review-r2.md）。
- 設計: docs/handoff/ay2y-analysis-review-i18n/design.md（recon.md 併置）。実測: docs/handoff/design-system-recon/evidence-20260910/ay2y-acceptance.md。
- 変更: frontend/src/features/tcg-analysis-review/ProductMasterDrawer.tsx と SourceRawPane.tsx の全文言を t() 化（キーは tcgAnalysisReview.productMasterDrawer.*・sourceRawPane.*）。入力は TextFieldControl size sm、複数行は TextareaControl sm、ボタンは Button md（原文欄は sm）。閉じるは文字「×」から金型の X アイコンへ。eslint 警告は 74 から 0。
- 原文欄の検索行は2段（ラベル、続いて入力欄とボタン）にした。金型のボタンが広くなり、1行のままだと390px で横にはみ出したため。
- 日本語の文言は変更前と1文字も違わない（実測）。保留は ProductEditPage 14 のみ。

#### AY-2y 本番反映記録（2026-10-15）

- PR #4284 merge 4c9d037ef（20:28:06Z）。deploy 38632319876 success（20:31:00Z）。
- 本番 JS index-BZTUp62l.js に productMasterDrawer キー 59 件。本番 CSS index-oCYK021p.css で `.pmd-actions button{` は 0 件。app は HTTP 200、/api/health は HTTP 200。
- 出典 /tmp/CC報告ファイル/ssot-ay2y/prod/checks.txt。

#### AY-2z 商品編集ページの入力14欄を種類 product-edit へ（2026-10-15）

- 目的: 商品編集ページ（/admin/products/new・/admin/products/:id/edit）の生 input 14件を TextFieldControl の種類 product-edit に移し、保留を 0 にする。見た目は変えない。
- 根拠: frontend/src/company-forms.css:210 の旧コメント「入力枠が薄くて見えない問題の解消（--border → --border-strong で輪郭を明確に）」。2026-10-05 の PO 方針「③商品編集9か所は『枠が薄い』問題があるため保留して別に確認」（上の AY-2a の根拠節）。
- PO 決定: 2026-10-15「Y」（質問「今の濃い枠を『商品編集用の見た目』として共通部品に登録したうえで移す。見た目は今のまま」への回答）。Fable 設計審査 APPROVE（/tmp/CC報告ファイル/ssot-ay2z/design-review.md）。
- 設計: docs/handoff/ay2z-product-edit-inputs/design.md（recon.md 併置）。
- 変更: frontend/src/components/TextField.tsx の `TextFieldVariant` に `"product-edit"`。frontend/src/components/FormField.css に `.comp-field__input.comp-input--product-edit`（と `:focus`）。frontend/src/company-forms.css から input 専用の3規則を削除（詳細度 (0,4,1)/(0,5,1) が種類より強いため同じ便で撤去）。ProductEditPage.tsx の input 14件を `<TextFieldControl variant="product-edit"`。試験と story を追加。
- 実測（390/1280 × ja/en × ライト/ダーク × 通常・focus・hover × 25要素）: computed style・rect・class 以外の DOM 属性の差は 600 組で 0。date 欄の font-family は monospace で前後同じ。数値は docs/handoff/design-system-recon/evidence-20260910/ay2z-acceptance.md。

#### AY-2z 本番反映記録（2026-10-15）

- PR #4291 merge 597a1a80d（00:42:07Z）。deploy 38661528149 success（00:44:45Z）。
- 本番 CSS index-D4n_eRfY.css で `.comp-field__input.comp-input--product-edit` 2 件、`.product-edit-form .form-group input:not(` 0 件（textarea・select の規則は残存、AY-3a で撤去）。app は HTTP 200、/api/health は HTTP 200。
- 出典 /tmp/CC報告ファイル/ssot-ay2z/prod/checks.txt、`gh pr view 4291`、`gh run view 38661528149`。

#### AY-3a 商品編集ページの選択欄9・複数行欄1を種類 product-edit へ（2026-10-15）

- 目的: 商品編集ページの生 select 9件と生 textarea 1件を SelectControl・TextareaControl の種類 product-edit に移し、company-forms.css の商品編集専用規則を 0 にする。見た目は変えない。
- 根拠: 2026-10-05 の PO 方針「③商品編集9か所は『枠が薄い』問題があるため保留して別に確認」（上の AW-2 の根拠節）。AW-2b・AX-2b で独立規則として保留していた分。
- PO 決定: 2026-10-15「Y」（質問「選択欄9個と複数行欄1個を、見た目は今のまま共通部品へ移してよいか」への回答）。Fable 設計審査 r2 APPROVE（/tmp/CC報告ファイル/ssot-pe2/design-review.md）。
- 設計: docs/handoff/ay3a-product-edit-select-textarea/design.md（recon.md 併置）。
- 変更: frontend/src/components/Select.tsx の `SelectVariant`、frontend/src/components/Textarea.tsx の `TextareaVariant` に `"product-edit"`。frontend/src/components/FormField.css に `.comp-select__control.comp-select--product-edit` と `.comp-field__textarea.comp-textarea--product-edit`（各 `:focus` 付き）。select は bare 由来の max-width・background-repeat・background-position を none / revert で戻す。frontend/src/company-forms.css から select・textarea の商品編集規則を削除（詳細度が種類より強いため同じ便で撤去）。ProductEditPage.tsx の select 9件・textarea 1件を金型へ。試験と story を追加。
- 実測（390/1280 × ja/en × ライト/ダーク × 通常・focus・hover × 25要素）: computed style・rect・class 以外の DOM 属性・option の差は 600 組で 0。class は 240 件が設計どおり金型の class に変わった。数値は docs/handoff/design-system-recon/evidence-20260910/ay3a-acceptance.md。
- これで商品編集ページの保留は 0（input 14 は AY-2z、select 9・textarea 1 は AY-3a）。

#### AY-3a 本番反映記録（2026-10-15）

- PR #4300 merge aca4b51bb（2026-10-15T01:53:39Z、`gh pr view 4300`）。
- 本番 CSS index-DDKExstm.css で `.comp-select__control.comp-select--product-edit` 2 件、`.comp-field__textarea.comp-textarea--product-edit` 2 件、`.product-edit-form .form-group select` 0 件、`.product-edit-form .form-group textarea` 0 件。app は HTTP 200、/api/health は HTTP 200。
- 出典 /tmp/CC報告ファイル/ssot-ay3a/prod/checks.txt。

#### AY-3b 切替スイッチ8か所を共通部品 Toggle へ（2026-10-15）

- 目的: 4 種類の旧 CSS（components.css の 40×22、account-settings.css の 44 幅・トークン、schedule.css の 42×24 上書き、使用 0 の .inbox-toggle）で 3 通りに見えていた切替スイッチ 8 か所を、共通部品 Toggle 1 つにまとめる。
- PO 決定: 2026-10-15「Y」。幅は既存トークン --size-toggle-w（44px）。変わる画面と差の大きさはマージ前に実測で PO に見せる。設計審査 r2 APPROVE（/tmp/CC報告ファイル/ssot-toggle/design-review-r2.md）。
- 設計: docs/handoff/ay3b-toggle/design.md（recon.md 併置）。
- 変更: frontend/src/components/Toggle.tsx・Toggle.css（ネイティブ checkbox に role="switch"。枠 44×24、つまみ 18、移動 20、影 --shadow-drop-sm、focus-visible の輪、transition --transition-micro、disabled は --opacity-disabled）。props は checked・onCheckedChange・disabled・id・aria-label・aria-labelledby。className・style は受けない。8 か所（PreferencesSection 1・InboxSettingsModal 4・SchedulePageImpl 1・ScheduleSettingsPage 2）を置き換え。名前の無い 5 か所に隣の文言と同じ既存キーの aria-label（新キーなし）。components.css・account-settings.css・InboxPage.css・schedule.css の旧規則を撤去。tokens.css の --toggle-width・--toggle-thumb-offset・--toggle-translate を削除（参照 0）。--toggle-height・--toggle-thumb-size は残す。
- 契約との違い: 「id/name、翻訳済み label を受け取る」は、8 か所が外にラベル文言を持つため id と aria-label／aria-labelledby で代えた。44×44 の操作領域は未着手（行の高さが変わり、対応トークンも無いため）。
- 実測（本番 CSS と PR の vite build CSS を各 1 本のまま、390/1280 × ライト/ダーク × OFF/ON/focus-visible × 8 か所、1536 値）: 設計 §1.1 の表にない項目（色・display・flex-shrink・input の既定値など）の差は 0。表の幅 +2px の派生として、予定設定（/schedule/settings）の操作欄の幅が +2px、390px の行の scrollWidth が +2px（旧から既にはみ出している行）。数値は docs/handoff/design-system-recon/evidence-20260910/ay3b-acceptance.md。
- 生の切替スイッチの再発は CI では検出しない（check-ui-governance への checkbox 検出追加は別判断）。

#### AY-4a チェック欄の共通部品 CheckboxControl（2026-10-15）

- 目的: 画面ごとにばらばらだったチェック欄の見た目を、共通部品 CheckboxControl 1 つにまとめる土台を作る。本便は部品の新設と、一覧表（DataTable）の選択欄 3 か所（全選択・表の行選択・カード行）の置き換えだけ。
- PO 決定: 2026-10-02 Checkbox/Toggle/Radio の新規金型登録を許可（:1953）。2026-10-15「y」チェック欄の色は全部アプリの基本色 --accent（ライト #1e3a8a・ダーク #5b8dd9）。
- 設計: docs/handoff/ay4a-checkbox/design.md（recon.md 併置）。設計審査 r2 APPROVE。
- 変更: frontend/src/components/CheckboxControl.tsx・CheckboxControl.css（ネイティブ checkbox 1 つ。幅高さ --size-checkbox（sm は --size-checkbox-sm）、cursor、accent-color: var(--accent)、disabled は not-allowed）。props は native 属性に加え size（md/sm）と indeterminate。className・style・type・role は受けない。DataTable.tsx の 3 か所（全選択・表の行選択・スマホのカード行）を置き換え、DataTable.css の .comp-table__check を撤去（未定義の --primary 参照 1 件が消える）。
- 実測（origin/main の DataTable.tsx＋build CSS と作業ツリーの同じもの、390/1280 × ライト/ダーク × 未選択/選択/一部選択）: 差は accent-color の auto → --accent の値だけ。数値は docs/handoff/design-system-recon/evidence-20260910/ay4a-acceptance.md。
- 残り: AY-4b（super-admin 専用 20 件と未使用 4 件）、AY-4c（一般画面 33 件・.form-group input[type=checkbox] と .form-row input:focus の撤去・Inbox の sm・予定のデータ色 dataColor）。生 checkbox の再発検出（check-ui-governance への追加）は別判断。

#### AY-4b super-admin 専用のチェック欄 24 件を金型へ（2026-10-15）

- 目的: super-admin 専用 20 件と、どの画面からも使われていない 4 件の生チェック欄を、金型 Checkbox / CheckboxControl に載せかえる。
- PO 決定: 2026-10-15「y」。金型は役割で分ける。文字と並ぶ欄は label 型 Checkbox（frontend/src/components/Checkbox.tsx）、表の中などの単独の欄は CheckboxControl（frontend/src/components/CheckboxControl.tsx）。色は --accent。画面の前後は実測で PO に見せてからマージ。
- 設計: docs/handoff/ay4b-checkbox/design.md（recon.md 併置）。設計審査 r2 条件付き APPROVE（指摘反映済み）。
- 変更: 24 件（20 ファイル）。Checkbox 22 件、CheckboxControl 2 件（KnowledgeAliasesTab の表の行選択・別名選択）。ExtractionPromptConfigTab は下の TextareaControl との余白を保つため Checkbox を div（marginBottom のトークン参照）で包む。金型が無いことを理由にした ui-allow 2 件（SupplierDetailDrawer の #3564、UnitIgnorePhrasesPanel の #4032）を削除。表の例外の ui-allow 2 件は残す。金型 Checkbox.tsx・CheckboxControl.tsx の中身は変更なし。
- 削除した規則: frontend/src/features/tcg-distribution/distribution.css の `.dist-checkbox-row`、frontend/src/pages/integrations/FedexLabelValidationTab.css の `.lv-check-label`（見出しコメント含む）。`pmd-confirm-check` は規則の無い class で、class 名のみ消えた。新しい class は作らない。
- 実測: origin/main の build CSS と作業ツリーの build CSS を各 1 本のまま、型ごとの実物の親を再現して 390/1280 × ライト/ダーク × 未チェック/チェックを測定。表と画像は docs/handoff/design-system-recon/evidence-20260910/ay4b-measure-compare.txt と ay4b-*.png。
- 残り: AY-4c（一般画面 33 件、.form-group input[type=checkbox] の撤去を含む）。

#### AY-4c-1 一般画面のチェック欄 24 件を金型へ（2026-10-16）

- 目的: 一般画面の生チェック欄 33 件のうち、金型の props でそのまま受けられる 24 件を Checkbox / CheckboxControl に載せかえる。
- PO 決定: 2026-10-15「y」（AY-4b と同じ。文字と並ぶ欄は Checkbox、表の中などの単独の欄は CheckboxControl）。前後は実測で PO に見せてからマージ。
- 設計: docs/handoff/ay4c-checkbox/design.md（recon.md 併置）。設計審査 r2 APPROVE。
- 変更: 24 件（16 ファイル）。Checkbox 19 件、CheckboxControl 5 件（InventoryVisibilityPage・ConditionsPage・ProductsPage の表のセル、Inbox の一括選択 2 件）。ConditionsPage・StatusMasterPage の全幅の欄は gridColumn だけを持つ div で包む。RolesPage の一括 2 件は title を持つ span で包む。
- 削除した規則: frontend/src/pages-layout.css の `.chk-label`（と `.chk-label input[type="checkbox"]`）、frontend/src/pages/inbox/InboxPage.css の `.inbox-bulk-check-all`。
- 実測: docs/handoff/design-system-recon/evidence-20260910/ay4c-measure-compare.txt と ay4c-*.png（AY-4b と同じ作り方）。
- 残り（AY-4c-2）: 9 件（MultiSelect、ContactEditPage・StaffEditPage・StaffPage の `.form-group label`、InboxProfileModal、SalesFormMultiSelect、RolesPage の permission-item、schedule の 2 件）。frontend/src/components.css:19・:33 の checkbox 行。frontend/src/company-forms.css:100・:135 のコメントと `.form-row input:focus`（checkbox 以外の input にも当たるため本便では残す）。予定の色（dataColor は frontend/src に実在しない。金型に色の口を足すかは PO 判断）。生 checkbox の再発検出（check-ui-governance への追加）は別判断。

#### AY-4c-2a 口を足さずに移せるチェック欄 7 件を金型へ（2026-10-16）

- 目的: 残り 9 件のうち、金型に口を足さずに載せかえられる 7 件を CheckboxControl / Checkbox に載せかえ、`.form-group` の古い checkbox 規則を外す。
- PO 決定: 2026-10-15「y」（AY-4b・AY-4c-1 と同じ）。前後は実測で PO に見せてからマージ。
- 設計: docs/handoff/ay4c2-checkbox/design.md（recon.md 併置）。設計審査 r2 APPROVE。
- 変更: 7 件（7 ファイル）。CheckboxControl 3 件（MultiSelect、SalesFormMultiSelect、RolesPage の権限カード。外側の label はそのまま）、Checkbox 4 件（ContactEditPage・StaffEditPage・StaffPage の `.form-group` 内、InboxProfileModal の右パネル）。副作用の手当てとして NotificationsPage の既存 Checkbox 2 か所を class なしの div で包んだ。
- 削除・変更した規則: frontend/src/components.css の `.form-group input[type="checkbox"]`（通常・:focus の 2 行）を削除、`.form-group label` を `.form-group label:where(:not(.comp-checkbox))` に変更（詳細度 0,1,1 のまま）。frontend/src/components/MultiSelect.css の `.comp-multiselect__check`、frontend/src/pages/inbox/InboxPage.css の `.sales-form-option input[type="checkbox"]` を削除。
- 実測: docs/handoff/design-system-recon/evidence-20260910/ay4c2-measure-compare.txt と ay4c2-*.png。`.form-group` 内の金型の全数は ay4c2-formgroup-ancestors.txt。
- 残り（AY-4c-2b、PO 判断済み・下に記録）: 2 件（schedule/SchedulePageImpl.tsx の担当者別データ色のチェック欄）。次の残件は AY-4c-2b の記録に引き継ぐ。

#### AY-4c-2b 予定表のカレンダーのチェック欄 2 件を、カレンダーの色のまま金型へ（2026-10-16）

- PO 決定: 2026-10-16「y」（カレンダーの色のまま、CheckboxControl に dataColor の口を足す）。
- 設計: docs/handoff/ay4c2b-checkbox/design.md（recon.md 併置）。設計審査 r2 APPROVE。
- 変更: CheckboxControl に `dataColor?: string` を追加（未指定なら style 属性なし・--accent）。SchedulePageImpl.tsx の 2 件を CheckboxControl に載せかえ。schedule.css の `.schedule-calendar-checkbox` を行内の配置だけの `.schedule-calendar-item > input[type="checkbox"]` に置き換え。
- 守り: CheckboxControl.test.tsx に dataColor の登録制の試験（登録表 `pages/schedule/SchedulePageImpl.tsx` 2 件、値は `{owner.color}` のみ）。Storybook に DataColor story。この試験は dataColor という名前の口だけを数える。別の部品が同じ名前の口を持つ場合は登録表を部品ごとに分ける（Badge は dataBackground / dataForeground で色を受けるので対象外、:874）。
- 結果: アプリの生 checkbox は金型・Checkbox・Toggle 以外で 0 件。
- 実測: docs/handoff/design-system-recon/evidence-20260910/ay4c2b-measure-compare.txt と ay4c2b-*.png。想定外の差 0。disabled の自分の行の cursor が pointer から not-allowed に変わるのみ（金型の形）。
- 残り: ①frontend/src/company-forms.css:100・:135 のコメント見直し → コメントを今の事実に直した（AY-4d）。規則の撤去は別判断 ②spread 経由の dataColor を許すかの判断 ③check-ui-governance に「金型以外の `type="checkbox"` 禁止」を足すかの判断 → AY-4d で済。

#### AY-4d 生チェック欄を UI governance gate の種別に追加（2026-10-16）

- PO 決定: 2026-10-16「y」（自動チェックに、金型を使わない生チェック欄を止める項目を足す）。
- 設計: docs/handoff/ay4d-checkbox-guard/design.md（recon.md 併置）。設計審査 r2 APPROVE。
- 変更: scripts/check-ui-governance.js に種別 `checkbox` を追加（type が checkbox の文字列・波括弧付き文字列。動的な type は数えない）。scripts/tests/test-ui-governance.js に T21〜T29 を追加し、試験は 22 件から 31 件。docs/CC_UI_GOVERNANCE.md の禁止表に 1 行追加。ADR-144 に追記節。frontend/src/company-forms.css:100・:135 はコメントだけ直した（規則は触っていない）。
- 効果: `frontend/src/pages/` の .tsx に生の `<input type="checkbox">` を新しく書いた PR は、必須チェック UI governance gate が赤になる。ui-allow（理由と番号）で例外にできる。
- 対象外: 生 radio（pages/ に 4 件 → AY-5 で 0 件）、features/・components/ の検査（今は金型本体以外 0 件。書いても止まらない）、動的な type。
- 残り: features/ の検査は ADR-144 改訂案の全件検査への切替で扱う。company-forms.css の focus 規則の撤去は見た目の前後実測の便で判断する。checkbox を含まないまま古くなる列挙 3 か所（.github/workflows/ui-governance-gate.yml:3-4、docs/BRANCH_PROTECTION_SETUP.md:314、CLAUDE.md:119）は CI 設定・全員向け規則文のため今回は触っていない。

#### AY-5 Radio・RadioControl 金型と生ラジオ 7 件の載せかえ（2026-10-16）

- PO 決定: 2026-10-16「y」（ラジオボタンの金型をチェック欄の金型と同じ形で作り、7 件を載せかえる）。前提: 2026-10-02 の新規金型登録許可（:1953）、2026-10-15 の色は全部 --accent（:4202）。
- 設計: docs/handoff/ay5-radio/design.md（recon.md 併置）。設計審査合格。
- 変更: frontend/src/components/Radio.tsx・Radio.css（文字と並ぶ欄。Checkbox と同じ形で border・background・box-shadow は持たない）と RadioControl.tsx・RadioControl.css（単独の欄。寸法は --size-checkbox、選択色は --accent）を新設。RegisterPage.tsx の 2 件（R1・R2）を Radio、RolesPage.tsx の 2 件（R3・R4）と MergeCompanyModal・MergeContactModal・MergeLeadModal の 3 件（R5〜R7）を RadioControl に載せかえ。試験 Radio.test.tsx・RadioControl.test.tsx、stories 2 本を追加。
- 使い分け: 文字と並ぶ欄は Radio、表の中・色見本など単独の欄は RadioControl（チェック欄と同じ決め方）。
- 前後実測の結果: 指標 3248（同じ 2180・想定内の差 1068・想定外の差 0）。比較: docs/handoff/design-system-recon/evidence-20260910/ay5-measure-compare.txt（前後の画像 ay5-*.png・横並び ay5-side-*.png も同じ場所）。R3・R4（色見本）は幅・高さ・位置・opacity・cursor の差 0、差は accent-color だけ。R1 の今（前）の gap は normal・marginTop は 0px（`--spacing-*` が未定義のため）。
- 対象外: ChoiceCardGroup.tsx（すでに金型の中）、check-ui-governance への radio 種別の追加（AY-5b として別に提案）、寸法 sm・dataColor の口。
- 残件: ①RegisterPage.tsx の未定義トークン `--spacing-*`（R1・R2 以外の 22 か所） ②pages-layout.css の `.color-swatch-legacy::after` の直書き「現在」（ADR-027） ③R1・R2 の質問文の fieldset/legend 化と R5〜R7 の aria-label ④Radio を .form-group の中に置くと components.css:11・:19 の規則で崩れる件（今回の使い手は .form-group の外） ⑤AY-5b（自動チェックに radio 種別を足す）。

#### AY-5b 生ラジオの見張り（2026-10-16）

- PO 決定: 2026-10-16「y」（自動チェックに、金型を使わない生ラジオを止める項目を足す）。
- 設計: docs/handoff/ay5b-radio-guard/design.md（recon.md 併置）。
- 変更: scripts/check-ui-governance.js に種別 `radio` を追加（type が radio の文字列・波括弧付き文字列。動的な type は数えない）。scripts/tests/test-ui-governance.js に T30〜T37 を追加し、試験は 31 件から 39 件。docs/CC_UI_GOVERNANCE.md の禁止表に生ラジオの行を追加。ADR-144 に追記節を追加。
- 範囲: 今と同じ `frontend/src/pages/` の .tsx（PR の変更ファイル）。features/・components/ は検査しない。今の pages/ の生ラジオは 0 件。
- 効果: pages/ の .tsx に生の `<input type="radio">` を新しく書いた PR は、必須チェック UI governance gate が赤になる。ui-allow（理由と番号）で例外にできる。

#### AY-5c 色見本の「現在」を翻訳キーへ（2026-10-16）

- PO 決定: 2026-10-16「y」（ロール編集の色見本の下の「現在」を、CSS 直書きから翻訳キー経由にする。ADR-027）。AY-5 の残件②の対応。
- 設計: docs/handoff/ay5c-swatch-current-i18n/design.md（recon.md 併置）。
- 変更: frontend/src/locales/ja.json・en.json の roles に `currentColorBadge`（ja「現在」・en「Current」）を追加。RolesPage.tsx の `.color-swatch-legacy` の label に `data-current-label={t("roles.currentColorBadge")}` を追加。pages-layout.css の `.color-swatch-legacy::after` を `content: attr(data-current-label);` に変更（前例: components.css の `content: attr(data-tooltip);`）。::after の位置・大きさ・色は変更なし。
- 確認結果（1280 幅・ライト／ダーク、前は origin/main の build CSS、後は作業ツリーの build CSS）: 前 ja と 後 ja の ::after（content・font-size・color・bottom・left・transform・white-space）の差は 0（ライト 0・ダーク 0）。後 en の content は "Current"（ライト・ダークとも）。後 en で前 ja と違うのは transform の水平移動量だけ（-11.2031px から -20.7578px。文字幅が変わるため。中央寄せの宣言は同じ）。CSS の content に日本語は 0 件（git grep）。
- 証跡: docs/handoff/design-system-recon/evidence-20260910/ay5c-measure.cjs・ay5c-render.tsx・ay5c-measure.json・ay5c-measure.txt。

## 未使用トークン 0 件化（2026-12）

- PO 決定: 2026-12-03「1」。設計: docs/handoff/unused-tokens-zero/design.md（recon.md 併置）。
- 変更: 使用 0 の 21 件を tokens.css・index.css・schedule.css から削除（--space-9・--size-avatar-sm・--toggle-height・--inbox-panel-group-heading-size・--schedule-allday-row-h・--schedule-cell-border・--schedule-control-border・--input-width-qty・--input-width-product-name・--table-col-product-name-min-w・--input-width-weight・--table-min-width-base・--table-col-min-width・--modal-commission-w・--modal-detail-max-w・--color-blue-700・--color-gray-100・--color-gray-600・--color-red-700・--color-amber-800・--color-border-subtle）。監査 check-unused-tokens.js の数え方を直した（試験ファイルを数えない・コメントを除く・var(--頭-${ を頭で数える・見本ページの name を数える）。
- 上の過去の記録（3306・3488・4102 など）に出る名前は当時の記録として残す。
