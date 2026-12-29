/**
 * 発送の記録・トラブル・トラブル解除・仕入れの確定の取り消し・キャンセル（invoice-order-link 便2-UI・§4-2）。
 * どれも送っている間は押せない形にし、二重に送らない。
 */
import { useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "../../components/Button";
import { Modal } from "../../components/Modal";
import { Textarea } from "../../components/Textarea";
import { TextField } from "../../components/TextField";
import { api } from "../../lib/api";
import { useInvalidateApi } from "../../lib/query/apiQuery";

export type OrderActionKind = "ship" | "trouble" | "resolve" | "unconfirm" | "cancel";

export interface OrderAction {
  kind: OrderActionKind;
  orderId: number;
  orderNumber: string;
  status: string;
  trackingNumber: string | null;
}

const TROUBLE_MAX = 1000;

const PATHS: Record<OrderActionKind, string> = {
  ship: "ship",
  trouble: "trouble",
  resolve: "trouble/resolve",
  unconfirm: "purchase/unconfirm",
  cancel: "cancel",
};

interface Props {
  action: OrderAction;
  onClose: () => void;
}

export function OrderActionModal({ action, onClose }: Props) {
  const { t } = useTranslation();
  const invalidate = useInvalidateApi();
  const [tracking, setTracking] = useState(action.trackingNumber ?? "");
  const [reason, setReason] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);

  const { kind } = action;
  const body = kind === "ship" ? { tracking_number: tracking.trim() } : kind === "trouble" ? { reason: reason.trim() } : {};
  const ready = kind === "ship" ? tracking.trim() !== "" : kind === "trouble" ? reason.trim() !== "" : true;
  const message =
    kind === "cancel"
      ? t(action.status === "awaiting_payment" ? "orders.actions.cancelUnpaid" : "orders.actions.cancelPaid")
      : kind === "resolve"
        ? t("orders.actions.resolveMessage")
        : kind === "unconfirm"
          ? t("orders.actions.unconfirmMessage")
          : "";

  const reload = () => {
    void invalidate(["orders"]);
    void invalidate(["own-inventory"]);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (lock.current || !ready) return;
    lock.current = true;
    setSending(true);
    setError("");
    try {
      await api.post(`/orders/${action.orderId}/${PATHS[kind]}`, body);
      reload();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.saveError"));
      // ほかの人が状態を変えた時などに、一覧を新しくする
      reload();
    } finally {
      lock.current = false;
      setSending(false);
    }
  };

  return (
    <Modal open onClose={onClose} title={`${t(`orders.actions.${kind}Title`)} — ${action.orderNumber}`} size="sm">
      <form onSubmit={(e) => void submit(e)}>
        {error && <div className="error-message" role="alert">{error}</div>}
        {message && <p>{message}</p>}
        {kind === "ship" && (
          <TextField
            label={t("orders.actions.trackingNumber")}
            fullWidth
            maxLength={200}
            value={tracking}
            onChange={(e) => setTracking(e.target.value)}
            data-testid="action-tracking"
          />
        )}
        {kind === "trouble" && (
          <Textarea
            label={t("orders.actions.reason")}
            fullWidth
            maxLength={TROUBLE_MAX}
            required
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            data-testid="action-reason"
          />
        )}
        <div className="form-actions">
          <Button type="button" variant="secondary" size="md" onClick={onClose} disabled={sending}>
            {t("common.close")}
          </Button>
          <Button
            type="submit"
            variant={kind === "cancel" ? "danger" : "primary"}
            size="md"
            disabled={!ready || sending}
            loading={sending}
            data-testid="action-confirm"
          >
            {t(`orders.actions.${kind}Confirm`)}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
