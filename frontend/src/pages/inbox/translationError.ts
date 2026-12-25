/**
 * 受信箱の翻訳の失敗の合図 → 文言キーの対応表（ADR-1071・design.md §3-3 の表）。
 *
 * サーバー（backend/app/services/translation_errors.py）が detail.code に入れる合図を受け取る。
 * 英訳（OutboundTranslationPreview）と和訳ボタン（InboxMessageThread）の両方がこの表だけを通す。
 * 生の失敗の文（err.message）は画面に出さない。形は features/discord-connect/discordConnectError.ts に合わせる。
 */
import { ApiError } from "../../lib/api";

/** サーバーが返し得る合図。突き合わせの試験がサーバーのファイルと照らす */
export const TRANSLATION_ERROR_CODES = [
  "translation_busy",
  "translation_timeout",
  "translation_not_ready",
  "translation_too_long",
  "translation_failed",
  "translation_budget_exceeded",
  "translation_key_rejected",
  "translation_quota",
] as const;

/** 表が返し得る文言キーの全部 */
export const TRANSLATION_ERROR_KEYS = [
  "inbox.translationBusy",
  "inbox.translationTimeout",
  "inbox.translationNotReady",
  "inbox.translationTooLong",
  "inbox.translationError",
  "inbox.translationBudgetExceeded",
  "inbox.translationKeyRejected",
  "inbox.translationQuota",
] as const;

export type TranslationErrorKey = (typeof TRANSLATION_ERROR_KEYS)[number];

/** 英訳の下書きの入口の上限（backend の OutboundPreviewRequest.draft_text と同じ） */
export const OUTBOUND_DRAFT_MAX_CHARS = 5000;

/** 合図から文言キーを選ぶ。表に無いもの・null は「翻訳できませんでした」の文 */
export function getTranslationErrorKeyForCode(code: string | null): TranslationErrorKey {
  switch (code) {
    case "translation_busy":
      return "inbox.translationBusy";
    case "translation_timeout":
      return "inbox.translationTimeout";
    case "translation_not_ready":
      return "inbox.translationNotReady";
    case "translation_too_long":
      return "inbox.translationTooLong";
    case "translation_budget_exceeded":
      return "inbox.translationBudgetExceeded";
    case "translation_key_rejected":
      return "inbox.translationKeyRejected";
    case "translation_quota":
      return "inbox.translationQuota";
    default:
      return "inbox.translationError";
  }
}

/**
 * 翻訳の呼び出しの失敗から文言キーを選ぶ。
 * - 画面の待ち時間切れ（AbortError）は時間切れの文
 * - 英訳の下書きの入口の 422 は合図が無いので、番号と送った文の長さ（5,000字超）で見分ける
 */
export function getTranslationErrorKey(err: unknown, draftText?: string): TranslationErrorKey {
  if (err instanceof Error && err.name === "AbortError") return "inbox.translationTimeout";
  if (!(err instanceof ApiError)) return "inbox.translationError";
  if (err.status === 422 && draftText !== undefined && [...draftText].length > OUTBOUND_DRAFT_MAX_CHARS) {
    return "inbox.translationTooLong";
  }
  const detail: unknown = err.responseDetail;
  if (detail === null || typeof detail !== "object") return "inbox.translationError";
  const code = (detail as { code?: unknown }).code;
  return getTranslationErrorKeyForCode(typeof code === "string" ? code : null);
}
