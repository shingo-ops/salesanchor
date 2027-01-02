// order-returns 便4a-UI (d)〜(q): 返品の検品の窓
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createInstance } from "i18next";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { OrderReturnsModal } from "./OrderReturnsModal";
import { OrdersTable } from "./OrdersTable";
import type { OrderListItem } from "./orders.types";
import type { PreviewLine, ReturnAllocation, ReturnLineInput, ReturnRecord, ReturnsView } from "./orderReturns";
import { PREVIEW_DELAY_MS } from "./useOrderReturns";
import en from "../../locales/en.json";
import { ApiError } from "../../lib/api";
import { queryClient } from "../../lib/query/apiQuery";

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("../../lib/api")>()), api: mock }));

let instance = createInstance();
const tr = (key: string, values?: Record<string, unknown>) => String(instance.t(key, values));
let permissions: string[];
let view: ReturnsView;
let previewPatch: Partial<PreviewLine>;

const allocation = (patch: Partial<ReturnAllocation> = {}): ReturnAllocation => ({
  allocation_id: 101, order_item_id: 11, product_id: 1, product_name: "Box A", condition: "Sealed box", unit: "Box",
  bundle_size: null, quantity: 3, total_pieces: 3, remaining_pieces: 3, unit_cost: 800, source_kind: "B_feed",
  supplier_id: 5, supplier_name: "Supplier Secret",needs_unit: false, needs_product: false, returns: [], ...patch,
});
const response = (allocations = [allocation()], seen = 0): ReturnsView => ({
  order_id: 9, status: "trouble", seen_count: seen, condition_options: ["Sealed box", "Case"],
  unit_options: [{ value: "Box", label: "Box" }], allocations,
});
const record = (patch: Partial<ReturnRecord> = {}): ReturnRecord => ({
  id: 501, disposition: "as_is", quantity: 1, is_loose: false, restock_condition: "Sealed box",
  restock_own_inventory_id: 70, inspected_at: "2027-01-02T03:00:00Z", voided_at: null, note: null, ...patch,
});
const previewOf = (body: { lines: ReturnLineInput[] }) => ({
  lines: body.lines.map((line): PreviewLine => ({
    allocation_id: line.allocation_id, disposition: line.disposition!, is_loose: line.is_loose ?? false,
    target: line.disposition === "discard" ? "none" : "existing", own_inventory_id: 70, status: "active",
    condition: "Sealed box", unit: "Box", bundle_size: null, unit_cost: 800, current_unit_price: "800.00",
    new_unit_price: "800.00", add_quantity: line.quantity ?? 0, ...previewPatch,
  })),
});

const onClose = vi.fn();
const open = () => render(
  <I18nextProvider i18n={instance}>
    <OrderReturnsModal orderId={9} orderNumber="ORD-9" onClose={onClose} />
  </I18nextProvider>,
);

const saveButton = () => screen.getByTestId("returns-save") as HTMLButtonElement;
const lineOf = (key = "101-0") => within(screen.getByTestId(`returns-line-${key}`));
const field = (name: string, key = "101-0") =>
  lineOf(key).getByLabelText(tr(`orders.returns.${name}`)) as HTMLInputElement;
const change = (name: string, value: string, key = "101-0") =>
  fireEvent.change(field(name, key), { target: { value } });
const fill = (quantity = "1", key = "101-0", result = "as_is") => {
  change("result", result, key);
  change("quantity", quantity, key);
};
const opened = () => screen.findByTestId("returns-line-101-0");
const previews = () => mock.post.mock.calls.filter((c) => String(c[0]).endsWith("/preview"));
const writes = () => mock.post.mock.calls.filter((c) => !String(c[0]).endsWith("/preview"));
const loads = () => mock.get.mock.calls.filter((c) => c[0] === "/orders/9/returns").length;
const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, PREVIEW_DELAY_MS + 100)));
const savable = () => waitFor(() => expect(saveButton().disabled).toBe(false));

/** 保存と取り消しだけを差し替える（試し見は返事を返し続ける） */
const onWrite = (write: () => Promise<unknown>) =>
  mock.post.mockImplementation((url: string, body: { lines: ReturnLineInput[] }) =>
    url.endsWith("/preview") ? Promise.resolve(previewOf(body)) : write());

