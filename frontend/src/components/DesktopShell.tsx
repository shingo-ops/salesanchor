/**
 * DesktopShell — PC 専用 Shell（ADR-022: Meta Business Suite 風サイドバー）
 *
 * PR-R2-C: Layout.tsx から rename。mobile 固有コードを削除し DesktopShell に特化。
 *   - isMobileSidebarOpen / openMobileSidebar / closeMobileSidebar を削除
 *   - sidebar-mobile-backdrop / mobile-menu-btn を削除
 *   - handleNavClick を handleSidebarLeave に統一（PC のみ考慮）
 *
 * ADR-137: App.tsx の useIsMobile() により 767px 以下では MobileShell が使われる。
 *          DesktopShell は 768px 以上（tablet 含む）で利用される。
 *
 * 構成:
 *   app-shell (flex row)
 *   ├── sidebar-panel  細幅68px→ホバーで240pxに展開, アイコン+ラベル+アコーディオン
 *   └── app-body       topbar(検索+ユーザー) + app-content
 *
 * 変更履歴:
 *   2026-04-16: Phase 1対応
 *   2026-04-17: GAS版互換の2段ナビに刷新
 *   2026-05-11: ADR-022 — 左サイドバー + Meta Business Suite 配色に刷新
 *   2026-05-14: ADR-027 — i18n対応（useTranslation + useLocale）
 *   2026-05-14: ADR-033 — テーマ切り替えボタン追加（useTheme）
 *   2026-06-16: PR-R2-C — Layout.tsx → DesktopShell.tsx rename + mobile コード削除
 */

import { useCallback, useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { NAV_ICONS, THEME_ICONS, GlobeIcon, LeadChatIcon, ACCOUNT_ICONS } from "../constants/icons";
import { useTranslation } from "react-i18next";
import { useAuth } from "../contexts/AuthContext";
import { useLocale } from "../contexts/LocaleContext";
import { useTheme } from "../contexts/ThemeContext";
import { useUiPrefs } from "../contexts/UiPrefsContext";
import { usePermissions } from "../hooks/usePermissions";
import { canSeeMenu } from "../constants/menuPermissions";
import { useSuperAdmin } from "../hooks/useSuperAdmin";
import { useSSE } from "../hooks/useSSE";
import { RealtimeProvider } from "../lib/realtime/RealtimeProvider";
import NoticeBell from "./NoticeBell";
import RecoveryCodePrompt from "../features/auth/RecoveryCodePrompt";
import { listConversations } from "../lib/messages";
import ConfirmModal from "./ConfirmModal";
import { LoadingBlock } from "./loading";
import { ICON } from "../constants/iconSizes";
import type { NavItem } from "../types/nav";

/* ------------------------------------------------------------------ */
/* SidebarAccordion                                                     */
/* ------------------------------------------------------------------ */

interface SidebarAccordionProps {
  label: string;
  icon: React.ReactNode;
  items: NavItem[];
  activePaths: string[];
  isExpanded: boolean;
  isOpen: boolean;
  onToggle: () => void;
  onNavClick?: () => void;
}

function SidebarAccordion({
  label, icon, items, activePaths, isExpanded, isOpen, onToggle, onNavClick,
}: SidebarAccordionProps) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const isActive = activePaths.some((p) => pathname.startsWith(p));

  if (items.length === 0) return null;

  return (
    <div className="sidebar-accordion-wrap">
      <button
        className={`sidebar-item sidebar-accordion-btn${isActive ? " active" : ""}`}
        onClick={onToggle}
        aria-expanded={isOpen}
      >
        <span className="sidebar-icon">{icon}</span>
        <span className="sidebar-label">{label}</span>
        {isExpanded && (
          <span className={`sidebar-caret${isOpen ? " open" : ""}`}>
            <NAV_ICONS.chevronDown size={ICON.sm} />
          </span>
        )}
      </button>

      {isExpanded && isOpen && (
        <div className="sidebar-accordion-menu">
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive: a }) => `sidebar-sub-item${a ? " active" : ""}`}
              onClick={onNavClick}
            >
              {t(item.labelKey)}
            </NavLink>
          ))}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* DesktopShell                                                         */
