/**
 * TranslationTermsPage — 翻訳の用語（会社用・管理センター内）。
 *
 * ADR-1101: 案を出し、認める権限のある人が認める・断る・直す・外す・全社共通に提案する。
 * ADR-027: 全UI文字列は t("key") 経由。
 * ADR-144: 金型の部品のみ使用。
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { usePermissions } from "../../hooks/usePermissions";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { ContentToolbar } from "../../components/ContentToolbar";
import { DataTable, type DataTableColumn } from "../../components/DataTable";
import { HeaderButton } from "../../components/HeaderButton";
import { LoadingBlock, Spinner } from "../../components/loading";
import { PageLayout } from "../../components/PageLayout";
import { SelectControl } from "../../components/Select";
import { TextField } from "../../components/TextField";
import TermDetailModal from "./TermDetailModal";
import TermFormModal from "./TermFormModal";
import {
  EMPTY_NAME,
  PER_PAGE,
  STATUSES,
  STATUS_VARIANTS,
  TERMS_CACHE_HEAD,
  TERMS_PATH,
  shareKey,
  termName,
  type TermCard,
  type TermList,
} from "./terms";

export default function TranslationTermsPage() {
  const { t } = useTranslation();
  const { hasPermission } = usePermissions();
  const canSend = hasPermission("messaging.send");
  const canManage = hasPermission("translation.terms.manage");

  const [status, setStatus] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [actionError, setActionError] = useState("");
  const [selected, setSelected] = useState<TermCard | null>(null);
  const [formTarget, setFormTarget] = useState<{ card: TermCard | null } | null>(null);

  const params = new URLSearchParams({ limit: String(PER_PAGE), offset: String((page - 1) * PER_PAGE) });
  if (status) params.set("status", status);
  if (search) params.set("q", search);
  const listQ = useApiQuery<TermList>(`${TERMS_PATH}?${params.toString()}`, { keepPrevious: true });
  const items = listQ.data?.items ?? [];
  const total = listQ.data?.total ?? 0;
  const invalidate = useInvalidateApi();
  const reload = () => void invalidate(TERMS_CACHE_HEAD);
  const shownError =
    actionError || (listQ.error ? (listQ.error instanceof Error ? listQ.error.message : t("common.fetchError")) : "");

  const open = (card: TermCard) => {
    setActionError("");
    setSelected(card);
  };

  const columns: DataTableColumn<TermCard>[] = [
    { key: "ja", header: t("translationTerms.columns.ja"), renderCell: (c) => termName(c, "ja") },
    { key: "en", header: t("translationTerms.columns.en"), renderCell: (c) => termName(c, "en") },
    {
      key: "aliases",
      header: t("translationTerms.columns.aliases"),
      renderCell: (c) =>
        c.words
          .filter((w) => w.role === "alias")
          .map((w) => w.word)
          .join(t("translationTerms.listSeparator")) || EMPTY_NAME,
    },
    { key: "kind", header: t("translationTerms.columns.kind"), renderCell: (c) => t(`translationTerms.kind.${c.kind}`) },
    {
      key: "status",
      header: t("translationTerms.columns.status"),
      renderCell: (c) => (
        <>
          <Badge variant={STATUS_VARIANTS[c.status]}>{t(`translationTerms.status.${c.status}`)}</Badge>
          {c.master_inactive && <Badge variant="warning">{t("translationTerms.masterInactive")}</Badge>}
        </>
      ),
    },
    {
      key: "share",
      header: t("translationTerms.columns.share"),
      renderCell: (c) => {
        const key = shareKey(c);
        return key ? t(key) : "";
      },
    },
  ];

  return (
    <PageLayout
      navKey="nav.translationTerms"
      subtitleKey="translationTerms.subtitle"
      headerLeft={listQ.isFetching && !listQ.isPending ? <Spinner size="sm" /> : undefined}
      headerAction={
        canSend ? (
          <HeaderButton
            variant="primary"
            data-testid="translation-terms-new"
            onClick={() => {
              setActionError("");
              setFormTarget({ card: null });
            }}
          >
            {t("translationTerms.createTitle")}
          </HeaderButton>
        ) : undefined
      }
    >
      {shownError && <div className="error-message" role="alert">{shownError}</div>}

      <ContentToolbar
        left={
          <form
            className="search-bar"
            style={{ display: "flex", gap: "var(--space-2)", alignItems: "center" }}
            onSubmit={(e) => {
              e.preventDefault();
              setPage(1);
              setSearch(searchInput.trim());
            }}
          >
            <SelectControl
              aria-label={t("translationTerms.statusFilter")}
              value={status}
              onChange={(e) => {
                setPage(1);
                setStatus(e.target.value);
              }}
              options={[
                { value: "", label: t("common.all") },
                ...STATUSES.map((s) => ({ value: s, label: t(`translationTerms.status.${s}`) })),
              ]}
            />
            <TextField
              type="text"
              size="md"
              className="field-w-md"
              maxLength={100}
              placeholder={t("translationTerms.search")}
              aria-label={t("translationTerms.search")}
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
            <Button type="submit" variant="secondary" size="md">
              {t("common.search")}
            </Button>
            {search && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => {
                  setSearch("");
                  setSearchInput("");
                  setPage(1);
                }}
              >
                {t("common.clear")}
              </Button>
            )}
          </form>
        }
        right={undefined}
      />

      {listQ.isPending ? (
        <LoadingBlock />
      ) : (
        <DataTable<TermCard>
          columns={columns}
          data={items}
          rowKey={(c) => String(c.id)}
          onRowClick={open}
          emptyState={t("translationTerms.empty")}
          page={page}
          hasNextPage={page * PER_PAGE < total && !listQ.isPlaceholderData}
          onPageChange={setPage}
        />
      )}

      {selected && (
        <TermDetailModal
          key={selected.id}
          card={selected}
          canSend={canSend}
          canManage={canManage}
          onClose={() => setSelected(null)}
          onEdit={() => {
            setFormTarget({ card: selected });
            setSelected(null);
          }}
          onChanged={(next) => {
            setSelected((current) => (current && current.id === next.id ? next : current));
            reload();
          }}
          onStale={(message) => {
            setSelected(null);
            setActionError(message);
            reload();
          }}
        />
      )}

      {formTarget && (
        <TermFormModal
          key={formTarget.card?.id ?? "new"}
          card={formTarget.card}
          onClose={() => setFormTarget(null)}
          onSaved={(saved) => {
            // 直した時は、新しい1枚の中身を見せる
            if (formTarget.card) setSelected(saved);
            setFormTarget(null);
            reload();
          }}
          onFailed={reload}
        />
      )}
    </PageLayout>
  );
}
