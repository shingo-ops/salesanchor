/**
 * ADR-1058 段2: 解析ダッシュボードの「AI の担当」タブ（design.md §6）。
 * 仕事の一覧は持たない（GET の行をそのまま出す）。切り替えは switchable の行だけ。
 * Modal は1つだけ開き、中を「選ぶ」→「確かめる」の2段で替える（ConfirmModal は使わない）。
 */
import { useCallback, useEffect, useState } from "react";
import i18n from "../../../i18n";
import { api, ApiError } from "../../../lib/api";
import { Badge } from "../../../components/Badge";
import { Button } from "../../../components/Button";
import { Card } from "../../../components/Card";
import { DataTable } from "../../../components/DataTable";
import type { DataTableColumn } from "../../../components/DataTable";
import { Modal } from "../../../components/Modal";
import { Select } from "../../../components/Select";
import { LoadingBlock } from "../../../components/loading";
import { formatFetchedAtJst } from "./LlmUsageSection";

interface AiChoice {
  choice_id: number;
  provider: string;
  model: string;
}

interface AiJob {
  job_key: string;
  provider: string;
  model: string;
  choice_id: number;
  /** 古い backend の答えには無いことがある */
  choices?: AiChoice[];
  login_ok: boolean;
  login_reason: string | null;
  last_ok_at: string | null;
  count_24h: number;
  failed_24h: number;
  last_error_code: string | null;
  last_error_at: string | null;
  login_refreshed_at: string | null;
  switchable: boolean;
}

interface AiTenantChoice {
  provider: string;
  reason: string | null;
}

interface AiTenantTranslation {
  tenant_id: number;
  tenant_name: string;
  provider: string;
  uses_global: boolean;
  /** account・account_duplicated・choices は古い backend の答えには無いことがある */
  account?: string;
  account_duplicated?: boolean;
  choices?: AiTenantChoice[];
  models: AiProviderModel[];
  login_ok: boolean | null;
  login_reason: string | null;
  login_refreshed_at: string | null;
  last_ok_at: string | null;
  last_error_code: string | null;
  last_error_at: string | null;
  /** 秘書の入口が無い会社は null。古い backend の答えには無い */
  secretary?: (AiProviderModel & { uses_global: boolean }) | null;
}

interface AiJobsResponse {
  jobs: AiJob[];
  tenants: AiTenantTranslation[];
}

interface AiProviderModel {
  provider: string;
  model: string;
}

interface AiJobHistoryItem {
  job_key: string;
  tenant_id: number | null;
  tenant_name: string | null;
  old: AiProviderModel | null;
  new: AiProviderModel;
  changed_by_name: string | null;
  changed_by_id: number | null;
  changed_at: string;
}

interface AiJobHistoryResponse {
  items: AiJobHistoryItem[];
}

type TFn = (key: string, options?: Record<string, unknown>) => string;

// サーバーは切り替える前に AI を試すので、会社ごとの切り替えは長く待つ
const SWITCH_TIMEOUT_MS = 100_000;

/** 試しで断られた時の合図 → 文言キー */
const SWITCH_TEST_ERROR_KEYS: Record<string, string> = {
  busy: "aiAccounts.useErrorBusy",
  model_test_failed: "analysisRules.dashboard.aiJobs.switchTestFailed",
};

export interface AiJobsSectionProps {
  t: TFn;
}

// 値ごとの言葉（キーの有無は AiJobsSection.test.tsx で ja・en とも確かめる）
export function jobLabel(jobKey: string, t: TFn): string {
  return t(`analysisRules.dashboard.aiJobs.job.${jobKey}`, { defaultValue: jobKey });
}

export function providerLabel(provider: string, t: TFn): string {
  return t(`analysisRules.dashboard.aiJobs.provider.${provider}`, { defaultValue: provider });
}

export function errorCodeLabel(code: string, t: TFn): string {
  return t(`analysisRules.dashboard.aiJobs.errorCode.${code}`, { defaultValue: code });
}

export function loginReasonLabel(reason: string, t: TFn): string {
  return t(`analysisRules.dashboard.aiJobs.loginReason.${reason}`, { defaultValue: reason });
}

