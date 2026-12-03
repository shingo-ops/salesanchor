/**
 * プランを足す・直す Modal（ADR-1061 便2b。design.md §3-4d）。作るときと直すときで同じ部品。
 * 直すときは直せない欄（コード・請求の種類）を disabled で見せる。誤りは Modal の中の Callout に出す。
 */
import { useState } from "react";
import type { FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { Button } from "../../components/Button";
import { Callout } from "../../components/Callout";
import { Checkbox } from "../../components/Checkbox";
import { Modal } from "../../components/Modal";
import { Select } from "../../components/Select";
import { Stack } from "../../components/Stack";
import { TextField } from "../../components/TextField";
import { Toggle } from "../../components/Toggle";
import {
  BILLING_CHOICES,
  BILLING_LABEL_KEY,
  EMPTY_PLAN_FORM,
  errorMessageKey,
  hasBlankNumber,
  planCreateBody,
  planFormFrom,
  planUpdateBody,
} from "./saProductsForm";
import type { BillingChoice, FeatureKey, PlanFormValues, SaPlan } from "./saProductsForm";

/** 含む機能の2つ。並びは ja.json の features の塊と同じ（機能の一覧の正本は表の CHECK と API の型） */
const FEATURE_ROWS: FeatureKey[] = ["inventory_view", "sheet_distribution"];

interface SaPlanModalProps {
  productId: number;
  /** 直すときは対象のプラン。足すときは省く */
  plan?: SaPlan;
  onClose: () => void;
  /** 保存に成功したとき。成功の文の文言キーを渡す（一覧の読み直しは呼び出し側） */
  onSaved: (messageKey: string) => Promise<void>;
}

export function SaPlanModal({ productId, plan, onClose, onSaved }: SaPlanModalProps) {
  const { t } = useTranslation();
  const editing = plan !== undefined;
  const [values, setValues] = useState<PlanFormValues>(plan ? planFormFrom(plan) : EMPTY_PLAN_FORM);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const activeId = "sa-plan-active";

  const update = <K extends keyof PlanFormValues>(key: K, value: PlanFormValues[K]) =>
    setValues((prev) => ({ ...prev, [key]: value }));

  const toggleFeature = (key: FeatureKey, checked: boolean) =>
    setValues((prev) => ({
      ...prev,
      featureKeys: checked ? [...prev.featureKeys.filter((k) => k !== key), key] : prev.featureKeys.filter((k) => k !== key),
    }));

  const save = async () => {
    setError("");
    if (hasBlankNumber(values.unitPriceJpy)) {
      setError(t("superAdmin.saProducts.errorRequired"));
      return;
    }
    setSaving(true);
    try {
      if (plan) {
        await api.put(`/super-admin/sa-plans/${plan.id}`, planUpdateBody(values));
      } else {
        await api.post(`/super-admin/sa-products/${productId}/plans`, planCreateBody(values));
      }
      await onSaved(editing ? "superAdmin.saProducts.editPlanSuccess" : "superAdmin.saProducts.addPlanSuccess");
    } catch (err) {
      const detail = err instanceof ApiError ? err.responseDetail : undefined;
      setError(t(errorMessageKey(err instanceof ApiError ? err.status : undefined, detail)));
      setSaving(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void save();
  };

  const billingOptions = BILLING_CHOICES.map((choice) => ({ value: choice, label: t(BILLING_LABEL_KEY[choice]) }));

  return (
    <Modal
      open
      onClose={onClose}
      title={t(editing ? "superAdmin.saProducts.planEditTitle" : "superAdmin.saProducts.planAddTitle")}
      footer={
        <>
          <Button variant="secondary" type="button" onClick={onClose} disabled={saving}>
            {t("common.cancel")}
          </Button>
          <Button
            variant="primary"
            type="button"
            loading={saving}
            onClick={() => void save()}
            data-testid="sa-plan-save-btn"
          >
            {t("common.save")}
          </Button>
        </>
      }
    >
      <form onSubmit={handleSubmit} data-testid="sa-plan-form">
        <Stack gap="3">
          {error && (
            <Callout variant="warning" title={t("superAdmin.saProducts.errorTitle")}>
              {error}
            </Callout>
          )}
          <TextField
            label={t("superAdmin.saProducts.fieldCode")}
            helperText={t("superAdmin.saProducts.fieldCodeHint")}
            value={values.code}
            onChange={(e) => update("code", e.target.value)}
            disabled={editing}
            required
            fullWidth
          />
          <TextField
            label={t("superAdmin.saProducts.fieldName")}
            value={values.name}
            onChange={(e) => update("name", e.target.value)}
            maxLength={100}
            required
            fullWidth
          />
          <Select
            label={t("superAdmin.saProducts.fieldBillingType")}
            options={billingOptions}
            value={values.billing}
            onChange={(e) => update("billing", e.target.value as BillingChoice)}
            disabled={editing}
            required
            fullWidth
          />
          <TextField
            label={t("superAdmin.saProducts.fieldPrice")}
            type="number"
            min="0"
            step="1"
            value={values.unitPriceJpy}
            onChange={(e) => update("unitPriceJpy", e.target.value)}
            required
            fullWidth
          />
          <Stack gap="1">
            <span>{t("superAdmin.saProducts.fieldFeatures")}</span>
            {FEATURE_ROWS.map((key) => (
              <Checkbox
                key={key}
                label={t(`superAdmin.saProducts.features.${key}`)}
                checked={values.featureKeys.includes(key)}
                onChange={(e) => toggleFeature(key, e.target.checked)}
              />
            ))}
          </Stack>
          {editing && (
            <div className="form-group">
              <label htmlFor={activeId}>{t("superAdmin.saProducts.fieldActive")}</label>
              <Toggle id={activeId} checked={values.isActive} onCheckedChange={(next) => update("isActive", next)} />
            </div>
          )}
        </Stack>
      </form>
    </Modal>
  );
}
