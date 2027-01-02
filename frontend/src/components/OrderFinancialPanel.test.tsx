// compensation-page: 請求書のある注文では二重の欄を出さず、費用は /orders/{id}/costs へ保存する
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createInstance } from "i18next";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import OrderFinancialPanel from "./OrderFinancialPanel";
import en from "../locales/en.json";
import { ApiError } from "../lib/api";

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn() }));
vi.mock("../lib/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("../lib/api")>()), api: mock }));

let instance = createInstance();
const HIDDEN = ["purchase_shipping", "paypal_fee", "tax_refund", "commission_base_amount"];

const financial = (patch: Record<string, unknown> = {}) => ({
  id: 1, order_id: 9, tenant_id: 1, revenue_amount: 6600, purchase_cost: 3000, purchase_shipping: 0, paypal_fee: 0,
  wise_fee: 0, exchange_fee: 0, outsource_fee: 0, packing_fee: 0, ad_cost: 0, return_fee: 0, refund_amount: 0,
  commission_base_amount: 0, tax_refund: 0, notes: null, cost_total: null, gross_profit: null, gross_profit_rate: null,
  operating_profit_with_tax_refund: null, amounts_from_invoice: true, has_invoice: true,
  missing_costs: ["payment_fee", "shipping_fee"], ...patch,
});
const costs = {
  payment_fee: null, payment_fee_currency: "USD", purchase_shipping: "100", shipping_fee: null,
  shipping_fee_confirmed: false,
};

const open = () => render(
  <I18nextProvider i18n={instance}>
    <OrderFinancialPanel orderId={9} orderNumber="ORD-9" onClose={vi.fn()} />
  </I18nextProvider>,
);

beforeEach(async () => {
  vi.resetAllMocks();
  instance = createInstance();
  await instance.init({ lng: "en", resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
});
afterEach(cleanup);

describe("OrderFinancialPanel with an invoice", () => {
  it("hides the duplicated fields, shows what is waited for, and saves the edited costs", async () => {
    mock.get.mockImplementation(async (url: string) => (url === "/orders/9/costs" ? costs : financial()));
    mock.patch.mockResolvedValue(financial());
    open();
    await screen.findByTestId("fin-cost-payment_fee");
    for (const key of HIDDEN) expect(screen.queryByTestId(`fin-input-${key}`)).toBeNull();
    expect(screen.queryByTestId("fin-operating-profit")).toBeNull();
    expect(screen.getByTestId("fin-gross-profit").textContent).toBe(
      String(instance.t("financial.waitingCosts", { names: "payment fee, outbound shipping" })),
    );
    fireEvent.change(screen.getByTestId("fin-cost-shipping_fee"), { target: { value: "0" } });
    fireEvent.click(screen.getByTestId("fin-save"));
    await waitFor(() => expect(mock.patch).toHaveBeenCalledWith("/orders/9/costs", { shipping_fee: 0 }));
    await waitFor(() => expect(mock.patch).toHaveBeenCalledWith("/orders/9/financial", expect.anything()));
    const sent = mock.patch.mock.calls.find((c) => c[0] === "/orders/9/financial")![1] as Record<string, unknown>;
    for (const key of HIDDEN) expect(sent).not.toHaveProperty(key);
  });

  it("keeps the old fields for an order without an invoice", async () => {
    mock.get.mockImplementation(async (url: string) => {
      if (url === "/orders/9/costs") return { ...costs, payment_fee_currency: null };
      throw new ApiError("Not found", 404, null);
    });
    open();
    await screen.findByTestId("fin-input-paypal_fee");
    for (const key of HIDDEN) expect(screen.getByTestId(`fin-input-${key}`)).toBeTruthy();
    expect(screen.queryByTestId("fin-cost-payment_fee")).toBeNull();
    expect(screen.getByTestId("fin-operating-profit")).toBeTruthy();
  });
});
