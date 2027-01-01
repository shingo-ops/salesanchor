import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../lib/api";
import i18n from "../../i18n";
import en from "../../locales/en.json";
import ja from "../../locales/ja.json";
import KnowledgeAliasesTab from "./KnowledgeAliasesTab";

vi.mock("../../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() } }));

const get = vi.mocked(api.get);
const post = vi.mocked(api.post);
const patch = vi.mocked(api.patch);

const CATEGORIES = [
  ["normalize", true],
  ["split", true],
  ["alias_normalize", true],
  ["exclude", false],
  ["message_exclude", false],
  ["message_exclude_no_digit", false],
  ["followup_plural_word", false],
  ["block_delimiter", false],
  ["status_keyword", true],
].map(([value, required]) => ({
  value: value as string,
  normalized_to_required: required as boolean,
  used_in_analysis: ["message_exclude", "message_exclude_no_digit", "followup_plural_word", "block_delimiter"].includes(value as string),
}));
const USED = CATEGORIES.filter((c) => c.used_in_analysis).map((c) => c.value);

const rule = (id: number, extra: object = {}) => ({
  id, category: "message_exclude", pattern_type: "substring", pattern: `fake pattern ${id}`,
  normalized_to: null, priority: 100, language: "ja", is_active: true, created_at: "", ...extra,
});

const onNavigate = vi.fn();

type Reply = () => Promise<unknown>;
const ok = (value: unknown): Reply => () => Promise.resolve(value);
const fail: Reply = () => Promise.reject(new Error("server text"));
let replies: { rules: Reply; categories: Reply };

beforeEach(async () => {
  vi.resetAllMocks();
  await i18n.changeLanguage("en");
  replies = { rules: ok([rule(11)]), categories: ok(CATEGORIES) };
  get.mockImplementation((url: string) => {
    if (url === "/super-admin/knowledge/categories") return replies.categories() as never;
    if (url.startsWith("/super-admin/knowledge?per_page=500")) return replies.rules() as never;
    return Promise.resolve([]) as never;
  });
  post.mockResolvedValue({} as never);
  patch.mockResolvedValue({} as never);
});
afterEach(() => cleanup());

const noData = () => screen.queryAllByText(i18n.t("common.noData"));

async function openRule(testId = "rules-new") {
  fireEvent.click(await screen.findByTestId(testId));
  return screen.getByRole("dialog");
}
const selects = (dialog: HTMLElement) => dialog.querySelectorAll("select");
const textInputs = (dialog: HTMLElement) => dialog.querySelectorAll<HTMLInputElement>("input");

it("(K6) has a name for every category in ja and en", () => {
  for (const locale of [ja, en]) {
    const names: Record<string, string> = locale.superAdmin.knowledge.categories;
    expect(CATEGORIES.filter((c) => !names[c.value])).toEqual([]);
  }
});

it("(K6) offers the categories received from the server", async () => {
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  await screen.findByTestId("rule-row-11");
  const dialog = await openRule();
  expect([...selects(dialog)[0].options].map((o) => o.value)).toEqual(["", ...USED]);
});

describe.each([
  ["rules", "rule-row-11"],
] as const)("(K7) %s load states", (group, rowId) => {
  const errorText = () => i18n.t(`superAdmin.knowledge.loadError.${group}`);

  it("(K7) shows only the failure, then clears it on the next success", async () => {
    replies[group] = fail;
    render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
    expect(await screen.findByText(errorText())).toBeTruthy();
    expect(screen.queryByText("server text")).toBeNull();
    expect(noData()).toHaveLength(0);
    replies[group] = ok([rule(11)]);
    fireEvent.click(screen.getByTestId(`${group}-search-btn`));
    expect(await screen.findByTestId(rowId)).toBeTruthy();
    expect(screen.queryByText(errorText())).toBeNull();
  });

  it("(K7) drops the previous rows when a reload fails", async () => {
    render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
    await screen.findByTestId(rowId);
    replies[group] = fail;
    fireEvent.click(screen.getByTestId(`${group}-search-btn`));
    expect(await screen.findByText(errorText())).toBeTruthy();
    expect(screen.queryByTestId(rowId)).toBeNull();
    expect(noData()).toHaveLength(0);
  });

  it("(K7) shows loading, not no-data, while reading", async () => {
    replies[group] = () => new Promise(() => {});
    render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
    await act(async () => {});
    // 画面の言語は en（beforeEach）。LoadingBlock の読み上げ名を JSON の値で確かめる。
    expect(screen.getByRole("status", { name: en.common.loading })).toBeTruthy();
    expect(noData()).toHaveLength(0);
  });
});

it("(K8) sends null for an empty value of a category that does not need it", async () => {
  replies.rules = ok([rule(11, { normalized_to: null })]);
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  const dialog = await openRule("rule-edit-11");
  expect(textInputs(dialog)[1].required).toBe(false);
  expect(textInputs(dialog)[1].value).toBe("");
  fireEvent.change(textInputs(dialog)[1], { target: { value: "   " } });
  fireEvent.click(screen.getByTestId("rule-save"));
  await waitFor(() => expect(patch).toHaveBeenCalledTimes(1));
  expect(patch.mock.calls[0][1]).toMatchObject({ category: "message_exclude", normalized_to: null });
});

it("(K8) switches required with the category", async () => {
  replies.rules = ok([rule(11, { category: "normalize" })]);
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  const dialog = await openRule("rule-edit-11");
  expect(textInputs(dialog)[1].required).toBe(true);
  fireEvent.change(textInputs(dialog)[0], { target: { value: "fake" } });
  fireEvent.click(screen.getByTestId("rule-save"));
  expect(patch).not.toHaveBeenCalled();
  fireEvent.change(selects(dialog)[0], { target: { value: "followup_plural_word" } });
  expect(textInputs(dialog)[1].required).toBe(false);
  fireEvent.change(selects(dialog)[0], { target: { value: "normalize" } });
  expect(textInputs(dialog)[1].required).toBe(true);
});

it("(K8) keeps a stored category that is not in the list", async () => {
  replies.rules = ok([rule(11, { category: "fake_category" })]);
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  const dialog = await openRule("rule-edit-11");
  expect((selects(dialog)[0] as HTMLSelectElement).value).toBe("fake_category");
  expect(textInputs(dialog)[1].required).toBe(false);
});

it("(K8) shows a save failure in one place only, and clears it on close", async () => {
  post.mockRejectedValue(new Error("fake save failure"));
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  await screen.findByTestId("rule-row-11");
  const dialog = await openRule();
  fireEvent.change(selects(dialog)[0], { target: { value: "followup_plural_word" } });
  fireEvent.change(textInputs(dialog)[0], { target: { value: "fake" } });
  await act(async () => { fireEvent.click(screen.getByTestId("rule-save")); });
  expect(screen.getAllByText("fake save failure")).toHaveLength(1);
  expect(within(dialog).getByText("fake save failure")).toBeTruthy();
  fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("common.cancel") }));
  expect(screen.queryByText("fake save failure")).toBeNull();
});

