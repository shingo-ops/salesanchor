// invoice-order-link 便2-UI (c)(d)(e)(f)(h): 仕入れ中ページ
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createInstance } from "i18next";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { OrderSourcingModal } from "./OrderSourcingModal";
import en from "../../locales/en.json";
import { ApiError } from "../../lib/api";
import { queryClient } from "../../lib/query/apiQuery";

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn() }));
vi.mock("../../lib/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("../../lib/api")>()), api: mock }));

let instance = createInstance();
const tr = (key: string, values?: Record<string, unknown>) => String(instance.t(key, values));
let permissions: string[];
let view: ReturnType<typeof response>;

const allocation = (patch: Record<string, unknown> = {}) => ({
  id: 101, source_kind: "B_feed", supplier_id: 5, own_inventory_id: null, source_name: "Supplier Secret", quantity: 3,
  unit_cost: 800 as number | null, subtotal: 2400 as number | null, unit: "box", bundle_size: null, feed_row_id: "r1",
  feed_posted_at: null, reserved_qty: 0, shipped_qty: 0, confirmed_at: null, short_qty: 0, ...patch,
});
const item = (patch: Record<string, unknown> = {}) => ({
  order_item_id: 11, product_id: 1, product_name: "Box A", condition: "Sealed", unit: "box", bundle_size: null,
  quantity: 3, unit_price: "1000", currency: "JPY", exchange_rate: null, billed_jpy: 3000 as number | null,
  allocations: [allocation()], cost_jpy: 2400 as number | null, profit_jpy: 600 as number | null, allocated_qty: 3,
  ...patch,
});
const response = (items = [item()], status = "sourcing") => ({ order_id: 9, status, items, warnings: [] });

const candidate = (patch: Record<string, unknown>) => ({
  row_id: "r2", source_kind: "B_feed", supplier_id: 6, own_inventory_id: null, source_name: "Other Supplier",
  quantity: 10, unit_price: 700, product_id: 1, product_name: "Box A", name_en: null, mark: null, work_code: null,
  condition: "Sealed", unit: "box", bundle_size: null, box_weight_kg: null, case_weight_kg: null, ...patch,
});

const onClose = vi.fn();
const open = () => render(
  <I18nextProvider i18n={instance}>
    <OrderSourcingModal orderId={9} orderNumber="ORD-9" onClose={onClose} />
  </I18nextProvider>,
);
const confirmButton = () => screen.getByTestId("sourcing-confirm") as HTMLButtonElement;
const saveButton = () => screen.getByTestId("sourcing-save") as HTMLButtonElement;
const qty = (id: number | string = 101) => screen.getByTestId(`sourcing-qty-saved-${id}`);

beforeEach(async () => {
  vi.resetAllMocks();
  instance = createInstance();
  await instance.init({ lng: "en", resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  permissions = ["orders.confirm_purchase", "orders.view_cost"];
  view = response();
  mock.get.mockImplementation(async (url: string) => {
    if (url === "/me/permissions") return { permissions };
    if (url === "/orders/9/allocations") return view;
    if (url === "/orders/9/items/11/candidates?per_page=200") {
      return {
        items: [
          candidate({}),
          candidate({ row_id: "r3", source_name: "Bundle Supplier", bundle_size: 40 }),
          candidate({ row_id: "r4", source_name: "Case Supplier", unit: "case" }),
        ],
      };
    }
    throw new Error(`Unexpected GET ${url}`);
  });
});
afterEach(() => { cleanup(); queryClient.clear(); });

describe("(c) estimated profit mark", () => {
  it.each([
    [600, "plus", "\u25B2"],
    [-300, "minus", "\u25BC"],
    [0, "zero", ""],
  ])("%s is shown as %s", async (profit, sign, mark) => {
    view = response([item({ profit_jpy: profit })]);
    open();
    const cell = await screen.findByTestId("sourcing-profit");
    await waitFor(() => expect(cell.querySelector(`.order-sourcing__profit--${sign}`)).not.toBeNull());
    if (mark) expect(cell.textContent).toContain(mark);
    else expect(cell.textContent).not.toMatch(/[\u25B2\u25BC]/);
  });

  it("shows that JPY amounts cannot be calculated, and asks for unit costs", async () => {
    view = response([item({ billed_jpy: null, profit_jpy: null })]);
    open();
    expect((await screen.findByTestId("sourcing-billed")).textContent).toBe(tr("orders.sourcing.cannotCalculate"));
    cleanup();
    queryClient.clear();
    view = response([item({ allocations: [allocation({ unit_cost: null, subtotal: null })], cost_jpy: null, profit_jpy: null })]);
    open();
    await waitFor(() => expect(screen.getByTestId("sourcing-profit").textContent).toBe(tr("orders.sourcing.enterCost")));
  });
});

describe("(d) the confirm button", () => {
  it("is enabled only when quantities match, costs are filled and nothing is unsaved", async () => {
    mock.post.mockImplementation(async () => {
      view = response(undefined, "awaiting_shipping");
      return { ...view, warnings: [{ product_name: "Box A", short_qty: 2 }] };
    });
    open();
    await waitFor(() => expect(confirmButton().disabled).toBe(false));
    fireEvent.click(confirmButton());
    await screen.findByText(tr("orders.sourcing.warning", { product: "Box A", count: 2 }));
    expect(mock.post).toHaveBeenCalledExactlyOnceWith("/orders/9/purchase/confirm", {});
    expect(screen.queryByTestId("sourcing-confirm")).toBeNull();
    expect(screen.queryByTestId("sourcing-qty-saved-101")).toBeNull();
  });

  it.each([
    ["short", [allocation({ quantity: 2 })]],
    ["over", [allocation({ quantity: 4 })]],
    ["cost empty", [allocation({ unit_cost: null, subtotal: null })]],
  ])("is disabled when %s", async (_name, allocations) => {
    view = response([item({ allocations })]);
    open();
    await screen.findByTestId("sourcing-problems");
    expect(confirmButton().disabled).toBe(true);
  });

  it("is disabled while there is an unsaved change", async () => {
    open();
    await waitFor(() => expect(confirmButton().disabled).toBe(false));
    fireEvent.change(screen.getByTestId("sourcing-cost-saved-101"), { target: { value: "900" } });
    expect(confirmButton().disabled).toBe(true);
    expect(screen.getByText(tr("orders.sourcing.unsaved"))).toBeTruthy();
  });

  it("is not offered while the order awaits payment, but sources can be saved", async () => {
    view = response(undefined, "awaiting_payment");
    open();
    await screen.findByTestId("sourcing-save");
    expect(screen.queryByTestId("sourcing-confirm")).toBeNull();
  });

  it("asks inside the window before closing with unsaved changes", async () => {
    open();
    fireEvent.change(await screen.findByTestId("sourcing-qty-saved-101"), { target: { value: "2" } });
    fireEvent.click(screen.getAllByRole("button", { name: tr("common.close") })[0]);
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId("sourcing-discard"));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});

describe("(e) without the cost permission", () => {
  it("shows no cost, subtotal or profit, not even as 0, and sends no unit_cost", async () => {
    permissions = ["orders.confirm_purchase"];
    view = response([item({ allocations: [allocation({ unit_cost: null, subtotal: null })], cost_jpy: null, profit_jpy: null })]);
    mock.put.mockResolvedValue(view);
    open();
    fireEvent.change(await screen.findByTestId("sourcing-qty-saved-101"), { target: { value: "2" } });
    const dialog = screen.getByRole("dialog");
    for (const key of ["unitCost", "subtotal", "profit", "profitNote", "enterCost"]) {
      expect(within(dialog).queryByText(tr(`orders.sourcing.${key}`))).toBeNull();
    }
    expect(screen.queryByTestId("sourcing-profit")).toBeNull();
    expect(screen.queryByTestId("sourcing-cost-saved-101")).toBeNull();
    expect(screen.queryByTestId("sourcing-subtotal-saved-101")).toBeNull();
    expect(within(dialog).queryByText(/¥0/)).toBeNull();
    fireEvent.click(saveButton());
    await waitFor(() => expect(mock.put).toHaveBeenCalledExactlyOnceWith("/orders/9/items/11/allocations", { allocations: [{ id: 101, quantity: 2 }] }));
  });
});

describe("(f) a company that hides supplier names", () => {
  it("shows numbered suppliers for saved rows", async () => {
    view = response([item({ allocations: [allocation({ source_name: null, supplier_id: null, feed_row_id: null })] })]);
    open();
    expect((await screen.findByTestId("sourcing-source-saved-101")).textContent).toBe(tr("itemSources.numbered", { n: 1 }));
    expect(screen.queryByText("Supplier Secret")).toBeNull();
  });
});

describe("choosing a source", () => {
  it("offers only compatible candidates, fills the missing quantity and sends row_id without unit_cost", async () => {
    view = response([item({ allocations: [allocation({ quantity: 1, subtotal: 800 })] })]);
    mock.put.mockResolvedValue(response());
    open();
    fireEvent.click(await screen.findByRole("button", { name: tr("orders.sourcing.add") }));
    const select = (await screen.findByTestId("sourcing-candidates")) as HTMLSelectElement;
    await waitFor(() => expect(select.options.length).toBe(4));
    expect(Array.from(select.options).slice(1).map((o) => o.disabled)).toEqual([false, true, true]);
    expect(select.options[2].textContent).toContain(tr("orders.sourcing.otherBundle"));
    expect(select.options[3].textContent).toContain(tr("orders.sourcing.otherUnit"));
    fireEvent.change(select, { target: { value: "r2" } });
    expect((screen.getByTestId("sourcing-qty-row-r2") as HTMLInputElement).value).toBe("2");
    fireEvent.click(saveButton());
    await waitFor(() => expect(mock.put).toHaveBeenCalledExactlyOnceWith("/orders/9/items/11/allocations", { allocations: [{ id: 101, quantity: 1 }, { row_id: "r2", quantity: 2 }] }));
  });
});

describe("(h) a refused save", () => {
  it("keeps the first product saved, shows the reason on the second and does not send the third", async () => {
    const items = [1, 2, 3].map((n) => item({ order_item_id: n, product_name: `Box ${n}`, allocations: [allocation({ id: 100 + n })] }));
    view = response(items);
    mock.put.mockImplementation(async (url: string) => {
      if (url === "/orders/9/items/1/allocations") {
        view = response([item({ order_item_id: 1, product_name: "Box 1", allocations: [allocation({ id: 101, quantity: 2 })] }), items[1], items[2]]);
        return view;
      }
      throw new ApiError("Refused for the second product", 409, "item_source_quantity_over");
    });
    open();
    for (const n of [101, 102, 103]) fireEvent.change(await screen.findByTestId(`sourcing-qty-saved-${n}`), { target: { value: "2" } });
    fireEvent.click(saveButton());
    const second = screen.getByTestId("sourcing-item-2");
    expect(await within(second).findByText("Refused for the second product")).toBeTruthy();
    expect(mock.put).toHaveBeenCalledTimes(2);
    await waitFor(() => expect((qty(101) as HTMLInputElement).value).toBe("2"));
    expect(saveButton().disabled).toBe(false);
  });
});
