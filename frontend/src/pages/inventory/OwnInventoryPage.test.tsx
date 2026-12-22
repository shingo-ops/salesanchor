import type { ReactNode } from "react";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../../App";
import { usePermissions } from "../../hooks/usePermissions";
import i18n from "../../i18n";
import { api } from "../../lib/api";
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
  },
  {
    ...base, id: 4, product_id: 78, product_code: "P-078", product_name_ja: "NAME-JA Red", product_name_en: null,
    physical_qty: 2, reserved_qty: 0, available_qty: 2, unit_price: null, condition: "Old Cond", status: "sold_out",
  },
];

const getSpy = () =>
  vi.spyOn(api, "get").mockImplementation(async (path: string) => {
    if (path === "/own-inventory/condition-options") return ["Cond A", "Cond B"] as never;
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
    for (const text of ["P-077", "Cond A", "10", "3", "7", "1,200", "Active"]) {
      expect(within(row).getByText(text)).toBeTruthy();
    }
    // 英語名が無い行は日本語名
    const second = screen.getByText("NAME-JA Red").closest("tr") as HTMLElement;
    expect(within(second).getByText("Sold out")).toBeTruthy();
    expect(within(second).getByText("-")).toBeTruthy();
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
    fill("Physical Qty", "4");
    fill("Unit Price", "99.5");
    fill("Note (English)", "memo");
    const register = within(createDialog()).getByRole("button", { name: "Register" });
    fireEvent.click(register);
    fireEvent.click(register);
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "New stock item" })).toBeNull());
    expect(post).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledWith("/own-inventory", {
      product_id: 90, physical_qty: 4, unit_price: "99.5", condition: "Cond B", status: "active",
      note_ja: null, note_en: "memo",
    });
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

  it("(5) patches only the changed field and sends an empty price as null", async () => {
    getSpy();
    const patch = vi.spyOn(api, "patch").mockResolvedValue({} as never);
    view();
    const drawer = await openRow();
    fill("Unit Price", "", drawer);
    fireEvent.click(within(drawer).getByRole("button", { name: "Update" }));
    await waitFor(() => expect(patch).toHaveBeenCalledTimes(1));
    expect(patch).toHaveBeenCalledWith("/own-inventory/5", { unit_price: null });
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
    getSpy();
    const post = vi.spyOn(api, "post").mockResolvedValue(undefined as never);
    view();
    const drawer = await openRow();
    fireEvent.click(within(drawer).getByRole("button", { name: label }));
    const dialog = screen.getByRole("dialog", { name: label });
    fireEvent.change(within(dialog).getByLabelText("Qty"), { target: { value: "2" } });
    const confirm = within(dialog).getByRole("button", { name: label });
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    await waitFor(() => expect(screen.queryByRole("dialog", { name: label })).toBeNull());
    expect(post).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledWith(`/own-inventory/5/${label.toLowerCase()}`, { qty: 2 });
    expect(screen.queryByRole("button", { name: "Update" })).toBeNull();
  });

  it("(6) deletes through the delete endpoint once", async () => {
    getSpy();
    const del = vi.spyOn(api, "delete").mockResolvedValue(undefined as never);
    view();
    const drawer = await openRow();
    fireEvent.click(within(drawer).getByRole("button", { name: "Delete" }));
    const dialog = screen.getByRole("dialog", { name: "Delete stock item" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Delete stock item" })).toBeNull());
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
