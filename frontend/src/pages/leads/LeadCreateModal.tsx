/** リードの新規作成画面。リード画面と受信箱の両方から開く1つの部品（docs/handoff/inbox-new-lead-entry/design.md）。 */

import { useState, FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { Modal } from "../../components/Modal";
import { ChannelTypeCombobox } from "../../components/ChannelTypeCombobox";
import { Select } from "../../components/Select";
import { Button } from "../../components/Button";
import { CountryCombobox } from "../../components/CountryCombobox";
import { MANUAL_LEAD_STATUS_CODES } from "../../constants/leadStatus";
import { TextareaControl } from "../../components/Textarea";
import { TextFieldControl } from "../../components/TextField";
import { useInvalidateApi } from "../../lib/query/apiQuery";

type CreateFormState = {
  customer_name: string;
  company_name: string;
  email: string;
  phone: string;
  channel_type: string;
  initiative: string;
  type: string;
  status: string;
  temperature: string;
  estimated_scale: string;
  customer_type: string;
  response_speed: string;
  monthly_forecast: string;
  notes: string;
  country: string;
};

const emptyCreateForm: CreateFormState = {
  customer_name: "", company_name: "", email: "", phone: "",
  channel_type: "", initiative: "", type: "", status: "lead", temperature: "",
  estimated_scale: "", customer_type: "", response_speed: "",
  monthly_forecast: "", notes: "", country: "",
};

export function LeadCreateModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation();
  const [createForm, setCreateForm] = useState<CreateFormState>(emptyCreateForm);
  const [error, setError] = useState("");
  const invalidate = useInvalidateApi();

  const translateLeadStatus = (status: string) =>
    t(`leads.statusCode.${status}`, { defaultValue: status });

  const handleClose = () => {
    setCreateForm(emptyCreateForm);
    setError("");
    onClose();
  };

  const handleCreateSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    const toNull = (v: string) => (v ? v : null);
    try {
      await api.post("/leads", {
        customer_name: createForm.customer_name,
        company_name: toNull(createForm.company_name),
        email: toNull(createForm.email),
        phone: toNull(createForm.phone),
        channel_type: toNull(createForm.channel_type),
        initiative: toNull(createForm.initiative),
        type: toNull(createForm.type),
        status: createForm.status,
        temperature: toNull(createForm.temperature),
        estimated_scale: toNull(createForm.estimated_scale),
        customer_type: toNull(createForm.customer_type),
        response_speed: toNull(createForm.response_speed),
        monthly_forecast: createForm.monthly_forecast ? Number(createForm.monthly_forecast) : null,
        notes: toNull(createForm.notes),
        country: toNull(createForm.country),
      });
      await invalidate(["leads"]);
      handleClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.saveError"));
    }
  };

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title={t("leads.newLeadTitle")}
      size="md"
    >
      <form onSubmit={handleCreateSubmit}>
        {error && <div className="error-message">{error}</div>}
        <div className="form-group"><label>{t("leads.customerName")} *</label>
          <TextFieldControl required value={createForm.customer_name} onChange={(e) => setCreateForm({ ...createForm, customer_name: e.target.value })} />
        </div>
        <div className="form-group"><label>{t("leads.companyName")}</label>
          <TextFieldControl value={createForm.company_name} onChange={(e) => setCreateForm({ ...createForm, company_name: e.target.value })} />
        </div>
        <div className="form-group"><label>{t("leads.email")}</label>
          <TextFieldControl type="email" value={createForm.email} onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })} />
        </div>
        <div className="form-group"><label>{t("leads.phone")}</label>
          <TextFieldControl value={createForm.phone} onChange={(e) => setCreateForm({ ...createForm, phone: e.target.value })} />
        </div>
        <div className="form-group"><label>{t("leads.channelType")}</label>
          <ChannelTypeCombobox
            id="lead-channel-type-create"
            value={createForm.channel_type}
            onChange={(value) => setCreateForm({ ...createForm, channel_type: value })}
            placeholder={t("leads.channelTypePlaceholder")}
          />
        </div>
        <Select
          label={t("leads.initiative")}
          value={createForm.initiative}
          onChange={(e) => setCreateForm({ ...createForm, initiative: e.target.value })}
          placeholder={t("common.notSet")}
          options={[
            { value: "inbound", label: t("leads.initiative_inbound") },
            { value: "outbound", label: t("leads.initiative_outbound") },
          ]}
        />
        <Select
          label={t("leads.type")}
          value={createForm.type}
          onChange={(e) => setCreateForm({ ...createForm, type: e.target.value })}
          placeholder={t("common.notSet")}
          options={[
            { value: "Inbound", label: t("leads.type_inbound") },
            { value: "Outbound", label: t("leads.type_outbound") },
          ]}
        />
        <Select
          label={t("leads.status")}
          value={createForm.status}
          onChange={(e) => setCreateForm({ ...createForm, status: e.target.value })}
          options={MANUAL_LEAD_STATUS_CODES.map((s) => ({
            value: s,
            label: translateLeadStatus(s),
          }))}
        />
        <Select
          label={t("leads.temperature")}
          value={createForm.temperature}
          onChange={(e) => setCreateForm({ ...createForm, temperature: e.target.value })}
          placeholder={t("common.notSet")}
          options={[
            { value: "Hot", label: t("leads.temperature_hot") },
            { value: "Warm", label: t("leads.temperature_warm") },
            { value: "Cold", label: t("leads.temperature_cold") },
          ]}
        />
        <Select
          label={t("leads.estimatedScale")}
          value={createForm.estimated_scale}
          onChange={(e) => setCreateForm({ ...createForm, estimated_scale: e.target.value })}
          placeholder={t("common.notSet")}
          options={[
            { value: "Small", label: t("leads.estimatedScale_small") },
            { value: "Medium", label: t("leads.estimatedScale_medium") },
            { value: "Large", label: t("leads.estimatedScale_large") },
          ]}
        />
        <Select
          label={t("leads.customerType")}
          value={createForm.customer_type}
          onChange={(e) => setCreateForm({ ...createForm, customer_type: e.target.value })}
          placeholder={t("common.notSet")}
          options={[
            // eslint-disable-next-line local/no-japanese-literal -- DB value
            { value: "信頼重視", label: t("leads.customerType_trust") },
            // eslint-disable-next-line local/no-japanese-literal -- DB value
            { value: "価格重視", label: t("leads.customerType_price") },
          ]}
        />
        <Select
          label={t("leads.responseSpeed")}
          value={createForm.response_speed}
          onChange={(e) => setCreateForm({ ...createForm, response_speed: e.target.value })}
          placeholder={t("common.notSet")}
          options={[
            // eslint-disable-next-line local/no-japanese-literal -- DB value
            { value: "24h以内", label: t("leads.responseSpeed_24h") },
            // eslint-disable-next-line local/no-japanese-literal -- DB value
            { value: "3日以内", label: t("leads.responseSpeed_3days") },
            // eslint-disable-next-line local/no-japanese-literal -- DB value
            { value: "3日超", label: t("leads.responseSpeed_over3days") },
          ]}
        />
        <div className="form-group"><label>{t("leads.monthlyForecast")}</label>
          <TextFieldControl type="number" min="0" step="1" value={createForm.monthly_forecast} onChange={(e) => setCreateForm({ ...createForm, monthly_forecast: e.target.value })} />
        </div>
        <div className="form-group"><label>{t("leads.notes")}</label>
          <TextareaControl value={createForm.notes} onChange={(e) => setCreateForm({ ...createForm, notes: e.target.value })} />
        </div>
        <div className="form-group"><label>{t("leads.country")}</label>
          <CountryCombobox
            id="lead-create-country"
            value={createForm.country}
            onChange={(value) => setCreateForm({ ...createForm, country: value })}
            placeholder={t("common.search")}
          />
        </div>
        <div className="form-actions">
          <Button type="button" variant="secondary" size="md" onClick={handleClose}>{t("common.cancel")}</Button>
          <Button type="submit" variant="primary" size="md">{t("common.register")}</Button>
        </div>
      </form>
    </Modal>
  );
}
