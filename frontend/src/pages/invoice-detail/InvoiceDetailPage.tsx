/**
 * 請求書詳細ページ。
 * ステータスアクション（発行/入金/無効化）+ 明細表示。
 *
 * 変更履歴:
 *   2026-04-17: 初版作成（Phase 2）
 */

import { Fragment, useState } from "react";
import { useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { saveBlob } from "../../lib/saveBlob";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { usePermissions } from "../../hooks/usePermissions";
import { getStatusPresentation } from "../../utils/statusPresentation";
import { PageLayout } from "../../components/PageLayout";
import { ContentToolbar } from "../../components/ContentToolbar";
import { Button } from "../../components/Button";
import { ButtonLink } from "../../components/ButtonLink";
import { TextField, TextFieldControl } from "../../components/TextField";
import { LoadingBlock, Spinner } from "../../components/loading";
import { Modal } from "../../components/Modal";
import { Stack } from "../../components/Stack";
import { Textarea } from "../../components/Textarea";
import {
  CandidateControls,
  LineItemSources,
  StoredSourceList,
  lineSourceFromStored,
  type StoredSource,
} from "../quote-create/LineItemSources";
import { emptyRow, sourcesBlocked, toSourceInputs } from "../quote-create/lineItems";
import type { LineItem } from "../quote-create/quoteDraft";
import { useItemCandidates } from "../quote-create/useItemCandidates";
import { InvoicePaymentPicker } from "./InvoicePaymentPicker";

interface InvoiceItem {
  id: number;
  product_name: string;
  name_en: string | null;
  condition: string | null;
  unit: string | null;
  quantity: number;
  unit_price: number;
  weight: number | null;
  subtotal: number;
  product_id?: number | null;
  bundle_size?: number | null;
  sources?: StoredSource[];
}

interface AddressSnapshot {
  company_name?: string;
  contact_name?: string;
  label?: string;
  postal_code?: string;
  address?: string;
  city?: string;
  state?: string;
  country?: string;
  tax_id?: string;
  phone?: string;
  email?: string;
}

interface FxRateSnapshot {
  currency: string;
  rate: number;
  fetched_at?: string;
}

interface InvoiceDetail {
  id: number;
  invoice_number: string | null;
  quote_id: number | null;
  // Step 5d: 旧 customer_id を撤去、company_id を必須化
  company_id: number;
  currency: string;
  subtotal: number | null;
  shipping_fee: number | null;
  tax_amount: number | null;
  total_amount: number | null;
  exchange_rate_jpy: number | null;
  exchange_rate_usd: number | null;
  amount_jpy: number | null;
  amount_usd: number | null;
  payment_fee_charged: number | null;
  payment_method: string | null;
  payment_method_display_name?: string | null;
  payment_method_type?: string | null;
  status: string;
  branch_number: number | null;
  erp_key: string | null;
  issued_at: string | null;
  due_date: string | null;
  paid_at: string | null;
  voided_at: string | null;
  void_reason: string | null;
  notes: string | null;
  internal_note?: string | null;
  created_at: string;
  items: InvoiceItem[];
  // C-6: スナップショット列
  ship_to_snapshot: AddressSnapshot | null;
  bill_to_snapshot: AddressSnapshot | null;
  duty_amount: number | null;
  fx_rate_snapshot: FxRateSnapshot | null;
  // ADR-101 PayPal mode1: 決済リンク
  paypal_order_id: string | null;
  paypal_approval_url: string | null;
  payment_fee: number | null;
  // ADR-101改訂(2) Inc1: 発行者ビュー（原本ワンクリック）＋写しPDF保存日時
  paypal_invoicer_view_url: string | null;
  paypal_copy_pdf_at: string | null;
}

// ADR-101改訂(2) Inc4: PayPal ケース（dispute）
interface PaypalDispute {
  dispute_id: string;
  status: string | null;
  reason: string | null;
  amount: number | null;
  currency: string | null;
  created_at: string | null;
  updated_at: string | null;
}

/** 下書きの商品行の仕入元を選び直す（D22）。お客様への単価は変えない */
function SourceReselectModal({ invoiceId, item, onClose, onSaved }: { invoiceId: string; item: InvoiceItem; onClose: () => void; onSaved: () => void }) {
  const { t } = useTranslation();
  const candidates = useItemCandidates();
  const [row, setRow] = useState<LineItem>(() => ({
    ...emptyRow(),
    product_id: item.product_id ?? null,
    product_name: item.product_name,
    condition: item.condition,
    unit: item.unit,
    bundle_size: item.bundle_size ?? null,
    quantity: item.quantity,
    sources: (item.sources ?? []).map(lineSourceFromStored),
  }));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      await api.put(`/invoices/${invoiceId}/items/${item.id}/sources`, { sources: toSourceInputs(row.sources ?? []) });
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.saveError"));
      setSaving(false);
    }
  };

  return (
    <Modal
      open
      onClose={onClose}
      title={t("itemSources.reselect")}
      size="lg"
      footer={
        <>
          <Button type="button" variant="secondary" size="md" onClick={onClose}>{t("common.cancel")}</Button>
          <Button type="button" variant="primary" size="md" loading={saving} disabled={saving || sourcesBlocked(row)} onClick={() => void save()} data-testid="item-sources-save">{t("common.save")}</Button>
        </>
      }
    >
      <Stack direction="column" gap="3">
        <span>{item.product_name}</span>
        <span>{t("itemSources.priceUnchanged")}</span>
        <CandidateControls candidates={candidates} disabled={saving} />
        <LineItemSources row={row} index={0} candidates={candidates} onChange={setRow} disabled={saving} />
        {error !== "" && <div className="error-message">{error}</div>}
      </Stack>
    </Modal>
  );
}

