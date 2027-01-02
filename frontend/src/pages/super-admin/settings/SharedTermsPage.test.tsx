/* eslint-disable local/no-japanese-literal -- 試験の架空データ（画面の文字ではない） */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../lib/api";
import { queryClient } from "../../../lib/query/apiQuery";
import i18n from "../../../i18n";
import type { TermCard } from "../../translation-terms/terms";
import SharedTermsPage from "./SharedTermsPage";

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
const UPDATED_AT = "2027-01-01T00:00:00.123456Z";

function card(over: Partial<TermCard> = {}): TermCard {
  return {
    id: 1,
    scope: "shared",
    kind: "name",
    status: "candidate",
    share_status: null,
    note: null,
    condition_definition_id: null,
    product_id: null,
    master_ja: null,
    master_en: null,
    master_inactive: false,
    words: [
      { id: 11, lang: "ja", role: "official", word: "架空の正式語" },
      { id: 12, lang: "en", role: "official", word: "imaginary official" },
    ],
    created_at: UPDATED_AT,
    decided_at: null,
    updated_at: UPDATED_AT,
    ...over,
  };
}

let cards: TermCard[] = [];
const getPaths = () => vi.mocked(api.get).mock.calls.map(([path]) => path);
const listCalls = () => getPaths().filter((path) => path.startsWith(`${BASE}?`));
const t = (key: string) => i18n.t(`translationTerms.${key}`);
const button = (name: string) => screen.queryByRole("button", { name });

function renderPage() {
  return render(
    <MemoryRouter>
      <SharedTermsPage />
    </MemoryRouter>,
  );
}

async function openCard(text: string) {
  fireEvent.click(await screen.findByText(text));
  return screen.getByRole("dialog", { name: t("detailTitle") });
}

beforeEach(async () => {
  vi.resetAllMocks();
  queryClient.clear();
  await i18n.changeLanguage("ja");
  cards = [card()];
  vi.mocked(api.get).mockImplementation((async (path: string) => {
    if (path.startsWith(`${BASE}/master-options`)) {
      return { items: [{ id: 7, name_ja: "架空の状態", name_en: null }] };
    }
    return { items: cards, total: cards.length };
  }) as typeof api.get);
});
afterEach(() => cleanup());

describe("SharedTermsPage", () => {
  it("offers add, delete, approve and reject on a proposed card", async () => {
    renderPage();
    const dialog = await openCard("架空の正式語");
    for (const name of ["addWord", "approve", "reject"]) {
      expect(within(dialog).getByRole("button", { name: t(name) })).toBeTruthy();
    }
    expect(within(dialog).getAllByText(t("deleteWord"))).toHaveLength(2);
  });

  it("offers edit and remove on a card in use, and warns about every company", async () => {
    cards = [card({ status: "approved" })];
    renderPage();
    const dialog = await openCard("架空の正式語");
    expect(within(dialog).getByRole("button", { name: t("edit") })).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: t("removeTerm") }));
    expect(screen.getByText(i18n.t("translationTerms.confirm.removeSharedMessage"))).toBeTruthy();
  });

  it("shows no sharing column and no sharing actions", async () => {
    cards = [card({ status: "approved" })];
    renderPage();
    await openCard("架空の正式語");
    expect(screen.queryByText(i18n.t("translationTerms.columns.share"))).toBeNull();
    expect(button(t("proposeShared"))).toBeNull();
    expect(button(t("withdraw"))).toBeNull();
  });

  it("sends every request to the operator endpoints", async () => {
    vi.mocked(api.post).mockResolvedValue(card({ status: "approved" }));
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: t("createTitle") }));
    const form = screen.getByRole("dialog", { name: t("createTitle") });
    expect(within(form).getByText(t("sharedUsageNote"))).toBeTruthy();
    fireEvent.change(within(form).getByRole("combobox", { name: i18n.t("translationTerms.columns.kind") }), { target: { value: "state" } });
    await waitFor(() => expect(getPaths()).toContain(`${BASE}/master-options?type=condition`));
    fireEvent.change(within(form).getByLabelText(t("officialJa")), { target: { value: "架空の語" } });
    fireEvent.click(within(form).getByRole("button", { name: t("propose") }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(BASE, expect.objectContaining({ kind: "state" })));

    await openCard("架空の正式語");
    fireEvent.click(button(t("approve"))!);
    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith(`${BASE}/1/approve`, { expected_updated_at: UPDATED_AT }),
    );
    for (const path of [...getPaths(), ...vi.mocked(api.post).mock.calls.map(([p]) => p)]) {
      expect(path.startsWith(BASE)).toBe(true);
    }
  });

  it("reloads the list after approving", async () => {
    vi.mocked(api.post).mockResolvedValue(card({ status: "approved" }));
    renderPage();
    await openCard("架空の正式語");
    const before = listCalls().length;
    fireEvent.click(button(t("approve"))!);
    await waitFor(() => expect(listCalls().length).toBeGreaterThan(before));
  });
});
