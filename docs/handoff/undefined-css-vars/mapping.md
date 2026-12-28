# 置き換えの対応表（確定版）

設計: `docs/handoff/undefined-css-vars/design.md`。行番号は origin/main 1b5afbf38 時点の目印。ずれていたら同じファイルの中を今の名前で探す。1行の中の、表にある名前だけを替え、ほかの文字は変えない。

## 便1（知らせの色・読みやすさ）: 12 か所

| 場所 | 変更前 → 変更後 |
|---|---|
| `frontend/src/components/DataTable.css:127` | `var(--primary)` → `var(--accent)` |
| `frontend/src/components/DataTable.css:172` | `var(--primary)` → `var(--accent)` |
| `frontend/src/pages/buyback-prices/BuybackPriceHistoryDrawer.tsx:140` | `var(--bg-card)` → `var(--bg-surface)` |
| `frontend/src/pages/buyback-prices/BuybackPricesPage.module.css:36` | `var(--color-danger)` → `var(--danger-text)` |
| `frontend/src/pages/buyback-prices/BuybackProductHistoryDrawer.tsx:280` | `var(--bg-card)` → `var(--bg-surface)` |
| `frontend/src/pages/schedule.css:304` | `var(--error-bg)` → `var(--danger-bg)` |
| `frontend/src/pages/schedule.css:305` | `var(--error-text)` → `var(--danger-text)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:74` | `var(--color-success-600)` → `var(--success-text)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:400` | `var(--color-error-text)` → `var(--danger-text)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:423` | `var(--color-error-text)` → `var(--danger-text)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:428` | `var(--color-warning-text)` → `var(--warning-text)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:432` | `var(--color-success-text)` → `var(--success-text)` |

## 便2（線）: 31 か所

| 場所 | 変更前 → 変更後 |
|---|---|
| `frontend/src/components/ChannelTypeCombobox.tsx:160` | `var(--border-default)` → `var(--border)` |
| `frontend/src/components/CountryCombobox.tsx:160` | `var(--border-default)` → `var(--border)` |
| `frontend/src/components/Drawer.css:68` | `var(--border-subtle)` → `var(--border)` |
| `frontend/src/components/Drawer.css:121` | `var(--border-subtle)` → `var(--border)` |
| `frontend/src/components/Modal.css:64` | `var(--border-subtle)` → `var(--border)` |
| `frontend/src/components/Modal.css:99` | `var(--border-subtle)` → `var(--border)` |
| `frontend/src/components/MultiSelect.css:164` | `var(--border-subtle)` → `var(--border)` |
| `frontend/src/components/Sheet.css:69` | `var(--border-subtle)` → `var(--border)` |
| `frontend/src/components/Sheet.css:105` | `var(--border-subtle)` → `var(--border)` |
| `frontend/src/features/tcg-analysis-review/DiagnosticsDrawer.tsx:131` | `var(--color-border)` → `var(--border)` |
| `frontend/src/features/tcg-analysis-review/DiagnosticsDrawer.tsx:159` | `var(--color-border)` → `var(--border)` |
| `frontend/src/pages/dashboard/DashboardPage.css:468` | `var(--border-default)` → `var(--border)` |
| `frontend/src/pages/dashboard/DashboardPage.css:490` | `var(--border-muted)` → `var(--border)` |
| `frontend/src/pages/dashboard/DashboardPage.tsx:648` | `var(--border-muted)` → `var(--border)` |
| `frontend/src/pages/dashboard/FollowUpsPage.css:19` | `var(--border-default)` → `var(--border)` |
| `frontend/src/pages/dashboard/FunnelLeadsPage.tsx:117` | `var(--border-subtle)` → `var(--border)` |
| `frontend/src/pages/dashboard/FunnelReasonsPage.css:11` | `var(--border-muted)` → `var(--border)` |
| `frontend/src/pages/dashboard/FunnelReasonsPage.css:81` | `var(--border-muted)` → `var(--border)` |
| `frontend/src/pages/dashboard/FunnelSection.css:316` | `var(--border-muted)` → `var(--border)` |
| `frontend/src/pages/dashboard/PriorityProspectsSection.css:140` | `var(--border-subtle)` → `var(--border)` |
| `frontend/src/pages/dashboard/WeeklyAdvisorSection.css:168` | `var(--border-subtle)` → `var(--border)` |
| `frontend/src/pages/inventory/InventorySettingsPanel.css:50` | `var(--border-subtle)` → `var(--border)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:34` | `var(--border-default)` → `var(--border)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:659` | `var(--color-border)` → `var(--border)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:28` | `var(--border-primary)` → `var(--border)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:55` | `var(--color-primary)` → `var(--accent)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:59` | `var(--color-primary)` → `var(--accent)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:258` | `var(--border-primary)` → `var(--border)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:270` | `var(--border-focus, var(--border-primary))` → `var(--border)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:436` | `var(--border-default)` → `var(--border)` |
| `frontend/src/pages/super-admin/components/RuleDrawer.tsx:286` | `var(--border-subtle)` → `var(--border)` |

