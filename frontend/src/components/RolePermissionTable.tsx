/**
 * RolePermissionTable — ロールの権限の表（メニューごとの行・Discord の権限画面の形）。
 *
 * ロール画面と運営の「ロールの標準」の画面で同じ表を使う（ADR-1104）。
 * 通信はしない。権限の一覧と、チェックが付いている番号を受け取り、変わった時に新しい組を返す。
 * 開いている行はこの部品が持つ。
 */
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "./Button";
import { Badge } from "./Badge";
import { SegmentedToggle, type SegmentedOption } from "./SegmentedToggle";
import { SlashOutline, STATUS_ICONS } from "../constants/icons";
import { ROLE_ROWS, rowMenuLabelKey } from "../constants/menuPermissions";
import {
  applyState, buildRows, canSetEdit, canSetView, rowState,
  type PermRow, type RowState,
} from "../pages/roles/rolePermissionRows";
import "./RolePermissionTable.css";

export interface RolePermission {
  id: number;
  key: string;
  resource: string;
  action: string;
  description: string;
  category: string;
}

// 「メニュー以外の許可」の区分の並び（小さい順・無い区分は後ろ）
/* eslint-disable local/no-japanese-literal -- DB 定義のカテゴリキー（backend permission prefix と一致・変更不可） */
const CATEGORY_ORDER: Record<string, number> = {
  "レポート": 1,
  "顧客": 2,
  "リード": 3,
  "案件": 4,
  "注文": 5,
  "チーム": 6,
  "ロール": 7,
  "システム": 99,
};
/* eslint-enable local/no-japanese-literal */

type SectionId = PermRow["section"];
const SECTION_ORDER: SectionId[] = ["sidebar", "team", "data", "business", "other"];
const SECTION_TITLE_KEY: Record<SectionId, string> = {
  sidebar: "roles.sectionSidebar",
  team: "managementCenter.sectionTeam",
  data: "managementCenter.sectionData",
  business: "managementCenter.sectionBusiness",
  other: "roles.sectionOther",
};

/** 固定表示の行の文（切替の代わりに出す） */
const FIXED_LABEL_KEYS = {
  always: "roles.fixedAlways",
  ownerOnly: "roles.fixedOwner",
  roleEditors: "roles.fixedRoleEditors",
} as const;

export interface RolePermissionTableProps {
  /** 権限の一覧（GET /permissions） */
  permissions: readonly RolePermission[];
  /** 今チェックが付いている権限の番号 */
  selectedIds: ReadonlySet<number>;
  /** チェックが変わった時の新しい組 */
  onChange: (next: Set<number>) => void;
  /** 押せるかどうか */
  editable: boolean;
}

