/* eslint-disable local/no-japanese-literal -- 試験の架空データ（画面の文字ではない） */
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../lib/api";
import { queryClient } from "../../lib/query/apiQuery";
import i18n from "../../i18n";
import OutboundStatsTable from "./OutboundStatsTable";
import TranslationTermsPage from "./TranslationTermsPage";

vi.mock("../../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() } }));
vi.mock("../../hooks/usePermissions", () => ({ usePermissions: () => ({ hasPermission: () => true }) }));
vi.mock("../../contexts/AuthContext", () => ({ useAuth: () => ({ user: { uid: "test-user" } }) }));

const t = (key: string, options?: Record<string, unknown>) =>
  i18n.t(`translationTerms.stats.${key}`, options) as string;

beforeEach(async () => {
  vi.resetAllMocks();
  queryClient.clear();
  await i18n.changeLanguage("ja");
});
afterEach(() => cleanup());

const rowOf = async (month: string) => (await screen.findByText(month)).closest("tr")!;

describe("OutboundStatsTable", () => {
  it("shows rates as integer percent, times, and a dash for null", async () => {
    vi.mocked(api.get).mockResolvedValue({
      min_count: 20,
      months: [
        { month: "2027-03", sent: 30, edited_rate: 0.254, changed_ratio: 0.5, confirm_seconds: 200 },
        { month: "2027-02", sent: 25, edited_rate: 0, changed_ratio: null, confirm_seconds: 45 },
        { month: "2027-01", sent: 3, edited_rate: null, changed_ratio: null, confirm_seconds: null },
      ],
    });
    render(<OutboundStatsTable />);
    const full = await rowOf("2027-03");
    expect(within(full).getByText("25%")).toBeTruthy();
    expect(within(full).getByText("50%")).toBeTruthy();
    expect(within(full).getByText("3分20秒")).toBeTruthy();
    const noEdit = await rowOf("2027-02");
    expect(within(noEdit).getByText("0%")).toBeTruthy();
    expect(within(noEdit).getByText("45秒")).toBeTruthy();
    const few = await rowOf("2027-01");
    expect(within(few).getByText("3")).toBeTruthy();
    expect(within(few).getAllByText("—")).toHaveLength(3);
    expect(screen.getByText(t("minNote", { min: 20 }))).toBeTruthy();
    expect(screen.getByText(t("ratioNote"))).toBeTruthy();
    expect(api.get).toHaveBeenCalledWith("/translation/outbound-stats");
  });

  it("is shown under the list on the company page", async () => {
    vi.mocked(api.get).mockImplementation((async (path: string) =>
      path === "/translation/outbound-stats" ? { min_count: 20, months: [] } : { items: [], total: 0 }) as typeof api.get);
    render(
      <MemoryRouter>
        <TranslationTermsPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText(t("title"))).toBeTruthy();
    expect(await screen.findByText(t("empty"))).toBeTruthy();
    expect(api.get).toHaveBeenCalledWith("/translation/outbound-stats");
  });

  it("says so when nothing has been sent", async () => {
    vi.mocked(api.get).mockResolvedValue({ min_count: 20, months: [] });
    render(<OutboundStatsTable />);
    expect(await screen.findByText(t("empty"))).toBeTruthy();
  });

  it("shows the failure only in its own place", async () => {
    vi.mocked(api.get).mockRejectedValue(new Error("boom"));
    render(<OutboundStatsTable />);
    expect(await screen.findByText(t("loadError"))).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });
});
