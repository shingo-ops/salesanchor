import { useState, useEffect, useRef, useCallback, useId } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { INBOX_ACTION_ICONS, NAV_ICONS, PAGE_ICONS, SCHEDULE_SETTINGS_ICONS } from "../../constants/icons";
import { ICON } from "../../constants/iconSizes";
import { api } from "../../lib/api";
import type { Conversation, Message, MessagesResponse, TranslationMark } from "../../lib/messages";
import { translateMessage } from "../../lib/messages";
import { getTranslationErrorKey } from "./translationError";
import { OutboundTranslationPreview } from "./OutboundTranslationPreview";
import { TranslationFlaggedTerms } from "./TranslationFlaggedTerms";
import { formatAbsolute, getInitials, relativeTime } from "./inbox.types";
import type { LeadDetail } from "./inbox.types";
import { MessageReactionBadges } from "./MessageReactionBadges";
import { useLongPressReveal } from "./useLongPressReveal";
import { splitReactions } from "./reactionHeart";
import { HEART_REACTION_EMOJI } from "./reactionEmojiPresets";
import { Button } from "../../components/Button";
import { ChatBubble } from "../../components/ChatBubble";
import { ChatComposer } from "../../components/ChatComposer";
import { IconToggleButton } from "../../components/IconToggleButton";
import { Modal } from "../../components/Modal";
import { SelectControl } from "../../components/Select";
import { TextareaControl } from "../../components/Textarea";
import { usePermissions } from "../../hooks/usePermissions";
import { useUiPrefs } from "../../contexts/UiPrefsContext";
import { useIsMobile } from "../../hooks/useIsMobile";
import { useBodyScrollLock } from "../../hooks/useBodyScrollLock";
import { DISCORD_CONFIG_PERMISSION, getDiscordSendErrorGuide } from "./discordSendError";
import { toast } from "../../components/loading/Toast";
import { InboxThreadHeaderMobile } from "./InboxThreadHeaderMobile";
import { LoadingBlock } from "../../components/loading";

// 自社配信の署名付き添付住所（attachment-delivery 便・design.md §2-5）。
// backend/app/services/inbox_attachment_url.py の _SIGNED_PATH_PREFIX と対応。
const SELF_HOSTED_SIGNED_URL_PREFIX = "/api/v1/attachments/signed/";

/** 自社ディスク保管の添付（署名付き住所）かどうか。外部CDN画像と区別するために使う。
 *
 * 自社配信にも `onError` は付けるが、**その中で通信を一切してはいけない**
 * （docs/handoff/inbox-selfhosted-image-fallback/design.md 判断1）。
 * `handleAttachmentError` を呼ぶと CDN 取り直し口を叩き、DB の attachment_url を
 * Discord の一時 URL で上書きして表示不能を永続化する（独立審査の指摘 H1）。
 * この「呼ばないこと」は InboxMessageThread.attachmentSigned.test.tsx の #2 が守っている。 */
function isSelfHostedSignedUrl(url: string): boolean {
  return url.startsWith(SELF_HOSTED_SIGNED_URL_PREFIX);
}

interface Props {
  selectedLeadId: number | null;
  selectedConversation: Conversation | null;
  leadDetail: LeadDetail | null;
  messagesData: MessagesResponse | null;
  msgLoading: boolean;
  msgError: string | null;
  avatarErrors: Set<number>;
  handleAvatarError: (id: number) => void;
  handleMarkUnread: (targetLeadId?: number) => Promise<void>;
  handleExclude: (targetLeadId?: number) => Promise<void>;
  handleRestore: (targetLeadId?: number) => Promise<void>;
  handleDeleteLead: (targetLeadId?: number) => Promise<void>;
  showKartePanel: boolean;
  openKartePanel: () => void;
  closeKartePanel: () => void;
  inboxSettings: { showRightPanel: boolean };
  messageListRef: React.RefObject<HTMLDivElement>;
  draft: string;
  setDraft: (v: string) => void;
  sending: boolean;
  sendError: string | null;
  sendErrorReason: string;
  sendErrorCode: number | null;
  sendDisabled: boolean;
  canSend: boolean;
  discordChannelMissing: boolean;
  trimmedDraft: string;
  submitSend: (opts?: { draftId?: number }) => void;
  retrySend: () => void;
  handleKeyDown: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  attachedFile: File | null;
  setAttachedFile: (f: File | null) => void;
  clearAttachment: () => void;
  /** ADR-142: 送信ガード Phase A */
  recipientLanguageSetting: "auto" | "ja" | "en";
  setRecipientLanguage: (v: "auto" | "ja" | "en") => void;
  /** Discord リアクション送信 */
  sendReaction: (messageId: number, emojiName: string, emojiId?: string) => Promise<void>;
  /** Discord リアクション取り消し */
  deleteReaction: (messageId: number, emojiName: string, emojiId?: string) => Promise<void>;
  /** 送信前の確認画面が開いているかを知らせる（useInboxState の setOutboundConfirmOpen をそのまま渡す） */
  onOutboundConfirmOpenChange: (open: boolean) => void;
  /**
   * 一覧へ戻る（スマホの1画面1ページ用）。useInboxState の backToList をそのまま渡す。
   * PC・タブレットでは一覧が常に見えているのでボタン自体を出さない。
   */
  onBackToList: () => void;
  /**
   * 受信箱の設定モーダルを開く（useInboxState の setShowSettings をそのまま渡す）。
   * 第6便: スマホの会話ヘッダーの「…」メニューから開けるようにするため追加。
   * PC・タブレットの見た目・配線には使わない（InboxPage.tsx の headerActionsContent が別経路で開く）。
   */
  onOpenSettings: () => void;
}

