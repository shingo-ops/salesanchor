/** 「報酬設定」のタブ。6つの役の固定金額・対象・％、還付、仕入先の印、変更の履歴 */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "../../components/Button";
import ConfirmModal from "../../components/ConfirmModal";
import { DataTable } from "../../components/DataTable";
import { LoadingBlock } from "../../components/loading";
import { SectionCard } from "../../components/SectionCard";
import { SelectControl } from "../../components/Select";
import { Stack } from "../../components/Stack";
import { TextFieldControl } from "../../components/TextField";
import { Toggle } from "../../components/Toggle";
import { api } from "../../lib/api";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { useSeededForm } from "../../lib/query/useSeededForm";
import {
  ROLES, fixedError, formatDateTime, formatYen, percentError, percentToRate, rateToPercent,
  type Basis, type Role, type SettingsResponse, type SettingsVersion, type Supplier,
} from "./types";

interface RuleForm {
  fixed: string;
  basis: Basis;
  percent: string;
}

interface SettingsForm {
  rules: Record<Role, RuleForm>;
  includeTaxRefund: boolean;
}

const EMPTY_RULE: RuleForm = { fixed: "0", basis: "gross", percent: "0" };

const EMPTY_FORM: SettingsForm = {
  rules: Object.fromEntries(ROLES.map((role) => [role, EMPTY_RULE])) as Record<Role, RuleForm>,
  includeTaxRefund: true,
};

const toForm = (data: SettingsResponse): SettingsForm => ({
  rules: Object.fromEntries(
    ROLES.map((role) => {
      const rule = data.rates[role];
      return [role, rule ? { fixed: String(rule.fixed), basis: rule.basis, percent: rateToPercent(rule.rate) } : EMPTY_RULE];
    }),
  ) as Record<Role, RuleForm>,
  includeTaxRefund: data.include_tax_refund,
});

type SupplierFlags = Pick<Supplier, "price_excludes_tax" | "partial_refund">;

