/**
 * 知らせの送り先（Discord webhook）の一覧・追加・編集・削除
 * 送り先1件ごとのカード（入力欄は開いたまま・保存は1枚ずつ）。つながっている部屋は Discord の名前とそろう（ADR-1095）
 * （/admin/discord-config の「自社用」タブ。前は通知設定の画面にあった）
 *
 * 権限:
 *   notifications.manage かつ notifications.view → 部品を出す（どちらかが無ければ何も出さず、読みにも行かない）
 *   notifications.manage → 追加・編集・削除
 */
import { useState, FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import { usePermissions } from "../../hooks/usePermissions";
import { Modal } from "../../components/Modal";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { TextFieldControl } from "../../components/TextField";
import { Checkbox } from "../../components/Checkbox";
import { NOTIFICATION_EVENT_LABEL_KEYS } from "../../constants/notificationEventTypes";
import { LoadingBlock, Spinner } from "../../components/loading";
import { useRealtimeRefresh } from "../../hooks/useRealtimeRefresh";
import { TOPICS } from "../../lib/realtime/topics";
import "./discord-config.css";

interface Channel { id: number; channel_name: string; webhook_url: string; event_types: string; is_active: boolean; created_at: string; }
interface RoomStatus { id: number; syncable: boolean; reason: string | null; }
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

const SAVE_ERROR_CODES = [
  "webhook_unresolvable",
  "room_locked",
  "discord_rate_limited",
  "discord_rejected_name",
  "bot_no_permission",
  "discord_unreachable",
];
const LOCK_REASONS = ["webhook_unresolvable", "not_in_registered_server", "discord_unreachable"];

/** 失敗の中身（ApiError.responseDetail の文字列。room_locked:<理由> もある）から、コードと理由を取り出す */
function parseSaveError(e: unknown): { code: string; reason: string } | null {
  const raw = e instanceof ApiError && typeof e.responseDetail === "string" ? e.responseDetail : "";
  const [code, reason = ""] = raw.split(":");
  return SAVE_ERROR_CODES.includes(code) ? { code, reason } : null;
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
  const statusQ = useApiQuery<RoomStatus[]>("/notification-channels/room-status");
  const channels = channelsQ.data ?? [];
  const eventTypes = eventTypesQ.data ?? [];
  const statuses = statusQ.data ?? [];
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState<ChannelFormState>(EMPTY_FORM);
  const [error, setError] = useState("");
  const readError = channelsQ.error ?? eventTypesQ.error;
  const shownError = error || (readError ? (readError instanceof Error ? readError.message : t("common.fetchError")) : "");
  const refetching = (channelsQ.isFetching && !channelsQ.isPending) || (eventTypesQ.isFetching && !eventTypesQ.isPending);
  const invalidate = useInvalidateApi();

  const eventTypeLabel = (code: string) => {
    const key = NOTIFICATION_EVENT_LABEL_KEYS[code];
    return key ? t(key) : code;
  };

  // 一覧と room-status の両方を読み直す（"notification-channels" の頭で room-status も入る）
  const load = () => {
    void invalidate(["notification-channels"]);
    void invalidate(["notification-event-types"]);
  };
  useRealtimeRefresh([TOPICS.notificationChannels], load);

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
          <p className="dc-desc">{t("notifications.addRoomNote")}</p>
          <div className="form-group"><label>{t("settings.channelName")} *</label><TextFieldControl required value={form.channel_name} onChange={e => setForm({ ...form, channel_name: e.target.value })} placeholder={t("notifications.channelNamePlaceholder")} /></div>
          <div className="form-group"><label>{t("notifications.webhookUrlLabel")} *</label><TextFieldControl required value={form.webhook_url} onChange={e => setForm({ ...form, webhook_url: e.target.value })} placeholder={t("notifications.webhookUrlPlaceholder")} /></div>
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
      {channelsQ.isPending || eventTypesQ.isPending ? <LoadingBlock /> : channels.length === 0 ? (
        <span>{t("settings.noChannels")}</span>
      ) : (
        <div className="dc-dest-list">
          {channels.map((ch) => (
            <DestinationCard
              key={ch.id}
              channel={ch}
              status={statuses.find((s) => s.id === ch.id)}
              eventTypes={eventTypes}
              eventTypeLabel={eventTypeLabel}
              canManage={hasPermission("notifications.manage")}
              onSaved={load}
              onDelete={handleDelete}
            />
          ))}
        </div>
      )}
    </Card>
  );
}

