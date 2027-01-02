/**
 * 翻訳の用語の画面で共通に使う型と小さな関数（ADR-1101）。
 * 受け口の形は backend/app/schemas/translation_terms.py と同じ。
 */
import type { BadgeVariant } from "../../components/Badge";

export type TermKind = "name" | "state";
export type TermLang = "ja" | "en" | "both";
export type TermRole = "official" | "alias";
export type TermStatus = "candidate" | "approved" | "rejected" | "removed";
export type TermShareStatus = "none" | "requested" | "approved" | "rejected";

export interface TermWord {
  id: number;
  lang: TermLang;
  role: TermRole;
  word: string;
}

export interface TermCard {
  id: number;
  scope: "company" | "shared";
  kind: TermKind;
  status: TermStatus;
  share_status: TermShareStatus | null;
  note: string | null;
  condition_definition_id: number | null;
  product_id: number | null;
  master_ja: string | null;
  master_en: string | null;
  master_inactive: boolean;
  words: TermWord[];
  created_at: string;
  decided_at: string | null;
  updated_at: string;
}

export interface TermList {
  items: TermCard[];
  total: number;
}

export interface MasterOption {
  id: number;
  name_ja: string;
  name_en: string | null;
}

export const TERMS_PATH = "/translation/terms";
export const TERMS_CACHE_HEAD = ["translation", "terms"] as const;
export const PER_PAGE = 50;
export const MAX_WORDS = 20;
export const EMPTY_NAME = "—";

export const KINDS: TermKind[] = ["name", "state"];
export const LANGS: TermLang[] = ["ja", "en", "both"];
export const ROLES: TermRole[] = ["official", "alias"];
export const STATUSES: TermStatus[] = ["candidate", "approved", "rejected", "removed"];

export const STATUS_VARIANTS: Record<TermStatus, BadgeVariant> = {
  candidate: "info",
  approved: "success",
  rejected: "neutral",
  removed: "neutral",
};

export const isLinked = (card: TermCard) => card.condition_definition_id !== null || card.product_id !== null;

/** その言語の正式な語（both はどちらの言語にも当たる） */
export function officialWord(card: TermCard, lang: "ja" | "en"): string {
  return card.words.find((w) => w.role === "official" && (w.lang === lang || w.lang === "both"))?.word ?? "";
}

/** 一覧と中身に出す名前。つないだカードはマスタの今の名前、つながないカードは正式な語 */
export function termName(card: TermCard, lang: "ja" | "en"): string {
  const master = lang === "ja" ? card.master_ja : card.master_en;
  return (isLinked(card) ? master : officialWord(card, lang)) || EMPTY_NAME;
}

export function masterLabel(option: MasterOption): string {
  return option.name_en ? `${option.name_ja} / ${option.name_en}` : option.name_ja;
}

/** 共有の列の文のキー。出す文が無ければ null */
export function shareKey(card: TermCard): string | null {
  if (card.scope === "shared") return "translationTerms.scopeShared";
  if (card.share_status === null || card.share_status === "none") return null;
  return `translationTerms.share.${card.share_status}`;
}