/* ------------------------------------------------------------------ */

export default function DesktopShell({ onOpenSecretary }: { onOpenSecretary?: () => void }) {
  const { t } = useTranslation();
  const { locale, changeLanguage } = useLocale();
  const { theme, changeTheme } = useTheme();
  const { user, signOut } = useAuth();
  const { hasPermission, hasAny, loading: permsLoading } = usePermissions();
  const { isSuperAdmin } = useSuperAdmin();
  const { prefs, loading: uiPrefsLoading, staffName } = useUiPrefs();
  const navigate = useNavigate();
  const navLoading = permsLoading || uiPrefsLoading;

  const location = useLocation();
  const isInbox = location.pathname === "/lead-chat";
  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [sidebarExpanded, setSidebarExpanded] = useState(false);
  const [sidebarExpandSuppressed, setSidebarExpandSuppressed] = useState(false);
  const [openAccordion, setOpenAccordion] = useState<string | null>(null);

  // ---------------------------------------------------------------------------
  // Phase 3: 未読バッジ（ナビ全体に表示）
  // ---------------------------------------------------------------------------
  const [unreadCount, setUnreadCount] = useState(0);
  const loadUnreadCount = useCallback(async () => {
    try {
      const data = await listConversations({ unread_only: true });
      setUnreadCount((data.conversations || []).length);
    } catch {
      // パーミッションなし・未認証等はバッジ非表示のまま維持
    }
  }, []);
  useEffect(() => { loadUnreadCount(); }, [loadUnreadCount]);
  useSSE({ endpoint: "/api/v1/conversations/stream", onUpdate: loadUnreadCount });

  const toggleAccordion = (key: string) => {
    const next = openAccordion === key ? null : key;
    setOpenAccordion(next);
    if (next !== null) setSidebarExpanded(true); // アコーディオンを開く際はサイドバーも展開
  };

  // PC: mouse leave でサイドバーを折りたたむ。
  // nav item click 後は一時的に hover 展開を抑止し、マウスが離れたら通常挙動へ戻す。
  const handleSidebarLeave = () => {
    setSidebarExpanded(false);
    setOpenAccordion(null);
    setSidebarExpandSuppressed(false);
  };

  const handleSidebarEnter = () => {
    if (!sidebarExpandSuppressed) {
      setSidebarExpanded(true);
    }
  };

  const handleSidebarNavClick = () => {
    setSidebarExpanded(false);
    setOpenAccordion(null);
    setSidebarExpandSuppressed(true);
  };

  // ルート遷移後も展開状態を残さない。
  // クリック時に閉じても、遷移先で hover 判定が残るケースをここで吸収する。
  useEffect(() => {
    setSidebarExpanded(false);
    setOpenAccordion(null);
  }, [location.pathname]);

  /* ---- permission-filtered sub-item lists ---- */

  const showCrmLink = canSeeMenu("leads", hasAny);

  const showSalesLink =
    prefs.show_sales_menu &&
    canSeeMenu("quotesInvoices", hasAny);
  const salesLinkTo = hasPermission("quotes.view") ? "/quotes" : "/invoices";

  // 管理センターリンクを表示する権限チェック（いずれか1つでも持っていれば表示）
  // ※ isSuperAdmin は管理センターとは別に専用メニューを持つため除外
  const showManagementCenter = hasAny(
    "staff.view", "teams.view", "roles.view", "bots.view",
    "shifts.view", "channels.view", "erp.view", "orders.view",
    "customers.view", "suppliers.view",
    "tenant.profile.view",
  );

  // SaaS管理者専用メニュー項目（is_super_admin のみに表示）
  // 「抽出ルール設定」は解析管理ページ内サブナビに統合済み（ADR-144 hub-shell構造）
  // 順序: LINE解析 → 買取相場 → 利用者管理 → 全体設定
  const saasAdminItems: NavItem[] = isSuperAdmin ? [
    { to: "/super-admin/analysis-rules",              labelKey: "nav.superAdminAnalysisRules" },
    { to: "/buyback-prices",                          labelKey: "nav.buybackPrices" },
    { to: "/super-admin/users",                       labelKey: "nav.superAdminViewers" },
    { to: "/super-admin/settings",                    labelKey: "nav.superAdminSettings" },
  ] : [];

  const moreItems: NavItem[] = [];

  return (
    <RealtimeProvider>
    <RecoveryCodePrompt />
    <div className="app-shell">
      {/* ============ Sidebar ============ */}
      <aside
        id="sidebar-panel"
        className={`sidebar-panel${sidebarExpanded ? " sidebar-expanded" : ""}${sidebarExpandSuppressed ? " sidebar-hover-suppressed" : ""}`}
        onMouseEnter={handleSidebarEnter}
        onMouseLeave={handleSidebarLeave}
      >
        {/* Logo */}
        <div className="sidebar-logo-area">
          <img src="/favicon.png" alt="Sales Anchor" className="sidebar-logo-icon" />
          {sidebarExpanded && (
            <img src="/logo.png" alt="Sales Anchor" className="sidebar-logo-text-img" />
          )}
        </div>

        {/* Nav */}
        <nav className="sidebar-nav-items">
          {navLoading ? (
            <div className="sidebar-loading-dot"><LoadingBlock size="sm" inline /></div>
          ) : (
            <>
              {canSeeMenu("dashboard", hasAny) && (
                <NavLink
                  to="/"
                  end
                  className={({ isActive }) => `sidebar-item${isActive ? " active" : ""}`}
                  onClick={handleSidebarNavClick}
                >
                  <span className="sidebar-icon"><NAV_ICONS.dashboard size={ICON.base} /></span>
                  <span className="sidebar-label">{t("nav.dashboard")}</span>
                </NavLink>
              )}

              <NavLink
                to="/schedule"
                className={({ isActive }) => `sidebar-item${isActive ? " active" : ""}`}
                onClick={handleSidebarNavClick}
              >
                <span className="sidebar-icon"><NAV_ICONS.schedule size={ICON.base} /></span>
                <span className="sidebar-label">{t("nav.schedule")}</span>
              </NavLink>

              {prefs.show_chat_menu && (
                <NavLink
                  to="/lead-chat"
                  className={({ isActive }) => `sidebar-item${isActive ? " active" : ""}`}
                  onClick={handleSidebarNavClick}
                >
                  <span className="sidebar-icon">
                    <LeadChatIcon size={ICON.base} />
                  </span>
                  <span className="sidebar-label">{t("nav.leadChat")}</span>
                  {unreadCount > 0 && (
                    <span
                      className="nav-unread-badge"
                      aria-label={t("inbox.unreadBadge", { count: unreadCount })}
                    >
                      {unreadCount > 99 ? "99+" : unreadCount}
                    </span>
                  )}
                </NavLink>
              )}

              {canSeeMenu("inventory", hasAny) && (
                <NavLink
                  to="/inventory"
                  className={({ isActive }) => `sidebar-item${isActive ? " active" : ""}`}
                  onClick={handleSidebarNavClick}
                >
                  <span className="sidebar-icon"><NAV_ICONS.inventory size={ICON.base} /></span>
                  <span className="sidebar-label">{t("nav.inventory")}</span>
                </NavLink>
              )}

              {/* 商品マスタ管理は管理センターのスーパー管理者セクションへ集約（ADR-093 / 重複排除）。 */}

              {showSalesLink && (
                <NavLink
                  to={salesLinkTo}
                  className={() => {
                    const on =
                      location.pathname.startsWith("/quotes") ||
                      location.pathname.startsWith("/invoices");
                    return `sidebar-item${on ? " active" : ""}`;
                  }}
                  onClick={handleSidebarNavClick}
                >
                  <span className="sidebar-icon"><NAV_ICONS.fileText size={ICON.base} /></span>
                  <span className="sidebar-label">{t("nav.quotesInvoices")}</span>
                </NavLink>
              )}

              {showCrmLink && (
                <NavLink
                  to="/crm"
                  className={() => {
                    const onCrm =
                      location.pathname === "/crm" ||
                      location.pathname.startsWith("/crm/");
                    return `sidebar-item${onCrm ? " active" : ""}`;
                  }}
                  onClick={handleSidebarNavClick}
                >
                  <span className="sidebar-icon"><NAV_ICONS.leads size={ICON.base} /></span>
                  <span className="sidebar-label">{t("nav.leads")}</span>
                </NavLink>
              )}

              {canSeeMenu("orders", hasAny) && (
                <NavLink
                  to="/orders"
                  className={({ isActive }) => `sidebar-item${isActive ? " active" : ""}`}
                  onClick={handleSidebarNavClick}
                >
                  <span className="sidebar-icon"><NAV_ICONS.orders size={ICON.base} aria-hidden="true" /></span>
                  <span className="sidebar-label">{t("nav.orders")}</span>
                </NavLink>
              )}

              {/* 区切り4 (ADR-021 改修): 売上管理（受注管理の直下）。
                  専用権限 sales.view は未定義のため orders.view を流用。 */}
              {canSeeMenu("sales", hasAny) && (
                <NavLink
                  to="/sales"
                  className={({ isActive }) => `sidebar-item${isActive ? " active" : ""}`}
                  onClick={handleSidebarNavClick}
                >
                  <span className="sidebar-icon"><NAV_ICONS.sales size={ICON.base} aria-hidden="true" /></span>
                  <span className="sidebar-label">{t("nav.sales")}</span>
                </NavLink>
              )}

              {/* 区切り4 (ADR-021 改修): 報酬管理（売上管理の直下）。
                  専用権限 commissions.view は未定義のため orders.view を流用。 */}
              {canSeeMenu("commissions", hasAny) && (
                <NavLink
                  to="/commissions"
                  className={({ isActive }) => `sidebar-item${isActive ? " active" : ""}`}
                  onClick={handleSidebarNavClick}
                >
                  <span className="sidebar-icon"><NAV_ICONS.commissions size={ICON.base} aria-hidden="true" /></span>
                  <span className="sidebar-label">{t("nav.commissions")}</span>
                </NavLink>
              )}

              {showManagementCenter && (
                <NavLink
                  to="/management-center"
                  className={({ isActive }) => `sidebar-item${isActive ? " active" : ""}`}
                  onClick={handleSidebarNavClick}
                >
                  <span className="sidebar-icon"><NAV_ICONS.admin size={ICON.base} /></span>
                  <span className="sidebar-label">{t("nav.managementCenter")}</span>
                </NavLink>
              )}

              {/* 通知設定は管理センター（/management-center/notifications）に統合済み */}

              {/* SaaS管理者専用メニュー — is_super_admin のみ表示・一般テナントには非表示 */}
              {isSuperAdmin && (
                <>
                  <div className="sidebar-divider" aria-hidden="true" />
                  {saasAdminItems.map((item) => (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      className={({ isActive }) => `sidebar-item${isActive ? " active" : ""}`}
                      onClick={handleSidebarNavClick}
                    >
                      <span className="sidebar-icon"><NAV_ICONS.saasAdmin size={ICON.base} /></span>
                      <span className="sidebar-label">{t(item.labelKey)}</span>
                    </NavLink>
                  ))}
                </>
              )}

              <SidebarAccordion
                label={t("nav.more")}
                icon={<NAV_ICONS.more size={ICON.base} />}
                items={moreItems}
                activePaths={["/templates"]}
                isExpanded={sidebarExpanded}
                isOpen={openAccordion === "more"}
                onToggle={() => toggleAccordion("more")}
                onNavClick={handleSidebarNavClick}
              />
            </>
          )}
        </nav>

        {/* 下の欄: 項目が多くて nav が巻いても、いつも左下に見える */}
        {onOpenSecretary && (
          <div className="sidebar-footer">
            <div className="sidebar-divider" />
            <button
              type="button"
              className="sidebar-item"
              onClick={() => {
                handleSidebarNavClick();
                onOpenSecretary();
              }}
            >
              <span className="sidebar-icon"><LeadChatIcon size={ICON.base} /></span>
              <span className="sidebar-label">{t("secretary.open")}</span>
            </button>
          </div>
        )}
      </aside>

      {/* ============ Main body ============ */}
      <div className="app-body">
        {/* Content */}
        <main className={`app-content${isInbox ? " app-content--inbox" : ""}`}>
          <Outlet />
        </main>
      </div>

      {/* ============ 右上の固定の入れ物: 鈴 + アバター（Chrome / Meta style） ============ */}
      <div className="top-right-cluster">
        <NoticeBell />
        <button
          className="avatar-btn"
          onClick={() => setDrawerOpen(true)}
          aria-label={t("nav.openUserMenu")}
          data-tooltip={t("nav.openUserMenu")}
        >
          {user?.email ? user.email[0].toUpperCase() : <NAV_ICONS.logout size={18} />}
        </button>
      </div>

      {/* ============ User drawer backdrop ============ */}
      {drawerOpen && (
        <div
          className="user-drawer-backdrop"
          onClick={() => setDrawerOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* ============ User drawer panel ============ */}
      <div
        className={`user-drawer${drawerOpen ? " user-drawer--open" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={t("nav.account")}
      >
        <div className="user-drawer-header">
          <span className="user-drawer-title">{t("nav.account")}</span>
          <button
            className="user-drawer-close"
            onClick={() => setDrawerOpen(false)}
            aria-label={t("common.close")}
            data-tooltip={t("common.close")}
          >
            <NAV_ICONS.close size={ICON.md} aria-hidden="true" />
          </button>
        </div>
        <div className="user-drawer-body">
          <div className="user-drawer-email">{user?.email}</div>
          {staffName && <div className="user-drawer-name">{staffName}</div>}

          <button
            className="user-drawer-action"
            onClick={() => { setDrawerOpen(false); navigate("/account/settings"); }}
          >
            <ACCOUNT_ICONS.profile size={ICON.md} aria-hidden="true" />
            <span>{t("nav.accountSettings")}</span>
          </button>

          <hr className="user-drawer-sep" />

          <button
            className="user-drawer-action"
            onClick={() => changeTheme(theme === "light" ? "dark" : "light")}
          >
            {theme === "light"
              ? <THEME_ICONS.light size={ICON.md} aria-hidden="true" />
              : <THEME_ICONS.dark size={ICON.md} aria-hidden="true" />}
            <span>{theme === "light" ? t("nav.switchToDark") : t("nav.switchToLight")}</span>
          </button>

          <button
            className="user-drawer-action"
            onClick={() => changeLanguage(locale === "ja" ? "en" : "ja")}
          >
            <GlobeIcon size={ICON.md} aria-hidden="true" />
            <span>{locale === "ja" ? t("language.en") : t("language.ja")}</span>
          </button>

          <button
            className="user-drawer-action user-drawer-action--danger"
            onClick={() => { setDrawerOpen(false); setShowLogoutConfirm(true); }}
          >
            <NAV_ICONS.logout size={ICON.md} aria-hidden="true" />
            <span>{t("nav.signOut")}</span>
          </button>
        </div>
      </div>

      <ConfirmModal
        open={showLogoutConfirm}
        title={t("nav.signOutTitle")}
        message={t("nav.signOutMessage")}
        confirmLabel={t("nav.signOut")}
        onConfirm={() => { setShowLogoutConfirm(false); signOut(); }}
        onCancel={() => setShowLogoutConfirm(false)}
      />
    </div>
    </RealtimeProvider>
  );
}