/** 吹き出しの下に出す物。fromSource は訳でなく「送る前に書いた文」 */
interface ShownTranslation {
  text: string;
  fromSource: boolean;
  edited: boolean;
  /** AI の訳の印。「送る前に書いた文」には付けない */
  mark?: TranslationMark;
}

/** 隠した覚えの鍵。message_id の無い送信文は行の id で覚える */
const hideKey = (msg: Message): string => msg.message_id ?? `row:${msg.id}`;

/** Per-message translation state. */
interface TranslationState {
  text: string | null;
  loading: boolean;
  error: string | null;
  mark?: TranslationMark;
}

export function InboxMessageThread({
  onBackToList, onOpenSettings,
  selectedLeadId, selectedConversation, leadDetail, messagesData, msgLoading, msgError,
  avatarErrors, handleAvatarError,
  handleMarkUnread, handleExclude, handleRestore, handleDeleteLead,
  showKartePanel, openKartePanel, closeKartePanel, inboxSettings,
  messageListRef,
  draft, setDraft, sending, sendError, sendErrorReason, sendErrorCode, sendDisabled, canSend, discordChannelMissing,
  trimmedDraft, submitSend, retrySend, handleKeyDown,
  attachedFile, setAttachedFile, clearAttachment,
  recipientLanguageSetting, setRecipientLanguage,
  sendReaction, deleteReaction, onOutboundConfirmOpenChange,
}: Props) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const { hasPermission } = usePermissions();
  const { messageDisplay } = useUiPrefs();
  // 第6便: スマホでは会話ヘッダーを別ファイル（InboxThreadHeaderMobile）に出す。
  // PC・タブレットの JSX（下の <header className="inbox-center-header"> 以下）は変更しない。
  const isMobile = useIsMobile();
  // ADR-159: Discord 担当者名義送信の失敗は、文言＋行動ボタン（CTA）で案内する
  const discordGuide = getDiscordSendErrorGuide(sendErrorReason, hasPermission(DISCORD_CONFIG_PERMISSION));
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  // 画像添付（ファイル選択 UI）
  const fileInputRef = useRef<HTMLInputElement>(null);
  // 添付後に入力欄へフォーカスを戻すための参照。
  // クリップボタンにフォーカスが残ると Enter がボタン押下になり、
  // ファイル選択が再度開く（2026-09-04 に実測）。
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputId = useId();
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  const handleAttachClick = useCallback(() => {
    fileInputRef.current?.click();
  }, []);

  const handleFileChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setPreviewUrl((prev) => { if (prev) URL.revokeObjectURL(prev); return URL.createObjectURL(file); });
    setAttachedFile(file);
    e.target.value = "";
    textareaRef.current?.focus();
  }, [setAttachedFile]);

  // ドラッグ&ドロップでの画像添付（PO決定 2026-09-04）。
  // スレッド全体を対象にし、ドラッグ中はオーバーレイを出す。
  // 画像以外のファイルは無視する。
  const [dragActive, setDragActive] = useState(false);
  const dragCounterRef = useRef(0);

  const acceptDroppedFile = useCallback((file: File) => {
    if (!file.type.startsWith("image/")) return;
    setPreviewUrl((prev) => { if (prev) URL.revokeObjectURL(prev); return URL.createObjectURL(file); });
    setAttachedFile(file);
    textareaRef.current?.focus();
  }, [setAttachedFile]);

  const handleDragEnter = useCallback((e: React.DragEvent<HTMLElement>) => {
    if (!e.dataTransfer.types.includes("Files")) return;
    e.preventDefault();
    dragCounterRef.current += 1;
    setDragActive(true);
  }, []);

  const handleDragOver = useCallback((e: React.DragEvent<HTMLElement>) => {
    if (!e.dataTransfer.types.includes("Files")) return;
    e.preventDefault();
  }, []);

  // dragleave は子要素をまたぐたびに発火するため、
  // 出入りを数えて 0 になったときだけオーバーレイを消す。
  const handleDragLeave = useCallback((e: React.DragEvent<HTMLElement>) => {
    e.preventDefault();
    dragCounterRef.current = Math.max(0, dragCounterRef.current - 1);
    if (dragCounterRef.current === 0) {
      setDragActive(false);
    }
  }, []);

  const handleDrop = useCallback((e: React.DragEvent<HTMLElement>) => {
    e.preventDefault();
    dragCounterRef.current = 0;
    setDragActive(false);
    const file = e.dataTransfer.files?.[0];
    if (file) acceptDroppedFile(file);
  }, [acceptDroppedFile]);

  const handleClearAttachment = useCallback(() => {
    setPreviewUrl((prev) => { if (prev) URL.revokeObjectURL(prev); return null; });
    clearAttachment();
  }, [clearAttachment]);

  // 送信後に attachedFile が消えたらプレビューも消す。
  // clearAttachment は useInboxState 側で attachedFile のみを消すため、
  // ここで previewUrl を追従させる（2026-09-04 に残留を実測）。
  useEffect(() => {
    if (attachedFile === null) {
      setPreviewUrl((prev) => { if (prev) URL.revokeObjectURL(prev); return null; });
    }
  }, [attachedFile]);

  // 会話切り替えで添付プレビューをリセット
  useEffect(() => {
    setPreviewUrl((prev) => { if (prev) URL.revokeObjectURL(prev); return null; });
  }, [selectedLeadId]);

  // Translation state: keyed by message_id
  const [translations, setTranslations] = useState<Record<string, TranslationState>>({});
  // ボタンで訳を隠した文（hideKey）。読み直しでは消さない
  const [hiddenTranslations, setHiddenTranslations] = useState<Set<string>>(new Set());

  // 受信画像 URL 再取得（CDN 期限切れ対応）
  const [resolvedUrl, setResolvedUrl] = useState<Record<number, string>>({});
  const retriedRef = useRef<Set<number>>(new Set());
  // 自社配信（署名付き住所）の読み込み失敗を覚える（継続 E4・design.md §2 判断2）。
  // state にする理由: 通信を一切しないので setResolvedUrl の再描画に相乗りできない。
  // 鍵を住所の文字列にする理由: 署名付き住所は時間で切り替わるため、住所が変われば
  // 自動的にもう一度読みに行く（メッセージ番号を鍵にすると永久に代替表示のままになる）。
  const [selfHostedImageFailed, setSelfHostedImageFailed] = useState<Set<string>>(new Set());
  // ライトボックス（原寸表示）
  const [lightboxUrl, setLightboxUrl] = useState<string | null>(null);
  const openLightbox = useCallback((url: string) => setLightboxUrl(url), []);
  const closeLightbox = useCallback(() => setLightboxUrl(null), []);

  // ADR-110: 送信下訳プレビュー表示
  const [showOutboundPreview, setShowOutboundPreview] = useState(false);

  // ADR-142: 送信ガード Phase A
  const [showSendGuardDialog, setShowSendGuardDialog] = useState(false);
  // 確認画面を見ている間は、カルテのリンクを返信欄へ入れさせない
  const outboundConfirmOpen = showOutboundPreview || showSendGuardDialog;
  useEffect(() => {
    onOutboundConfirmOpenChange(outboundConfirmOpen);
    return () => onOutboundConfirmOpenChange(false);
  }, [outboundConfirmOpen, onOutboundConfirmOpenChange]);
  // 送信下訳プレビュー・送信ガード確認は Modal（frontend/src/components/Modal.tsx）に寄せたため、
  // 背面スクロール固定は Modal 自身の useBodyScrollLock(open) が持つ。ここでは画像の拡大表示の
  // ぶんだけを呼ぶ（design.md §2-4。正本は参照カウントなので二重に呼んでも害は無いが、
  // 同じことを2か所で決めない）
  useBodyScrollLock(lightboxUrl !== null);

  // Discord リアクション（ハートのみ）。タッチ端末は吹き出し長押しでハートを表示する
  const { revealedId, hide: hideRevealedHeart, bind: bindLongPress } = useLongPressReveal();

  const handleHeartToggle = useCallback(async (messageId: number, isMine: boolean) => {
    hideRevealedHeart();
    try {
      if (isMine) {
        await deleteReaction(messageId, HEART_REACTION_EMOJI);
      } else {
        await sendReaction(messageId, HEART_REACTION_EMOJI);
      }
    } catch {
      toast.error(
        isMine ? t("inbox.reactionDeleteFailed") : t("inbox.reactionSendFailed"),
      );
    }
  }, [sendReaction, deleteReaction, hideRevealedHeart, t]);

  const draftHasKana = /[\u3040-\u30FF]/.test(trimmedDraft);
  const shouldFireGuard = draftHasKana && recipientLanguageSetting !== "ja";

  const checkAndSend = useCallback(() => {
    if (!canSend || sendDisabled) return;
    if (shouldFireGuard) {
      setShowSendGuardDialog(true);
    } else {
      submitSend();
    }
  }, [canSend, sendDisabled, shouldFireGuard, submitSend]);

  const handleKeyDownGuarded = useCallback((e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    // スマホでは Enter は改行。送信は送信ボタンだけ（LINE・WhatsApp と同じ使い分け。PO 2026-11-02）
    if (isMobile) return;
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      checkAndSend();
      return;
    }
    handleKeyDown(e);
  }, [isMobile, checkAndSend, handleKeyDown]);

  useEffect(() => {
    if (!menuOpen) return;
    const handler = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [menuOpen]);

  // Reset translations when conversation changes
  useEffect(() => {
    setTranslations({});
    setHiddenTranslations(new Set());
  }, [selectedLeadId]);

  // Reset resolved URLs and retry tracking on conversation change
  useEffect(() => {
    setResolvedUrl({});
    retriedRef.current = new Set();
    setSelfHostedImageFailed(new Set());
  }, [selectedLeadId]);

  const handleAttachmentError = useCallback(
    async (msgDbId: number, msgMetaId: string | null) => {
      if (!msgMetaId || !selectedLeadId) return;
      if (retriedRef.current.has(msgDbId)) return;
      retriedRef.current.add(msgDbId);
      try {
        // api.ts 経由（Authorization 付き）にする。素の fetch は合言葉が付かず
        // 未認証扱いになり、60回/分の枠（IP単位）を食っていた（design.md §2-5）。
        const data = await api.get<{ url: string }>(
          `/leads/${selectedLeadId}/messages/${encodeURIComponent(msgMetaId)}/attachment-url`,
        );
        setResolvedUrl((prev) => ({ ...prev, [msgDbId]: data.url }));
        // 404 等のエラーは何もしない（期限切れ表示へフォールバック）
      } catch {
        // ネットワークエラーも同様に無視（期限切れ表示）
      }
    },
    [selectedLeadId],
  );

  /** 何も押さずに出せる物（表示の選択で決める。原文と同じ文は出さない） */
  const getSavedTranslation = useCallback((msg: Message): ShownTranslation | null => {
    if (messageDisplay === "original") return null;
    const sent = msg.direction !== "inbound";
    // まだ選んでいない人: 受信文に画面の言語の訳だけ（今と同じ見え方）
    if (messageDisplay === null && sent) return null;
    const usable = (value: string | null | undefined): value is string =>
      !!value && value.trim() !== (msg.message_text ?? "").trim();
    if (messageDisplay === "ja" && sent && msg.source_text) {
      return usable(msg.source_text)
        ? { text: msg.source_text, fromSource: true, edited: !!msg.source_edited }
        : null;
    }
    const language = messageDisplay ?? i18n.language ?? "ja";
    const saved = msg.translations?.[language];
    return usable(saved)
      ? { text: saved, fromSource: false, edited: false, mark: msg.translation_marks?.[language] }
      : null;
  }, [messageDisplay, i18n.language]);

  /** いま出す物。訳の欄とボタンの両方がこの結果を使う */
  const getShownTranslation = useCallback((msg: Message): ShownTranslation | null => {
    const state = msg.message_id ? translations[msg.message_id] : undefined;
    if (state?.text) return { text: state.text, fromSource: false, edited: false, mark: state.mark };
    return hiddenTranslations.has(hideKey(msg)) ? null : getSavedTranslation(msg);
  }, [translations, hiddenTranslations, getSavedTranslation]);

  const handleTranslate = useCallback(async (msg: Message) => {
    const messageId = msg.message_id;
    if (!selectedLeadId) return;
    const key = hideKey(msg);

    // 訳が出ていれば隠す（ボタンで取った訳は捨てて、隠したことを覚える）
    if (getShownTranslation(msg)) {
      if (messageId) {
        setTranslations((prev) => {
          const updated = { ...prev };
          delete updated[messageId];
          return updated;
        });
      }
      setHiddenTranslations((prev) => new Set(prev).add(key));
      return;
    }

    setHiddenTranslations((prev) => {
      const next = new Set(prev);
      next.delete(key);
      return next;
    });
    // 隠していた保存済みの訳は、API を呼ばずに出し直す
    // message_id の無い文は AI の翻訳を頼まない
    if (getSavedTranslation(msg) || !messageId) return;

    // 翻訳先は、日本語か英語を選んだ人はその言語。それ以外は UI 言語（ADR-088: オペレーターが読める言語に揃える）
    const targetLanguage =
      messageDisplay === "ja" || messageDisplay === "en" ? messageDisplay : (i18n.language ?? "ja");

    setTranslations((prev) => ({
      ...prev,
      [messageId]: { text: null, loading: true, error: null },
    }));

    try {
      const result = await translateMessage(selectedLeadId, messageId, targetLanguage);
      setTranslations((prev) => ({
        ...prev,
        [messageId]: {
          text: result.translated_text,
          loading: false,
          error: null,
          mark: { needs_review: !!result.needs_review, flagged_terms: result.flagged_terms ?? [] },
        },
      }));
    } catch (err: unknown) {
      const errorMsg = t(getTranslationErrorKey(err));
      setTranslations((prev) => ({
        ...prev,
        [messageId]: { text: null, loading: false, error: errorMsg },
      }));
    }
  }, [selectedLeadId, getShownTranslation, getSavedTranslation, messageDisplay, i18n.language, t]);

  if (selectedLeadId === null) {
    return (
      <main className="inbox-center">
        <div className="empty-state">
          <div className="empty-state-icon" aria-hidden="true">
            <PAGE_ICONS.inboxEmpty size={ICON.xl} weight="fill" />
          </div>
          <p>{t("inbox.selectConversation")}</p>
        </div>
      </main>
    );
  }

  return (
    <main
      className="inbox-center"
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      {dragActive && (
        <div className="inbox-drop-overlay" aria-hidden="true">
          <div className="inbox-drop-overlay-inner">
            <INBOX_ACTION_ICONS.attach size={ICON.xl} aria-hidden="true" />
            <span>{t("inbox.dropImageHere")}</span>
          </div>
        </div>
      )}
      {/* ヘッダ — スマホは第6便で新設した別ファイルを描く。PC・タブレットの JSX は変更しない */}
      {isMobile ? (
        <InboxThreadHeaderMobile
          selectedLeadId={selectedLeadId}
          selectedConversation={selectedConversation}
          leadDetail={leadDetail}
          messagesData={messagesData}
          avatarErrors={avatarErrors}
          handleAvatarError={handleAvatarError}
          inboxSettings={inboxSettings}
          showKartePanel={showKartePanel}
          openKartePanel={openKartePanel}
          closeKartePanel={closeKartePanel}
          recipientLanguageSetting={recipientLanguageSetting}
          setRecipientLanguage={setRecipientLanguage}
          onBackToList={onBackToList}
          onOpenSettings={onOpenSettings}
        />
      ) : (
      <header className="inbox-center-header">
        <button
          type="button"
          className="inbox-back-to-list"
          onClick={onBackToList}
          aria-label={t("inbox.backToList")}
        >
          {(() => { const BackIcon = SCHEDULE_SETTINGS_ICONS.back; return <BackIcon size={ICON.md} aria-hidden="true" />; })()}
        </button>
        <div className="conv-avatar" style={{ flexShrink: 0 }}>
          {selectedConversation?.profile_picture_url && !avatarErrors.has(selectedConversation.lead_id) ? (
            <img
              src={selectedConversation.profile_picture_url}
              alt={t("inbox.avatarAlt")}
              style={{ width: "100%", height: "100%", borderRadius: "50%", objectFit: "cover" }}
              onError={() => handleAvatarError(selectedConversation.lead_id)}
            />
          ) : (
            getInitials(
              messagesData?.lead?.customer_name
              || selectedConversation?.customer_name
            )
          )}
        </div>
        <h3 className="inbox-center-title" style={{ flex: 1, minWidth: 0 }}>
          {messagesData?.lead?.customer_name
            || selectedConversation?.customer_name
            || t("inbox.unnamedLead")}
          {/* AC1.6: Discord 未連携バッジ */}
          {messagesData?.lead?.platform === "discord" && !leadDetail?.discord_user_id && (
            <span className="discord-unlinked-badge" title={t("inbox.discordNotLinked")}>
              {t("inbox.discordNotLinked")}
            </span>
          )}
        </h3>
        {/* ADR-143: 送信ガード Phase A — 言語プルダウン */}
        <SelectControl
          variant="tabbar"
          className="inbox-platform-select"
          value={recipientLanguageSetting}
          onChange={(e) => setRecipientLanguage(e.target.value as "auto" | "ja" | "en")}
          aria-label={t("translation.sendGuard.langToggleLabel")}
        >
          <option value="auto">{t("translation.sendGuard.langAuto")}</option>
          <option value="ja">{t("translation.sendGuard.langJa")}</option>
          <option value="en">{t("translation.sendGuard.langEn")}</option>
        </SelectControl>
        <div className="inbox-thread-actions">
          <button type="button" className="inbox-thread-action-btn"
            onClick={() => handleMarkUnread()}
            aria-label={t("inbox.markUnread")} data-tooltip={t("inbox.markUnread")}>
            <INBOX_ACTION_ICONS.markUnread size={ICON.base} weight="fill" aria-hidden="true" />
          </button>
          {(selectedConversation?.lead_status ?? leadDetail?.status) === "out_of_scope" ? (
            <button type="button" className="inbox-thread-action-btn"
              onClick={() => handleRestore()}
              aria-label={t("inbox.restoreFromOutOfScope")} data-tooltip={t("inbox.restoreFromOutOfScope")}>
              <INBOX_ACTION_ICONS.restore size={ICON.base} weight="fill" aria-hidden="true" />
            </button>
          ) : (
            <button type="button" className="inbox-thread-action-btn"
              onClick={() => handleExclude()}
              aria-label={t("inbox.exclude")} data-tooltip={t("inbox.exclude")}>
              <INBOX_ACTION_ICONS.exclude size={ICON.base} weight="fill" aria-hidden="true" />
            </button>
          )}
        </div>
        {inboxSettings.showRightPanel && (
          <button type="button" className="karte-toggle-btn"
            onClick={() => showKartePanel ? closeKartePanel() : openKartePanel()}
            aria-label={t("inbox.karteToggle")}>
            <PAGE_ICONS.kartePanel size={ICON.base} weight="fill" aria-hidden="true" />
            {t("inbox.karteToggle")}
          </button>
        )}
        <div ref={menuRef} className="inbox-header-menu-wrap">
          <button
            type="button"
            className="inbox-header-menu-btn"
            onClick={() => setMenuOpen(v => !v)}
            aria-label={t("inbox.moreActions")}
            aria-expanded={menuOpen}
            aria-haspopup="menu"
          >
            <NAV_ICONS.more size={ICON.base} weight="bold" aria-hidden="true" />
          </button>
          {menuOpen && (
            <div role="menu" className="inbox-header-menu">
              <button role="menuitem" className="inbox-header-menu-item"
                onClick={() => { handleMarkUnread(); setMenuOpen(false); }}>
                <INBOX_ACTION_ICONS.markUnread size={ICON.base} weight="fill" aria-hidden="true" />
                {t("inbox.markUnread")}
              </button>
              {(selectedConversation?.lead_status ?? leadDetail?.status) === "out_of_scope" ? (
                <button role="menuitem" className="inbox-header-menu-item"
                  onClick={() => { handleRestore(); setMenuOpen(false); }}>
                  <INBOX_ACTION_ICONS.restore size={ICON.base} weight="fill" aria-hidden="true" />
                  {t("inbox.restoreFromOutOfScope")}
                </button>
              ) : (
                <button role="menuitem" className="inbox-header-menu-item"
                  onClick={() => { handleExclude(); setMenuOpen(false); }}>
                  <INBOX_ACTION_ICONS.exclude size={ICON.base} weight="fill" aria-hidden="true" />
                  {t("inbox.exclude")}
                </button>
              )}
              <button role="menuitem" className="inbox-header-menu-item danger"
                onClick={() => { handleDeleteLead(); setMenuOpen(false); }}>
                <INBOX_ACTION_ICONS.delete size={ICON.base} weight="fill" aria-hidden="true" />
                {t("inbox.deleteLead")}
              </button>
              {inboxSettings.showRightPanel && (
                <button role="menuitem" className="inbox-header-menu-item"
                  onClick={() => { showKartePanel ? closeKartePanel() : openKartePanel(); setMenuOpen(false); }}>
                  <PAGE_ICONS.kartePanel size={ICON.base} weight="fill" aria-hidden="true" />
                  {t("inbox.karteToggle")}
                </button>
              )}
            </div>
          )}
        </div>
      </header>
      )}

      {/* メッセージリスト */}
      <div ref={messageListRef} className="inbox-messages">
        {msgLoading && !messagesData && (
          <LoadingBlock />
        )}
        {msgError && (
          <div className="error-banner">{msgError}</div>
        )}
        {messagesData && messagesData.messages.length === 0 && !msgError && (
          <div style={{ textAlign: "center", color: "var(--text-secondary)", padding: "var(--space-8)" }}>
            {t("inbox.noMessages")}
          </div>
        )}
        {messagesData?.messages.map((msg, i, list) => {
          // 続きの最初と最後（向きが変わったところで切る）。スマホの尾と行の間に使う
          const groupStart = i === 0 || list[i - 1].direction !== msg.direction;
          const groupEnd = i === list.length - 1 || list[i + 1].direction !== msg.direction;
          const textOnly = msg.attachment_type !== "image";
          const outbound = msg.direction === "outbound";
          const failed = !!msg.error_code;
          const translationState = msg.message_id ? translations[msg.message_id] : undefined;
          const shownTranslation = getShownTranslation(msg);
          // リアクション API は Discord メッセージのみ対応（Meta/IG は 404）。platform は meta_messages 行ごとに保存された値
          const canReact = msg.platform === "discord" && !!msg.message_id && !failed;
          const heartHover = canReact && !splitReactions(msg.reactions).heart?.is_mine;
          const heartButton = (
            <span className="msg-heart-hover">
              <IconToggleButton
                pressed={false}
                iconOff={INBOX_ACTION_ICONS.heart}
                iconOn={INBOX_ACTION_ICONS.heartFilled}
                aria-label={t("inbox.addReaction")}
                onClick={() => handleHeartToggle(msg.id, false)}
              />
            </span>
          );
          return (
            <div key={msg.id} className={`inbox-msg-row${outbound ? " outbound" : " inbound"}${groupStart ? " group-start" : ""}${groupEnd ? " group-end" : ""}`}>
              <div className="msg-stack">
              <div className="msg-bubble-line" data-heart-revealed={revealedId === msg.id ? "true" : undefined}>
              {heartHover && outbound && heartButton}
              <ChatBubble
                direction={outbound ? "outbound" : "inbound"}
                tail={groupStart}
                inlineTime={textOnly}
                failed={failed}
                role={failed ? "alert" : undefined}
                {...(canReact ? bindLongPress(msg.id) : {})}
                title={
                  failed
                    ? `${t("inbox.sendError.generic")}${t("inbox.sendError.codeSuffix", { code: msg.error_code })}${msg.error_message ? ` — ${msg.error_message}` : ""}`
                    : formatAbsolute(msg.created_at, i18n.language)
                }
                time={
                  <>
                  {relativeTime(msg.created_at, t, i18n.language)}
                  {/* Translate button */}
                  {(msg.message_id || getSavedTranslation(msg)) && msg.message_text && !failed && (
                    <button
                      type="button"
                      className="msg-translate-btn"
                      onClick={() => handleTranslate(msg)}
                      aria-label={shownTranslation ? t("inbox.showOriginal") : t("inbox.translate")}
                      title={shownTranslation ? t("inbox.showOriginal") : t("inbox.translate")}
                      disabled={translationState?.loading}
                    >
                      <INBOX_ACTION_ICONS.translate size={14} weight="fill" aria-hidden="true" />
                    </button>
                  )}
                  </>
                }
              >
                {failed && (
                  <div style={{ fontSize: "var(--font-2xs)", fontWeight: "var(--font-weight-semi)", marginBottom: "var(--space-1)" }}>
                    {t("inbox.sendError.generic")}{t("inbox.sendError.codeSuffix", { code: msg.error_code })}
                  </div>
                )}
                {msg.attachment_type === "image" && (msg.attachment_url || resolvedUrl[msg.id]) ? (
                  msg.attachment_url && isSelfHostedSignedUrl(msg.attachment_url) ? (
                    selfHostedImageFailed.has(msg.attachment_url) ? (
                      <span className="msg-attachment-placeholder">
                        <INBOX_ACTION_ICONS.attach size={ICON.sm} aria-hidden="true" />
                        {t("inbox.imageUnavailableReload")}
                      </span>
                    ) : (
                      // 自社配信の署名付き住所は期限が長く（design.md §8 判断4）取り直しの仕掛けが
                      // 無いため、onError では「この住所は失敗した」と覚えるだけで通信は一切しない
                      // （継続 E4・本便 design.md 判断1）。handleAttachmentError を呼ぶと CDN 取り直し口
                      // を叩き、DB の attachment_url を一時 URL で上書きしてしまう（独立審査の指摘 H1）
                      <img
                        src={msg.attachment_url}
                        alt={t("inbox.imagePreviewAlt")}
                        className="msg-attachment-img"
                        style={{ cursor: "zoom-in" }}
                        onClick={() => openLightbox(msg.attachment_url!)}
                        onError={() => {
                          const failedUrl = msg.attachment_url!;
                          setSelfHostedImageFailed((prev) => {
                            if (prev.has(failedUrl)) return prev;
                            const next = new Set(prev);
                            next.add(failedUrl);
                            return next;
                          });
                        }}
                      />
                    )
                  ) : retriedRef.current.has(msg.id) && !resolvedUrl[msg.id] ? (
                    <span className="msg-attachment-placeholder">
                      <INBOX_ACTION_ICONS.attach size={ICON.sm} aria-hidden="true" />
                      {t("inbox.imageExpired")}
                    </span>
                  ) : (
                    <img
                      src={resolvedUrl[msg.id] ?? msg.attachment_url!}
                      alt={t("inbox.imagePreviewAlt")}
                      className="msg-attachment-img"
                      style={{ cursor: "zoom-in" }}
                      onClick={() => openLightbox(resolvedUrl[msg.id] ?? msg.attachment_url!)}
                      onError={() => handleAttachmentError(msg.id, msg.message_id ?? null)}
                    />
                  )
                ) : msg.attachment_type === "image" && !msg.attachment_url ? (
                  <span className="msg-attachment-placeholder">
                    <INBOX_ACTION_ICONS.attach size={ICON.sm} aria-hidden="true" />
                    {t("inbox.imageSent")}
                  </span>
                ) : (
                  <div className="msg-text">{msg.message_text || t("inbox.noBody")}</div>
                )}

                {/* Translation section */}
                {translationState?.loading && (
                  <div className="msg-translation msg-translation--loading">
                    {t("inbox.translating")}
                  </div>
                )}
                {translationState?.error && !shownTranslation && (
                  <div className="msg-translation msg-translation--error">
                    {translationState.error}
                  </div>
                )}
                {shownTranslation && (
                  <div className="msg-translation">
                    <span className="msg-translation-text">{shownTranslation.text}</span>
                    {shownTranslation.fromSource ? (
                      <>
                        <span className="msg-translation-badge">{t("inbox.textBeforeSending")}</span>
                        {shownTranslation.edited && (
                          <span className="msg-translation-badge">{t("inbox.editedBeforeSending")}</span>
                        )}
                      </>
                    ) : (
                      <span className="msg-translation-badge">{t("inbox.translatedBy")}</span>
                    )}
                    {shownTranslation.mark?.needs_review && (
                      <div>
                        <span className="outbound-translation-low-conf-badge">{t("inbox.checkTranslation")}</span>
                      </div>
                    )}
                    <TranslationFlaggedTerms terms={shownTranslation.mark?.flagged_terms ?? []} />
                  </div>
                )}
              </ChatBubble>
              {heartHover && !outbound && heartButton}
              </div>
              {canReact && (
                <MessageReactionBadges
                  messageId={msg.id}
                  reactions={msg.reactions}
                  onToggleHeart={handleHeartToggle}
                />
              )}
              </div>
            </div>
          );
        })}
      </div>

      {/* ADR-110: 送信下訳プレビューモーダル */}
      {showOutboundPreview && (
        <OutboundTranslationPreview
          leadId={selectedLeadId}
          draftText={draft}
          onClose={() => setShowOutboundPreview(false)}
          disabled={!canSend || sending}
          targetLanguage={recipientLanguageSetting === "ja" ? "ja" : "en"}
          onConfirmedSend={(finalText, draftId) => {
            setShowOutboundPreview(false);
            submitSend({ draftId });
          }}
        />
      )}

      {/* ADR-142: 送信ガード確認ダイアログ */}
      {showSendGuardDialog && (
        <Modal
          open={showSendGuardDialog}
          onClose={() => setShowSendGuardDialog(false)}
          title={t("translation.sendGuard.dialogTitle")}
          size="sm"
          dismissOnOverlay={false}
        >
          <p className="send-guard-body">{t("translation.sendGuard.dialogBody")}</p>
          <div className="send-guard-actions">
            <button
              type="button"
              className="send-guard-btn send-guard-btn--translate"
              onClick={() => {
                setShowSendGuardDialog(false);
                setShowOutboundPreview(true);
              }}
            >
              {t("translation.sendGuard.translateAndSend")}
            </button>
            <button
              type="button"
              className="send-guard-btn send-guard-btn--asis"
              onClick={() => {
                setShowSendGuardDialog(false);
                submitSend();
              }}
            >
              {t("translation.sendGuard.sendAsIs")}
            </button>
            <button
              type="button"
              className="send-guard-btn send-guard-btn--cancel"
              onClick={() => setShowSendGuardDialog(false)}
            >
              {t("translation.sendGuard.cancel")}
            </button>
          </div>
        </Modal>
      )}

      {/* 送信エリア */}
      <div className="inbox-send-area sticky-bottom-bar">
        {sendError && (
          <div className={discordGuide?.cta ? "inbox-send-error inbox-send-error--with-cta" : "inbox-send-error"} role="alert">
            <span>
              {discordGuide
                ? t(discordGuide.messageKey)
                : sendErrorReason === "attachment_not_saved"
                  ? t("inbox.sendError.attachmentNotSaved")
                  : sendErrorReason === "window_closed"
                    ? t("inbox.sendError.windowClosed")
                    : sendErrorReason === "permission_denied"
                      ? t("inbox.sendError.permissionDenied")
                      : sendErrorReason === "rate_limited"
                        ? t("inbox.sendError.rateLimited")
                        : t("inbox.sendError.generic")}
              {sendErrorCode != null && t("inbox.sendError.codeSuffix", { code: sendErrorCode })}
            </span>
            {discordGuide?.cta && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={discordGuide.cta.kind === "retry" && sending}
                onClick={() => {
                  const cta = discordGuide.cta;
                  if (!cta) return;
                  if (cta.kind === "navigate") navigate(cta.to);
                  else retrySend();
                }}
              >
                {t(discordGuide.cta.labelKey)}
              </Button>
            )}
          </div>
        )}
        <div className="send-card">
          {/* 画像プレビュー */}
          {previewUrl && (
            <div className="send-attachment-preview">
              <img src={previewUrl} alt={t("inbox.imagePreviewAlt")} className="send-preview-img" />
              <button
                type="button"
                className="send-preview-remove"
                onClick={handleClearAttachment}
                aria-label={t("inbox.removeAttachment")}
              >
                <INBOX_ACTION_ICONS.delete size={ICON.sm} aria-hidden="true" />
              </button>
              <span className="send-preview-filename">{attachedFile?.name}</span>
            </div>
          )}
          <ChatComposer
            leading={
              <div className="conv-avatar" style={{ width: 'var(--size-thread-avatar)', height: 'var(--size-thread-avatar)', fontSize: "var(--font-xs)", flexShrink: 0 }}>
                {t("inbox.meAvatar")}
              </div>
            }
            input={
              <>
                <TextareaControl
                  ref={textareaRef}
                  variant="embedded"
                  className="inbox-textarea"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={handleKeyDownGuarded}
                  placeholder={
                    discordChannelMissing
                      ? t("inbox.discordChannelMissing")
                      : canSend
                        ? (isMobile ? undefined : t("inbox.messagePlaceholder"))
                        : t("inbox.sendDisabled7d")
                  }
                  rows={2}
                  disabled={!canSend || sending}
                />
                {/* 隠し file input */}
                <input
                  ref={fileInputRef}
                  id={fileInputId}
                  type="file"
                  accept="image/jpeg,image/png,image/gif,image/webp"
                  className="sr-only"
                  onChange={handleFileChange}
                  disabled={!canSend || sending}
                  aria-label={t("inbox.attachImage")}
                />
              </>
            }
            attach={{
              icon: INBOX_ACTION_ICONS.attach,
              label: t("inbox.attachImage"),
              onClick: handleAttachClick,
              disabled: !canSend || sending,
            }}
            trailing={
              <>
              {/* ADR-110: 英訳プレビューボタン（担当者が日本語で書いて英訳確認したい場合） */}
              {canSend && trimmedDraft.length > 0 && !attachedFile && (
                <button
                  type="button"
                  className="inbox-translate-outbound-btn"
                  onClick={() => setShowOutboundPreview(true)}
                  disabled={sending}
                  title={t("translation.outbound.buttonTitle")}
                  aria-label={t("translation.outbound.buttonTitle")}
                >
                  <INBOX_ACTION_ICONS.translate size={ICON.sm} aria-hidden="true" />
                  <span className="inbox-translate-outbound-label">{t("translation.outbound.buttonShort")}</span>
                </button>
              )}
              </>
            }
            send={{
              icon: INBOX_ACTION_ICONS.send,
              label: sending ? t("inbox.sending") : t("inbox.send"),
              title:
                  discordChannelMissing
                    ? t("inbox.discordChannelMissing")
                    : !canSend
                      ? t("inbox.sendDisabled7d")
                      : trimmedDraft.length === 0 && !attachedFile
                        ? t("inbox.messagePlaceholder")
                        : t("inbox.send"),
              onClick: checkAndSend,
              disabled: sendDisabled && !attachedFile,
            }}
          />
        </div>
      </div>

      {/* 受信画像 原寸ライトボックス（G2） */}
      {lightboxUrl && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={t("inbox.imagePreviewAlt")}
          style={{
            position: "fixed", inset: 0, zIndex: 9999,
            background: "var(--overlay-bg)",
            display: "flex", alignItems: "center", justifyContent: "center",
          }}
          onClick={closeLightbox}
        >
          <img
            src={lightboxUrl}
            alt={t("inbox.imagePreviewAlt")}
            style={{ maxWidth: "90vw", maxHeight: "90vh", objectFit: "contain" }}
            onClick={(e) => e.stopPropagation()}
          />
        </div>
      )}
    </main>
  );
}