interface DestinationCardProps {
  channel: Channel;
  status: RoomStatus | undefined;
  eventTypes: EventTypeOption[];
  eventTypeLabel: (code: string) => string;
  canManage: boolean;
  onSaved: () => void;
  onDelete: (id: number) => void;
}

function DestinationCard({ channel, status, eventTypes, eventTypeLabel, canManage, onSaved, onDelete }: DestinationCardProps) {
  const { t } = useTranslation();
  // 下書き: 触った項目だけ持つ。保存済みの値が読み直しで変わっても、下書きは上書きしない
  const [draft, setDraft] = useState<Partial<ChannelFormState>>({});
  const [saving, setSaving] = useState(false);
  const [cardError, setCardError] = useState("");

  const saved: ChannelFormState = {
    channel_name: channel.channel_name,
    webhook_url: channel.webhook_url,
    event_types: parseEventTypes(channel.event_types),
  };
  const sameEvents = (a: string[], b: string[]) => a.length === b.length && a.every((c) => b.includes(c));
  const changes: Partial<ChannelFormState> = {};
  if (draft.channel_name !== undefined && draft.channel_name !== saved.channel_name) changes.channel_name = draft.channel_name;
  if (draft.webhook_url !== undefined && draft.webhook_url !== saved.webhook_url) changes.webhook_url = draft.webhook_url;
  if (draft.event_types !== undefined && !sameEvents(draft.event_types, saved.event_types)) changes.event_types = draft.event_types;
  const dirty = Object.keys(changes).length > 0;
  const shown: ChannelFormState = { ...saved, ...draft };

  const locked = status != null && !status.syncable;
  const lockKey = status?.reason && LOCK_REASONS.includes(status.reason) ? status.reason : "discord_unreachable";

  const handleSave = async () => {
    setSaving(true); setCardError("");
    try {
      await api.patch(`/notification-channels/${channel.id}`, changes);
      setDraft({});
      onSaved();
    } catch (e) {
      const parsed = parseSaveError(e);
      if (parsed?.code === "room_locked") {
        setCardError(t("notifications.saveError.room_locked", { reason: t(`notifications.roomLocked.${LOCK_REASONS.includes(parsed.reason) ? parsed.reason : "discord_unreachable"}`) }));
      } else if (parsed) {
        setCardError(t(`notifications.saveError.${parsed.code}`));
      } else {
        setCardError(e instanceof Error ? e.message : t("common.saveError"));
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="dc-dest-card" data-testid={`dest-card-${channel.id}`}>
      <div className="dc-dest-head">
        <div className="form-group dc-dest-name">
          <label>{t("settings.channelName")}</label>
          <TextFieldControl
            value={shown.channel_name}
            readOnly={locked || !canManage}
            aria-label={t("settings.channelName")}
            onChange={(e) => setDraft({ ...draft, channel_name: e.target.value })}
          />
        </div>
        {/* status-ssot-exempt: is_active boolean (status ドメインではなく boolean flag) */}
        <span className={`badge badge-${channel.is_active ? "won" : "lost"}`}>{channel.is_active ? t("common.active") : t("common.inactive")}</span>
      </div>
      {locked && <p className="dc-desc">{t(`notifications.roomLocked.${lockKey}`)}</p>}
      <div className="form-group">
        <label>{t("notifications.webhookUrlLabel")}</label>
        <TextFieldControl
          value={shown.webhook_url}
          readOnly={!canManage}
          aria-label={t("notifications.webhookUrlLabel")}
          onChange={(e) => setDraft({ ...draft, webhook_url: e.target.value })}
        />
      </div>
      <div className="form-group">
        <label>{t("notifications.eventTypesLabel")}</label>
        {eventTypes.map((et) => (
          <div key={et.code}>
            <Checkbox
              label={eventTypeLabel(et.code)}
              checked={shown.event_types.includes(et.code)}
              disabled={!canManage}
              onChange={() => setDraft({ ...draft, event_types: toggleEventType(shown.event_types, et.code) })}
            />
          </div>
        ))}
      </div>
      {cardError && <div className="error-message" role="alert">{cardError}</div>}
      {canManage && (
        <div className="form-actions">
          <Button variant="danger" size="md" disabled={saving} onClick={() => onDelete(channel.id)}>{t("common.delete")}</Button>
          <Button variant="primary" size="md" disabled={!dirty} loading={saving} onClick={() => void handleSave()}>{t("common.save")}</Button>
        </div>
      )}
    </div>
  );
}
