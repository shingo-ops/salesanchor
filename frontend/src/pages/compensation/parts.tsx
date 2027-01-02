/** 報酬の一覧と詳細で同じ形に出す小さな部品 */
import { useTranslation } from "react-i18next";

import { Badge, type BadgeVariant } from "../../components/Badge";
import { DataTable } from "../../components/DataTable";
import { SectionCard } from "../../components/SectionCard";
import { formatDate, missingCostKey, type PayStatus, type PendingOrder } from "./types";

const STATUS_VARIANTS: Record<PayStatus, BadgeVariant> = { paid: "success", unpaid: "warning", none: "neutral" };

export function PayStatusBadge({ status, paidAt }: { status: PayStatus; paidAt: string | null }) {
  const { t } = useTranslation();
  return (
    <>
      <Badge variant={STATUS_VARIANTS[status]}>{t(`compensation.status.${status}`)}</Badge>
      {paidAt && <span className="text-muted"> {formatDate(paidAt)}</span>}
    </>
  );
}

export function PendingOrdersCard({ orders }: { orders: PendingOrder[] }) {
  const { t } = useTranslation();
  if (orders.length === 0) return null;
  return (
    <SectionCard title={t("compensation.pendingTitle")}>
      <DataTable<PendingOrder>
        mobileCards
        data={orders}
        rowKey={(o) => String(o.order_id)}
        columns={[
          { key: "order_number", header: t("orders.orderNumber") },
          { key: "company_name", header: t("compensation.company"), renderCell: (o) => o.company_name ?? "—" },
          {
            key: "missing",
            header: t("compensation.missing"),
            renderCell: (o) =>
              o.missing_costs.map((name) => t(missingCostKey(name))).join(t("financial.missingSeparator")),
          },
        ]}
      />
    </SectionCard>
  );
}
