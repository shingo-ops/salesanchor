/**
 * Meta Inbox 関連 API クライアント（Phase 1-D Sprint 5）。
 *
 * spec §5-3 / §5-4 / §5-5 / §5-6 の endpoint をラップする。
 * Sprint 4 までは InboxPage 内で `api.get('/conversations'...)` のように
 * path 直書きしていたが、Sprint 5 で送信処理を増やす際に重複を避けるため
 * 集約した（Sprint 4 Reviewer F5 follow-up）。
 *
 * すべての関数は ApiError を素のまま投げる。呼び出し側は
 *   import { ApiError } from "../lib/api";
 *   try { await sendMessage(...) } catch (e) { if (e instanceof ApiError) ... }
 * のように扱う。
 */

import { api } from "./api";

// ---------------------------------------------------------------------------
// 型定義
// ---------------------------------------------------------------------------

export interface Conversation {
  lead_id: number;
  lead_code: string | null;
  customer_name: string | null;
  /** リードステータス（例: 新規、既存顧客 など）。紐付きリードがない場合 null */
  lead_status: string | null | undefined;
  platform: "messenger" | "instagram" | string;
  /** Phase 1-E F14-S5: Messenger 受信のみ Page ID。IG は当面 null */
  page_id: string | null;
  last_message_text: string | null;
  last_message_at: string | null;
  last_message_direction: "inbound" | "outbound" | string;
  unread_count: number;
  messaging_window_expires_at: string | null;
  /** プラットフォームAPIから取得したアバター画像URL。取得不可・キャッシュ未生成の場合null */
  profile_picture_url?: string | null;
  /** 自分が担当になったが、まだ開いていない（受信箱の「新規」バッジ用） */
  is_new_assignment?: boolean;
}

export interface ConversationsResponse {
  conversations: Conversation[];
  next_cursor: string | null;
}

export interface MessageReactor {
  user_id: string;
  display_name: string | null;
}

export interface MessageReaction {
  emoji_name: string;
  emoji_id: string | null;
  emoji_animated: boolean;
  count: number;
  is_mine: boolean;
  reactors: MessageReactor[];
}

export interface Message {
  id: number;
  platform: string;
  sender_id: string | null;
  sender_name: string | null;
  message_text: string | null;
  direction: "inbound" | "outbound" | string;
  message_id: string | null;
  recipient_id: string | null;
  messaging_type: string | null;
  message_tag: string | null;
  sent_by_staff_id: number | null;
  error_code: string | null;
  error_message: string | null;
  seen_at: string | null;
  seen_by_staff_id: number | null;
  created_at: string | null;
  attachment_url: string | null;
  attachment_type: string | null;
  /** Discord リアクション一覧（Discord メッセージのみ存在） */
  reactions?: MessageReaction[];
  /** 保存済みの訳（言語 → 訳文）。受信文に入る。表示の選択が日本語か英語の人には送った文にも入る */
  translations?: Record<string, string>;
  /** 保存済みの訳のうち、印が要る言語（言語 → 印） */
  translation_marks?: Record<string, TranslationMark>;
  /** 送る前に書いた文。表示の選択が日本語の人の、下書きから送った文だけに入る */
  source_text?: string | null;
  /** 送る時に訳を直したか */
  source_edited?: boolean;
}

export interface MessagingWindow {
  last_inbound_at: string | null;
  expires_at: string | null;
  can_send_response: boolean;
  requires_human_agent_tag: boolean;
  can_send_at_all: boolean;
}

export interface MessagesResponse {
  messages: Message[];
  lead: {
    id: number;
    lead_code: string | null;
    customer_name: string | null;
    platform: string | null;
    source: string | null;
  };
  messaging_window: MessagingWindow;
}

export interface MarkReadResponse {
  marked_count: number;
}

export interface MarkUnreadResponse {
  unmarked_count: number;
}

export interface SendMessageRequest {
  text: string;
  draft_id?: number;
}

export interface SendMessageResponse {
  id: number;
  message_id: string | null;
  messaging_type: string | null;
  message_tag: string | null;
  sent_at: string | null;
  lead_id: number;
  platform: string;
}

export type PlatformFilter = "all" | "messenger" | "instagram" | "discord";

// ---------------------------------------------------------------------------
// 表示ヘルパ（Phase 1-E F24-S5: platform 推論を一箇所に集約）
// ---------------------------------------------------------------------------

