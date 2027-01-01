/**
 * StaffEditPage — スタッフフルページ編集（/staff/:id/edit）
 *
 * Drawer 内「フルページで開く↗」から遷移するフルページ版。
 * 全項目編集 + UI設定（ui_preferences）を含む。
 * 自分のレコード編集時は UiPrefsContext を refresh する。
 * 保存後は /staff 一覧へ戻る。
 */

import { LoadingBlock } from "../../components/loading";
import { useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { PageLayout } from "../../components/PageLayout";
import { Button } from "../../components/Button";
import { Select } from "../../components/Select";
import { api } from "../../lib/api";
import { useApiQuery } from "../../lib/query/apiQuery";
import { useSeededForm } from "../../lib/query/useSeededForm";
import { hasEnglishNames } from "../../lib/staffProfile";
import { useUiPrefs } from "../../contexts/UiPrefsContext";
import { roleOptionsWithCurrent } from "./StaffFormFields";
import { TextFieldControl } from "../../components/TextField";
import { Checkbox } from "../../components/Checkbox";

interface StaffUIPreferences {
  dark_mode: boolean;
  show_chat_menu: boolean;
  show_sales_menu: boolean;
  show_settings_menu: boolean;
  show_admin_menu: boolean;
  show_sidebar: boolean;
}

interface Role {
  id: number;
  name: string;
}

interface Staff {
  id: number;
  staff_code: string;
  surname_jp: string;
  given_name_jp: string;
  surname_kana: string | null;
  given_name_kana: string | null;
  surname_en: string | null;
  given_name_en: string | null;
  primary_email: string;
  discord_user_id: string | null;
  role_id: number;
  role_name: string | null;
  status: string;
  ui_preferences: StaffUIPreferences | null;
}

const emptyPrefs: StaffUIPreferences = {
  dark_mode: false,
  show_chat_menu: true,
  show_sales_menu: true,
  show_settings_menu: true,
  show_admin_menu: false,
  show_sidebar: true,
};

type FormState = {
  surname_jp: string;
  given_name_jp: string;
  surname_kana: string;
  given_name_kana: string;
  surname_en: string;
  given_name_en: string;
  primary_email: string;
  discord_user_id: string;
  role_id: string;
  status: string;
  ui_preferences: StaffUIPreferences;
};

const emptyForm: FormState = {
  surname_jp: "", given_name_jp: "",
  surname_kana: "", given_name_kana: "",
  surname_en: "", given_name_en: "",
  primary_email: "", discord_user_id: "",
  role_id: "", status: "active",
  ui_preferences: { ...emptyPrefs },
};

const toForm = (staff: Staff): FormState => ({
  surname_jp: staff.surname_jp,
  given_name_jp: staff.given_name_jp,
  surname_kana: staff.surname_kana ?? "",
  given_name_kana: staff.given_name_kana ?? "",
  surname_en: staff.surname_en ?? "",
  given_name_en: staff.given_name_en ?? "",
  primary_email: staff.primary_email,
  discord_user_id: staff.discord_user_id ?? "",
  role_id: String(staff.role_id),
  status: staff.status,
  ui_preferences: staff.ui_preferences || { ...emptyPrefs },
});

export default function StaffEditPage() {
  const { t } = useTranslation();
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { refresh: refreshUiPrefs, selfStaffId } = useUiPrefs();
  const staffQ = useApiQuery<Staff>(`/staff/${id}`, { enabled: !!id });
  const rolesQ = useApiQuery<Role[]>("/roles");
  const roles = rolesQ.data ?? [];
  const { form, setForm, ready } = useSeededForm(`staff/${id}`, staffQ.data, toForm, emptyForm);
  const [error, setError] = useState("");
  const readError = staffQ.error ?? rolesQ.error;
  const shownError = error || (readError ? (readError instanceof Error ? readError.message : t("common.fetchError")) : "");

  const toNull = (v: string) => (v ? v : null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (!hasEnglishNames(form)) {
      setError(t("staff.englishNameRequired"));
      return;
    }
    try {
      await api.patch(`/staff/${id}`, {
        surname_jp: form.surname_jp,
        given_name_jp: form.given_name_jp,
        surname_kana: toNull(form.surname_kana),
        given_name_kana: toNull(form.given_name_kana),
        surname_en: toNull(form.surname_en),
        given_name_en: toNull(form.given_name_en),
        discord_user_id: toNull(form.discord_user_id),
        role_id: parseInt(form.role_id, 10),
        status: form.status,
        ui_preferences: form.ui_preferences,
      });
      const editedSelf = selfStaffId !== null && Number(id) === selfStaffId;
      if (editedSelf) await refreshUiPrefs();
      navigate("/staff");
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.saveError"));
    }
  };

  return (
    <PageLayout navKey="nav.staff" subtitleKey="staff.subtitle">
      {shownError && <div className="error-message">{shownError}</div>}
      {staffQ.isPending || rolesQ.isPending ? (
        <LoadingBlock />
      ) : !ready ? null : (
        <form onSubmit={handleSubmit} style={{ maxWidth: "var(--modal-max-w-md)" }}>
          <div className="form-group"><label>{t("staff.surnameJp")} *</label>
            <TextFieldControl required value={form.surname_jp} onChange={(e) => setForm({ ...form, surname_jp: e.target.value })} />
          </div>
          <div className="form-group"><label>{t("staff.givenNameJp")} *</label>
            <TextFieldControl required value={form.given_name_jp} onChange={(e) => setForm({ ...form, given_name_jp: e.target.value })} />
          </div>
          <div className="form-group"><label>{t("staff.surnameKana")}</label>
            <TextFieldControl value={form.surname_kana} onChange={(e) => setForm({ ...form, surname_kana: e.target.value })} />
          </div>
          <div className="form-group"><label>{t("staff.givenNameKana")}</label>
            <TextFieldControl value={form.given_name_kana} onChange={(e) => setForm({ ...form, given_name_kana: e.target.value })} />
          </div>
          <div className="form-group"><label>{t("staff.surnameEn")} *</label>
            <TextFieldControl required aria-required="true" value={form.surname_en} onChange={(e) => setForm({ ...form, surname_en: e.target.value })} />
          </div>
          <div className="form-group"><label>{t("staff.givenNameEn")} *</label>
            <TextFieldControl required aria-required="true" value={form.given_name_en} onChange={(e) => setForm({ ...form, given_name_en: e.target.value })} />
          </div>
          <div className="form-group"><label>{t("staff.primaryEmail")}</label>
            <TextFieldControl disabled type="email" value={form.primary_email} />
          </div>
          <div className="form-group"><label>Discord ID</label>
            <TextFieldControl value={form.discord_user_id} onChange={(e) => setForm({ ...form, discord_user_id: e.target.value })} />
          </div>
          <Select
            label={t("staff.role")}
            required
            value={form.role_id}
            onChange={(e) => setForm({ ...form, role_id: e.target.value })}
            placeholder={t("common.pleaseSelect")}
            options={roleOptionsWithCurrent(roles, staffQ.data?.role_id, staffQ.data?.role_name)}
          />
          <Select
            label={t("staff.status")}
            value={form.status}
            onChange={(e) => setForm({ ...form, status: e.target.value })}
            options={[
              { value: "active", label: t("staff.status_active") },
              { value: "inactive", label: t("staff.status_inactive") },
              { value: "pending", label: t("staff.status_pending") },
            ]}
          />

          <h4>{t("staff.uiPreferences")}</h4>
          {(() => {
            const labels: Record<keyof StaffUIPreferences, string> = {
              dark_mode: t("staff.darkMode"),
              show_chat_menu: t("staff.showChatMenu"),
              show_sales_menu: t("staff.showSalesMenu"),
              show_settings_menu: t("staff.showSettingsMenu"),
              show_admin_menu: t("staff.showAdminMenu"),
              show_sidebar: t("staff.showSidebar"),
            };
            return (Object.entries(labels) as Array<[keyof StaffUIPreferences, string]>).map(([k, label]) => (
              <div className="form-group" key={k}>
                <Checkbox
                  label={label}
                  checked={form.ui_preferences[k]}
                  onChange={(e) => setForm({ ...form, ui_preferences: { ...form.ui_preferences, [k]: e.target.checked } })}
                />
              </div>
            ));
          })()}

          <div className="form-actions">
            <Button type="button" variant="secondary" size="md" onClick={() => navigate("/staff")}>{t("common.cancel")}</Button>
            <Button type="submit" variant="primary" size="md">{t("common.update")}</Button>
          </div>
        </form>
      )}
    </PageLayout>
  );
}
