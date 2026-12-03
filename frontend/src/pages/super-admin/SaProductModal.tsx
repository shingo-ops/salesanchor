/**
 * 商材を足す・直す Modal（ADR-1061 便2b。design.md §3-4d）。作るときと直すときで同じ部品。
 * 直すときは直せない欄（コード・発行元の会社）を disabled で見せる。誤りは Modal の中の Callout に出す。
 */
import { useState } from "react";
import type { FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { Button } from "../../components/Button";
import { Callout } from "../../components/Callout";
import { Modal } from "../../components/Modal";
import { Select } from "../../components/Select";
import { Stack } from "../../components/Stack";
import { TextField } from "../../components/TextField";
import { Toggle } from "../../components/Toggle";
import { EMPTY_PRODUCT_FORM, errorMessageKey, hasBlankNumber, productCreateBody, productFormFrom, productUpdateBody } from "./saProductsForm";
import type { ProductFormValues, SaProduct, Seller } from "./saProductsForm";

interface SaProductModalProps {
  /** 直すときは対象の商材。足すときは省く */
  product?: SaProduct;
  sellers: Seller[];
  onClose: () => void;
  /** 保存に成功したとき。成功の文の文言キーを渡す（一覧の読み直しは呼び出し側） */
  onSaved: (messageKey: string) => Promise<void>;
}

export function SaProductModal({ product, sellers, onClose, onSaved }: SaProductModalProps) {
  const { t } = useTranslation();
  const editing = product !== undefined;
  const [values, setValues] = useState<ProductFormValues>(product ? productFormFrom(product) : EMPTY_PRODUCT_FORM);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const activeId = "sa-product-active";

  const update = <K extends keyof ProductFormValues>(key: K, value: ProductFormValues[K]) =>
    setValues((prev) => ({ ...prev, [key]: value }));

  const save = async () => {
    setError("");
    if (hasBlankNumber(values.defaultPaymentDays, ...(product ? [] : [values.sellerTenantId]))) {
      setError(t("superAdmin.saProducts.errorRequired"));
      return;
    }
    setSaving(true);
    try {
      if (product) {
        await api.put(`/super-admin/sa-products/${product.id}`, productUpdateBody(values));
      } else {
        await api.post("/super-admin/sa-products", productCreateBody(values));
      }
      await onSaved(editing ? "superAdmin.saProducts.editProductSuccess" : "superAdmin.saProducts.addProductSuccess");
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

  const sellerOptions = sellers.map((s) => ({
    value: String(s.id),
    label: s.tenant_name,
    disabled: s.is_active === false,
  }));

  return (
    <Modal
      open
      onClose={onClose}
      title={t(editing ? "superAdmin.saProducts.productEditTitle" : "superAdmin.saProducts.productAddTitle")}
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
            data-testid="sa-product-save-btn"
          >
            {t("common.save")}
          </Button>
        </>
      }
    >
      <form onSubmit={handleSubmit} data-testid="sa-product-form">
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
            label={t("superAdmin.saProducts.fieldSeller")}
            options={sellerOptions}
            placeholder={t("superAdmin.saProducts.fieldSellerPlaceholder")}
            value={values.sellerTenantId}
            onChange={(e) => update("sellerTenantId", e.target.value)}
            disabled={editing}
            required
            fullWidth
          />
          <TextField
            label={t("superAdmin.saProducts.fieldPaymentDays")}
            type="number"
            min="1"
            max="90"
            step="1"
            value={values.defaultPaymentDays}
            onChange={(e) => update("defaultPaymentDays", e.target.value)}
            required
            fullWidth
          />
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