function choiceLabel(c: AiProviderModel, t: TFn): string {
  return t("analysisRules.dashboard.aiJobs.choiceLabel", { provider: providerLabel(c.provider, t), model: c.model });
}

function formatAt(iso: string | null, t: TFn): string {
  return iso ? formatFetchedAtJst(iso, i18n.language) : t("analysisRules.dashboard.aiJobs.none");
}

function companyLabel(item: AiJobHistoryItem, t: TFn): string {
  if (item.tenant_id == null) return t("analysisRules.dashboard.aiJobs.allCompanies");
  return item.tenant_name ?? t("analysisRules.dashboard.aiJobs.companyId", { id: item.tenant_id });
}

/** 選べない AI は理由つきで選べなくする */
function tenantChoiceOption(c: AiTenantChoice, t: TFn) {
  return {
    value: c.provider,
    label: c.reason
      ? t("analysisRules.dashboard.aiJobs.choiceDisabled", {
          provider: providerLabel(c.provider, t),
          reason: disabledReasonLabel(c.reason, t),
        })
      : providerLabel(c.provider, t),
    disabled: c.reason !== null,
  };
}

export function disabledReasonLabel(reason: string, t: TFn): string {
  return t(`analysisRules.dashboard.aiJobs.disabledReason.${reason}`, { defaultValue: reason });
}

export function accountLabel(account: string, t: TFn): string {
  return t(`analysisRules.dashboard.aiJobs.account.${account}`, { defaultValue: account });
}

/** 切り替えの失敗の文。条件の合図は理由を出し、ほかは決まった文 */
function switchErrorText(err: unknown, t: TFn): string {
  const code = err instanceof ApiError ? (err.responseDetail as { code?: unknown } | null | undefined)?.code : null;
  if (code === "key_missing" || code === "codex_not_allowed") {
    return t("analysisRules.dashboard.aiJobs.switchRefused", { reason: disabledReasonLabel(code, t) });
  }
  if (typeof code === "string" && code in SWITCH_TEST_ERROR_KEYS) return t(SWITCH_TEST_ERROR_KEYS[code]);
  return t("analysisRules.dashboard.aiJobs.saveError");
}

function changedByLabel(item: AiJobHistoryItem, t: TFn): string {
  if (item.changed_by_name) return item.changed_by_name;
  if (item.changed_by_id != null) return t("analysisRules.dashboard.aiJobs.userId", { id: item.changed_by_id });
  return t("analysisRules.dashboard.aiJobs.unknownUser");
}

