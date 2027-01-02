import { expect, test } from "@playwright/test";
import { installAuthBypass } from "./utils/auth";
import { mockApi } from "./utils/api-mock";
import { commonMocks } from "./utils/common-mocks";

const MASTER_ITEMS = [
  ["ステータス", "/management-center/status-master"],
  ["状態", "/management-center/conditions"],
  ["カテゴリ", "/management-center/product-categories"],
  ["単位", "/management-center/units"],
  ["備考", "/management-center/note-master"],
  ["翻訳の用語", "/management-center/translation-terms"],
] as const;

const MASTER_PERMISSIONS = [
  "staff.view",
  "suppliers.view",
  "conditions.view",
  "product_categories.view",
  "erp.view",
  "messaging.view",
];

async function openManagementCenter(page: import("@playwright/test").Page, permissions: readonly string[]) {
  await page.context().addCookies([{ name: "locale", value: "ja", url: "http://localhost:5173" }]);
  await installAuthBypass(page);
  await mockApi(page, {
    ...commonMocks(),
    "GET /me/permissions": { permissions },
    "GET /staff": [],
    "GET /roles": [],
  });
  await page.goto("/management-center/staff");
  await page.waitForLoadState("networkidle");
}

function group(page: import("@playwright/test").Page, title: string) {
  return page.locator(".comp-subnav__group").filter({
    has: page.locator(".comp-subnav__group-title", { hasText: title }),
  });
}

test.describe("管理センターのマスタ管理メニュー", () => {
  test("6項目をマスタ管理に分け、既存URLのまま表示する", async ({ page }) => {
    await openManagementCenter(page, MASTER_PERMISSIONS);

    const dataManagement = group(page, "データ管理");
    const masterManagement = group(page, "マスタ管理");
    await expect(dataManagement).toBeVisible();
    await expect(masterManagement).toBeVisible();

    for (const [label, href] of MASTER_ITEMS) {
      await expect(dataManagement.getByRole("link", { name: label })).toHaveCount(0);
      await expect(masterManagement.getByRole("link", { name: label })).toHaveAttribute("href", href);
    }

    await expect(masterManagement.getByRole("link", { name: /マスタ/ })).toHaveCount(0);
  });

  test("マスタ項目の表示権限が無い場合はマスタ管理を表示しない", async ({ page }) => {
    await openManagementCenter(page, ["staff.view", "erp.view"]);

    await expect(page.locator(".comp-subnav__group-title", { hasText: "マスタ管理" })).toHaveCount(0);
  });
});
