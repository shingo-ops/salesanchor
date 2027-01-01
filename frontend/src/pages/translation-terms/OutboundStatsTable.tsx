/**
 * OutboundStatsTable — 送る訳の手直しの、月ごとの4つの数（ADR-1101・会社用の用語の画面だけ）。
 * 数が読めなくても、用語の一覧は使える。失敗の文はこの場所にだけ出す。
 */
import { useTranslation } from "react-i18next";
import { useApiQuery } from "../../lib/query/apiQuery";
import { DataTable, type DataTableColumn } from "../../components/DataTable";
import { LoadingBlock } from "../../components/loading";
import { EMPTY_NAME } from "./terms";

interface MonthStats {
  month: string;
  sent: number;
  edited_rate: number | null;
  changed_ratio: number | null;
  confirm_seconds: number | null;
}

interface OutboundStats {
  min_count: number;
  months: MonthStats[];
}

const percent = (value: number | null) => (value === null ? EMPTY_NAME : `${Math.round(value * 100)}%`);

export default function OutboundStatsTable() {
  const { t } = useTranslation();
  const statsQ = useApiQuery<OutboundStats>("/translation/outbound-stats");

  const duration = (seconds: number | null) => {
    if (seconds === null) return EMPTY_NAME;
    if (seconds < 60) return t("translationTerms.stats.seconds", { seconds });
    return t("translationTerms.stats.minutesSeconds", {
      minutes: Math.floor(seconds / 60),
      seconds: seconds % 60,
    });
  };

  const columns: DataTableColumn<MonthStats>[] = [
    { key: "month", header: t("translationTerms.stats.month") },
    { key: "sent", header: t("translationTerms.stats.sent") },
    { key: "edited_rate", header: t("translationTerms.stats.editedRate"), renderCell: (m) => percent(m.edited_rate) },
    {
      key: "changed_ratio",
      header: t("translationTerms.stats.changedRatio"),
      renderCell: (m) => percent(m.changed_ratio),
    },
    {
      key: "confirm_seconds",
      header: t("translationTerms.stats.confirmTime"),
      renderCell: (m) => duration(m.confirm_seconds),
    },
  ];

  const body = () => {
    if (statsQ.isPending) return <LoadingBlock />;
    if (!statsQ.data) {
      return <div className="error-message" role="alert">{t("translationTerms.stats.loadError")}</div>;
    }
    return (
      <>
        <DataTable<MonthStats>
          columns={columns}
          data={statsQ.data.months}
          rowKey={(m) => m.month}
          emptyState={t("translationTerms.stats.empty")}
        />
        <p>{t("translationTerms.stats.minNote", { min: statsQ.data.min_count })}</p>
        <p>{t("translationTerms.stats.ratioNote")}</p>
      </>
    );
  };

  return (
    <section data-testid="outbound-stats">
      <h3>{t("translationTerms.stats.title")}</h3>
      {body()}
    </section>
  );
}
