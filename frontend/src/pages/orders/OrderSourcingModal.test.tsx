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
const response = (items = [item()], status = "sourcing", purchase_shipping: string | null = "0") =>
  ({ order_id: 9, status, items, warnings: [], purchase_shipping });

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
    if (url === "/suppliers/catalog") return [];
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
    expect(mock.post).toHaveBeenCalledExactlyOnceWith("/orders/9/purchase/confirm", { purchase_shipping: 0 });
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

  it("needs the purchase shipping fee, and accepts 0", async () => {
    view = response(undefined, "sourcing", null);
    open();
    const input = (await screen.findByTestId("sourcing-purchase-shipping")) as HTMLInputElement;
    expect(input.value).toBe("");
    expect(confirmButton().disabled).toBe(true);
    fireEvent.change(input, { target: { value: "0" } });
    await waitFor(() => expect(confirmButton().disabled).toBe(false));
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
    expect((screen.getByTestId("sourcing-qty-new-1") as HTMLInputElement).value).toBe("2");
    fireEvent.click(saveButton());
    await waitFor(() => expect(mock.put).toHaveBeenCalledExactlyOnceWith("/orders/9/items/11/allocations", { allocations: [{ id: 101, quantity: 1 }, { row_id: "r2", quantity: 2 }] }));
  });
});

const pick = async (button: HTMLElement, rowId: string) => {
  fireEvent.click(button);
  const select = (await screen.findByTestId("sourcing-candidates")) as HTMLSelectElement;
  await waitFor(() => expect(Array.from(select.options).some((o) => o.value === rowId)).toBe(true));
  fireEvent.change(select, { target: { value: rowId } });
};
const addButton = () => screen.getByRole("button", { name: tr("orders.sourcing.add") });
const reselectButtons = () => screen.getAllByRole("button", { name: tr("orders.sourcing.reselect") });
const quantities = () => screen.queryAllByTestId(/^sourcing-qty-/) as HTMLInputElement[];
const loads = () => mock.get.mock.calls.filter((c) => c[0] === "/orders/9/allocations").length;

describe("row identity", () => {
  it("keeps two rows apart after a row is reselected and the first candidate is added again", async () => {
    const fallback = mock.get.getMockImplementation()!;
    mock.get.mockImplementation(async (url: string) =>
      url === "/orders/9/items/11/candidates?per_page=200"
        ? { items: [candidate({}), candidate({ row_id: "r5", source_name: "Fifth Supplier" })] }
        : fallback(url),
    );
    view = response([item({ quantity: 5, allocations: [], allocated_qty: 0 })]);
    open();
    await pick(await screen.findByRole("button", { name: tr("orders.sourcing.add") }), "r2");
    await pick(reselectButtons()[0], "r5");
    await pick(addButton(), "r2");
    expect(quantities()).toHaveLength(2);
    const second = quantities()[1].value;
    fireEvent.change(quantities()[0], { target: { value: "4" } });
    expect(quantities().map((q) => q.value)).toEqual(["4", second]);
    fireEvent.click(screen.getAllByRole("button", { name: tr("orders.sourcing.remove") })[0]);
    expect(quantities().map((q) => q.value)).toEqual([second]);
  });

  it("reselects the supplier of the same row and keeps the quantity", async () => {
    open();
    await screen.findByTestId("sourcing-qty-saved-101");
    await pick(reselectButtons()[0], "r2");
    expect(screen.getByTestId("sourcing-source-saved-101").textContent).toContain("Other Supplier");
    expect((qty() as HTMLInputElement).value).toBe("3");
  });
});