/** ブラウザのローカル今日を "YYYY-MM-DD" で返す（入金日 input の max 用）。 */
function localTodayString(): string {
  const d = new Date();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

export default function InvoiceDetailPage() {
  const { t } = useTranslation();
  const { id } = useParams<{ id: string }>();
  const { hasPermission } = usePermissions();
  const invoiceQ = useApiQuery<InvoiceDetail>(`/invoices/${id}`, { enabled: id !== undefined });
  // ADR-101改訂(2) Inc4: 紐づく PayPal ケース（失敗しても本体表示は妨げない）
  const disputesQ = useApiQuery<PaypalDispute[]>(`/invoices/${id}/paypal-disputes`, { enabled: id !== undefined });
  const invoice = invoiceQ.data ?? null;
  const disputes = disputesQ.data ?? [];
  const [error, setError] = useState("");
  const shownError = error || (invoiceQ.error ? (invoiceQ.error instanceof Error ? invoiceQ.error.message : t("common.fetchError")) : "");
  const invalidate = useInvalidateApi();
  const [voidReason, setVoidReason] = useState("");
  const [showVoidForm, setShowVoidForm] = useState(false);
  const [paymentDate, setPaymentDate] = useState<string>("");
  // 決済手数料（請求書の通貨）。空の間は入金を登録できない
  const [paymentFee, setPaymentFee] = useState<string>("");
  const paymentFeeValid = /^\d+(\.\d{1,2})?$/.test(paymentFee.trim());
  const [reselect, setReselect] = useState<InvoiceItem | null>(null);
  // 社内用の備考の下書き（null は直していない）
  const [noteDraft, setNoteDraft] = useState<string | null>(null);
  // design-pdf D5: 読んでいる間のボタン（"pdf" | "copy"）。空なら読んでいない
  const [pdfSaving, setPdfSaving] = useState<"" | "pdf" | "copy">("");

  const load = () => {
    void invalidate(["invoices", id ?? ""]);
  };

  const doAction = async (action: string, body: unknown = {}) => {
    try {
      await api.post(`/invoices/${id}/${action}`, body);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.operationError"));
    }
  };

  const saveNote = async () => {
    if (noteDraft === null) return;
    try {
      await api.patch(`/invoices/${id}`, { internal_note: noteDraft || null });
      setNoteDraft(null);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.saveError"));
    }
  };

  const handleVoid = async () => {
    if (!voidReason.trim()) { setError(t("invoices.voidReasonRequired")); return; }
    await doAction("void", { reason: voidReason });
    setShowVoidForm(false);
    setVoidReason("");
  };

  // design-pdf §3: 札つきで blob を読み、サーバーと同じ名前で保存する（金型 InvoiceCreatedModal.tsx と同じ）
  const downloadBlob = async (kind: "pdf" | "copy", path: string, filename: string) => {
    setError("");
    setPdfSaving(kind);
    try {
      const blob = await api.getBlob(path);
      saveBlob(blob, filename);
    } catch {
      setError(t("common.downloadFailed"));
    } finally {
      setPdfSaving("");
    }
  };

  const handleDownloadPdf = () => {
    if (!invoice?.invoice_number) return;
    void downloadBlob("pdf", `/invoices/${id}/pdf`, `${invoice.invoice_number}.pdf`);
  };

  const handleDownloadCopyPdf = () => {
    if (!invoice?.invoice_number) return;
    void downloadBlob("copy", `/invoices/${id}/paypal-copy-pdf`, `${invoice.invoice_number}-paypal-copy.pdf`);
  };

  const fmt = (n: number | null) => n != null ? n.toLocaleString() : "-";

  const renderAddressSnapshot = (snap: AddressSnapshot | null, label: string) => {
    if (!snap) return null;
    const lines = [
      snap.company_name,
      snap.contact_name,
      snap.address,
      [snap.city, snap.state].filter(Boolean).join(", "),
      snap.country,
      snap.tax_id ? `Tax ID: ${snap.tax_id}` : null,
      snap.phone ? `TEL: ${snap.phone}` : null,
    ].filter(Boolean);
    if (lines.length === 0) return null;
    return (
      <div>
        <strong>{label}</strong>
        <div style={{ fontSize: "var(--font-sm)", color: "var(--text-secondary)", marginTop: "var(--space-1)" }}>
          {lines.map((line, idx) => <div key={idx}>{line}</div>)}
        </div>
      </div>
    );
  };

  if (invoiceQ.isPending) return <div className="page"><LoadingBlock /></div>;
  if (!invoice) return <div className="page"><div className="error-message">{shownError || t("common.fetchError")}</div></div>;

  // 総重量 = Σ(数量 × 行重量)。
  const invoiceTotalWeight = invoice.items.reduce((s, it) => s + it.quantity * (it.weight ?? 0), 0);

  const canEditNote = invoice.status === "draft" && hasPermission("invoices.update");
  const canReselect = invoice.status === "draft" && hasPermission("invoices.create");

  return (
    <PageLayout
      titleText={`${t("invoices.title")} — ${invoice.invoice_number || `#${invoice.id}`}`}
      subtitleKey="invoices.detailSubtitle"
      headerLeft={invoiceQ.isFetching && !invoiceQ.isPending ? <Spinner size="sm" /> : undefined}
      >
        <ContentToolbar
          right={
            <>
              {invoice.status === "draft" && hasPermission("invoices.create") && (
                <Button variant="primary" size="sm" layoutClassName="field-h-md" onClick={() => doAction("issue")}>{t("invoices.issueAction")}</Button>
              )}
              {(invoice.status === "issued" || invoice.status === "overdue") && hasPermission("invoices.update") && (
                <>
                  <TextFieldControl
                    type="date"
                    aria-label={t("invoices.paidAt")}
                    value={paymentDate}
                    max={localTodayString()}
                    onChange={(e) => setPaymentDate(e.target.value)}
                  />
                  <TextField
                    type="number"
                    min={0}
                    step="0.01"
                    inputMode="decimal"
                    label={t("invoices.paymentFeeInput", { currency: invoice.currency })}
                    helperText={t("financial.costZeroHint")}
                    value={paymentFee}
                    onChange={(e) => setPaymentFee(e.target.value)}
                    data-testid="invoice-detail-payment-fee"
                  />
                  <Button variant="primary" size="sm" layoutClassName="field-h-md" disabled={!paymentFeeValid} onClick={() => doAction("pay", { payment_fee: paymentFee.trim(), ...(paymentDate ? { paid_date: paymentDate } : {}) })} data-testid="invoice-detail-pay">{t("invoices.payAction")}</Button>
                </>
              )}
              {(invoice.status === "issued" || invoice.status === "overdue") && hasPermission("invoices.update") && invoice.payment_method === "paypal" && !invoice.paypal_approval_url && (
                <Button variant="secondary" size="sm" layoutClassName="field-h-md" onClick={() => doAction("paypal-link")}>{t("invoices.paypal.issueLink")}</Button>
              )}
              {(invoice.status === "issued" || invoice.status === "overdue") && hasPermission("invoices.update") && invoice.paypal_approval_url && (
                <Button variant="primary" size="sm" layoutClassName="field-h-md" onClick={() => doAction("paypal-confirm")}>{t("invoices.paypal.confirm")}</Button>
              )}
              {invoice.status !== "voided" && hasPermission("invoices.void") && (
                <Button variant="danger" size="sm" layoutClassName="field-h-md" onClick={() => setShowVoidForm(true)}>{t("invoices.voidAction")}</Button>
              )}
              {invoice.invoice_number && (
                <Button variant="secondary" size="sm" layoutClassName="field-h-md" onClick={handleDownloadPdf} loading={pdfSaving === "pdf"} disabled={pdfSaving !== ""} data-testid="invoice-detail-download-pdf">{t("invoices.snapshot.downloadPdf")}</Button>
              )}
            </>
          }
        />

      {shownError && <div className="error-message">{shownError}</div>}

      {invoice.paypal_approval_url && invoice.status !== "paid" && (
        <div style={{ border: "1px solid var(--border)", padding: "var(--space-3)", borderRadius: "var(--radius-lg)", marginBottom: "var(--space-4)" }}>
          <div style={{ fontWeight: "var(--font-weight-semi)", marginBottom: "var(--space-1)" }}>{t("invoices.paypal.linkTitle")}</div>
          <div style={{ fontSize: "var(--font-sm)", color: "var(--text-secondary)", marginBottom: "var(--space-2)" }}>{t("invoices.paypal.linkHint")}</div>
          <div style={{ display: "flex", gap: "var(--space-2)", alignItems: "center" }}>
            <TextFieldControl readOnly value={invoice.paypal_approval_url} style={{ flex: 1 }} />
            <ButtonLink variant="secondary" size="md" href={invoice.paypal_approval_url} target="_blank" rel="noopener noreferrer">{t("invoices.paypal.openLink")}</ButtonLink>
          </div>
        </div>
      )}

      {invoice.paypal_order_id && (
        <div style={{ border: "1px solid var(--border)", padding: "var(--space-3)", borderRadius: "var(--radius-lg)", marginBottom: "var(--space-4)" }}>
          <div style={{ fontWeight: "var(--font-weight-semi)", marginBottom: "var(--space-2)" }}>{t("invoices.paypal.recordTitle")}</div>
          <div style={{ display: "flex", gap: "var(--space-2)", alignItems: "center", flexWrap: "wrap" }}>
            {invoice.paypal_invoicer_view_url && (
              <ButtonLink variant="secondary" size="md" href={invoice.paypal_invoicer_view_url} target="_blank" rel="noopener noreferrer">{t("invoices.paypal.openOriginal")}</ButtonLink>
            )}
            {invoice.paypal_copy_pdf_at && invoice.invoice_number && (
              <Button variant="secondary" size="md" onClick={handleDownloadCopyPdf} loading={pdfSaving === "copy"} disabled={pdfSaving !== ""} data-testid="invoice-detail-download-copy-pdf">{t("invoices.paypal.downloadCopyPdf")}</Button>
            )}
          </div>
        </div>
      )}

      {disputes.length > 0 && (
        <div style={{ border: "1px solid var(--danger-border, var(--border))", background: "var(--danger-bg)", padding: "var(--space-3)", borderRadius: "var(--radius-lg)", marginBottom: "var(--space-4)" }}>
          <div style={{ fontWeight: "var(--font-weight-semi)", marginBottom: "var(--space-2)", color: "var(--danger)" }}>{t("invoices.paypal.disputeTitle")}</div>
          <table style={{ width: "100%", fontSize: "var(--font-sm)", borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ textAlign: "left", color: "var(--text-secondary)" }}>
                <th style={{ padding: "var(--space-1)" }}>{t("invoices.paypal.disputeStatus")}</th>
                <th style={{ padding: "var(--space-1)" }}>{t("invoices.paypal.disputeReason")}</th>
                <th style={{ padding: "var(--space-1)" }}>{t("invoices.paypal.disputeAmount")}</th>
                <th style={{ padding: "var(--space-1)" }}>{t("invoices.paypal.disputeUpdated")}</th>
              </tr>
            </thead>
            <tbody>
              {disputes.map((d) => (
                <tr key={d.dispute_id}>
                  <td style={{ padding: "var(--space-1)" }}>{d.status || "-"}</td>
                  <td style={{ padding: "var(--space-1)" }}>{d.reason || "-"}</td>
                  <td style={{ padding: "var(--space-1)" }}>{d.amount != null ? `${d.currency || ""} ${d.amount.toLocaleString()}` : "-"}</td>
                  <td style={{ padding: "var(--space-1)" }}>{d.updated_at ? new Date(d.updated_at).toLocaleString() : "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {showVoidForm && (
        <div style={{ background: "var(--danger-bg)", padding: "var(--space-4)", borderRadius: "var(--radius-lg)", marginBottom: "var(--space-4)" }}>
          <label style={{ display: "block", marginBottom: "var(--space-2)", fontWeight: "var(--font-weight-semi)", color: "var(--danger-text)" }}>{t("invoices.voidReasonLabel")} *</label>
          <TextFieldControl style={{ width: "100%" }}
                 value={voidReason} onChange={(e) => setVoidReason(e.target.value)} placeholder={t("invoices.voidReasonPlaceholder")} />
          <div style={{ marginTop: "var(--space-2)", display: "flex", gap: "var(--space-2)" }}>
            <Button variant="secondary" size="md" onClick={() => setShowVoidForm(false)}>{t("common.cancel")}</Button>
            <Button variant="danger" size="md" onClick={handleVoid}>{t("invoices.voidExecute")}</Button>
          </div>
        </div>
      )}

      <div style={{ background: "var(--bg-surface)", padding: "var(--space-6)", borderRadius: "var(--radius-lg)", boxShadow: "var(--shadow-sm)", marginBottom: "var(--space-6)" }}>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: "var(--space-4)" }}>
          <div><strong>{t("common.status")}:</strong> <span className={`badge badge-${getStatusPresentation("invoice", invoice.status).badgeVariant}`}>{t(`invoices.status_${invoice.status}`)}</span></div>
          <div><strong>{t("common.currency")}:</strong> {invoice.currency}</div>
          <div><strong>{t("invoices.paymentMethod")}:</strong> {invoice.payment_method_display_name || invoice.payment_method || "-"}</div>
          <div><strong>{t("invoices.issuedAt")}:</strong> {invoice.issued_at ? new Date(invoice.issued_at).toLocaleDateString() : "-"}</div>
          <div><strong>{t("invoices.dueDate")}:</strong> {invoice.due_date || "-"}</div>
          <div><strong>{t("invoices.paidAt")}:</strong> {invoice.paid_at ? new Date(invoice.paid_at).toLocaleDateString() : "-"}</div>
          <div><strong>{t("invoices.exchangeRateJpy")}:</strong> {invoice.exchange_rate_jpy ?? "-"}</div>
          <div><strong>{t("invoices.exchangeRateUsd")}:</strong> {invoice.exchange_rate_usd ?? "-"}</div>
          <div><strong>{t("invoices.erpKeyLabel")}</strong> <span className="mono">{invoice.erp_key || "-"}</span></div>
          {invoice.void_reason && <div style={{ gridColumn: "1 / -1" }}><strong>{t("invoices.voidReasonLabel")}:</strong> {invoice.void_reason}</div>}
          {invoice.notes && <div style={{ gridColumn: "1 / -1" }}><strong>{t("common.notes")}:</strong> {invoice.notes}</div>}
          {canEditNote ? (
            <div style={{ gridColumn: "1 / -1" }}>
              <Stack direction="column" gap="2">
                <Textarea
                  label={t("invoices.internalNote")}
                  maxLength={2000}
                  value={noteDraft ?? invoice.internal_note ?? ""}
                  onChange={(e) => setNoteDraft(e.target.value)}
                  data-testid="invoice-detail-internal-note"
                  fullWidth
                />
                <div>
                  <Button type="button" variant="secondary" size="sm" disabled={noteDraft === null} onClick={() => void saveNote()} data-testid="invoice-detail-internal-note-save">{t("common.save")}</Button>
                </div>
              </Stack>
            </div>
          ) : (
            <div style={{ gridColumn: "1 / -1" }}><strong>{t("invoices.internalNote")}:</strong> {invoice.internal_note || "-"}</div>
          )}
          {invoice.status === "draft" && hasPermission("invoices.create") && hasPermission("invoices.update") && (
            <div style={{ gridColumn: "1 / -1" }} data-testid="invoice-detail-payment-picker">
              <InvoicePaymentPicker invoiceId={String(invoice.id)} currency={invoice.currency} onSaved={load} />
            </div>
          )}
        </div>
      </div>

      {/* C-6: スナップショット表示 */}
      {(invoice.ship_to_snapshot || invoice.bill_to_snapshot) && (
        <div style={{ background: "var(--bg-surface)", padding: "var(--space-6)", borderRadius: "var(--radius-lg)", boxShadow: "var(--shadow-sm)", marginBottom: "var(--space-6)" }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-4)" }}>
            {renderAddressSnapshot(invoice.bill_to_snapshot, t("invoices.snapshot.billTo"))}
            {renderAddressSnapshot(invoice.ship_to_snapshot, t("invoices.snapshot.shipTo"))}
          </div>
        </div>
      )}

      <h3 style={{ marginBottom: "var(--space-3)" }}>{t("quotes.items")}</h3>
      <table className="data-table" style={{ marginBottom: "var(--space-6)" }}>
        <thead>
          <tr><th>{t("quotes.titleColumn")}</th><th>{t("quotes.condition")}</th><th>{t("quotes.unit")}</th><th>{t("quotes.quantity")}</th><th>{t("quotes.unitPrice")}</th><th>{t("quotes.weight")}</th><th>{t("quotes.subtotal")}</th></tr>
        </thead>
        <tbody>
          {invoice.items.map((item) => (
            <Fragment key={item.id}>
            <tr>
              <td>
                {/* 英語タイトルをメイン(太字)、日本語を参考表示。英語が無ければ日本語のみ。 */}
                {item.name_en ? (
                  <>
                    <div style={{ fontWeight: "var(--font-weight-semi)" }}>{item.name_en}</div>
                    <div style={{ fontSize: "var(--font-sm)", color: "var(--text-secondary)" }}>{item.product_name}</div>
                  </>
                ) : (
                  item.product_name
                )}
              </td>
              <td>{item.condition || "-"}</td>
              <td>{item.unit || "-"}</td>
              <td>{item.quantity}</td>
              <td>{fmt(item.unit_price)}</td>
              <td>{item.weight != null ? `${item.weight}kg` : "-"}</td>
              <td style={{ fontWeight: "var(--font-weight-semi)" }}>{fmt(item.subtotal)}</td>
            </tr>
            <tr data-testid={`invoice-item-sources-${item.id}`}>
              <td colSpan={7}>
                <Stack direction="column" gap="2">
                  <StoredSourceList sources={item.sources ?? []} condition={item.condition} unit={item.unit} />
                  {canReselect && item.product_id != null && item.condition !== null && (
                    <div>
                      <Button type="button" variant="secondary" size="sm" onClick={() => setReselect(item)} data-testid={`invoice-item-reselect-${item.id}`}>{t("itemSources.reselect")}</Button>
                    </div>
                  )}
                </Stack>
              </td>
            </tr>
            </Fragment>
          ))}
        </tbody>
        <tfoot>
          <tr><td colSpan={6} style={{ textAlign: "right", fontWeight: "var(--font-weight-semi)" }}>{t("quotes.subtotal")}</td><td style={{ fontWeight: "var(--font-weight-semi)" }}>{fmt(invoice.subtotal)}</td></tr>
          <tr><td colSpan={6} style={{ textAlign: "right" }}>{t("quotes.totalWeight")}</td><td>{invoiceTotalWeight.toLocaleString()} kg</td></tr>
          <tr><td colSpan={6} style={{ textAlign: "right" }}>{t("quotes.shippingFee")}</td><td>{fmt(invoice.shipping_fee)}</td></tr>
          <tr><td colSpan={6} style={{ textAlign: "right" }}>{t("quotes.tax")}</td><td>{fmt(invoice.tax_amount)}</td></tr>
          {invoice.payment_fee_charged != null && invoice.payment_fee_charged > 0 && <tr><td colSpan={6} style={{ textAlign: "right" }}>{t("invoices.paymentFeeCharged")}</td><td>{fmt(invoice.payment_fee_charged)}</td></tr>}
          <tr><td colSpan={6} style={{ textAlign: "right", fontWeight: "var(--font-weight-bold)", fontSize: "var(--font-lg)" }}>{t("quotes.total")}</td><td style={{ fontWeight: "var(--font-weight-bold)", fontSize: "var(--font-lg)" }}>{fmt(invoice.total_amount)} {invoice.currency}</td></tr>
          {invoice.amount_jpy != null && <tr><td colSpan={6} style={{ textAlign: "right", color: "var(--text-muted)" }}>{t("invoices.jpyEquiv")}</td><td style={{ color: "var(--text-muted)" }}>¥{invoice.amount_jpy.toLocaleString()}</td></tr>}
          {invoice.amount_usd != null && <tr><td colSpan={6} style={{ textAlign: "right", color: "var(--text-muted)" }}>{t("invoices.usdConvert")}</td><td style={{ color: "var(--text-muted)" }}>${invoice.amount_usd.toLocaleString()}</td></tr>}
        </tfoot>
      </table>
      {reselect !== null && (
        <SourceReselectModal
          invoiceId={String(invoice.id)}
          item={reselect}
          onClose={() => setReselect(null)}
          onSaved={() => { setReselect(null); load(); }}
        />
      )}
    </PageLayout>
  );
}