export function RolePermissionTable({ permissions, selectedIds, onChange, editable }: RolePermissionTableProps) {
  const { t } = useTranslation();

  // メニューごとの行（正本 constants/menuPermissions.ts）+ 残りの許可は区分ごとの行
  const rows = useMemo(() => buildRows(permissions, ROLE_ROWS, CATEGORY_ORDER), [permissions]);
  const permByKey = useMemo(() => new Map(permissions.map((p) => [p.key, p])), [permissions]);
  const [openRowIds, setOpenRowIds] = useState<Set<string>>(() => new Set());

  // 持っている許可の鍵。行の計算は鍵で行い、保存する一覧は id のまま（menu.* もそのまま残る）
  const heldKeys = useMemo(() => {
    const s = new Set<string>();
    for (const p of permissions) if (selectedIds.has(p.id)) s.add(p.key);
    return s;
  }, [permissions, selectedIds]);

  // 行の3択を押したとき: その行の許可だけを変える
  const setRowState = (row: PermRow, state: RowState) => {
    if (!editable) return;
    const nextKeys = applyState(heldKeys, row.keys, state);
    const next = new Set(selectedIds);
    for (const k of row.keys) {
      const p = permByKey.get(k);
      if (!p) continue;
      if (nextKeys.has(k)) next.add(p.id);
      else next.delete(p.id);
    }
    onChange(next);
  };

  // 許可1つずつの切替
  const setKeyAllowed = (key: string, allowed: boolean) => {
    if (!editable) return;
    const p = permByKey.get(key);
    if (!p) return;
    const next = new Set(selectedIds);
    if (allowed) next.add(p.id);
    else next.delete(p.id);
    onChange(next);
  };

  const toggleRowOpen = (rowId: string) => {
    setOpenRowIds((prev) => {
      const next = new Set(prev);
      if (next.has(rowId)) next.delete(rowId);
      else next.add(rowId);
      return next;
    });
  };

  const rowName = (row: PermRow): string =>
    row.menus ? row.menus.map((m) => t(rowMenuLabelKey(m))).join("・") : (row.category ?? "");

  const stateOptions = (row: PermRow): SegmentedOption<"off" | "view" | "edit">[] => [
    { value: "off", icon: STATUS_ICONS.error, label: t("roles.stateOff"), tone: "danger" },
    { value: "view", icon: SlashOutline, label: t("roles.stateView"), tone: "neutral", disabled: !canSetView(row.keys) },
    { value: "edit", icon: STATUS_ICONS.check, label: t("roles.stateEdit"), tone: "success", disabled: !canSetEdit(row.keys) },
  ];

  const keyOptions: SegmentedOption<"deny" | "allow">[] = [
    { value: "deny", icon: STATUS_ICONS.error, label: t("roles.permDeny"), tone: "danger" },
    { value: "allow", icon: STATUS_ICONS.check, label: t("roles.permAllow"), tone: "success" },
  ];

  return (
    <>
      <p className="role-perm-legend">{t("roles.legend")}</p>
      <div className="role-perm-sections">
        {SECTION_ORDER.map((section) => {
          const sectionRows = rows.filter((r) => r.section === section);
          if (sectionRows.length === 0) return null;
          return (
            <section key={section} className="role-perm-section">
              <header className="role-perm-section-header">{t(SECTION_TITLE_KEY[section])}</header>
              {sectionRows.map((row) => {
                const name = rowName(row);
                const state = rowState(row.keys, heldKeys);
                const isOpen = openRowIds.has(row.id);
                const hasDetail = !row.fixed && row.keys.length >= 2;
                const menuCount = row.menus?.length ?? 0;
                return (
                  <div key={row.id} className="role-perm-row">
                    <div className="role-perm-row-main">
                      <div className="role-perm-row-text">
                        <span className="role-perm-row-name">{name}</span>
                        {menuCount >= 2 && (
                          <span className="role-perm-row-note">{t("roles.menusTogether", { count: menuCount })}</span>
                        )}
                        {row.noteKey && <span className="role-perm-row-note">{t(row.noteKey)}</span>}
                      </div>
                      <div className="role-perm-row-controls">
                        {hasDetail && (
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            aria-expanded={isOpen}
                            onClick={() => toggleRowOpen(row.id)}
                          >
                            {state === "mixed"
                              ? <Badge variant="warning" size="sm">{t("roles.individual")}</Badge>
                              : t("roles.individual")}
                          </Button>
                        )}
                        {row.fixed ? (
                          <span className="role-perm-row-fixed">
                            {t(FIXED_LABEL_KEYS[row.fixed])}
                          </span>
                        ) : (
                          <SegmentedToggle
                            options={stateOptions(row)}
                            value={state === "mixed" ? null : state}
                            onChange={(v) => setRowState(row, v)}
                            aria-label={name}
                            disabled={!editable}
                          />
                        )}
                      </div>
                    </div>
                    {hasDetail && isOpen && (
                      <div className="role-perm-detail">
                        {row.keys.map((k) => {
                          const p = permByKey.get(k);
                          if (!p) return null;
                          return (
                            <div key={k} className="role-perm-detail-row">
                              <span className="role-perm-detail-name">{p.description}</span>
                              <SegmentedToggle
                                options={keyOptions}
                                value={heldKeys.has(k) ? "allow" : "deny"}
                                onChange={(v) => setKeyAllowed(k, v === "allow")}
                                aria-label={p.description}
                                disabled={!editable}
                              />
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })}
            </section>
          );
        })}
      </div>
    </>
  );
}
