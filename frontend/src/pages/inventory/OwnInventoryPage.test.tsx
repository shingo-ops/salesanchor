import type { ReactNode } from "react";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../../App";
import { usePermissions } from "../../hooks/usePermissions";
import i18n from "../../i18n";
import { api, ApiError } from "../../lib/api";
import { queryClient } from "../../lib/query/apiQuery";
import OwnInventoryPage from "./OwnInventoryPage";

// (2) は本物の App の道を通す。外側の囲いは素通しにして、通信と権限だけを差し替える
vi.mock("../../contexts/AuthContext", () => ({
  AuthProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
  useAuth: () => ({ user: { uid: "uid-A" }, loading: false }),
}));
vi.mock("../../contexts/UiPrefsContext", async (importOriginal) => ({
  ...(await importOriginal<object>()),
  UiPrefsProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}));
vi.mock("../../contexts/LocaleContext", async (importOriginal) => ({
  ...(await importOriginal<object>()),
  LocaleProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}));
vi.mock("../../contexts/ThemeContext", async (importOriginal) => ({
  ...(await importOriginal<object>()),
  ThemeProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}));
vi.mock("../../lib/query/QueryAuthSync", () => ({ QueryAuthSync: () => null }));
vi.mock("../../components/Toaster", () => ({ Toaster: () => null, default: () => null }));
vi.mock("../../components/AppUpdateNotice", () => ({ AppUpdateNotice: () => null, default: () => null }));
vi.mock("../../components/SecretaryChat", () => ({ SecretaryChat: () => null, default: () => null }));
vi.mock("../../components/ProtectedRoute", () => ({ default: ({ children }: { children: ReactNode }) => <>{children}</> }));
vi.mock("../../components/DesktopShell", async () => {
  const { Outlet } = await import("react-router-dom");
  return { default: () => <Outlet /> };
});
vi.mock("../../hooks/useIsMobile", () => ({ useIsMobile: () => false }));
vi.mock("../../hooks/usePermissions", () => ({ usePermissions: vi.fn() }));

const ALL = ["products.view", "products.create", "products.update", "products.delete"];

const mockPermissions = (granted: string[]) =>
  vi.mocked(usePermissions).mockReturnValue({
    loading: false,
    isTenantOwner: false,
    hasPermission: (key: string) => granted.includes(key),
    hasAny: (...keys: string[]) => keys.some((k) => granted.includes(k)),
  } as unknown as ReturnType<typeof usePermissions>);

// 見本名は ASCII（ADR-027: src 配下は日本語の文字列を直に書かない）。NAME-JA は name_ja の欄の印
const base = {
  tenant_id: 1, note_ja: null, note_en: null, antique_ledger_id: null, created_at: "", updated_at: "",
};
const rows = [
  {
    ...base, id: 5, product_id: 77, product_code: "P-077", product_name_ja: "NAME-JA Blue", product_name_en: "Blue Box",
    physical_qty: 10, reserved_qty: 3, available_qty: 7, unit_price: "1200.00", condition: "Cond A", status: "active",
    unit: "Box", bundle_size: 6, order_reserved_qty: 1, manual_reserved_qty: 2,
  },
  {
    ...base, id: 4, product_id: 78, product_code: "P-078", product_name_ja: "NAME-JA Red", product_name_en: null,
    physical_qty: 2, reserved_qty: 0, available_qty: 2, unit_price: null, condition: "Old Cond", status: "sold_out",
    unit: null, bundle_size: null, order_reserved_qty: 0, manual_reserved_qty: 0,
  },
];

const getSpy = () =>
  vi.spyOn(api, "get").mockImplementation(async (path: string) => {
    if (path === "/own-inventory/condition-options") return ["Cond A", "Cond B"] as never;
    if (path === "/own-inventory/unit-options") {
      return [{ value: "Box", label: "Box label" }, { value: "Case", label: "Case label" }] as never;
    }
    if (path.startsWith("/products?")) return [{ id: 90, name_ja: "NAME-JA Green", name_en: "Green Box", product_code: "P-090" }] as never;
    if (path.startsWith("/own-inventory?")) return rows as never;
    return [] as never;
  });

