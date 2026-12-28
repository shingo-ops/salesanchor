import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { usePermissions } from "../../hooks/usePermissions";
import i18n from "../../i18n";
import { api, ApiError } from "../../lib/api";
import OwnInventoryImportPage from "./OwnInventoryImportPage";

vi.mock("../../hooks/usePermissions", () => ({ usePermissions: vi.fn() }));
vi.mock("../../contexts/AuthContext", () => ({
  useAuth: () => ({ user: { uid: "uid-A" }, loading: false }),
}));

const mockPermissions = (granted: string[]) =>
  vi.mocked(usePermissions).mockReturnValue({
    loading: false,
    hasPermission: (key: string) => granted.includes(key),
    hasAny: (...keys: string[]) => keys.some((k) => granted.includes(k)),
  } as unknown as ReturnType<typeof usePermissions>);

const preview = { digest: "d1", total: 3, inserts: 1, updates: 1, unchanged: 1, errors: [] };

beforeEach(async () => {
  vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("Unexpected real network request"); }));
  await i18n.changeLanguage("en");
  mockPermissions(["products.view", "products.create", "products.update"]);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const view = () =>
  render(
    <MemoryRouter>
      <OwnInventoryImportPage />
    </MemoryRouter>,
  );

const fileInput = () => document.querySelector('input[type="file"]') as HTMLInputElement;
const chooseAndPreview = async () => {
  fireEvent.change(fileInput(), { target: { files: [new File(["a,b\n1,2\n"], "stock.csv", { type: "text/csv" })] } });
  fireEvent.click(screen.getByRole("button", { name: "Preview" }));
  return screen.findByRole("button", { name: "Import" });
};

const failCommit = (error: ApiError) =>
  vi.spyOn(api, "postForm").mockImplementation(async (path: string) => {
    if (path.endsWith("/preview")) return preview as never;
    throw error;
  });

describe("OwnInventoryImportPage", () => {
  it("says before choosing a file that quantities are replaced", () => {
    view();
    expect(screen.getByText("Quantities are replaced. Stock not in the CSV is kept.")).toBeTruthy();
  });

  it("shows no import panel without both create and update", () => {
    mockPermissions(["products.view", "products.create"]);
    view();
    expect(screen.getByRole("alert").textContent).toBe(i18n.t("ownInventoryCsv.denied"));
    expect(fileInput()).toBeNull();
  });

  it("(8) cannot commit when the preview has errors and shows row and reason", async () => {
    const post = vi.spyOn(api, "postForm").mockResolvedValue({
      ...preview,
      errors: [
        { row: 7, code: "product_not_found", column: "product_code", value: "ZZZ" },
        { row: 9, code: "brand_new_code", column: "status", value: "x" },
        { row: 11, code: "unit_column_required", column: "unit", value: "" },
      ],
    } as never);
    view();
    const commit = await chooseAndPreview();
    expect((commit as HTMLButtonElement).disabled).toBe(true);
    const row = screen.getByText("Product not found").closest("tr") as HTMLElement;
    expect(within(row).getByText("7")).toBeTruthy();
    expect(within(row).getByText("ZZZ")).toBeTruthy();
    expect(screen.getByText("This row needs checking (code: brand_new_code)")).toBeTruthy();
    expect(screen.getByText(i18n.t("ownInventoryCsv.error.unit_column_required"))).toBeTruthy();
    fireEvent.click(commit);
    expect(post).toHaveBeenCalledTimes(1);
  });

  it("(9) commits once with the digest and shows the result", async () => {
    const post = vi.spyOn(api, "postForm").mockImplementation(async (path: string) =>
      (path.endsWith("/preview") ? preview : { inserted: 1, updated: 1, unchanged: 1 }) as never);
    view();
    const commit = await chooseAndPreview();
    fireEvent.click(commit);
    fireEvent.click(commit);
    expect((await screen.findByRole("status")).textContent).toBe("Import completed");
    expect(post).toHaveBeenCalledTimes(2);
    expect(post.mock.calls[1][0]).toBe("/own-inventory/import/commit");
    expect((post.mock.calls[1][1] as FormData).get("digest")).toBe("d1");
  });

  it("(9) drops the file when it changed (409)", async () => {
    failCommit(new ApiError("server", 409, "own_inventory_csv_changed"));
    view();
    fireEvent.click(await chooseAndPreview());
    expect((await screen.findByRole("alert")).textContent).toBe(i18n.t("ownInventoryCsv.changed"));
    expect((screen.getByRole("button", { name: "Preview" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("(9) on a clash with another operation shows the import message and allows previewing again", async () => {
    await i18n.changeLanguage("ja");
    failCommit(new ApiError("server", 409, "duplicate:own_inventory"));
    view();
    fireEvent.change(fileInput(), { target: { files: [new File(["a\n1\n"], "stock.csv")] } });
    fireEvent.click(screen.getByRole("button", { name: i18n.t("ownInventoryCsv.preview") }));
    fireEvent.click(await screen.findByRole("button", { name: i18n.t("ownInventoryCsv.commit") }));
    expect((await screen.findByRole("alert")).textContent).toBe(i18n.t("ownInventoryCsv.duplicate"));
    expect((screen.getByRole("button", { name: i18n.t("ownInventoryCsv.preview") }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("(9) on 422 shows the server message and allows previewing again", async () => {
    failCommit(new ApiError("server says no", 422, "own_inventory_csv_has_errors"));
    view();
    fireEvent.click(await chooseAndPreview());
    expect((await screen.findByRole("alert")).textContent).toBe("server says no");
    await waitFor(() =>
      expect((screen.getByRole("button", { name: "Preview" }) as HTMLButtonElement).disabled).toBe(false));
  });
});
