/**
 * TermCardsView — 翻訳の用語の一覧（会社用と運営用で共通・ADR-1101）。
 * 違いは相手先（TermsTarget）と、操作してよいかの2つの真偽で受け取る。
 * ADR-027: 全UI文字列は t("key") 経由。
 * ADR-144: 金型の部品のみ使用。
 */
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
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
  PER_PAGE,
  STATUSES,
  STATUS_VARIANTS,
  aliasText,
  shareKey,
  termName,
  type TermCard,
  type TermList,
  type TermsTarget,
} from "./terms";

interface Props {
  target: TermsTarget;
  navKey: `nav.${string}`;
  canSend: boolean;
  canManage: boolean;
  /** 一覧の下に置く中身。無ければ何も出さない */
  belowList?: ReactNode;
}

export default function TermCardsView({ target, navKey, canSend, canManage, belowList }: Props) {
  const { t } = useTranslation();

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
  const listQ = useApiQuery<TermList>(`${target.path}?${params.toString()}`, { keepPrevious: true });
  const items = listQ.data?.items ?? [];
  const total = listQ.data?.total ?? 0;
  const invalidate = useInvalidateApi();
  const reload = () => void invalidate(target.cacheHead);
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
      renderCell: (c) => aliasText(c, t("translationTerms.listSeparator")),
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
  ];
  if (target.showsSharing) {
    columns.push({
      key: "share",
      header: t("translationTerms.columns.share"),
      renderCell: (c) => {
        const key = shareKey(c);
        return key ? t(key) : "";
      },
    });
  }

  return (
    <PageLayout
      navKey={navKey}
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

      {belowList}

      {selected && (
        <TermDetailModal
          key={selected.id}
          target={target}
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
          target={target}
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
