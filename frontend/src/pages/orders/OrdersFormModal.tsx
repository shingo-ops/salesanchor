/**
 * 受注管理 — 編集モーダル（メモ・配送業者・追跡番号・発送先の国だけ）。
 * 商品・数・金額・状態は請求書と受注の流れで決まるので、ここでは直せない（D17・D29）。
 */

import { FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Modal } from "../../components/Modal";
import { Button } from "../../components/Button";
import { TextareaControl } from "../../components/Textarea";
import { TextFieldControl } from "../../components/TextField";
import type { EditForm, EditField } from "./orders.types";

interface Props {
  open: boolean;
  orderNumber: string;
  form: EditForm;
  setForm: (f: EditForm) => void;
  onClose: () => void;
  handleSubmit: (e: FormEvent) => void;
}

const TEXT_INPUTS: { key: Exclude<EditField, "notes">; labelKey: string; maxLength: number }[] = [
  { key: "shipping_carrier", labelKey: "orders.shippingCarrier", maxLength: 50 },
  { key: "tracking_number", labelKey: "orders.trackingNumber", maxLength: 200 },
  { key: "shipping_country", labelKey: "orders.shippingCountry", maxLength: 100 },
];

export function OrdersFormModal({ open, orderNumber, form, setForm, onClose, handleSubmit }: Props) {
  const { t } = useTranslation();

  return (
    <Modal open={open} onClose={onClose} title={t("orders.editOrder")} size="md">
      <form onSubmit={handleSubmit}>
        <p>{t("orders.orderNumber")}: <strong>{orderNumber}</strong></p>
        {TEXT_INPUTS.map((input) => (
          <div className="form-group" key={input.key}>
            <label>{t(input.labelKey)}</label>
            <TextFieldControl
              maxLength={input.maxLength}
              aria-label={t(input.labelKey)}
              data-testid={`order-edit-${input.key}`}
              value={form[input.key]}
              onChange={(e) => setForm({ ...form, [input.key]: e.target.value })}
            />
          </div>
        ))}
        <div className="form-group">
          <label>{t("common.notes")}</label>
          <TextareaControl
            aria-label={t("common.notes")}
            data-testid="order-edit-notes"
            maxLength={5000}
            value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
          />
        </div>
        <div className="form-actions">
          <Button type="button" variant="secondary" size="md" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button type="submit" variant="primary" size="md">
            {t("common.update")}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
