// invoice-order-link 便2-UI (g)(i): 状態ごとの操作と、発送・トラブル・キャンセルの確認
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createInstance } from "i18next";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { OrderActionModal, type OrderAction, type OrderActionKind } from "./OrderActionModals";
import { OrdersTable } from "./OrdersTable";
import type { OrderListItem } from "./orders.types";
import en from "../../locales/en.json";
import { queryClient } from "../../lib/query/apiQuery";

const mock = vi.hoisted(() => ({ post: vi.fn(), permissions: [] as string[] }));
vi.mock("../../lib/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("../../lib/api")>()), api: mock }));
vi.mock("../../hooks/usePermissions", () => ({
  usePermissions: () => ({ hasPermission: (key: string) => mock.permissions.includes(key), loading: false }),
}));

let instance = createInstance();
const tr = (key: string) => String(instance.t(key));
const ALL = ["orders.view", "orders.update", "orders.confirm_purchase", "invoices.view", "invoices.void"];

const order = (status: string, patch: Partial<OrderListItem> = {}): OrderListItem => ({
  id: 9, company_id: 4, contact_id: 5, invoice_id: 3, order_number: "ORD-9", total_amount: 100, currency: "JPY", status,
  paid_at: null, notes: null, created_at: "2026-12-01T00:00:00Z", updated_at: "", company_name: "Company",
  contact_display_name: null, shipping_city: null, shipping_country_code: null, shipping_carrier: null,
  tracking_number: null, shipping_country: null, invoice_number: "INV-3", reservation_timing: "on_issue",
  shipped_at: null, trouble_reason: null, ...patch,
});

const table = (o: OrderListItem) => render(
  <I18nextProvider i18n={instance}>
    <MemoryRouter>
      <OrdersTable orders={[o]} actions={{ openShipping: vi.fn(), openPurchase: vi.fn(), openSourcing: vi.fn(), openAction: vi.fn() }} STATUS_LABELS={{}} handleEdit={vi.fn()} />
    </MemoryRouter>
  </I18nextProvider>,
);

const OPERATIONS = ["open-sourcing", "action-unconfirm", "issue-label", "action-ship", "action-trouble", "action-resolve", "action-cancel"];
const shownOperations = () => OPERATIONS.filter((id) => screen.queryByTestId(`${id}-9`) !== null);

beforeEach(async () => {
  vi.resetAllMocks();
  mock.permissions = [...ALL];
  instance = createInstance();
  await instance.init({ lng: "en", resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
});
afterEach(() => { cleanup(); queryClient.clear(); });

describe("(g) operations for each status", () => {
  it.each([
    ["awaiting_payment", ["open-sourcing", "action-cancel"], "decideSources"],
    ["sourcing", ["open-sourcing", "action-trouble", "action-cancel"], "decideSources"],
    ["awaiting_shipping", ["open-sourcing", "action-unconfirm", "issue-label", "action-ship", "action-trouble", "action-cancel"], "viewSources"],
    ["completed", ["open-sourcing", "action-trouble"], "viewSources"],
    ["trouble", ["open-sourcing", "action-resolve", "action-cancel"], "viewSources"],
    ["cancelled", ["open-sourcing"], "viewSources"],
  ])("%s", (status, expected, sourcingLabel) => {
    table(order(status));
    expect(shownOperations()).toEqual(expected);
    expect(screen.getByTestId("open-sourcing-9").textContent).toBe(tr(`orders.actions.${sourcingLabel}`));
  });

  it.each(["awaiting_payment", "sourcing", "awaiting_shipping", "completed", "trouble", "cancelled"])(
    "%s shows only the viewing operation to a viewer",
    (status) => {
      mock.permissions = ["orders.view"];
      table(order(status));
      expect(shownOperations()).toEqual(["open-sourcing"]);
      expect(screen.getByTestId("open-sourcing-9").textContent).toBe(tr("orders.actions.viewSources"));
      expect(screen.queryByRole("button", { name: tr("common.edit") })).toBeNull();
      expect(screen.queryByRole("link", { name: "INV-3" })).toBeNull();
      expect(screen.getByText("INV-3")).toBeTruthy();
    },
  );

  it("needs invoices.void to cancel an unpaid order, but not a paid one", () => {
    mock.permissions = ["orders.update"];
    table(order("awaiting_payment"));
    expect(screen.queryByTestId("action-cancel-9")).toBeNull();
    cleanup();
    table(order("sourcing"));
    expect(screen.getByTestId("action-cancel-9")).toBeTruthy();
  });

  it("does not offer cancel for a shipped order in trouble, and shows the reason", () => {
    table(order("trouble", { shipped_at: "2026-12-02T00:00:00Z", trouble_reason: "Damaged box" }));
    expect(screen.queryByTestId("action-cancel-9")).toBeNull();
    expect(screen.getByText("Damaged box")).toBeTruthy();
  });

  it("offers only edit, shipping and purchase for an order not made from an invoice", () => {
    table(order("sourcing", { reservation_timing: null }));
    expect(shownOperations()).toEqual([]);
    expect(screen.getByRole("button", { name: tr("common.edit") })).toBeTruthy();
    expect(screen.getByTestId("open-shipping-9")).toBeTruthy();
    expect(screen.getByTestId("open-purchase-9")).toBeTruthy();
  });

  it("links the invoice number for those who can view invoices", () => {
    table(order("sourcing"));
    expect(screen.getByRole("link", { name: "INV-3" }).getAttribute("href")).toBe("/invoices/3");
  });
});

const onClose = vi.fn();
const action = (kind: OrderActionKind, patch: Partial<OrderAction> = {}) => render(
  <I18nextProvider i18n={instance}>
    <OrderActionModal action={{ kind, orderId: 9, orderNumber: "ORD-9", status: "sourcing", trackingNumber: null, ...patch }} onClose={onClose} />
  </I18nextProvider>,
);
const confirm = () => screen.getByTestId("action-confirm") as HTMLButtonElement;

describe("(i) confirm windows", () => {
  it.each([
    ["awaiting_payment", "cancelUnpaid"],
    ["sourcing", "cancelPaid"],
    ["trouble", "cancelPaid"],
  ])("cancel of a %s order says %s", (status, key) => {
    action("cancel", { status });
    expect(screen.getByText(tr(`orders.actions.${key}`))).toBeTruthy();
  });

  it("sends cancel only once when pressed twice", async () => {
    let release: () => void = () => {};
    mock.post.mockReturnValue(new Promise<void>((resolve) => { release = resolve; }));
    action("cancel");
    fireEvent.click(confirm());
    fireEvent.click(confirm());
    fireEvent.submit(confirm().closest("form")!);
    expect(confirm().disabled).toBe(true);
    release();
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1));
    expect(mock.post).toHaveBeenCalledExactlyOnceWith("/orders/9/cancel", {});
  });

  it("records a shipment with the existing tracking number, and not with an empty one", async () => {
    mock.post.mockResolvedValue({});
    action("ship", { trackingNumber: "TRK-1" });
    const input = screen.getByTestId("action-tracking") as HTMLInputElement;
    expect(input.value).toBe("TRK-1");
    fireEvent.change(input, { target: { value: "  " } });
    expect(confirm().disabled).toBe(true);
    fireEvent.change(input, { target: { value: "TRK-2" } });
    fireEvent.click(confirm());
    await waitFor(() => expect(mock.post).toHaveBeenCalledExactlyOnceWith("/orders/9/ship", { tracking_number: "TRK-2" }));
  });

  it("needs a reason for trouble, and keeps the window with the message on failure", async () => {
    mock.post.mockRejectedValue(new Error("Refused"));
    action("trouble");
    expect(confirm().disabled).toBe(true);
    fireEvent.change(screen.getByTestId("action-reason"), { target: { value: "Late" } });
    fireEvent.click(confirm());
    expect(await screen.findByText("Refused")).toBeTruthy();
    expect(mock.post).toHaveBeenCalledExactlyOnceWith("/orders/9/trouble", { reason: "Late" });
    expect(onClose).not.toHaveBeenCalled();
  });

  it.each([
    ["resolve", "/orders/9/trouble/resolve"],
    ["unconfirm", "/orders/9/purchase/unconfirm"],
  ] as const)("%s posts to %s", async (kind, path) => {
    mock.post.mockResolvedValue({});
    action(kind);
    fireEvent.click(confirm());
    await waitFor(() => expect(mock.post).toHaveBeenCalledExactlyOnceWith(path, {}));
  });
});
