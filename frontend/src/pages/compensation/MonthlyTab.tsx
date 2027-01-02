/** 「報酬」のタブ。月ごとに1人1行。下に費用の入力待ちと営業の担当者が未定の注文を出す */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useSearchParams } from "react-router-dom";

import { Button } from "../../components/Button";
import { DataTable } from "../../components/DataTable";
import { LoadingBlock } from "../../components/loading";
import { SectionCard } from "../../components/SectionCard";
import { SelectControl } from "../../components/Select";
import { Stack } from "../../components/Stack";
import { api } from "../../lib/api";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { PayStatusBadge, PendingOrdersCard } from "./parts";
import {
  COMPENSATION_PATH, currentMonth, formatYen, readMonth, shiftMonth,
  type MonthlyResponse, type Role, type Row, type SettingsResponse, type UnassignedOrder,
} from "./types";

interface UnassignedSlot extends UnassignedOrder {
  role: Role;
}

export function MonthlyTab({ manage, onOpenSettings }: { manage: boolean; onOpenSettings: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const invalidate = useInvalidateApi();
  const [params, setParams] = useSearchParams();
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const month = readMonth(params.get("month"));
  const monthlyQ = useApiQuery<MonthlyResponse>(`/compensation/monthly?month=${month}`);
  const settingsQ = useApiQuery<SettingsResponse>("/compensation/settings", { enabled: manage });
  const data = monthlyQ.data;
  const [year, monthNumber] = month.split("-").map(Number);

  const goTo = (next: string) => {
    setSaveError("");
    const updated = new URLSearchParams(params);
    updated.set("month", next);
    setParams(updated);
  };

  const assign = async (slot: UnassignedSlot, userId: number) => {
    setSaving(true);
    setSaveError("");
    try {
      await api.put(`/compensation/orders/${slot.order_id}/roles/${slot.role}`, { user_id: userId });
      await invalidate(["compensation"]);
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : t("common.saveError"));
    } finally {
      setSaving(false);
    }
  };

  const slots: UnassignedSlot[] = (data?.unassigned_orders ?? []).flatMap((o) =>
    o.roles.map((role) => ({ ...o, role })),
  );
  const candidates = (data?.rows ?? []).map((r) => ({ value: String(r.user_id), label: r.name || "—" }));

  return (
    <Stack gap="4">
      <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "var(--space-3)" }}>
        <Button variant="secondary" size="sm" type="button" onClick={() => goTo(shiftMonth(month, -1))}>
          {t("compensation.prevMonth")}
        </Button>
        <strong data-testid="compensation-month">
          {t("compensation.monthLabel", { year, month: monthNumber })}
        </strong>
        <Button
          variant="secondary" size="sm" type="button"
          disabled={month >= currentMonth()}
          onClick={() => goTo(shiftMonth(month, 1))}
        >
          {t("compensation.nextMonth")}
        </Button>
      </div>

      {manage && settingsQ.data?.saved === false && (
        <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "var(--space-3)" }}>
          <p className="text-muted">{t("compensation.notSaved")}</p>
          <Button variant="secondary" size="sm" type="button" onClick={onOpenSettings}>
            {t("compensation.openSettings")}
          </Button>
        </div>
      )}
      {settingsQ.error && <div className="error-message">{settingsQ.error.message}</div>}
      {saveError && <div className="error-message">{saveError}</div>}

      {monthlyQ.isPending ? (
        <LoadingBlock />
      ) : monthlyQ.error || !data ? (
        <div className="error-message">{monthlyQ.error?.message ?? t("common.fetchError")}</div>
      ) : (
        <Stack gap="4">
          <DataTable<Row>
            mobileCards
            data={data.rows}
            rowKey={(r) => String(r.user_id)}
            rowTestId={(r) => `compensation-row-${r.user_id}`}
            onRowClick={(r) => navigate(`${COMPENSATION_PATH}/${r.user_id}?month=${month}`)}
            emptyState={<span>{t("compensation.noRows")}</span>}
            columns={[
              { key: "name", header: t("compensation.staff"), renderCell: (r) => r.name || "—" },
              { key: "role_name", header: t("compensation.roleName"), renderCell: (r) => r.role_name || "—" },
              { key: "amount", header: t("compensation.amount"), renderCell: (r) => formatYen(r.amount) },
              {
                key: "status",
                header: t("compensation.payStatus"),
                renderCell: (r) => <PayStatusBadge status={r.status} paidAt={r.paid_at} />,
              },
            ]}
          />

          <PendingOrdersCard orders={data.pending_orders} />

          {slots.length > 0 && (
            <SectionCard title={t("compensation.unassignedTitle")}>
              <DataTable<UnassignedSlot>
                mobileCards
                data={slots}
                rowKey={(s) => `${s.order_id}-${s.role}`}
                columns={[
                  { key: "order_number", header: t("orders.orderNumber") },
                  { key: "company_name", header: t("compensation.company"), renderCell: (s) => s.company_name ?? "—" },
                  { key: "role", header: t("compensation.roleName"), renderCell: (s) => t(`compensation.role.${s.role}`) },
                  {
                    key: "user",
                    header: t("compensation.assignee"),
                    renderCell: (s) => (
                      <SelectControl
                        aria-label={`${s.order_number} ${t(`compensation.role.${s.role}`)}`}
                        value=""
                        disabled={saving}
                        placeholder={t("compensation.choosePerson")}
                        options={candidates}
                        onChange={(e) => {
                          if (e.target.value) void assign(s, Number(e.target.value));
                        }}
                      />
                    ),
                  },
                ]}
              />
            </SectionCard>
          )}
        </Stack>
      )}
    </Stack>
  );
}
