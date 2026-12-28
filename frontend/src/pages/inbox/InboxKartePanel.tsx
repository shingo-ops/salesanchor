import { Fragment, useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { ACCOUNT_ICONS, NAV_ICONS, SCHEDULE_SETTINGS_ICONS } from "../../constants/icons";
import { ICON } from "../../constants/iconSizes";
import { api } from "../../lib/api";
import { elapsedLabel, getInitials, parseDate } from "./inbox.types";
import { getStatusPresentation } from "../../utils/statusPresentation";
import type { LeadDetail, KarteTabKey, SalesFormSelectionState, ConvertAssigneeOption } from "./inbox.types";
import { KARTE_SECTIONS, getKarteLayout, resolveKarteTab, type KarteFieldKey, type KarteSectionKey } from "./karteLayout";
import { SalesFormMultiSelect } from "./SalesFormMultiSelect";
import { Button } from "../../components/Button";
import { Callout } from "../../components/Callout";
import { SelectControl } from "../../components/Select";
import { TextareaControl } from "../../components/Textarea";
import { TextFieldControl } from "../../components/TextField";
import ConfirmModal from "../../components/ConfirmModal";
import { LoadingBlock } from "../../components/loading";
import MergeLeadModal from "../../components/MergeLeadModal";
import { usePermissions } from "../../hooks/usePermissions";
import { toast } from "../../components/loading/Toast";
import type { RegistrationLinkInsertResult, RegistrationLinkType } from "./registrationLinkMessage";

interface CardForm {
  nickname?: string | null;
  customer_name?: string | null;
  email?: string | null;
  phone?: string | null;
  company_name?: string | null;
  status?: string | null;
  temperature?: string | null;
  next_action_date?: string | null;
  next_action?: string | null;
  estimated_scale?: string | null;
  monthly_forecast?: string | number | null;
  per_order_amount?: string | number | null;
  monthly_frequency?: string | number | null;
  customer_type?: string | null;
  response_speed?: string | null;
  country?: string | null;
  target_titles?: string | null;
  challenge?: string | null;
  sales_form?: string | null;
  sales_form_selections?: SalesFormSelectionState[];
  competitor_check?: boolean | null;
  notes?: string | null;
  meeting_memo?: string | null;
  cs_memo?: string | null;
}

interface ConversationSummary {
  lead_id: number;
  profile_picture_url?: string | null;
  last_message_at?: string | null;
}

interface Props {
  selectedLeadId: number | null;
  leadDetail: LeadDetail | null;
  cardForm: CardForm;
  cardSaveStatus: "idle" | "saving" | "saved" | "error";
  cardSaveError: string | null;
  karteTab: KarteTabKey;
  setKarteTab: (tab: KarteTabKey) => void;
  showKartePanel: boolean;
  closeKartePanel: () => void;
  inboxSettings: { showRightPanel: boolean };
  selectedConversation: ConversationSummary | null;
  avatarErrors: Set<number>;
  handleAvatarError: (id: number) => void;
  handleCardFieldChange: (field: keyof LeadDetail, value: unknown) => void;
  handleCardFieldBlur: () => void;
  handleConvertLead: () => void;
  handleCreateInvoice: () => void;
  // 第9便: 商談化の確認ポップアップ（ConfirmModal 金型を再利用）
  showConvertModal: boolean;
  convertAssigneeOptions: ConvertAssigneeOption[];
  convertAssigneeLoading: boolean;
  convertAssigneeError: string | null;
  convertSaving: boolean;
  convertError: string | null;
  handleCancelConvert: () => void;
  handleConfirmConvert: (assignedToUserId: number) => void;
  // ADR-1049: リード統合の後始末（useInboxState が持つ）
  handleLeadMerged: (loserId: number, masterId: number) => void;
  insertRegistrationLink: (leadId: number, type: RegistrationLinkType, url: string) => RegistrationLinkInsertResult;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

export function InboxKartePanel({
  selectedLeadId, leadDetail, cardForm, cardSaveStatus, cardSaveError,
  karteTab, setKarteTab, showKartePanel, closeKartePanel,
  inboxSettings, selectedConversation, avatarErrors, handleAvatarError,
  handleCardFieldChange, handleCardFieldBlur,
  handleConvertLead, handleCreateInvoice,
  showConvertModal, convertAssigneeOptions, convertAssigneeLoading, convertAssigneeError,
  convertSaving, convertError, handleCancelConvert, handleConfirmConvert,
  handleLeadMerged,
  insertRegistrationLink,
}: Props) {
  const { t } = useTranslation();
  const { hasPermission } = usePermissions();
  const [mergeOpen, setMergeOpen] = useState(false);
  const [guildId, setGuildId] = useState<string | null>(null);
  // 第9便: 商談化の確認ポップアップ内のプルダウン選択（モーダルが閉じたら毎回リセットする）
  const [selectedAssigneeId, setSelectedAssigneeId] = useState("");
  const assigneeSelectId = useId();

  useEffect(() => {
    if (!showConvertModal) setSelectedAssigneeId("");
  }, [showConvertModal]);

  useEffect(() => {
    if (!leadDetail?.discord_guild_channel_id || guildId) return;
    api.get<{ guild_id: string | null }>("/admin/discord-config")
      .then((d) => setGuildId(d.guild_id ?? null))
      .catch(() => { /* omit link display on error */ });
  }, [leadDetail?.discord_guild_channel_id, guildId]);

  // 第8便: 会話画面の戻る矢印（InboxThreadHeaderMobile.tsx の BackIcon）と同じアイコンを使う。
  // 新しいアイコンは増やさない。
  const KarteCloseBackIcon = SCHEDULE_SETTINGS_ICONS.back;

  const stagePresentation = leadDetail ? getStatusPresentation("lead", leadDetail.status) : null;
  const karteLayout = getKarteLayout(leadDetail?.status);
  const activeKarteTab = resolveKarteTab(karteLayout, karteTab);
  const subParts = leadDetail
    ? [leadDetail.country, leadDetail.customer_type].filter(Boolean)
    : [];

  return (
    <aside
      className={`inbox-right-panel${showKartePanel ? " karte-open" : ""}`}
      style={{ display: inboxSettings.showRightPanel ? undefined : "none" }}
    >
      {selectedLeadId === null ? (
        <div className="right-panel-empty">
          <p>{t("inbox.selectConversation")}</p>
        </div>
      ) : leadDetail ? (
        <div className="right-panel-card">
          {/* Mobile: close button row。
              第8便（2026-10-14・PO決定）: スマホは「← 顧客情報」の帯に統一する
              （会話画面と同じ戻り方）。タブレット（768〜1279px）は従来の
              「顧客情報 ×」のまま変えない＝× ボタンと見出しは残し、
              戻る矢印はスマホ幅の CSS でのみ表示する（InboxPage.css 参照）。
              配線は変えない: どちらを押しても同じ closeKartePanel を呼ぶ。
              第9便（2026-10-14・PO決定）: スマホはここに会話画面ヘッダーと同じ並び
              （戻る矢印→顔写真→顧客名）を出す。顔写真・顧客名は下の .karte-hd-top と
              同じ値・同じ出し方（新しい取得処理は作らない）。タブレットでは CSS で
              隠し、従来どおり「顧客情報 ×」のまま変えない。 */}
          <div className="karte-close-row">
            <button type="button" className="karte-close-back-btn" onClick={closeKartePanel}
              aria-label={t("common.back")}>
              <KarteCloseBackIcon size={ICON.md} aria-hidden="true" />
            </button>
            <div className="karte-close-mobile-identity">
              <div className="right-panel-avatar">
                {selectedConversation?.profile_picture_url && !avatarErrors.has(selectedConversation.lead_id) ? (
                  <img
                    src={selectedConversation.profile_picture_url}
                    alt={t("inbox.avatarAlt")}
                    style={{ width: "100%", height: "100%", borderRadius: "50%", objectFit: "cover" }}
                    onError={() => handleAvatarError(selectedConversation.lead_id)}
                  />
                ) : (
                  getInitials(cardForm.nickname || cardForm.customer_name || leadDetail.nickname || leadDetail.customer_name)
                )}
              </div>
              <span className="right-panel-display-name">
                {cardForm.nickname || leadDetail.nickname || cardForm.customer_name || leadDetail.customer_name}
              </span>
            </div>
            <span className="karte-close-title">{t("inbox.karteToggle")}</span>
            <button type="button" className="karte-close-btn" onClick={closeKartePanel}
              aria-label={t("common.close")} data-tooltip={t("common.close")}>
              <NAV_ICONS.close size={ICON.md} weight="fill" aria-hidden="true" />
            </button>
          </div>

          {/* Header — 見本 .hd: Row1=avatar+name+badge / Row2=last-contact。
              「顧客ページを開く」リンクは第9便で削除（PO 決定・不要）。
              スマホでは顔写真・名前（.karte-hd-top 内）が上の帯と重複するため
              CSS（InboxPage.css の @media max-width:767px）で非表示にする。
              段階バッジ・補足情報（country/customer_type）は引き続きここに残す。 */}
          <div className="right-panel-header">
            <div className="karte-hd-top">
              <div className="right-panel-avatar">
                {selectedConversation?.profile_picture_url && !avatarErrors.has(selectedConversation.lead_id) ? (
                  <img
                    src={selectedConversation.profile_picture_url}
                    alt={t("inbox.avatarAlt")}
                    style={{ width: "100%", height: "100%", borderRadius: "50%", objectFit: "cover" }}
                    onError={() => handleAvatarError(selectedConversation.lead_id)}
                  />
                ) : (
                  getInitials(cardForm.nickname || cardForm.customer_name || leadDetail.nickname || leadDetail.customer_name)
                )}
              </div>
              <div className="karte-hd-name-block">
                <span className="right-panel-display-name">
                  {cardForm.nickname || leadDetail.nickname || cardForm.customer_name || leadDetail.customer_name}
                </span>
                {subParts.length > 0 && (
                  <span className="right-panel-sub">{subParts.join("・")}</span>
                )}
              </div>
              {stagePresentation && leadDetail && (
                <span className={`badge badge-${stagePresentation.badgeVariant}`} data-testid="karte-stage-badge">
                  {t(stagePresentation.labelKey ?? leadDetail.status)}
                </span>
              )}
            </div>
            {selectedConversation?.last_message_at && (
              <div className="karte-hd-meta">
                <span className="karte-last-contact" data-testid="karte-last-contact">
                  {t("inbox.lastContactPrefix")}&nbsp;{elapsedLabel(selectedConversation.last_message_at, t)}
                </span>
              </div>
            )}
          </div>

          {/* Save status */}
          <div className="right-panel-save-indicator">
            {cardSaveStatus === "saving" && <span>{t("common.saving")}</span>}
            {cardSaveStatus === "saved" && <span className="saved">{t("common.saved")}</span>}
            {cardSaveStatus === "error" && <span className="error">{cardSaveError}</span>}
          </div>

          {/* Tab bar — ADR-1089: tabs and order come from karteLayout.ts (per stage) */}
          <div className="right-panel-tabs" data-testid="karte-tab-bar">
            {karteLayout.tabs.map((tab) => (
              <button key={tab} type="button"
                className={`right-panel-tab${activeKarteTab === tab ? " active" : ""}`}
                data-testid={`karte-tab-${tab}`}
                onClick={() => setKarteTab(tab)}>
                {t(`inbox.karte${tab.charAt(0).toUpperCase()}${tab.slice(1)}`)}
              </button>
            ))}
          </div>

          <div className="right-panel-tab-content">
            <KarteTabContent
              tab={activeKarteTab}
              leadDetail={leadDetail}
              cardForm={cardForm}
              handleCardFieldChange={handleCardFieldChange}
              handleCardFieldBlur={handleCardFieldBlur}
              guildId={guildId}
            />
          </div>

          {/* Fixed action bar with overflow */}
          <ActionBar
            key={leadDetail.id}
            onInsertLink={insertRegistrationLink}
            status={leadDetail.status}
            registrationCompleted={leadDetail.registration_completed === true}
            leadId={leadDetail.id}
            onConvertLead={handleConvertLead}
            onCreateInvoice={handleCreateInvoice}
            canMerge={hasPermission("leads.delete")}
            onMerge={() => setMergeOpen(true)}
          />

          {/* ADR-1049: ほかのリードとまとめる（開いている相手が消える側） */}
          <MergeLeadModal
            open={mergeOpen}
            source={{ id: leadDetail.id, lead_code: leadDetail.lead_code, customer_name: leadDetail.customer_name }}
            onMerged={(masterId) => {
              setMergeOpen(false);
              handleLeadMerged(leadDetail.id, masterId);
            }}
            onCancel={() => setMergeOpen(false)}
          />

          {/* 第9便（2026-10-14・PO決定）: 商談化の確認ポップアップ。
              既存の ConfirmModal 金型をそのまま使う（新しい金型は作らない）。
              担当候補は role_name が「営業」または「リーダー」・在籍中（status=active）・
              user_id を持つ人のみ（GET /staff、useInboxState 側で絞り込み済み）。
              確定は PATCH /leads/{id} に status="negotiating" + assigned_to をまとめて
              送るだけ（既存の保存口のみ使用・新しい API は作らない）。 */}
          <ConfirmModal
            open={showConvertModal}
            title={t("inbox.convertModalTitle")}
            message={
              <div>
                <label htmlFor={assigneeSelectId} className="comp-field__label">
                  {t("inbox.convertAssigneeLabel")}
                </label>
                <SelectControl
                  id={assigneeSelectId}
                  fullWidth
                  options={convertAssigneeOptions}
                  value={selectedAssigneeId}
                  onChange={(e) => setSelectedAssigneeId(e.target.value)}
                  placeholder={t("common.pleaseSelect")}
                  disabled={convertAssigneeLoading || convertSaving}
                />
                {convertAssigneeLoading && (
                  <LoadingBlock size="sm" />
                )}
                {!convertAssigneeLoading && convertAssigneeOptions.length === 0 && (
                  <p className="comp-field__hint comp-field__hint--error" role="alert">
                    {convertAssigneeError ?? t("inbox.convertNoAssignee")}
                  </p>
                )}
                {convertError && (
                  <p className="comp-field__hint comp-field__hint--error" role="alert">{convertError}</p>
                )}
              </div>
            }
            confirmLabel={t("inbox.convertConfirm")}
            cancelLabel={t("common.close")}
            confirmDisabled={
              convertAssigneeLoading || convertSaving
              || convertAssigneeOptions.length === 0 || !selectedAssigneeId
            }
            onConfirm={() => {
              const assignedToUserId = Number(selectedAssigneeId);
              if (!assignedToUserId) return;
              handleConfirmConvert(assignedToUserId);
            }}
            onCancel={handleCancelConvert}
          />
        </div>
      ) : (
        <div className="right-panel-empty">
          <LoadingBlock />
        </div>
      )}
    </aside>
  );
}

// ---------------------------------------------------------------------------
// ADR-110: Fixed Action Bar with "…" overflow
// ---------------------------------------------------------------------------

const INVOICE_PRIMARY_STATUSES: readonly string[] = [
  "negotiating", "follow_up_short", "follow_up_long", "existing_customer",
];

export function ActionBar({
  status, registrationCompleted, leadId, onConvertLead, onCreateInvoice, canMerge, onMerge, onInsertLink,
}: {
  status: string;
  /** ADR-1091: その人の会社に既定の請求先がある（backend の判定をそのまま使う） */
  registrationCompleted: boolean;
  leadId: number;
  onConvertLead: () => void;
  onCreateInvoice: () => void;
  canMerge: boolean;
  onMerge: () => void;
  onInsertLink: (leadId: number, type: RegistrationLinkType, url: string) => RegistrationLinkInsertResult;
}) {
  const { t } = useTranslation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [regLink, setRegLink] = useState<string | null>(null);
  // 送れない会話なのでリンクだけを出した。注意書きはリンクと一緒に残す（design.md §13）
  const [linkBlocked, setLinkBlocked] = useState(false);
  const [regLinkLoading, setRegLinkLoading] = useState(false);
  const barRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const handler = (e: MouseEvent) => {
      if (barRef.current && !barRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [menuOpen]);

  // 会話を切り替えると key でこの部品は消える。消えたあとに前の人の結果を画面へ出さない。
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);

  const generateLink = async (type: RegistrationLinkType) => {
    setRegLinkLoading(true);
    setRegLink(null);
    setLinkBlocked(false);
    try {
      const res = await api.post("/registration-tokens", { lead_id: leadId, type }) as { registration_url: string };
      if (!mountedRef.current) return;
      const result = onInsertLink(leadId, type, res.registration_url);
      if (result === "inserted") {
        setMenuOpen(false);
        toast.success(t("registration.linkInserted"));
      } else {
        // 返信欄に入れられない時は、リンクとコピーを出す。待つ間にメニューが閉じていても見えるように開く
        setRegLink(res.registration_url);
        setMenuOpen(true);
        if (result === "cannot_send") {
          // 理由が無いと故障に見える。消える知らせでなく、押した場所の下に残す（design.md §13）
          setLinkBlocked(true);
        } else {
          toast.info(t("registration.linkReady"));
        }
      }
    } catch {
      if (mountedRef.current) toast.error(t("registration.linkCreateFailed"));
    } finally {
      if (mountedRef.current) setRegLinkLoading(false);
    }
  };

  // ADR-1091: 帯はすべての段階で出す。大きいボタンは段階で決める（lost・out_of_scope は出さない）
  let primaryLabel: string | null = null;
  let primaryOnClick: (() => void) | null = null;
  if (status === "lead") { primaryLabel = t("inbox.actionConvert"); primaryOnClick = onConvertLead; }
  else if (INVOICE_PRIMARY_STATUSES.includes(status)) { primaryLabel = t("inbox.actionCreateInvoice"); primaryOnClick = onCreateInvoice; }

  return (
    <div className="karte-action-bar" ref={barRef} data-testid="karte-action-bar">
      {primaryLabel && primaryOnClick && (
        <button type="button" className="karte-action-primary" data-testid="karte-action-primary" onClick={primaryOnClick}>
          {primaryLabel}
        </button>
      )}
      <button
        type="button"
        className="karte-action-overflow"
        data-testid="karte-action-overflow"
        aria-label={t("inbox.moreActions")}
        aria-expanded={menuOpen}
        onClick={() => setMenuOpen((prev) => !prev)}
      >
        ⋯
      </button>
      {menuOpen && (
        <div className="karte-overflow-menu" role="menu">
          {/* ADR-127 E-2 / ADR-1091: 登録がまだなら登録フォームのリンクだけ。済んだ人には出さず、元のデータに足すリンクだけ */}
          {!registrationCompleted && (
            <button
              type="button"
              role="menuitem"
              className="karte-overflow-item"
              disabled={regLinkLoading}
              onClick={() => generateLink("register")}
            >
              {t("registration.generateLink")}
            </button>
          )}
          {registrationCompleted && (
            <>
              <button
                type="button"
                role="menuitem"
                className="karte-overflow-item"
                disabled={regLinkLoading}
                onClick={() => generateLink("add_address")}
              >
                {t("registration.generateAddressLink")}
              </button>
              <button
                type="button"
                role="menuitem"
                className="karte-overflow-item"
                disabled={regLinkLoading}
                onClick={() => generateLink("change_billing")}
              >
                {t("registration.generateChangeBillingLink")}
              </button>
            </>
          )}
          {regLink && (
            <div className="karte-overflow-link">
              {linkBlocked && (
                <div className="karte-overflow-link__note">
                  <Callout variant="warning" title={t("registration.linkNotInserted")} />
                </div>
              )}
              <a className="karte-overflow-link__url" href={regLink} target="_blank" rel="noopener noreferrer">{regLink}</a>
              <Button variant="secondary" size="sm"
                type="button"


                onClick={() => { navigator.clipboard.writeText(regLink); }}
              >
                {t("registration.copyLink")}
              </Button>
            </div>
          )}
          {/* ADR-1049: 一覧の統合と同じ条件（leads.delete 権限 かつ status=lead） */}
          {canMerge && status === "lead" && (
            <button
              type="button"
              role="menuitem"
              className="karte-overflow-item"
              data-testid="karte-menu-merge"
              onClick={() => { setMenuOpen(false); onMerge(); }}
            >
              {t("mergeLead.menuLabel")}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tab content — ADR-110 restructured sections
// ---------------------------------------------------------------------------

export function KarteTabContent({
  tab, leadDetail, cardForm, handleCardFieldChange, handleCardFieldBlur, guildId,
}: {
  tab: KarteTabKey;
  leadDetail: LeadDetail;
  cardForm: CardForm;
  handleCardFieldChange: (field: keyof LeadDetail, value: unknown) => void;
  handleCardFieldBlur: () => void;
  guildId: string | null;
}) {
  const { t } = useTranslation();
  const { hasPermission } = usePermissions();

  // === CONTACT TAB ===
  if (tab === "contact") {
    return (
      <div className="right-panel-section">
        {leadDetail.discord_guild_channel_id && guildId ? (
          <div className="right-panel-row">
            <span className="right-panel-label">{t("leads.discordTicketChannel")}</span>
            <a
              href={`https://discord.com/channels/${guildId}/${leadDetail.discord_guild_channel_id}`}
              target="_blank"
              rel="noopener noreferrer"
              className="right-panel-field text-token-accent underline truncate"
            >
              {t("leads.openDiscordChannel")}
            </a>
          </div>
        ) : leadDetail.discord_guild_channel_id ? (
          <div className="right-panel-row">
            <span className="right-panel-label">{t("leads.discordTicketChannel")}</span>
            <TextFieldControl variant="karte" type="text"
              value={leadDetail.discord_guild_channel_id} readOnly tabIndex={-1} />
          </div>
        ) : null}

        <div className="right-panel-row">
          <span className="right-panel-label">{t("leads.email")}</span>
          <TextFieldControl variant="karte" type="email"
            value={cardForm.email ?? ""}
            onChange={(e) => handleCardFieldChange("email", e.target.value)}
            onBlur={handleCardFieldBlur} placeholder={t("inbox.emptyField")} />
        </div>
        <div className="right-panel-row">
          <span className="right-panel-label">{t("leads.phone")}</span>
          <TextFieldControl variant="karte" type="tel"
            value={cardForm.phone ?? ""}
            onChange={(e) => handleCardFieldChange("phone", e.target.value)}
            onBlur={handleCardFieldBlur} placeholder={t("inbox.emptyField")} />
        </div>

        {/* Meta channels: "Not linked" badge */}
        <div className="right-panel-row">
          <span className="right-panel-label">{t("inbox.metaChannelLabel")}</span>
          <span className="right-panel-value karte-meta-badge">
            {t("inbox.metaChannelBadge")}
          </span>
        </div>

        {/* Discord user ID (read-only) */}
        {leadDetail.discord_user_id && (
          <div className="right-panel-row">
            <span className="right-panel-label">{t("leads.discordUserId")}</span>
            <TextFieldControl variant="karte" type="text" value={leadDetail.discord_user_id}
              readOnly tabIndex={-1} />
          </div>
        )}
        {/* ADR-091 KPI5: Channel invite button */}
        {hasPermission("leads.discord_invite") && leadDetail.discord_guild_channel_id &&
          (leadDetail.estimated_scale === "Small" || leadDetail.estimated_scale === "Large") && (
          <ChannelInviteButton leadId={leadDetail.id} />
        )}
        {/* ADR-091 KPI6: Discord remove buttons */}
        {leadDetail.discord_user_id && (hasPermission("leads.discord_remove_channel") || hasPermission("leads.discord_kick") || hasPermission("leads.discord_ban")) && (
          <DiscordRemoveButtons leadId={leadDetail.id} hasChannel={!!leadDetail.discord_guild_channel_id} canRemove={hasPermission("leads.discord_remove_channel")} canKick={hasPermission("leads.discord_kick")} canBan={hasPermission("leads.discord_ban")} />
        )}
        {/* ADR-091 KPI7: Role sync status */}
        {leadDetail.discord_user_id && (
          <RoleSyncStatusRow
            leadId={leadDetail.id}
            status={leadDetail.discord_role_sync_status}
            syncAt={leadDetail.discord_role_sync_at}
            canResync={hasPermission("leads.discord_resync")}
          />
        )}
      </div>
    );
  }

  // === COMPANY / DEAL TAB — ADR-1089: 段階ごとの置き場所は karteLayout.ts（正本・ここに一覧を書かない） ===
  const visibleFields = getKarteLayout(leadDetail.status).fields[tab] ?? [];
  const competitorValue = cardForm.competitor_check === true
    ? "true"
    : cardForm.competitor_check === false
      ? "false"
      : "";

  const renderHeading = (key: KarteSectionKey) => {
    switch (key) {
      case "basic":
        return <div className="right-panel-group-heading" data-testid="karte-section-basic-heading">{t("inbox.sectionBasic")}</div>;
      case "dealProfile":
        return <div className="right-panel-group-heading" data-testid="karte-section-deal-profile-heading">{t("inbox.sectionDealProfile")}</div>;
      case "nextAction":
        return <div className="right-panel-group-heading" data-testid="karte-section-next-action-heading">{t("inbox.sectionNextAction")}</div>;
      case "analysis":
        return <div className="right-panel-group-heading" data-testid="karte-section-analysis-heading">{t("inbox.sectionAnalysis")}</div>;
      case "scale":
        return <div className="right-panel-group-heading" data-testid="karte-section-scale-heading">{t("inbox.sectionScale")}</div>;
      case "memo":
        return <div className="right-panel-group-heading" data-testid="karte-section-memo-heading">{t("inbox.sectionMemo")}</div>;
      case "performance":
        return (
          <div className="right-panel-group-heading karte-section-ro-heading" data-testid="karte-section-ro-heading">
            <span data-testid="karte-lock-icon"><ACCOUNT_ICONS.security size={ICON.sm} aria-hidden="true" className="karte-lock-icon" /></span>
            {t("inbox.sectionPerformance")}
          </div>
        );
      case "handover":
        return <div className="right-panel-group-heading" data-testid="karte-section-handover-heading">{t("inbox.sectionHandover")}</div>;
    }
  };

  const renderField = (key: KarteFieldKey) => {
    switch (key) {
      case "nickname":
        return (
          <div className="right-panel-row" data-testid="karte-field-nickname">
            <span className="right-panel-label">{t("leads.nickname")}</span>
            <TextFieldControl variant="karte" type="text" value={cardForm.nickname ?? ""}
              onChange={(e) => handleCardFieldChange("nickname", e.target.value)} onBlur={handleCardFieldBlur}
              placeholder={t("inbox.emptyField")} />
          </div>
        );
      case "country":
        return (
          <div className="right-panel-row" data-testid="karte-field-country">
            <span className="right-panel-label">{t("leads.country")}</span>
            <TextFieldControl variant="karte" type="text" value={cardForm.country ?? ""}
              onChange={(e) => handleCardFieldChange("country", e.target.value)} onBlur={handleCardFieldBlur}
              placeholder={t("inbox.emptyField")} />
          </div>
        );
      case "customer_type":
        return (
          <div className="right-panel-row" data-testid="karte-field-customer_type">
            <span className="right-panel-label">{t("leads.customerType")}</span>
            <SelectControl variant="karte" fullWidth value={cardForm.customer_type ?? ""}
              onChange={(e) => handleCardFieldChange("customer_type", e.target.value || null)} onBlur={handleCardFieldBlur}>
              <option value="">—</option>
              <option value="信頼重視">{t("leads.customerType_trust")}</option>
              <option value="価格重視">{t("leads.customerType_price")}</option>
            </SelectControl>
          </div>
        );
      case "target_titles":
        return (
          <div className="right-panel-row" data-testid="karte-field-target_titles">
            <span className="right-panel-label">{t("leads.targetTitles")}</span>
            <TextFieldControl variant="karte" type="text" value={cardForm.target_titles ?? ""}
              onChange={(e) => handleCardFieldChange("target_titles", e.target.value)}
              onBlur={handleCardFieldBlur} placeholder={t("leads.targetTitlesPlaceholder")} />
          </div>
        );
      case "sales_form":
        return (
          <div className="right-panel-row right-panel-row--multiselect" data-testid="karte-field-sales_form">
            <span className="right-panel-label">{t("leads.salesForm")}</span>
            <SalesFormMultiSelect
              options={leadDetail.sales_form_options ?? []}
              value={cardForm.sales_form_selections ?? []}
              onChange={(selections) => handleCardFieldChange("sales_form_selections", selections)}
              onBlur={handleCardFieldBlur}
            />
          </div>
        );
      case "next_action":
        return (
          <>
            <div className="right-panel-memo-label" data-testid="karte-field-next_action">{t("leads.nextAction")}</div>
            <TextareaControl variant="karte" rows={3} value={cardForm.next_action ?? ""}
              onChange={(e) => handleCardFieldChange("next_action", e.target.value)}
              onBlur={handleCardFieldBlur} placeholder={t("inbox.emptyField")} />
            <div className="right-panel-row" data-testid="karte-field-next_action_date">
              <span className="right-panel-label">{t("leads.nextActionDate")}</span>
              <TextFieldControl
                variant="karte"
                className={!cardForm.next_action_date ? "karte-field-empty" : undefined}
                type="date" value={cardForm.next_action_date ?? ""}
                onChange={(e) => handleCardFieldChange("next_action_date", e.target.value || null)} onBlur={handleCardFieldBlur} />
            </div>
          </>
        );
      case "response_speed":
        return (
          <div className="right-panel-row" data-testid="karte-field-response_speed">
            <span className="right-panel-label">{t("leads.responseSpeed")}</span>
            <SelectControl variant="karte" fullWidth value={cardForm.response_speed ?? ""}
              onChange={(e) => handleCardFieldChange("response_speed", e.target.value || null)} onBlur={handleCardFieldBlur}>
              <option value="">—</option>
              <option value="24h以内">{t("leads.responseSpeed_24h")}</option>
              <option value="3日以内">{t("leads.responseSpeed_3days")}</option>
              <option value="3日超">{t("leads.responseSpeed_over3days")}</option>
            </SelectControl>
          </div>
        );
      case "temperature":
        return (
          <div className="right-panel-row" data-testid="karte-field-temperature">
            <span className="right-panel-label">{t("leads.temperature")}</span>
            <SelectControl variant="karte" fullWidth value={cardForm.temperature ?? ""}
              onChange={(e) => handleCardFieldChange("temperature", e.target.value || null)} onBlur={handleCardFieldBlur}>
              <option value="">—</option>
              <option value="Hot">{t("leads.temperature_hot")}</option>
              <option value="Warm">{t("leads.temperature_warm")}</option>
              <option value="Cold">{t("leads.temperature_cold")}</option>
            </SelectControl>
          </div>
        );
      case "challenge":
        return (
          <>
            <div className="right-panel-memo-label" data-testid="karte-field-challenge">{t("leads.challenge")}</div>
            <TextareaControl variant="karte" rows={3} value={cardForm.challenge ?? ""}
              onChange={(e) => handleCardFieldChange("challenge", e.target.value)}
              onBlur={handleCardFieldBlur} placeholder={t("inbox.emptyField")} />
          </>
        );
      case "competitor_check":
        return (
          <div className="right-panel-row" data-testid="karte-field-competitor_check">
            <span className="right-panel-label">{t("leads.competitorCheck")}</span>
            <SelectControl variant="karte" fullWidth value={competitorValue}
              onChange={(e) => {
                const v = e.target.value;
                handleCardFieldChange("competitor_check", v === "" ? null : v === "true");
                setTimeout(handleCardFieldBlur, 0);
              }}>
              <option value="">—</option>
              <option value="false">{t("leads.competitorUnconfirmed")}</option>
              <option value="true">{t("leads.competitorFound")}</option>
            </SelectControl>
          </div>
        );
      case "estimated_scale":
        return (
          <div className="right-panel-row" data-testid="karte-field-estimated_scale">
            <span className="right-panel-label">{t("leads.estimatedScale")}</span>
            <SelectControl variant="karte" fullWidth value={cardForm.estimated_scale ?? ""}
              onChange={(e) => handleCardFieldChange("estimated_scale", e.target.value || null)} onBlur={handleCardFieldBlur}>
              <option value="">—</option>
              <option value="Small">{t("leads.estimatedScale_small")}</option>
              <option value="Medium">{t("leads.estimatedScale_medium")}</option>
              <option value="Large">{t("leads.estimatedScale_large")}</option>
            </SelectControl>
          </div>
        );
      case "amounts":
        return (
          <>
            <div className="right-panel-row" data-testid="karte-field-monthly_forecast">
              <span className="right-panel-label">{t("leads.monthlyForecast")}</span>
              <TextFieldControl variant="karte" type="number" min="0" value={cardForm.monthly_forecast ?? ""}
                onChange={(e) => handleCardFieldChange("monthly_forecast", e.target.value || null)} onBlur={handleCardFieldBlur}
                placeholder={t("inbox.emptyField")} />
            </div>
            <div className="right-panel-row" data-testid="karte-field-per_order_amount">
              <span className="right-panel-label">{t("leads.perOrderAmount")}</span>
              <TextFieldControl variant="karte" type="number" min="0" value={cardForm.per_order_amount ?? ""}
                onChange={(e) => handleCardFieldChange("per_order_amount", e.target.value || null)} onBlur={handleCardFieldBlur}
                placeholder={t("inbox.emptyField")} />
            </div>
            <div className="right-panel-row" data-testid="karte-field-monthly_frequency">
              <span className="right-panel-label">{t("leads.monthlyFrequency")}</span>
              <TextFieldControl variant="karte" type="number" min="0" value={cardForm.monthly_frequency ?? ""}
                onChange={(e) => handleCardFieldChange("monthly_frequency", e.target.value || null)} onBlur={handleCardFieldBlur}
                placeholder={t("inbox.emptyField")} />
            </div>
          </>
        );
      case "meeting_memo":
        return (
          <>
            <div className="right-panel-memo-label" data-testid="karte-field-meeting_memo">{t("leads.meetingMemo")}</div>
            <TextareaControl variant="karte" rows={3} value={cardForm.meeting_memo ?? ""}
              onChange={(e) => handleCardFieldChange("meeting_memo", e.target.value)}
              onBlur={handleCardFieldBlur} placeholder={t("inbox.emptyField")} />
          </>
        );
      case "performance":
        return <PerformanceSummary leadId={leadDetail.id} />;
      case "cs_memo":
        return (
          <>
            <div className="right-panel-memo-label" data-testid="karte-field-cs_memo">{t("inbox.csRelationMemo")}</div>
            <TextareaControl variant="karte" rows={3} value={cardForm.cs_memo ?? ""}
              onChange={(e) => handleCardFieldChange("cs_memo", e.target.value)}
              onBlur={handleCardFieldBlur} placeholder={t("inbox.emptyField")} />
          </>
        );
    }
  };

  return (
    <div className="right-panel-section">
      {KARTE_SECTIONS.map((section) => {
        const fields = section.fields.filter((f) => visibleFields.includes(f));
        if (fields.length === 0) return null;
        return (
          <Fragment key={section.key}>
            {renderHeading(section.key)}
            {fields.map((f) => <Fragment key={f}>{renderField(f)}</Fragment>)}
          </Fragment>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------
// ADR-110/136: Performance Summary — read-only, 3 rows with order + message data
// 取引額は v_company_stats 経由（ADR-136）。クライアント側集計は撤去済み。
// ---------------------------------------------------------------------------

interface LeadStats {
  total_deal_amount: number;
  paid_invoice_count: number;
  last_paid_at: string | null;
  conversation_count: number;
  last_conversation_at: string | null;
}

function PerformanceSummary({ leadId }: { leadId: number }) {
  const { t } = useTranslation();
  const [totalRevenue, setTotalRevenue] = useState<number | null>(null);
  const [orderCount, setOrderCount] = useState<number | null>(null);
  const [lastOrderDate, setLastOrderDate] = useState<string | null>(null);
  const [messageCount, setMessageCount] = useState<number | null>(null);
  const [lastMessageDate, setLastMessageDate] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);

    const fetchData = async () => {
      // Fetch messages count + last message date
      try {
        const msgData = await api.get<{ messages: Array<{ created_at: string }> }>(
          `/leads/${leadId}/messages?limit=500`
        );
        if (!cancelled) {
          const msgs = msgData.messages ?? [];
          setMessageCount(msgs.length);
          setLastMessageDate(msgs.length > 0 ? (msgs[msgs.length - 1].created_at ?? null) : null);
        }
      } catch {
        if (!cancelled) { setMessageCount(0); setLastMessageDate(null); }
      }

      // Fetch v_company_stats 由来の取引実績（ADR-136）
      try {
        const stats = await api.get<LeadStats>(`/leads/${leadId}/stats`);
        if (!cancelled) {
          if (stats.paid_invoice_count > 0) {
            setTotalRevenue(Number(stats.total_deal_amount));
            setOrderCount(stats.paid_invoice_count);
            setLastOrderDate(stats.last_paid_at);
          } else {
            setTotalRevenue(null);
            setOrderCount(0);
            setLastOrderDate(null);
          }
        }
      } catch {
        if (!cancelled) { setTotalRevenue(null); setOrderCount(0); setLastOrderDate(null); }
      }

      if (!cancelled) setLoading(false);
    };

    fetchData();
    return () => { cancelled = true; };
  }, [leadId]);

  if (loading) {
    return (
      <div className="karte-performance-section" data-testid="karte-performance-section">
        <div className="right-panel-row">
          <LoadingBlock size="sm" inline />
        </div>
      </div>
    );
  }

  const lastOrderDisplay = (() => {
    if (!orderCount) return "—";
    const dateStr = lastOrderDate ? lastOrderDate.replace(" ", "T").split("T")[0] : "—";
    return `${orderCount}${t("inbox.orderCountSuffix")}・${dateStr}`;
  })();

  const lastMsgDisplay = (() => {
    if (!messageCount) return "—";
    return `${messageCount}${t("inbox.conversationCountSuffix")}・${elapsedLabel(lastMessageDate, t)}`;
  })();

  return (
    <div className="karte-performance-section" data-testid="karte-performance-section">
      {/* 取引額累計 */}
      <div className="karte-ro-row" data-testid="karte-ro-row">
        <span className="right-panel-label">{t("inbox.performanceTotalRevenue")}</span>
        <span className="right-panel-value karte-ro-value">
          {totalRevenue != null ? `¥${totalRevenue.toLocaleString()}` : t("inbox.performanceNoHistory")}
        </span>
      </div>
      {/* 取引回数・最終取引日 */}
      <div className="karte-ro-row" data-testid="karte-ro-row">
        <span className="right-panel-label">{t("inbox.performanceOrderCount")}</span>
        <span className={`right-panel-value${!orderCount ? " karte-ro-muted" : " karte-ro-value"}`}>
          {lastOrderDisplay}
        </span>
      </div>
      {/* 会話数・最終会話 */}
      <div className="karte-ro-row" data-testid="karte-ro-row">
        <span className="right-panel-label">{t("inbox.performanceConversationCount")}</span>
        <span className={`right-panel-value${!messageCount ? " karte-ro-muted" : " karte-ro-value"}`}>
          {lastMsgDisplay}
        </span>
      </div>
    </div>
  );
}

/** ADR-091 KPI5: Channel invite button */
function ChannelInviteButton({ leadId }: { leadId: number }) {
  const { t } = useTranslation();
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  const handleSend = async () => {
    setSending(true);
    setError("");
    setSent(false);
    try {
      await api.post(`/discord/channel-invite/${leadId}`, {});
      setSent(true);
      setTimeout(() => setSent(false), 4000);
    } catch {
      setError(t("leads.channelInviteError"));
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="right-panel-row">
      <span className="right-panel-label">{t("leads.channelInvite")}</span>
      <div className="flex flex-col gap-1">
        <Button loading={sending} variant="secondary" size="md"
          onClick={handleSend}
          disabled={sending}

        >
          {t("leads.channelInviteSend")}
        </Button>
        {sent && <span className="text-xs text-green-600">{t("leads.channelInviteSent")}</span>}
        {error && <span className="text-xs text-red-500">{error}</span>}
      </div>
    </div>
  );
}

/** ADR-091 KPI7: Role sync status + manual resync button */
function RoleSyncStatusRow({
  leadId, status, syncAt, canResync,
}: { leadId: number; status: string | null; syncAt: string | null; canResync: boolean }) {
  const { t } = useTranslation();
  const [syncing, setSyncing] = useState(false);
  const [triggered, setTriggered] = useState(false);
  const [error, setError] = useState("");

  const handleResync = async () => {
    setSyncing(true);
    setError("");
    setTriggered(false);
    try {
      await api.post(`/discord/sync-role/${leadId}`, {});
      setTriggered(true);
      setTimeout(() => setTriggered(false), 5000);
    } catch {
      setError(t("leads.discordRoleSyncError"));
    } finally {
      setSyncing(false);
    }
  };

  const badgeClass = status === "success"
    ? "text-xs text-green-600"
    : status === "failed"
      ? "text-xs text-red-500"
      : "text-xs text-token-muted";

  return (
    <div className="right-panel-row">
      <span className="right-panel-label">{t("leads.discordRoleSyncStatus")}</span>
      <div className="flex flex-col gap-1">
        <span className={badgeClass}>
          {status ? t(`leads.discordRoleSyncStatus_${status}`) : "—"}
          {syncAt && (
            <span className="text-token-muted ml-1">
              ({new Date(syncAt.replace(" ", "T")).toLocaleString("ja-JP", {
                month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
              })})
            </span>
          )}
        </span>
        {canResync && (
          <Button loading={syncing} variant="secondary" size="md"
            onClick={handleResync}
            disabled={syncing}

          >
            {t("leads.discordRoleResync")}
          </Button>
        )}
        {triggered && <span className="text-xs text-green-600">{t("leads.discordRoleSyncTriggered")}</span>}
        {error && <span className="text-xs text-red-500">{error}</span>}
      </div>
    </div>
  );
}

/** ADR-091 KPI6: Discord channel remove / Kick / BAN buttons */
function DiscordRemoveButtons({ leadId, hasChannel, canRemove, canKick, canBan }: { leadId: number; hasChannel: boolean; canRemove: boolean; canKick: boolean; canBan: boolean }) {
  const { t } = useTranslation();
  const [loading, setLoading] = useState<string | null>(null);
  const [done, setDone] = useState("");
  const [error, setError] = useState("");

  const handleAction = async (action: "remove-from-channel" | "kick" | "ban") => {
    if (!window.confirm(t(`leads.discordRemoveConfirm.${action}`))) return;
    setLoading(action);
    setError("");
    setDone("");
    try {
      await api.post(`/discord/${action}/${leadId}`, {});
      setDone(t(`leads.discordRemoveDone.${action}`));
      setTimeout(() => setDone(""), 5000);
    } catch {
      setError(t("leads.discordRemoveError"));
    } finally {
      setLoading(null);
    }
  };

  return (
    <div className="right-panel-row">
      <span className="right-panel-label">{t("leads.discordRemove")}</span>
      <div className="flex flex-col gap-1">
        <div className="flex gap-1 flex-wrap">
          {hasChannel && canRemove && (
            <Button loading={loading === "remove-from-channel"} variant="secondary" size="md"
              onClick={() => handleAction("remove-from-channel")}
              disabled={loading !== null}

            >
              {t("leads.discordRemoveFromChannel")}
            </Button>
          )}
          {canKick && (
            <Button loading={loading === "kick"} variant="secondary" size="md"
              onClick={() => handleAction("kick")}
              disabled={loading !== null}

            >
              {t("leads.discordKick")}
            </Button>
          )}
          {canBan && (
            <Button loading={loading === "ban"} variant="danger" size="md"
              onClick={() => handleAction("ban")}
              disabled={loading !== null}

            >
              {t("leads.discordBan")}
            </Button>
          )}
        </div>
        {done && <span className="text-xs text-green-600">{done}</span>}
        {error && <span className="text-xs text-red-500">{error}</span>}
      </div>
    </div>
  );
}
