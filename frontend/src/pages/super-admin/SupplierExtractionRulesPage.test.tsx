import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api } from "../../lib/api";
import { useSuperAdmin } from "../../hooks/useSuperAdmin";
import i18n from "../../i18n";
import SupplierExtractionRulesPage from "./SupplierExtractionRulesPage";

vi.mock("../../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../../lib/api")>("../../lib/api");
  return { ...actual, api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() } };
});
vi.mock("../../hooks/useSuperAdmin", () => ({ useSuperAdmin: vi.fn() }));

const SUPPLIERS = [
  { supplier_id: 1, name: "supplier-a", has_extraction_rules: true, total_items: 0, unit_ng_count: 0 },
  { supplier_id: 2, name: "supplier-b", has_extraction_rules: false, total_items: 0, unit_ng_count: 0 },
];

const text = (key: string) => i18n.t(`supplierExtractionRules.${key}`);

function mockApi(ruleUsage: Record<string, string>) {
  vi.mocked(api.get).mockImplementation(async (path: string) => {
    if (path.endsWith("/extraction-overview")) return SUPPLIERS;
    if (path.endsWith("/extraction-rules")) return { supplier_id: 1, rule_usage: ruleUsage };
    if (path.endsWith("/source-messages")) return { messages: [], total: 0 };
    return [];
  });
}

async function openDetail(ruleUsage: Record<string, string>) {
  mockApi(ruleUsage);
  render(<SupplierExtractionRulesPage embedded />);
  fireEvent.click((await screen.findByText("supplier-a")).closest("tr") as HTMLElement);
  await screen.findByText(text("formatBuilder"));
}

beforeEach(async () => {
  vi.resetAllMocks();
  await i18n.changeLanguage("en");
  vi.mocked(useSuperAdmin).mockReturnValue({ loading: false, isSuperAdmin: true });
});
afterEach(() => cleanup());

it("shows the explanation for each of the three usages", async () => {
  await openDetail({
    extraction_layout_rules: "prompt",
    extraction_order_pattern: "check",
    extraction_notes: "unused",
  });
  expect(screen.getByText(`${text("usage.prompt")} ${text("layoutRulesHelper")}`)).toBeTruthy();
  expect(screen.getByText(text("usage.check"))).toBeTruthy();
  expect(screen.getByText(text("usage.unused"))).toBeTruthy();
});

it.each(["prompt", "unused"])("chooses the explanation of the same field from the API value (%s)", async (usage) => {
  await openDetail({ extraction_layout_rules: usage });
  expect(screen.getByText(`${text(`usage.${usage}`)} ${text("layoutRulesHelper")}`)).toBeTruthy();
});

it("shows configured / not set from has_extraction_rules in the list", async () => {
  mockApi({});
  render(<SupplierExtractionRulesPage embedded />);
  const rowA = (await screen.findByText("supplier-a")).closest("tr") as HTMLElement;
  const rowB = screen.getByText("supplier-b").closest("tr") as HTMLElement;
  expect(within(rowA).getByText(text("configured"))).toBeTruthy();
  expect(within(rowB).getByText(text("notConfigured"))).toBeTruthy();
});
