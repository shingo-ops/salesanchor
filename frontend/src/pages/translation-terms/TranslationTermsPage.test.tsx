/* eslint-disable local/no-japanese-literal -- 試験の架空データ（画面の文字ではない） */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../lib/api";
import { queryClient } from "../../lib/query/apiQuery";
import { usePermissions } from "../../hooks/usePermissions";
import i18n from "../../i18n";
import TranslationTermsPage from "./TranslationTermsPage";
import type { TermCard } from "./terms";

vi.mock("../../lib/api", () => {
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
vi.mock("../../hooks/usePermissions", () => ({ usePermissions: vi.fn() }));
vi.mock("../../contexts/AuthContext", () => ({ useAuth: () => ({ user: { uid: "test-user" } }) }));

const UPDATED_AT = "2027-01-01T00:00:00.123456Z";

function card(over: Partial<TermCard> = {}): TermCard {
  return {
    id: 1,
    scope: "company",
    kind: "name",
    status: "candidate",
    share_status: "none",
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
let total = 0;
const listCalls = () =>
  vi.mocked(api.get).mock.calls.map(([path]) => path).filter((path) => path.startsWith("/translation/terms?"));
const lastList = () => {
  const calls = listCalls();
  return calls[calls.length - 1];
};

function permit(...keys: string[]) {
  vi.mocked(usePermissions).mockReturnValue({
    hasPermission: (key: string) => keys.includes(key),
  } as unknown as ReturnType<typeof usePermissions>);
}

const ALL = ["messaging.view", "messaging.send", "translation.terms.manage"];
const t = (key: string) => i18n.t(`translationTerms.${key}`);
const button = (name: string) => screen.queryByRole("button", { name });

function renderPage() {
  return render(
    <MemoryRouter>
      <TranslationTermsPage />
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
  total = 1;
  permit(...ALL);
  vi.mocked(api.get).mockImplementation((async (path: string) => {
    if (path === "/translation/outbound-stats") return { min_count: 20, months: [] };
    if (path.startsWith("/translation/terms/master-options")) {
      return { items: [{ id: 7, name_ja: "架空の商品", name_en: "Imaginary Item" }] };
    }
    return { items: cards, total };
  }) as typeof api.get);
});
afterEach(() => cleanup());

describe("TranslationTermsPage", () => {
  it("shows master names for linked cards and official words for the others", async () => {
    cards = [
      card({
        id: 1,
        product_id: 7,
        master_ja: "架空の商品",
        master_en: "Imaginary Item",
        words: [
          { id: 1, lang: "ja", role: "alias", word: "別名の壱" },
          { id: 2, lang: "ja", role: "alias", word: "別名の弐" },
        ],
      }),
      card({ id: 2 }),
      card({ id: 3, words: [{ id: 3, lang: "both", role: "official", word: "PSA10" }] }),
    ];
    renderPage();
    const linked = (await screen.findByText("架空の商品")).closest("tr")!;
    expect(within(linked).getByText("Imaginary Item")).toBeTruthy();
    expect(within(linked).getByText("別名の壱、別名の弐")).toBeTruthy();
    const plain = screen.getByText("架空の正式語").closest("tr")!;
    expect(within(plain).getByText("imaginary official")).toBeTruthy();
    expect(screen.getAllByText("PSA10")).toHaveLength(2);
  });

  it("shows the monthly numbers under the list", async () => {
    renderPage();
    expect(await screen.findByText(i18n.t("translationTerms.stats.title"))).toBeTruthy();
    expect(await screen.findByText(i18n.t("translationTerms.stats.empty"))).toBeTruthy();
    expect(api.get).toHaveBeenCalledWith("/translation/outbound-stats");
  });

  it("hides proposing and word editing from a viewer", async () => {
    permit("messaging.view");
    renderPage();
    const dialog = await openCard("架空の正式語");
    expect(button(t("createTitle"))).toBeNull();
    expect(within(dialog).queryByRole("button", { name: t("addWord") })).toBeNull();
    expect(within(dialog).queryByText(t("deleteWord"))).toBeNull();
  });

  it("hides deciding actions from a sender", async () => {
    permit("messaging.view", "messaging.send");
    cards = [card(), card({ id: 2, status: "approved", words: [{ id: 5, lang: "both", role: "official", word: "USED" }] })];
    renderPage();
    const dialog = await openCard("架空の正式語");
    expect(within(dialog).getByRole("button", { name: t("addWord") })).toBeTruthy();
    for (const name of ["approve", "reject"]) expect(button(t(name))).toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("common.close") }));
    fireEvent.click(screen.getAllByText("USED")[0]);
    for (const name of ["edit", "removeTerm", "proposeShared", "withdraw", "addWord"]) {
      expect(button(t(name))).toBeNull();
    }
  });

  it("offers no action on a shared card", async () => {
    cards = [card({ scope: "shared", status: "approved", share_status: null })];
    renderPage();
    const dialog = await openCard("架空の正式語");
    const buttons = within(dialog).getAllByRole("button");
    expect(buttons.map((b) => b.getAttribute("aria-label"))).toEqual([i18n.t("common.close")]);
  });

  it("approves with the updated_at that is on screen", async () => {
    vi.mocked(api.post).mockResolvedValue(card({ status: "approved" }));
    renderPage();
    await openCard("架空の正式語");
    fireEvent.click(button(t("approve"))!);
    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith("/translation/terms/1/approve", { expected_updated_at: UPDATED_AT }),
    );
    await waitFor(() => expect(button(t("approve"))).toBeNull());
    expect(button(t("removeTerm"))).toBeTruthy();
    await waitFor(() => expect(listCalls().length).toBeGreaterThan(1));
  });

  it("shows only withdraw while a card is submitted", async () => {
    cards = [card({ status: "approved", share_status: "requested" })];
    renderPage();
    await openCard("架空の正式語");
    expect(button(t("withdraw"))).toBeTruthy();
    expect(button(t("proposeShared"))).toBeNull();
  });

  it("sends only product_id and other expressions for a linked proposal", async () => {
    vi.mocked(api.post).mockResolvedValue(card());
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: t("createTitle") }));
    const dialog = screen.getByRole("dialog", { name: t("createTitle") });
    fireEvent.change(within(dialog).getByLabelText(t("officialJa")), { target: { value: "消える語" } });
    const product = within(dialog).getByRole("combobox", { name: t("linkProduct") });
    fireEvent.focus(product);
    fireEvent.change(product, { target: { value: "架空" } });
    fireEvent.click(await screen.findByRole("option", { name: "架空の商品 / Imaginary Item" }));
    expect(within(dialog).queryByLabelText(t("officialJa"))).toBeNull();

    // ほかの言い方が1つも無ければ送らない
    fireEvent.click(within(dialog).getByRole("button", { name: t("propose") }));
    expect(within(dialog).getByText(t("aliasRequired"))).toBeTruthy();
    expect(api.post).not.toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole("button", { name: t("addAlias") }));
    fireEvent.change(within(dialog).getByLabelText(i18n.t("translationTerms.aliasWord", { number: 1 })), {
      target: { value: "別名の参" },
    });
    await act(async () => {
      fireEvent.click(within(dialog).getByRole("button", { name: t("propose") }));
    });
    expect(api.post).toHaveBeenCalledWith("/translation/terms", {
      kind: "name",
      product_id: 7,
      note: null,
      words: [{ lang: "ja", role: "alias", word: "別名の参" }],
    });
  });

  it("closes the detail and reloads the list when the card has changed", async () => {
    vi.mocked(api.post).mockRejectedValue(new ApiError("changed-message", 409, "term_changed"));
    renderPage();
    await openCard("架空の正式語");
    const before = listCalls().length;
    fireEvent.click(button(t("approve"))!);
    expect(await screen.findByText("changed-message")).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    await waitFor(() => expect(listCalls().length).toBeGreaterThan(before));
  });

  it("goes back to the first page when the filter changes", async () => {
    total = 120;
    renderPage();
    await screen.findByText("架空の正式語");
    expect(lastList()).toContain("limit=50&offset=0");
    fireEvent.click(screen.getByRole("button", { name: i18n.t("common.dataTable.nextPage") }));
    await waitFor(() => expect(lastList()).toContain("offset=50"));
    fireEvent.change(screen.getByRole("combobox", { name: t("statusFilter") }), { target: { value: "approved" } });
    await waitFor(() => expect(lastList()).toContain("offset=0&status=approved"));
  });
});