beforeEach(async () => {
  vi.resetAllMocks();
  instance = createInstance();
  await instance.init({ lng: "en", resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  permissions = ["orders.update"];
  previewPatch = {};
  view = response();
  mock.get.mockImplementation(async (url: string) => {
    if (url === "/me/permissions") return { permissions };
    if (url === "/orders/9/returns") return view;
    if (url.startsWith("/products?search=")) return [{ id: 7, name_ja: "Fake Item JA", name_en: "Fake Item", product_code: "P7" }];
    throw new Error(`Unexpected GET ${url}`);
  });
  onWrite(async () => view);
});
afterEach(() => { cleanup(); queryClient.clear(); vi.restoreAllMocks(); });

describe("(d) the entry button", () => {
  const table = (patch: Partial<OrderListItem>) => render(
    <I18nextProvider i18n={instance}>
      <MemoryRouter>
        <OrdersTable
          orders={[{ id: 9, order_number: "ORD-9", status: "trouble", reservation_timing: "on_payment", shipped_at: "2027-01-01T00:00:00Z", created_at: "2027-01-01T00:00:00Z", total_amount: null, currency: null, ...patch } as OrderListItem]}
          actions={{ openShipping: vi.fn(), openPurchase: vi.fn(), openSourcing: vi.fn(), openReturns: vi.fn(), openAction: vi.fn() }}
          STATUS_LABELS={{}}
          handleEdit={vi.fn()}
        />
      </MemoryRouter>
    </I18nextProvider>,
  );

  it("is shown on a shipped order in trouble", async () => {
    table({});
    expect(await screen.findByTestId("open-returns-9")).toBeTruthy();
  });

  it.each<[string, Partial<OrderListItem>, string[]]>([
    ["unshipped trouble", { shipped_at: null }, ["orders.update"]],
    ["shipped but completed", { status: "completed" }, ["orders.update"]],
    ["without the update permission", {}, ["orders.confirm_purchase"]],
  ])("is not shown: %s", async (_name, patch, granted) => {
    permissions = granted;
    table(patch);
    // 権限が届いてから確かめる
    await waitFor(() => expect(mock.get).toHaveBeenCalledWith("/me/permissions"));
    await act(() => new Promise<void>((resolve) => setTimeout(resolve, 20)));
    expect(screen.getByTestId("open-shipping-9")).toBeTruthy();
    expect(screen.queryByTestId("open-returns-9")).toBeNull();
  });
});

describe("(e) just opened", () => {
  it("has nothing chosen, cannot save and asks for no preview", async () => {
    view = response([allocation({ bundle_size: 2, needs_unit: true })]);
    open();
    await opened();
    const selects = screen.getByRole("dialog").querySelectorAll("select");
    expect(selects.length).toBeGreaterThan(0);
    selects.forEach((select) => expect(select.value).toBe(""));
    expect(field("quantity").value).toBe("");
    expect(saveButton().disabled).toBe(true);
    await settle();
    expect(previews()).toHaveLength(0);
  });
});

describe("(f) the preview waits until typing stops", () => {
  it("is asked once for a filled line, and once more after a run of changes", async () => {
    view = response([allocation({ quantity: 30, total_pieces: 30, remaining_pieces: 30 })]);
    open();
    await opened();
    fill("1");
    await savable();
    expect(previews()).toHaveLength(1);
    for (const value of ["2", "3", "4"]) change("quantity", value);
    await settle();
    expect(previews()).toHaveLength(2);
    expect((previews()[1][1] as { lines: ReturnLineInput[] }).lines[0].quantity).toBe(4);
  });
});

describe("(g) a late answer", () => {
  it("does not replace the answer to the newer input", async () => {
    const resolvers: (() => void)[] = [];
    mock.post.mockImplementation((_url: string, body: { lines: ReturnLineInput[] }) =>
      new Promise((resolve) => { resolvers.push(() => resolve(previewOf(body))); }));
    open();
    await opened();
    fill("1");
    await waitFor(() => expect(resolvers).toHaveLength(1));
    change("quantity", "2");
    await waitFor(() => expect(resolvers).toHaveLength(2));
    await act(async () => resolvers[1]());
    await act(async () => resolvers[0]());
    expect(screen.getByTestId("returns-preview-101-0").textContent).toContain(tr("orders.returns.previewAdd", { count: 2 }));
    expect(saveButton().disabled).toBe(false);
  });
});

describe("(h) no save without a preview of the current input", () => {
  it("stays disabled when the preview fails", async () => {
    mock.post.mockRejectedValue(new ApiError("Preview refused", 422, "order_return_unit_required"));
    open();
    await opened();
    fill("1");
    expect(await screen.findByText("Preview refused")).toBeTruthy();
    expect(saveButton().disabled).toBe(true);
  });

  it("is disabled right after the input changes", async () => {
    open();
    await opened();
    fill("1");
    await savable();
    change("quantity", "2");
    expect(saveButton().disabled).toBe(true);
    expect(screen.queryByTestId("returns-preview-101-0")).toBeNull();
  });
});

describe("(i) one allocation split into two results", () => {
  it("is sent as two lines in one POST with the count that was read", async () => {
    view = response([allocation()], 4);
    open();
    await opened();
    fireEvent.click(screen.getByRole("button", { name: tr("orders.returns.split") }));
    fill("2", "101-0");
    fill("1", "101-1", "discard");
    await savable();
    fireEvent.click(saveButton());
    await screen.findByText(tr("orders.returns.saved"));
    expect(writes()).toHaveLength(1);
    const empty = { is_loose: null, restock_condition: null, restock_unit: null, restock_product_id: null, note: null };
    expect(writes()[0]).toEqual(["/orders/9/returns", {
      seen_count: 4,
      lines: [
        { ...empty, allocation_id: 101, disposition: "as_is", quantity: 2 },
        { ...empty, allocation_id: 101, disposition: "discard", quantity: 1 },
      ],
    }]);
  });
});

describe("(j) bundles", () => {
  it("shows how to return only for bundles of two or more, and needs the choice", async () => {
    view = response([
      allocation({ bundle_size: 2, total_pieces: 6, remaining_pieces: 6 }),
      allocation({ allocation_id: 102, product_name: "Box B" }),
    ]);
    open();
    await opened();
    expect(lineOf("102-0").queryByLabelText(tr("orders.returns.method"))).toBeNull();
    fill("1");
    await settle();
    expect(previews()).toHaveLength(0);
    expect(saveButton().disabled).toBe(true);
    change("method", "bundle");
    await savable();
  });
});

describe("(k) a line without a product", () => {
  it("offers only 'do not return' until a product is chosen", async () => {
    view = response([allocation({ product_id: null, needs_product: true })]);
    open();
    await opened();
    const choices = () => Array.from((field("result") as unknown as HTMLSelectElement).options).map((o) => o.value);
    expect(choices()).toEqual(["", "discard"]);
    const product = lineOf().getByRole("combobox", { name: tr("ownInventory.col.product") });
    fireEvent.focus(product);
    fireEvent.change(product, { target: { value: "Fake" } });
    fireEvent.click(await screen.findByRole("option", { name: "Fake Item (P7)" }));
    expect(choices()).toEqual(["", "as_is", "changed_condition", "discard"]);
    change("result", "as_is");
    // 商品を外したら、結果は未選択へ戻る
    fireEvent.focus(product);
    fireEvent.change(product, { target: { value: "x" } });
    expect((field("result") as HTMLInputElement).value).toBe("");
    expect(choices()).toEqual(["", "discard"]);
  });
});

describe("(l) notices in the preview", () => {
  it("shows stopped stock and two different unit prices", async () => {
    previewPatch = { status: "inactive", current_unit_price: "555.00", new_unit_price: "700.00" };
    open();
    await opened();
    fill("1");
    await savable();
    expect(screen.getByText(tr("orders.returns.inactive"))).toBeTruthy();
    expect(screen.getByText(tr("orders.returns.priceKeeps"))).toBeTruthy();
    expect(screen.getByText(tr("orders.returns.priceCurrent", { price: "¥555" }))).toBeTruthy();
    expect(screen.getByText(tr("orders.returns.priceNew", { price: "¥700" }))).toBeTruthy();
  });

  it("shows no price notice when the prices are empty", async () => {
    previewPatch = { current_unit_price: null, new_unit_price: null };
    open();
    await opened();
    fill("1");
    await savable();
    expect(screen.queryByText(tr("orders.returns.priceKeeps"))).toBeNull();
    expect(screen.queryByText(tr("orders.returns.inactive"))).toBeNull();
  });
});

describe("(m) without the cost", () => {
  it("shows the paid heading only when there is a value", async () => {
    open();
    await opened();
    expect(screen.getByText(tr("orders.returns.paid"))).toBeTruthy();
    cleanup();
    queryClient.clear();
    view = response([allocation({ unit_cost: null })]);
    open();
    await opened();
    expect(screen.queryByText(tr("orders.returns.paid"))).toBeNull();
  });
});

describe("(n) while sending", () => {
  it("sends one POST for two presses and does not close", async () => {
    let release: (value: unknown) => void = () => {};
    onWrite(() => new Promise((resolve) => { release = resolve; }));
    open();
    await opened();
    fill("1");
    await savable();
    // 描き直しを挟まずに2回押す（ボタンの disabled ではなく鍵を確かめる）
    act(() => { saveButton().click(); saveButton().click(); });
    expect(writes()).toHaveLength(1);
    fireEvent.keyDown(document, { key: "Escape" });
    screen.getAllByRole("button", { name: tr("common.close") }).forEach((button) => fireEvent.click(button));
    fireEvent.click(document.querySelector(".comp-modal-overlay")!);
    expect(onClose).not.toHaveBeenCalled();
    expect(field("quantity").disabled).toBe(true);
    await act(async () => release(view));
    expect(writes()).toHaveLength(1);
  });
});

describe("(o) a refused save", () => {
  it.each(["order_return_stale", "order_return_already_voided"])("%s drops the input, shows the reason and reloads", async (detail) => {
    onWrite(() => Promise.reject(new ApiError("Refused by another person", 409, detail)));
    open();
    await opened();
    fill("1");
    await savable();
    const before = loads();
    fireEvent.click(saveButton());
    expect(await screen.findByText("Refused by another person")).toBeTruthy();
    await waitFor(() => expect(field("quantity").value).toBe(""));
    expect((field("result") as HTMLInputElement).value).toBe("");
    expect(screen.queryByTestId("returns-preview-101-0")).toBeNull();
    expect(loads()).toBeGreaterThan(before);
  });

  it("keeps the input after another failure", async () => {
    onWrite(() => Promise.reject(new ApiError("Too many", 409, "order_return_over")));
    open();
    await opened();
    fill("1");
    await savable();
    const before = loads();
    fireEvent.click(saveButton());
    expect((await screen.findByRole("alert")).textContent).toBe("Too many");
    expect(field("quantity").value).toBe("1");
    expect(loads()).toBe(before);
  });
});

describe("(p) cancelling an inspection", () => {
  it("posts only after the confirmation, and a cancelled record has no button", async () => {
    view = response([allocation({ returns: [record(), record({ id: 502, voided_at: "2027-01-02T04:00:00Z" })] })], 2);
    open();
    await opened();
    const cancelled = within(screen.getByTestId("returns-record-502"));
    expect(cancelled.getByText(tr("orders.returns.voided"))).toBeTruthy();
    expect(cancelled.queryByRole("button")).toBeNull();
    const live = within(screen.getByTestId("returns-record-501"));
    fireEvent.click(live.getByRole("button", { name: tr("orders.returns.voidStart") }));
    expect(live.getByText(tr("orders.returns.voidMessage"))).toBeTruthy();
    expect(writes()).toHaveLength(0);
    fireEvent.click(live.getByRole("button", { name: tr("orders.returns.voidConfirm") }));
    await screen.findByText(tr("orders.returns.voidDone"));
    expect(writes().map((c) => c[0])).toEqual(["/orders/9/returns/501/void"]);
  });
});

describe("(q) after a save", () => {
  it("reloads both the orders and the own inventory", async () => {
    open();
    await opened();
    fill("1");
    await savable();
    const spy = vi.spyOn(queryClient, "invalidateQueries");
    fireEvent.click(saveButton());
    await screen.findByText(tr("orders.returns.saved"));
    const heads = spy.mock.calls.map((c) => (c[0]?.queryKey as unknown[])[2]);
    expect(heads).toEqual(expect.arrayContaining(["orders", "own-inventory"]));
    await waitFor(() => expect(field("quantity").value).toBe(""));
  });
});

describe("the source of each allocation", () => {
  const sourceOf = (id: number) => within(screen.getByTestId(`returns-allocation-${id}`))
    .getByText(tr("orders.sourcing.source")).nextElementSibling?.textContent;
  const hidden = { supplier_id: null, supplier_name: null };
  const numbered = (n: number) => tr("itemSources.numbered", { n });

  it("(r1) numbers a supplier whose name and id are hidden", async () => {
    view = response([allocation(hidden)]);
    open();
    await opened();
    expect(sourceOf(101)).toBe(numbered(1));
    expect(screen.queryByText(tr("inventory.ownInventory"))).toBeNull();
  });

  it("(r2) shows own stock as own stock", async () => {
    view = response([allocation({ ...hidden, source_kind: "A_own" })]);
    open();
    await opened();
    expect(sourceOf(101)).toBe(tr("inventory.ownInventory"));
  });

  it("(r3) shows the supplier name when there is one", async () => {
    open();
    await opened();
    expect(sourceOf(101)).toBe("Supplier Secret");
  });

  it("(r4) counts only suppliers, starting again on each order item", async () => {
    view = response([
      allocation({ ...hidden, source_kind: "A_own" }),
      allocation({ ...hidden, allocation_id: 102 }),
      allocation({ ...hidden, allocation_id: 103 }),
      allocation({ ...hidden, allocation_id: 104, order_item_id: 12, product_name: "Box B" }),
    ]);
    open();
    await opened();
    expect([101, 102, 103, 104].map(sourceOf))
      .toEqual([tr("inventory.ownInventory"), numbered(1), numbered(2), numbered(1)]);
  });
});

describe("reading", () => {
  it("shows the failure and reads again on request", async () => {
    mock.get.mockRejectedValueOnce(new ApiError("Cannot read", 500, null));
    open();
    expect(await screen.findByText("Cannot read")).toBeTruthy();
    expect(screen.queryByTestId("returns-line-101-0")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: tr("orders.returns.reload") }));
    await opened();
  });
});
