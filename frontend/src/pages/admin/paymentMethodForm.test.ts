import { describe, expect, it } from "vitest";
import {
  emptyPaymentForm,
  lastFour,
  paymentFieldErrorKeys,
  toPaymentForm,
  toPaymentPayload,
  type PaymentMethod,
} from "./paymentMethodForm";

const bankRow: PaymentMethod = {
  id: 7,
  region: "domestic",
  method_type: "bank",
  display_name: "Main bank",
  sort_order: 3,
  is_active: false,
  updated_at: "2026-11-30T00:00:00Z",
  bank: {
    account_holder: "Holder",
    bank_name: "Bank",
    bank_branch: "Branch",
    bank_account_type: "Ordinary",
    bank_account_number: "1234567",
    swift_code: "SWIFTJPJT",
    bank_address: "Addr",
  },
  wise: null,
};

const wiseRow: PaymentMethod = {
  id: 8,
  region: "overseas",
  method_type: "wise",
  display_name: "Wise USD",
  sort_order: 0,
  is_active: true,
  updated_at: "2026-11-30T00:00:00Z",
  bank: null,
  wise: {
    account_holder: "Holder",
    wise_currency: "USD",
    wise_email: "w@example.com",
    iban: "GB00IBAN",
    swift_bic: "BIC",
    bank_name: "Wise Bank",
    bank_address: "Addr",
    note: "Note",
  },
};

describe("row <-> form", () => {
  it("round-trips every bank field", () => {
    const form = toPaymentForm(bankRow);
    expect(form.method_type).toBe("bank");
    expect(form.sort_order).toBe("3");
    expect(form.is_active).toBe(false);
    const payload = toPaymentPayload("domestic", form);
    expect(payload.bank).toEqual(bankRow.bank);
    expect(payload.display_name).toBe("Main bank");
    expect(payload.sort_order).toBe(3);
  });

  it("round-trips every wise field", () => {
    const form = toPaymentForm(wiseRow);
    const payload = toPaymentPayload("overseas", form);
    expect(payload.wise).toEqual(wiseRow.wise);
  });

  it("returns the empty form for null", () => {
    expect(toPaymentForm(null)).toEqual(emptyPaymentForm);
  });
});

describe("payload", () => {
  it("carries only bank for bank and only wise for wise", () => {
    const bank = toPaymentPayload("domestic", toPaymentForm(bankRow));
    expect(bank.bank).not.toBeNull();
    expect(bank.wise).toBeNull();
    const wise = toPaymentPayload("overseas", toPaymentForm(wiseRow));
    expect(wise.wise).not.toBeNull();
    expect(wise.bank).toBeNull();
  });

  it("sends empty text as null", () => {
    const payload = toPaymentPayload("domestic", { ...emptyPaymentForm, display_name: "  " });
    expect(payload.display_name).toBeNull();
    expect(payload.bank?.account_holder).toBeNull();
    expect(payload.bank?.swift_code).toBeNull();
  });
});

describe("paymentFieldErrorKeys", () => {
  it("maps known reasons to message keys", () => {
    const keys = paymentFieldErrorKeys({
      fields: {
        display_name: "required",
        wise_currency: "currency",
        wise_email: "email",
        method_type: "detail_mismatch",
      },
    });
    expect(keys).toEqual({
      display_name: "paymentMethods.errors.required",
      wise_currency: "paymentMethods.errors.currency",
      wise_email: "paymentMethods.errors.email",
      method_type: "paymentMethods.errors.detailMismatch",
    });
  });

  it("ignores unknown reasons and returns null for other shapes", () => {
    expect(paymentFieldErrorKeys({ fields: { account_holder: "mystery" } })).toEqual({});
    expect(paymentFieldErrorKeys("payment_method_stale")).toBeNull();
    expect(paymentFieldErrorKeys(null)).toBeNull();
  });
});

describe("lastFour", () => {
  it("keeps the last four characters", () => {
    expect(lastFour("1234567")).toBe("4567");
    expect(lastFour("123")).toBe("123");
    expect(lastFour(null)).toBe("");
  });
});
