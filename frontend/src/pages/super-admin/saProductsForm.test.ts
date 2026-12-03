import { describe, expect, it } from "vitest";
import {
  BILLING_CHOICES,
  billingFromChoice,
  choiceFromBilling,
  errorMessageKey,
  hasBlankNumber,
  planCreateBody,
  planFormFrom,
  planUpdateBody,
  productCreateBody,
  productFormFrom,
  productUpdateBody,
} from "./saProductsForm";
import type { PlanFormValues, ProductFormValues, SaPlan, SaProduct } from "./saProductsForm";

const PRODUCT_FORM: ProductFormValues = {
  code: " prod-a ",
  name: "  Name  ",
  sellerTenantId: "999",
  defaultPaymentDays: "7",
  isActive: false,
};

const PLAN_FORM: PlanFormValues = {
  code: "plan-a",
  name: "  Plan  ",
  billing: "year",
  unitPriceJpy: "12000",
  featureKeys: ["inventory_view"],
  isActive: true,
};

describe("billing choice", () => {
  it("has the three choices and round-trips with billing_type / billing_interval", () => {
    expect(BILLING_CHOICES).toEqual(["one_time", "month", "year"]);
    expect(billingFromChoice("one_time")).toEqual({ billing_type: "one_time", billing_interval: null });
    expect(billingFromChoice("month")).toEqual({ billing_type: "subscription", billing_interval: "month" });
    expect(billingFromChoice("year")).toEqual({ billing_type: "subscription", billing_interval: "year" });
    for (const choice of BILLING_CHOICES) {
      expect(choiceFromBilling(billingFromChoice(choice))).toBe(choice);
    }
  });
});

describe("request bodies", () => {
  it("trims the name and code and converts numbers when creating", () => {
    expect(productCreateBody(PRODUCT_FORM)).toEqual({
      code: "prod-a",
      name: "Name",
      seller_tenant_id: 999,
      default_payment_days: 7,
    });
    expect(planCreateBody(PLAN_FORM)).toEqual({
      code: "plan-a",
      name: "Plan",
      billing_type: "subscription",
      billing_interval: "year",
      unit_price_jpy: 12000,
      feature_keys: ["inventory_view"],
    });
  });

  it("does not put immutable fields in the update bodies", () => {
    const product = productUpdateBody(PRODUCT_FORM);
    expect(product).toEqual({ name: "Name", default_payment_days: 7, is_active: false });
    expect(product).not.toHaveProperty("code");
    expect(product).not.toHaveProperty("seller_tenant_id");
    const plan = planUpdateBody(PLAN_FORM);
    expect(plan).toEqual({ name: "Plan", unit_price_jpy: 12000, is_active: true, feature_keys: ["inventory_view"] });
    for (const key of ["code", "billing_type", "billing_interval"]) {
      expect(plan).not.toHaveProperty(key);
    }
  });

  it("trims a name that is only spaces down to an empty string", () => {
    expect(productUpdateBody({ ...PRODUCT_FORM, name: "   " }).name).toBe("");
    expect(planUpdateBody({ ...PLAN_FORM, name: "   " }).name).toBe("");
  });

  it("builds form values from API rows", () => {
    const product: SaProduct = {
      id: 1, code: "p", name: "N", seller_tenant_id: 5, seller_tenant_name: "S",
      default_payment_days: 3, is_active: true, plans: [],
    };
    expect(productFormFrom(product)).toEqual({
      code: "p", name: "N", sellerTenantId: "5", defaultPaymentDays: "3", isActive: true,
    });
    const plan: SaPlan = {
      id: 2, code: "q", name: "M", billing_type: "subscription", billing_interval: "month",
      unit_price_jpy: 100, is_active: false, feature_keys: ["sheet_distribution"],
    };
    expect(planFormFrom(plan)).toEqual({
      code: "q", name: "M", billing: "month", unitPriceJpy: "100", featureKeys: ["sheet_distribution"], isActive: false,
    });
  });
});

describe("errorMessageKey", () => {
  it("maps the nine detail keys", () => {
    const cases: [string, string][] = [
      ["sa_product.seller_not_found", "errorSellerNotFound"],
      ["sa_product.code_taken", "errorProductCodeTaken"],
      ["sa_product.immutable", "errorProductImmutable"],
      ["sa_product.not_found", "errorProductNotFound"],
      ["sa_plan.billing_interval_mismatch", "errorBillingIntervalMismatch"],
      ["sa_plan.code_taken", "errorPlanCodeTaken"],
      ["sa_plan.immutable", "errorPlanImmutable"],
      ["sa_plan.not_found", "errorPlanNotFound"],
      ["sa_plan.feature_keys_duplicate", "errorFeaturesDuplicate"],
    ];
    for (const [detail, key] of cases) {
      expect(errorMessageKey(409, detail)).toBe(`superAdmin.saProducts.${key}`);
    }
  });

  it("uses the input message for a 422 whose detail is not a key, and the generic one otherwise", () => {
    expect(errorMessageKey(422, [{ loc: ["body", "code"], msg: "x" }])).toBe("superAdmin.saProducts.errorInput");
    expect(errorMessageKey(422, "something.unknown")).toBe("superAdmin.saProducts.errorGeneric");
    expect(errorMessageKey(500, "sa_plan.unknown")).toBe("superAdmin.saProducts.errorGeneric");
    expect(errorMessageKey(undefined, undefined)).toBe("superAdmin.saProducts.errorGeneric");
  });
});

describe("hasBlankNumber", () => {
  it("treats empty and whitespace-only as blank", () => {
    expect(hasBlankNumber("")).toBe(true);
    expect(hasBlankNumber("  ")).toBe(true);
    expect(hasBlankNumber("3", "")).toBe(true);
  });
  it("treats numeric strings including 0 as filled", () => {
    expect(hasBlankNumber("0")).toBe(false);
    expect(hasBlankNumber("3", "0")).toBe(false);
  });
});
