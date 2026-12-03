import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api, ApiError } from "../../lib/api";
import { useSuperAdmin } from "../../hooks/useSuperAdmin";
import i18n from "../../i18n";
import SaProductsPage from "./SaProductsPage";
import type { SaProductList } from "./saProductsForm";

vi.mock("../../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../../lib/api")>("../../lib/api");
  return { ...actual, api: { get: vi.fn(), post: vi.fn(), put: vi.fn() } };
});
vi.mock("../../hooks/useSuperAdmin", () => ({ useSuperAdmin: vi.fn() }));

const LIST: SaProductList = {
  sellers: [
    { id: 999, tenant_name: "Seller Co", is_active: true },
    { id: 1000, tenant_name: "Closed Co", is_active: false },
  ],
  products: [
    {
      id: 1,
      code: "prod-a",
      name: "Product A",
      seller_tenant_id: 999,
      seller_tenant_name: "Seller Co",
      default_payment_days: 3,
      is_active: true,
      plans: [
        {
          id: 11,
          code: "plan-a",
          name: "Plan A",
          billing_type: "subscription",
          billing_interval: "month",
          unit_price_jpy: 200000,
          is_active: true,
          feature_keys: ["inventory_view", "sheet_distribution"],
        },
      ],
    },
    {
      id: 2,
      code: "prod-b",
      name: "Product B",
      seller_tenant_id: 999,
      seller_tenant_name: "Seller Co",
      default_payment_days: 5,
      is_active: false,
      plans: [],
    },
  ],
};

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/super-admin/settings/sa-products"]}>
      <Routes>
        <Route path="/super-admin/settings/sa-products" element={<SaProductsPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

const label = (key: string) => i18n.t(`superAdmin.saProducts.${key}`);

beforeEach(async () => {
  vi.resetAllMocks();
  await i18n.changeLanguage("en");
  vi.mocked(useSuperAdmin).mockReturnValue({ loading: false, isSuperAdmin: true });
  vi.mocked(api.get).mockResolvedValue(LIST);
});

afterEach(() => {
  cleanup();
});

it("shows access denied for a non super admin and does not call the API", () => {
  vi.mocked(useSuperAdmin).mockReturnValue({ loading: false, isSuperAdmin: false });
  renderPage();
  expect(screen.getByRole("alert").textContent).toContain(i18n.t("superAdmin.accessDenied"));
  expect(api.get).not.toHaveBeenCalled();
});

it("lists products with status badges and opens a drawer with the plans", async () => {
  renderPage();
  const rowA = await screen.findByTestId("sa-product-row-1");
  expect(rowA.textContent).toContain("Product A");
  expect(rowA.textContent).toContain(label("statusActive"));
  expect(screen.getByTestId("sa-product-row-2").textContent).toContain(label("statusInactive"));
  expect(api.get).toHaveBeenCalledWith("/super-admin/sa-products");

  fireEvent.click(rowA);
  const planRow = await screen.findByTestId("sa-plan-row-11");
  expect(planRow.textContent).toContain("Plan A");
  expect(planRow.textContent).toContain(label("billing.monthly"));
  expect(planRow.textContent).toContain(label("priceValue").replace("{{price}}", "200,000"));
  expect(planRow.textContent).toContain(
    `${label("features.inventory_view")}${label("featureSeparator")}${label("features.sheet_distribution")}`,
  );
});

it("shows the empty state when there is no product", async () => {
  vi.mocked(api.get).mockResolvedValue({ products: [], sellers: [] });
  renderPage();
  expect(await screen.findByText(label("noData"))).toBeTruthy();
});

it("adds a product with the right body and reloads the list", async () => {
  vi.mocked(api.post).mockResolvedValue({ ...LIST.products[0], id: 3 });
  renderPage();
  await screen.findByTestId("sa-product-row-1");
  fireEvent.click(screen.getByTestId("sa-product-add-btn"));
  fireEvent.change(screen.getByLabelText(label("fieldCode"), { exact: false }), { target: { value: "prod-c" } });
  fireEvent.change(screen.getByLabelText(label("fieldName"), { exact: false }), { target: { value: " Product C " } });
  fireEvent.change(screen.getByLabelText(label("fieldSeller"), { exact: false }), { target: { value: "999" } });
  fireEvent.click(screen.getByTestId("sa-product-save-btn"));
  await waitFor(() =>
    expect(api.post).toHaveBeenCalledWith("/super-admin/sa-products", {
      code: "prod-c",
      name: "Product C",
      seller_tenant_id: 999,
      default_payment_days: 3,
    }),
  );
  expect((await screen.findByTestId("success-message")).textContent).toContain(label("addProductSuccess"));
  expect(api.get).toHaveBeenCalledTimes(2);
});

it("shows the code-taken message in a Callout inside the modal on 409", async () => {
  vi.mocked(api.post).mockRejectedValue(new ApiError("x", 409, "sa_product.code_taken"));
  renderPage();
  await screen.findByTestId("sa-product-row-1");
  fireEvent.click(screen.getByTestId("sa-product-add-btn"));
  fireEvent.change(screen.getByLabelText(label("fieldCode"), { exact: false }), { target: { value: "prod-a" } });
  fireEvent.change(screen.getByLabelText(label("fieldName"), { exact: false }), { target: { value: "Dup" } });
  fireEvent.change(screen.getByLabelText(label("fieldSeller"), { exact: false }), { target: { value: "999" } });
  fireEvent.click(screen.getByTestId("sa-product-save-btn"));
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(label("errorTitle"));
  expect(alert.textContent).toContain(label("errorProductCodeTaken"));
  expect(screen.queryByTestId("success-message")).toBeNull();
});

it("edits a plan with the code and billing type disabled and not sent", async () => {
  vi.mocked(api.put).mockResolvedValue(LIST.products[0].plans[0]);
  renderPage();
  fireEvent.click(await screen.findByTestId("sa-product-row-1"));
  fireEvent.click(await screen.findByTestId("sa-plan-edit-11"));

  const code = screen.getByLabelText(label("fieldCode"), { exact: false }) as HTMLInputElement;
  const billing = screen.getByLabelText(label("fieldBillingType"), { exact: false }) as HTMLSelectElement;
  expect(code.disabled).toBe(true);
  expect(billing.disabled).toBe(true);

  fireEvent.change(screen.getByLabelText(label("fieldPrice"), { exact: false }), { target: { value: "250000" } });
  fireEvent.click(screen.getByTestId("sa-plan-save-btn"));
  await waitFor(() => expect(api.put).toHaveBeenCalledTimes(1));
  const [path, body] = vi.mocked(api.put).mock.calls[0];
  expect(path).toBe("/super-admin/sa-plans/11");
  expect(body).toEqual({
    name: "Plan A",
    unit_price_jpy: 250000,
    is_active: true,
    feature_keys: ["inventory_view", "sheet_distribution"],
  });
  expect(body).not.toHaveProperty("code");
  expect(body).not.toHaveProperty("billing_type");
  expect(body).not.toHaveProperty("billing_interval");
});

it("has no delete button on the list or in the drawer", async () => {
  renderPage();
  fireEvent.click(await screen.findByTestId("sa-product-row-1"));
  await screen.findByTestId("sa-plan-row-11");
  expect(screen.queryByRole("button", { name: /delete/i })).toBeNull();
  expect(screen.queryByText(i18n.t("common.delete"))).toBeNull();
});

it("does not post a new plan and shows the required message when the price is blank", async () => {
  renderPage();
  fireEvent.click(await screen.findByTestId("sa-product-row-1"));
  fireEvent.click(await screen.findByTestId("sa-plan-add-btn"));
  fireEvent.change(screen.getByLabelText(label("fieldCode"), { exact: false }), { target: { value: "plan-x" } });
  fireEvent.change(screen.getByLabelText(label("fieldName"), { exact: false }), { target: { value: "Plan X" } });
  fireEvent.click(screen.getByTestId("sa-plan-save-btn"));
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(label("errorRequired"));
  expect(api.post).not.toHaveBeenCalled();
});
