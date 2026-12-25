/* eslint-disable local/no-japanese-literal -- テスト: 設計で決めた日本語の文言を検証する（ADR-1071） */
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { ApiError } from "../../lib/api";
import ja from "../../locales/ja.json";
import en from "../../locales/en.json";
import {
  TRANSLATION_ERROR_CODES,
  TRANSLATION_ERROR_KEYS,
  getTranslationErrorKey,
  getTranslationErrorKeyForCode,
} from "./translationError";

type Dict = { [key: string]: string | Dict };

function lookup(dict: Dict, dotted: string): string | undefined {
  const value = dotted.split(".").reduce<string | Dict | undefined>(
    (acc, key) => (acc && typeof acc === "object" ? acc[key] : undefined),
    dict,
  );
  return typeof value === "string" ? value : undefined;
}

const error = (status: number, code?: string) => new ApiError("raw server text", status, code ? { code } : "raw");

describe("getTranslationErrorKey", () => {
  it.each([
    [503, "translation_busy", "inbox.translationBusy"],
    [504, "translation_timeout", "inbox.translationTimeout"],
    [503, "translation_not_ready", "inbox.translationNotReady"],
    [413, "translation_too_long", "inbox.translationTooLong"],
    [502, "translation_failed", "inbox.translationError"],
    [429, "translation_budget_exceeded", "inbox.translationBudgetExceeded"],
    [503, "translation_key_rejected", "inbox.translationKeyRejected"],
    [503, "translation_quota", "inbox.translationQuota"],
  ])("%s %s → %s", (status, code, key) => {
    expect(getTranslationErrorKey(error(status, code))).toBe(key);
  });

  it("画面の待ち時間切れは時間切れの文", () => {
    const abort = new Error("aborted");
    abort.name = "AbortError";
    expect(getTranslationErrorKey(abort)).toBe("inbox.translationTimeout");
  });

  it("届かない・表に無い合図・合図の無い番号は「翻訳できませんでした」", () => {
    expect(getTranslationErrorKey(new TypeError("Failed to fetch"))).toBe("inbox.translationError");
    expect(getTranslationErrorKey(error(400, "unsupported_language"))).toBe("inbox.translationError");
    expect(getTranslationErrorKey(error(500))).toBe("inbox.translationError");
    expect(getTranslationErrorKey(error(429))).toBe("inbox.translationError");
  });

  it("422 は送った文が 5,000 字を超える時だけ「長すぎる」", () => {
    expect(getTranslationErrorKey(error(422), "あ".repeat(5001))).toBe("inbox.translationTooLong");
    expect(getTranslationErrorKey(error(422), "あ".repeat(5000))).toBe("inbox.translationError");
    expect(getTranslationErrorKey(error(422), "😀".repeat(5000))).toBe("inbox.translationError");
    expect(getTranslationErrorKey(error(422))).toBe("inbox.translationError");
  });

  it("全部の合図の行き先がキーの一覧にある", () => {
    for (const code of TRANSLATION_ERROR_CODES) {
      expect(TRANSLATION_ERROR_KEYS as readonly string[]).toContain(getTranslationErrorKeyForCode(code));
    }
  });
});

describe("サーバーの合図との突き合わせ", () => {
  // CI の frontend 試験は repo 全体を取り出し、frontend で動く（前例: discordConnectError.test.ts）
  const source = readFileSync("../backend/app/services/translation_errors.py", "utf8");
  const found = new Set<string>();
  for (const m of source.matchAll(/"(translation_[a-z_]+)"/g)) found.add(m[1]);

  it("サーバーの合図と画面の表に過不足が無い", () => {
    expect([...found].sort()).toEqual([...TRANSLATION_ERROR_CODES].sort());
  });

  it("受け口は合図の文字列を直に書かない（正本は translation_errors.py）", () => {
    for (const path of ["../backend/app/routers/translation.py", "../backend/app/routers/leads.py"]) {
      const router = readFileSync(path, "utf8");
      for (const code of TRANSLATION_ERROR_CODES) expect(router).not.toContain(`"${code}"`);
    }
  });
});

describe("i18n", () => {
  it("全キーが ja / en にある（空でない）", () => {
    for (const key of TRANSLATION_ERROR_KEYS) {
      expect(lookup(ja as Dict, key), `ja:${key}`).toBeTruthy();
      expect(lookup(en as Dict, key), `en:${key}`).toBeTruthy();
    }
  });

  it("ja の文は設計の表のとおり（design.md §3-3）", () => {
    const j = ja as Dict;
    expect(lookup(j, "inbox.translationBusy")).toBe("翻訳が混み合っています。少し待ってからもう一度押してください");
    expect(lookup(j, "inbox.translationTimeout")).toBe("翻訳に時間がかかりすぎました。もう一度押してください");
    expect(lookup(j, "inbox.translationNotReady")).toBe("いま翻訳を使えません。管理者に知らせてください");
    expect(lookup(j, "inbox.translationTooLong")).toBe("文が長すぎて翻訳できません。短く分けてください");
    expect(lookup(j, "inbox.translationError")).toBe(
      "翻訳できませんでした。もう一度押してください。続く時は管理者に知らせてください",
    );
    expect(lookup(j, "inbox.translationBudgetExceeded")).toBe("今月の翻訳の上限に達しました。管理者に知らせてください");
  });
});
