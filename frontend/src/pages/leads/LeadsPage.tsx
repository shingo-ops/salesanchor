/**
 * リード管理ページ。
 * ステータスフィルター、見込度ランク表示、案件化機能を含む。
 *
 * 変更履歴:
 *   2026-04-16: 初版作成（Phase 1）
 *   2026-04-25: Phase 1-B-2 Step 5c-3 — 案件化モーダルの顧客セレクタを
 *     CompanyContactSelector（company + contact）に置換。
 *   2026-06-11: ADR-122 バッチC3 — 新規作成は Modal のまま、編集を Drawer 化。
 */

import { useCallback, useState, FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api } from "../../lib/api";
import { Modal } from "../../components/Modal";
import { Drawer } from "../../components/Drawer";
import ConfirmModal from "../../components/ConfirmModal";
import CompanyContactSelector from "../../components/CompanyContactSelector";
import MergeLeadModal from "../../components/MergeLeadModal";
import PriorityScoreBadge, { type CustomerScoreData } from "../../components/PriorityScoreBadge";
import { Select } from "../../components/Select";
import { ContentToolbar } from "../../components/ContentToolbar";
import { usePermissions } from "../../hooks/usePermissions";
import { useSSE } from "../../hooks/useSSE";
import { Button } from "../../components/Button";
import { PageLayout } from "../../components/PageLayout";
import { getStatusPresentation } from "../../utils/statusPresentation";
import { LEAD_STATUS_CODES, type LeadStatusCode } from "../../constants/leadStatus";
import { DataTable } from "../../components/DataTable";
import type { DataTableColumn } from "../../components/DataTable";
import { useRecordDrawer } from "../../hooks/useRecordDrawer";
import { LeadFormFields, buildLostReasonUpdatePayload, type LeadFormState } from "./LeadFormFields";
import { closeReasonsPath, type CloseReasonResponse } from "../../api/closeReasons";
import { TextFieldControl } from "../../components/TextField";
import { LeadCreateModal } from "./LeadCreateModal";
import { LoadingBlock, Spinner } from "../../components/loading";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";

/* ------------------------------------------------------------------ */
/* Lead types                                                           */
/* ------------------------------------------------------------------ */

interface Lead {
  id: number;
  lead_code: string | null;
  customer_name: string;
  company_name: string | null;
  email: string | null;
  phone: string | null;
  channel_type: string | null;
  initiative: string | null;
  type: string | null;
  status: string;
  temperature: string | null;
  estimated_scale: string | null;
  customer_type: string | null;
  response_speed: string | null;
  monthly_forecast: number | null;
  prospect_rank: string | null;
  assigned_to: number | null;
  notes: string | null;
  country: string | null;
  created_at: string;
  updated_at: string;
  discord_user_id: string | null;
  discord_role_sync_status: string | null;
  // ADR-107: 優先度スコア（社内専用・顧客非公開）
  priority_score?: CustomerScoreData | null;
}

const emptyEditForm: LeadFormState = {
  customer_name: "", email: "", phone: "",
  status: "lead", type: "", notes: "", country: "",
  close_reason_id: "", close_reason_memo: "",
};

const toForm = (l: Lead): LeadFormState => ({
  customer_name: l.customer_name,
  email: l.email || "",
  phone: l.phone || "",
  status: l.status,
  type: l.type || "",
  notes: l.notes || "",
  country: l.country || "",
  close_reason_id: "",
  close_reason_memo: "",
});

/* ------------------------------------------------------------------ */
/* Main LeadsPage                                                       */
/* ------------------------------------------------------------------ */