beforeEach(async () => {
  vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("Unexpected real network request"); }));
  await i18n.changeLanguage("en");
  mockPermissions(ALL);
});

afterEach(() => {
  cleanup();
  queryClient.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.pushState({}, "", "/");
});

const view = () =>
  render(
    <MemoryRouter>
      <OwnInventoryPage />
    </MemoryRouter>,
  );

const openRow = async (name = "Blue Box") => {
  fireEvent.click(await screen.findByText(name));
  return screen.getByRole("dialog", { name: "Edit stock item" });
};

const searchProduct = async () => {
  const input = screen.getByRole("combobox", { name: "Product" });
  fireEvent.focus(input);
  fireEvent.change(input, { target: { value: "green & box" } });
  await screen.findByRole("option", { name: "Green Box (P-090)" });
  return input;
};

/** 一覧（`/own-inventory?` で始まる GET）を取った回数 */
const listGets = (get: ReturnType<typeof getSpy>) =>
  get.mock.calls.filter(([path]) => String(path).startsWith("/own-inventory?")).length;

const createDialog = () => screen.getByRole("dialog", { name: "New stock item" });

const openCreate = async () => {
  fireEvent.click(await screen.findByRole("button", { name: "New" }));
  await within(createDialog()).findByRole("option", { name: "Cond A" });
};

const fill = (label: string, value: string, scope: HTMLElement = createDialog()) =>
  fireEvent.change(within(scope).getByLabelText(label), { target: { value } });