it("(K8) shows the category load failure in the form", async () => {
  replies.categories = fail;
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  await screen.findByTestId("rule-row-11");
  const dialog = await openRule();
  expect(within(dialog).getByText(i18n.t("superAdmin.knowledge.loadError.categories"))).toBeTruthy();
  expect(textInputs(dialog)[1].required).toBe(false);
});

it("(K9) shows active or inactive for each rule", async () => {
  replies.rules = ok([rule(11), rule(12, { is_active: false })]);
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  const active = await screen.findByTestId("rule-row-11");
  expect(within(active).getByText(i18n.t("common.active"))).toBeTruthy();
  expect(within(screen.getByTestId("rule-row-12")).getByText(i18n.t("common.inactive"))).toBeTruthy();
  expect(within(active).getByText("—")).toBeTruthy();
});

it("shows where to register instead of the supplier alias list", async () => {
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  await screen.findByTestId("rule-row-11");
  expect(screen.getByText(i18n.t("superAdmin.knowledge.whereToRegister.title"))).toBeTruthy();
  expect(document.querySelector('[data-testid^="alias-row-"]')).toBeNull();
  expect(screen.queryByTestId("aliases-new")).toBeNull();
});

it("moves to the two places to register", async () => {
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  await screen.findByTestId("rule-row-11");
  fireEvent.click(screen.getByTestId("open-extraction-rules"));
  fireEvent.click(screen.getByTestId("open-product-master"));
  expect(onNavigate.mock.calls).toEqual([["extraction-rules"], ["product-master"]]);
});

it("does not read the removed supplier alias endpoints", async () => {
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  await screen.findByTestId("rule-row-11");
  const urls = get.mock.calls.map(([url]) => url);
  expect(urls.filter((url) => url.startsWith("/super-admin/aliases") || url.startsWith("/super-admin/product-options"))).toEqual([]);
});

const unusedText = () => i18n.t("supplierExtractionRules.usage.unused");

it("(F4) starts a new rule with no category and does not send it", async () => {
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  await screen.findByTestId("rule-row-11");
  const dialog = await openRule();
  const category = selects(dialog)[0] as HTMLSelectElement;
  expect(category.value).toBe("");
  expect(category.options[0].disabled).toBe(true);
  expect(category.options[0].textContent).toBe(i18n.t("common.pleaseSelect"));
  expect([...category.options].slice(1).map((o) => o.value)).toEqual(USED);
  fireEvent.change(textInputs(dialog)[0], { target: { value: "fake" } });
  fireEvent.click(screen.getByTestId("rule-save"));
  expect(post).not.toHaveBeenCalled();
  fireEvent.change(category, { target: { value: "message_exclude" } });
  fireEvent.click(screen.getByTestId("rule-save"));
  await waitFor(() => expect(post).toHaveBeenCalledTimes(1));
  expect(post.mock.calls[0][1]).toMatchObject({ category: "message_exclude", pattern: "fake" });
});