/**
 * lead 情報と conversation 情報から platform を推論する。
 *
 * GET /messages レスポンスの `lead.platform` を最優先、なければ会話一覧の
 * `conversation.platform` を fallback する。両方とも null なら null を返す。
 *
 * Phase 1-E F24-S5: InboxPage の `messagesData?.lead?.platform || selectedConversation?.platform`
 * 散在を解消するため lib/messages.ts に集約。
 */
export function inferPlatform(
  lead: { platform: string | null } | null | undefined,
  conversation: { platform: string | null } | null | undefined,
): string | null {
  return lead?.platform ?? conversation?.platform ?? null;
}

/** platform 値を表示ラベルに正規化。 */
export function platformLabel(p: string | null): string {
  if (p === "messenger") return "Messenger";
  if (p === "instagram") return "Instagram";
  if (p === "discord") return "Discord";
  return p || "—";
}

// ---------------------------------------------------------------------------
// API ヘルパ
// ---------------------------------------------------------------------------

/** 会話の一覧の path（listConversations と写しの名前が同じ文字を使う。ADR-1054） */
export function conversationsPath(
  filter: {
    platform?: PlatformFilter;
    unread_only?: boolean;
    page_id?: string;
  } = {},
): string {
  const params = new URLSearchParams();
  if (filter.platform && filter.platform !== "all") {
    params.set("platform", filter.platform);
  }
  if (filter.unread_only) {
    params.set("unread_only", "true");
  }
  if (filter.page_id) {
    params.set("page_id", filter.page_id);
  }
  const qs = params.toString();
  return `/conversations${qs ? `?${qs}` : ""}`;
}

/** 1 つの会話のメッセージの path（getMessages と写しの名前が同じ文字を使う。ADR-1054） */
export function messagesPath(leadId: number): string {
  return `/leads/${leadId}/messages`;
}

/**
 * GET /api/v1/conversations
 *
 * @param filter - { platform, unread_only } のサブセット
 */
export async function listConversations(
  filter: {
    platform?: PlatformFilter;
    unread_only?: boolean;
    /** Phase 1-E F14-S5: Page ID で絞り込み（指定時、IG メッセージは除外される） */
    page_id?: string;
  } = {},
): Promise<ConversationsResponse> {
  return api.get<ConversationsResponse>(conversationsPath(filter));
}

/**
 * GET /api/v1/leads/{lead_id}/messages
 */
export async function getMessages(leadId: number): Promise<MessagesResponse> {
  return api.get<MessagesResponse>(messagesPath(leadId));
}

/**
 * POST /api/v1/leads/{lead_id}/messages/mark-read
 *
 * opened=true は「会話を実際に開いた」ことを表す。受信箱の「新規」バッジを消すのは
 * この場合のみ（一括既読では消さない。design.md §3-3）。既定 false。
 */
export async function markRead(leadId: number, opened = false): Promise<MarkReadResponse> {
  return api.post<MarkReadResponse>(`/leads/${leadId}/messages/mark-read`, { opened });
}

/**
 * POST /api/v1/leads/{lead_id}/messages/mark-unread
 *
 * 受信箱 第4便（長押しメニュー）: 最新 inbound 1 件だけを未読に戻す。
 */
export async function markUnread(leadId: number): Promise<MarkUnreadResponse> {
  return api.post<MarkUnreadResponse>(`/leads/${leadId}/messages/mark-unread`, {});
}

/**
 * POST /api/v1/leads/{lead_id}/messages
 *
 * 24h ルール判定はサーバー側で行うため、フロントは text だけ送る。
 * messaging_type は常に HUMAN_AGENT をサーバーが自動付与する（ADR-035）。
 * 失敗時は ApiError を throw。
 */
export async function sendMessage(
  leadId: number,
  request: SendMessageRequest,
): Promise<SendMessageResponse> {
  return api.post<SendMessageResponse>(
    `/leads/${leadId}/messages`,
    request.draft_id != null
      ? { text: request.text, draft_id: request.draft_id }
      : { text: request.text },
  );
}

/**
 * POST /api/v1/leads/{lead_id}/messages/image
 *
 * 画像ファイルを multipart/form-data で送信する。
 * 失敗時は ApiError を throw。
 */
export async function sendImageMessage(
  leadId: number,
  file: File,
): Promise<SendMessageResponse> {
  const form = new FormData();
  form.append("image", file);
  return api.postForm<SendMessageResponse>(`/leads/${leadId}/messages/image`, form);
}

