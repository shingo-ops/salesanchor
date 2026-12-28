# 調査記録: 定義の無い CSS 変数の全数調査

- 調査日: 2026-12-28。基準: origin/main `1b5afbf38`。画面のコードは変えていない。
- 状態: 調査済み。直す範囲は 2026-12-28 に PO 決定（全部）。確定した名前は `docs/handoff/undefined-css-vars/mapping.md`。下の表の「仮に当てた名前」は測定のときの記録。

## 1. 分かったこと（事実）

- `frontend/src` 989 ファイルで変数の使用 7,648 か所を定義と照合した。定義の無い使用は 148 か所。内訳は、アプリで代わりの値なし 111、代わりの値あり 17、見本・試験だけ 20。
- 部品が動かすときに値を入れる変数（`--async-combobox-*`、`--data-list-column-count`、`--comp-multiselect-list-bleed`、`--comp-table-fit-zoom`）は、書き間違いに数えない。
- `frontend/src/index.css` と `frontend/src/tokens.css` の履歴で、主な12の名前は定義された行が 0 回。消えたのではなく、最初から無い。
- 定義の無い `var()` は計算のときに無効になり、`unset`（継承か初期値）になる。出典: MDN `var()` の「Invalid values」 https://github.com/mdn/content/blob/main/files/en-us/web/css/reference/values/var/index.md
- 文字用の等幅の書体（`--font-mono`）は、正本に当たる名前が無い。

## 2. 測り方と限界

- 本番で配信中の CSS を手元のブラウザで読み、「今の値」と「正本の名前を仮に当てた値」を、明るい画面と暗い画面で比べた。差の有無は明暗で同じだった。
- 部品に直接書かれた 45 か所は、同じ指定を1要素に付けて測った。文字の大きさ・濃さの「今の値」は親の値で変わる。実際の画面を開いての確認はしていない。
- `--font-mono` の2か所は当てる名前が無いので前後の比較をしていない。今は普通の書体になることだけ測った。
- 受信箱の文字色は、親の並びを再現して明暗とも `--text-primary` と同じ色になることを確かめた。
- 下の表の「測定で仮に当てた名前」は決定ではない。

## 3. 画面ごとのまとめ

| 区分 | 数 | 画面 | 今の見え方 |
|---|---|---|---|
| A 知らせの色・読みやすさ | 12 | 予定 | 失敗の文に赤い背景も赤い字も付かない |
| | | 買取価格 | エラーの文が赤くならない |
| | | 買取価格の履歴（2つのグラフ） | 吹き出しの背景が透けて、後ろの線と重なる |
| | | 解析ダッシュボード | 問題の帯と割合に赤・黄・緑が付かない |
| | | 仕入元ルール | 保存できた文が緑にならない |
| | | 共通の表 | 並べ替え中の印が青くならない。キー操作で選んだ行の枠が出ない |
| B 線 | 31 | 共通の小さい画面・引き出し・シート | 題の下と、ボタンの上の線が出ない |
| | | 国と連絡手段の選択、複数選択 | 一覧の枠や、行の区切り線が出ない |
| | | ダッシュボード一式、在庫の設定、解析の診断・解析ダッシュボード、仕入元ルール | 枠、区切り線、グラフの横線が出ない |
| C 背景・影・文字 | 57 | 国と連絡手段の選択、取り込みの確認、配信、流れ図、解析の設定・ダッシュボード、仕入元ルール | 選択中の背景、札の背景、箱の影が出ない |
| | | 買取価格の通知、取引条件、連絡先のリンク、解析の見直し・診断・設定・ダッシュボード、仕入元ルール、配信の設定 | 文字の大きさ・太さ・濃さが指定どおりでない。または間隔が無い |
| 見た目は同じ | 10 | 受信箱 9、解析ダッシュボード 1 | 崩れていない |
| 使われていない | 1 | 受信箱 | 画面に出ない |

## 4. 全111か所

