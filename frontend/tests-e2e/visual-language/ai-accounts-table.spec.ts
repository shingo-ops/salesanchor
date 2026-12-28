/**
 * visual-language/ai-accounts-table.spec.ts
 * — 「AI アカウント」の使い所の表の余白と寄せ（受入条件 T3・T4・T5）
 *
 * design: docs/handoff/ai-tenant-choice/design.md「追補（2026-12-28）」。
 * 768px・1280px では見出しとセルの左右の余白が 16px・「変更」の列が右寄せ、390px ではカード表示で横にはみ出さない。
 * 値は計算後の値（getComputedStyle）で読む。
 */
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import { installAuthBypass } from "../utils/auth";
import { mockApi } from "../utils/api-mock";
import { commonMocks } from "../utils/common-mocks";

const CELL_PX = "16px";
const MOBILE_PROJECT = "vl-mobile-390";

const choice = (provider: string, model: string) => ({ provider, model, reason: null });
const use = (use_key: string, provider: string, model: string | null, changeable: boolean) => ({
  use_key,
  provider,
  model,
  uses_default: false,
  account: "shared",
  changeable,
  choices: changeable && model ? [choice(provider, model)] : [],
});

const KEY_STATUS = { source: "shared", hint: null, verified_at: null, updated_at: null };
const PAGE_ANSWER = {
  translation: { provider: "gemini", model: "gemini-3.5-flash-lite" },
  gemini: KEY_STATUS,
  openai: { ...KEY_STATUS, source: "none" },
  can_manage: true,
  chatgpt: null,
  uses: [
    use("translation", "gemini", "gemini-3.5-flash-lite", true),
    use("secretary", "codex", "gpt-5.6-terra", true),
    use("secretary_voice", "google", null, false),
  ],
};

async function openAiAccounts(page: Page): Promise<void> {
  await installAuthBypass(page);
  await mockApi(page, { ...commonMocks(), "GET /integrations/ai": PAGE_ANSWER });
  await page.goto("/management-center/integrations/ai");
  await expect(page.getByRole("button", { name: "変更" }).first()).toBeVisible({ timeout: 20_000 });
}

test.describe("ai-accounts-table", () => {
  test("T3: 見出しとセルの左右の余白が 16px、「変更」の列は右寄せ", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name === MOBILE_PROJECT, "390 はカード表示（T4）");
    await openAiAccounts(page);

    const table = page.locator("table.comp-table__table");
    await expect(table.locator("tbody tr")).toHaveCount(3);
    const cells = await table.locator("th, td").evaluateAll((nodes) =>
      nodes.map((node) => {
        const style = getComputedStyle(node);
        return { left: style.paddingLeft, right: style.paddingRight };
      }),
    );
    // 見出し4つと、4列 × 3行
    expect(cells).toHaveLength(16);
    for (const cell of cells) expect(cell).toEqual({ left: CELL_PX, right: CELL_PX });

    const lastAligns = await table
      .locator("tr > :last-child")
      .evaluateAll((nodes) => nodes.map((node) => getComputedStyle(node).textAlign));
    expect(lastAligns).toEqual(["right", "right", "right", "right"]);
  });

  test("T4: 390px ではカード表示になり、横にはみ出さない", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== MOBILE_PROJECT, "390 のみ");
    await openAiAccounts(page);

    await expect(page.locator(".comp-table__card")).toHaveCount(3);
    await expect(page.locator("table.comp-table__table")).toHaveCount(0);
    const { scrollWidth, innerWidth } = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    expect(scrollWidth).toBeLessThanOrEqual(innerWidth);
  });

  test("T5: .card の中でも DataTable の表は左右 16px、普通の表は左右 0px", async ({ page }) => {
    await openAiAccounts(page);

    const padding = await page.evaluate(() => {
      const read = (tableClass: string, thClass: string, tdClass: string) => {
        const card = document.createElement("div");
        card.className = "card";
        card.innerHTML =
          `<table class="${tableClass}"><thead><tr><th class="${thClass}">h</th></tr></thead>` +
          `<tbody><tr><td class="${tdClass}">d</td></tr></tbody></table>`;
        document.body.appendChild(card);
        const values = Array.from(card.querySelectorAll("th, td")).map((node) => {
          const style = getComputedStyle(node);
          return [style.paddingLeft, style.paddingRight];
        });
        card.remove();
        return values;
      };
      return {
        mold: read("comp-table__table", "comp-table__th", "comp-table__td"),
        plain: read("", "", ""),
      };
    });
    expect(padding.mold).toEqual([
      [CELL_PX, CELL_PX],
      [CELL_PX, CELL_PX],
    ]);
    expect(padding.plain).toEqual([
      ["0px", "0px"],
      ["0px", "0px"],
    ]);
  });
});
