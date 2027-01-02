import { BrowserRouter, Routes, Route, Navigate, Outlet, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { AuthProvider } from "./contexts/AuthContext";
import { QueryClientProvider } from "@tanstack/react-query";
import { QueryAuthSync } from "./lib/query/QueryAuthSync";
import { queryClient } from "./lib/query/apiQuery";
import { UiPrefsProvider } from "./contexts/UiPrefsContext";
import { LocaleProvider } from "./contexts/LocaleContext";
import { ThemeProvider } from "./contexts/ThemeContext";
import ProtectedRoute from "./components/ProtectedRoute";
import DesktopShell from "./components/DesktopShell";
import MobileShell from "./components/MobileShell";
import { useIsMobile } from "./hooks/useIsMobile";
import LoginPage from "./pages/login/LoginPage";
import ResetPasswordPage from "./pages/reset-password/ResetPasswordPage";
import StaffJoinPage from "./pages/staff-join/StaffJoinPage";
import PasswordChangePage from "./pages/password-change/PasswordChangePage";
import DashboardPage from "./pages/dashboard/DashboardPage";
import FollowUpsPage from "./pages/dashboard/FollowUpsPage";
import FunnelLeadsPage from "./pages/dashboard/FunnelLeadsPage";
import FunnelRevenuePage from "./pages/dashboard/FunnelRevenuePage";
import FunnelReasonsPage from "./pages/dashboard/FunnelReasonsPage";
import GoalSettingPage from "./pages/goal-setting/GoalSettingPage";
import CompaniesPage from "./pages/companies/CompaniesPage";
import CompanyDetailPage from "./pages/company-detail/CompanyDetailPage";
import ContactsPage from "./pages/contacts/ContactsPage";
import ContactEditPage from "./pages/contacts/ContactEditPage";
import OrdersPage from "./pages/orders/OrdersPage";
// 区切り4 (ADR-021 改修): 売上管理
import SalesPage from "./pages/sales/SalesPage";
import CompensationPage from "./pages/compensation/CompensationPage";
import CompensationDetailPage from "./pages/compensation/CompensationDetailPage";
import LeadsPage from "./pages/leads/LeadsPage";
import LeadEditPage from "./pages/leads/LeadEditPage";
import TeamsPage from "./pages/teams/TeamsPage";
import TeamEditPage from "./pages/teams/TeamEditPage";
import RolesPage from "./pages/roles/RolesPage";
import ProductsPage from "./pages/products/ProductsPage";
import ProductEditPage from "./pages/products/ProductEditPage";
import InventoryPage from "./pages/inventory/InventoryPage";
import OwnInventoryPage from "./pages/inventory/OwnInventoryPage";
import OwnInventoryImportPage from "./pages/inventory/OwnInventoryImportPage";
import QuotesPage from "./pages/quotes/QuotesPage";
import QuoteCreatePage from "./pages/quote-create/QuoteCreatePage";
import QuoteDetailPage from "./pages/quote-detail/QuoteDetailPage";
import InvoicesPage from "./pages/invoices/InvoicesPage";
import InvoiceCreatePage from "./pages/invoice-create/InvoiceCreatePage";
import InvoiceDetailPage from "./pages/invoice-detail/InvoiceDetailPage";
import SuppliersPage from "./pages/suppliers/SuppliersPage";
import StatusMasterPage from "./pages/status-master/StatusMasterPage";
import TranslationTermsPage from "./pages/translation-terms/TranslationTermsPage";
import ConditionsPage from "./pages/conditions/ConditionsPage";
import ProductCategoriesPage from "./pages/product-categories/ProductCategoriesPage";
import UnitsPage from "./pages/units/UnitsPage";
import NoteMasterPage from "./pages/note-master/NoteMasterPage";
import SupplierEditPage from "./pages/suppliers/SupplierEditPage";
import SupplierImportTenantPage from "./pages/suppliers/SupplierImportPage";
import UnitImportTenantPage from "./pages/units/UnitImportPage";
import ConditionImportTenantPage from "./pages/conditions/ConditionImportPage";
import StatusMasterImportTenantPage from "./pages/status-master/StatusMasterImportPage";
import NoteMasterImportTenantPage from "./pages/note-master/NoteMasterImportPage";
import NotificationsPage from "./pages/notifications/NotificationsPage";
import StaffReportsPage from "./pages/staff-reports/StaffReportsPage";
import ArchivesPage from "./pages/archives/ArchivesPage";
import ShiftsPage from "./pages/shifts/ShiftsPage";
import SchedulePage from "./pages/schedule/SchedulePage";
import ScheduleSettingsPage from "./pages/schedule/ScheduleSettingsPage";
import ERPPage from "./pages/erp/ERPPage";
import StaffPage from "./pages/staff/StaffPage";
import StaffEditPage from "./pages/staff/StaffEditPage";
import BotsPage from "./pages/bots/BotsPage";
import BotEditPage from "./pages/bots/BotEditPage";
import ChannelsPage from "./pages/channels/ChannelsPage";
import OAuthCallbackPage from "./pages/oauth-callback/OAuthCallbackPage";
import InboxPage from "./pages/inbox/InboxPage";
import ComingSoonPage from "./pages/coming-soon/ComingSoonPage";
import GoogleDriveIntegrationPage from "./pages/integrations/GoogleDriveIntegrationPage";
import CarrierIntegrationPage from "./pages/integrations/CarrierIntegrationPage";
import CarrierSetupGuidePage from "./pages/integrations/CarrierSetupGuidePage";
import PaypalIntegrationPage from "./pages/integrations/PaypalIntegrationPage";
import AiAccountsPage from "./pages/integrations/AiAccountsPage";
import InventoryVisibilityPage from "./pages/admin/InventoryVisibilityPage";
// spec.md v1.1 F8 (Sprint 8): テナント発行者情報 (PO PDF / メール差出人) admin UI
import TenantProfilePage from "./pages/admin/TenantProfilePage";
// ADR-106: テナントポリシー設定 admin UI
import TenantPolicyPage from "./pages/admin/TenantPolicyPage";
// Sprint D2: Discord Guild 設定 admin UI
import DiscordConfigPage from "./pages/admin/DiscordConfigPage";
// ADR-091 KPI4: Discord アナウンス投稿 admin UI
import DiscordAnnouncePage from "./pages/admin/DiscordAnnouncePage";
// SaaS 管理者ハブ（ボトムタブシェル）
import AdminHubPage from "./pages/admin/AdminHubPage";
// SA-02 Stage 3: チャネルマスタ管理
import ChannelMastersPage from "./pages/admin/ChannelMastersPage";
// invoice-create-portfolio 便B: 関税の額の決まり
import DutyRulesPage from "./pages/admin/DutyRulesPage";
import ManagementCenterPage from "./pages/management-center/ManagementCenterPage";
import SettingsHubPage from "./pages/super-admin/settings/SettingsHubPage";
import SettingsMasterPage from "./pages/super-admin/settings/SettingsMasterPage";
import SharedTermsPage from "./pages/super-admin/settings/SharedTermsPage";
import TermProposalsPage from "./pages/super-admin/settings/TermProposalsPage";
import FxRatePage from "./pages/super-admin/FxRatePage";
import TaxRatesPage from "./pages/super-admin/TaxRatesPage";
import SaProductsPage from "./pages/super-admin/SaProductsPage";
import LoginRequestsPage from "./pages/super-admin/LoginRequestsPage";
import MetaReviewPage from "./pages/super-admin/MetaReviewPage";
import TenantLoginRequestsPage from "./pages/management-center/TenantLoginRequestsPage";
import ViewerAccountsPage from "./pages/super-admin/ViewerAccountsPage";
import ViewerTemplatesPage from "./pages/super-admin/ViewerTemplatesPage";
import TcgProductImportPage from "./pages/super-admin/TcgProductImportPage";
import TcgDistributionPage from "./pages/super-admin/TcgDistributionPage";  // CC_TASK_DISTUI-01
import TcgLineImportPage from "./pages/super-admin/TcgLineImportPage";  // MIG-04 Stage 1
import { LEGACY_SUPER_ADMIN_REDIRECTS } from "./pages/super-admin/legacyPageRedirects";
import AnalysisRulesPage from "./pages/super-admin/AnalysisRulesPage";  // CARD-ANALYSIS-RULE-P6-UI
import SupplierExtractionRulesPage from "./pages/super-admin/SupplierExtractionRulesPage";
import SupplierImportPage from "./pages/super-admin/SupplierImportPage";
import UnitImportPage from "./pages/super-admin/UnitImportPage";
import ConditionImportPage from "./pages/super-admin/ConditionImportPage";
import StatusMasterImportPage from "./pages/super-admin/StatusMasterImportPage";
import NoteMasterImportPage from "./pages/super-admin/NoteMasterImportPage";
import ProductCategoriesImportPage from "./pages/super-admin/ProductCategoriesImportPage";
import ProductCategoriesImportTenantPage from "./pages/product-categories/ProductCategoriesImportPage";
import AccountSettingsPage from "./pages/account-settings/AccountSettingsPage";
import BuybackPricesPage from "./pages/buyback-prices/BuybackPricesPage";
import CustomerHubPage from "./pages/crm/CustomerHubPage";
// ADR-069: デザインシステム パーツ保管庫（開発環境専用）
import DesignSystemPage from "./pages/design-system/DesignSystemPage";
// Task 1C: コンポーネント標準プレビュー（開発環境専用）
import DesignPreviewPage from "./pages/design-preview/DesignPreviewPage";
// ADR-SA-03: 顧客登録トークン基盤（公開・認証不要）
import RegisterPage from "./pages/register/RegisterPage";
import RegisterAddressPage from "./pages/register/RegisterAddressPage";
import RegisterChangeBillingPage from "./pages/register/RegisterChangeBillingPage";
import { Toaster } from "./components/loading";
import { AppUpdateNotice } from "./components/AppUpdateNotice";
import { SecretaryChat } from "./features/secretary/SecretaryChat";
import { useSecretaryWindow } from "./features/secretary/useSecretaryWindow";
import "./sidebar.css";
import "./topbar.css";
import "./components.css";
import "./pages-layout.css";
import "./hub-shell.css";
import "./company-forms.css";
import "./responsive.css";

function CompanyIdRedirect() {
  const { id } = useParams<{ id: string }>();
  return <Navigate to={`/crm/companies/${id}`} replace />;
}

/**
 * ShellSwitch — useIsMobile() で DesktopShell / MobileShell を切り替える。
 *
 * ADR-137: CSS @media による hide/show ではなく DOM 切り替えを採用。
 *   767px 以下 → MobileShell（hamburger + drawer）
 *   768px 以上 → DesktopShell（collapsed sidebar）
 *
 * BrowserRouter 内でレンダリングされるため useIsMobile / useNavigate ともに利用可。
 */
function ShellSwitch() {
  const isMobile = useIsMobile();
  const secretary = useSecretaryWindow();
  return (
    <>
      {isMobile ? (
        <MobileShell />
      ) : (
        <DesktopShell onOpenSecretary={secretary.visible ? secretary.openWindow : undefined} />
      )}
      <SecretaryChat isMobile={isMobile} secretary={secretary} />
    </>
  );
}

function App() {
  const { t } = useTranslation();
  // PR #166 F5: UiPrefsProvider は BrowserRouter の内側に配置する。
  //   - useNavigate などの react-router フックを将来 prefs フックから使えるようにする
  //   - インデント階層が PR diff として読みやすくなる
  return (
    <AuthProvider>
      {/* ADR-1054: 写しの置き場は 1 か所。AuthProvider の内側・BrowserRouter の外側 */}
      <QueryClientProvider client={queryClient}>
        <QueryAuthSync />
        <BrowserRouter>
          <UiPrefsProvider>
            <LocaleProvider>
              <ThemeProvider>
                <Toaster />
                <AppUpdateNotice />
                <Routes>
                  <Route path="/login" element={<LoginPage />} />
                  {/* ADR-1013: パスワード再設定・初回設定（メールのリンクから来る。認証不要） */}
                  <Route path="/reset-password" element={<ResetPasswordPage />} />
                  {/* ADR-1068: スタッフ自己登録の申込（管理者が手で送る /staff-join#k=<鍵>。認証不要） */}
                  <Route path="/staff-join" element={<StaffJoinPage />} />
                  {/* ADR-SA-03: 顧客登録フォーム（認証不要・トークン署名で検証） */}
                  <Route path="/register" element={<RegisterPage />} />
                  <Route path="/register/address" element={<RegisterAddressPage />} />
                  <Route path="/register/change-billing" element={<RegisterChangeBillingPage />} />
                  {/* フルスクリーン専用ルート: 認証あり・シェル（サイドバー/ヘッダー）なし */}
                  <Route element={<ProtectedRoute><Outlet /></ProtectedRoute>}>
                    <Route path="/management-center/integrations/:carrier/setup-guide" element={<CarrierSetupGuidePage />} />
                    {/* ADR-1068: 仮パスワードの変更ページ（シェル無し・このページ自身は他の API を呼ばない） */}
                    <Route path="/password-change" element={<PasswordChangePage />} />
                  </Route>
                  <Route
                    element={
                      <ProtectedRoute>
                        <ShellSwitch />
                      </ProtectedRoute>
                    }
                  >
                    <Route path="/" element={<DashboardPage />} />
                    <Route path="/dashboard/follow-ups" element={<FollowUpsPage />} />
                    <Route path="/dashboard/leads" element={<FunnelLeadsPage />} />
                    <Route path="/dashboard/revenue" element={<FunnelRevenuePage />} />
                    <Route path="/dashboard/reasons" element={<FunnelReasonsPage />} />
                    <Route path="/goals/settings" element={<GoalSettingPage />} />

                    {/* 旧ルート後方互換リダイレクト（/crm/* ハブへ転送） */}
                    <Route path="/leads"         element={<Navigate to="/crm/leads"     replace />} />
                    <Route path="/crm/leads/:id/edit" element={<LeadEditPage />} />
                    <Route path="/customers"     element={<Navigate to="/crm/companies"  replace />} />
                    <Route path="/companies"     element={<Navigate to="/crm/companies"  replace />} />
                    <Route path="/companies/:id" element={<CompanyIdRedirect />} />
                    <Route path="/contacts"      element={<Navigate to="/crm/contacts"   replace />} />
                    <Route path="/contacts/:id/edit" element={<ContactEditPage />} />
                    <Route path="/archive"       element={<Navigate to="/crm/archive"    replace />} />

                    {/* Phase 1-D Sprint 4: Meta Inbox UI（左ペイン会話 + 右ペインメッセージ） */}
                    <Route path="/lead-chat" element={<InboxPage />} />

                    {/* 顧客管理ハブ: 左サブナビ + 右コンテンツのシェル。権限に基づいて項目を制御 */}
                    <Route path="/crm" element={<CustomerHubPage />}>
                      <Route index element={<Navigate to="/crm/leads" replace />} />
                      {/* Phase 1-B-2 Step 5c-1: 新 B2B モデル（会社 + 担当者） */}
                      <Route path="leads"           element={<LeadsPage />} />
                      <Route path="companies"       element={<CompaniesPage />} />
                      {/* Step 5c-2: 会社詳細ページ（multi_branch 住所編集 + 担当者タブ） */}
                      <Route path="companies/:id"   element={<CompanyDetailPage />} />
                      <Route path="contacts"        element={<ContactsPage />} />
                      <Route path="archive"         element={<ArchivesPage />} />
                    </Route>

                    {/* 外部買取店の買取価格 */}
                    <Route path="/buyback-prices" element={<BuybackPricesPage />} />

                    {/* 在庫表（最終ユーザー向け offers ビュー / ADR-093 Phase 2） */}
                    <Route path="/inventory" element={<InventoryPage />} />
                    {/* 自社在庫（A在庫）管理（ADR SA-04/05） */}
                    <Route path="/own-inventory" element={<Navigate to="/management-center/own-inventory" replace />} />
                    {/* 商品マスタ CRUD（管理者向けに退避。操作は Page 内 hasPermission で制御） */}
                    <Route path="/admin/products/new" element={<ProductEditPage />} />
                    <Route path="/admin/products/:id/edit" element={<ProductEditPage />} />
                    <Route path="/admin/products" element={<ProductsPage />} />

                    {/* 見積・請求 */}
                    <Route path="/quotes/new" element={<QuoteCreatePage />} />
                    <Route path="/quotes/:id" element={<QuoteDetailPage />} />
                    <Route path="/quotes" element={<QuotesPage />} />
                    <Route path="/invoices/new" element={<InvoiceCreatePage />} />
                    <Route path="/invoices/:id" element={<InvoiceDetailPage />} />
                    <Route path="/invoices" element={<InvoicesPage />} />

                    {/* レポート */}
                    <Route path="/reports" element={<StaffReportsPage />} />

                    {/* FAQ */}
                    <Route
                      path="/faq"
                      element={
                        <ComingSoonPage
                          title={t("faq.title")}
                          description={t("faq.description")}
                        />
                      }
                    />

                    {/* 管理 */}
                    <Route path="/orders" element={<OrdersPage />} />
                    {/* 区切り4 (ADR-021 改修): 売上管理（受注管理から分離） */}
                    <Route path="/sales" element={<SalesPage />} />
                    {/* 報酬は管理センターに一つにまとめた。古い道は移す */}
                    <Route path="/commissions" element={<Navigate to="/management-center/compensation" replace />} />
                    <Route
                      path="/commission-settings"
                      element={<Navigate to="/management-center/compensation?tab=settings" replace />}
                    />
                    <Route path="/staff" element={<StaffPage />} />
                    <Route path="/staff/:id/edit" element={<StaffEditPage />} />
                    <Route path="/bots" element={<BotsPage />} />
                    <Route path="/bots/:id/edit" element={<BotEditPage />} />
                    <Route path="/teams" element={<TeamsPage />} />
                    <Route path="/teams/:id/edit" element={<TeamEditPage />} />
                    <Route path="/roles" element={<RolesPage />} />
                    <Route path="/data" element={<ERPPage />} />
                    <Route path="/suppliers" element={<SuppliersPage />} />
                    <Route path="/suppliers/import" element={<SupplierImportTenantPage />} />
                    <Route path="/management-center/units/import" element={<UnitImportTenantPage />} />
                    <Route path="/management-center/own-inventory/import" element={<OwnInventoryImportPage />} />
                    <Route path="/management-center/conditions/import" element={<ConditionImportTenantPage />} />
                    <Route path="/management-center/status-master/import" element={<StatusMasterImportTenantPage />} />
                    <Route path="/management-center/note-master/import" element={<NoteMasterImportTenantPage />} />
                    <Route path="/management-center/product-categories/import" element={<ProductCategoriesImportTenantPage />} />
                    <Route path="/suppliers/:id/edit" element={<SupplierEditPage />} />
                    <Route path="/shifts" element={<ShiftsPage />} />
                    <Route path="/schedule" element={<SchedulePage />} />
                    <Route path="/schedule/settings" element={<ScheduleSettingsPage />} />

                    {/* Phase 1-D Sprint 3: Meta Inbox 接続管理 */}
                    <Route path="/channels" element={<ChannelsPage />} />
                    {/* Facebook OAuth dialog からの redirect_uri。code/state を backend へ送信し /channels に戻す */}
                    <Route
                      path="/channels/oauth/callback"
                      element={<OAuthCallbackPage />}
                    />

                    {/* 設定 */}
                    <Route path="/settings" element={<NotificationsPage />} />
                    {/* 個人アカウント設定 */}
                    <Route path="/account/settings" element={<AccountSettingsPage />} />

                    {/* その他 */}
                    <Route
                      path="/templates"
                      element={
                        <ComingSoonPage
                          title={t("templates.title")}
                          description={t("templates.description")}
                        />
                      }
                    />

                    {/* AY-2g: 旧スタンドアロンページ3つは LINE解析へ転送（対応表は legacyPageRedirects.ts） */}
                    {LEGACY_SUPER_ADMIN_REDIRECTS.map(r => <Route key={r.from} path={r.from} element={<Navigate to={r.to} replace />} />)}
                    <Route path="/super-admin/tcg-product-master/import" element={<TcgProductImportPage />} />
                    {/* 全体設定ハブ (is_super_admin 限定、ハブ内で 403 ガード)。項目の正本は settingsNav.ts */}
                    <Route path="/super-admin/settings" element={<SettingsHubPage />}>
                      <Route index element={<Navigate to="fx-rate" replace />} />
                      {/* 為替レート SSOT */}
                      <Route path="fx-rate" element={<FxRatePage />} />
                      {/* 消費税率（ADR-1061 便2-2a） */}
                      <Route path="tax-rates" element={<TaxRatesPage />} />
                      {/* 商材とプラン（ADR-1061 便2b） */}
                      <Route path="sa-products" element={<SaProductsPage />} />
                      {/* 翻訳の用語（ADR-1101）: 全社共通の用語と、会社からの提案 */}
                      <Route path="translation-terms" element={<SharedTermsPage />} />
                      <Route path="translation-term-proposals" element={<TermProposalsPage />} />
                      <Route path="masters/:key" element={<SettingsMasterPage />} />
                    </Route>
                    {/* ADR-1055: ログインの許可待ち (is_super_admin 限定、Page 内で 403 の表示) */}
                    <Route
                      path="/super-admin/users/login-requests"
                      element={<LoginRequestsPage />}
                    />
                    {/* ADR-1055 What 11: Meta 審査用のスイッチ (is_super_admin 限定、Page 内で 403 の表示) */}
                    <Route
                      path="/super-admin/users/meta-review"
                      element={<MetaReviewPage />}
                    />
                    {/* CC_TASK_DISTUI-01: 配信先管理 (is_super_admin 限定) */}
                    <Route
                      path="/super-admin/tcg-distribution"
                      element={<TcgDistributionPage />}
                    />
                    {/* MIG-04 Stage 1: LINE エクスポート取り込み (is_super_admin 限定) */}
                    <Route
                      path="/super-admin/tcg-line-import"
                      element={<TcgLineImportPage />}
                    />
                    {/* CARD-ANALYSIS-RULE-P6-UI: 解析管理（完売ルール・日付ルール） (is_super_admin 限定) */}
                    <Route
                      path="/super-admin/analysis-rules"
                      element={<AnalysisRulesPage />}
                    />
                    <Route
                      path="/super-admin/supplier-extraction-rules"
                      element={<SupplierExtractionRulesPage />}
                    />
                    <Route
                      path="/super-admin/masters/suppliers/import"
                      element={<SupplierImportPage />}
                    />
                    <Route
                      path="/super-admin/masters/units/import"
                      element={<UnitImportPage />}
                    />
                    <Route
                      path="/super-admin/masters/conditions/import"
                      element={<ConditionImportPage />}
                    />
                    <Route
                      path="/super-admin/masters/status-master/import"
                      element={<StatusMasterImportPage />}
                    />
                    <Route
                      path="/super-admin/masters/note-master/import"
                      element={<NoteMasterImportPage />}
                    />
                    <Route
                      path="/super-admin/masters/product-categories/import"
                      element={<ProductCategoriesImportPage />}
                    />
                    <Route path="/super-admin/users" element={<Navigate to="/super-admin/users/viewers" replace />} />
                    <Route path="/super-admin/users/viewers" element={<ViewerAccountsPage />} />
                    <Route path="/super-admin/users/viewer-templates" element={<ViewerTemplatesPage />} />
                    {/* SaaS 管理者ハブ（ボトムタブ統合） */}
                    <Route path="/admin" element={<AdminHubPage />}>
                      <Route index element={<Navigate to="tenant-profile" replace />} />
                      {/* Sprint 8 / F8: テナント admin (tenant.profile.edit / view) */}
                      <Route path="tenant-profile"      element={<TenantProfilePage />} />
                      {/* ADR-106: テナントポリシー設定 (tenant.profile.edit / view) */}
                      <Route path="tenant-policy"       element={<TenantPolicyPage />} />
                      {/* Sprint D2: Discord Guild 設定 (tenant.profile.edit / view) */}
                      <Route path="discord-config"      element={<DiscordConfigPage />} />
                      {/* ADR-091 KPI4: Discord アナウンス投稿 */}
                      <Route path="discord-announce"    element={<DiscordAnnouncePage />} />
                      {/* テナント admin（tenant.inventory_visibility.edit 権限が必要、Page 内で 403 ガード） */}
                      <Route path="inventory-visibility" element={<InventoryVisibilityPage />} />
                      {/* SA-02 Stage 3: 手動チャネル管理 */}
                      <Route path="channel-masters" element={<ChannelMastersPage />} />
                    </Route>

                    {/* ADR-069: デザインシステム パーツ保管庫（開発環境専用） */}
                    {import.meta.env.DEV && (
                      <Route path="/design-system" element={<DesignSystemPage />} />
                    )}
                    {/* Task 1C: コンポーネント標準プレビュー（ログイン後 URL 直打ちで確認可・ナビ未掲載） */}
                    <Route path="/design-preview" element={<DesignPreviewPage />} />

                    {/* 管理センター: 左サブナビ + 右コンテンツのシェル。権限に基づいて項目を制御 */}
                    <Route path="/management-center" element={<ManagementCenterPage />}>
                      <Route index element={<Navigate to="staff" replace />} />
                      <Route path="teams"               element={<TeamsPage />} />
                      <Route path="staff"               element={<StaffPage />} />
                      <Route path="shifts"              element={<ShiftsPage />} />
                      <Route path="roles"               element={<RolesPage />} />
                      <Route path="inventory-visibility" element={<InventoryVisibilityPage />} />
                      <Route path="commission"          element={<Navigate to="/management-center/compensation" replace />} />
                      <Route path="compensation"        element={<CompensationPage />} />
                      <Route path="compensation/:userId" element={<CompensationDetailPage />} />
                      <Route path="tenant-profile"      element={<TenantProfilePage />} />
                      {/* 管理センター左メニューを保ったまま開くため /admin/* と同じページを再掲 */}
                      <Route path="tenant-policy"       element={<TenantPolicyPage />} />
                      <Route path="discord-config"      element={<DiscordConfigPage />} />
                      <Route path="discord-announce"    element={<DiscordAnnouncePage />} />
                      <Route path="channel-masters"     element={<ChannelMastersPage />} />
                      <Route path="duty-rules"          element={<DutyRulesPage />} />
                      <Route path="channels"            element={<ChannelsPage />} />
                      <Route path="bots"                element={<BotsPage />} />
                      <Route path="login-requests"      element={<TenantLoginRequestsPage />} />
                      <Route path="suppliers"           element={<SuppliersPage />} />
                      <Route path="own-inventory"       element={<OwnInventoryPage />} />
                      <Route path="status-master"       element={<StatusMasterPage />} />
                      <Route path="translation-terms"   element={<TranslationTermsPage />} />
                      <Route path="conditions"          element={<ConditionsPage />} />
                      <Route path="product-categories" element={<ProductCategoriesPage />} />
                      <Route path="units"              element={<UnitsPage />} />
                      <Route path="note-master"        element={<NoteMasterPage />} />
                      <Route path="data"                element={<ERPPage />} />
                      {/* API 連携（各サービスとも現状は「現在作成中」プレースホルダー） */}
                      <Route path="integrations/google-drive" element={<GoogleDriveIntegrationPage />} />
                      <Route path="integrations/fedex"        element={<CarrierIntegrationPage carrier="fedex" />} />
                      <Route path="integrations/dhl"          element={<CarrierIntegrationPage carrier="dhl" />} />
                      <Route path="integrations/ups"          element={<CarrierIntegrationPage carrier="ups" />} />
                      <Route path="integrations/paypal"       element={<PaypalIntegrationPage />} />
                      <Route path="integrations/ai"           element={<AiAccountsPage />} />
                      <Route path="notifications"       element={<NotificationsPage />} />
                      <Route path="reports"             element={<StaffReportsPage />} />
                    </Route>
                  </Route>
                </Routes>
              </ThemeProvider>
            </LocaleProvider>
          </UiPrefsProvider>
        </BrowserRouter>
      </QueryClientProvider>
    </AuthProvider>
  );
}

export default App;
