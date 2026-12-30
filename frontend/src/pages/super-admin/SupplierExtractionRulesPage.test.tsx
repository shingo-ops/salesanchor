import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api, ApiError } from "../../lib/api";
import { apiErrorReasonMessage } from "../../lib/apiErrorReason";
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

// ---------------------------------------------------------------------------
// 書き込みの失敗の知らせ（値はすべて架空）
// ---------------------------------------------------------------------------

const RULE_2 = { ...RULE, id: 6, pattern: "fx-rule-2" };
const RAW = /raw-server-text|Failed to fetch|aborted/;

const refusedError = (status: number) => new ApiError("raw-server-text", status, "raw-server-text");
const networkError = () => new TypeError("Failed to fetch");

const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;
const buttons = (name: string) => screen.getAllByRole("button", { name }) as HTMLButtonElement[];
const deleteName = () => i18n.t("common.delete");
const blockBox = () => screen.getByText(text("knowledgeBlockDelimiters")).parentElement as HTMLElement;
const leftText = () => i18n.t("supplierExtractionRules.writeError.left", { name: "supplier-b" });

function held() {
  let resolve!: (value?: unknown) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<unknown>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

// 付いているルールとルール一覧の返事を、呼ぶたびに決められるサーバー
function ruleServer({ links = () => [], rules = () => [] }: { links?: () => unknown[]; rules?: () => unknown[] }) {
  vi.mocked(api.get).mockImplementation(async (path: string) => {
    if (path.endsWith("/extraction-overview")) return SUPPLIERS;
    if (path.endsWith("/extraction-rules")) return { supplier_id: 2, rule_usage: {} };
    if (path.endsWith("/source-messages")) return { messages: [], total: 0 };
    if (path.endsWith("/knowledge-links")) return links();
    if (path.endsWith("?category=block_delimiter")) return rules();
    return [];
  });
}

// 1回目は first、2回目からは next
function changing(first: unknown[], next: () => unknown[]) {
  let calls = 0;
  return () => {
    calls += 1;
    return calls === 1 ? first : next();
  };
}

const readFailure = (): unknown[] => {
  throw networkError();
};

async function chooseRule(ruleId: number) {
  const open = () => buttons(`+ ${text("addRule")}`)[0];
  await waitFor(() => expect(open().disabled).toBe(false));
  fireEvent.click(open());
  const select = within(blockBox()).getByRole("combobox") as HTMLSelectElement;
  fireEvent.change(select, { target: { value: String(ruleId) } });
}

function typeNewRule() {
  fireEvent.click(buttons(`+ ${text("createNewRule")}`)[0]);
  fireEvent.change(screen.getByLabelText(text("newRulePattern")), { target: { value: "fx-rule" } });
  fireEvent.click(button(text("createNewRule")));
}

it.each([
  ["409", () => refusedError(409), "saveRefused"],
  ["500", () => refusedError(500), "saveUnconfirmed"],
  ["network", networkError, "saveUnconfirmed"],
  ["abort", () => new DOMException("aborted", "AbortError"), "saveUnconfirmed"],
])("shows what to do when saving fails and keeps the input: %s (E1)", async (_name, error, key) => {
  ruleServer({});
  vi.mocked(api.patch).mockRejectedValue(error());
  await openSupplierB();
  const notes = screen.getByLabelText(text("extractionInstruction")) as HTMLTextAreaElement;
  fireEvent.change(notes, { target: { value: "fx-note" } });
  clickSave();
  expect((await screen.findByRole("alert")).textContent).toBe(text(`writeError.${key}`));
  expect(notes.value).toBe("fx-note");
  expect(screen.queryByText(text("saved"))).toBeNull();
  expect(screen.queryByText(RAW)).toBeNull();
});

it("shows the reason message when the server gives a known reason (E1)", async () => {
  ruleServer({});
  vi.mocked(api.patch).mockRejectedValue(new ApiError("raw-server-text", 404, "not_found:supplier_master"));
  await openSupplierB();
  clickSave();
  const reason = apiErrorReasonMessage("not_found:supplier_master") as string;
  expect((await screen.findByRole("alert")).textContent).toBe(reason);
  expect(screen.queryByText(RAW)).toBeNull();
});

it("clears the message when saving again succeeds (E2)", async () => {
  ruleServer({});
  vi.mocked(api.patch).mockRejectedValueOnce(refusedError(500)).mockResolvedValue({});
  await openSupplierB();
  clickSave();
  await screen.findByRole("alert");
  clickSave();
  await screen.findByText(text("saved"));
  expect(screen.queryByRole("alert")).toBeNull();
});

it.each([
  ["reread ok", false, "addRefused"],
  ["reread fails", true, "addUnconfirmed"],
])("shows the add failure in its box and keeps linked rules: %s (E3)", async (_name, fails, key) => {
  ruleServer({
    links: changing([LINK], fails ? readFailure : () => [LINK]),
    rules: () => [RULE, RULE_2],
  });
  vi.mocked(api.post).mockRejectedValue(networkError());
  await openSupplierB();
  await chooseRule(RULE_2.id);
  fireEvent.click(button(text("addRule")));
  expect((await within(blockBox()).findByRole("alert")).textContent).toBe(text(`writeError.${key}`));
  expect(within(blockBox()).getByRole("button", { name: deleteName() })).toBeTruthy();
  expect(screen.queryByText(RAW)).toBeNull();
});

it.each([
  ["reread ok", false, "deleteRefused"],
  ["reread fails", true, "deleteUnconfirmed"],
])("shows the remove failure in its box and keeps linked rules: %s (E3)", async (_name, fails, key) => {
  ruleServer({ links: changing([LINK], fails ? readFailure : () => [LINK]) });
  vi.mocked(api.delete).mockRejectedValue(networkError());
  await openSupplierB();
  fireEvent.click(await screen.findByRole("button", { name: deleteName() }));
  expect((await within(blockBox()).findByRole("alert")).textContent).toBe(text(`writeError.${key}`));
  expect(within(blockBox()).getByText("fx-rule")).toBeTruthy();
  expect(screen.queryByText(RAW)).toBeNull();
});

it("shows no message when the add failed but the rule is linked (E4)", async () => {
  ruleServer({ links: changing([], () => [LINK]), rules: () => [RULE] });
  vi.mocked(api.post).mockRejectedValue(networkError());
  await openSupplierB();
  await chooseRule(RULE.id);
  fireEvent.click(button(text("addRule")));
  await screen.findByRole("button", { name: deleteName() });
  await settle();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("shows no message when the remove failed but the rule is gone (E4)", async () => {
  ruleServer({ links: changing([LINK], () => []) });
  vi.mocked(api.delete).mockRejectedValue(networkError());
  await openSupplierB();
  fireEvent.click(await screen.findByRole("button", { name: deleteName() }));
  await waitFor(() => expect(screen.queryByText("fx-rule")).toBeNull());
  await settle();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("selects the created rule when linking fails, and links it without creating again (E5)", async () => {
  ruleServer({});
  let linkCalls = 0;
  vi.mocked(api.post).mockImplementation(async (path: string) => {
    if (path === "/super-admin/knowledge-rules") return RULE;
    linkCalls += 1;
    if (linkCalls === 1) throw networkError();
    return LINK;
  });
  await openSupplierB();
  typeNewRule();
  expect((await within(blockBox()).findByRole("alert")).textContent).toBe(text("writeError.addRefused"));
  const select = within(blockBox()).getByRole("combobox") as HTMLSelectElement;
  expect(select.value).toBe(String(RULE.id));
  await waitFor(() => expect(button(text("addRule")).disabled).toBe(false));
  fireEvent.click(button(text("addRule")));
  await screen.findByRole("button", { name: deleteName() });
  const creates = vi.mocked(api.post).mock.calls.filter(([path]) => path === "/super-admin/knowledge-rules");
  expect(creates.length).toBe(1);
});

it("links the existing rule instead of creating the same one (E6)", async () => {
  ruleServer({ rules: () => [RULE] });
  vi.mocked(api.post).mockImplementation(async (path: string) => (path === "/super-admin/knowledge-rules" ? RULE : LINK));
  await openSupplierB();
  typeNewRule();
  await screen.findByRole("button", { name: deleteName() });
  const paths = vi.mocked(api.post).mock.calls.map(([path]) => path);
  expect(paths).toEqual(["/super-admin/suppliers/2/knowledge-links"]);
});

it.each([
  ["list", async () => {}],
  [
    "another supplier",
    async () => {
      fireEvent.click(await rowOf("supplier-a"));
      await screen.findByText(text("formatBuilder"));
    },
  ],
  [
    "same supplier reopened",
    async () => {
      fireEvent.click(await rowOf("supplier-b"));
      await screen.findByText(text("formatBuilder"));
    },
  ],
])("names the supplier at the top when saving fails after leaving: %s (E7)", async (_name, move) => {
  ruleServer({});
  const patch = held();
  vi.mocked(api.patch).mockReturnValue(patch.promise);
  await openSupplierB();
  clickSave();
  goBack();
  await move();
  await act(async () => patch.reject(refusedError(409)));
  const alerts = await screen.findAllByRole("alert");
  expect(alerts.map((a) => a.textContent)).toEqual([leftText()]);
});

it("disables the rule buttons while a rule is being written (E8)", async () => {
  ruleServer({ links: () => [LINK], rules: () => [RULE, RULE_2] });
  const first = held();
  const second = held();
  vi.mocked(api.delete)
    .mockReturnValueOnce(first.promise as Promise<void>)
    .mockReturnValue(second.promise as Promise<void>);
  await openSupplierB();
  await screen.findByRole("button", { name: deleteName() });
  await waitFor(() => expect(buttons(`+ ${text("addRule")}`)[0].disabled).toBe(false));

  fireEvent.click(button(deleteName()));
  expect(button(deleteName()).disabled).toBe(true);
  expect(buttons(`+ ${text("addRule")}`)[0].disabled).toBe(true);
  buttons(`+ ${text("createNewRule")}`).forEach((b) => expect(b.disabled).toBe(true));
  await act(async () => first.reject(refusedError(409)));
  await waitFor(() => expect(button(deleteName()).disabled).toBe(false));

  await chooseRule(RULE_2.id);
  fireEvent.click(button(`+ ${text("createNewRule")}`));
  fireEvent.change(screen.getByLabelText(text("newRulePattern")), { target: { value: "fx-new" } });
  fireEvent.click(button(deleteName()));
  expect(button(text("addRule")).disabled).toBe(true);
  expect(button(text("createNewRule")).disabled).toBe(true);
  buttons(i18n.t("common.cancel")).forEach((b) => expect(b.disabled).toBe(true));
  await act(async () => second.resolve());
});

// ---------------------------------------------------------------------------
// 読み込みの失敗の知らせ（値はすべて架空）
// ---------------------------------------------------------------------------

const MESSAGE = { id: "m-1", raw_text: "fx-message", created_at: "fx-date" };

type Reads = {
  detail?: () => unknown;
  messages?: () => unknown;
  links?: () => unknown;
  rules?: () => unknown;
};

// 仕入元を開いた時の4つの読み込みを、呼ぶたびに決められるサーバー（rules は block_delimiter の一覧）
function readServer({
  detail = () => ({ supplier_id: 2, rule_usage: {} }),
  messages = () => ({ messages: [], total: 0 }),
  links = () => [],
  rules = () => [],
}: Reads) {
  vi.mocked(api.get).mockImplementation(async (path: string) => {
    if (path.endsWith("/extraction-overview")) return SUPPLIERS;
    if (path.endsWith("/extraction-rules")) return detail();
    if (path.endsWith("/source-messages")) return messages();
    if (path.endsWith("/knowledge-links")) return links();
    if (path.endsWith("?category=block_delimiter")) return rules();
    return [];
  });
}

// 1回目の呼び出しは first、2回目からは next
function inTurn(first: () => unknown, next: () => unknown) {
  let calls = 0;
  return () => {
    calls += 1;
    return calls === 1 ? first() : next();
  };
}

const alertTexts = () => screen.queryAllByRole("alert").map((a) => a.textContent);
const sourceBox = () => document.querySelector(".supplier-rules-source") as HTMLElement;

it.each([
  ["500", () => refusedError(500)],
  ["network", networkError],
  ["abort", () => new DOMException("aborted", "AbortError")],
])("says the linked rules could not be loaded and locks the rule buttons: %s (L1)", async (_name, error) => {
  readServer({
    links: () => {
      throw error();
    },
    rules: () => [RULE],
  });
  await openSupplierB();
  await settle();
  expect(alertTexts()).toEqual([text("loadError.links"), text("loadError.links")]);
  expect(screen.queryByText(text("noRulesLinked"))).toBeNull();
  buttons(`+ ${text("addRule")}`).forEach((b) => expect(b.disabled).toBe(true));
  buttons(`+ ${text("createNewRule")}`).forEach((b) => expect(b.disabled).toBe(true));
  expect(screen.queryByText(RAW)).toBeNull();
});

it("says only in that box that the rule list could not be loaded, and clears it after creating (L2)", async () => {
  readServer({ links: () => [LINK], rules: inTurn(readFailure, () => []) });
  vi.mocked(api.post).mockImplementation(async (path: string) =>
    path === "/super-admin/knowledge-rules"
      ? { ...RULE_2, pattern: "fx-new" }
      : { ...LINK, id: 10, knowledge_rule_id: RULE_2.id, pattern: "fx-new" },
  );
  await openSupplierB();
  await settle();
  expect(alertTexts()).toEqual([text("loadError.rules")]);
  expect(within(blockBox()).getByRole("alert")).toBeTruthy();
  expect(within(blockBox()).getByText("fx-rule")).toBeTruthy();
  fireEvent.click(buttons(`+ ${text("createNewRule")}`)[0]);
  fireEvent.change(screen.getByLabelText(text("newRulePattern")), { target: { value: "fx-new" } });
  fireEvent.click(button(text("createNewRule")));
  await within(blockBox()).findByText("fx-new");
  expect(screen.queryByRole("alert")).toBeNull();
});

it("says the source messages could not be loaded (L3)", async () => {
  readServer({
    messages: () => {
      throw networkError();
    },
  });
  await openSupplierB();
  await settle();
  expect(alertTexts()).toEqual([text("loadError.messages")]);
  expect(screen.queryByText(text("noMessages"))).toBeNull();
});

it("shows loading, not empty, while linked rules and messages are being read (L4)", async () => {
  const links = held();
  const messages = held();
  readServer({ links: () => links.promise, messages: () => messages.promise });
  await openSupplierB();
  await settle();
  expect(screen.queryByText(text("noRulesLinked"))).toBeNull();
  expect(screen.queryByText(text("noMessages"))).toBeNull();
  expect(within(blockBox()).getByRole("status")).toBeTruthy();
  expect(within(sourceBox()).getByRole("status")).toBeTruthy();
  await act(async () => {
    links.resolve([LINK]);
    messages.resolve({ messages: [MESSAGE], total: 1 });
  });
  expect(within(blockBox()).getByText("fx-rule")).toBeTruthy();
  expect(screen.getByText("fx-message")).toBeTruthy();
  expect(screen.queryByRole("status")).toBeNull();
});

it("keeps the empty texts when everything was read and there is nothing (L5)", async () => {
  readServer({});
  await openSupplierB();
  await settle();
  expect(screen.getAllByText(text("noRulesLinked")).length).toBe(2);
  expect(screen.getByText(text("noMessages"))).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

it.each([
  ["success", false],
  ["failure", true],
])("ignores late answers of the supplier opened before: %s (L6)", async (_name, fails) => {
  const late = { detail: held(), messages: held(), links: held(), rules: held() };
  readServer({
    detail: inTurn(
      () => late.detail.promise,
      () => ({ supplier_id: 2, rule_usage: {}, extraction_notes: "fx-b-note" }),
    ),
    messages: inTurn(
      () => late.messages.promise,
      () => ({ messages: [{ ...MESSAGE, raw_text: "fx-b-message" }], total: 1 }),
    ),
    links: inTurn(() => late.links.promise, () => [{ ...LINK, pattern: "fx-b-linked" }]),
    rules: inTurn(() => late.rules.promise, () => [{ ...RULE_2, pattern: "fx-b-option" }]),
  });
  render(<SupplierExtractionRulesPage embedded />);
  fireEvent.click(await rowOf("supplier-a"));
  goBack();
  fireEvent.click(await rowOf("supplier-b"));
  await screen.findByText("fx-b-message");
  await settle();

  await act(async () => {
    if (fails) {
      Object.values(late).forEach((read) => read.reject(networkError()));
      return;
    }
    late.detail.resolve({ supplier_id: 1, rule_usage: {}, extraction_notes: "fx-a-note" });
    late.messages.resolve({ messages: [{ ...MESSAGE, raw_text: "fx-a-message" }], total: 1 });
    late.links.resolve([{ ...LINK, pattern: "fx-a-linked" }]);
    late.rules.resolve([{ ...RULE_2, pattern: "fx-a-option" }]);
  });
  await settle();

  const notes = screen.getByLabelText(text("extractionInstruction")) as HTMLTextAreaElement;
  expect(notes.value).toBe("fx-b-note");
  // 設定の本体の失敗の段落は見出しの直後に出る。無ければ本体の枠が続く
  expect(document.querySelector(".supplier-rules-header")?.nextElementSibling?.className).toBe("supplier-rules-split");
  expect(screen.getByText("fx-b-message")).toBeTruthy();
  expect(within(blockBox()).getByText("fx-b-linked")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
  fireEvent.click(buttons(`+ ${text("addRule")}`)[0]);
  expect(within(blockBox()).getByRole("option", { name: "fx-b-option" })).toBeTruthy();
  expect(screen.queryByRole("option", { name: "fx-a-option" })).toBeNull();
});

it("reads again and drops the message when the supplier is reopened (L7)", async () => {
  readServer({
    links: inTurn(readFailure, () => [LINK]),
    messages: inTurn(readFailure, () => ({ messages: [MESSAGE], total: 1 })),
  });
  await openSupplierB();
  await settle();
  expect(alertTexts()).toContain(text("loadError.links"));
  expect(alertTexts()).toContain(text("loadError.messages"));
  goBack();
  fireEvent.click(await rowOf("supplier-b"));
  await screen.findByText("fx-message");
  await within(blockBox()).findByText("fx-rule");
  expect(screen.queryByRole("alert")).toBeNull();
});

// ---------------------------------------------------------------------------
// フォーマット設定の選択欄（値はすべて架空）
// ---------------------------------------------------------------------------

// 並びの中の「数量」という文字そのもの
const quantityChars = () => i18n.t("supplierExtractionRules.token.quantity", { lng: "ja" });
const storedOrder = () => ["price", "/", "fx-1", "unit", quantityChars(), "quantity", "fx-1"];
const literal = (value: string) => i18n.t("supplierExtractionRules.token.literal", { text: value });

// フォーマットの選択欄（price の選択肢を持つ select）を上から順に集める
const formatSelects = () =>
  (screen.queryAllByRole("combobox") as HTMLSelectElement[]).filter((select) =>
    [...select.options].some((option) => option.value === "price"),
  );
const shownTexts = () => formatSelects().map((select) => select.selectedOptions[0]?.textContent);

async function openWithOrder(tokens: string[]) {
  mockServer({ overview: () => SUPPLIERS, detail: { extraction_order_pattern: JSON.stringify(tokens) } });
  vi.mocked(api.patch).mockResolvedValue({});
  await openSupplierB();
  await waitFor(() => expect(formatSelects().length).toBe(tokens.length));
}

async function savedOrder() {
  clickSave();
  await waitFor(() => expect(api.patch).toHaveBeenCalled());
  return (vi.mocked(api.patch).mock.calls[0][1] as { extraction_order_pattern: string }).extraction_order_pattern;
}

it.each(["en", "ja"])("shows the stored characters as they are: %s (D1)", async (language) => {
  await i18n.changeLanguage(language);
  await openWithOrder(storedOrder());
  const shown = shownTexts();
  expect(shown).toEqual([
    text("token.price"),
    literal("/"),
    literal("fx-1"),
    text("token.unit"),
    literal(quantityChars()),
    text("token.quantity"),
    literal("fx-1"),
  ]);
  expect(shown[4]).not.toBe(shown[5]);
  formatSelects().forEach((select) => expect(select.options.length).toBe(16));
});

it("adds no option when the order uses only the listed ones (D2)", async () => {
  await openWithOrder(["price", "@", "quantity"]);
  formatSelects().forEach((select) => expect(select.options.length).toBe(13));
});

it("sends the stored characters back unchanged when saved untouched (D3)", async () => {
  await openWithOrder(storedOrder());
  expect(await savedOrder()).toBe(JSON.stringify(storedOrder()));
});

it("lets the stored character be chosen again after choosing another (D4)", async () => {
  await openWithOrder(storedOrder());
  fireEvent.change(formatSelects()[1], { target: { value: "unit" } });
  expect(shownTexts()[1]).toBe(text("token.unit"));
  fireEvent.change(formatSelects()[1], { target: { value: "/" } });
  expect(await savedOrder()).toBe(JSON.stringify(storedOrder()));
});

it("drops the characters of the supplier opened before (D5)", async () => {
  const detail = { extraction_order_pattern: JSON.stringify(["price", "fx-a"]) };
  mockServer({ overview: () => SUPPLIERS, detail });
  render(<SupplierExtractionRulesPage embedded />);
  fireEvent.click(await rowOf("supplier-a"));
  await waitFor(() => expect(shownTexts()).toEqual([text("token.price"), literal("fx-a")]));
  goBack();
  detail.extraction_order_pattern = JSON.stringify(["price", "fx-b"]);
  fireEvent.click(await rowOf("supplier-b"));
  await waitFor(() => expect(shownTexts()).toEqual([text("token.price"), literal("fx-b")]));
  formatSelects().forEach((select) => {
    const values = [...select.options].map((option) => option.value);
    expect(values).toContain("fx-b");
    expect(values).not.toContain("fx-a");
  });
});
