/** 1人の月の明細。支払い済みにする／未払いに戻すと、担当者の直しもここで行う */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";

import { Button } from "../../components/Button";
import ConfirmModal from "../../components/ConfirmModal";
import { DataTable } from "../../components/DataTable";
import { LoadingBlock } from "../../components/loading";
import { PageLayout } from "../../components/PageLayout";
import { SectionCard } from "../../components/SectionCard";
import { SelectControl } from "../../components/Select";
import { Stack } from "../../components/Stack";
import { usePermissions } from "../../hooks/usePermissions";
import { api } from "../../lib/api";
import { apiErrorReasonMessage } from "../../lib/apiErrorReason";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { PayStatusBadge, PendingOrdersCard } from "./parts";
import {
  COMPENSATION_PATH, MANAGE_PERMISSION, formatYen, rateToPercent, readMonth,
  type DetailResponse, type Line, type MonthlyResponse,
} from "./types";

export default function CompensationDetailPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const invalidate = useInvalidateApi();
  const { userId } = useParams();
  const [params] = useSearchParams();
  const { hasPermission } = usePermissions();
  const manage = hasPermission(MANAGE_PERMISSION);
  const month = readMonth(params.get("month"));
  const detailQ = useApiQuery<DetailResponse>(`/compensation/monthly/${userId}?month=${month}`);
  const data = detailQ.data;
  // 担当者の候補は月の一覧の人の行から作る（直せる行がある時だけ読む）
  const monthlyQ = useApiQuery<MonthlyResponse>(`/compensation/monthly?month=${month}`, {
    enabled: data?.lines.some((l) => l.editable) === true,
  });
  const [confirming, setConfirming] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [saveError, setSaveError] = useState("");

  const write = async (send: () => Promise<unknown>) => {
    setBusy(true);
    setSaveError("");
    try {
      await send();
      await invalidate(["compensation"]);
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : t("common.saveError"));
    } finally {
      setBusy(false);
      setConfirming(null);
    }
  };

  const back = (
    <Button
      variant="secondary" size="sm" type="button"
      onClick={() => navigate(`${COMPENSATION_PATH}?month=${month}`)}
    >
      {t("common.back")}
    </Button>
  );

  if (detailQ.isPending || detailQ.error || !data) {
    return (
      <PageLayout navKey="nav.compensation" subtitleKey="compensation.detailSubtitle" headerStart={back}>
        {detailQ.isPending ? (
          <LoadingBlock />
        ) : (
          <div className="error-message">{detailQ.error?.message ?? t("common.fetchError")}</div>
        )}
      </PageLayout>
    );
  }

  const { row } = data;
  const [year, monthNumber] = month.split("-").map(Number);
  const name = row.name || "—";
  const candidates = (monthlyQ.data?.rows ?? []).map((r) => ({ value: String(r.user_id), label: r.name || "—" }));
  if (!candidates.some((c) => c.value === String(row.user_id))) {
    candidates.unshift({ value: String(row.user_id), label: name });
  }
  const reasons = row.blocked_reasons.map(
    (code) => apiErrorReasonMessage(code) ?? t("compensation.blockedUnknown"),
  );

  return (
    <PageLayout titleText={name} subtitleKey="compensation.detailSubtitle" headerStart={back}>
      <Stack gap="4">
        {saveError && <div className="error-message">{saveError}</div>}
        {monthlyQ.error && <div className="error-message">{monthlyQ.error.message}</div>}

        <SectionCard title={t("compensation.monthLabel", { year, month: monthNumber })}>
          <Stack gap="3">
            <p>
              {t("compensation.total")}: <strong data-testid="compensation-total">{formatYen(row.amount)}</strong>
            </p>
            <p>
              {t("compensation.payStatus")}: <PayStatusBadge status={row.status} paidAt={row.paid_at} />
            </p>
            {row.paid_by_name && (
              <p>
                {t("compensation.paidBy")}: {row.paid_by_name}
              </p>
            )}
            {manage && (row.status === "paid" ? (
              <div>
                <Button variant="secondary" type="button" loading={busy} onClick={() => setConfirming(false)}>
                  {t("compensation.markUnpaid")}
                </Button>
              </div>
            ) : (
              <Stack gap="1">
                <div>
                  <Button
                    type="button" loading={busy} disabled={reasons.length > 0}
                    onClick={() => setConfirming(true)}
                  >
                    {t("compensation.markPaid")}
                  </Button>
                </div>
                {reasons.length > 0 && (
                  <div className="text-muted" data-testid="compensation-blocked">
                    <Stack gap="1">
                      {reasons.map((reason) => (
                        <p key={reason}>{reason}</p>
                      ))}
                    </Stack>
                  </div>
                )}
              </Stack>
            ))}
          </Stack>
        </SectionCard>

        <DataTable<Line>
          mobileCards
          data={data.lines}
          rowKey={(l) => `${l.order_id}-${l.role}`}
          emptyState={<span>{t("compensation.noLines")}</span>}
          columns={[
            { key: "order_number", header: t("orders.orderNumber") },
            { key: "company_name", header: t("compensation.company"), renderCell: (l) => l.company_name ?? "—" },
            { key: "role", header: t("compensation.roleName"), renderCell: (l) => t(`compensation.role.${l.role}`) },
            {
              key: "shipped_date",
              header: t("compensation.shippedDate"),
              renderCell: (l) => l.shipped_date?.replace(/-/g, "/") ?? "—",
            },
            { key: "basis", header: t("compensation.basisColumn"), renderCell: (l) => t(`compensation.basis.${l.basis}`) },
            {
              key: "basis_amount",
              header: t("compensation.basisAmount"),
              renderCell: (l) => (l.basis_amount === null ? "—" : formatYen(l.basis_amount)),
            },
            { key: "rate", header: t("compensation.percent"), renderCell: (l) => `${rateToPercent(l.rate)}%` },
            { key: "fixed_amount", header: t("compensation.fixed"), renderCell: (l) => formatYen(l.fixed_amount) },
            { key: "amount", header: t("compensation.amount"), renderCell: (l) => formatYen(l.amount) },
            {
              key: "assignee",
              header: t("compensation.assignee"),
              renderCell: (l) =>
                l.editable ? (
                  <SelectControl
                    aria-label={`${l.order_number} ${t(`compensation.role.${l.role}`)}`}
                    value={String(row.user_id)}
                    disabled={busy}
                    options={candidates}
                    onChange={(e) => {
                      const next = Number(e.target.value);
                      if (next !== row.user_id) {
                        void write(() => api.put(`/compensation/orders/${l.order_id}/roles/${l.role}`, { user_id: next }));
                      }
                    }}
                  />
                ) : (
                  name
                ),
            },
          ]}
        />

        <PendingOrdersCard orders={data.pending_orders} />
      </Stack>

      <ConfirmModal
        open={confirming !== null}
        title={t(confirming ? "compensation.markPaid" : "compensation.markUnpaid")}
        message={t(confirming ? "compensation.confirmPaid" : "compensation.confirmUnpaid", {
          name, amount: formatYen(row.amount),
        })}
        confirmLoading={busy}
        onCancel={() => setConfirming(null)}
        onConfirm={() => {
          const paid = confirming === true;
          if (!busy) void write(() => api.put(`/compensation/monthly/${row.user_id}/payout`, { month, paid }));
        }}
      />
    </PageLayout>
  );
}
