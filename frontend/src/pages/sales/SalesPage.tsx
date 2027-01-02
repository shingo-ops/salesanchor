/**
 * SalesPage — 売上管理ページ（区切り4 / ADR-021 改修）。
 *
 * 受注ごとの売上・原価・粗利・粗利率を一覧 + 全体集計で表示する。
 * 旧 OrdersTable から分離した「売上 / 粗利 / 粗利率」列の専用ビュー。
 *
 * データ取得:
 *   - GET /financials/orders — 受注 × order_financials の LEFT JOIN 集計
 *     （items[] + 全体集計）。権限は orders.view 流用（sales.view 未定義のため）。
 */

import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { PageLayout } from "../../components/PageLayout";
import { usePermissions } from "../../hooks/usePermissions";
import OrderFinancialPanel from "../../components/OrderFinancialPanel";
import { DataTable } from "../../components/DataTable";
import type { DataTableColumn } from "../../components/DataTable";
import { Card } from "../../components/Card";
import { Button } from "../../components/Button";
import { Badge, type BadgeVariant } from "../../components/Badge";
import { LoadingBlock, Spinner } from "../../components/loading";

interface SalesOrderItem {
  order_id: number;
  order_number: string;
  company_name: string | null;
  contact_display_name: string | null;
  currency: string | null;
  created_at: string;
  revenue_amount: number | null;
  cost_total: number | null;
  gross_profit: number | null;
  gross_profit_rate: number | null;
  amounts_from_invoice?: boolean;
  paid_at?: string | null;
  shipped_at?: string | null;
  sales_state?: string | null;
  missing_costs?: string[] | null;
}

/** お金の状態の札（サーバーの sales_state をそのまま出す） */
const SALES_STATE_BADGES: Record<string, BadgeVariant> = {
  awaiting_payment: "warning",
  advance_received: "info",
  accounts_receivable: "warning",
  sold: "success",
};

const fmtDate = (value: string | null | undefined) =>
  value ? new Date(value).toLocaleDateString("ja-JP") : "-";

interface SalesListDto {
  items: SalesOrderItem[];
  count: number;
  awaiting_payment_total?: number | null;
  advance_received_total?: number | null;
  accounts_receivable_total?: number | null;
  revenue_total: number;
  cost_total: number | null;
  gross_profit_total: number | null;
  gross_profit_rate: number | null;
}

/** 金額を日本円フォーマットで表示 */
const fmt = (n: number) =>
  n.toLocaleString("ja-JP", { style: "currency", currency: "JPY" });

/** 粗利率を小数 1 桁 % 表示 */
const fmtRate = (n: number | null | undefined) => {
  if (n === null || n === undefined) return "-";
  return `${(n * 100).toFixed(1)}%`;
};

