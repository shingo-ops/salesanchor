import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import DesktopShell from "./DesktopShell";

const { mockHasPermission, mockHasAny, mockIsSuperAdmin } = vi.hoisted(() => ({
  mockIsSuperAdmin: vi.fn<() => boolean>(() => false),
  mockHasPermission: vi.fn<(perm: string) => boolean>(() => false),
  mockHasAny: vi.fn<(...keys: string[]) => boolean>(() => false),
}));

vi.mock("../features/auth/RecoveryCodePrompt", () => ({ default: () => null }));
vi.mock("react-i18next", () => ({
  initReactI18next: { type: "3rdParty", init: vi.fn() },
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual<typeof import("react-router-dom")>("react-router-dom");
  return {
    ...actual,
    Outlet: () => <div data-testid="outlet" />,
    useNavigate: () => vi.fn(),
  };
});

vi.mock("../contexts/AuthContext", () => ({
  useAuth: () => ({
    user: { email: "test@example.com" },
    signOut: vi.fn(),
  }),
}));

vi.mock("../contexts/LocaleContext", () => ({
  useLocale: () => ({ locale: "ja", changeLanguage: vi.fn() }),
}));

vi.mock("../contexts/ThemeContext", () => ({
  useTheme: () => ({ theme: "light", changeTheme: vi.fn() }),
}));

vi.mock("../contexts/UiPrefsContext", () => ({
  useUiPrefs: () => ({
    prefs: { show_chat_menu: false, show_sales_menu: false },
    loading: false,
    staffName: "Test Staff",
  }),
}));

vi.mock("../hooks/usePermissions", () => ({
  usePermissions: () => ({
    hasPermission: mockHasPermission,
    hasAny: mockHasAny,
    loading: false,
  }),
}));

vi.mock("../hooks/useSuperAdmin", () => ({
  useSuperAdmin: () => ({ isSuperAdmin: mockIsSuperAdmin() }),
}));

vi.mock("../hooks/useSSE", () => ({
  useSSE: () => undefined,
}));

vi.mock("../lib/messages", () => ({
  listConversations: vi.fn().mockResolvedValue({ conversations: [] }),
}));

vi.mock("../constants/icons", () => {
  const Icon = ({ size }: { size?: number }) => <span data-testid="icon" data-size={size} />;
  return {
    BellOutline: Icon,
    NAV_ICONS: {
      close: Icon,
      dashboard: Icon,
      schedule: Icon,
      inventory: Icon,
      fileText: Icon,
      leads: Icon,
      orders: Icon,
      sales: Icon,
      admin: Icon,
      saasAdmin: Icon,
      chevronDown: Icon,
      more: Icon,
      logout: Icon,
    },
    THEME_ICONS: { light: Icon, dark: Icon },
    GlobeIcon: Icon,
    LeadChatIcon: Icon,
    ACCOUNT_ICONS: { profile: Icon },
  };
});

vi.mock("../constants/iconSizes", () => ({
  ICON: { base: 20, md: 16, sm: 14 },
}));

vi.mock("./ConfirmModal", () => ({
  default: () => null,
}));

function renderDesktopShell() {
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <DesktopShell />
    </MemoryRouter>,
  );
}

describe("DesktopShell", () => {
  beforeEach(() => {
    mockHasPermission.mockImplementation((perm: string) => perm === "dashboard.view" || perm === "schedule.view");
    mockHasAny.mockReturnValue(false);
    mockIsSuperAdmin.mockReturnValue(false);
  });

  // K1: the operator rows are only LINE analysis, buyback prices, user management and global settings.
  it("shows exactly four operator rows for a super admin and none for others", () => {
    const operatorPaths = ["/super-admin/analysis-rules", "/buyback-prices", "/super-admin/users", "/super-admin/settings"];
    const hrefs = () =>
      screen.queryAllByRole("link").map(a => a.getAttribute("href")).filter(h => h?.startsWith("/super-admin") || h === "/buyback-prices");
    const none = renderDesktopShell();
    expect(hrefs()).toEqual([]);
    none.unmount();

    mockIsSuperAdmin.mockReturnValue(true);
    renderDesktopShell();
    expect(hrefs()).toEqual(operatorPaths);
    expect(screen.getByRole("link", { name: "nav.superAdminViewers" }).getAttribute("href")).toBe("/super-admin/users");
    expect(screen.getByRole("link", { name: "nav.superAdminSettings" }).getAttribute("href")).toBe("/super-admin/settings");
    expect(screen.queryByRole("link", { name: "nav.superAdminFxRate" })).toBeNull();
    expect(screen.queryByRole("link", { name: "nav.superAdminLoginRequests" })).toBeNull();
  });

  it("keeps the sidebar collapsed after nav click until mouse leaves", async () => {
    const { container } = renderDesktopShell();
    const sidebar = container.querySelector("#sidebar-panel");
    expect(sidebar).toBeTruthy();

    fireEvent.mouseEnter(sidebar!);
    expect(container.querySelector(".sidebar-expanded")).toBeTruthy();

    fireEvent.click(screen.getByRole("link", { name: "nav.schedule" }));
    expect(container.querySelector(".sidebar-expanded")).toBeNull();
    expect(sidebar?.classList.contains("sidebar-hover-suppressed")).toBe(true);

    fireEvent.mouseEnter(sidebar!);
    expect(container.querySelector(".sidebar-expanded")).toBeNull();

    fireEvent.mouseLeave(sidebar!);
    fireEvent.mouseEnter(sidebar!);
    await waitFor(() => {
      expect(container.querySelector(".sidebar-expanded")).toBeTruthy();
    });
    expect(sidebar?.classList.contains("sidebar-hover-suppressed")).toBe(false);
  });

  it("puts the secretary entry under the nav and calls onOpenSecretary once, collapsing the sidebar", () => {
    const onOpenSecretary = vi.fn();
    const { container } = render(
      <MemoryRouter initialEntries={["/"]}>
        <DesktopShell onOpenSecretary={onOpenSecretary} />
      </MemoryRouter>,
    );
    const footer = container.querySelector(".sidebar-footer");
    expect(footer).not.toBeNull();
    const buttons = within(footer as HTMLElement).getAllByRole("button", { name: "secretary.open" });
    expect(buttons).toHaveLength(1);
    expect(container.querySelector("nav")!.contains(buttons[0])).toBe(false);

    fireEvent.mouseEnter(container.querySelector("#sidebar-panel")!);
    expect(container.querySelector(".sidebar-expanded")).toBeTruthy();
    fireEvent.click(buttons[0]);
    expect(onOpenSecretary).toHaveBeenCalledTimes(1);
    expect(container.querySelector(".sidebar-expanded")).toBeNull();
  });

  it("has no compensation management entry and shows the management center to everyone", () => {
    renderDesktopShell();
    const hrefs = screen.getAllByRole("link").map((a) => a.getAttribute("href"));
    expect(hrefs).not.toContain("/commissions");
    expect(screen.getByRole("link", { name: "nav.managementCenter" }).getAttribute("href"))
      .toBe("/management-center/compensation");
  });

  it("keeps the management center destination for users with a management permission", () => {
    mockHasAny.mockReturnValue(true);
    renderDesktopShell();
    expect(screen.getByRole("link", { name: "nav.managementCenter" }).getAttribute("href"))
      .toBe("/management-center");
  });

  it("has no sidebar footer without onOpenSecretary", () => {
    const { container } = renderDesktopShell();
    expect(container.querySelector(".sidebar-footer")).toBeNull();
  });
});
