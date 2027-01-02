/**
 * 受注管理 — データテーブル（区切り4 / ADR-021 改修・invoice-order-link 便2-UI）。
 *
 * 状態の札は orders.status だけを読む（画面で段階を計算しない）。
 * 状態ごとに出す操作は便2-UI のカード §2-2 の表どおりで、権限の無い操作は出さない。
 *
 * 売上 / 粗利 / 粗利率 列は売上管理ページ（/sales）へ、報酬列は管理センターの報酬
 * （/management-center/compensation）へ分離したため本テーブルからは削除済み。
 */

import { useTranslation } from "react-i18next";
import { NavLink } from "react-router-dom";
import { usePermissions } from "../../hooks/usePermissions";
import type { OrderListItem } from "./orders.types";
import { fmtCurrency } from "./useOrdersState";
import { getStatusPresentation } from "../../utils/statusPresentation";
import { DataTable } from "../../components/DataTable";
import type { DataTableColumn } from "../../components/DataTable";
import { Button } from "../../components/Button";
import type { OrderActionKind } from "./OrderActionModals";

export interface OrderTableActions {
  openShipping: (o: OrderListItem) => void;
  openPurchase: (o: OrderListItem) => void;
  openSourcing: (o: OrderListItem) => void;
  openReturns: (o: OrderListItem) => void;
  openAction: (kind: OrderActionKind, o: OrderListItem) => void;
}

interface Props {
  orders: OrderListItem[];
  actions: OrderTableActions;
  STATUS_LABELS: Record<string, string>;
  handleEdit: (o: OrderListItem) => void;
}

/** 発送先（都市 + 国コード）を簡易表示。両方無ければ "-"。 */
function shippingTo(o: OrderListItem): string {
  const parts = [o.shipping_city, o.shipping_country_code].filter(Boolean);
  return parts.length > 0 ? parts.join(", ") : "-";
}