export function SettingsTab() {
  const { t } = useTranslation();
  const invalidate = useInvalidateApi();
  const settingsQ = useApiQuery<SettingsResponse>("/compensation/settings");
  const data = settingsQ.data;
  const [savedCount, setSavedCount] = useState(0);
  const { form, setForm, ready } = useSeededForm(`compensation-settings/${savedCount}`, data, toForm, EMPTY_FORM);
  const [confirming, setConfirming] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [refundBusy, setRefundBusy] = useState(false);
  // 押した直後の見た目。失敗したら消して、サーバーの値へ戻す
  const [supplierDraft, setSupplierDraft] = useState<Record<number, SupplierFlags>>({});

  if (settingsQ.isPending) return <LoadingBlock />;
  if (!data || !ready) {
    return <div className="error-message">{settingsQ.error?.message ?? t("common.fetchError")}</div>;
  }

  const valid = ROLES.every(
    (role) => fixedError(form.rules[role].fixed) === null && percentError(form.rules[role].percent) === null,
  );

  const updateRule = (role: Role, patch: Partial<RuleForm>) =>
    setForm((prev) => ({ ...prev, rules: { ...prev.rules, [role]: { ...prev.rules[role], ...patch } } }));

  const fail = (err: unknown) => setSaveError(err instanceof Error ? err.message : t("common.saveError"));

  const save = async () => {
    setSaving(true);
    setSaveError("");
    try {
      const rates = Object.fromEntries(
        ROLES.map((role) => {
          const rule = form.rules[role];
          return [role, { fixed: Number(rule.fixed), basis: rule.basis, rate: percentToRate(rule.percent) }];
        }),
      );
      await api.post("/compensation/settings", { rates, include_tax_refund: form.includeTaxRefund });
      await invalidate(["compensation"]);
      // 読み直せた時だけ、保存した後の値でフォームを作り直す（ほかの人の後の変更を古い値で上書きしない）
      const fresh = await settingsQ.refetch();
      if (!fresh.error) setSavedCount((n) => n + 1);
    } catch (err) {
      fail(err);
    } finally {
      setSaving(false);
      setConfirming(false);
    }
  };

  const saveTaxRefund = async (next: boolean) => {
    setRefundBusy(true);
    setSaveError("");
    try {
      await api.put("/compensation/tax-refund", { receives_tax_refund: next });
      await invalidate(["compensation"]);
    } catch (err) {
      fail(err);
    } finally {
      setRefundBusy(false);
    }
  };

  const clearDraft = (supplierId: number) =>
    setSupplierDraft((prev) => {
      const next = { ...prev };
      delete next[supplierId];
      return next;
    });

  const flagsOf = (s: Supplier): SupplierFlags => supplierDraft[s.supplier_id] ?? s;

  const saveSupplier = async (supplier: Supplier, patch: Partial<SupplierFlags>) => {
    const current = flagsOf(supplier);
    const body: SupplierFlags = {
      price_excludes_tax: current.price_excludes_tax,
      partial_refund: current.partial_refund,
      ...patch,
    };
    setSupplierDraft((prev) => ({ ...prev, [supplier.supplier_id]: body }));
    setSaveError("");
    try {
      await api.put(`/compensation/suppliers/${supplier.supplier_id}`, body);
      await invalidate(["compensation"]);
    } catch (err) {
      fail(err);
    } finally {
      clearDraft(supplier.supplier_id);
    }
  };

  const ruleText = (version: SettingsVersion, role: Role) => {
    const rule = version.rates[role];
    if (!rule) return "—";
    return t("compensation.settings.ruleSummary", {
      role: t(`compensation.role.${role}`),
      fixed: formatYen(rule.fixed),
      basis: t(`compensation.basis.${rule.basis}`),
      percent: rateToPercent(rule.rate),
    });
  };

  return (
    <>
      <Stack gap="4">
        {saveError && <div className="error-message">{saveError}</div>}
        {settingsQ.error && <div className="error-message">{settingsQ.error.message}</div>}
        {!data.saved && <p className="text-muted">{t("compensation.settings.firstSave")}</p>}

        <DataTable<{ role: Role }>
          mobileCards
          data={ROLES.map((role) => ({ role }))}
          rowKey={(r) => r.role}
          rowTestId={(r) => `compensation-rule-${r.role}`}
          columns={[
            { key: "role", header: t("compensation.roleName"), renderCell: (r) => t(`compensation.role.${r.role}`) },
            {
              key: "fixed",
              header: t("compensation.fixed"),
              renderCell: ({ role }) => {
                const error = fixedError(form.rules[role].fixed);
                return (
                  <>
                    <TextFieldControl
                      aria-label={`${t(`compensation.role.${role}`)} ${t("compensation.fixed")}`}
                      inputMode="numeric"
                      value={form.rules[role].fixed}
                      invalid={error !== null}
                      aria-invalid={error !== null}
                      onChange={(e) => updateRule(role, { fixed: e.target.value })}
                    />
                    {error && <div className="error-message">{t(error)}</div>}
                  </>
                );
              },
            },
            {
              key: "basis",
              header: t("compensation.settings.basis"),
              renderCell: ({ role }) => (
                <SelectControl
                  aria-label={`${t(`compensation.role.${role}`)} ${t("compensation.settings.basis")}`}
                  value={form.rules[role].basis}
                  options={[
                    { value: "sales", label: t("compensation.basis.sales") },
                    { value: "gross", label: t("compensation.basis.gross") },
                  ]}
                  onChange={(e) => updateRule(role, { basis: e.target.value as Basis })}
                />
              ),
            },
            {
              key: "percent",
              header: t("compensation.settings.percent"),
              renderCell: ({ role }) => {
                const error = percentError(form.rules[role].percent);
                return (
                  <>
                    <TextFieldControl
                      aria-label={`${t(`compensation.role.${role}`)} ${t("compensation.settings.percent")}`}
                      inputMode="decimal"
                      value={form.rules[role].percent}
                      invalid={error !== null}
                      aria-invalid={error !== null}
                      onChange={(e) => updateRule(role, { percent: e.target.value })}
                    />
                    {error && <div className="error-message">{t(error)}</div>}
                  </>
                );
              },
            },
          ]}
        />

        <SectionCard title={t("compensation.settings.refundTitle")}>
          <Stack gap="3">
            <p className="text-muted">{t("compensation.settings.refundEstimate")}</p>
            <div style={{ display: "flex", alignItems: "center", gap: "var(--space-3)" }}>
              <Toggle
                id="compensation-receives-refund"
                checked={data.receives_tax_refund}
                disabled={!data.is_owner || refundBusy}
                onCheckedChange={(next) => void saveTaxRefund(next)}
              />
              <label htmlFor="compensation-receives-refund">{t("compensation.settings.receivesRefund")}</label>
            </div>
            {!data.is_owner && <p className="text-muted">{t("compensation.settings.ownerOnly")}</p>}
            <div style={{ display: "flex", alignItems: "center", gap: "var(--space-3)" }}>
              <Toggle
                id="compensation-include-refund"
                checked={form.includeTaxRefund}
                onCheckedChange={(next) => setForm((prev) => ({ ...prev, includeTaxRefund: next }))}
              />
              <label htmlFor="compensation-include-refund">{t("compensation.settings.includeRefund")}</label>
            </div>
          </Stack>
        </SectionCard>

        <div>
          <Button type="button" loading={saving} disabled={!valid} onClick={() => setConfirming(true)}>
            {t("common.save")}
          </Button>
        </div>

        <SectionCard title={t("compensation.settings.suppliersTitle")}>
          <DataTable<Supplier>
            mobileCards
            data={data.suppliers}
            rowKey={(s) => String(s.supplier_id)}
            emptyState={<span>{t("compensation.settings.noSuppliers")}</span>}
            columns={[
              { key: "name", header: t("compensation.settings.supplier") },
              {
                key: "price_excludes_tax",
                header: t("compensation.settings.excludesTax"),
                renderCell: (s) => (
                  <Toggle
                    aria-label={`${s.name} ${t("compensation.settings.excludesTax")}`}
                    checked={flagsOf(s).price_excludes_tax}
                    disabled={s.supplier_id in supplierDraft}
                    onCheckedChange={(next) => void saveSupplier(s, { price_excludes_tax: next })}
                  />
                ),
              },
              {
                key: "partial_refund",
                header: t("compensation.settings.partialRefund"),
                renderCell: (s) => (
                  <Toggle
                    aria-label={`${s.name} ${t("compensation.settings.partialRefund")}`}
                    checked={flagsOf(s).partial_refund}
                    disabled={s.supplier_id in supplierDraft}
                    onCheckedChange={(next) => void saveSupplier(s, { partial_refund: next })}
                  />
                ),
              },
            ]}
          />
        </SectionCard>

        <SectionCard title={t("compensation.settings.historyTitle")}>
          <DataTable<SettingsVersion>
            mobileCards
            data={data.history}
            rowKey={(v) => String(v.id)}
            emptyState={<span>{t("compensation.settings.noHistory")}</span>}
            columns={[
              {
                key: "effective_from",
                header: t("compensation.settings.effectiveFrom"),
                renderCell: (v) => formatDateTime(v.effective_from),
              },
              {
                key: "created_by_name",
                header: t("compensation.settings.savedBy"),
                renderCell: (v) => v.created_by_name || "—",
              },
              {
                key: "rates",
                header: t("compensation.settings.contents"),
                renderCell: (v) => (
                  <>
                    {ROLES.map((role) => (
                      <div key={role}>{ruleText(v, role)}</div>
                    ))}
                  </>
                ),
              },
            ]}
          />
        </SectionCard>
      </Stack>

      <ConfirmModal
        open={confirming}
        title={t("compensation.settings.confirmTitle")}
        message={t("compensation.settings.confirmMessage")}
        confirmLoading={saving}
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          if (!saving) void save();
        }}
      />
    </>
  );
}
