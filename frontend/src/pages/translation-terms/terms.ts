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

export const TERMS_CACHE_HEAD = ["translation", "terms"] as const;

/** 会社用と運営用の違い。画面の部品は、受け口の道を固定で持たずにこれを受け取る */
export interface TermsTarget {
  /** 受け口の道 */
  path: string;
  /** 取り直す時の写しの名前の頭 */
  cacheHead: readonly string[];
  /** 操作してよいカードの scope */
  editableScope: TermCard["scope"];
  /** 提案と共有を見せるか */
  showsSharing: boolean;
}

export const COMPANY_TARGET: TermsTarget = {
  path: "/translation/terms",
  cacheHead: TERMS_CACHE_HEAD,
  editableScope: "company",
  showsSharing: true,
};

export const SHARED_TARGET: TermsTarget = {
  path: "/super-admin/translation-terms",
  cacheHead: ["super-admin", "translation-terms"],
  editableScope: "shared",
  showsSharing: false,
};

/** 会社から出た提案1件。会社・人・メモは受け口が返さない */
export interface TermProposal {
  card_id: number;
  kind: TermKind;
  condition_definition_id: number | null;
  product_id: number | null;
  master_ja: string | null;
  master_en: string | null;
  words: Omit<TermWord, "id">[];
  updated_at: string;
}

export interface TermProposalList {
  items: TermProposal[];
  total: number;
}

/** 名前を決めるのに要る中身。カードと提案の両方が当てはまる */
export type NamedTerm = Pick<TermCard, "condition_definition_id" | "product_id" | "master_ja" | "master_en"> & {
  words: Omit<TermWord, "id">[];
};

/** 見ている中身が古くなった印。中身を閉じて一覧を取り直す */
export const STALE_CODES = new Set(["term_changed", "term_wrong_status", "term_not_found"]);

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

export const isLinked = (card: NamedTerm) => card.condition_definition_id !== null || card.product_id !== null;

/** その言語の正式な語（both はどちらの言語にも当たる） */
export function officialWord(card: NamedTerm, lang: "ja" | "en"): string {
  return card.words.find((w) => w.role === "official" && (w.lang === lang || w.lang === "both"))?.word ?? "";
}

/** 一覧と中身に出す名前。つないだカードはマスタの今の名前、つながないカードは正式な語 */
export function termName(card: NamedTerm, lang: "ja" | "en"): string {
  const master = lang === "ja" ? card.master_ja : card.master_en;
  return (isLinked(card) ? master : officialWord(card, lang)) || EMPTY_NAME;
}

/** 一覧の「ほかの言い方」の列の中身 */
export function aliasText(card: NamedTerm, separator: string): string {
  const words = card.words.filter((w) => w.role === "alias").map((w) => w.word);
  return words.join(separator) || EMPTY_NAME;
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