export function OrdersTable({ orders, actions, STATUS_LABELS, handleEdit }: Props) {
  const { t } = useTranslation();
  const { hasPermission } = usePermissions();
  const canLinkCustomer = hasPermission("customers.view");
  const canViewInvoice = hasPermission("invoices.view");
  const canUpdate = hasPermission("orders.update");
  const canDecide = hasPermission("orders.confirm_purchase");
  const canCancelWithVoid = canUpdate && hasPermission("invoices.void");

  const actionButton = (kind: OrderActionKind, o: OrderListItem) => (
    <Button
      variant={kind === "cancel" ? "danger" : "secondary"}
      size="sm"
      onClick={() => actions.openAction(kind, o)}
      data-testid={`action-${kind}-${o.id}`}
    >
      {t(`orders.actions.${kind}`)}
    </Button>
  );

  const sourcingButton = (o: OrderListItem, decide: boolean) => (
    <Button variant="secondary" size="sm" onClick={() => actions.openSourcing(o)} data-testid={`open-sourcing-${o.id}`}>
      {t(decide && canDecide ? "orders.actions.decideSources" : "orders.actions.viewSources")}
    </Button>
  );

  const issueLabelButton = (o: OrderListItem) => (
    <Button variant="secondary" size="sm" onClick={() => actions.openShipping(o)} data-testid={`issue-label-${o.id}`}>
      {t("orders.issueLabel")}
    </Button>
  );

  /** 請求書から作った注文の、状態ごとの操作 */
  const flowActions = (o: OrderListItem) => {
    switch (o.status) {
      case "awaiting_payment":
        return (
          <>
            {sourcingButton(o, true)}
            {canCancelWithVoid && actionButton("cancel", o)}
          </>
        );
      case "sourcing":
        return (
          <>
            {sourcingButton(o, true)}
            {canUpdate && actionButton("trouble", o)}
            {canUpdate && actionButton("cancel", o)}
          </>
        );
      case "awaiting_shipping":
        return (
          <>
            {sourcingButton(o, false)}
            {canDecide && actionButton("unconfirm", o)}
            {canUpdate && issueLabelButton(o)}
            {canUpdate && actionButton("ship", o)}
            {canUpdate && actionButton("trouble", o)}
            {canUpdate && actionButton("cancel", o)}
          </>
        );
      case "completed":
        return (
          <>
            {sourcingButton(o, false)}
            {canUpdate && actionButton("trouble", o)}
          </>
        );
      case "trouble":
        return (
          <>
            {sourcingButton(o, false)}
            {canUpdate && actionButton("resolve", o)}
            {canUpdate && !o.shipped_at && actionButton("cancel", o)}
            {canUpdate && o.shipped_at && (
              <Button variant="secondary" size="sm" onClick={() => actions.openReturns(o)} data-testid={`open-returns-${o.id}`}>
                {t("orders.actions.returns")}
              </Button>
            )}
          </>
        );
      default:
        return sourcingButton(o, false);
    }
  };

  const columns: DataTableColumn<OrderListItem>[] = [
    {
      key: "order_number",
      header: t("orders.orderNumber"),
    },
    {
      key: "invoice_number",
      header: t("orders.invoiceNumber"),
      renderCell: (o) => {
        if (!o.invoice_number) return "-";
        return canViewInvoice && o.invoice_id !== null ? (
          <NavLink to={`/invoices/${o.invoice_id}`}>{o.invoice_number}</NavLink>
        ) : (
          o.invoice_number
        );
      },
    },
    {
      key: "name",
      header: t("common.name"),
      renderCell: (o) => {
        const name = o.contact_display_name ?? o.company_name ?? `#${o.company_id}`;
        return canLinkCustomer ? (
          <NavLink to={`/crm/companies/${o.company_id}`}>{name}</NavLink>
        ) : (
          name
        );
      },
    },
    {
      key: "shippingTo",
      header: t("orders.shippingTo"),
      renderCell: (o) => <span data-testid={`ship-cell-to-${o.id}`}>{shippingTo(o)}</span>,
    },
    {
      key: "currency",
      header: t("common.currency"),
      renderCell: (o) => o.currency ?? "-",
    },
    {
      key: "total_amount",
      header: t("common.amount"),
      renderCell: (o) => o.total_amount !== null ? fmtCurrency(o.total_amount, o.currency) : "-",
    },
    {
      key: "status",
      header: t("common.status"),
      renderCell: (o) => (
        <span data-testid={`status-cell-${o.id}`}>
          <span className={`badge badge-${getStatusPresentation("order", o.status).badgeVariant}`}>
            {STATUS_LABELS[o.status] || o.status}
          </span>
          {o.status === "trouble" && o.trouble_reason && <span>{o.trouble_reason}</span>}
        </span>
      ),
    },
    {
      key: "created_at",
      header: t("common.createdAt"),
      renderCell: (o) => new Date(o.created_at).toLocaleDateString("ja-JP"),
    },
    {
      key: "actions",
      header: t("common.actions"),
      renderCell: (o) => (
        <span className="actions">
          {canUpdate && (
            <Button variant="secondary" size="sm" onClick={() => handleEdit(o)}>{t("common.edit")}</Button>
          )}
          {o.reservation_timing && flowActions(o)}
          {/* 補助操作（発送 / 仕入 詳細パネル）は常時参照可 */}
          <Button variant="secondary" size="sm" onClick={() => actions.openShipping(o)} data-testid={`open-shipping-${o.id}`}>
            {t("orders.shipping")}
          </Button>
          <Button variant="secondary" size="sm" onClick={() => actions.openPurchase(o)} data-testid={`open-purchase-${o.id}`}>
            {t("orders.purchase")}
          </Button>
        </span>
      ),
    },
  ];

  return (
    <DataTable
      columns={columns}
      data={orders}
      rowKey={(o) => String(o.id)}
      emptyState={<span className="empty">{t("orders.noOrders")}</span>}
    />
  );
}
