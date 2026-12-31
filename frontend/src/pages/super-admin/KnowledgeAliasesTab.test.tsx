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
].map(([value, required]) => ({ value: value as string, normalized_to_required: required as boolean }));

const rule = (id: number, extra: object = {}) => ({
  id, category: "message_exclude", pattern_type: "substring", pattern: `fake pattern ${id}`,
  normalized_to: null, priority: 100, language: "ja", is_active: true, created_at: "", ...extra,
});
const alias = { id: 21, supplier_id: 7, alias_text: "fake alias", language: "ja", product_id: null, source: "manual" };

type Reply = () => Promise<unknown>;
const ok = (value: unknown): Reply => () => Promise.resolve(value);
const fail: Reply = () => Promise.reject(new Error("server text"));
let replies: { rules: Reply; aliases: Reply; categories: Reply };

beforeEach(async () => {
  vi.resetAllMocks();
  await i18n.changeLanguage("en");
  replies = { rules: ok([rule(11)]), aliases: ok([alias]), categories: ok(CATEGORIES) };
  get.mockImplementation((url: string) => {
    if (url === "/super-admin/knowledge/categories") return replies.categories() as never;
    if (url.startsWith("/super-admin/knowledge?per_page=500")) return replies.rules() as never;
    if (url.startsWith("/super-admin/aliases")) return replies.aliases() as never;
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
  render(<KnowledgeAliasesTab />);
  await screen.findByTestId("rule-row-11");
  const dialog = await openRule();
  expect([...selects(dialog)[0].options].map((o) => o.value)).toEqual(CATEGORIES.map((c) => c.value));
});

describe.each([
  ["rules", "rule-row-11"],
  ["aliases", "alias-row-21"],
] as const)("(K7) %s load states", (group, rowId) => {
  const errorText = () => i18n.t(`superAdmin.knowledge.loadError.${group}`);

  it("(K7) shows only the failure, then clears it on the next success", async () => {
    replies[group] = fail;
    render(<KnowledgeAliasesTab />);
    expect(await screen.findByText(errorText())).toBeTruthy();
    expect(screen.queryByText("server text")).toBeNull();
    expect(noData()).toHaveLength(0);
    replies[group] = ok(group === "rules" ? [rule(11)] : [alias]);
    fireEvent.click(screen.getByTestId(`${group}-search-btn`));
    expect(await screen.findByTestId(rowId)).toBeTruthy();
    expect(screen.queryByText(errorText())).toBeNull();
  });

  it("(K7) drops the previous rows when a reload fails", async () => {
    render(<KnowledgeAliasesTab />);
    await screen.findByTestId(rowId);
    replies[group] = fail;
    fireEvent.click(screen.getByTestId(`${group}-search-btn`));
    expect(await screen.findByText(errorText())).toBeTruthy();
    expect(screen.queryByTestId(rowId)).toBeNull();
    expect(noData()).toHaveLength(0);
  });

  it("(K7) shows loading, not no-data, while reading", async () => {
    replies[group] = () => new Promise(() => {});
    render(<KnowledgeAliasesTab />);
    await screen.findByTestId(group === "rules" ? "alias-row-21" : "rule-row-11");
    // 画面の言語は en（beforeEach）。LoadingBlock の読み上げ名を JSON の値で確かめる。
    expect(screen.getByRole("status", { name: en.common.loading })).toBeTruthy();
    expect(noData()).toHaveLength(0);
  });
});

it("(K8) sends null for an empty value of a category that does not need it", async () => {
  replies.rules = ok([rule(11, { normalized_to: null })]);
  render(<KnowledgeAliasesTab />);
  const dialog = await openRule("rule-edit-11");
  expect(textInputs(dialog)[1].required).toBe(false);
  expect(textInputs(dialog)[1].value).toBe("");
  fireEvent.change(textInputs(dialog)[1], { target: { value: "   " } });
  fireEvent.click(screen.getByTestId("rule-save"));
  await waitFor(() => expect(patch).toHaveBeenCalledTimes(1));
  expect(patch.mock.calls[0][1]).toMatchObject({ category: "message_exclude", normalized_to: null });
});

it("(K8) switches required with the category", async () => {
  render(<KnowledgeAliasesTab />);
  await screen.findByTestId("rule-row-11");
  const dialog = await openRule();
  expect(textInputs(dialog)[1].required).toBe(true);
  fireEvent.change(textInputs(dialog)[0], { target: { value: "fake" } });
  fireEvent.click(screen.getByTestId("rule-save"));
  expect(post).not.toHaveBeenCalled();
  fireEvent.change(selects(dialog)[0], { target: { value: "followup_plural_word" } });
  expect(textInputs(dialog)[1].required).toBe(false);
  fireEvent.change(selects(dialog)[0], { target: { value: "split" } });
  expect(textInputs(dialog)[1].required).toBe(true);
});

it("(K8) keeps a stored category that is not in the list", async () => {
  replies.rules = ok([rule(11, { category: "fake_category" })]);
  render(<KnowledgeAliasesTab />);
  const dialog = await openRule("rule-edit-11");
  expect((selects(dialog)[0] as HTMLSelectElement).value).toBe("fake_category");
  expect(textInputs(dialog)[1].required).toBe(false);
});

it("(K8) shows a save failure in one place only, and clears it on close", async () => {
  post.mockRejectedValue(new Error("fake save failure"));
  render(<KnowledgeAliasesTab />);
  await screen.findByTestId("rule-row-11");
  const dialog = await openRule();
  fireEvent.change(selects(dialog)[0], { target: { value: "exclude" } });
  fireEvent.change(textInputs(dialog)[0], { target: { value: "fake" } });
  await act(async () => { fireEvent.click(screen.getByTestId("rule-save")); });
  expect(screen.getAllByText("fake save failure")).toHaveLength(1);
  expect(within(dialog).getByText("fake save failure")).toBeTruthy();
  fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("common.cancel") }));
  expect(screen.queryByText("fake save failure")).toBeNull();
});

it("(K8) shows the category load failure in the form", async () => {
  replies.categories = fail;
  render(<KnowledgeAliasesTab />);
  await screen.findByTestId("rule-row-11");
  const dialog = await openRule();
  expect(within(dialog).getByText(i18n.t("superAdmin.knowledge.loadError.categories"))).toBeTruthy();
  expect(textInputs(dialog)[1].required).toBe(false);
});

it("(K9) shows active or inactive for each rule", async () => {
  replies.rules = ok([rule(11), rule(12, { is_active: false })]);
  render(<KnowledgeAliasesTab />);
  const active = await screen.findByTestId("rule-row-11");
  expect(within(active).getByText(i18n.t("common.active"))).toBeTruthy();
  expect(within(screen.getByTestId("rule-row-12")).getByText(i18n.t("common.inactive"))).toBeTruthy();
  expect(within(active).getByText("—")).toBeTruthy();
});
