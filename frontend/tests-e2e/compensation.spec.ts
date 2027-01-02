/**
 * 報酬の画面: 一覧から詳細、設定の保存まで（作り物の返事で1本通す）。
 * 金額の計算そのものは backend の pytest で確かめている。
 */
import { expect, test, type Page, type Route } from "@playwright/test";
import { installAuthBypass } from "./utils/auth";
import { mockApi } from "./utils/api-mock";
import { commonMocks } from "./utils/common-mocks";

const row = {
  user_id: 5, name: "山田 太郎", role_name: "営業", amount: "1200", status: "unpaid",
  paid_at: null, paid_by_name: null, blocked_reasons: [],
};
const rule = { fixed: 0, basis: "gross", rate: "0" };
const settings = {
  saved: true, effective_from: "2027-01-01T00:00:00Z", include_tax_refund: true, history: [], suppliers: [],
  receives_tax_refund: true, is_owner: true,
  rates: {
    sales_acquired: rule, sales_current: rule, order: rule, purchase: rule, ship: rule, trouble: rule,
  },
};
const month = "2026-01";

/** 日本語・ログイン済み・作り物の返事にそろえる。保存で送った中身は saved に貯まる */
async function setup(page: Page, saved: unknown[] = []) {
  await page.context().addCookies([{ name: "locale", value: "ja", url: "http://localhost:5173" }]);
  await installAuthBypass(page);
  await mockApi(page, {
    ...commonMocks(),
    "GET /me/permissions": { permissions: ["compensation.manage"] },
    "GET /compensation/monthly": {
      month, month_closed: true, calculated_at: "2027-01-01T00:00:00Z",
      rows: [row], pending_orders: [], unassigned_orders: [],
    },
    "GET /compensation/monthly/5": {
      month, month_closed: true, calculated_at: "2027-01-01T00:00:00Z", row, pending_orders: [],
      lines: [{
        order_id: 1, order_number: "ORD-1", company_name: "アルファ商事", role: "ship", shipped_date: "2026-01-05",
        basis: "gross", basis_amount: "10000", rate: "0.10", fixed_amount: "200", amount: "1200", editable: false,
      }],
    },
    "GET /compensation/settings": settings,
    "POST /compensation/settings": async (route: Route) => {
      saved.push(route.request().postDataJSON());
      await route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify(settings) });
    },
  });
}

/** ページ全体が横にはみ出していないか */
const overflowX = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

test("表とカードの間が空き、理由の文がボタンに重ならず、横にはみ出さない", async ({ page }) => {
  await setup(page);
  // 支払い済みにできない理由が1件ある返事
  await page.route(/\/compensation\/monthly\/5(\?|$)/, (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        month, month_closed: false, calculated_at: "2027-01-01T00:00:00Z",
        row: { ...row, blocked_reasons: ["compensation_month_not_closed"] }, pending_orders: [], lines: [],
      }),
    }),
  );

  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 900 });

    await page.goto("/management-center/compensation?tab=settings");
    const lastRule = page.getByTestId("compensation-rule-trouble");
    await expect(lastRule).toBeVisible();
    // 6行の表（幅390ではカードの並び）の下端と、還付のカードの上端の間
    const gap = await lastRule.evaluate((el) => {
      const title = [...document.querySelectorAll("h1,h2,h3,h4")].find((h) => h.textContent === "消費税の還付");
      const card = title?.closest(".comp-section-card");
      const table = el.closest('[role="region"]'); // DataTable の一番外の囲み（表・カードの両方）
      if (!card || !table) throw new Error(`見つからない: card=${!!card} table=${!!table}`);
      return card.getBoundingClientRect().top - table.getBoundingClientRect().bottom;
    });
    expect.soft(gap, `表と還付カードの間（幅${width}）`).toBeGreaterThanOrEqual(16);
    expect.soft(await overflowX(page), `報酬設定の横はみ出し（幅${width}）`).toBeLessThanOrEqual(0);

    await page.goto(`/management-center/compensation/5?month=${month}`);
    const button = page.getByRole("button", { name: "支払い済みにする" });
    const reason = page.getByTestId("compensation-blocked");
    await expect(button).toBeVisible();
    await expect(reason).toBeVisible();
    const b = (await button.boundingBox())!;
    // 行頭の点は箱の外に描かれるので、点がある場合はその分も文の範囲に数える
    const r = await reason.evaluate((el) => {
      const rect = el.getBoundingClientRect();
      const item = el.querySelector("li");
      const marker = item && getComputedStyle(item).listStyleType !== "none" ? 20 : 0;
      const left = (item ?? el).getBoundingClientRect().left - marker;
      return { x: left, y: rect.top, width: rect.right - left, height: rect.height };
    });
    const overlaps = r.x < b.x + b.width && b.x < r.x + r.width && r.y < b.y + b.height && b.y < r.y + r.height;
    expect.soft(overlaps, `理由とボタンの重なり（幅${width}）`).toBe(false);
    expect.soft(r.y, `理由はボタンの下（幅${width}）`).toBeGreaterThanOrEqual(b.y + b.height);
    expect.soft(await overflowX(page), `詳細の横はみ出し（幅${width}）`).toBeLessThanOrEqual(0);
  }
});

test("古い道を開くと報酬の画面へ移る",async ({ page }) => {
  await setup(page);

  await page.goto("/commissions");
  await expect(page).toHaveURL(/\/management-center\/compensation$/);

  await page.goto("/commission-settings");
  await expect(page).toHaveURL(/\/management-center\/compensation\?tab=settings$/);
});

test("報酬の一覧から詳細を開き、設定を保存する", async ({ page }) => {
  const saved: unknown[] = [];
  await setup(page, saved);

  await page.goto(`/management-center/compensation?month=${month}`);
  await expect(page.getByText("2026年1月")).toBeVisible();
  await page.getByTestId("compensation-row-5").click();
  await expect(page).toHaveURL(/\/management-center\/compensation\/5\?month=2026-01/);
  await expect(page.getByText("ORD-1")).toBeVisible();

  await page.getByRole("button", { name: "戻る" }).click();
  await page.getByRole("tab", { name: "報酬設定" }).click();
  await page.getByRole("textbox", { name: "受注 インセンティブ（％）" }).fill("12.5");
  await page.getByRole("button", { name: "保存" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "OK" }).click();
  await expect.poll(() => saved.length).toBe(1);
  expect(saved[0]).toMatchObject({ include_tax_refund: true, rates: { order: { rate: "0.125" } } });
});
