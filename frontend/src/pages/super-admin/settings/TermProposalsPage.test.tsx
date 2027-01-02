/* eslint-disable local/no-japanese-literal -- 試験の架空データ（画面の文字ではない） */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../../lib/api";
import { queryClient } from "../../../lib/query/apiQuery";
import i18n from "../../../i18n";
import type { TermProposal } from "../../translation-terms/terms";
import TermProposalsPage from "./TermProposalsPage";

vi.mock("../../../lib/api", () => {
  class ApiError extends Error {
    constructor(
      message: string,
      public status: number,
      public responseDetail: unknown,
    ) {
      super(message);
    }
  }
  return { ApiError, api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() } };
});
vi.mock("../../../contexts/AuthContext", () => ({ useAuth: () => ({ user: { uid: "test-user" } }) }));

const BASE = "/super-admin/translation-terms";
const UPDATED_AT = "2027-01-01T00:00:00.654321Z";

const PROPOSAL: TermProposal = {
  card_id: 5,
  kind: "name",
  condition_definition_id: null,
  product_id: null,
  master_ja: null,
  master_en: null,
  words: [{ lang: "ja", role: "official", word: "架空の提案語" }],
  updated_at: UPDATED_AT,
};

const listCalls = () =>
  vi.mocked(api.get).mock.calls.filter(([path]) => path.startsWith(`${BASE}/proposals?`)).length;
const t = (key: string) => i18n.t(`translationTerms.proposals.${key}`);

/** 返り値は、確定を押す直前までに一覧を取った回数 */
async function openAndConfirm(move: "approve" | "reject") {
  fireEvent.click(await screen.findByText("架空の提案語"));
  fireEvent.click(screen.getByRole("button", { name: t(move) }));
  const confirm = screen.getByRole("dialog", { name: t(`confirm.${move}Title`) });
  const before = listCalls();
  fireEvent.click(within(confirm).getByRole("button", { name: t(`confirm.${move}Button`) }));
  return before;
}

beforeEach(async () => {
  vi.resetAllMocks();
  queryClient.clear();
  await i18n.changeLanguage("ja");
  vi.mocked(api.get).mockImplementation((async () => ({ items: [PROPOSAL], total: 1 })) as typeof api.get);
  render(
    <MemoryRouter>
      <TermProposalsPage />
    </MemoryRouter>,
  );
});
afterEach(() => cleanup());

describe("TermProposalsPage", () => {
  it("approves with the updated_at that is on screen, then closes and reloads", async () => {
    vi.mocked(api.post).mockResolvedValue({});
    const before = await openAndConfirm("approve");
    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith(`${BASE}/proposals/5/approve`, { expected_updated_at: UPDATED_AT }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(listCalls()).toBeGreaterThan(before));
  });

  it("shows the message, closes the detail and reloads when the proposal has changed", async () => {
    vi.mocked(api.post).mockRejectedValue(new ApiError("changed-message", 409, "term_changed"));
    const before = await openAndConfirm("approve");
    expect(await screen.findByText("changed-message")).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    await waitFor(() => expect(listCalls()).toBeGreaterThan(before));
  });

  it("keeps the detail open on other failures", async () => {
    vi.mocked(api.post).mockRejectedValue(new ApiError("duplicate-message", 409, "term_word_duplicate"));
    await openAndConfirm("approve");
    expect(await screen.findByText("duplicate-message")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: t("detailTitle") })).toBeTruthy();
  });

  it("declines through the reject endpoint and reloads", async () => {
    vi.mocked(api.post).mockResolvedValue({});
    const before = await openAndConfirm("reject");
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(`${BASE}/proposals/5/reject`, {}));
    await waitFor(() => expect(listCalls()).toBeGreaterThan(before));
  });
});
