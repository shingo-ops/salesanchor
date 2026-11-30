/**
 * 振込先の入力欄（Modal の中。ADR-1061 便2-2c3。design.md §3-4f）。
 * 上から 種類・表示名・並び順・請求書で使う、そのあと種類ごとの欄。
 * 直すときは種類の Select を disabled にする（地域はタブで決まり、直すときは変えない）。
 */
import { useTranslation } from "react-i18next";
import { Callout } from "../../components/Callout";
import { Select } from "../../components/Select";
import { Stack } from "../../components/Stack";
import { TextField } from "../../components/TextField";
import { Textarea } from "../../components/Textarea";
import { Toggle } from "../../components/Toggle";
import type {
  BankForm,
  PaymentFieldErrors,
  PaymentForm,
  PaymentMethodType,
  WiseForm,
} from "./paymentMethodForm";

interface PaymentMethodFormProps {
  idPrefix: string;
  form: PaymentForm;
  errors: PaymentFieldErrors;
  /** 直すとき真。種類を選べなくする */
  editing: boolean;
  disabled: boolean;
  onChange: (next: PaymentForm) => void;
}

export function PaymentMethodForm({ idPrefix, form, errors, editing, disabled, onChange }: PaymentMethodFormProps) {
  const { t } = useTranslation();
  const err = (key: string): string | undefined => (errors[key] ? t(errors[key]) : undefined);
  const set = <K extends keyof PaymentForm>(key: K, value: PaymentForm[K]) => onChange({ ...form, [key]: value });
  const setBank = (key: keyof BankForm, value: string) => onChange({ ...form, bank: { ...form.bank, [key]: value } });
  const setWise = (key: keyof WiseForm, value: string) => onChange({ ...form, wise: { ...form.wise, [key]: value } });
  const activeId = `${idPrefix}-is-active`;
  const typeOptions: { value: PaymentMethodType; label: string }[] = [
    { value: "bank", label: t("paymentMethods.typeBank") },
    { value: "wise", label: t("paymentMethods.typeWise") },
  ];

  return (
    <Stack gap="4">
      <Select
        id={`${idPrefix}-type`}
        label={t("paymentMethods.fieldType")}
        helperText={editing ? t("paymentMethods.typeLockedHint") : undefined}
        options={typeOptions}
        value={form.method_type}
        onChange={(e) => set("method_type", e.target.value as PaymentMethodType)}
        error={err("method_type")}
        disabled={disabled || editing}
        fullWidth
      />
      <TextField
        id={`${idPrefix}-display-name`}
        label={t("paymentMethods.fieldDisplayName")}
        value={form.display_name}
        onChange={(e) => set("display_name", e.target.value)}
        error={err("display_name")}
        disabled={disabled}
        maxLength={500}
        required
        fullWidth
      />
      <TextField
        id={`${idPrefix}-sort-order`}
        label={t("paymentMethods.fieldSortOrder")}
        type="number"
        value={form.sort_order}
        onChange={(e) => set("sort_order", e.target.value)}
        disabled={disabled}
        fullWidth
      />
      <div className="form-group">
        <label htmlFor={activeId}>{t("paymentMethods.fieldIsActive")}</label>
        <Toggle
          id={activeId}
          checked={form.is_active}
          onCheckedChange={(next) => set("is_active", next)}
          disabled={disabled}
        />
      </div>
      {form.method_type === "bank" ? (
        <Stack gap="4">
          <TextField
            id={`${idPrefix}-account-holder`}
            label={t("paymentMethods.fieldAccountHolder")}
            value={form.bank.account_holder}
            onChange={(e) => setBank("account_holder", e.target.value)}
            error={err("account_holder")}
            disabled={disabled}
            maxLength={500}
            required
            fullWidth
          />
          <TextField
            id={`${idPrefix}-bank-name`}
            label={t("paymentMethods.fieldBankName")}
            value={form.bank.bank_name}
            onChange={(e) => setBank("bank_name", e.target.value)}
            error={err("bank_name")}
            disabled={disabled}
            maxLength={500}
            required
            fullWidth
          />
          <TextField
            id={`${idPrefix}-bank-branch`}
            label={t("paymentMethods.fieldBankBranch")}
            value={form.bank.bank_branch}
            onChange={(e) => setBank("bank_branch", e.target.value)}
            error={err("bank_branch")}
            disabled={disabled}
            maxLength={500}
            required
            fullWidth
          />
          <TextField
            id={`${idPrefix}-bank-account-type`}
            label={t("paymentMethods.fieldAccountType")}
            helperText={t("paymentMethods.accountTypeHint")}
            value={form.bank.bank_account_type}
            onChange={(e) => setBank("bank_account_type", e.target.value)}
            error={err("bank_account_type")}
            disabled={disabled}
            maxLength={200}
            required
            fullWidth
          />
          <TextField
            id={`${idPrefix}-bank-account-number`}
            label={t("paymentMethods.fieldAccountNumber")}
            value={form.bank.bank_account_number}
            onChange={(e) => setBank("bank_account_number", e.target.value)}
            error={err("bank_account_number")}
            disabled={disabled}
            maxLength={100}
            required
            fullWidth
          />
          <TextField
            id={`${idPrefix}-swift-code`}
            label={t("paymentMethods.fieldSwiftCode")}
            value={form.bank.swift_code}
            onChange={(e) => setBank("swift_code", e.target.value)}
            disabled={disabled}
            maxLength={50}
            fullWidth
          />
          <Textarea
            id={`${idPrefix}-bank-address`}
            label={t("paymentMethods.fieldBankAddress")}
            value={form.bank.bank_address}
            onChange={(e) => setBank("bank_address", e.target.value)}
            disabled={disabled}
            rows={3}
          />
        </Stack>
      ) : (
        <Stack gap="4">
          <Callout variant="info" title={t("paymentMethods.wiseNoticeTitle")}>
            <p>{t("paymentMethods.wiseNotice")}</p>
          </Callout>
          <TextField
            id={`${idPrefix}-wise-account-holder`}
            label={t("paymentMethods.fieldAccountHolder")}
            value={form.wise.account_holder}
            onChange={(e) => setWise("account_holder", e.target.value)}
            error={err("account_holder")}
            disabled={disabled}
            maxLength={500}
            required
            fullWidth
          />
          <TextField
            id={`${idPrefix}-wise-currency`}
            label={t("paymentMethods.fieldCurrency")}
            helperText={t("paymentMethods.currencyHint")}
            value={form.wise.wise_currency}
            onChange={(e) => setWise("wise_currency", e.target.value)}
            error={err("wise_currency")}
            disabled={disabled}
            maxLength={10}
            required
            fullWidth
          />
          <TextField
            id={`${idPrefix}-wise-email`}
            label={t("paymentMethods.fieldEmail")}
            type="email"
            value={form.wise.wise_email}
            onChange={(e) => setWise("wise_email", e.target.value)}
            error={err("wise_email")}
            disabled={disabled}
            maxLength={255}
            required
            fullWidth
          />
          <TextField
            id={`${idPrefix}-wise-iban`}
            label={t("paymentMethods.fieldIban")}
            value={form.wise.iban}
            onChange={(e) => setWise("iban", e.target.value)}
            disabled={disabled}
            maxLength={100}
            fullWidth
          />
          <TextField
            id={`${idPrefix}-wise-swift-bic`}
            label={t("paymentMethods.fieldSwiftBic")}
            value={form.wise.swift_bic}
            onChange={(e) => setWise("swift_bic", e.target.value)}
            disabled={disabled}
            maxLength={50}
            fullWidth
          />
          <TextField
            id={`${idPrefix}-wise-bank-name`}
            label={t("paymentMethods.fieldBankName")}
            value={form.wise.bank_name}
            onChange={(e) => setWise("bank_name", e.target.value)}
            disabled={disabled}
            maxLength={500}
            fullWidth
          />
          <Textarea
            id={`${idPrefix}-wise-bank-address`}
            label={t("paymentMethods.fieldBankAddress")}
            value={form.wise.bank_address}
            onChange={(e) => setWise("bank_address", e.target.value)}
            disabled={disabled}
            rows={3}
          />
          <Textarea
            id={`${idPrefix}-wise-note`}
            label={t("paymentMethods.fieldNote")}
            value={form.wise.note}
            onChange={(e) => setWise("note", e.target.value)}
            disabled={disabled}
            rows={3}
          />
        </Stack>
      )}
    </Stack>
  );
}
