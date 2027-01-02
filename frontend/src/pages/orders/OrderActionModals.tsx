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
import { usePermissions } from "../../hooks/usePermissions";
import { api, ApiError } from "../../lib/api";
import { useInvalidateApi } from "../../lib/query/apiQuery";
import { costInvalid, costValue } from "./orderSourcing";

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
  const { hasPermission } = usePermissions();
  const canViewCost = hasPermission("orders.view_cost");
  const [shippingFee, setShippingFee] = useState("");
  // 円に直せる確定送料。あれば欄を出さず、その額を見せる（見る権限が無い人には分からないので欄を出す）
  const [confirmedFee, setConfirmedFee] = useState<number | null>(null);

  useEffect(() => {
    if (kind !== "ship") return;
    let cancelled = false;
    const load = async () => {
      if (canViewCost) {
        try {
          const costs = await api.get<{ shipping_fee: string | number | null; shipping_fee_confirmed: boolean }>(
            `/orders/${orderId}/costs`,
          );
          if (!cancelled && costs?.shipping_fee_confirmed) setConfirmedFee(Number(costs.shipping_fee));
        } catch {
          // 読めない時は欄を出す（確定送料がある時、サーバーは入力した値を書かない）
        }
      }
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
  }, [kind, orderId, canViewCost]);

  const loadFailed = loadError !== null;
  const shippingValue = costValue(shippingFee);
  const body =
    kind === "ship"
      ? { tracking_number: tracking.trim(), ...(confirmedFee === null ? { shipping_fee: shippingValue } : {}) }
      : kind === "trouble"
        ? { reason: reason.trim() }
        : {};
  const ready =
    kind === "ship"
      ? !loading && !loadFailed && tracking.trim() !== "" && (confirmedFee !== null || shippingValue !== null)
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
        {kind === "ship" && !loading && !loadFailed && confirmedFee !== null && (
          <p data-testid="action-shipping-confirmed">
            {t("financial.shippingConfirmed", { amount: `¥${confirmedFee.toLocaleString("ja-JP")}` })}
          </p>
        )}
        {kind === "ship" && !loading && !loadFailed && confirmedFee === null && (
          <TextField
            label={t("financial.costShippingFee")}
            helperText={t("financial.costZeroHint")}
            error={costInvalid(shippingFee) ? t("orders.sourcing.costInteger") : undefined}
            fullWidth
            type="number"
            min={0}
            step={1}
            inputMode="numeric"
            value={shippingFee}
            onChange={(e) => setShippingFee(e.target.value)}
            data-testid="action-shipping-fee"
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
