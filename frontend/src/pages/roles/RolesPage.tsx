/**
 * ロール・権限管理ページ（Discord式カスタムロール / GAS UI互換 split-view版）。
 *
 * レイアウト:
 *   - 左サイドバー: 役割一覧（クリックで選択）+ 「新規ロール」ボタン
 *   - 右メインペイン: 選択中ロールの権限編集
 *     - カテゴリ単位でグループ化（アイコン + カテゴリ名 + メニュー表示トグル）
 *     - 各カテゴリ内に個別権限のチェックボックス
 *     - 未保存時は表の下の保存の段に警告バナー + キャンセル/保存ボタン有効化
 *
 * 変更履歴:
 *   2026-04-16: 初版（GAS UI互換に刷新、モーダル式→split-view式）
 */

import { LoadingBlock } from "../../components/loading";
import { useMemo, useState, FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { useApiCache, useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { useSeededForm } from "../../lib/query/useSeededForm";
import { Modal } from "../../components/Modal";
import ConfirmModal from "../../components/ConfirmModal";
import { Select } from "../../components/Select";
import { RadioControl } from "../../components/RadioControl";
import { Button } from "../../components/Button";
import { SubMenu } from "../../components/SubMenu";
import { usePermissions } from "../../hooks/usePermissions";
import { STATUS_ICONS } from "../../constants/icons";
import { ICON } from "../../constants/iconSizes";
import { TextareaControl } from "../../components/Textarea";
import { TextFieldControl } from "../../components/TextField";
import { Badge } from "../../components/Badge";
import { RolePermissionTable, type RolePermission as Permission } from "../../components/RolePermissionTable";
import "./RolesPage.css";

interface Role {
  id: number;
  name: string;
  color: string | null;
  priority: number;
  is_system: boolean;
  description: string | null;
  created_at: string;
  updated_at: string;
  /** 全社共通のロール（名前・色・順位は変えられない） */
  is_shared: boolean;
  /** この会社が権限を自社用に変えている */
  is_customized: boolean;
}

// ロール表示色の選択肢（12色、視覚的に明確に区別できるよう Tailwind 500系で統一）
// 正方形スウォッチで表示、ラジオボタン選択
const COLOR_PALETTE = [
  "#ef4444", // 赤
  "#f97316", // オレンジ
  "#eab308", // 黄
  "#84cc16", // ライム
  "#22c55e", // 緑
  "#14b8a6", // ティール
  "#06b6d4", // シアン
  "#3b82f6", // 青
  "#6366f1", // インディゴ
  "#a855f7", // 紫
  "#ec4899", // ピンク
  "#64748b", // スレート
];

// 優先順位は旧GAS版に合わせて第1-第4順位の4段階。priority数値とのマッピング。
const PRIORITY_VALUES = [1000, 900, 500, 300];

const emptyRoleForm = { name: "", color: COLOR_PALETTE[0], priority: 500, description: "" };

const NO_ROLES: Role[] = [];

/** ロール画面の一覧。画面に出さないロールを除く（scope=role_page） */
const ROLES_PATH = "/roles?scope=role_page";

const NO_PERMISSIONS: Permission[] = [];
const EMPTY_IDS: Set<number> = new Set();
const toIds = (perms: Permission[]): Set<number> => new Set(perms.map((p) => p.id));

export default function RolesPage() {
  const { t } = useTranslation();
  const { hasPermission } = usePermissions();

  // データ
  const rolesQ = useApiQuery<Role[]>(ROLES_PATH);
  const permsQ = useApiQuery<Permission[]>("/permissions");
  const roles = rolesQ.data ?? NO_ROLES;
  const permissions = permsQ.data ?? NO_PERMISSIONS;
  const [error, setError] = useState("");

  // 選択中ロール
  const [pickedRoleId, setPickedRoleId] = useState<number | null>(null);
  // 選んだロールが一覧に無い（まだ選んでいない・消した）時は先頭のロール
  const selectedRoleId = roles.some((r) => r.id === pickedRoleId) ? pickedRoleId : (roles[0]?.id ?? null);
  // そのロールの権限（元の状態は写し・編集中はフォーム。写しが無い間は全部外して押せない）
  const rolePermsQ = useApiQuery<Permission[]>(`/roles/${selectedRoleId}/permissions`, { enabled: selectedRoleId !== null });
  const originalPermIds = useMemo(() => (rolePermsQ.data ? toIds(rolePermsQ.data) : EMPTY_IDS), [rolePermsQ.data]);
  // 標準に戻した後は、直し済みのフォームを捨てて読み直した値から作り直す
  const [resetCount, setResetCount] = useState(0);
  const { form: editedPermIds, setForm: setEditedPermIds, ready: permsReady } = useSeededForm(
    `roles/${selectedRoleId}/permissions/${resetCount}`, rolePermsQ.data, toIds, EMPTY_IDS,
  );
  const readError = rolesQ.error ?? permsQ.error ?? rolePermsQ.error;
  const shownError = error || (readError ? (readError instanceof Error ? readError.message : t("common.fetchError")) : "");
  const invalidate = useInvalidateApi();
  const cache = useApiCache();
  const [savingPerms, setSavingPerms] = useState(false);

  // ロールCRUD用モーダル
  const [showRoleForm, setShowRoleForm] = useState(false);
  const [editingRoleId, setEditingRoleId] = useState<number | null>(null);
  const [roleForm, setRoleForm] = useState(emptyRoleForm);
  const [deleteTarget, setDeleteTarget] = useState<Role | null>(null);
  const [resetTarget, setResetTarget] = useState<Role | null>(null);
  const [resetting, setResetting] = useState(false);

  const selectedRole = roles.find((r) => r.id === selectedRoleId) ?? null;
  const isSystemRole = selectedRole?.is_system ?? false;
  const dirty = useMemo(() => {
    if (originalPermIds.size !== editedPermIds.size) return true;
    for (const id of editedPermIds) if (!originalPermIds.has(id)) return true;
    return false;
  }, [originalPermIds, editedPermIds]);

  const priorityOptions = PRIORITY_VALUES.map((v) => ({
    value: String(v),
    label: t(`roles.priority_${v}`),
  }));
  if (!PRIORITY_VALUES.includes(roleForm.priority)) {
    priorityOptions.push({
      value: String(roleForm.priority),
      label: t("roles.customPriority", { priority: roleForm.priority }),
    });
  }

  const canEditPerms = hasPermission("roles.update");
  const canTogglePerms = canEditPerms && permsReady;

  // 一覧の読み直し（札の表示が変わる）
  const reloadRoles = () => cache.fetch(ROLES_PATH, () => api.get<Role[]>(ROLES_PATH));

  // 保存
  const savePermissions = async () => {
    if (selectedRoleId == null) return;
    setSavingPerms(true);
    setError("");
    try {
      await api.put(`/roles/${selectedRoleId}/permissions`, {
        permission_ids: Array.from(editedPermIds),
      });
      await invalidate(["roles", String(selectedRoleId), "permissions"]);
      await reloadRoles();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.saveError"));
    } finally {
      setSavingPerms(false);
    }
  };

  // 標準に戻す
  const performReset = async () => {
    if (!resetTarget) return;
    const id = resetTarget.id;
    setResetting(true);
    setError("");
    try {
      await api.post(`/roles/${id}/permissions/reset`, {});
      await invalidate(["roles", String(id), "permissions"]);
      setResetCount((n) => n + 1);
      await reloadRoles();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.saveError"));
    } finally {
      setResetting(false);
      setResetTarget(null);
    }
  };

  // 編集キャンセル（元に戻す）
  const cancelEdits = () => setEditedPermIds(new Set(originalPermIds));

  // ロール選択切替（未保存なら確認）
  const selectRole = (id: number) => {
    if (dirty && !window.confirm(t("roles.unsavedChanges") + t("roles.discardAndSwitch"))) return;
    setPickedRoleId(id);
  };

  // ロール作成/編集
  const openCreateRole = () => {
    setEditingRoleId(null);
    setRoleForm(emptyRoleForm);
    setShowRoleForm(true);
  };
  const openEditRole = (r: Role) => {
    setEditingRoleId(r.id);
    setRoleForm({
      name: r.name,
      color: r.color || "#6c757d",
      priority: r.priority,
      description: r.description || "",
    });
    setShowRoleForm(true);
  };
  const submitRoleForm = async (e: FormEvent) => {
    e.preventDefault();
    const payload = {
      name: roleForm.name,
      color: roleForm.color,
      priority: Number(roleForm.priority),
      description: roleForm.description || null,
    };
    try {
      if (editingRoleId) {
        await api.patch(`/roles/${editingRoleId}`, payload);
      } else {
        await api.post("/roles", payload);
      }
      await cache.fetch(ROLES_PATH, () => api.get<Role[]>(ROLES_PATH));
      setShowRoleForm(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.saveError"));
    }
  };
  const performDelete = async () => {
    if (!deleteTarget) return;
    const id = deleteTarget.id;
    setDeleteTarget(null);
    try {
      await api.delete(`/roles/${id}`);
      await cache.fetch(ROLES_PATH, () => api.get<Role[]>(ROLES_PATH));
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.deleteError"));
    }
  };

  if (rolesQ.isPending || permsQ.isPending) return <div className="page"><LoadingBlock /></div>;

  return (
    <div className="page roles-page">
      {shownError && <div className="error-message">{shownError}</div>}

      <div className="roles-layout">
        {/* === 左サイドバー: 役割一覧 === */}
        <aside className="roles-sidebar">
          <div className="roles-sidebar-header">
            <h3>{t("roles.title")}</h3>
            {hasPermission("roles.create") && (
              <Button variant="primary" size="sm" onClick={openCreateRole}>+ {t("common.new")}</Button>
            )}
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
            activeKey={selectedRoleId == null ? "" : String(selectedRoleId)}
            onChange={(key) => selectRole(Number(key))}
          />
        </aside>

        {/* === 右メインペイン: 権限編集 === */}
        <main className="roles-main">
          {selectedRole ? (
            <>
              <div className="roles-main-header">
                <div>
                  {/* eslint-disable-next-line no-restricted-syntax */}
                  <h2>
                    <span
                      className="badge"
                      style={{ background: selectedRole.color || "var(--bg-hover)", color: "var(--on-accent)", marginRight: "var(--space-2)" }}
                    >
                      {selectedRole.name}
                    </span>
                    <span style={{ fontWeight: "var(--font-weight-normal)", color: "var(--text-secondary)" }}>{t("roles.permissionSuffix")}</span>
                  </h2>
                  {selectedRole.is_shared && (
                    <Badge variant={selectedRole.is_customized ? "warning" : "neutral"} size="sm">
                      {selectedRole.is_customized ? t("roles.badgeCustomized") : t("roles.badgeStandard")}
                    </Badge>
                  )}
                  {selectedRole.description && (
                    <p className="role-description">{selectedRole.description}</p>
                  )}
                  {isSystemRole ? (
                    <p className="role-note">※ {t("roles.systemRole")}{t("roles.systemRoleNote", { reason: hasPermission("roles.update") ? t("roles.cannotEdit") : t("roles.noPermission") })}</p>
                  ) : selectedRole.is_shared && (
                    <p className="role-note">※ {t("roles.sharedRoleNote")}</p>
                  )}
                </div>
                <div className="roles-main-actions">
                  {canEditPerms && selectedRole.is_shared && selectedRole.is_customized && (
                    <Button variant="secondary" size="sm" disabled={dirty || resetting} onClick={() => setResetTarget(selectedRole)}>
                      {t("roles.resetToStandard")}
                    </Button>
                  )}
                  {canEditPerms && !selectedRole.is_system && !selectedRole.is_shared && (
                    <>
                      <Button variant="secondary" size="sm" onClick={() => openEditRole(selectedRole)}>{t("common.edit")}</Button>
                      {hasPermission("roles.delete") && (
                        <Button variant="danger" size="sm" onClick={() => setDeleteTarget(selectedRole)}>{t("common.delete")}</Button>
                      )}
                    </>
                  )}
                </div>
              </div>

              <RolePermissionTable
                permissions={permissions}
                selectedIds={editedPermIds}
                onChange={setEditedPermIds}
                editable={canTogglePerms}
              />

              <div className="role-perm-footer">
                {dirty && (
                  <div className="unsaved-banner">
                    <STATUS_ICONS.warning size={ICON.sm} aria-hidden="true" />
                    {" "}{t("roles.unsavedChanges")}{t("roles.unsavedClickHint", { btn: t("roles.saveChanges") })}
                  </div>
                )}
                <div className="role-perm-footer-actions">
                  <Button variant="secondary" size="md" disabled={!dirty || savingPerms} onClick={cancelEdits}>
                    {t("roles.cancelChanges")}
                  </Button>
                  <Button loading={savingPerms} variant="primary" size="md" disabled={!dirty || savingPerms || !canEditPerms} onClick={savePermissions}>
                    {t("roles.saveChanges")}
                  </Button>
                </div>
              </div>
            </>
          ) : (
            <div className="empty">{t("roles.selectRoleHint")}</div>
          )}
        </main>
      </div>

      {/* === ロール作成/編集モーダル === */}
      <Modal
        open={showRoleForm}
        onClose={() => setShowRoleForm(false)}
        title={editingRoleId ? t("roles.editRole") : t("roles.newRole")}
        size="md"
      >
        <form onSubmit={submitRoleForm}>
              <div className="form-group"><label>{t("roles.roleName")} *</label>
                <TextFieldControl required value={roleForm.name} onChange={(e) => setRoleForm({ ...roleForm, name: e.target.value })} />
              </div>
              <div className="form-group"><label>{t("roles.color")}</label>
                <div className="color-picker" role="radiogroup" aria-label={t("roles.color")}>
                  {/* 既存ロールの色がパレットに無い場合は「現在の色」として表示 */}
                  {roleForm.color && !COLOR_PALETTE.includes(roleForm.color.toLowerCase()) && !COLOR_PALETTE.includes(roleForm.color) && (
                    <label
                      className="color-swatch selected color-swatch-legacy"
                      style={{ background: roleForm.color }}
                      title={t("roles.currentColorTitle", { color: roleForm.color })}
                      data-current-label={t("roles.currentColorBadge")}
                    >
                      <RadioControl
                        name="role-color"
                        value={roleForm.color}
                        checked
                        readOnly
                      />
                    </label>
                  )}
                  {COLOR_PALETTE.map((c) => (
                    <label
                      key={c}
                      className={`color-swatch ${roleForm.color === c ? "selected" : ""}`}
                      style={{ background: c }}
                      title={c}
                    >
                      <RadioControl
                        name="role-color"
                        value={c}
                        checked={roleForm.color === c}
                        onChange={(e) => setRoleForm({ ...roleForm, color: e.target.value })}
                      />
                    </label>
                  ))}
                </div>
              </div>
              <Select
                label={t("roles.priority")}
                value={roleForm.priority}
                onChange={(e) => setRoleForm({ ...roleForm, priority: Number(e.target.value) })}
                options={priorityOptions}
              />
              <div className="form-group"><label>{t("common.description")}</label>
                <TextareaControl value={roleForm.description} onChange={(e) => setRoleForm({ ...roleForm, description: e.target.value })} />
              </div>
              <div className="form-actions">
                <Button type="button" variant="secondary" size="md" onClick={() => setShowRoleForm(false)}>{t("common.cancel")}</Button>
                <Button type="submit" variant="primary" size="md">{editingRoleId ? t("common.update") : t("common.create")}</Button>
              </div>
        </form>
      </Modal>

      {/* === 削除確認 === */}
      <ConfirmModal
        open={!!deleteTarget}
        title={t("roles.deleteRole")}
        message={<><strong>{deleteTarget?.name}</strong>{t("common.deleteConfirmSuffix")}<br />{t("roles.deleteConfirmNote")}</>}
        confirmLabel={t("common.delete")}
        danger
        onConfirm={performDelete}
        onCancel={() => setDeleteTarget(null)}
      />

      {/* === 標準に戻す確認 === */}
      <ConfirmModal
        open={!!resetTarget}
        title={t("roles.resetToStandard")}
        message={t("roles.resetConfirm")}
        confirmLabel={t("roles.resetToStandard")}
        danger
        confirmLoading={resetting}
        onConfirm={performReset}
        onCancel={() => setResetTarget(null)}
      />
    </div>
  );
}
