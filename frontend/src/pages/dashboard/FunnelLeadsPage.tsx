/**
 * FunnelLeadsPage — リード流入分析 下層ページ（PR5）
 * /dashboard/leads
 * チャネル別: きっかけ × チャネル × リード数 × 転換率 × 成約率 × 平均単価 × 粗利
 */

import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { PageLayout } from "../../components/PageLayout";
import { DataTable, type DataTableColumn } from "../../components/DataTable";
import { channelsPath, FUNNEL_MOCK, type ChannelRow, type ChannelsResponse } from "../../api/funnel";
import { LoadingBlock, Spinner } from "../../components/loading";
import { useApiQuery } from "../../lib/query/apiQuery";
import { MOCK_CHANNELS } from "../../mocks/funnelFixtures";

interface ChannelRowWithId extends ChannelRow {
  id: number;
}

interface LeadSummaryResponse {
  leads: {
    excluded: number;
  };
}

function fmtMoney(n: number, man: string): string {
  if (n >= 10_000) return `¥${Math.round(n / 10_000)}${man}`;
  return `¥${n.toLocaleString("ja-JP")}`;
}

export default function FunnelLeadsPage() {
  const { t } = useTranslation();

  const currentMonth = (() => {
    const now = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Tokyo" }));
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  })();

  const channelsQ = useApiQuery<ChannelsResponse>(channelsPath(currentMonth), { enabled: !FUNNEL_MOCK });
  // このページは管理視点固定なので、対象外も team スコープで揃える。
  const summaryQ = useApiQuery<LeadSummaryResponse>("/analytics/summary?period=1m&tab=team");
  const rows = useMemo<ChannelRowWithId[]>(
    () => ((FUNNEL_MOCK ? MOCK_CHANNELS : channelsQ.data)?.rows ?? []).map((r, i) => ({ ...r, id: i + 1 })),
    [channelsQ.data],
  );
  const summary = summaryQ.data ?? null;
  const loading = (!FUNNEL_MOCK && channelsQ.isPending) || summaryQ.isPending;
  const refreshing = (channelsQ.isFetching || summaryQ.isFetching) && !loading;

  const columns: DataTableColumn<ChannelRowWithId>[] = [
    {
      key: "initiative",
      header: t("funnel.colInitiative"),
      renderCell: (row) => (
        <span className={`fl-initiative-chip fl-initiative--${row.initiative}`}>
          {t(`initiative.${row.initiative}_short`)}
        </span>
      ),
    },
    {
      key: "channel",
      header: t("funnel.colChannel"),
      renderCell: (row) => row.channel,
    },
    {
      key: "leads",
      header: t("funnel.leads"),
      renderCell: (row) => `${row.leads}${t("funnel.unitDeal")}`,
    },
    {
      key: "conversion_rate",
      header: t("funnel.conversion"),
      renderCell: (row) => `${row.conversion_rate}%`,
    },
    {
      key: "win_rate",
      header: t("funnel.wonRate"),
      renderCell: (row) => `${row.win_rate}%`,
    },
    {
      key: "avg_order_value",
      header: t("funnel.colAvgOrderValue"),
      renderCell: (row) => fmtMoney(row.avg_order_value, t("common.unitMan")),
    },
    {
      key: "gross_margin",
      header: t("funnel.grossMargin"),
      renderCell: (row) => (row.gross_margin === null ? "-" : fmtMoney(row.gross_margin, t("common.unitMan"))),
    },
  ];

  return (
    <PageLayout
      navKey="nav.dashboard"
      subtitleKey="funnel.leadsPageTitle"
      headerLeft={refreshing ? <Spinner size="sm" /> : undefined}
    >
      {loading ? (
        <LoadingBlock />
      ) : (
        <>
          <div
            style={{
              display: "flex",
              justifyContent: "flex-end",
              marginBottom: "var(--space-4)",
            }}
          >
            <div
              style={{
                display: "inline-flex",
                alignItems: "baseline",
                gap: "var(--space-2)",
                padding: "var(--space-3) var(--space-4)",
                borderRadius: "var(--radius-lg)",
                background: "var(--bg-surface)",
                border: "1px solid var(--border)",
              }}
            >
              <span style={{ color: "var(--text-secondary)", fontSize: "var(--font-sm)" }}>
                {t("dashboard.leadExcluded")}
              </span>
              <strong style={{ color: "var(--text-primary)", fontSize: "var(--font-lg)" }}>
                {summary?.leads.excluded ?? 0}
              </strong>
            </div>
          </div>
          <style>{`
            .fl-initiative-chip { display: inline-flex; align-items: center; padding: 2px var(--space-2); border-radius: var(--radius-badge); font-size: var(--font-xs); font-weight: var(--font-weight-semi); white-space: nowrap; }
            .fl-initiative--inbound { background: var(--accent-bg-subtle); color: var(--accent); }
            .fl-initiative--outbound { background: var(--success-bg); color: var(--success-text); }
          `}</style>
          <DataTable<ChannelRowWithId>
            columns={columns}
            data={rows}
            rowKey={(row) => String(row.id)}
            emptyState={<p style={{ textAlign: "center", color: "var(--text-muted)", fontSize: "var(--font-sm)" }}>{t("dashboard.noData")}</p>}
          />
        </>
      )}
    </PageLayout>
  );
}
