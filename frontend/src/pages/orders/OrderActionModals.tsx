/**
 * 発送の記録・トラブル・トラブル解除・仕入れの確定の取り消し・キャンセル（invoice-order-link 便2-UI・§4-2）。
 * どれも送っている間は押せない形にし、二重に送らない。
 */
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "../../components/Button";
import { LoadingBlock } from "../../components/loading";
import { Modal } from "../../components/Modal";
import { Textarea } from "../../components/Textarea";
import { TextField } from "../../components/TextField";
import { api, ApiError } from "../../lib/api";
import { useInvalidateApi } from "../../lib/query/apiQuery";

export type OrderActionKind = "ship" | "trouble" | "resolve" | "unconfirm" | "cancel";

export interface OrderAction {
  kind: OrderActionKind;
  orderId: number;
  orderNumber: string;
  status: string;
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
  const { kind, orderId } = action;
  const [tracking, setTracking] = useState("");
  // 発送の記録は、配送の表の番号を読んでから入力させる（D68）
  const [loading, setLoading] = useState(kind === "ship");
  const [loadError, setLoadError] = useState<unknown>(null);
  const [reason, setReason] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);

  useEffect(() => {
    if (kind !== "ship") return;
    let cancelled = false;
    const load = async () => {
      try {
        const data = await api.get<{ tracking_number: string | null }>(`/orders/${orderId}/shipping`);
        if (!cancelled) setTracking(data.tracking_number ?? "");
      } catch (e) {
        // 404 は配送の表がまだ無いだけ。ほかの失敗は空の番号と見なさない
        if (!cancelled && !(e instanceof ApiError && e.status === 404)) setLoadError(e);
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [kind, orderId]);

  const loadFailed = loadError !== null;
  const body = kind === "ship" ? { tracking_number: tracking.trim() } : kind === "trouble" ? { reason: reason.trim() } : {};
  const ready =
    kind === "ship"
      ? !loading && !loadFailed && tracking.trim() !== ""
      : kind === "trouble"
        ? reason.trim() !== ""
        : true;
  // 送っている間は Esc・背景・×・やめるのどれでも閉じない
  const requestClose = () => {
    if (!lock.current) onClose();
  };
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
    <Modal open onClose={requestClose} title={`${t(`orders.actions.${kind}Title`)} — ${action.orderNumber}`} size="sm">
      <form onSubmit={(e) => void submit(e)}>
        {error && <div className="error-message" role="alert">{error}</div>}
        {loadFailed && (
          <div className="error-message" role="alert">
            {loadError instanceof Error ? loadError.message : t("common.fetchError")}
          </div>
        )}
        {message && <p>{message}</p>}
        {kind === "ship" && loading && <LoadingBlock label={t("common.loading")} />}
        {kind === "ship" && !loading && !loadFailed && (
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
          <Button type="button" variant="secondary" size="md" onClick={requestClose} disabled={sending}>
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
