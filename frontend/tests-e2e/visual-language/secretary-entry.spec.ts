/**
 * secretary-entry.spec.ts — 秘書の印の置き場（PC はサイドメニューの左下、スマホは右下）。
 * 設計: docs/handoff/secretary-sidebar-entry/design.md、card.md §7。
 * 幅は project のもの（390 / 768 / 1280）を使う。768 以上が DesktopShell、767 以下が MobileShell。
 */
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import { installAuthBypass } from "../utils/auth";
import { mockApi } from "../utils/api-mock";
import type { MockMap } from "../utils/api-mock";
import { commonMocks } from "../utils/common-mocks";

function dashboardMock(): MockMap {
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

/** 秘書を出す条件（会社の設定・super admin・権限）を足した模擬 */
function secretaryMocks(extraPermissions: string[] = []): MockMap {
  const mocks = commonMocks();
  const { permissions } = mocks["GET /me/permissions"] as { permissions: string[] };
  return {
    ...mocks,
    "GET /me/permissions": {
      permissions: [...permissions, ...extraPermissions, "invoices.create"],
      is_super_admin: true,
      enabled_features: ["secretary_chat"],
    },
  };
}

async function openDashboard(page: Page, mocks: MockMap) {
  await installAuthBypass(page);
  await mockApi(page, { ...mocks, ...dashboardMock() });
  await page.goto("/");
  await page.waitForLoadState("networkidle");
}

const isMobileWidth = (page: Page) => page.viewportSize()!.width <= 767;

test.describe("秘書の印: PC はサイドメニューの左下", () => {
  test.beforeEach(({ page }) => {
    test.skip(isMobileWidth(page), "PC の幅（768px 以上）のみ");
  });

  for (const height of [800, 400]) {
    test(`高さ ${height} で秘書の項目が左下に見え、右下の印が無い`, async ({ page }) => {
      await page.setViewportSize({ width: page.viewportSize()!.width, height });
      await openDashboard(page, secretaryMocks());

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
    await openDashboard(page, secretaryMocks());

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
    await openDashboard(page, commonMocks());

    await expect(page.locator("#sidebar-panel")).toBeVisible({ timeout: 10_000 });
    await expect(page.locator(".sidebar-footer")).toHaveCount(0);
  });
});

test.describe("秘書の印: スマホは右下のまま", () => {
  test.beforeEach(({ page }) => {
    test.skip(!isMobileWidth(page), "スマホの幅（767px 以下）のみ");
  });

  test("右下の印が 1 個で下の欄は無く、押すと秘書の窓が開く", async ({ page }) => {
    await openDashboard(page, secretaryMocks(["orders.view"]));

    const fab = page.locator(".comp-fab");
    await expect(fab).toHaveCount(1);
    await expect(page.locator(".sidebar-footer")).toHaveCount(0);

    await fab.click();
    await expect(page.locator(".comp-drawer-panel--open")).toBeVisible();
  });
});
