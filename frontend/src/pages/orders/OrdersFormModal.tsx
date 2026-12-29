/**
 * 受注管理 — 編集モーダル（メモだけ。配送業者・追跡番号・発送先は配送の窓で直す（D68））。
 * 商品・数・金額・状態は請求書と受注の流れで決まるので、ここでは直せない（D17・D29）。
 */

import { FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Modal } from "../../components/Modal";
import { Button } from "../../components/Button";
import { TextareaControl } from "../../components/Textarea";
import type { EditForm } from "./orders.types";

interface Props {
  open: boolean;
  orderNumber: string;
  form: EditForm;
  setForm: (f: EditForm) => void;
  onClose: () => void;
  handleSubmit: (e: FormEvent) => void;
}

export function OrdersFormModal({ open, orderNumber, form, setForm, onClose, handleSubmit }: Props) {
  const { t } = useTranslation();

  return (
    <Modal open={open} onClose={onClose} title={t("orders.editOrder")} size="md">
      <form onSubmit={handleSubmit}>
        <p>{t("orders.orderNumber")}: <strong>{orderNumber}</strong></p>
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
