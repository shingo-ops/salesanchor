/**
 * OrderFinancialPanel — ADR-021 Phase 2 / Sprint 2: 売上情報フォーム。
 *
 * 単一の受注に紐づく order_financials を取得・編集するモーダル。
 * 既存売上情報があれば PATCH、なければ POST で新規登録する。
 *
 * 親 (`OrdersPage`) は `orderId` を渡すだけ。`onClose` / `onSaved` で
 * 一覧側の再取得を引き起こす。
 */

import { FormEvent, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../lib/api";
import { Modal } from "./Modal";
import { Button } from "./Button";
import { TextareaControl } from "./Textarea";
import { TextField, TextFieldControl } from "./TextField";
import { SectionCard } from "./SectionCard";
import { LoadingBlock } from "./loading";

export interface OrderFinancialDto {
  id: number;
  order_id: number;
  tenant_id: number;
  // null は「まだ無い」か「見る権限が無い」。画面は「-」で出す
  revenue_amount: number | null;
  purchase_cost: number | null;
  purchase_shipping: number | null;
  paypal_fee: number | null;
  wise_fee: number | null;
  exchange_fee: number | null;
  outsource_fee: number | null;
  packing_fee: number | null;
  ad_cost: number | null;
  return_fee: number | null;
  refund_amount: number | null;
  commission_base_amount: number | null;
  tax_refund: number | null;
  notes: string | null;
  cost_total: number | null;
  gross_profit: number | null;
  gross_profit_rate: number | null;
  operating_profit_with_tax_refund: number | null;
  // 請求書から作った注文。売上と仕入れの金額は手で書けない
  amounts_from_invoice?: boolean;
  has_invoice?: boolean;
  missing_costs?: string[] | null;
}

interface OrderCostsDto {
  payment_fee: string | number | null;
  payment_fee_currency: string | null;
  purchase_shipping: string | number | null;
  shipping_fee: string | number | null;
  shipping_fee_confirmed: boolean;
}

const INVOICE_LOCKED_FIELDS: (keyof OrderFinancialDto)[] = ["revenue_amount", "purchase_cost"];
// 請求書のある注文では出さない欄（正本がほかにある。費用は下の3つの欄で直す）
const INVOICE_HIDDEN_FIELDS: (keyof OrderFinancialDto)[] = [
  "purchase_shipping", "paypal_fee", "tax_refund", "commission_base_amount",
];

const COST_KEYS = ["payment_fee", "purchase_shipping", "shipping_fee"] as const;
type CostKey = (typeof COST_KEYS)[number];
const emptyCosts: Record<CostKey, string> = { payment_fee: "", purchase_shipping: "", shipping_fee: "" };

const costText = (v: string | number | null): string => (v === null ? "" : String(Number(v)));

interface Props {
  orderId: number;
  orderNumber: string;
  /** 売上情報がまだ無い注文のための値（あれば取得した値が先） */
  amountsFromInvoice?: boolean;
  /** 売上情報がまだ無い注文の、入力待ちの費用（あれば取得した値が先） */
  missingCosts?: string[];
  onClose: () => void;
  onSaved?: (financial: OrderFinancialDto) => void;
}

// 入力対象カラムをラベルキー付きで定義（OrderFlow Manager 順）
const INPUT_FIELDS: { key: keyof OrderFinancialDto; labelKey: string }[] = [
  { key: "revenue_amount", labelKey: "financial.revenue_amount" },
  { key: "purchase_cost", labelKey: "financial.purchase_cost" },
  { key: "purchase_shipping", labelKey: "financial.purchase_shipping" },
  { key: "paypal_fee", labelKey: "financial.paypal_fee" },
  { key: "wise_fee", labelKey: "financial.wise_fee" },
  { key: "exchange_fee", labelKey: "financial.exchange_fee" },
  { key: "outsource_fee", labelKey: "financial.outsource_fee" },
  { key: "packing_fee", labelKey: "financial.packing_fee" },
  { key: "ad_cost", labelKey: "financial.ad_cost" },
  { key: "return_fee", labelKey: "financial.return_fee" },
  { key: "refund_amount", labelKey: "financial.refund_amount" },
  { key: "commission_base_amount", labelKey: "financial.commission_base_amount" },
  { key: "tax_refund", labelKey: "financial.tax_refund" },
];

type FormState = Record<(typeof INPUT_FIELDS)[number]["key"], string>;

const emptyForm: FormState = INPUT_FIELDS.reduce(
  (acc, f) => ({ ...acc, [f.key]: "" }),
  {} as FormState,
);

const fmtJPY = (n: number | null | undefined): string => {
  if (n === null || n === undefined) return "-";
  return Number(n).toLocaleString("ja-JP", {
    style: "currency",
    currency: "JPY",
    maximumFractionDigits: 0,
  });
};

const fmtRate = (n: number | null | undefined): string => {
  if (n === null || n === undefined) return "-";
  return `${(Number(n) * 100).toFixed(1)}%`;
};

export default function OrderFinancialPanel({
  orderId,
  orderNumber,
  amountsFromInvoice = false,
  missingCosts,
  onClose,
  onSaved,
}: Props) {
  const { t } = useTranslation();
  const [existing, setExisting] = useState<OrderFinancialDto | null>(null);
  const fromInvoice = existing?.amounts_from_invoice ?? amountsFromInvoice;
  const [form, setForm] = useState<FormState>(emptyForm);
  const [notes, setNotes] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  /** 人が直した欄。サーバーが null で返した金額は、直していなければ送らない */
  const [edited, setEdited] = useState<ReadonlySet<string>>(new Set());
  const [costs, setCosts] = useState<OrderCostsDto | null>(null);
  const [costForm, setCostForm] = useState<Record<CostKey, string>>(emptyCosts);
  const [costEdited, setCostEdited] = useState<ReadonlySet<CostKey>>(new Set());
  const hasInvoice = Boolean(existing?.has_invoice) || Boolean(costs?.payment_fee_currency);
  const fields = hasInvoice ? INPUT_FIELDS.filter((f) => !INVOICE_HIDDEN_FIELDS.includes(f.key)) : INPUT_FIELDS;
  const missing = existing?.missing_costs ?? missingCosts ?? [];

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      setError("");
      try {
        const data = await api.get<OrderCostsDto>(`/orders/${orderId}/costs`);
        if (!cancelled && data?.payment_fee_currency) {
          setCosts(data);
          setCostForm({
            payment_fee: costText(data.payment_fee),
            purchase_shipping: costText(data.purchase_shipping),
            shipping_fee: costText(data.shipping_fee),
          });
        }
      } catch {
        // 見る権限が無い時などは費用の欄を出さない
      }
      try {
        const data = await api.get<OrderFinancialDto>(
          `/orders/${orderId}/financial`,
        );
        if (cancelled) return;
        setExisting(data);
        setForm(
          INPUT_FIELDS.reduce((acc, f) => {
            const v = data[f.key];
            // 数値 0 は空欄表示（読みやすさ、spec の UI 要件）
            const display = v === 0 || v === null ? "" : String(v);
            return { ...acc, [f.key]: display };
          }, {} as FormState),
        );
        setNotes(data.notes ?? "");
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) {
          // 新規登録モード
          if (!cancelled) {
            setExisting(null);
            setForm(emptyForm);
            setNotes("");
          }
        } else {
          if (!cancelled) {
            setError(e instanceof Error ? e.message : t("common.fetchError"));
          }
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    load();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orderId]);

  const buildPayload = (): Record<string, number | string | null> => {
    const payload: Record<string, number | string | null> = {};
    for (const f of INPUT_FIELDS) {
      if (fromInvoice && INVOICE_LOCKED_FIELDS.includes(f.key)) continue;
      if (hasInvoice && INVOICE_HIDDEN_FIELDS.includes(f.key)) continue;
      if (existing && existing[f.key] === null && !edited.has(f.key)) continue;
      const raw = form[f.key].trim();
      payload[f.key] = raw === "" ? 0 : Number(raw);
    }
    payload.notes = notes.trim() === "" ? null : notes;
    return payload;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setSaving(true);
    try {
      // 費用は、直して値を入れた欄だけを送る（空は送らない）
      const costPayload = Object.fromEntries(
        COST_KEYS.filter((k) => costEdited.has(k) && costForm[k].trim() !== "").map((k) => [k, Number(costForm[k])]),
      );
      if (hasInvoice && Object.keys(costPayload).length > 0) {
        await api.patch(`/orders/${orderId}/costs`, costPayload);
      }
      const payload = buildPayload();
      let saved: OrderFinancialDto;
      if (existing) {
        saved = await api.patch<OrderFinancialDto>(
          `/orders/${orderId}/financial`,
          payload,
        );
      } else {
        saved = await api.post<OrderFinancialDto>(
          `/orders/${orderId}/financial`,
          payload,
        );
      }
      onSaved?.(saved);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.saveError"));
    } finally {
      setSaving(false);
    }
  };

  // プレビュー: 入力中の値で導出列を即時計算（保存前に粗利を見せる）
  const preview = useMemo(() => {
    const num = (s: string) => {
      const n = Number(s);
      return Number.isFinite(n) ? n : 0;
    };
    const revenue = num(form.revenue_amount);
    const cost =
      num(form.purchase_cost) +
      num(form.purchase_shipping) +
      num(form.paypal_fee) +
      num(form.wise_fee) +
      num(form.exchange_fee) +
      num(form.outsource_fee) +
      num(form.packing_fee) +
      num(form.ad_cost) +
      num(form.return_fee) +
      num(form.refund_amount);
    const gross = revenue - cost;
    const rate = revenue === 0 ? null : gross / revenue;
    const op = gross + num(form.tax_refund);
    return { cost, gross, rate, op };
  }, [form]);

  // 空で届いた値から作る欄は「-」
  const costEmpty = existing !== null && existing.purchase_cost === null;
  const profitEmpty = costEmpty || (existing !== null && existing.revenue_amount === null);

  // 請求書から作った注文は画面で計算せず、サーバーの値をそのまま出す（手数料の引き方が一覧と違うため）
  const summary = fromInvoice || hasInvoice
    ? {
        cost: existing?.cost_total ?? null,
        gross: existing?.gross_profit ?? null,
        rate: existing?.gross_profit_rate ?? null,
        op: existing?.operating_profit_with_tax_refund ?? null,
      }
    : {
        cost: costEmpty ? null : preview.cost,
        gross: profitEmpty ? null : preview.gross,
        rate: profitEmpty ? null : preview.rate,
        op: profitEmpty ? null : preview.op,
      };

  return (
    <Modal open={true} onClose={onClose} title={`${t("orders.financial")} — ${orderNumber}`} size="lg">
        {loading ? (
          <LoadingBlock />
        ) : (
          <form onSubmit={handleSubmit}>
            {error && <div className="error-message">{error}</div>}
            {fromInvoice && <p data-testid="fin-from-invoice">{t("financial.fromInvoice")}</p>}
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(2, 1fr)",
                gap: "var(--space-2) var(--space-4)",
              }}
            >
              {fields.map((f) => (
                <div className="form-group" key={f.key}>
                  <label>{t(f.labelKey)}</label>
                  {fromInvoice && INVOICE_LOCKED_FIELDS.includes(f.key) ? (
                    <span data-testid={`fin-input-${f.key}`}>
                      {fmtJPY((existing?.[f.key] ?? null) as number | null)}
                    </span>
                  ) : (
                    <TextFieldControl
                      type="number"
                      min="0"
                      step="1"
                      inputMode="numeric"
                      value={form[f.key]}
                      onChange={(ev) => {
                        setEdited((prev) => new Set(prev).add(f.key));
                        setForm({ ...form, [f.key]: ev.target.value });
                      }}
                      aria-label={t(f.labelKey)}
                      data-testid={`fin-input-${f.key}`}
                    />
                  )}
                </div>
              ))}
            </div>
            {hasInvoice && costs && (
              <SectionCard title={t("financial.costsHeading")}>
                {COST_KEYS.map((key) =>
                  key === "shipping_fee" && costs.shipping_fee_confirmed ? (
                    <p key={key} data-testid="fin-shipping-confirmed">
                      {t("financial.shippingConfirmed", { amount: fmtJPY(Number(costs.shipping_fee)) })}
                    </p>
                  ) : (
                    <TextField
                      key={key}
                      type="number"
                      min="0"
                      step={key === "payment_fee" ? "0.01" : "1"}
                      inputMode={key === "payment_fee" ? "decimal" : "numeric"}
                      label={t(`financial.cost_${key}`, { currency: costs.payment_fee_currency })}
                      helperText={t("financial.costZeroHint")}
                      fullWidth
                      value={costForm[key]}
                      onChange={(ev) => {
                        setCostEdited((prev) => new Set(prev).add(key));
                        setCostForm((prev) => ({ ...prev, [key]: ev.target.value }));
                      }}
                      data-testid={`fin-cost-${key}`}
                    />
                  ),
                )}
              </SectionCard>
            )}
            <div className="form-group">
              <label>{t("common.notes")}</label>
              <TextareaControl
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                aria-label={t("financial.notesAriaLabel")}
              />
            </div>
            <div
              className="financial-summary"
              style={{
                marginTop: "var(--space-3)",
                padding: "var(--space-3)",
                background: "var(--bg-subtle)",
                borderRadius: "var(--radius-md)",
                display: "grid",
                gridTemplateColumns: "repeat(2, 1fr)",
                rowGap: "0.25rem",
                columnGap: "1rem",
              }}
              data-testid="fin-preview"
            >
              <span>{t("financial.costTotal")}</span>
              <span data-testid="fin-cost-total">{fmtJPY(summary.cost)}</span>
              <span>
                <strong>{t("financial.grossProfit")}</strong>
              </span>
              <span data-testid="fin-gross-profit">
                <strong>
                  {missing.length > 0
                    ? t("financial.waitingCosts", {
                        names: missing.map((name) => t(`financial.missing.${name}`)).join(t("financial.missingSeparator")),
                      })
                    : fmtJPY(summary.gross)}
                </strong>
              </span>
              <span>{t("financial.grossProfitRate")}</span>
              <span data-testid="fin-gross-profit-rate">
                {fmtRate(summary.rate)}
              </span>
              {!hasInvoice && (
                <>
                  <span>{t("financial.operatingProfit")}</span>
                  <span data-testid="fin-operating-profit">
                    {fmtJPY(summary.op)}
                  </span>
                </>
              )}
            </div>
            <div className="form-actions" style={{ marginTop: "var(--space-4)" }}>
              <Button
                type="button"
                variant="secondary"
                onClick={onClose}
                disabled={saving}
              >
                {t("common.cancel")}
              </Button>
              <Button
                type="submit"
                variant="primary"
                disabled={saving}
                loading={saving}
                data-testid="fin-save"
              >
                {existing ? t("common.update") : t("common.register")}
              </Button>
            </div>
          </form>
        )}
    </Modal>
  );
}
