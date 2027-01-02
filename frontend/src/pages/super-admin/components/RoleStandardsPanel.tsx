/**
 * RoleStandardsPanel — 全社共通のロールの標準の権限を運営が直す画面（ADR-1104）。
 *
 * 並べ方はロール画面と同じ部品・同じ class（roles-layout ほか）を使う。
 * 保存の前に、効く会社の数と増減する権限の数を確かめる。
 */
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "../../../components/Badge";
import { Button } from "../../../components/Button";
import { Callout } from "../../../components/Callout";
import ConfirmModal from "../../../components/ConfirmModal";
import { EmptyState } from "../../../components/EmptyState";
import { LoadingBlock } from "../../../components/loading";
import { RolePermissionTable, type RolePermission } from "../../../components/RolePermissionTable";
import { SubMenu } from "../../../components/SubMenu";
import { STATUS_ICONS } from "../../../constants/icons";
import { ICON } from "../../../constants/iconSizes";
import { api } from "../../../lib/api";
import { useApiQuery, useInvalidateApi } from "../../../lib/query/apiQuery";
import { useSeededForm } from "../../../lib/query/useSeededForm";
import "../../roles/RolesPage.css";

interface RoleStandard {
  id: number;
  name: string;
  color: string | null;
  priority: number;
  description: string | null;
  system_key: string | null;
  permission_ids: number[];
  effective_tenant_count: number;
  customized_tenant_count: number;
}

const STANDARDS_PATH = "/super-admin/role-standards";
const NO_ROLES: RoleStandard[] = [];
const NO_PERMISSIONS: RolePermission[] = [];
const EMPTY_IDS: Set<number> = new Set();
const toIds = (role: RoleStandard): Set<number> => new Set(role.permission_ids);

export function RoleStandardsPanel() {
  const { t } = useTranslation();
  const rolesQ = useApiQuery<RoleStandard[]>(STANDARDS_PATH);
  const permsQ = useApiQuery<RolePermission[]>("/permissions");
  const roles = rolesQ.data ?? NO_ROLES;
  const permissions = permsQ.data ?? NO_PERMISSIONS;
  const invalidate = useInvalidateApi();

  const [pickedRoleId, setPickedRoleId] = useState<number | null>(null);
  const selectedRole = roles.find((r) => r.id === pickedRoleId) ?? roles[0] ?? null;

  // 保存した後は、読み直した値からフォームを作り直す
  const [savedCount, setSavedCount] = useState(0);
  const { form: editedIds, setForm: setEditedIds, ready } = useSeededForm(
    `super-admin/role-standards/${selectedRole?.id ?? "none"}/${savedCount}`,
    selectedRole ?? undefined,
    toIds,
    EMPTY_IDS,
  );
  const originalIds = useMemo(() => (selectedRole ? toIds(selectedRole) : EMPTY_IDS), [selectedRole]);

  const addedCount = useMemo(() => [...editedIds].filter((id) => !originalIds.has(id)).length, [editedIds, originalIds]);
  const removedCount = useMemo(() => [...originalIds].filter((id) => !editedIds.has(id)).length, [editedIds, originalIds]);
  const dirty = ready && (addedCount > 0 || removedCount > 0);

  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [saving, setSaving] = useState(false);

  const readError = rolesQ.error ?? permsQ.error;
  const shownError = error || (readError ? (readError instanceof Error ? readError.message : t("common.fetchError")) : "");

  const selectRole = (id: number) => {
    if (dirty && !window.confirm(t("roles.unsavedChanges") + t("roles.discardAndSwitch"))) return;
    setPickedRoleId(id);
  };

  const save = async () => {
    if (!selectedRole) return;
    setSaving(true);
    setError("");
    try {
      await api.put(`/super-admin/role-standards/${selectedRole.id}/permissions`, {
        permission_ids: Array.from(editedIds),
      });
      await invalidate(["super-admin", "role-standards"]);
      setSavedCount((n) => n + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.saveError"));
    } finally {
      setSaving(false);
      setConfirming(false);
    }
  };

  if (rolesQ.isPending || permsQ.isPending) return <LoadingBlock />;

  const effect = selectedRole
    ? t("roleStandards.effect", {
        count: selectedRole.effective_tenant_count,
        customized: selectedRole.customized_tenant_count,
      })
    : "";

  return (
    <div className="roles-page">
      {shownError && <div className="error-message">{shownError}</div>}

      {!selectedRole ? (
        !readError && <EmptyState title={t("roleStandards.noData")} />
      ) : (
        <div className="roles-layout">
          <aside className="roles-sidebar">
            <div className="roles-sidebar-header">
              <h3>{t("roleStandards.listTitle")}</h3>
            </div>
            <SubMenu
              variant="flat"
              className="roles-list"
              groups={[{
                items: roles.map((r) => ({
                  key: String(r.id),
                  label: r.name,
                  icon: (
                    <span
                      className="role-color-dot"
                      style={{ background: r.color || "var(--border)" }}
                      aria-hidden="true"
                    />
                  ),
                })),
              }]}
              activeKey={String(selectedRole.id)}
              onChange={(key) => selectRole(Number(key))}
            />
          </aside>

          <section className="roles-main">
            <div className="roles-main-header">
              <div>
                <Badge variant="neutral">{selectedRole.name}</Badge>
                {selectedRole.description && <p className="role-description">{selectedRole.description}</p>}
              </div>
            </div>

            <Callout variant="info" title={t("roleStandards.effectTitle")}>{effect}</Callout>

            <RolePermissionTable
              permissions={permissions}
              selectedIds={editedIds}
              onChange={setEditedIds}
              editable={ready && !saving}
            />

            <div className="role-perm-footer">
              {dirty && (
                <div className="unsaved-banner">
                  <STATUS_ICONS.warning size={ICON.sm} aria-hidden="true" />
                  {" "}{t("roles.unsavedChanges")}{t("roles.unsavedClickHint", { btn: t("roles.saveChanges") })}
                </div>
              )}
              <div className="role-perm-footer-actions">
                <Button variant="secondary" size="md" disabled={!dirty || saving} onClick={() => setEditedIds(new Set(originalIds))}>
                  {t("roles.cancelChanges")}
                </Button>
                <Button variant="primary" size="md" loading={saving} disabled={!dirty || saving} onClick={() => setConfirming(true)}>
                  {t("roles.saveChanges")}
                </Button>
              </div>
            </div>
          </section>
        </div>
      )}

      <ConfirmModal
        open={confirming}
        title={t("roleStandards.confirmTitle")}
        message={
          <>
            <p>{effect}</p>
            <p>{t("roleStandards.confirmAdded", { count: addedCount })}</p>
            <p>{t("roleStandards.confirmRemoved", { count: removedCount })}</p>
          </>
        }
        confirmLabel={t("roles.saveChanges")}
        confirmLoading={saving}
        onConfirm={save}
        onCancel={() => setConfirming(false)}
      />
    </div>
  );
}
