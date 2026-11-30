/**
 * 請求書に載せる振込先（銀行・Wise）の型と、画面の欄 ⇔ API の値の変換
 * （ADR-1061 便2-2c3。design.md §3-4f）。
 * 決まりの正本は backend（app/services/invoice_payment_method_rules.py と表の CHECK）。
 * 画面は返ってきた欄ごとの理由の番号を文言キーに直し、t() で文にする（ADR-027）。
 */
export type PaymentRegion = "domestic" | "overseas";
export type PaymentMethodType = "bank" | "wise";

export const PAYMENT_METHODS_PATH = "/admin/invoice-payment-methods";
/** 保存・消すのあとに取り直す一覧の口の頭の言葉（useInvalidateApi に渡す） */
export const PAYMENT_METHODS_HEAD = ["admin", "invoice-payment-methods"] as const;

export interface BankDetail {
  account_holder: string | null;
  bank_name: string | null;
  bank_branch: string | null;
  bank_account_type: string | null;
  bank_account_number: string | null;
  swift_code: string | null;
  bank_address: string | null;
}

export interface WiseDetail {
  account_holder: string | null;
  wise_currency: string | null;
  wise_email: string | null;
  iban: string | null;
  swift_bic: string | null;
  bank_name: string | null;
  bank_address: string | null;
  note: string | null;
}

export interface PaymentMethod {
  id: number;
  region: PaymentRegion;
  method_type: PaymentMethodType;
  display_name: string;
  sort_order: number;
  is_active: boolean;
  updated_at: string;
  bank: BankDetail | null;
  wise: WiseDetail | null;
}

export type BankForm = { [K in keyof BankDetail]: string };
export type WiseForm = { [K in keyof WiseDetail]: string };

export interface PaymentForm {
  method_type: PaymentMethodType;
  display_name: string;
  sort_order: string;
  is_active: boolean;
  bank: BankForm;
  wise: WiseForm;
}

/** 欄の名前 → 文言キー。入れ物の中の名前のまま（銀行と Wise で同じ名前の欄は同じ場所に出る） */
export type PaymentFieldErrors = Record<string, string>;

export const emptyBankForm: BankForm = {
  account_holder: "",
  bank_name: "",
  bank_branch: "",
  bank_account_type: "",
  bank_account_number: "",
  swift_code: "",
  bank_address: "",
};

export const emptyWiseForm: WiseForm = {
  account_holder: "",
  wise_currency: "",
  wise_email: "",
  iban: "",
  swift_bic: "",
  bank_name: "",
  bank_address: "",
  note: "",
};

export const emptyPaymentForm: PaymentForm = {
  method_type: "bank",
  display_name: "",
  sort_order: "0",
  is_active: true,
  bank: emptyBankForm,
  wise: emptyWiseForm,
};

function fill<T extends Record<string, string>>(empty: T, source: { [K in keyof T]: string | null } | null): T {
  if (!source) return empty;
  const out = { ...empty };
  for (const key of Object.keys(empty) as (keyof T)[]) {
    out[key] = (source[key] ?? "") as T[keyof T];
  }
  return out;
}

export function toPaymentForm(row: PaymentMethod | null): PaymentForm {
  if (!row) return emptyPaymentForm;
  return {
    method_type: row.method_type,
    display_name: row.display_name ?? "",
    sort_order: String(row.sort_order ?? 0),
    is_active: Boolean(row.is_active),
    bank: fill(emptyBankForm, row.bank),
    wise: fill(emptyWiseForm, row.wise),
  };
}

const textOrNull = (v: string): string | null => (v.trim() === "" ? null : v.trim());

function payloadOf<T extends Record<string, string>>(form: T): { [K in keyof T]: string | null } {
  const out = {} as { [K in keyof T]: string | null };
  for (const key of Object.keys(form) as (keyof T)[]) {
    out[key] = textOrNull(form[key]);
  }
  return out;
}

function toSortOrder(v: string): number {
  const n = Number(v.trim());
  return Number.isFinite(n) ? Math.trunc(n) : 0;
}

/** 保存で送る値。種類に合う入れ物だけを持ち、もう片方は null。空の文字は null */
export function toPaymentPayload(region: PaymentRegion, form: PaymentForm) {
  const isBank = form.method_type === "bank";
  return {
    region,
    method_type: form.method_type,
    display_name: textOrNull(form.display_name),
    sort_order: toSortOrder(form.sort_order),
    is_active: form.is_active,
    bank: isBank ? payloadOf(form.bank) : null,
    wise: isBank ? null : payloadOf(form.wise),
  };
}

const ERROR_KEYS: Record<string, string> = {
  required: "paymentMethods.errors.required",
  currency: "paymentMethods.errors.currency",
  email: "paymentMethods.errors.email",
  detail_mismatch: "paymentMethods.errors.detailMismatch",
};

/** 422 の detail（{ fields: { 欄: 理由の番号 } }）を、欄 → 文言キーに直す。形が違えば null。知らない理由は無視する */
export function paymentFieldErrorKeys(detail: unknown): PaymentFieldErrors | null {
  if (detail === null || typeof detail !== "object" || !("fields" in detail)) return null;
  const fields = (detail as { fields: unknown }).fields;
  if (fields === null || typeof fields !== "object") return null;
  const out: PaymentFieldErrors = {};
  for (const [field, code] of Object.entries(fields as Record<string, unknown>)) {
    if (typeof code === "string" && Object.prototype.hasOwnProperty.call(ERROR_KEYS, code)) {
      out[field] = ERROR_KEYS[code];
    }
  }
  return out;
}

/** 口座番号の下4桁（4文字以下ならそのまま。空は空） */
export function lastFour(value: string | null | undefined): string {
  if (!value) return "";
  return value.length <= 4 ? value : value.slice(-4);
}