// ---------------------------------------------------------------------------
// ADR-088: メッセージ翻訳
// ---------------------------------------------------------------------------

/** 英訳と和訳ボタンの待ち時間。容器の順番待ちと訳す時間（backend は 70 秒）より長くする */
export const TRANSLATION_TIMEOUT_MS = 100_000;

export interface TranslateMessageResponse {
  translated_text: string;
  cached: boolean;
  engine: string;
  needs_review?: boolean;
  flagged_terms?: FlaggedTerm[];
}

/**
 * POST /api/v1/leads/{lead_id}/messages/{message_id}/translate
 *
 * AI 翻訳をリクエストする。キャッシュがあれば即座に返却される。
 */
export async function translateMessage(
  leadId: number,
  messageId: string,
  targetLanguage: string,
): Promise<TranslateMessageResponse> {
  return api.postWithTimeout<TranslateMessageResponse>(
    `/leads/${leadId}/messages/${messageId}/translate`,
    { target_language: targetLanguage },
    TRANSLATION_TIMEOUT_MS,
  );
}

// ---------------------------------------------------------------------------
// ADR-110: 送信下訳（英訳プレビュー）
// ---------------------------------------------------------------------------

export interface FlaggedTerm {
  term: string;
  reason: string;
}

/** 訳の印。出すかどうかはサーバーが決める */
export interface TranslationMark {
  needs_review: boolean;
  flagged_terms: FlaggedTerm[];
}

export interface OutboundPreviewResponse {
  draft_id: number;
  draft_text: string;
  confidence: number;
  flagged_terms: FlaggedTerm[];
  model: string;
  is_low_confidence: boolean;
  /** 元の文と訳の数の食い違い。無い時は空の一覧2つ */
  number_mismatch: { missing: string[]; extra: string[] };
}

export interface ConfirmOutboundResponse {
  confirmed: boolean;
  final_text: string;
}

/**
 * POST /api/v1/translation/outbound-preview
 *
 * 日本語下書きを英訳して下訳を返す。送信はしない。
 */
export async function requestOutboundPreview(
  draftText: string,
  leadId: number | null,
  targetLanguage = "en",
): Promise<OutboundPreviewResponse> {
  return api.postWithTimeout<OutboundPreviewResponse>(
    "/translation/outbound-preview",
    { draft_text: draftText, lead_id: leadId, target_language: targetLanguage },
    TRANSLATION_TIMEOUT_MS,
  );
}

/**
 * POST /api/v1/translation/outbound-confirm/{draftId}
 *
 * 送信下訳を「人が確認済み」にマーク。送信はしない。
 */
export async function confirmOutboundDraft(
  draftId: number,
  finalText: string,
): Promise<ConfirmOutboundResponse> {
  return api.post<ConfirmOutboundResponse>(
    `/translation/outbound-confirm/${draftId}`,
    { final_text: finalText },
  );
}

// ---------------------------------------------------------------------------
// ADR-110: グロッサリ
// ---------------------------------------------------------------------------

export interface GlossaryEntry {
  id: number;
  tenant_id: number | null;
  source_term: string;
  target_text: string | null;
  language_pair: string;
  term_type: string;
  is_active: boolean;
  source_ref: string | null;
  notes: string | null;
}

export interface GlossaryListResponse {
  items: GlossaryEntry[];
  total: number;
  page: number;
  per_page: number;
}

export async function listGlossary(
  page = 1,
  perPage = 50,
  languagePair?: string,
): Promise<GlossaryListResponse> {
  const params = new URLSearchParams({ page: String(page), per_page: String(perPage) });
  if (languagePair) params.set("language_pair", languagePair);
  return api.get<GlossaryListResponse>(`/translation/glossary?${params}`);
}

export async function createGlossaryEntry(data: {
  source_term: string;
  target_text: string | null;
  language_pair: string;
  term_type: string;
  notes?: string | null;
}): Promise<GlossaryEntry> {
  return api.post<GlossaryEntry>("/translation/glossary", data);
}

export async function deleteGlossaryEntry(id: number): Promise<void> {
  await api.delete(`/translation/glossary/${id}`);
}

export async function seedGlossaryFromProducts(): Promise<{ seeded: number; message: string }> {
  return api.post("/translation/glossary/seed-products", {});
}
