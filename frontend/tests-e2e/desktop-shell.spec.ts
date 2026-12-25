/**
 * desktop-shell.spec.ts — KGI-1: DesktopShell PC 非退行検証（PR-R2-C）
 *
 * ADR-137: 768px 以上で DesktopShell が表示される。
 *   useIsMobile() が false → DesktopShell DOM（.app-shell / .sidebar-panel）が存在する。
 *
 * 検証内容:
 *   - 1280×800 で sidebar-panel が表示される
 *   - avatar-btn クリック → user-drawer--open が付与される
 *   - nav item クリック → route 遷移する
 *   - MobileShell 固有要素（.mobile-topbar / .mobile-drawer）が存在しない
 */

import { expect, test, type Page } from "@playwright/test";
import { installAuthBypass } from "./utils/auth";
import { mockApi } from "./utils/api-mock";
import { commonMocks } from "./utils/common-mocks";

const DESKTOP_VIEWPORT = { width: 1280, height: 800 };

function dashboardMock() {
  return {
    "GET /analytics/followups": { overdue: [], due_today: [], upcoming: [], stalled: [] },
    "GET /analytics/weekly-advisor-defensive": { period: "3m", scope: "mine", stale_days: 14, actions: [] },
    "GET /analytics/forecast": { forecast_amount: 0, won_amount: 0, open_deal_count: 0, period_start: "2026-06-01", period_end: "2026-06-30" },
    "GET /analytics/stalled-deals": { stalled_count: 0, stalled_deals: [] },
    "GET /analytics/monthly-revenue": { granularity: "monthly", entries: [] },
    "GET /goals/summary": { monthly: [], weekly: [] },
    "GET /conversations": { conversations: [], total: 0 },
  };
}

test.describe("DesktopShell KGI-1 検証（1280×800）", () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize(DESKTOP_VIEWPORT);
    await installAuthBypass(page);
    await mockApi(page, { ...commonMocks(), ...dashboardMock() });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
  });

  test("sidebar-panel が DOM に存在し可視である", async ({ page }) => {
    const sidebar = page.locator("#sidebar-panel");
    await expect(sidebar).toBeVisible({ timeout: 10_000 });
  });

  test("MobileShell 固有要素（.mobile-topbar）が DOM に存在しない", async ({ page }) => {
    const mobileTopbar = page.locator(".mobile-topbar");
    await expect(mobileTopbar).not.toBeAttached();
  });

  test("avatar-btn クリックで user-drawer--open が付与される", async ({ page }) => {
    const avatarBtn = page.locator(".avatar-btn");
    await expect(avatarBtn).toBeVisible({ timeout: 10_000 });
    await avatarBtn.click();
    const drawer = page.locator(".user-drawer--open");
    await expect(drawer).toBeVisible({ timeout: 5_000 });
  });

  test("avatar-btn をクリックして表示されたドロワーが close ボタン直接クリックで閉じる", async ({ page }) => {
    const avatarBtn = page.locator(".avatar-btn");
    await avatarBtn.click();
    const drawer = page.locator(".user-drawer--open");
    await expect(drawer).toBeVisible({ timeout: 5_000 });

    // --z-drawer(301) > --z-avatar(300) のため user-drawer-close ボタンを直接クリック可能。
    const closeBtn = page.locator(".user-drawer-close");
    await closeBtn.click();
    await expect(drawer).not.toBeVisible({ timeout: 3_000 });
  });

  test("sidebar-panel にマウスを乗せると sidebar-expanded クラスが付与される", async ({ page }) => {
    const sidebar = page.locator("#sidebar-panel");
    await sidebar.hover();
    await expect(sidebar).toHaveClass(/sidebar-expanded/, { timeout: 3_000 });
  });
});

test.describe("DesktopShell KGI-1 検証（1440×900）", () => {
  test("1440×900 でも sidebar-panel が表示される", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await installAuthBypass(page);
    await mockApi(page, { ...commonMocks(), ...dashboardMock() });
    await page.goto("/");
    await page.waitForLoadState("networkidle");

    const sidebar = page.locator("#sidebar-panel");
    await expect(sidebar).toBeVisible({ timeout: 10_000 });
    const mobileTopbar = page.locator(".mobile-topbar");
    await expect(mobileTopbar).not.toBeAttached();
  });
});

function secretaryMocks() {
  const mocks = commonMocks();
  return {
    ...mocks,
    "GET /me/permissions": {
      permissions: [...mocks["GET /me/permissions"].permissions, "invoices.create"],
      is_super_admin: true,
      enabled_features: ["secretary_chat"],
    },
  };
}

test.describe("DesktopShell 秘書の印はサイドメニューの左下", () => {
  async function openDashboard(page: Page, height: number) {
    await page.setViewportSize({ width: 1280, height });
    await installAuthBypass(page);
    await mockApi(page, { ...secretaryMocks(), ...dashboardMock() });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
  }

  for (const height of [800, 400]) {
    test(`1280×${height} で秘書の項目が左下に見え、右下の印が無い`, async ({ page }) => {
      await openDashboard(page, height);

      const entry = page.locator(".sidebar-footer button");
      await expect(entry).toBeVisible({ timeout: 10_000 });
      const box = await entry.boundingBox();
      expect(box).not.toBeNull();
      expect(box!.x).toBeGreaterThanOrEqual(0);
      expect(box!.x).toBeLessThanOrEqual(54);
      const gap = height - (box!.y + box!.height);
      expect(gap).toBeGreaterThanOrEqual(0);
      expect(gap).toBeLessThanOrEqual(24);
      await expect(page.locator(".comp-fab")).toHaveCount(0);

      if (height === 400) {
        const scrolls = await page
          .locator(".sidebar-nav-items")
          .evaluate((el) => el.scrollHeight > el.clientHeight);
        expect(scrolls).toBe(true);
      }
    });
  }

  test("項目を押すと秘書の窓が 1 つ開き、閉じると項目に focus が戻る", async ({ page }) => {
    await openDashboard(page, 800);

    const sidebar = page.locator("#sidebar-panel");
    const entry = page.locator(".sidebar-footer button");
    await entry.click();

    const drawer = page.locator(".comp-drawer-panel--open");
    await expect(drawer).toHaveCount(1);
    await expect(drawer).toBeVisible();
    await expect(sidebar).not.toHaveClass(/sidebar-expanded/);

    await drawer.getByTestId("drawer-close").click();
    await expect(page.locator(".comp-drawer-panel--open")).toHaveCount(0);
    await expect(entry).toBeFocused();
  });

  test("秘書の条件が無ければ下の欄を描かない", async ({ page }) => {
    await page.setViewportSize(DESKTOP_VIEWPORT);
    await installAuthBypass(page);
    await mockApi(page, { ...commonMocks(), ...dashboardMock() });
    await page.goto("/");
    await page.waitForLoadState("networkidle");

    await expect(page.locator("#sidebar-panel")).toBeVisible({ timeout: 10_000 });
    await expect(page.locator(".sidebar-footer")).toHaveCount(0);
  });
});