export default function LeadsPage() {
  const { t } = useTranslation();
  const { hasPermission } = usePermissions();
  const navigate = useNavigate();

  const [statusFilter, setStatusFilter] = useState("");
  // 新規作成 Modal
  const [showCreate, setShowCreate] = useState(false);
  // 編集 Drawer
  const { drawerOpen, editId, editForm, baseForm, setEditForm, handleRowClick, closeDrawer } =
    useRecordDrawer<Lead, LeadFormState>({ toForm, emptyForm: emptyEditForm });
  const [error, setError] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<Lead | null>(null);
  const [mergeSource, setMergeSource] = useState<Lead | null>(null);
  const [convertTarget, setConvertTarget] = useState<Lead | null>(null);
  const [convertForm, setConvertForm] = useState({ title: "", amount: "" });
  const [convertCompanyId, setConvertCompanyId] = useState<number | null>(null);
  const [convertContactId, setConvertContactId] = useState<number | null>(null);
  const [convertSelectorError, setConvertSelectorError] = useState("");

  // ADR-109: status codes with i18n labels
  const LEAD_STATUSES: LeadStatusCode[] = [...LEAD_STATUS_CODES];
  const translateLeadStatus = (status: string) =>
    t(`leads.statusCode.${status}`, { defaultValue: status });

  const leadsPath = `/leads${statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : ""}`;
  const leadsQ = useApiQuery<Lead[]>(leadsPath, { keepPrevious: true });
  const leads = leadsQ.data ?? [];
  const reasonsQ = useApiQuery<CloseReasonResponse[]>(closeReasonsPath("lost"));
  const closeReasonOptions = reasonsQ.data ?? [];
  const invalidate = useInvalidateApi();
  const loadLeads = useCallback(() => invalidate(["leads"]), [invalidate]);
  const loadError = leadsQ.error ?? reasonsQ.error;
  const shownError = error || (loadError ? (loadError instanceof Error ? loadError.message : t("common.fetchError")) : "");

  // Phase 3 SSE: 他スタッフのリード作成・更新・削除を即時反映
  useSSE({
    endpoint: "/api/v1/leads/stream",
    onUpdate: useCallback(() => { loadLeads(); }, [loadLeads]),
  });

  /* ── Drawer 編集（7項目） ── */
  const handleEditSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!editId || !editForm) return;
    setError("");
    const toNull = (v: string) => (v ? v : null);
    try {
      const lostReasonPayload = buildLostReasonUpdatePayload(
        editForm.status,
        editForm.close_reason_id,
        editForm.close_reason_memo,
      );
      await api.patch(`/leads/${editId}`, {
        customer_name: editForm.customer_name,
        email: toNull(editForm.email),
        phone: toNull(editForm.phone),
        // ADR-1091: 選び直したときだけ送る（開いている間に自動で既存顧客になった人を古い段階で戻さない）
        ...(editForm.status !== baseForm.status ? { status: editForm.status } : {}),
        type: toNull(editForm.type),
        notes: toNull(editForm.notes),
        country: toNull(editForm.country),
        ...lostReasonPayload,
      });
      closeDrawer();
      loadLeads();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.saveError"));
    }
  };

  const performDelete = async () => {
    if (!deleteTarget) return;
    const id = deleteTarget.id;
    setDeleteTarget(null);
    try {
      await api.delete(`/leads/${id}`);
      loadLeads();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.deleteError"));
    }
  };

  const closeConvert = () => {
    setConvertTarget(null);
    setConvertForm({ title: "", amount: "" });
    setConvertCompanyId(null);
    setConvertContactId(null);
    setConvertSelectorError("");
  };

  const performConvert = async (e: FormEvent) => {
    e.preventDefault();
    if (!convertTarget) return;
    setConvertSelectorError("");
    if (convertContactId === null) {
      setConvertSelectorError(t("companyContactSelector.contactRequired"));
      return;
    }
    try {
      await api.post(`/leads/${convertTarget.id}/convert`, {
        company_id: convertCompanyId,
        contact_id: convertContactId,
        title: convertForm.title,
        amount: convertForm.amount ? Number(convertForm.amount) : null,
      });
      closeConvert();
      loadLeads();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.operationError"));
    }
  };

  const rankBadge = (rank: string | null) => {
    if (!rank) return "-";
    const p = getStatusPresentation("prospectRank", rank);
    return <span className={`badge badge-${p.badgeVariant}`}>{rank}</span>;
  };

  return (
    <PageLayout
      navKey="nav.leadsSection"
      subtitleKey="leads.subtitle"
      headerLeft={leadsQ.isFetching && !leadsQ.isPending ? <Spinner size="sm" /> : undefined}
    >
      <ContentToolbar
        left={
          <Select
            className="field-h-md field-w-sm"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            placeholder={t("leads.allStatuses")}
            options={LEAD_STATUSES.map((s) => ({
              value: s,
              label: translateLeadStatus(s),
            }))}
          />
        }
        right={hasPermission("leads.create") ? (
          <Button variant="primary" size="sm" layoutClassName="field-h-md" onClick={() => setShowCreate(true)}>{t("leads.newLead")}</Button>
        ) : undefined}
      />

      {shownError && <div className="error-message">{shownError}</div>}

      <LeadCreateModal open={showCreate} onClose={() => setShowCreate(false)} />

      <Modal
        open={!!convertTarget}
        onClose={closeConvert}
        title={t("leads.convertLead")}
        size="md"
      >
        <p>{t("leads.title")} <strong>{convertTarget?.customer_name}</strong> {t("leads.convertConfirm")}</p>
        <form onSubmit={performConvert}>
          <CompanyContactSelector
            value={{ companyId: convertCompanyId, contactId: convertContactId }}
            onChange={({ companyId, contactId }) => {
              setConvertCompanyId(companyId);
              setConvertContactId(contactId);
            }}
            required
            error={convertSelectorError}
          />
          <div className="form-group"><label>{t("leads.dealTitle")} *</label>
            <TextFieldControl required value={convertForm.title} onChange={(e) => setConvertForm({ ...convertForm, title: e.target.value })} />
          </div>
          <div className="form-group"><label>{t("leads.dealAmount")}</label>
            <TextFieldControl type="number" min="0" step="1" value={convertForm.amount} onChange={(e) => setConvertForm({ ...convertForm, amount: e.target.value })} />
          </div>
          <div className="form-actions">
            <Button type="button" variant="secondary" size="md" onClick={closeConvert}>{t("common.cancel")}</Button>
            <Button type="submit" variant="primary" size="md">{t("leads.convert")}</Button>
          </div>
        </form>
      </Modal>

      {leadsQ.isPending ? (
        <LoadingBlock />
      ) : (() => {
        const baseColumns: DataTableColumn<Lead>[] = [
          { key: "customer_name", header: t("leads.customerName") },
          { key: "company_name", header: t("leads.companyName"), renderCell: (l) => l.company_name || "-" },
          { key: "status", header: t("leads.status"), renderCell: (l) => <span className={`badge badge-${getStatusPresentation("lead", l.status).badgeVariant}`}>{translateLeadStatus(l.status)}</span> },
          { key: "temperature", header: t("leads.temperature"), renderCell: (l) => (l.temperature ? t(`leads.temperature_${l.temperature.toLowerCase()}`, { defaultValue: l.temperature }) : "-") },
          { key: "prospect_rank", header: t("leads.prospectRank"), renderCell: (l) => rankBadge(l.prospect_rank) },
        ];
        const priorityCol: DataTableColumn<Lead> = {
          key: "priority_score", header: t("priority.sectionTitle"), renderCell: (l) => <PriorityScoreBadge score={l.priority_score} />,
        };
        const trailingColumns: DataTableColumn<Lead>[] = [
          { key: "discord", header: "Discord", renderCell: (l) => (
            l.discord_user_id ? (
              <span className={`badge badge-sm discord-sync-${l.discord_role_sync_status ?? "not_linked"}`}
                    title={t(`discordConfig.syncStatus.${l.discord_role_sync_status ?? "not_linked"}`)}>
                D
              </span>
            ) : null
          )},
          { key: "actions", header: t("leads.actions"), renderCell: (l) => (
            <span className="actions" onClick={(e) => e.stopPropagation()}>
              {hasPermission("leads.convert") && l.status === "lead" && (
                <Button variant="primary" size="sm" onClick={(e) => { e.stopPropagation(); setConvertTarget(l); }}>{t("leads.convert")}</Button>
              )}
              {hasPermission("leads.delete") && l.status === "lead" && (
                <Button variant="secondary" size="sm" onClick={(e) => { e.stopPropagation(); setMergeSource(l); }}>{t("leads.merge")}</Button>
              )}
              {hasPermission("leads.delete") && <Button variant="danger" size="sm" onClick={(e) => { e.stopPropagation(); setDeleteTarget(l); }}>{t("common.delete")}</Button>}
            </span>
          )},
        ];
        const columns = [
          ...baseColumns,
          ...(hasPermission("analytics.customer_priority.view") ? [priorityCol] : []),
          ...trailingColumns,
        ];
        return (
          <DataTable<Lead>
            columns={columns}
            data={leads}
            rowKey={(l) => String(l.id)}
            emptyState={t("leads.noLeads")}
            onRowClick={hasPermission("leads.update") ? handleRowClick : undefined}
          />
        );
      })()}

      {/* 編集 Drawer（行クリックで開く・useRecordDrawer フック） */}
      <Drawer
        open={drawerOpen}
        onClose={closeDrawer}
        title={t("leads.editLead")}
        onOpenFullPage={editId ? () => { closeDrawer(); navigate(`/crm/leads/${editId}/edit`); } : undefined}
      >
        {editForm && (
          <form onSubmit={handleEditSubmit}>
          <LeadFormFields
            form={editForm}
            onChange={(field, value) => setEditForm({ ...editForm, [field]: value })}
            closeReasonOptions={closeReasonOptions}
          />
            <div className="form-actions">
              <Button type="button" variant="secondary" size="md" onClick={closeDrawer}>{t("common.cancel")}</Button>
              <Button type="submit" variant="primary" size="md">{t("common.update")}</Button>
            </div>
          </form>
        )}
      </Drawer>

      <MergeLeadModal
        open={!!mergeSource}
        source={mergeSource ?? { id: 0, lead_code: null, customer_name: "" }}
        onMerged={() => {
          setMergeSource(null);
          loadLeads();
        }}
        onCancel={() => setMergeSource(null)}
      />

      <ConfirmModal
        open={!!deleteTarget}
        title={t("leads.deleteLead")}
        message={<><strong>{deleteTarget?.customer_name}</strong> {t("leads.deleteConfirm")}<br />{t("common.irreversible")}</>}
        confirmLabel={t("common.delete")}
        danger
        onConfirm={performDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </PageLayout>
  );
}
