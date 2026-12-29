import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api } from "../../lib/api";
import { useSuperAdmin } from "../../hooks/useSuperAdmin";
import i18n from "../../i18n";
import { queryClient } from "../../lib/query/apiQuery";
import SupplierExtractionRulesPage from "./SupplierExtractionRulesPage";

const auth = vi.hoisted(() => ({ user: { uid: "uid-A" } as { uid: string } | null }));
vi.mock("../../contexts/AuthContext", () => ({
  useAuth: () => ({ user: auth.user, loading: false }),
}));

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
afterEach(() => {
  cleanup();
  queryClient.clear();
});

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

// ---------------------------------------------------------------------------
// 選択欄の削除と一覧の取り直し（値はすべて架空）
// ---------------------------------------------------------------------------

const UPDATED = SUPPLIERS.map((s) => ({ ...s, has_extraction_rules: true }));
const RULE = { id: 5, category: "block_delimiter", pattern_type: "literal", pattern: "fx-rule", normalized_to: null, description: null, is_active: true };
const LINK = { id: 9, supplier_id: 2, knowledge_rule_id: 5, category: "block_delimiter", pattern: "fx-rule", normalized_to: null, description: null, is_active: true };

type Server = {
  overview: () => unknown;
  detail?: Record<string, unknown>;
  links?: unknown[];
  rules?: unknown[];
};

function mockServer({ overview, detail = {}, links = [], rules = [] }: Server) {
  vi.mocked(api.get).mockImplementation(async (path: string) => {
    if (path.endsWith("/extraction-overview")) return overview();
    if (path.endsWith("/extraction-rules")) return { supplier_id: 2, rule_usage: {}, ...detail };
    if (path.endsWith("/source-messages")) return { messages: [], total: 0 };
    if (path.endsWith("/knowledge-links")) return links;
    if (path.endsWith("?category=block_delimiter")) return rules;
    return [];
  });
}

const rowOf = async (name: string) => (await screen.findByText(name)).closest("tr") as HTMLElement;

async function openSupplierB() {
  render(<SupplierExtractionRulesPage embedded />);
  fireEvent.click(await rowOf("supplier-b"));
  await screen.findByText(text("formatBuilder"));
}

const goBack = () => fireEvent.click(screen.getByRole("button", { name: `← ${text("back")}` }));
const clickSave = () => fireEvent.click(screen.getByRole("button", { name: text("save") }));

async function expectRowBConfigured() {
  const row = await rowOf("supplier-b");
  await waitFor(() => expect(within(row).getByText(text("configured"))).toBeTruthy());
}

// 書き込みの後は一覧の API が設定済みを返すサーバー
function writableServer(extra: Omit<Server, "overview"> = {}) {
  const server = { written: false };
  mockServer({ overview: () => (server.written ? UPDATED : SUPPLIERS), ...extra });
  const write = () => {
    server.written = true;
  };
  return { write };
}

it("has no price/quantity order select (K1)", async () => {
  await openDetail({});
  expect(screen.queryByText("Price/Quantity Order")).toBeNull();
});

it("sends the registered order back unchanged when saved untouched (K2)", async () => {
  const order = JSON.stringify(["price", "@", "quantity"]);
  mockServer({ overview: () => SUPPLIERS, detail: { extraction_order_pattern: order } });
  vi.mocked(api.patch).mockResolvedValue({});
  await openSupplierB();
  clickSave();
  await waitFor(() => expect(api.patch).toHaveBeenCalled());
  expect(vi.mocked(api.patch).mock.calls[0][1]).toMatchObject({ extraction_order_pattern: order });
});

it("shows configured in the list after saving (K3)", async () => {
  const { write } = writableServer();
  vi.mocked(api.patch).mockImplementation(async () => {
    write();
    return {};
  });
  await openSupplierB();
  clickSave();
  await screen.findByText(text("saved"));
  goBack();
  await expectRowBConfigured();
});