export function AiJobsSection({ t }: AiJobsSectionProps) {
  const [jobs, setJobs] = useState<AiJob[]>([]);
  const [history, setHistory] = useState<AiJobHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<AiJob | null>(null);
  const [step, setStep] = useState<"select" | "confirm">("select");
  const [selected, setSelected] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [tenants, setTenants] = useState<AiTenantTranslation[]>([]);
  const [switching, setSwitching] = useState<AiTenantTranslation | null>(null);
  const [switchTo, setSwitchTo] = useState("");

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      api.get<AiJobsResponse>("/super-admin/ai-jobs"),
      api.get<AiJobHistoryResponse>("/super-admin/ai-jobs/history?limit=50"),
    ])
      .then(([jobsRes, historyRes]) => {
        setJobs(jobsRes.jobs);
        setTenants(jobsRes.tenants ?? []);
        setHistory(historyRes.items);
      })
      .catch(() => setError(t("analysisRules.dashboard.fetchError")))
      .finally(() => setLoading(false));
  }, [t]);

  useEffect(() => {
    load();
  }, [load]);

  const openChange = (job: AiJob) => {
    setEditing(job);
    setStep("select");
    setSelected(String(job.choice_id));
    setSaveError(null);
  };

  const close = () => {
    if (saving) return;
    setEditing(null);
  };

  const save = () => {
    if (!editing) return;
    setSaving(true);
    setSaveError(null);
    api
      .put<AiJob>(`/super-admin/ai-jobs/${editing.job_key}`, { choice_id: Number(selected) })
      .then(() => {
        setEditing(null);
        load();
      })
      .catch(() => setSaveError(t("analysisRules.dashboard.aiJobs.saveError")))
      .finally(() => setSaving(false));
  };

  const openSwitch = (tenant: AiTenantTranslation) => {
    setSwitching(tenant);
    setSwitchTo(tenant.provider);
    setSaveError(null);
  };

  const closeSwitch = () => {
    if (saving) return;
    setSwitching(null);
  };

  const saveSwitch = () => {
    if (!switching) return;
    setSaving(true);
    setSaveError(null);
    api
      .put<AiTenantTranslation>(
        `/super-admin/ai-jobs/tenants/${switching.tenant_id}`,
        { provider: switchTo },
        SWITCH_TIMEOUT_MS,
      )
      .then(() => {
        setSwitching(null);
        load();
      })
      .catch((err: unknown) => setSaveError(switchErrorText(err, t)))
      .finally(() => setSaving(false));
  };

  if (loading) return <LoadingBlock />;
  if (error) return <p className="analysis-dashboard-error">{error}</p>;

  const jobColumns: DataTableColumn<AiJob>[] = [
    { key: "job_key", header: t("analysisRules.dashboard.aiJobs.colJob"), ellipsis: true, renderCell: (row) => jobLabel(row.job_key, t) },
    {
      key: "model",
      header: t("analysisRules.dashboard.aiJobs.colAiModel"),
      ellipsis: true,
      renderCell: (row) => choiceLabel({ provider: row.provider, model: row.model }, t),
    },
    {
      key: "login_ok",
      header: t("analysisRules.dashboard.aiJobs.colLogin"),
      ellipsis: true,
      renderCell: (row) =>
        row.login_ok ? (
          <Badge variant="success" size="sm">{t("analysisRules.dashboard.aiJobs.loginOk")}</Badge>
        ) : (
          <Badge variant="danger" size="sm">
            {row.login_reason ? loginReasonLabel(row.login_reason, t) : t("analysisRules.dashboard.aiJobs.loginNg")}
          </Badge>
        ),
    },
    {
      key: "switchable",
      header: t("analysisRules.dashboard.aiJobs.colAction"),
      ellipsis: true,
      renderCell: (row) =>
        row.switchable ? (
          <Button variant="secondary" size="sm" onClick={() => openChange(row)}>
            {t("analysisRules.dashboard.aiJobs.change")}
          </Button>
        ) : (
          t("analysisRules.dashboard.aiJobs.notSwitchable")
        ),
    },
    { key: "last_ok_at", header: t("analysisRules.dashboard.aiJobs.colLastOk"), ellipsis: true, renderCell: (row) => formatAt(row.last_ok_at, t) },
    {
      key: "count_24h",
      header: t("analysisRules.dashboard.aiJobs.col24h"),
      align: "right",
      ellipsis: true,
      renderCell: (row) => t("analysisRules.dashboard.aiJobs.count24h", { count: row.count_24h, failed: row.failed_24h }),
    },
    {
      key: "last_error_code",
      header: t("analysisRules.dashboard.aiJobs.colLastError"),
      ellipsis: true,
      renderCell: (row) =>
        row.last_error_code
          ? t("analysisRules.dashboard.aiJobs.lastErrorWithAt", {
              reason: errorCodeLabel(row.last_error_code, t),
              at: formatAt(row.last_error_at, t),
            })
          : t("analysisRules.dashboard.aiJobs.none"),
    },
    {
      key: "login_refreshed_at",
      header: t("analysisRules.dashboard.aiJobs.colLoginRefreshed"),
      ellipsis: true,
      renderCell: (row) => formatAt(row.login_refreshed_at, t),
    },
  ];

  const tenantColumns: DataTableColumn<AiTenantTranslation>[] = [
    { key: "tenant_name", header: t("analysisRules.dashboard.aiJobs.colCompany"), ellipsis: true, renderCell: (row) => row.tenant_name },
    {
      key: "provider",
      header: t("analysisRules.dashboard.aiJobs.colTenantAi"),
      ellipsis: true,
      renderCell: (row) => {
        const models = row.models.map((m) => choiceLabel(m, t)).join(" / ");
        return row.uses_global ? t("analysisRules.dashboard.aiJobs.usesGlobal", { models }) : models;
      },
    },
    {
      key: "account",
      header: t("analysisRules.dashboard.aiJobs.colAccount"),
      ellipsis: true,
      renderCell: (row) => (
        <>
          {row.account ? accountLabel(row.account, t) : t("analysisRules.dashboard.aiJobs.none")}
          {row.account_duplicated && (
            <Badge variant="warning" size="sm">{t("analysisRules.dashboard.aiJobs.accountDuplicated")}</Badge>
          )}
        </>
      ),
    },
    {
      key: "secretary",
      header: t("analysisRules.dashboard.aiJobs.colSecretary"),
      ellipsis: true,
      renderCell: (row) => {
        if (!row.secretary) return t("analysisRules.dashboard.aiJobs.none");
        const models = choiceLabel(row.secretary, t);
        return row.secretary.uses_global ? t("analysisRules.dashboard.aiJobs.usesGlobal", { models }) : models;
      },
    },
    {
      key: "login_ok",
      header: t("analysisRules.dashboard.aiJobs.colLogin"),
      ellipsis: true,
      renderCell: (row) => {
        // 容器のログインは ChatGPT の会社だけに出す
        if (row.login_ok == null) return t("analysisRules.dashboard.aiJobs.none");
        return row.login_ok ? (
          <Badge variant="success" size="sm">{t("analysisRules.dashboard.aiJobs.loginOk")}</Badge>
        ) : (
          <Badge variant="danger" size="sm">
            {row.login_reason ? loginReasonLabel(row.login_reason, t) : t("analysisRules.dashboard.aiJobs.loginNg")}
          </Badge>
        );
      },
    },
    {
      key: "action",
      header: t("analysisRules.dashboard.aiJobs.colAction"),
      ellipsis: true,
      renderCell: (row) => (
        <Button variant="secondary" size="sm" onClick={() => openSwitch(row)}>
          {t("analysisRules.dashboard.aiJobs.changeTenantAi")}
        </Button>
      ),
    },
    { key: "last_ok_at", header: t("analysisRules.dashboard.aiJobs.colLastOk"), ellipsis: true, renderCell: (row) => formatAt(row.last_ok_at, t) },
    {
      key: "last_error_code",
      header: t("analysisRules.dashboard.aiJobs.colLastError"),
      ellipsis: true,
      renderCell: (row) =>
        row.last_error_code
          ? t("analysisRules.dashboard.aiJobs.lastErrorWithAt", {
              reason: errorCodeLabel(row.last_error_code, t),
              at: formatAt(row.last_error_at, t),
            })
          : t("analysisRules.dashboard.aiJobs.none"),
    },
    {
      key: "login_refreshed_at",
      header: t("analysisRules.dashboard.aiJobs.colLoginRefreshed"),
      ellipsis: true,
      renderCell: (row) => formatAt(row.login_refreshed_at, t),
    },
  ];

  const historyColumns: DataTableColumn<AiJobHistoryItem>[] = [
    { key: "changed_at", header: t("analysisRules.dashboard.aiJobs.colChangedAt"), renderCell: (row) => formatAt(row.changed_at, t) },
    { key: "tenant_id", header: t("analysisRules.dashboard.aiJobs.colCompany"), renderCell: (row) => companyLabel(row, t) },
    { key: "job_key", header: t("analysisRules.dashboard.aiJobs.colJob"), renderCell: (row) => jobLabel(row.job_key, t) },
    {
      key: "new",
      header: t("analysisRules.dashboard.aiJobs.colFromTo"),
      renderCell: (row) =>
        t("analysisRules.dashboard.aiJobs.fromTo", {
          from: row.old ? choiceLabel(row.old, t) : t("analysisRules.dashboard.aiJobs.none"),
          to: choiceLabel(row.new, t),
        }),
    },
    { key: "changed_by_name", header: t("analysisRules.dashboard.aiJobs.colChangedBy"), renderCell: (row) => changedByLabel(row, t) },
  ];

  const current = editing?.choices?.find((c) => c.choice_id === editing.choice_id) ?? null;
  const target = editing?.choices?.find((c) => String(c.choice_id) === selected) ?? null;

  return (
    <div className="analysis-dashboard-existing-section">
      <Card variant="container">
        <div className="analysis-dashboard-section-title">{t("analysisRules.dashboard.aiJobs.title")}</div>
        <DataTable columns={jobColumns} data={jobs} rowKey={(row) => row.job_key} emptyState={t("analysisRules.dashboard.aiJobs.none")} />
      </Card>
      <Card variant="container">
        <div className="analysis-dashboard-section-title">{t("analysisRules.dashboard.aiJobs.tenantTitle")}</div>
        <DataTable
          columns={tenantColumns}
          data={tenants}
          rowKey={(row) => String(row.tenant_id)}
          emptyState={t("analysisRules.dashboard.aiJobs.tenantNone")}
        />
      </Card>
      <Card variant="container">
        <div className="analysis-dashboard-section-title">{t("analysisRules.dashboard.aiJobs.historyTitle")}</div>
        <DataTable
          columns={historyColumns}
          data={history}
          rowKey={(row) => `${row.tenant_id ?? ""}:${row.job_key}:${row.changed_at}`}
          emptyState={t("analysisRules.dashboard.aiJobs.noHistory")}
        />
      </Card>
      <Modal
        open={editing !== null}
        onClose={close}
        title={editing ? t("analysisRules.dashboard.aiJobs.modalTitle", { job: jobLabel(editing.job_key, t) }) : ""}
        footer={
          step === "select" ? (
            <>
              <Button variant="secondary" onClick={close}>
                {t("analysisRules.dashboard.aiJobs.cancel")}
              </Button>
              <Button variant="primary" onClick={() => setStep("confirm")}>
                {t("analysisRules.dashboard.aiJobs.next")}
              </Button>
            </>
          ) : (
            <>
              <Button variant="secondary" onClick={() => setStep("select")} disabled={saving}>
                {t("analysisRules.dashboard.aiJobs.back")}
              </Button>
              <Button variant="primary" onClick={save} loading={saving}>
                {t("analysisRules.dashboard.aiJobs.change")}
              </Button>
            </>
          )
        }
      >
        {editing && step === "select" && (
          <Select
            label={t("analysisRules.dashboard.aiJobs.selectLabel")}
            options={(editing.choices ?? []).map((c) => ({ value: String(c.choice_id), label: choiceLabel(c, t) }))}
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
            fullWidth
          />
        )}
        {editing && step === "confirm" && current && target && (
          <p>
            {t("analysisRules.dashboard.aiJobs.confirmText", {
              job: jobLabel(editing.job_key, t),
              from: choiceLabel(current, t),
              to: choiceLabel(target, t),
            })}
          </p>
        )}
        {saveError && <p className="analysis-dashboard-error">{saveError}</p>}
      </Modal>
      <Modal
        open={switching !== null}
        onClose={closeSwitch}
        title={switching ? t("analysisRules.dashboard.aiJobs.tenantModalTitle", { company: switching.tenant_name }) : ""}
        footer={
          <>
            <Button variant="secondary" onClick={closeSwitch} disabled={saving}>
              {t("analysisRules.dashboard.aiJobs.cancel")}
            </Button>
            <Button
              variant="primary"
              onClick={saveSwitch}
              loading={saving}
              disabled={switching !== null && switchTo === switching.provider}
            >
              {t("analysisRules.dashboard.aiJobs.change")}
            </Button>
          </>
        }
      >
        {switching && (
          <Select
            label={t("analysisRules.dashboard.aiJobs.selectTenantAi")}
            options={(switching.choices ?? []).map((c) => tenantChoiceOption(c, t))}
            value={switchTo}
            onChange={(e) => setSwitchTo(e.target.value)}
            fullWidth
          />
        )}
        {switching && switchTo !== switching.provider && (
          <p>
            {t("analysisRules.dashboard.aiJobs.tenantConfirmText", {
              company: switching.tenant_name,
              from: providerLabel(switching.provider, t),
              to: providerLabel(switchTo, t),
            })}
          </p>
        )}
        {saveError && <p className="analysis-dashboard-error">{saveError}</p>}
      </Modal>
    </div>
  );
}
