/**
 * 知らせの送り先（Discord webhook）の一覧・追加・編集・削除
 * （/admin/discord-config の「自社用」タブ。前は通知設定の画面にあった）
 *
 * 権限:
 *   notifications.manage かつ notifications.view → 部品を出す（どちらかが無ければ何も出さず、読みにも行かない）
 *   notifications.manage → 追加・編集・削除
 */
import { useState, FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { usePermissions } from "../../hooks/usePermissions";
import { Modal } from "../../components/Modal";
import { DataTable } from "../../components/DataTable";
import type { DataTableColumn } from "../../components/DataTable";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { TextFieldControl } from "../../components/TextField";
import { Checkbox } from "../../components/Checkbox";
import { SCHEDULE_POPOVER_ICONS } from "../../constants/icons";
import { ICON } from "../../constants/iconSizes";
import { NOTIFICATION_EVENT_LABEL_KEYS } from "../../constants/notificationEventTypes";
import { LoadingBlock, Spinner } from "../../components/loading";
import "./discord-config.css";

interface Channel { id: number; channel_name: string; webhook_url: string; event_types: string; is_active: boolean; created_at: string; }
interface EventTypeOption { code: string; }
interface ChannelFormState { channel_name: string; webhook_url: string; event_types: string[]; }

const EMPTY_FORM: ChannelFormState = { channel_name: "", webhook_url: "", event_types: [] };

function parseEventTypes(raw: string): string[] {
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function toggleEventType(current: string[], code: string): string[] {
  return current.includes(code) ? current.filter((c) => c !== code) : [...current, code];
}

export function DiscordWebhookChannelsSection() {
  const { hasPermission } = usePermissions();
  if (!hasPermission("notifications.manage") || !hasPermission("notifications.view")) return null;
  return <WebhookChannelsBody />;
}

function WebhookChannelsBody() {
  const { t } = useTranslation();
  const { hasPermission } = usePermissions();
  const channelsQ = useApiQuery<Channel[]>("/notification-channels");
  const eventTypesQ = useApiQuery<EventTypeOption[]>("/notification-event-types");
  const channels = channelsQ.data ?? [];
  const eventTypes = eventTypesQ.data ?? [];
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState<ChannelFormState>(EMPTY_FORM);
  const [editingChannel, setEditingChannel] = useState<Channel | null>(null);
  const [editForm, setEditForm] = useState<ChannelFormState>(EMPTY_FORM);
  const [error, setError] = useState("");
  const readError = channelsQ.error ?? eventTypesQ.error;
  const shownError = error || (readError ? (readError instanceof Error ? readError.message : t("common.fetchError")) : "");
  const refetching = (channelsQ.isFetching && !channelsQ.isPending) || (eventTypesQ.isFetching && !eventTypesQ.isPending);
  const invalidate = useInvalidateApi();

  const eventTypeLabel = (code: string) => {
    const key = NOTIFICATION_EVENT_LABEL_KEYS[code];
    return key ? t(key) : code;
  };

  const load = () => {
    void invalidate(["notification-channels"]);
    void invalidate(["notification-event-types"]);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault(); setError("");
    try {
      await api.post("/notification-channels", {
        channel_name: form.channel_name,
        webhook_url: form.webhook_url,
        event_types: form.event_types,
      });
      setShowForm(false); setForm(EMPTY_FORM); load();
    } catch (e) { setError(e instanceof Error ? e.message : t("common.saveError")); }
  };

  const openEdit = (ch: Channel) => {
    setEditingChannel(ch);
    setEditForm({
      channel_name: ch.channel_name,
      webhook_url: ch.webhook_url,
      event_types: parseEventTypes(ch.event_types),
    });
  };

  const handleEditSubmit = async (e: FormEvent) => {
    e.preventDefault(); setError("");
    if (!editingChannel) return;
    try {
      await api.patch(`/notification-channels/${editingChannel.id}`, {
        channel_name: editForm.channel_name,
        webhook_url: editForm.webhook_url,
        event_types: editForm.event_types,
      });
      setEditingChannel(null); load();
    } catch (e) { setError(e instanceof Error ? e.message : t("common.saveError")); }
  };

  const handleDelete = async (id: number) => {
    try { await api.delete(`/notification-channels/${id}`); load(); }
    catch (e) { setError(e instanceof Error ? e.message : t("common.deleteError")); }
  };

  return (
    <Card>
      <div className="dc-card-head">
        <h3 className="dc-card-title">{t("discordOwnServer.webhookTitle")}</h3>
        {refetching && <Spinner size="sm" />}
        {hasPermission("notifications.manage") && (
          <Button variant="primary" size="md" onClick={() => setShowForm(true)}>{t("settings.addChannel")}</Button>
        )}
      </div>
      {shownError && <div className="error-message">{shownError}</div>}
      <Modal
        open={showForm}
        onClose={() => setShowForm(false)}
        title={t("settings.addDiscordWebhook")}
        size="md"
      >
        <form onSubmit={handleSubmit}>
          {/* eslint-disable-next-line local/no-japanese-literal -- TODO: placeholder を翻訳キーに統合（ADR-027 既知負債） */}
          <div className="form-group"><label>{t("settings.channelName")} *</label><TextFieldControl required value={form.channel_name} onChange={e => setForm({ ...form, channel_name: e.target.value })} placeholder="例: #crm-activity" /></div>
          <div className="form-group"><label>{t("notifications.webhookUrlLabel")} *</label><TextFieldControl required value={form.webhook_url} onChange={e => setForm({ ...form, webhook_url: e.target.value })} placeholder="https://discord.com/api/webhooks/..." /></div>
          <div className="form-group">
            <label>{t("notifications.eventTypesLabel")}</label>
            {eventTypes.map((et) => (
              <div key={et.code}>
                <Checkbox
                  label={eventTypeLabel(et.code)}
                  checked={form.event_types.includes(et.code)}
                  onChange={() => setForm({ ...form, event_types: toggleEventType(form.event_types, et.code) })}
                />
              </div>
            ))}
          </div>
          <div className="form-actions">
            <Button type="button" variant="secondary" size="md" onClick={() => setShowForm(false)}>{t("common.cancel")}</Button>
            <Button type="submit" variant="primary" size="md">{t("common.add")}</Button>
          </div>
        </form>
      </Modal>
      <Modal
        open={editingChannel != null}
        onClose={() => setEditingChannel(null)}
        title={t("notifications.editChannel")}
        size="md"
      >
        <form onSubmit={handleEditSubmit}>
          <div className="form-group"><label>{t("settings.channelName")} *</label><TextFieldControl required value={editForm.channel_name} onChange={e => setEditForm({ ...editForm, channel_name: e.target.value })} /></div>
          <div className="form-group"><label>{t("notifications.webhookUrlLabel")} *</label><TextFieldControl required value={editForm.webhook_url} onChange={e => setEditForm({ ...editForm, webhook_url: e.target.value })} /></div>
          <div className="form-group">
            <label>{t("notifications.eventTypesLabel")}</label>
            {eventTypes.map((et) => (
              <div key={et.code}>
                <Checkbox
                  label={eventTypeLabel(et.code)}
                  checked={editForm.event_types.includes(et.code)}
                  onChange={() => setEditForm({ ...editForm, event_types: toggleEventType(editForm.event_types, et.code) })}
                />
              </div>
            ))}
          </div>
          <div className="form-actions">
            <Button type="button" variant="secondary" size="md" onClick={() => setEditingChannel(null)}>{t("common.cancel")}</Button>
            <Button type="submit" variant="primary" size="md">{t("common.save")}</Button>
          </div>
        </form>
      </Modal>
      {channelsQ.isPending || eventTypesQ.isPending ? <LoadingBlock /> : (() => {
        const columns: DataTableColumn<Channel>[] = [
          {
            key: "channel_name",
            header: t("settings.channelName"),
            renderCell: (ch) => <>{ch.channel_name}</>,
          },
          {
            key: "webhook_url",
            header: t("notifications.webhookUrlLabel"),
            renderCell: (ch) => (
              <span className="mono" style={{ maxWidth: 'var(--col-width-url)', overflow: 'hidden', textOverflow: 'ellipsis' }}>{ch.webhook_url}</span>
            ),
          },
          {
            key: "event_types",
            header: t("notifications.eventTypesColumn"),
            renderCell: (ch) => {
              const codes = parseEventTypes(ch.event_types);
              return codes.length > 0
                ? <>{codes.map(eventTypeLabel).join("、")}</>
                : <span className="text-muted">{t("notifications.eventTypesEmpty")}</span>;
            },
          },
          {
            key: "status",
            header: t("common.status"),
            renderCell: (ch) => (
              /* status-ssot-exempt: is_active boolean (status ドメインではなく boolean flag) */
              <span className={`badge badge-${ch.is_active ? "won" : "lost"}`}>{ch.is_active ? t("common.active") : t("common.inactive")}</span>
            ),
          },
          {
            key: "actions",
            header: t("common.actions"),
            renderCell: (ch) => (
              <span className="actions">
                {hasPermission("notifications.manage") && (
                  <>
                    <Button variant="ghost" size="sm" iconOnly aria-label={t("notifications.editChannel")} onClick={() => openEdit(ch)}>
                      <SCHEDULE_POPOVER_ICONS.edit size={ICON.sm} aria-hidden="true" />
                    </Button>
                    <Button variant="danger" size="sm" onClick={() => handleDelete(ch.id)}>{t("common.delete")}</Button>
                  </>
                )}
              </span>
            ),
          },
        ];
        return (
          <DataTable<Channel>
            columns={columns}
            data={channels}
            rowKey={(ch) => String(ch.id)}
            emptyState={<span>{t("settings.noChannels")}</span>}
          />
        );
      })()}
    </Card>
  );
}