| 区分 | 場所 | 今の名前（定義なし） | 測定で仮に当てた名前（未決定） | 書かれている文 |
|---|---|---|---|---|
| A 知らせの色・読みやすさ | `frontend/src/components/DataTable.css:127` | `--primary` | `--accent` | `color: var(--primary);` |
| A 知らせの色・読みやすさ | `frontend/src/components/DataTable.css:172` | `--primary` | `--accent` | `outline: 2px solid var(--primary);` |
| A 知らせの色・読みやすさ | `frontend/src/pages/buyback-prices/BuybackPriceHistoryDrawer.tsx:140` | `--bg-card` | `--bg-surface` | `background: "var(--bg-card)",` |
| A 知らせの色・読みやすさ | `frontend/src/pages/buyback-prices/BuybackPricesPage.module.css:36` | `--color-danger` | `--danger` | `color: var(--color-danger);` |
| A 知らせの色・読みやすさ | `frontend/src/pages/buyback-prices/BuybackProductHistoryDrawer.tsx:280` | `--bg-card` | `--bg-surface` | `background: "var(--bg-card)",` |
| A 知らせの色・読みやすさ | `frontend/src/pages/schedule.css:304` | `--error-bg` | `--danger-bg` | `background: var(--error-bg);` |
| A 知らせの色・読みやすさ | `frontend/src/pages/schedule.css:305` | `--error-text` | `--danger-text` | `color: var(--error-text);` |
| A 知らせの色・読みやすさ | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:74` | `--color-success-600` | `--success` | `color: var(--color-success-600);` |
| A 知らせの色・読みやすさ | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:400` | `--color-error-text` | `--danger-text` | `color: var(--color-error-text);` |
| A 知らせの色・読みやすさ | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:423` | `--color-error-text` | `--danger-text` | `color: var(--color-error-text);` |
| A 知らせの色・読みやすさ | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:428` | `--color-warning-text` | `--warning-text` | `color: var(--color-warning-text);` |
| A 知らせの色・読みやすさ | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:432` | `--color-success-text` | `--success-text` | `color: var(--color-success-text);` |
| B 線 | `frontend/src/components/ChannelTypeCombobox.tsx:160` | `--border-default` | `--border` | `border: "1px solid var(--border-default)",` |
| B 線 | `frontend/src/components/CountryCombobox.tsx:160` | `--border-default` | `--border` | `border: "1px solid var(--border-default)",` |
| B 線 | `frontend/src/components/Drawer.css:68` | `--border-subtle` | `--border` | `border-bottom: 1px solid var(--border-subtle);` |
| B 線 | `frontend/src/components/Drawer.css:121` | `--border-subtle` | `--border` | `border-top: 1px solid var(--border-subtle);` |
| B 線 | `frontend/src/components/Modal.css:64` | `--border-subtle` | `--border` | `border-bottom: 1px solid var(--border-subtle);` |
| B 線 | `frontend/src/components/Modal.css:99` | `--border-subtle` | `--border` | `border-top: 1px solid var(--border-subtle);` |
| B 線 | `frontend/src/components/MultiSelect.css:164` | `--border-subtle` | `--border` | `border-bottom: 1px solid var(--border-subtle);` |
| B 線 | `frontend/src/components/Sheet.css:69` | `--border-subtle` | `--border` | `border-bottom: 1px solid var(--border-subtle);` |
| B 線 | `frontend/src/components/Sheet.css:105` | `--border-subtle` | `--border` | `border-top: 1px solid var(--border-subtle);` |
| B 線 | `frontend/src/features/tcg-analysis-review/DiagnosticsDrawer.tsx:131` | `--color-border` | `--border` | `borderBottom: "1px solid var(--color-border)",` |
| B 線 | `frontend/src/features/tcg-analysis-review/DiagnosticsDrawer.tsx:159` | `--color-border` | `--border` | `borderBottom: "1px solid var(--color-border)",` |
| B 線 | `frontend/src/pages/dashboard/DashboardPage.css:468` | `--border-default` | `--border` | `border: 1px solid var(--border-default);` |
| B 線 | `frontend/src/pages/dashboard/DashboardPage.css:490` | `--border-muted` | `--border` | `border-bottom: 1px solid var(--border-muted);` |
| B 線 | `frontend/src/pages/dashboard/DashboardPage.tsx:648` | `--border-muted` | `--border` | `<CartesianGrid strokeDasharray="3 3" stroke="var(--border-muted)" vertical={false} />` |
| B 線 | `frontend/src/pages/dashboard/FollowUpsPage.css:19` | `--border-default` | `--border` | `border: 1px solid var(--border-default);` |
| B 線 | `frontend/src/pages/dashboard/FunnelLeadsPage.tsx:117` | `--border-subtle` | `--border` | `border: "1px solid var(--border-subtle)",` |
| B 線 | `frontend/src/pages/dashboard/FunnelReasonsPage.css:11` | `--border-muted` | `--border` | `border-bottom: 2px solid var(--border-muted);` |
| B 線 | `frontend/src/pages/dashboard/FunnelReasonsPage.css:81` | `--border-muted` | `--border` | `border-bottom: 1px solid var(--border-muted);` |
| B 線 | `frontend/src/pages/dashboard/FunnelSection.css:316` | `--border-muted` | `--border` | `border-top: 1px solid var(--border-muted);` |
| B 線 | `frontend/src/pages/dashboard/PriorityProspectsSection.css:140` | `--border-subtle` | `--border` | `border: 1px solid var(--border-subtle);` |
| B 線 | `frontend/src/pages/dashboard/WeeklyAdvisorSection.css:168` | `--border-subtle` | `--border` | `border: 1px solid var(--border-subtle);` |
| B 線 | `frontend/src/pages/inventory/InventorySettingsPanel.css:50` | `--border-subtle` | `--border` | `border-bottom: 1px solid var(--border-subtle);` |
| B 線 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:34` | `--border-default` | `--border` | `border: 1px solid var(--border-default);` |
| B 線 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:659` | `--color-border` | `--border` | `<div key={category} style={{ marginBottom: "var(--space-4)", paddingBottom: "var(--space-3` |
| B 線 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:28` | `--border-primary` | `--border` | `border-bottom: 1px solid var(--border-primary);` |
| B 線 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:55` | `--color-primary` | `--accent` | `border-color: var(--color-primary);` |
| B 線 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:59` | `--color-primary` | `--accent` | `border-color: var(--color-primary);` |
| B 線 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:258` | `--border-primary` | `--border` | `border: 1px solid var(--border-primary);` |
| B 線 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:270` | `--border-primary` | `--border` | `border-color: var(--border-focus, var(--border-primary));` |
| B 線 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:436` | `--border-default` | `--border` | `border-top: 1px solid var(--border-default);` |
| B 線 | `frontend/src/pages/super-admin/components/RuleDrawer.tsx:286` | `--border-subtle` | `--border` | `<div style={{ borderBottom: "1px solid var(--border-subtle)", paddingBottom: "var(--space-` |
| C1 背景・影 | `frontend/src/components/ChannelTypeCombobox.tsx:197` | `--bg-muted` | `--bg-subtle` | `background: channel.platform === value ? "var(--bg-muted)" : "transparent",` |
| C1 背景・影 | `frontend/src/components/CountryCombobox.tsx:197` | `--bg-muted` | `--bg-subtle` | `background: country.code === value ? "var(--bg-muted)" : "transparent",` |
| C1 背景・影 | `frontend/src/features/tcg-distribution/distribution.css:46` | `--bg-page` | `--bg-primary` | `background: var(--bg-page);` |
| C1 背景・影 | `frontend/src/features/tcg-distribution/distribution.css:127` | `--bg-page` | `--bg-primary` | `background: var(--bg-page);` |
| C1 背景・影 | `frontend/src/features/tcg-import-review/ReviewSection.tsx:228` | `--bg-secondary` | `--bg-subtle` | `background: isResolved ? "var(--color-success-bg)" : "var(--bg-secondary)",` |
| C1 背景・影 | `frontend/src/pages/super-admin/ExtractionPromptConfigTab.tsx:145` | `--surface` | `--bg-surface` | `background: "var(--surface)",` |
| C1 背景・影 | `frontend/src/pages/super-admin/ExtractionPromptConfigTab.tsx:172` | `--surface-alt` | `--bg-subtle` | `background: "var(--surface-alt)",` |
| C1 背景・影 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:32` | `--surface-secondary` | `--bg-subtle` | `background: var(--surface-secondary);` |
| C1 背景・影 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:627` | `--color-bg-subtle` | `--bg-subtle` | `backgroundColor: "var(--color-bg-subtle)",` |
| C1 背景・影 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:260` | `--surface-primary` | `--bg-surface` | `background: var(--surface-primary);` |
| C1 背景・影 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:269` | `--surface-primary` | `--bg-surface` | `background: var(--surface-secondary, var(--surface-primary));` |
| C1 背景・影 | `frontend/src/pages/super-admin/components/PipelineMapPanel.css:33` | `--shadow-card` | `--shadow-sm` | `box-shadow: var(--shadow-card);` |
| C1 背景・影 | `frontend/src/pages/super-admin/components/PipelineMapPanel.css:135` | `--shadow-card` | `--shadow-sm` | `box-shadow: var(--shadow-card);` |
| C1 背景・影 | `frontend/src/pages/super-admin/components/PipelineMapPanel.css:173` | `--shadow-card` | `--shadow-sm` | `box-shadow: var(--shadow-card);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/components/ContactChannelLinks.tsx:66` | `--text-sm` | `--font-sm` | `style={{ fontSize: "var(--text-sm)" }}` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/components/ContactChannelLinks.tsx:71` | `--text-sm` | `--font-sm` | `<span style={{ fontSize: "var(--text-sm)", color: "var(--text-muted)" }} title={link.notes` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/components/ContactChannelLinks.tsx:78` | `--text-xs` | `--font-xs` | `fontSize: "var(--text-xs)",` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/features/tcg-analysis-review/DiagnosticsDrawer.tsx:81` | `--color-text-sub` | `--text-secondary` | `color: "var(--color-text-sub)",` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/features/tcg-analysis-review/DiagnosticsDrawer.tsx:109` | `--color-text-sub` | `--text-secondary` | `<p style={{ color: "var(--color-text-sub)", fontSize: "0.875rem" }}>` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/features/tcg-analysis-review/DiagnosticsDrawer.tsx:132` | `--color-text-sub` | `--text-secondary` | `color: "var(--color-text-sub)",` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/features/tcg-analysis-review/review-item-drawer.css:91` | `--font-size-sm` | `--font-sm` | `font-size: var(--font-size-sm);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/buyback-prices/BuybackAlertModal.tsx:91` | `--font-size-sm` | `--font-sm` | `<label style={{ display: "block", fontSize: "var(--font-size-sm)", color: "var(--text-seco` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/buyback-prices/BuybackAlertModal.tsx:118` | `--font-size-sm` | `--font-sm` | `<label style={{ display: "block", fontSize: "var(--font-size-sm)", color: "var(--text-seco` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/buyback-prices/BuybackAlertModal.tsx:132` | `--font-size-sm` | `--font-sm` | `<label style={{ display: "block", fontSize: "var(--font-size-sm)", color: "var(--text-seco` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/buyback-prices/BuybackAlertModal.tsx:144` | `--font-size-sm` | `--font-sm` | `<label style={{ display: "block", fontSize: "var(--font-size-sm)", color: "var(--text-seco` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/buyback-prices/BuybackAlertModal.tsx:284` | `--font-size-sm` | `--font-sm` | `<p style={{ color: "var(--text-secondary)", fontSize: "var(--font-size-sm)", margin: 0 }}>` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/conditions/ConditionsPage.tsx:621` | `--text-sm` | `--font-sm` | `<h3 style={{ fontSize: "var(--text-sm)", fontWeight: 600, color: "var(--text-secondary)", ` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/conditions/ConditionsPage.tsx:624` | `--text-xs` | `--font-xs` | `<p style={{ fontSize: "var(--text-xs)", color: "var(--text-secondary)", marginBottom: "var` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/ExtractionPromptConfigTab.tsx:161` | `--font-weight-semibold` | `--font-weight-semi` | `fontWeight: "var(--font-weight-semibold)",` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:15` | `--font-size-lg` | `--font-lg` | `font-size: var(--font-size-lg);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:16` | `--font-weight-semibold` | `--font-weight-semi` | `font-weight: var(--font-weight-semibold);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:35` | `--font-mono` | `（正本に無い）` | `font-family: var(--font-mono);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:36` | `--font-size-sm` | `--font-sm` | `font-size: var(--font-size-sm);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:45` | `--font-size-sm` | `--font-sm` | `font-size: var(--font-size-sm);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:50` | `--font-mono` | `（正本に無い）` | `font-family: var(--font-mono);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:51` | `--font-size-sm` | `--font-sm` | `font-size: var(--font-size-sm);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:75` | `--font-size-sm` | `--font-sm` | `font-size: var(--font-size-sm);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:574` | `--color-text-muted` | `--text-muted` | `<div style={{ fontSize: "var(--font-xs)", color: "var(--color-text-muted)", marginBottom: ` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:631` | `--color-text-muted` | `--text-muted` | `<span style={{ color: "var(--color-text-muted)", marginRight: "var(--space-2)" }}>` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:636` | `--color-text-muted` | `--text-muted` | `<span style={{ color: "var(--color-text-muted)", marginLeft: "var(--space-3)", fontSize: "` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:660` | `--color-text-muted` | `--text-muted` | `<div style={{ fontSize: "var(--font-xs)", fontWeight: 600, color: "var(--color-text-muted)` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:663` | `--color-text-muted` | `--text-muted` | `<div style={{ fontSize: "var(--font-xs)", color: "var(--color-text-muted)", marginBottom: ` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:670` | `--color-text-muted` | `--text-muted` | `<span style={{ fontSize: "var(--font-xs)", color: "var(--color-text-muted)" }}>` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:844` | `--color-text-muted` | `--text-muted` | `color: "var(--color-text-muted)",` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:56` | `--color-surface-hover` | `--bg-hover` | `background-color: var(--color-surface-hover);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:60` | `--color-primary-subtle` | `--accent-bg-subtle` | `background-color: var(--color-primary-subtle);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:398` | `--font-size-sm` | `--font-sm` | `font-size: var(--font-size-sm);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:411` | `--font-weight-semibold` | `--font-weight-semi` | `font-weight: var(--font-weight-semibold);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:424` | `--font-weight-semibold` | `--font-weight-semi` | `font-weight: var(--font-weight-semibold);` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:90` | `--color-text-secondary` | `--text-secondary` | `color: "var(--color-text-secondary)",` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:91` | `--font-size-sm` | `--font-sm` | `fontSize: "var(--font-size-sm)",` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:92` | `--space-xs` | `--space-1` | `marginTop: "var(--space-xs)",` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:102` | `--font-size-sm` | `--font-sm` | `fontSize: "var(--font-size-sm)",` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:103` | `--space-sm` | `--space-2` | `marginTop: "var(--space-sm)",` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:109` | `--space-lg` | `--space-6` | `<div style={{ marginTop: "var(--space-lg)" }}>` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/RuleTestPanel.tsx:361` | `--font-semibold` | `--font-weight-semi` | `<h3 style={{ fontSize: "var(--font-md)", fontWeight: "var(--font-semibold)", margin: 0 }}>` |
| C2 文字の大きさ・太さ・濃さ・間隔 | `frontend/src/pages/super-admin/components/RuleTestPanel.tsx:405` | `--font-semibold` | `--font-weight-semi` | `<h3 style={{ fontSize: "var(--font-md)", fontWeight: "var(--font-semibold)", margin: 0 }}>` |
| D 見た目は同じ | `frontend/src/pages/inbox/InboxPage.css:1627` | `--text` | `--text-primary` | `font-size: var(--font-sm); font-weight: 600; color: var(--text);` |
| D 見た目は同じ | `frontend/src/pages/inbox/InboxPage.css:1642` | `--text` | `--text-primary` | `font-size: var(--font-sm); color: var(--text);` |
| D 見た目は同じ | `frontend/src/pages/inbox/InboxPage.css:1659` | `--text` | `--text-primary` | `.outbound-translation-flag-item { font-size: var(--font-xs); color: var(--text); }` |
| D 見た目は同じ | `frontend/src/pages/inbox/InboxPage.css:1708` | `--text` | `--text-primary` | `color: var(--text);` |
| D 見た目は同じ | `frontend/src/pages/inbox/InboxPage.css:1745` | `--text` | `--text-primary` | `color: var(--text);` |
| D 見た目は同じ | `frontend/src/pages/inbox/InboxPage.css:1749` | `--bg-accent-subtle` | `--accent-bg-subtle` | `background: var(--bg-hover, var(--bg-accent-subtle));` |
| D 見た目は同じ | `frontend/src/pages/inbox/InboxPage.css:1792` | `--text` | `--text-primary` | `color: var(--text);` |
| D 見た目は同じ | `frontend/src/pages/inbox/InboxPage.css:1821` | `--text` | `--text-primary` | `color: var(--text);` |
| D 見た目は同じ | `frontend/src/pages/inbox/InboxPage.css:1832` | `--text` | `--text-primary` | `color: var(--text);` |
| D 見た目は同じ | `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:410` | `--font-size-md` | `--font-md` | `font-size: var(--font-size-md);` |
| E 使われていない | `frontend/src/pages/inbox/InboxPage.css:1672` | `--text` | `--text-primary` | `background: var(--bg-surface); color: var(--text); font-size: var(--font-sm);` |
