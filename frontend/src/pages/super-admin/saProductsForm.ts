/**
 * 商材とプランの画面の、入力の形⇔送る形の変換（ADR-1061 便2b。design.md §3-4d）。
 * 型は生成された型（api/generated/schema）から取る。含む機能の一覧はここに持たない（正本は表の CHECK と API の型）。
 */
import type { components } from "../../api/generated/schema";

export type SaProductList = components["schemas"]["SaProductListOut"];
export type SaProduct = components["schemas"]["SaProductOut"];
export type SaPlan = components["schemas"]["SaPlanOut"];
export type Seller = components["schemas"]["SellerOut"];
export type FeatureKey = SaPlan["feature_keys"][number];

type ProductCreateBody = components["schemas"]["SaProductCreateIn"];
type PlanCreateBody = components["schemas"]["SaPlanCreateIn"];

/** 請求の種類の選択の値（billing_type と billing_interval を1つにまとめた選択肢） */
export type BillingChoice = "one_time" | "month" | "year";
export const BILLING_CHOICES: readonly BillingChoice[] = ["one_time", "month", "year"];

/** 請求の種類の選択の値から、表示の文言キーへ */
export const BILLING_LABEL_KEY: Record<BillingChoice, string> = {
  one_time: "superAdmin.saProducts.billing.oneTime",
  month: "superAdmin.saProducts.billing.monthly",
  year: "superAdmin.saProducts.billing.yearly",
};

type BillingPair = Pick<SaPlan, "billing_type" | "billing_interval">;

export function billingFromChoice(choice: BillingChoice): BillingPair {
  if (choice === "one_time") return { billing_type: "one_time", billing_interval: null };
  return { billing_type: "subscription", billing_interval: choice };
}

export function choiceFromBilling(plan: BillingPair): BillingChoice {
  if (plan.billing_type === "one_time") return "one_time";
  return plan.billing_interval === "year" ? "year" : "month";
}

export interface ProductFormValues {
  code: string;
  name: string;
  sellerTenantId: string;
  defaultPaymentDays: string;
  isActive: boolean;
}

export const EMPTY_PRODUCT_FORM: ProductFormValues = {
  code: "",
  name: "",
  sellerTenantId: "",
  defaultPaymentDays: "3",
  isActive: true,
};

export function productFormFrom(product: SaProduct): ProductFormValues {
  return {
    code: product.code,
    name: product.name,
    sellerTenantId: String(product.seller_tenant_id),
    defaultPaymentDays: String(product.default_payment_days),
    isActive: product.is_active,
  };
}

export function productCreateBody(values: ProductFormValues): ProductCreateBody {
  return {
    code: values.code.trim(),
    name: values.name.trim(),
    seller_tenant_id: Number(values.sellerTenantId),
    default_payment_days: Number(values.defaultPaymentDays),
  };
}

/** 直す形。直せない項目（code・seller_tenant_id）は入れない */
export function productUpdateBody(values: ProductFormValues): {
  name: string;
  default_payment_days: number;
  is_active: boolean;
} {
  return {
    name: values.name.trim(),
    default_payment_days: Number(values.defaultPaymentDays),
    is_active: values.isActive,
  };
}

export interface PlanFormValues {
  code: string;
  name: string;
  billing: BillingChoice;
  unitPriceJpy: string;
  featureKeys: FeatureKey[];
  isActive: boolean;
}

export const EMPTY_PLAN_FORM: PlanFormValues = {
  code: "",
  name: "",
  billing: "one_time",
  unitPriceJpy: "",
  featureKeys: [],
  isActive: true,
};

export function planFormFrom(plan: SaPlan): PlanFormValues {
  return {
    code: plan.code,
    name: plan.name,
    billing: choiceFromBilling(plan),
    unitPriceJpy: String(plan.unit_price_jpy),
    featureKeys: [...plan.feature_keys],
    isActive: plan.is_active,
  };
}

export function planCreateBody(values: PlanFormValues): PlanCreateBody {
  return {
    code: values.code.trim(),
    name: values.name.trim(),
    ...billingFromChoice(values.billing),
    unit_price_jpy: Number(values.unitPriceJpy),
    feature_keys: values.featureKeys,
  };
}

/** 直す形。直せない項目（code・billing_type・billing_interval）は入れない */
export function planUpdateBody(values: PlanFormValues): {
  name: string;
  unit_price_jpy: number;
  is_active: boolean;
  feature_keys: FeatureKey[];
} {
  return {
    name: values.name.trim(),
    unit_price_jpy: Number(values.unitPriceJpy),
    is_active: values.isActive,
    feature_keys: values.featureKeys,
  };
}

const DETAIL_TO_KEY: Record<string, string> = {
  "sa_product.seller_not_found": "superAdmin.saProducts.errorSellerNotFound",
  "sa_product.code_taken": "superAdmin.saProducts.errorProductCodeTaken",
  "sa_product.immutable": "superAdmin.saProducts.errorProductImmutable",
  "sa_product.not_found": "superAdmin.saProducts.errorProductNotFound",
  "sa_plan.billing_interval_mismatch": "superAdmin.saProducts.errorBillingIntervalMismatch",
  "sa_plan.code_taken": "superAdmin.saProducts.errorPlanCodeTaken",
  "sa_plan.immutable": "superAdmin.saProducts.errorPlanImmutable",
  "sa_plan.not_found": "superAdmin.saProducts.errorPlanNotFound",
  "sa_plan.feature_keys_duplicate": "superAdmin.saProducts.errorFeaturesDuplicate",
};

/** API の誤りの detail（キーの文字）から文言キーへ。422 で detail がキーでない（配列など）ときは入力の形、知らない値は errorGeneric */
export function errorMessageKey(status: number | undefined, detail: unknown): string {
  if (typeof detail === "string" && Object.prototype.hasOwnProperty.call(DETAIL_TO_KEY, detail)) {
    return DETAIL_TO_KEY[detail];
  }
  if (status === 422 && typeof detail !== "string") return "superAdmin.saProducts.errorInput";
  return "superAdmin.saProducts.errorGeneric";
}

/** 数の欄が空（空白だけ含む）か。Number("") は 0 になり黙って送られるので、送る前に止めるために使う */
export function hasBlankNumber(...fields: string[]): boolean {
  return fields.some((f) => f.trim() === "");
}
