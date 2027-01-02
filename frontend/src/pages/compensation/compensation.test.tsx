/**
 * カード4 の試験（docs/handoff/compensation-page/card-4-screen.md §7 の a〜i）。
 * 画面は本物、api の読み書きだけを作り物にする。t() は鍵をそのまま返す（値を渡した時は値も後ろに付ける）。
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../../lib/api";
import { queryClient } from "../../lib/query/apiQuery";
import ManagementCenterPage from "../management-center/ManagementCenterPage";
import CompensationDetailPage from "./CompensationDetailPage";
import CompensationPage from "./CompensationPage";
import {
  currentMonth, missingCostKey, percentError, percentToRate, rateToPercent, shiftMonth,
} from "./types";

const permissions = vi.hoisted(() => ({ keys: new Set<string>() }));

vi.mock("../../contexts/AuthContext", () => ({ useAuth: () => ({ user: { uid: "uid-A" }, loading: false }) }));
vi.mock("../../hooks/usePermissions", () => ({
  usePermissions: () => ({
    hasPermission: (key: string) => permissions.keys.has(key),
    hasAny: (...keys: string[]) => keys.some((k) => permissions.keys.has(k)),
    isTenantOwner: false,
    loading: false,
  }),
}));
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, values?: Record<string, unknown>) =>
      values ? `${key} ${Object.values(values).join(" ")}` : key,
  }),
  initReactI18next: { type: "3rdParty", init: () => {} },
}));

const MONTH = shiftMonth(currentMonth(), -1);

const row = (over: Record<string, unknown> = {}) => ({
  user_id: 5, name: "Fixture Staff", role_name: "Fixture Role", amount: "1200", status: "unpaid",
  paid_at: null, paid_by_name: null, blocked_reasons: [], ...over,
});
const other = row({ user_id: 6, name: "Other Staff", role_name: null, amount: "0", status: "none" });

const monthly = (over: Record<string, unknown> = {}) => ({
  month: MONTH, month_closed: true, calculated_at: "2027-01-01T00:00:00Z",
  rows: [row(), other],
  pending_orders: [{ order_id: 2, order_number: "ORD-2", company_name: "Co 2", missing_costs: ["tax_rate", "brand_new"] }],
  unassigned_orders: [{ order_id: 3, order_number: "ORD-3", company_name: "Co 3", roles: ["sales_current"] }],
  ...over,
});

const line = (over: Record<string, unknown> = {}) => ({
  order_id: 1, order_number: "ORD-1", company_name: "Co 1", role: "ship", shipped_date: "2027-01-05",
  basis: "gross", basis_amount: null, rate: "0.10", fixed_amount: "200", amount: "200", editable: true, ...over,
});

const detail = (over: Record<string, unknown> = {}) => ({
  month: MONTH, month_closed: true, calculated_at: "2027-01-01T00:00:00Z",
  row: row(), lines: [line()], pending_orders: [], ...over,
});

const rule = { fixed: 0, basis: "gross", rate: "0" };
const rates = {
  sales_acquired: { ...rule, rate: "0.10" }, sales_current: rule, order: rule,
  purchase: { ...rule, fixed: 100 }, ship: { ...rule, fixed: 200 }, trouble: { ...rule, fixed: 500 },
};
const settings = (over: Record<string, unknown> = {}) => ({
  saved: false, effective_from: null, rates, include_tax_refund: true, history: [],
  suppliers: [{ supplier_id: 9, name: "Fixture Supplier", price_excludes_tax: false, partial_refund: false }],
  receives_tax_refund: true, is_owner: false, ...over,
});

let responses: { monthly: unknown; detail: unknown; settings: unknown };
let reads: string[];

function Where() {
  const location = useLocation();
  return <span data-testid="where">{location.pathname + location.search}</span>;
}

function show(at: string) {
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[at]}>
        <Routes>
          <Route path="/management-center" element={<ManagementCenterPage />}>
            <Route path="compensation" element={<CompensationPage />} />
            <Route path="compensation/:userId" element={<CompensationDetailPage />} />
            <Route path="commission" element={<Navigate to="/management-center/compensation" replace />} />
          </Route>
        </Routes>
        <Where />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const listAt = `/management-center/compensation?month=${MONTH}`;
const settingsAt = "/management-center/compensation?tab=settings";
const detailAt = `/management-center/compensation/5?month=${MONTH}`;
const where = () => screen.getByTestId("where").textContent;
const buttonOf = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;

beforeEach(() => {
  permissions.keys = new Set(["compensation.manage"]);
  responses = { monthly: monthly(), detail: detail(), settings: settings() };
  reads = [];
  vi.stubGlobal("fetch", vi.fn(() => { throw new Error("Unexpected real network request"); }));
  vi.spyOn(api, "get").mockImplementation(async (path: string) => {
    reads.push(path);
    const value = path === "/compensation/settings"
      ? responses.settings
      : path.startsWith("/compensation/monthly?") ? responses.monthly : responses.detail;
    if (value instanceof Error) throw value;
    return value as never;
  });
  vi.spyOn(api, "put").mockResolvedValue({} as never);
  vi.spyOn(api, "post").mockResolvedValue({} as never);
});

afterEach(() => {
  cleanup();
  queryClient.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("conversions", () => {
  it("moves digits between percent and rate", () => {
    expect(percentToRate("10")).toBe("0.10");
    expect(percentToRate("12.5")).toBe("0.125");
    expect(percentToRate("100")).toBe("1.00");
    expect(rateToPercent("0.10")).toBe("10");
    expect(rateToPercent("0.125")).toBe("12.5");
    expect(rateToPercent("1.000000")).toBe("100");
    expect(rateToPercent("0")).toBe("0");
  });

  it("rejects percents outside 0-100 or with more than 4 decimals", () => {
    for (const ok of ["0", "100", "100.0", "12.3456"]) expect(percentError(ok), ok).toBeNull();
    for (const bad of ["", "-1", "101", "100.1", "1.23456", "a"]) expect(percentError(bad), bad).not.toBeNull();
  });

  it("names unknown missing costs as other costs", () => {
    expect(missingCostKey("exchange_rate")).toBe("financial.missing.exchange_rate");
    expect(missingCostKey("brand_new")).toBe("compensation.otherCost");
  });
});

describe("(a) menu and (b) old path", () => {
  it("shows Compensation to everyone and keeps it selected on the detail page", async () => {
    permissions.keys = new Set();
    show(detailAt);
    const link = await screen.findByRole("link", { name: "nav.compensation" });
    expect(link.className).toContain("active");
  });

  it("moves the old settings path to compensation", async () => {
    show("/management-center/commission");
    await waitFor(() => expect(where()).toBe("/management-center/compensation"));
  });
});

describe("(c)(d) list", () => {
  it("has two tabs and no fieldset", async () => {
    const { container } = show(listAt);
    await screen.findByTestId("compensation-row-5");
    expect(screen.getAllByRole("tab")).toHaveLength(2);
    expect(container.querySelectorAll("fieldset")).toHaveLength(0);
    expect(await screen.findByText("compensation.notSaved")).toBeTruthy();
  });

  it("hides the settings tab and never reads settings without the permission", async () => {
    permissions.keys = new Set();
    responses.monthly = monthly({ rows: [row()], unassigned_orders: [] });
    show(settingsAt);
    await screen.findByText("Fixture Staff");
    expect(screen.queryByRole("tab", { name: "compensation.tabSettings" })).toBeNull();
    expect(screen.queryByText("compensation.notSaved")).toBeNull();
    expect(reads).not.toContain("/compensation/settings");
  });

  it("shows one row per person with four columns and opens the detail in the same month", async () => {
    show(listAt);
    const target = await screen.findByTestId("compensation-row-5");
    expect(target.querySelectorAll("td")).toHaveLength(4);
    expect(screen.getByText(/financial\.missing\.tax_rate.*compensation\.otherCost/)).toBeTruthy();
    fireEvent.keyDown(target, { key: "Enter" });
    await waitFor(() => expect(where()).toBe(detailAt));
  });

  it("moves between months and stops at this month", async () => {
    show("/management-center/compensation");
    await screen.findByTestId("compensation-row-5");
    expect(buttonOf("compensation.nextMonth").disabled).toBe(true);
    fireEvent.click(buttonOf("compensation.prevMonth"));
    await waitFor(() => expect(where()).toBe(listAt));
    expect(buttonOf("compensation.nextMonth").disabled).toBe(false);
  });

  it("assigns the sales person for an undecided order", async () => {
    show(listAt);
    const select = await screen.findByRole("combobox", { name: "ORD-3 compensation.role.sales_current" });
    fireEvent.change(select, { target: { value: "6" } });
    await waitFor(() => expect(api.put).toHaveBeenCalledExactlyOnceWith(
      "/compensation/orders/3/roles/sales_current", { user_id: 6 },
    ));
  });

  it("clears the assign failure when the month changes", async () => {
    vi.mocked(api.put).mockRejectedValue(new Error("Fixture write failure"));
    show(listAt);
    const select = await screen.findByRole("combobox", { name: "ORD-3 compensation.role.sales_current" });
    fireEvent.change(select, { target: { value: "6" } });
    await screen.findByText("Fixture write failure");
    fireEvent.click(buttonOf("compensation.prevMonth"));
    await waitFor(() => expect(screen.queryByText("Fixture write failure")).toBeNull());
  });
});

describe("(e)(f) detail", () => {
  it.each([
    [false, "compensation.markPaid", true],
    [true, "compensation.markUnpaid", false],
  ])("confirms before sending once (paid=%s)", async (isPaid, label, paid) => {
    responses.detail = detail({ row: row(isPaid ? { status: "paid", paid_at: "2027-02-01T00:00:00Z" } : {}) });
    show(detailAt);
    fireEvent.click(await screen.findByRole("button", { name: label }));
    expect(api.put).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "confirmModal.defaultConfirm" }));
    await waitFor(() => expect(api.put).toHaveBeenCalledExactlyOnceWith(
      "/compensation/monthly/5/payout", { month: MONTH, paid },
    ));
  });

  it("shows why the month cannot be paid", async () => {
    const codes = [
      "compensation_month_not_closed", "compensation_costs_missing",
      "compensation_sales_unassigned", "compensation_nothing_to_pay",
    ];
    responses.detail = detail({ row: row({ blocked_reasons: codes }) });
    show(detailAt);
    const reasons = await screen.findByTestId("compensation-blocked");
    expect(reasons.querySelectorAll("li")).toHaveLength(4);
    expect(buttonOf("compensation.markPaid").disabled).toBe(true);
  });

  it("sends the new assignee and shows an empty base amount as a dash", async () => {
    show(detailAt);
    const select = await screen.findByRole("combobox", { name: "ORD-1 compensation.role.ship" });
    await waitFor(() => expect(within(select).getAllByRole("option")).toHaveLength(2));
    expect(screen.getByText("10%")).toBeTruthy();
    expect(screen.getByText("—")).toBeTruthy();
    fireEvent.change(select, { target: { value: "6" } });
    await waitFor(() => expect(api.put).toHaveBeenCalledExactlyOnceWith(
      "/compensation/orders/1/roles/ship", { user_id: 6 },
    ));
  });

  it("keeps a paid month read only", async () => {
    responses.detail = detail({ row: row({ status: "paid" }), lines: [line({ editable: false })] });
    show(detailAt);
    await screen.findByText("ORD-1");
    expect(screen.queryByRole("combobox")).toBeNull();
  });
});

describe("(g)(h) settings", () => {
  it("shows six rows and sends percents as rates after a confirmation", async () => {
    show(settingsAt);
    await screen.findByTestId("compensation-rule-trouble");
    expect(screen.getAllByTestId(/^compensation-rule-/)).toHaveLength(6);
    expect(screen.getByText("compensation.settings.firstSave")).toBeTruthy();
    const percent = (role: string) =>
      screen.getByRole("textbox", { name: `compensation.role.${role} compensation.settings.percent` });
    fireEvent.change(percent("sales_current"), { target: { value: "10" } });
    fireEvent.change(percent("order"), { target: { value: "12.5" } });
    fireEvent.click(buttonOf("common.save"));
    expect(api.post).not.toHaveBeenCalled();
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "confirmModal.defaultConfirm" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(1));
    const [path, body] = vi.mocked(api.post).mock.calls[0] as [string, { rates: Record<string, unknown> }];
    expect(path).toBe("/compensation/settings");
    expect(body).toMatchObject({ include_tax_refund: true });
    expect(body.rates.sales_current).toEqual({ fixed: 0, basis: "gross", rate: "0.10" });
    expect(body.rates.order).toEqual({ fixed: 0, basis: "gross", rate: "0.125" });
    expect(body.rates.ship).toEqual({ fixed: 200, basis: "gross", rate: "0.00" });
  });

  const orderPercent = () =>
    screen.getByRole("textbox", { name: "compensation.role.order compensation.settings.percent" }) as HTMLInputElement;

  const saveOrderPercent = (value: string) => {
    fireEvent.change(orderPercent(), { target: { value } });
    fireEvent.click(buttonOf("common.save"));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "confirmModal.defaultConfirm" }));
  };

  it("rebuilds the form from the saved values so later changes show up", async () => {
    const withOrderRate = (rate: string) => settings({ rates: { ...rates, order: { ...rule, rate } } });
    vi.mocked(api.post).mockImplementation(async () => {
      responses.settings = withOrderRate("0.125");
      return {} as never;
    });
    show(settingsAt);
    await screen.findByTestId("compensation-rule-order");
    saveOrderPercent("12.5");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    responses.settings = withOrderRate("0.30");
    fireEvent.click(screen.getByRole("switch", { name: "Fixture Supplier compensation.settings.excludesTax" }));
    await waitFor(() => expect(orderPercent().value).toBe("30"));
  });

  it("keeps the input when saving fails", async () => {
    vi.mocked(api.post).mockRejectedValue(new Error("Fixture write failure"));
    show(settingsAt);
    await screen.findByTestId("compensation-rule-order");
    saveOrderPercent("12.5");
    await screen.findByText("Fixture write failure");
    expect(orderPercent().value).toBe("12.5");
  });

  it("does not save values outside the range", async () => {
    show(settingsAt);
    const percent = await screen.findByRole("textbox", {
      name: "compensation.role.order compensation.settings.percent",
    });
    fireEvent.change(percent, { target: { value: "101" } });
    expect(screen.getByText("compensation.settings.percentError")).toBeTruthy();
    expect(buttonOf("common.save").disabled).toBe(true);
  });

  it("lets only the owner change the company refund switch", async () => {
    show(settingsAt);
    const company = await screen.findByRole("switch", { name: "compensation.settings.receivesRefund" });
    expect((company as HTMLInputElement).disabled).toBe(true);
    expect(screen.getByText("compensation.settings.ownerOnly")).toBeTruthy();
    const include = screen.getByRole("switch", { name: "compensation.settings.includeRefund" });
    expect((include as HTMLInputElement).disabled).toBe(false);
  });

  it("saves the company refund switch for the owner", async () => {
    responses.settings = settings({ is_owner: true });
    show(settingsAt);
    fireEvent.click(await screen.findByRole("switch", { name: "compensation.settings.receivesRefund" }));
    await waitFor(() => expect(api.put).toHaveBeenCalledExactlyOnceWith(
      "/compensation/tax-refund", { receives_tax_refund: false },
    ));
  });

  it("sends both supplier flags and returns to the saved value on failure", async () => {
    vi.mocked(api.put).mockRejectedValue(new Error("Fixture write failure"));
    show(settingsAt);
    const toggle = await screen.findByRole("switch", {
      name: "Fixture Supplier compensation.settings.excludesTax",
    }) as HTMLInputElement;
    fireEvent.click(toggle);
    await screen.findByText("Fixture write failure");
    expect(api.put).toHaveBeenCalledExactlyOnceWith(
      "/compensation/suppliers/9", { price_excludes_tax: true, partial_refund: false },
    );
    expect(toggle.checked).toBe(false);
  });
});

describe("(i) read failures", () => {
  it.each([listAt, detailAt, settingsAt])("shows the failure instead of zero at %s", async (at) => {
    const failure = new Error("Fixture read failure");
    responses = { monthly: failure, detail: failure, settings: failure };
    show(at);
    expect((await screen.findAllByText("Fixture read failure")).length).toBeGreaterThan(0);
    expect(screen.queryByText(/[￥¥]0/)).toBeNull();
    expect(screen.queryByRole("button", { name: "common.save" })).toBeNull();
  });
});