## 便3（背景・影・文字・見た目が同じもの）: 68 か所

| 場所 | 変更前 → 変更後 |
|---|---|
| `frontend/src/components/ChannelTypeCombobox.tsx:197` | `var(--bg-muted)` → `var(--bg-hover)` |
| `frontend/src/components/CountryCombobox.tsx:197` | `var(--bg-muted)` → `var(--bg-hover)` |
| `frontend/src/features/tcg-distribution/distribution.css:46` | `var(--bg-page)` → `var(--bg-primary)` |
| `frontend/src/features/tcg-distribution/distribution.css:127` | `var(--bg-page)` → `var(--bg-primary)` |
| `frontend/src/features/tcg-import-review/ReviewSection.tsx:228` | `var(--bg-secondary)` → `var(--bg-subtle)` |
| `frontend/src/pages/super-admin/ExtractionPromptConfigTab.tsx:145` | `var(--surface)` → `var(--bg-surface)` |
| `frontend/src/pages/super-admin/ExtractionPromptConfigTab.tsx:172` | `var(--surface-alt)` → `var(--bg-subtle)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:32` | `var(--surface-secondary)` → `var(--bg-subtle)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:627` | `var(--color-bg-subtle)` → `var(--bg-subtle)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:260` | `var(--surface-primary)` → `var(--bg-surface)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:269` | `var(--surface-secondary, var(--surface-primary))` → `var(--bg-hover)` |
| `frontend/src/pages/super-admin/components/PipelineMapPanel.css:33` | `var(--shadow-card)` → `var(--shadow-sm)` |
| `frontend/src/pages/super-admin/components/PipelineMapPanel.css:135` | `var(--shadow-card)` → `var(--shadow-sm)` |
| `frontend/src/pages/super-admin/components/PipelineMapPanel.css:173` | `var(--shadow-card)` → `var(--shadow-sm)` |
| `frontend/src/components/ContactChannelLinks.tsx:66` | `var(--text-sm)` → `var(--font-sm)` |
| `frontend/src/components/ContactChannelLinks.tsx:71` | `var(--text-sm)` → `var(--font-sm)` |
| `frontend/src/components/ContactChannelLinks.tsx:78` | `var(--text-xs)` → `var(--font-xs)` |
| `frontend/src/features/tcg-analysis-review/DiagnosticsDrawer.tsx:81` | `var(--color-text-sub)` → `var(--text-secondary)` |
| `frontend/src/features/tcg-analysis-review/DiagnosticsDrawer.tsx:109` | `var(--color-text-sub)` → `var(--text-secondary)` |
| `frontend/src/features/tcg-analysis-review/DiagnosticsDrawer.tsx:132` | `var(--color-text-sub)` → `var(--text-secondary)` |
| `frontend/src/features/tcg-analysis-review/review-item-drawer.css:91` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/buyback-prices/BuybackAlertModal.tsx:91` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/buyback-prices/BuybackAlertModal.tsx:118` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/buyback-prices/BuybackAlertModal.tsx:132` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/buyback-prices/BuybackAlertModal.tsx:144` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/buyback-prices/BuybackAlertModal.tsx:284` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/conditions/ConditionsPage.tsx:621` | `var(--text-sm)` → `var(--font-sm)` |
| `frontend/src/pages/conditions/ConditionsPage.tsx:624` | `var(--text-xs)` → `var(--font-xs)` |
| `frontend/src/pages/super-admin/ExtractionPromptConfigTab.tsx:161` | `var(--font-weight-semibold)` → `var(--font-weight-semi)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:15` | `var(--font-size-lg)` → `var(--font-lg)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:16` | `var(--font-weight-semibold)` → `var(--font-weight-semi)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:35` | 文は変えない（正本に `--font-mono` を登録して有効にする） |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:36` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:45` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:50` | 文は変えない（正本に `--font-mono` を登録して有効にする） |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:51` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.css:75` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:574` | `var(--color-text-muted)` → `var(--text-secondary)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:631` | `var(--color-text-muted)` → `var(--text-secondary)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:636` | `var(--color-text-muted)` → `var(--text-secondary)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:660` | `var(--color-text-muted)` → `var(--text-secondary)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:663` | `var(--color-text-muted)` → `var(--text-secondary)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:670` | `var(--color-text-muted)` → `var(--text-secondary)` |
| `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:844` | `var(--color-text-muted)` → `var(--text-secondary)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:56` | `var(--color-surface-hover)` → `var(--bg-hover)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:60` | `var(--color-primary-subtle)` → `var(--accent-bg-subtle)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:398` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:411` | `var(--font-weight-semibold)` → `var(--font-weight-semi)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:424` | `var(--font-weight-semibold)` → `var(--font-weight-semi)` |
| `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:90` | `var(--color-text-secondary)` → `var(--text-secondary)` |
| `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:91` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:92` | `var(--space-xs)` → `var(--space-1)` |
| `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:102` | `var(--font-size-sm)` → `var(--font-sm)` |
| `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:103` | `var(--space-sm)` → `var(--space-2)` |
| `frontend/src/pages/super-admin/components/DistributionSettingsDrawer.tsx:109` | `var(--space-lg)` → `var(--space-6)` |
| `frontend/src/pages/super-admin/components/RuleTestPanel.tsx:361` | `var(--font-semibold)` → `var(--font-weight-semi)` |
| `frontend/src/pages/super-admin/components/RuleTestPanel.tsx:405` | `var(--font-semibold)` → `var(--font-weight-semi)` |
| `frontend/src/pages/inbox/InboxPage.css:1627` | `var(--text)` → `var(--text-primary)` |
| `frontend/src/pages/inbox/InboxPage.css:1642` | `var(--text)` → `var(--text-primary)` |
| `frontend/src/pages/inbox/InboxPage.css:1659` | `var(--text)` → `var(--text-primary)` |
| `frontend/src/pages/inbox/InboxPage.css:1708` | `var(--text)` → `var(--text-primary)` |
| `frontend/src/pages/inbox/InboxPage.css:1745` | `var(--text)` → `var(--text-primary)` |
| `frontend/src/pages/inbox/InboxPage.css:1749` | `var(--bg-hover, var(--bg-accent-subtle))` → `var(--bg-hover)` |
| `frontend/src/pages/inbox/InboxPage.css:1792` | `var(--text)` → `var(--text-primary)` |
| `frontend/src/pages/inbox/InboxPage.css:1821` | `var(--text)` → `var(--text-primary)` |
| `frontend/src/pages/inbox/InboxPage.css:1832` | `var(--text)` → `var(--text-primary)` |
| `frontend/src/pages/super-admin/components/AnalysisDashboardPanel.css:410` | `var(--font-size-md)` → `var(--font-md)` |
| `frontend/src/pages/inbox/InboxPage.css:1672` | `var(--text)` → `var(--text-primary)` |
