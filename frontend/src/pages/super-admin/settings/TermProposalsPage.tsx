/**
 * /super-admin/settings/translation-term-proposals — 会社からの用語の提案（運営専用・ADR-1101）。
 * 認める時は、ここに見せている中身の updated_at を送る。会社・人・メモは受け口が返さない。
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ApiError, api } from "../../../lib/api";
import { useApiQuery, useInvalidateApi } from "../../../lib/query/apiQuery";
import { Button } from "../../../components/Button";
import ConfirmModal from "../../../components/ConfirmModal";
import { DataTable, type DataTableColumn } from "../../../components/DataTable";
import { LoadingBlock, Spinner } from "../../../components/loading";
import { Modal } from "../../../components/Modal";
import { PageLayout } from "../../../components/PageLayout";
import {
  PER_PAGE,
  SHARED_TARGET,
  STALE_CODES,
  aliasText,
  termName,
  type TermProposal,
  type TermProposalList,
} from "../../translation-terms/terms";

type Move = "approve" | "reject";

const ROW = { display: "flex", gap: "var(--space-2)", alignItems: "center", flexWrap: "wrap" } as const;

export default function TermProposalsPage() {
  const { t, i18n } = useTranslation();
  const [page, setPage] = useState(1);
  const [actionError, setActionError] = useState("");
  const [modalError, setModalError] = useState("");
  const [selected, setSelected] = useState<TermProposal | null>(null);
  const [confirming, setConfirming] = useState<Move | null>(null);
  const [busy, setBusy] = useState(false);

  const params = new URLSearchParams({ limit: String(PER_PAGE), offset: String((page - 1) * PER_PAGE) });
  const listQ = useApiQuery<TermProposalList>(`${SHARED_TARGET.path}/proposals?${params.toString()}`, {
    keepPrevious: true,
  });
  const items = listQ.data?.items ?? [];
  const total = listQ.data?.total ?? 0;
  const invalidate = useInvalidateApi();
  // 頭が同じなので、提案の一覧と全社共通の用語の一覧の両方が取り直される
  const reload = () => void invalidate(SHARED_TARGET.cacheHead);
  const shownError =
    actionError || (listQ.error ? (listQ.error instanceof Error ? listQ.error.message : t("common.fetchError")) : "");

  const open = (proposal: TermProposal) => {
    setActionError("");
    setModalError("");
    setSelected(proposal);
  };

  const decide = async (proposal: TermProposal, move: Move) => {
    if (busy) return;
    setBusy(true);
    setModalError("");
    try {
      await api.post(
        `${SHARED_TARGET.path}/proposals/${proposal.card_id}/${move}`,
        move === "approve" ? { expected_updated_at: proposal.updated_at } : {},
      );
      setSelected(null);
      reload();
    } catch (e) {
      const message = e instanceof Error ? e.message : t("common.operationError");
      if (e instanceof ApiError && typeof e.responseDetail === "string" && STALE_CODES.has(e.responseDetail)) {
        setSelected(null);
        setActionError(message);
        reload();
      } else {
        setModalError(message);
      }
    } finally {
      setBusy(false);
    }
  };

  const columns: DataTableColumn<TermProposal>[] = [
    { key: "ja", header: t("translationTerms.columns.ja"), renderCell: (p) => termName(p, "ja") },
    { key: "en", header: t("translationTerms.columns.en"), renderCell: (p) => termName(p, "en") },
    {
      key: "aliases",
      header: t("translationTerms.columns.aliases"),
      renderCell: (p) => aliasText(p, t("translationTerms.listSeparator")),
    },
    { key: "kind", header: t("translationTerms.columns.kind"), renderCell: (p) => t(`translationTerms.kind.${p.kind}`) },
    {
      key: "updatedAt",
      header: t("translationTerms.proposals.updatedAt"),
      renderCell: (p) => new Date(p.updated_at).toLocaleString(i18n.language),
    },
  ];

  const fields: [string, string][] = selected
    ? [
        ["translationTerms.columns.ja", termName(selected, "ja")],
        ["translationTerms.columns.en", termName(selected, "en")],
        ["translationTerms.columns.kind", t(`translationTerms.kind.${selected.kind}`)],
        ["translationTerms.proposals.updatedAt", new Date(selected.updated_at).toLocaleString(i18n.language)],
      ]
    : [];

  return (
    <PageLayout
      navKey="nav.superAdminTermProposals"
      subtitleKey="translationTerms.proposals.subtitle"
      headerLeft={listQ.isFetching && !listQ.isPending ? <Spinner size="sm" /> : undefined}
    >
      {shownError && <div className="error-message" role="alert">{shownError}</div>}

      {listQ.isPending ? (
        <LoadingBlock />
      ) : (
        <DataTable<TermProposal>
          columns={columns}
          data={items}
          rowKey={(p) => String(p.card_id)}
          onRowClick={open}
          emptyState={t("translationTerms.proposals.empty")}
          page={page}
          hasNextPage={page * PER_PAGE < total && !listQ.isPlaceholderData}
          onPageChange={setPage}
        />
      )}

      {selected && (
        <Modal
          open
          // 確かめの窓が開いている間の Esc は、確かめの窓だけを閉じる
          onClose={() => {
            if (!confirming) setSelected(null);
          }}
          title={t("translationTerms.proposals.detailTitle")}
          size="md"
        >
          {modalError && <div className="error-message" role="alert">{modalError}</div>}
          <dl>
            {fields.map(([key, value]) => (
              <div key={key} style={ROW}>
                <dt>{t(key)}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>

          <h3>{t("translationTerms.words")}</h3>
          <ul>
            {selected.words.map((w) => (
              <li key={`${w.role}-${w.lang}-${w.word}`} style={ROW}>
                <span>{`${t(`translationTerms.role.${w.role}`)} / ${t(`translationTerms.lang.${w.lang}`)}`}</span>
                <span>{w.word}</span>
              </li>
            ))}
          </ul>

          <div className="form-actions">
            <Button variant="secondary" disabled={busy} onClick={() => setConfirming("reject")}>
              {t("translationTerms.proposals.reject")}
            </Button>
            <Button variant="primary" disabled={busy} onClick={() => setConfirming("approve")}>
              {t("translationTerms.proposals.approve")}
            </Button>
          </div>
        </Modal>
      )}

      <ConfirmModal
        open={confirming !== null}
        title={t(`translationTerms.proposals.confirm.${confirming ?? "reject"}Title`)}
        message={t(`translationTerms.proposals.confirm.${confirming ?? "reject"}Message`)}
        confirmLabel={t(`translationTerms.proposals.confirm.${confirming ?? "reject"}Button`)}
        onConfirm={() => {
          const move = confirming;
          setConfirming(null);
          if (move && selected) void decide(selected, move);
        }}
        onCancel={() => setConfirming(null)}
      />
    </PageLayout>
  );
}