it("refreshes the list after deleting a link (K4)", async () => {
  const { write } = writableServer({ links: [LINK] });
  vi.mocked(api.delete).mockImplementation(async () => {
    write();
    return {};
  });
  await openSupplierB();
  fireEvent.click(await screen.findByRole("button", { name: i18n.t("common.delete") }));
  await waitFor(() => expect(screen.queryByText("fx-rule")).toBeNull());
  goBack();
  await expectRowBConfigured();
});

it("refreshes the list after adding a link (K4)", async () => {
  const { write } = writableServer({ rules: [RULE] });
  vi.mocked(api.post).mockImplementation(async () => {
    write();
    return LINK;
  });
  await openSupplierB();
  const open = screen.getAllByRole("button", { name: `+ ${text("addRule")}` })[0] as HTMLButtonElement;
  await waitFor(() => expect(open.disabled).toBe(false));
  fireEvent.click(open);
  const select = screen.getByRole("option", { name: "fx-rule" }).closest("select") as HTMLSelectElement;
  fireEvent.change(select, { target: { value: "5" } });
  fireEvent.click(screen.getByRole("button", { name: text("addRule") }));
  await screen.findByRole("button", { name: i18n.t("common.delete") });
  goBack();
  await expectRowBConfigured();
});

it("refreshes the list after creating and linking a rule (K4)", async () => {
  const { write } = writableServer();
  vi.mocked(api.post).mockImplementation(async (path: string) => {
    if (path === "/super-admin/knowledge-rules") return RULE;
    write();
    return LINK;
  });
  await openSupplierB();
  fireEvent.click(screen.getAllByRole("button", { name: `+ ${text("createNewRule")}` })[0]);
  fireEvent.change(screen.getByLabelText(text("newRulePattern")), { target: { value: "fx-rule" } });
  fireEvent.click(screen.getByRole("button", { name: text("createNewRule") }));
  await screen.findByRole("button", { name: i18n.t("common.delete") });
  goBack();
  await expectRowBConfigured();
});

// 初回の一覧はすぐ返し、取り直しの返事は試験が返すまで止める
function heldRefetches() {
  const held: { resolve: (value: unknown) => void; reject: (error: Error) => void }[] = [];
  let calls = 0;
  mockServer({
    overview: () => {
      calls += 1;
      if (calls === 1) return SUPPLIERS;
      return new Promise((resolve, reject) => held.push({ resolve, reject }));
    },
  });
  vi.mocked(api.patch).mockResolvedValue({});
  return held;
}

const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));

it("keeps the newer list when an older refetch answers late (K5)", async () => {
  const held = heldRefetches();
  await openSupplierB();
  clickSave();
  await waitFor(() => expect(held.length).toBe(1));
  await screen.findByText(text("saved"));
  clickSave();
  await waitFor(() => expect(held.length).toBe(2));
  held[1].resolve(UPDATED);
  await settle();
  held[0].resolve(SUPPLIERS);
  await settle();
  goBack();
  const row = await rowOf("supplier-b");
  expect(within(row).getByText(text("configured"))).toBeTruthy();
});

it("keeps the list on screen while refetching (K6)", async () => {
  const held = heldRefetches();
  await openSupplierB();
  clickSave();
  await waitFor(() => expect(held.length).toBe(1));
  goBack();
  expect(screen.getByText("supplier-a")).toBeTruthy();
  expect(screen.getByText("supplier-b")).toBeTruthy();
});

it("shows the error and keeps the list when the refetch fails (K6)", async () => {
  const held = heldRefetches();
  await openSupplierB();
  clickSave();
  await waitFor(() => expect(held.length).toBe(1));
  held[0].reject(new Error("Fixture read failure"));
  await settle();
  goBack();
  // ui-allow: 失敗の文を確かめる試験の期待値で、画面の読み込み中の表示ではない (#4636)
  const errorText = i18n.t("common.errorLoading");
  expect(await screen.findByText(errorText)).toBeTruthy();
  expect(screen.getByText("supplier-b")).toBeTruthy();
});
