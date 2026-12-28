/**
 * 見積もり詳細ページ。
 * 見積ヘッダー + 明細表示、ステータスアクション（送付/承認/却下/請求書変換）。
 *
 * 変更履歴:
 *   2026-04-17: 初版作成（Phase 2）
 */

import { Fragment, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { saveBlob } from "../../lib/saveBlob";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { usePermissions } from "../../hooks/usePermissions";
import { getStatusPresentation } from "../../utils/statusPresentation";
import { PageLayout } from "../../components/PageLayout";
import { ContentToolbar } from "../../components/ContentToolbar";
import { Button } from "../../components/Button";
import { LoadingBlock, Spinner } from "../../components/loading";
import { StoredSourceList, type StoredSource } from "../quote-create/LineItemSources";

interface FxRateResult {
  currency: string;
  rate: number;
  fetched_at?: string;
}

interface QuoteItem {
  id: number;
  product_name: string;
  name_en: string | null;
  condition: string | null;
  unit: string | null;
  quantity: number;
  unit_price: number;
  weight: number | null;
  subtotal: number;
  sources?: StoredSource[];
}

interface QuoteDetail {
  id: number;
  quote_code: string | null;
  // Step 5d: 旧 customer_id を撤去、company_id を必須化
  company_id: number;
  currency: string;
  subtotal: number | null;
  shipping_fee: number | null;
  tax_amount: number | null;
  total_amount: number | null;
  status: string;
  validity_date: string | null;
  notes: string | null;
  internal_note?: string | null;
  created_at: string;
  items: QuoteItem[];
}

export default function QuoteDetailPage() {
  const { t } = useTranslation();
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { hasPermission } = usePermissions();
  const quoteQ = useApiQuery<QuoteDetail>(`/quotes/${id}`, { enabled: id !== undefined });
  const quote = quoteQ.data ?? null;
  const [error, setError] = useState("");
  // ADR-1061 便2-2c2a: 請求先の国が無くて請求書を作れなかったとき、取引先の画面へ移るボタンを出す会社の番号
  const [billToCompanyId, setBillToCompanyId] = useState<number | null>(null);
  const shownError = error || (quoteQ.error ? (quoteQ.error instanceof Error ? quoteQ.error.message : t("common.fetchError")) : "");
  const invalidate = useInvalidateApi();
  const [fxRate, setFxRate] = useState<FxRateResult | null>(null);
  const [fxLoading, setFxLoading] = useState(false);
  const [pdfSaving, setPdfSaving] = useState(false);

  const load = () => {
    void invalidate(["quotes", id ?? ""]);
  };

  const doAction = async (action: string) => {
    setBillToCompanyId(null);
    try {
      await api.post(`/quotes/${id}/${action}`, {});
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.operationError"));
    }
  };

  const convertToInvoice = async () => {
    setBillToCompanyId(null);
    try {
      const result = await api.post<{ id: number }>(`/invoices/from-quote/${id}`, {});
      navigate(`/invoices/${result.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.operationError"));
      if (e instanceof ApiError && e.responseDetail === "bill_to_country" && quote) setBillToCompanyId(quote.company_id);
    }
  };

  // design-pdf §3: 札つきで blob を読み、サーバーと同じ名前で保存する（金型 InvoiceCreatedModal.tsx と同じ）
  const handleDownloadPdf = async () => {
    if (!quote?.quote_code) return;
    setError("");
    setPdfSaving(true);
    try {
      const blob = await api.getBlob(`/quotes/${id}/pdf`);
      saveBlob(blob, `${quote.quote_code}.pdf`);
    } catch {
      setError(t("common.downloadFailed"));
    } finally {
      setPdfSaving(false);
    }
  };

  const handleFetchFxRate = async () => {
    if (!quote || !quote.currency || quote.currency === "JPY") return;
    setFxLoading(true);
    try {
      const result = await api.get<FxRateResult>(`/fx-rate/${quote.currency}`);
      setFxRate(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.fetchError"));
      setBillToCompanyId(null);
    } finally {
      setFxLoading(false);
    }
  };

  const fmt = (n: number | null) => {
    if (n == null) return "-";
    return n.toLocaleString();
  };

  if (quoteQ.isPending) return <div className="page"><LoadingBlock /></div>;
  if (!quote) return <div className="page"><div className="error-message">{shownError || t("common.fetchError")}</div></div>;

  // 総重量 = Σ(数量 × 行重量)。
  const quoteTotalWeight = quote.items.reduce((s, it) => s + it.quantity * (it.weight ?? 0), 0);

  return (
    <PageLayout
      titleText={`${t("quotes.title")} — ${quote.quote_code || `#${quote.id}`}`}
      subtitleKey="quotes.detailSubtitle"
      headerLeft={quoteQ.isFetching && !quoteQ.isPending ? <Spinner size="sm" /> : undefined}
    >
      <ContentToolbar
        right={
          <>
            {quote.status === "draft" && hasPermission("quotes.update") && (
              <Button variant="primary" size="sm" layoutClassName="field-h-md" onClick={() => doAction("send")}>{t("quotes.send")}</Button>
            )}
            {quote.status === "sent" && hasPermission("quotes.approve") && (
              <>
                <Button variant="primary" size="sm" layoutClassName="field-h-md" onClick={() => doAction("approve")}>{t("quotes.approve")}</Button>
                <Button variant="danger" size="sm" layoutClassName="field-h-md" onClick={() => doAction("reject")}>{t("quotes.reject")}</Button>
              </>
            )}
            {quote.status === "approved" && hasPermission("invoices.create") && (
              <Button variant="primary" size="sm" layoutClassName="field-h-md" onClick={convertToInvoice}>{t("quotes.convertToInvoice")}</Button>
            )}
            {quote.currency !== "JPY" && (
              <Button loading={fxLoading} variant="secondary" size="sm" layoutClassName="field-h-md" onClick={handleFetchFxRate} disabled={fxLoading}>
                {t("quotes.fx.fetchRate")}
              </Button>
            )}
            {quote.quote_code && (
              <Button variant="secondary" size="sm" layoutClassName="field-h-md" onClick={() => void handleDownloadPdf()} loading={pdfSaving} disabled={pdfSaving} data-testid="quote-detail-download-pdf">{t("invoices.snapshot.downloadPdf")}</Button>
            )}
          </>
        }
      />

      {shownError && <div className="error-message">{shownError}</div>}
      {billToCompanyId !== null && (
        <div style={{ marginBottom: "var(--space-4)" }}>
          <Button type="button" variant="secondary" size="sm" onClick={() => navigate(`/crm/companies/${billToCompanyId}`)}>
            {t("invoices.openCompanyForBillTo")}
          </Button>
        </div>
      )}

      {fxRate && (
        <div style={{ background: "var(--bg-surface)", padding: "var(--space-3)", borderRadius: "var(--radius-md)", marginBottom: "var(--space-4)", border: "1px solid var(--border)", fontSize: "var(--font-sm)" }}>
          <strong>{t("quotes.fx.rateInfo")}:</strong>
          {" "}1 {fxRate.currency} = JPY {fxRate.rate.toLocaleString()}
          {fxRate.fetched_at && <span style={{ color: "var(--text-muted)", marginLeft: "var(--space-2)" }}>({fxRate.fetched_at.slice(0, 19)}Z)</span>}
        </div>
      )}

      <div style={{ background: "var(--bg-surface)", padding: "var(--space-6)", borderRadius: "var(--radius-lg)", boxShadow: "var(--shadow-sm)", marginBottom: "var(--space-6)" }}>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: "var(--space-4)" }}>
          <div><strong>{t("common.status")}:</strong> <span className={`badge badge-${getStatusPresentation("quote", quote.status).badgeVariant}`}>{t(`quotes.status_${quote.status}`)}</span></div>
          <div><strong>{t("common.currency")}:</strong> {quote.currency}</div>
          <div><strong>{t("quotes.validityDate")}:</strong> {quote.validity_date || "-"}</div>
          <div><strong>{t("common.createdAt")}:</strong> {new Date(quote.created_at).toLocaleDateString()}</div>
          <div><strong>{t("common.notes")}:</strong> {quote.notes || "-"}</div>
          <div><strong>{t("quotes.internalNote")}:</strong> {quote.internal_note || "-"}</div>
        </div>
      </div>

      <h3 style={{ marginBottom: "var(--space-3)" }}>{t("quotes.items")}</h3>
      <table className="data-table" style={{ marginBottom: "var(--space-6)" }}>
        <thead>
          <tr>
            <th>{t("quotes.titleColumn")}</th>
            <th>{t("quotes.condition")}</th>
            <th>{t("quotes.unit")}</th>
            <th>{t("quotes.quantity")}</th>
            <th>{t("quotes.unitPrice")}</th>
            <th>{t("quotes.weight")}</th>
            <th>{t("quotes.subtotal")}</th>
          </tr>
        </thead>
        <tbody>
          {quote.items.map((item) => (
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
            <tr data-testid={`quote-item-sources-${item.id}`}>
              <td colSpan={7}>
                <StoredSourceList sources={item.sources ?? []} condition={item.condition} unit={item.unit} />
              </td>
            </tr>
            </Fragment>
          ))}
        </tbody>
        <tfoot>
          <tr><td colSpan={6} style={{ textAlign: "right", fontWeight: "var(--font-weight-semi)" }}>{t("quotes.subtotal")}</td><td style={{ fontWeight: "var(--font-weight-semi)" }}>{fmt(quote.subtotal)}</td></tr>
          <tr><td colSpan={6} style={{ textAlign: "right" }}>{t("quotes.totalWeight")}</td><td>{quoteTotalWeight.toLocaleString()} kg</td></tr>
          <tr><td colSpan={6} style={{ textAlign: "right" }}>{t("quotes.shippingFee")}</td><td>{fmt(quote.shipping_fee)}</td></tr>
          <tr><td colSpan={6} style={{ textAlign: "right" }}>{t("quotes.tax")}</td><td>{fmt(quote.tax_amount)}</td></tr>
          <tr><td colSpan={6} style={{ textAlign: "right", fontWeight: "var(--font-weight-bold)", fontSize: "var(--font-lg)" }}>{t("quotes.total")}</td><td style={{ fontWeight: "var(--font-weight-bold)", fontSize: "var(--font-lg)" }}>{fmt(quote.total_amount)} {quote.currency}</td></tr>
        </tfoot>
      </table>
    </PageLayout>
  );
}