describe("an order that another person already changed", () => {
  const details = ["order_status_changed", "order_allocation_confirmed", "order_status_not_allowed"];

  it.each(details)("save: %s drops the draft, shows the reason and reloads", async (detail) => {
    mock.put.mockRejectedValue(new ApiError(`Refused ${detail}`, 409, detail));
    open();
    fireEvent.change(await screen.findByTestId("sourcing-qty-saved-101"), { target: { value: "2" } });
    const before = loads();
    fireEvent.click(saveButton());
    expect(await screen.findByText(`Refused ${detail}`)).toBeTruthy();
    await waitFor(() => expect((qty() as HTMLInputElement).value).toBe("3"));
    expect(saveButton().disabled).toBe(true);
    expect(loads()).toBeGreaterThan(before);
  });

  it.each(details)("confirm: %s shows the reason and reloads", async (detail) => {
    mock.post.mockImplementation(async () => {
      view = response(undefined, "awaiting_shipping");
      throw new ApiError(`Refused ${detail}`, 409, detail);
    });
    open();
    await waitFor(() => expect(confirmButton().disabled).toBe(false));
    const before = loads();
    fireEvent.click(confirmButton());
    expect(await screen.findByText(`Refused ${detail}`)).toBeTruthy();
    await waitFor(() => expect(screen.queryByTestId("sourcing-confirm")).toBeNull());
    expect(loads()).toBeGreaterThan(before);
  });
});

describe("adding and saving", () => {
  it("sends a supplier entered by hand in the manual form", async () => {
    view = response([item({ allocations: [allocation({ quantity: 1, subtotal: 800 })] })]);
    mock.put.mockResolvedValue(response());
    open();
    fireEvent.click(await screen.findByRole("button", { name: tr("orders.sourcing.addManual") }));
    fireEvent.change(screen.getByLabelText(tr("orders.sourcing.manualName")), { target: { value: "Walk in" } });
    fireEvent.change(screen.getByTestId("sourcing-manual-cost"), { target: { value: "500" } });
    fireEvent.click(screen.getByTestId("sourcing-manual-add"));
    fireEvent.click(saveButton());
    await waitFor(() => expect(mock.put).toHaveBeenCalledExactlyOnceWith("/orders/9/items/11/allocations", {
      allocations: [{ id: 101, quantity: 1 }, { manual: { source_name: "Walk in" }, quantity: 2, unit_cost: 500 }],
    }));
  });

  it("sends one PUT when save is pressed twice, and does not close while sending", async () => {
    let release: (value: unknown) => void = () => {};
    mock.put.mockReturnValue(new Promise((resolve) => { release = resolve; }));
    open();
    fireEvent.change(await screen.findByTestId("sourcing-qty-saved-101"), { target: { value: "2" } });
    fireEvent.click(saveButton());
    fireEvent.click(saveButton());
    expect(mock.put).toHaveBeenCalledTimes(1);
    fireEvent.keyDown(document, { key: "Escape" });
    screen.getAllByRole("button", { name: tr("common.close") }).forEach((button) => fireEvent.click(button));
    fireEvent.click(document.querySelector(".comp-modal-overlay")!);
    expect(onClose).not.toHaveBeenCalled();
    expect(screen.queryByTestId("sourcing-discard")).toBeNull();
    release(view);
    await waitFor(() => expect(saveButton().getAttribute("aria-busy")).toBeNull());
    expect(mock.put).toHaveBeenCalledTimes(1);
  });

  it("refuses a decimal unit cost and sends the corrected whole number", async () => {
    mock.put.mockResolvedValue(view);
    open();
    const cost = await screen.findByTestId("sourcing-cost-saved-101");
    fireEvent.change(cost, { target: { value: "1.5" } });
    expect(screen.getByText(tr("orders.sourcing.costInteger"))).toBeTruthy();
    expect(saveButton().disabled).toBe(true);
    fireEvent.change(cost, { target: { value: "1500" } });
    expect(screen.queryByText(tr("orders.sourcing.costInteger"))).toBeNull();
    expect(saveButton().disabled).toBe(false);
    fireEvent.click(saveButton());
    await waitFor(() => expect(mock.put).toHaveBeenCalledExactlyOnceWith("/orders/9/items/11/allocations", {
      allocations: [{ id: 101, quantity: 3, unit_cost: 1500 }],
    }));
  });

  it("cannot add a hand-entered supplier with a decimal unit cost", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: tr("orders.sourcing.addManual") }));
    fireEvent.change(screen.getByLabelText(tr("orders.sourcing.manualName")), { target: { value: "Walk in" } });
    fireEvent.change(screen.getByTestId("sourcing-manual-cost"), { target: { value: "1.5" } });
    expect(screen.getByText(tr("orders.sourcing.costInteger"))).toBeTruthy();
    expect((screen.getByTestId("sourcing-manual-add") as HTMLButtonElement).disabled).toBe(true);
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
