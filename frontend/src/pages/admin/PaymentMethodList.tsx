/**
 * 請求書に載せる振込先の一覧と、足す・直す・消す（ADR-1061 便2-2c3。design.md §3-4f）。
 *
 * 正本は会社ごとの振込先の3表。画面は一覧の口を読むだけで、値を他に写さない。
 * 国内用・海外用のタブで分ける。直すと新しい版になり id が変わる（一覧を読み直す）。
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ApiError, api } from "../../lib/api";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import ConfirmModal from "../../components/ConfirmModal";
import { EmptyState } from "../../components/EmptyState";
import { Modal } from "../../components/Modal";
import { SectionCard } from "../../components/SectionCard";
import { Stack } from "../../components/Stack";
import { Tabs } from "../../components/Tabs";
import { LoadingBlock } from "../../components/loading";
// `.tsx` を明記する。Mac の大文字・小文字を区別しないファイルシステムでは、
// `paymentMethodForm.ts`（型・変換）を誤って解決しないための境界。
import { PaymentMethodForm } from "./PaymentMethodForm.tsx";
import {
  PAYMENT_METHODS_HEAD,
  PAYMENT_METHODS_PATH,
  emptyPaymentForm,
  lastFour,
  paymentFieldErrorKeys,
  toPaymentForm,
  toPaymentPayload,
  type PaymentFieldErrors,
  type PaymentForm,
  type PaymentMethod,
  type PaymentRegion,
} from "./paymentMethodForm";

interface PaymentMethodListProps {
  canEdit: boolean;
}

export function PaymentMethodList({ canEdit }: PaymentMethodListProps) {
  const { t } = useTranslation();
  const [region, setRegion] = useState<PaymentRegion>("domestic");
  const [editing, setEditing] = useState<PaymentMethod | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<PaymentForm>(emptyPaymentForm);
  const [fieldErrors, setFieldErrors] = useState<PaymentFieldErrors>({});
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState<PaymentMethod | null>(null);
  const [removing, setRemoving] = useState(false);

  const listQ = useApiQuery<PaymentMethod[]>(PAYMENT_METHODS_PATH);
  const invalidate = useInvalidateApi();
  const rows = (listQ.data ?? []).filter((r) => r.region === region);
  const readError = listQ.error ? (listQ.error instanceof Error ? listQ.error.message : t("common.fetchError")) : "";

  const reload = () => invalidate(PAYMENT_METHODS_HEAD);

  const changeRegion = (next: PaymentRegion) => {
    setRegion(next);
    setError("");
  };

  const openAdd = () => {
    setEditing(null);
    setForm(emptyPaymentForm);
    setFieldErrors({});
    setError("");
    setFormOpen(true);
  };

  const openEdit = (row: PaymentMethod) => {
    setEditing(row);
    setForm(toPaymentForm(row));
    setFieldErrors({});
    setError("");
    setFormOpen(true);
  };

  const closeForm = () => {
    setFormOpen(false);
    setEditing(null);
  };

  const handleApiFailure = (err: unknown) => {
    const keys = err instanceof ApiError && err.status === 422 ? paymentFieldErrorKeys(err.responseDetail) : null;
    if (keys) {
      setFieldErrors(keys);
      setError(t("paymentMethods.fixFields"));
      return;
    }
    setError(err instanceof Error ? err.message : t("common.operationError"));
    if (err instanceof ApiError && (err.status === 404 || err.status === 409)) {
      void reload();
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setFieldErrors({});
    setSaving(true);
    try {
      const payload = toPaymentPayload(region, form);
      if (editing) {
        await api.put<PaymentMethod>(`${PAYMENT_METHODS_PATH}/${editing.id}`, payload);
      } else {
        await api.post<PaymentMethod>(PAYMENT_METHODS_PATH, payload);
      }
      await reload();
      closeForm();
    } catch (err) {
      handleApiFailure(err);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleting) return;
    setRemoving(true);
    try {
      await api.delete(`${PAYMENT_METHODS_PATH}/${deleting.id}`);
      setDeleting(null);
      await reload();
    } catch (err) {
      setDeleting(null);
      handleApiFailure(err);
    } finally {
      setRemoving(false);
    }
  };

  return (
    <SectionCard
      title={t("paymentMethods.sectionTitle")}
      actions={
        canEdit ? (
          <Button variant="secondary" size="sm" type="button" onClick={openAdd} data-testid="payment-method-add">
            {t("paymentMethods.add")}
          </Button>
        ) : undefined
      }
    >
      {listQ.isPending ? (
        <LoadingBlock />
      ) : listQ.error ? (
        <div className="error-message">{readError}</div>
      ) : (
        <Stack gap="4">
          <Tabs<PaymentRegion>
            items={[
              { key: "domestic", label: t("paymentMethods.tabDomestic") },
              { key: "overseas", label: t("paymentMethods.tabOverseas") },
            ]}
            activeKey={region}
            onChange={changeRegion}
            variant="underline"
          />
          {!formOpen && error && <div className="error-message">{error}</div>}
          {rows.length === 0 ? (
            <EmptyState size="compact" title={t("paymentMethods.empty")} />
          ) : (
            <Stack gap="3">
              {rows.map((row) => (
                <Stack key={row.id} direction="row" gap="3">
                  <div data-testid={`payment-method-row-${row.id}`}>
                    <strong>{row.display_name}</strong>
                  </div>
                  <Badge variant="info" size="sm">
                    {row.method_type === "bank" ? t("paymentMethods.typeBank") : t("paymentMethods.typeWise")}
                  </Badge>
                  {row.method_type === "wise" && row.wise?.wise_currency && (
                    <Badge variant="neutral" size="sm">{row.wise.wise_currency}</Badge>
                  )}
                  {row.method_type === "bank" && row.bank?.bank_account_number && (
                    <span>{t("paymentMethods.accountTail", { last4: lastFour(row.bank.bank_account_number) })}</span>
                  )}
                  {!row.is_active && <Badge variant="neutral" size="sm">{t("paymentMethods.inactive")}</Badge>}
                  {canEdit && (
                    <Stack direction="row" gap="2">
                      <Button variant="secondary" size="sm" type="button" onClick={() => openEdit(row)}>
                        {t("paymentMethods.edit")}
                      </Button>
                      <Button variant="danger" size="sm" type="button" onClick={() => setDeleting(row)}>
                        {t("paymentMethods.remove")}
                      </Button>
                    </Stack>
                  )}
                </Stack>
              ))}
            </Stack>
          )}
        </Stack>
      )}

      <Modal
        open={formOpen}
        onClose={closeForm}
        title={editing ? t("paymentMethods.modalEditTitle") : t("paymentMethods.modalAddTitle")}
        size="md"
        dismissOnOverlay={false}
      >
        <form className="form" onSubmit={handleSave} data-testid="payment-method-form">
          <Stack gap="4">
            {error && <div className="error-message">{error}</div>}
            <PaymentMethodForm
              idPrefix={`payment-${region}`}
              form={form}
              errors={fieldErrors}
              editing={editing !== null}
              disabled={saving}
              onChange={setForm}
            />
            <div className="form-actions">
              <Button variant="secondary" type="button" onClick={closeForm} disabled={saving}>
                {t("common.cancel")}
              </Button>
              <Button variant="primary" type="submit" loading={saving} disabled={saving} data-testid="payment-method-save">
                {t("common.save")}
              </Button>
            </div>
          </Stack>
        </form>
      </Modal>

      <ConfirmModal
        open={deleting !== null}
        title={t("paymentMethods.deleteTitle")}
        message={t("paymentMethods.deleteMessage")}
        confirmLabel={t("paymentMethods.remove")}
        danger
        confirmLoading={removing}
        onConfirm={() => void handleDelete()}
        onCancel={() => setDeleting(null)}
      />
    </SectionCard>
  );
}