export default function SalesPage() {
  const { t } = useTranslation();
  const { hasPermission } = usePermissions();
  const canEdit = hasPermission("orders.update");
  const salesQ = useApiQuery<SalesListDto>("/financials/orders");
  const data = salesQ.data ?? null;
  const shownError = salesQ.error ? (salesQ.error instanceof Error ? salesQ.error.message : t("common.fetchError")) : "";
  const invalidate = useInvalidateApi();
  // 売上編集モーダルの対象受注（null のとき非表示）。
  const [editing, setEditing] = useState<SalesOrderItem | null>(null);

  const load = () => invalidate(["financials", "orders"]);

  return (
    <PageLayout
      navKey="nav.sales"
      subtitleKey="sales.subtitle"
      headerLeft={salesQ.isFetching && !salesQ.isPending ? <Spinner size="sm" /> : undefined}
    >
      {shownError && <div className="error-message">{shownError}</div>}

      {salesQ.isPending ? (
        <LoadingBlock />
      ) : (
        <>
          {/* 集計サマリー */}
          {data && (
            <Card variant="metric" style={{ marginBottom: "var(--space-4)" }}>
              <h3 style={{ fontSize: "var(--font-sm)", fontWeight: "var(--font-weight-semi)", color: "var(--text-muted)", margin: "0 0 var(--space-3)" }}>{t("sales.summaryLegend")}</h3>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-6)" }}>
                <span data-testid="sales-count">
                  {t("sales.count")}: <strong>{data.count}</strong>
                </span>
                <span data-testid="sales-revenue-total">
                  {t("sales.revenueTotal")}: <strong>{fmt(data.revenue_total)}</strong>
                </span>
                <span data-testid="sales-cost-total">
                  {t("sales.costTotal")}: <strong>{data.cost_total === null ? "-" : fmt(data.cost_total)}</strong>
                </span>
                <span data-testid="sales-gross-total">
                  {t("sales.grossProfitTotal")}: <strong>{data.gross_profit_total === null ? "-" : fmt(data.gross_profit_total)}</strong>
                </span>
                <span data-testid="sales-rate-total">
                  {t("sales.grossProfitRate")}: <strong>{fmtRate(data.gross_profit_rate)}</strong>
                </span>
                {(["awaiting_payment", "advance_received", "accounts_receivable"] as const).map((state) => {
                  const total = data[`${state}_total`];
                  return (
                    <span key={state} data-testid={`sales-balance-${state}`}>
                      {t(`sales.balance.${state}`)}: <strong>{total === null || total === undefined ? "-" : fmt(Number(total))}</strong>
                    </span>
                  );
                })}
              </div>
            </Card>
          )}

          {(() => {
            const baseColumns: DataTableColumn<SalesOrderItem>[] = [
              {
                key: "order_number",
                header: t("orders.orderNumber"),
                renderCell: (o) => <>{o.order_number}</>,
              },
              {
                key: "name",
                header: t("common.name"),
                renderCell: (o) => <>{o.contact_display_name ?? o.company_name ?? "-"}</>,
              },
              {
                key: "revenue_amount",
                header: t("sales.revenue"),
                renderCell: (o) => (
                  <span data-testid={`sales-revenue-${o.order_id}`}>
                    {o.revenue_amount !== null ? fmt(o.revenue_amount) : "-"}
                  </span>
                ),
              },
              {
                key: "cost_total",
                header: t("sales.cost"),
                renderCell: (o) => <>{o.cost_total !== null ? fmt(o.cost_total) : "-"}</>,
              },
              {
                key: "gross_profit",
                header: t("sales.grossProfit"),
                renderCell: (o) => (
                  <span data-testid={`sales-gross-${o.order_id}`}>
                    {o.missing_costs?.length
                      ? t("financial.waitingCosts", {
                          names: o.missing_costs.map((name) => t(`financial.missing.${name}`)).join(t("financial.missingSeparator")),
                        })
                      : o.gross_profit !== null ? fmt(o.gross_profit) : "-"}
                  </span>
                ),
              },
              {
                key: "gross_profit_rate",
                header: t("sales.grossProfitRate"),
                renderCell: (o) => (
                  <span data-testid={`sales-rate-${o.order_id}`}>
                    {fmtRate(o.gross_profit_rate)}
                  </span>
                ),
              },
              {
                key: "sales_state",
                header: t("sales.moneyState"),
                renderCell: (o) => (
                  <span data-testid={`sales-state-${o.order_id}`}>
                    {o.sales_state && SALES_STATE_BADGES[o.sales_state] ? (
                      <Badge variant={SALES_STATE_BADGES[o.sales_state]}>{t(`sales.state.${o.sales_state}`)}</Badge>
                    ) : (
                      "-"
                    )}
                  </span>
                ),
              },
              {
                key: "paid_at",
                header: t("sales.paidAt"),
                renderCell: (o) => <span data-testid={`sales-paid-${o.order_id}`}>{fmtDate(o.paid_at)}</span>,
              },
              {
                key: "shipped_at",
                header: t("sales.shippedAt"),
                renderCell: (o) => <span data-testid={`sales-shipped-${o.order_id}`}>{fmtDate(o.shipped_at)}</span>,
              },
              {
                key: "created_at",
                header: t("common.createdAt"),
                renderCell: (o) => <>{new Date(o.created_at).toLocaleDateString("ja-JP")}</>,
              },
            ];
            const actionsCol: DataTableColumn<SalesOrderItem> = {
              key: "actions",
              header: t("common.actions"),
              renderCell: (o) => (
                <Button variant="secondary" size="sm"
                  type="button"

                  data-testid={`sales-edit-${o.order_id}`}
                  onClick={() => setEditing(o)}
                >
                  {t("sales.editFinancial")}
                </Button>
              ),
            };
            const columns = [...baseColumns, ...(canEdit ? [actionsCol] : [])];
            return (
              <DataTable<SalesOrderItem>
                columns={columns}
                data={data?.items ?? []}
                rowKey={(o) => String(o.order_id)}
                emptyState={<span>{t("sales.noData")}</span>}
              />
            );
          })()}
        </>
      )}

      {editing && (
        <OrderFinancialPanel
          orderId={editing.order_id}
          orderNumber={editing.order_number}
          amountsFromInvoice={editing.amounts_from_invoice}
          missingCosts={editing.missing_costs ?? undefined}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            void load();
          }}
        />
      )}
    </PageLayout>
  );
}