it("(F5) keeps an unused category of a stored rule and says it is not used", async () => {
  replies.rules = ok([rule(11, { category: "normalize", normalized_to: "fake to" }), rule(12), rule(13, { category: "fake_category" })]);
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  const unused = await screen.findByTestId("rule-row-11");
  expect((await within(unused).findByText(unusedText())).tagName).toBe("SMALL");
  expect(within(screen.getByTestId("rule-row-12")).queryByText(unusedText())).toBeNull();
  expect(within(screen.getByTestId("rule-row-13")).queryByText(unusedText())).toBeNull();
  const dialog = await openRule("rule-edit-11");
  const category = selects(dialog)[0] as HTMLSelectElement;
  expect(category.value).toBe("normalize");
  expect([...category.options].map((o) => o.value)).toEqual([...USED, "normalize"]);
  expect(within(dialog).getByText(unusedText())).toBeTruthy();
  // 別の種類に変えても、編集を始めた時の種類は選べるまま。
  fireEvent.change(category, { target: { value: "message_exclude" } });
  expect(within(dialog).queryByText(unusedText())).toBeNull();
  expect([...category.options].map((o) => o.value)).toEqual([...USED, "normalize"]);
});

it("(F5) says nothing about usage while the category list is missing", async () => {
  replies.categories = fail;
  replies.rules = ok([rule(11, { category: "normalize" })]);
  render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
  const dialog = await openRule("rule-edit-11");
  expect(screen.queryByText(unusedText())).toBeNull();
  expect((selects(dialog)[0] as HTMLSelectElement).value).toBe("normalize");
});

const GROUPS = {
  rules: {
    path: "knowledge",
    ids: [11, 12],
    row: (id: number) => `rule-row-${id}`,
    box: (id: number) => `rule-select-${id}`,
    reply: (ids: number[]) => ok(ids.map((id) => rule(id))),
  },
};

function deferred() {
  let resolve!: (value: unknown) => void;
  let reject!: (error: Error) => void;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

describe.each(["rules"] as const)("%s list actions", (group) => {
  const g = GROUPS[group];
  const [first, second] = g.ids;
  const del = () => vi.mocked(api.delete);
  const search = () => fireEvent.click(screen.getByTestId(`${group}-search-btn`));
  const bulkButton = () => screen.getByTestId(`${group}-bulk-delete`) as HTMLButtonElement;
  async function bulkDelete() {
    fireEvent.click(bulkButton());
    const confirm = within(screen.getByRole("dialog")).getByRole("button", { name: i18n.t("common.delete") });
    await act(async () => { fireEvent.click(confirm); });
  }

  beforeEach(() => {
    replies[group] = g.reply(g.ids);
  });

  it("(F6) deletes only the rows still shown after a search", async () => {
    del().mockResolvedValue({} as never);
    render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
    await screen.findByTestId(g.row(first));
    fireEvent.click(screen.getByTestId(g.box(first)));
    fireEvent.click(screen.getByTestId(g.box(second)));
    replies[group] = g.reply([first]);
    await act(async () => { search(); });
    expect(screen.queryByTestId(g.row(second))).toBeNull();
    expect((screen.getByTestId(g.box(first)) as HTMLInputElement).checked).toBe(true);
    await bulkDelete();
    expect(del().mock.calls).toEqual([[`/super-admin/${g.path}/${first}`]]);
  });

  it.each(["success", "failure"] as const)("(F7) ignores an old %s that arrives late", async (late) => {
    render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
    await screen.findByTestId(g.row(first));
    const old = deferred();
    replies[group] = () => old.promise;
    search();
    replies[group] = g.reply([second]);
    await act(async () => { search(); });
    expect(screen.queryByTestId(g.row(first))).toBeNull();
    await act(async () => {
      if (late === "success") old.resolve(await g.reply([first])());
      else old.reject(new Error("server text"));
    });
    expect(screen.getByTestId(g.row(second))).toBeTruthy();
    expect(screen.queryByTestId(g.row(first))).toBeNull();
    expect(screen.queryByText(i18n.t(`superAdmin.knowledge.loadError.${group}`))).toBeNull();
  });

  it("(F8) clears the previous failure when a bulk delete starts again", async () => {
    del().mockRejectedValueOnce(new Error("server text"));
    render(<KnowledgeAliasesTab onNavigate={onNavigate} />);
    await screen.findByTestId(g.row(first));
    fireEvent.click(screen.getByTestId(g.box(first)));
    await bulkDelete();
    expect(await screen.findByText(i18n.t("common.deleteError"))).toBeTruthy();
    del().mockReturnValue(new Promise(() => {}) as never);
    fireEvent.click(screen.getByTestId(g.box(first)));
    await bulkDelete();
    expect(screen.queryByText(i18n.t("common.deleteError"))).toBeNull();
  });
});
