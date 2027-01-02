/**
 * routeTitles.ts — ページ見出し Single Source of Truth
 *
 * route path → nav i18n key のマッピング。
 * サイドバーラベルとページ見出しを同一キーで管理することでズレを防ぐ。
 *
 * 使い方:
 *   - ページ見出し(h1/h2)は usePageTitle() hook 経由で取得する
 *   - 新規ページ追加時はここに 1 行追加すれば完結
 *   - 詳細ページ (/companies/:id など) はデータ名をそのまま表示するため
 *     このマップには登録しない（各ページで個別に対応）
 */
export const ROUTE_TITLE_KEYS: Record<string, string> = {
  "/super-admin/analysis-rules":              "nav.superAdminAnalysisRules",
  "/super-admin/supplier-extraction-rules":   "nav.superAdminSupplierExtractionRules",
  "/super-admin/settings":                    "nav.superAdminSettings",
  "/super-admin/settings/fx-rate":            "nav.superAdminFxRate",
  "/super-admin/settings/tax-rates":          "nav.superAdminTaxRates",
  "/super-admin/settings/sa-products":        "nav.superAdminSaProducts",
  "/super-admin/settings/translation-terms":  "nav.superAdminSharedTerms",
  "/super-admin/settings/translation-term-proposals": "nav.superAdminTermProposals",
  "/super-admin/users/viewers":               "nav.superAdminViewers",
  "/super-admin/users/login-requests":        "nav.superAdminLoginRequests",
  "/super-admin/users/meta-review":           "nav.superAdminMetaReview",
  "/super-admin/users/viewer-templates":      "nav.superAdminViewerTemplates",
  "/":                           "nav.dashboard",
  "/lead-chat":                  "nav.leadChat",
  "/crm/leads":                  "nav.leads",
  "/crm/companies":              "nav.companies",
  "/crm/contacts":               "nav.contacts",
  "/crm/archive":                "nav.archive",
  "/inventory":                  "nav.inventory",
  "/quotes":                     "nav.quotesInvoices",
  "/invoices":                   "nav.quotesInvoices",
  "/reports":                    "nav.reports",
  "/suppliers":                  "nav.suppliers",
  "/staff":                      "nav.staff",
  "/bots":                       "nav.bots",
  "/teams":                      "nav.teams",
  "/shifts":                     "nav.shifts",
  "/roles":                      "nav.rolesPermissions",
  "/data":                       "nav.dataManagement",
  "/channels":                   "nav.channels",
  "/settings":                   "nav.settings",
  "/schedule":                   "nav.schedule",
  "/schedule/settings":          "nav.scheduleSettings",
  "/commission-settings":        "nav.commissionSettings",
  "/admin/inventory-visibility": "nav.inventoryVisibility",
  "/admin/tenant-profile":       "nav.tenantProfile",
  "/admin/tenant-policy":        "nav.tenantPolicy",
  "/admin/discord-config":       "nav.discordConfig",
  "/admin/discord-announce":     "nav.discordAnnounce",
  "/management-center/own-inventory": "nav.ownInventory",
  "/management-center/conditions": "nav.conditionsMaster",
  "/management-center/product-categories": "nav.productCategories",
};
