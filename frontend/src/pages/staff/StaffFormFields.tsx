/**
 * StaffFormFields — スタッフクイック編集フォーム（Drawer用 6項目）
 *
 * StaffPage（Drawer内）で使用する要点フィールド。
 * 全項目は StaffEditPage を参照。
 */

import { useTranslation } from "react-i18next";
import { Select } from "../../components/Select";
import { TextFieldControl } from "../../components/TextField";

export interface StaffFormState {
  surname_jp: string;
  given_name_jp: string;
  primary_email: string;
  role_id: string;
  status: string;
  discord_user_id: string;
}

export interface StaffRole {
  id: number;
  name: string;
}

/** 役割の選択肢。今の役割が一覧に無いとき（付けられない役割）は先頭に足して、そのまま見えるようにする */
export function roleOptionsWithCurrent(
  roles: StaffRole[],
  currentId: number | null | undefined,
  currentName: string | null | undefined,
) {
  const options = roles.map((r) => ({ value: String(r.id), label: r.name }));
  if (currentId != null && currentName && !roles.some((r) => r.id === currentId)) {
    options.unshift({ value: String(currentId), label: currentName });
  }
  return options;
}

interface Props {
  currentRoleId?: number | null;
  currentRoleName?: string | null;
  form: StaffFormState;
  onChange: (field: keyof StaffFormState, value: string) => void;
  roles: StaffRole[];
}

export function StaffFormFields({ form, onChange, roles, currentRoleId, currentRoleName }: Props) {
  const { t } = useTranslation();
  const roleOptions = roleOptionsWithCurrent(roles, currentRoleId, currentRoleName);
  const statusOptions = [
    { value: "active", label: t("staff.status_active") },
    { value: "inactive", label: t("staff.status_inactive") },
    { value: "pending", label: t("staff.status_pending") },
  ];
  return (
    <>
      <div className="form-group">
        <label>{t("staff.surnameJp")} *</label>
        <TextFieldControl
          required
          value={form.surname_jp}
          onChange={(e) => onChange("surname_jp", e.target.value)}
        />
      </div>
      <div className="form-group">
        <label>{t("staff.givenNameJp")} *</label>
        <TextFieldControl
          required
          value={form.given_name_jp}
          onChange={(e) => onChange("given_name_jp", e.target.value)}
        />
      </div>
      <div className="form-group">
        <label>{t("staff.primaryEmail")}</label>
        <TextFieldControl
          disabled
          type="email"
          value={form.primary_email}
        />
      </div>
      <Select
        label={t("staff.role")}
        required
        value={form.role_id}
        onChange={(e) => onChange("role_id", e.target.value)}
        options={roleOptions}
        placeholder={t("common.pleaseSelect")}
      />
      <Select
        label={t("staff.status")}
        value={form.status}
        onChange={(e) => onChange("status", e.target.value)}
        options={statusOptions}
      />
      <div className="form-group">
        <label>Discord ID</label>
        <TextFieldControl
          value={form.discord_user_id}
          onChange={(e) => onChange("discord_user_id", e.target.value)}
        />
      </div>
    </>
  );
}
