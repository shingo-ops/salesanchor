/**
 * OwnInventoryFormFields — 自社在庫の入力欄（新規の窓と編集の引き出しで共用）
 *
 * 状態と単位の選択肢はこの部品が取る。保存済みの値が選択肢に無いときは、その名前も足す。
 */
import { useTranslation } from "react-i18next";
import type { components } from "../../api/generated/schema";
import { Select } from "../../components/Select";
import { Textarea } from "../../components/Textarea";
import { TextField } from "../../components/TextField";
import { useApiQuery } from "../../lib/query/apiQuery";

export interface OwnInventoryFormState {
  physical_qty: string;
  unit_price: string;
  condition: string;
  /** 空は単位なし */
  unit: string;
  /** 空は1つ売り */
  bundle_size: string;
  status: string;
  note_ja: string;
  note_en: string;
}

export type OwnInventoryFormErrors = Partial<
  Record<"physical_qty" | "unit_price" | "condition" | "bundle_size", string>
>;

export type OwnInventoryUnitOption = components["schemas"]["OwnInventoryUnitOption"];

interface Props {
  idPrefix: string;
  form: OwnInventoryFormState;
  errors: OwnInventoryFormErrors;
  /** 保存してある状態の名前（編集のとき） */
  savedCondition?: string;
  /** 保存してある単位の名前（編集のとき） */
  savedUnit?: string;
  disabled?: boolean;
  onChange: (field: keyof OwnInventoryFormState, value: string) => void;
}

const STATUS_VALUES = ["active", "inactive", "sold_out"] as const;
const NOTE_MAX_LENGTH = 5000;

export function OwnInventoryFormFields({
  idPrefix, form, errors, savedCondition, savedUnit, disabled, onChange,
}: Props) {
  const { t } = useTranslation();
  const optionsQuery = useApiQuery<string[]>("/own-inventory/condition-options");
  const names = optionsQuery.data ?? [];
  const conditions = savedCondition && !names.includes(savedCondition) ? [savedCondition, ...names] : names;
  const optionsError = optionsQuery.error
    ? (optionsQuery.error instanceof Error ? optionsQuery.error.message : t("common.fetchError"))
    : undefined;

  const unitsQuery = useApiQuery<OwnInventoryUnitOption[]>("/own-inventory/unit-options");
  const units = unitsQuery.data ?? [];
  const unitChoices = savedUnit && !units.some((u) => u.value === savedUnit)
    ? [{ value: savedUnit, label: savedUnit }, ...units]
    : units;
  const unitsError = unitsQuery.error
    ? (unitsQuery.error instanceof Error ? unitsQuery.error.message : t("common.fetchError"))
    : undefined;

  return (
    <>
      <div className="form-group">
        <Select
          id={`${idPrefix}-condition`}
          label={t("ownInventory.col.condition")}
          fullWidth
          disabled={disabled}
          placeholder={t("ownInventory.selectCondition")}
          options={conditions.map((name) => ({ value: name, label: name }))}
          value={form.condition}
          error={errors.condition ?? optionsError}
          onChange={(e) => onChange("condition", e.target.value)}
        />
      </div>
      <div className="form-group">
        <Select
          id={`${idPrefix}-unit`}
          label={t("ownInventory.col.unit")}
          fullWidth
          disabled={disabled}
          options={[{ value: "", label: t("ownInventory.noUnit") }, ...unitChoices]}
          value={form.unit}
          error={unitsError}
          onChange={(e) => onChange("unit", e.target.value)}
        />
        <p className="comp-field__hint">{t("ownInventory.unitHint")}</p>
      </div>
      <div className="form-group">
        <TextField
          id={`${idPrefix}-bundle-size`}
          label={t("ownInventory.col.bundleSize")}
          type="text"
          inputMode="numeric"
          fullWidth
          disabled={disabled}
          value={form.bundle_size}
          helperText={t("ownInventory.bundleSizeHint")}
          error={errors.bundle_size}
          onChange={(e) => onChange("bundle_size", e.target.value)}
        />
      </div>
      <div className="form-group">
        <TextField
          id={`${idPrefix}-qty`}
          label={t("ownInventory.physicalQty")}
          type="text"
          inputMode="numeric"
          fullWidth
          disabled={disabled}
          value={form.physical_qty}
          error={errors.physical_qty}
          onChange={(e) => onChange("physical_qty", e.target.value)}
        />
      </div>
      <div className="form-group">
        <TextField
          id={`${idPrefix}-price`}
          label={t("ownInventory.col.unitPriceCost")}
          type="text"
          inputMode="decimal"
          fullWidth
          disabled={disabled}
          value={form.unit_price}
          error={errors.unit_price}
          onChange={(e) => onChange("unit_price", e.target.value)}
        />
      </div>
      <div className="form-group">
        <Select
          id={`${idPrefix}-status`}
          label={t("ownInventory.col.status")}
          fullWidth
          disabled={disabled}
          options={STATUS_VALUES.map((value) => ({ value, label: t(`ownInventory.status.${value}`) }))}
          value={form.status}
          onChange={(e) => onChange("status", e.target.value)}
        />
      </div>
      <div className="form-group">
        <Textarea
          id={`${idPrefix}-note-ja`}
          label={t("ownInventory.noteJa")}
          fullWidth
          disabled={disabled}
          maxLength={NOTE_MAX_LENGTH}
          value={form.note_ja}
          onChange={(e) => onChange("note_ja", e.target.value)}
        />
      </div>
      <div className="form-group">
        <Textarea
          id={`${idPrefix}-note-en`}
          label={t("ownInventory.noteEn")}
          fullWidth
          disabled={disabled}
          maxLength={NOTE_MAX_LENGTH}
          value={form.note_en}
          onChange={(e) => onChange("note_en", e.target.value)}
        />
      </div>
    </>
  );
}