describe("OwnInventoryPage", () => {
  it("(2) redirects /own-inventory to the management center page", async () => {
    getSpy();
    window.history.pushState({}, "", "/own-inventory");
    render(<App />);
    expect(await screen.findByText("Blue Box")).toBeTruthy();
    expect(window.location.pathname).toBe("/management-center/own-inventory");
  });

  it("(3) lists the six items with the sales status, preferring the English name", async () => {
    getSpy();
    view();
    const row = (await screen.findByText("Blue Box")).closest("tr") as HTMLElement;
    for (const text of ["P-077", "Cond A", "10", "3", "7", "1,200", "Active", "6"]) {
      expect(within(row).getByText(text)).toBeTruthy();
    }
    expect(await within(row).findByText("Box label")).toBeTruthy();
    // 英語名が無い行は日本語名。単価・単位・セットの数が空の3つは "-"
    const second = screen.getByText("NAME-JA Red").closest("tr") as HTMLElement;
    expect(within(second).getByText("Sold out")).toBeTruthy();
    expect(within(second).getAllByText("-")).toHaveLength(3);
  });

  it("(3) shows the Japanese name in Japanese", async () => {
    await i18n.changeLanguage("ja");
    getSpy();
    view();
    expect(await screen.findByText("NAME-JA Blue")).toBeTruthy();
    expect(screen.queryByText("Blue Box")).toBeNull();
  });

  it("(3) sends the search on submit and goes back to page 1", async () => {
    const get = getSpy();
    view();
    await screen.findByText("Blue Box");
    fireEvent.change(screen.getByRole("textbox", { name: "Search" }), { target: { value: " box " } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(get).toHaveBeenCalledWith("/own-inventory?page=1&per_page=20&search=box"));
  });

  it("(4) searches a product, selects it and posts the right body once", async () => {
    const get = getSpy();
    const post = vi.spyOn(api, "post").mockResolvedValue({} as never);
    view();
    await openCreate();
    await searchProduct();
    expect(get).toHaveBeenCalledWith(`/products?search=${encodeURIComponent("green & box")}&per_page=20`);
    fireEvent.click(screen.getByRole("option", { name: "Green Box (P-090)" }));
    fill("Condition", "Cond B");
    await within(createDialog()).findByRole("option", { name: "Case label" });
    fill("Unit", "Case");
    fill("Set count", "3");
    fill("Physical Qty", "4");
    fill("Unit price (purchase cost)", "99.5");
    fill("Note (English)", "memo");
    const register = within(createDialog()).getByRole("button", { name: "Register" });
    const before = listGets(get);
    fireEvent.click(register);
    fireEvent.click(register);
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "New stock item" })).toBeNull());
    await waitFor(() => expect(listGets(get)).toBeGreaterThan(before));
    expect(post).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledWith("/own-inventory", {
      product_id: 90, physical_qty: 4, unit_price: "99.5", condition: "Cond B", status: "active",
      unit: "Case", bundle_size: 3, note_ja: null, note_en: "memo",
    });
  });

  it("(4) does not post a set count below 2", async () => {
    getSpy();
    const post = vi.spyOn(api, "post").mockResolvedValue({} as never);
    view();
    await openCreate();
    await searchProduct();
    fireEvent.click(screen.getByRole("option", { name: "Green Box (P-090)" }));
    fill("Condition", "Cond A");
    fill("Set count", "1");
    fireEvent.click(within(createDialog()).getByRole("button", { name: "Register" }));
    expect(screen.getByText("Enter a whole number of 2 or more, or leave it blank")).toBeTruthy();
    expect(post).not.toHaveBeenCalled();
  });

  it("(5) sends null when the unit and set count are cleared", async () => {
    getSpy();
    const patch = vi.spyOn(api, "patch").mockResolvedValue({} as never);
    view();
    const drawer = await openRow();
    await within(drawer).findByRole("option", { name: "Box label" });
    fill("Unit", "", drawer);
    fill("Set count", "", drawer);
    fireEvent.click(within(drawer).getByRole("button", { name: "Update" }));
    await waitFor(() => expect(patch).toHaveBeenCalledTimes(1));
    expect(patch).toHaveBeenCalledWith("/own-inventory/5", { unit: null, bundle_size: null });
  });

  it("(4) does not post without a selected product", async () => {
    getSpy();
    const post = vi.spyOn(api, "post").mockResolvedValue({} as never);
    view();
    await openCreate();
    fill("Condition", "Cond A");
    fireEvent.click(within(createDialog()).getByRole("button", { name: "Register" }));
    expect(screen.getByText("Select a product")).toBeTruthy();
    expect(post).not.toHaveBeenCalled();
  });

  it("(4) drops the selected product once another name is typed", async () => {
    getSpy();
    const post = vi.spyOn(api, "post").mockResolvedValue({} as never);
    view();
    await openCreate();
    const input = await searchProduct();
    fireEvent.click(screen.getByRole("option", { name: "Green Box (P-090)" }));
    fill("Condition", "Cond A");
    fireEvent.focus(input);
    fireEvent.change(input, { target: { value: "another" } });
    fireEvent.click(within(createDialog()).getByRole("button", { name: "Register" }));
    expect(post).toHaveBeenCalledTimes(0);
    expect(screen.getByText("Select a product")).toBeTruthy();
  });

  it("(5) patches only the changed field and sends an empty price as null", async () => {
    const get = getSpy();
    const patch = vi.spyOn(api, "patch").mockResolvedValue({} as never);
    view();
    const drawer = await openRow();
    fill("Unit price (purchase cost)", "", drawer);
    const before = listGets(get);
    fireEvent.click(within(drawer).getByRole("button", { name: "Update" }));
    await waitFor(() => expect(patch).toHaveBeenCalledTimes(1));
    expect(patch).toHaveBeenCalledWith("/own-inventory/5", { unit_price: null });
    await waitFor(() => expect(listGets(get)).toBeGreaterThan(before));
  });

  it("(5) patches only the stock qty and the sales status, with the qty as a number", async () => {
    getSpy();
    const patch = vi.spyOn(api, "patch").mockResolvedValue({} as never);
    view();
    const drawer = await openRow();
    fill("Physical Qty", "12", drawer);
    fill("Sales Status", "inactive", drawer);
    fireEvent.click(within(drawer).getByRole("button", { name: "Update" }));
    await waitFor(() => expect(patch).toHaveBeenCalledTimes(1));
    expect(patch).toHaveBeenCalledWith("/own-inventory/5", {
      physical_qty: 12, status: "inactive", expected_physical_qty: 10,
    });
  });

  it("(5) keeps the drawer and reloads the list when the stock qty changed meanwhile", async () => {
    const message = i18n.t("apiError.ownInventoryQtyChanged");
    const get = getSpy();
    const patch = vi.spyOn(api, "patch").mockRejectedValue(new ApiError(message, 409, "own_inventory_qty_changed"));
    view();
    const drawer = await openRow();
    fill("Physical Qty", "12", drawer);
    const before = listGets(get);
    const update = within(drawer).getByRole("button", { name: "Update" });
    fireEvent.click(update);
    expect(await within(drawer).findByText(message)).toBeTruthy();
    await waitFor(() => expect(listGets(get)).toBeGreaterThan(before));
    expect((within(drawer).getByLabelText("Physical Qty") as HTMLInputElement).value).toBe("12");
    await waitFor(() => expect((update as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(update);
    await waitFor(() => expect(patch).toHaveBeenCalledTimes(2));
    expect(patch).toHaveBeenLastCalledWith("/own-inventory/5", { physical_qty: 12, expected_physical_qty: 10 });
  });

  it("(6) disables reserve, release and ship while the edit is not saved", async () => {
    getSpy();
    view();
    const drawer = await openRow();
    const actions = () =>
      ["Reserve", "Release", "Ship"].map(
        (name) => (within(drawer).getByRole("button", { name }) as HTMLButtonElement).disabled,
      );
    const hint = "Save your changes first to reserve, release, or ship.";
    expect(actions()).toEqual([false, false, false]);
    expect(within(drawer).queryByText(hint)).toBeNull();
    fill("Unit price (purchase cost)", "1300", drawer);
    expect(actions()).toEqual([true, true, true]);
    expect(within(drawer).getByText(hint)).toBeTruthy();
    fill("Unit price (purchase cost)", "1200", drawer);
    expect(actions()).toEqual([false, false, false]);
    expect(within(drawer).queryByText(hint)).toBeNull();
  });

  it("(5) sends nothing when nothing changed, and keeps a saved condition that left the list", async () => {
    getSpy();
    const patch = vi.spyOn(api, "patch").mockResolvedValue({} as never);
    view();
    const drawer = await openRow("NAME-JA Red");
    await within(drawer).findByRole("option", { name: "Cond A" });
    expect((within(drawer).getByLabelText("Condition") as HTMLSelectElement).value).toBe("Old Cond");
    fireEvent.click(within(drawer).getByRole("button", { name: "Update" }));
    expect(patch).not.toHaveBeenCalled();
  });

  it.each(["Reserve", "Release", "Ship"])("(6) %s calls its endpoint once and closes the drawer", async (label) => {
    const get = getSpy();
    const post = vi.spyOn(api, "post").mockResolvedValue(undefined as never);
    view();
    const drawer = await openRow();
    fireEvent.click(within(drawer).getByRole("button", { name: label }));
    const dialog = screen.getByRole("dialog", { name: label });
    fireEvent.change(within(dialog).getByLabelText("Qty"), { target: { value: "2" } });
    const confirm = within(dialog).getByRole("button", { name: label });
    const before = listGets(get);
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    await waitFor(() => expect(screen.queryByRole("dialog", { name: label })).toBeNull());
    await waitFor(() => expect(listGets(get)).toBeGreaterThan(before));
    expect(post).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledWith(`/own-inventory/5/${label.toLowerCase()}`, { qty: 2 });
    expect(screen.queryByRole("button", { name: "Update" })).toBeNull();
  });

  // invoice-order-link 便2-UI (l): 取り置きの内訳と、手で戻せる数の上限
  it("(l) shows the breakdown and refuses to release or ship more than allowed", async () => {
    getSpy();
    const post = vi.spyOn(api, "post").mockResolvedValue(undefined as never);
    view();
    const drawer = await openRow();
    expect(within(drawer).getByText("For orders 1 · manual 2")).toBeTruthy();
    for (const [label, qty, message] of [
      ["Release", "3", "You can release at most 2 by hand. Enter a smaller quantity."],
      ["Ship", "10", "You can ship at most 9. Enter a smaller quantity."],
    ]) {
      fireEvent.click(within(drawer).getByRole("button", { name: label }));
      const dialog = screen.getByRole("dialog", { name: label });
      fireEvent.change(within(dialog).getByLabelText("Qty"), { target: { value: qty } });
      fireEvent.click(within(dialog).getByRole("button", { name: label }));
      expect(within(dialog).getByText(message)).toBeTruthy();
      fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    }
    expect(post).not.toHaveBeenCalled();
  });

  it("(l) has no release button when nothing was reserved by hand", async () => {
    getSpy();
    rows[0].order_reserved_qty = 3;
    rows[0].manual_reserved_qty = 0;
    try {
      view();
      const drawer = await openRow();
      expect(within(drawer).queryByRole("button", { name: "Release" })).toBeNull();
      expect(within(drawer).getByText("Stock reserved for orders is handled in order management.")).toBeTruthy();
    } finally {
      rows[0].order_reserved_qty = 1;
      rows[0].manual_reserved_qty = 2;
    }
  });

  it("(6) deletes through the delete endpoint once", async () => {
    const get = getSpy();
    const del = vi.spyOn(api, "delete").mockResolvedValue(undefined as never);
    view();
    const drawer = await openRow();
    fireEvent.click(within(drawer).getByRole("button", { name: "Delete" }));
    const dialog = screen.getByRole("dialog", { name: "Delete stock item" });
    const before = listGets(get);
    fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Delete stock item" })).toBeNull());
    await waitFor(() => expect(listGets(get)).toBeGreaterThan(before));
    expect(del).toHaveBeenCalledTimes(1);
    expect(del).toHaveBeenCalledWith("/own-inventory/5");
  });

  it("(6) Escape on a confirm dialog closes only the dialog, not the drawer", async () => {
    getSpy();
    view();
    const drawer = await openRow();
    fireEvent.click(within(drawer).getByRole("button", { name: "Reserve" }));
    fireEvent.keyDown(screen.getByRole("dialog", { name: "Reserve" }), { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Reserve" })).toBeNull();
    expect(screen.getByRole("button", { name: "Update" })).toBeTruthy();
  });

  it("(7) shows no create, import, edit or delete operation with products.view only", async () => {
    mockPermissions(["products.view"]);
    getSpy();
    view();
    fireEvent.click(await screen.findByText("Blue Box"));
    expect(screen.queryByRole("button", { name: "New" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Import CSV" })).toBeNull();
    for (const name of ["Update", "Delete", "Reserve", "Release", "Ship"]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
    expect(screen.getByRole("button", { name: "Export CSV" })).toBeTruthy();
  });

  it("(10) Escape closes only the product list first, then the modal", async () => {
    getSpy();
    view();
    await openCreate();
    const input = await searchProduct();
    fireEvent.keyDown(input, { key: "Escape" });
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(createDialog()).toBeTruthy();
    fireEvent.keyDown(input, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "New stock item" })).toBeNull();
  });

  it("(11) calls the export endpoint once even when pressed twice", async () => {
    getSpy();
    const getBlob = vi.spyOn(api, "getBlob").mockResolvedValue(new Blob(["x"]));
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => {} }));
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    view();
    const button = await screen.findByRole("button", { name: "Export CSV" });
    fireEvent.click(button);
    fireEvent.click(button);
    await waitFor(() => expect(click).toHaveBeenCalledTimes(1));
    expect(getBlob).toHaveBeenCalledTimes(1);
    expect(getBlob).toHaveBeenCalledWith("/own-inventory/export");
  });
});
