/**
 * 全社共通の単位と同じ語を断られたときの文（ADR-1099）。
 * サーバーは 409 の detail を dict で返す。違う失敗のときは null。
 */
import type { TFunction } from "i18next";
import { ApiError } from "../../lib/api";

export interface SharedWordConflict {
  word: string;
  shared_unit: string;
  line?: number;
}

/** 1件の重なりを文にする（行番号があれば「n行目:」付き）。 */
export function sharedWordText(conflict: SharedWordConflict, t: TFunction): string {
  const values = { word: conflict.word, shared: conflict.shared_unit };
  return conflict.line === undefined
    ? t("unitSharedWord.conflict", values)
    : t("unitSharedWord.conflictLine", { ...values, line: conflict.line });
}

export function sharedWordConflictMessage(err: unknown, t: TFunction): string | null {
  if (!(err instanceof ApiError)) return null;
  const detail = err.responseDetail as (SharedWordConflict & { detail?: unknown }) | null | undefined;
  if (detail?.detail !== "unit_shared_word_conflict") return null;
  return sharedWordText(detail, t);
}
