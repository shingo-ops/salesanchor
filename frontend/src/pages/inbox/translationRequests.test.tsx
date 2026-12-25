/* eslint-disable local/no-japanese-literal -- テスト: 試験の名前を日本語で書く */
import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";
import { requestOutboundPreview, translateMessage, TRANSLATION_TIMEOUT_MS } from "../../lib/messages";
import { OutboundTranslationPreview } from "./OutboundTranslationPreview";
import { getTranslationErrorKey } from "./translationError";

vi.mock("../../lib/auth/selfAuth", () => ({
  getAccessToken: vi.fn().mockResolvedValue("test-token"),
  selfRefresh: vi.fn(),
  expireSession: vi.fn(),
}));

/** 指定の時間のあとに返事をする fetch（待ち時間切れの中断にも応じる） */
function slowFetch(ms: number, status: number, body: unknown) {
  return vi.fn((_url: string, init: RequestInit) =>
    new Promise<Response>((resolve, reject) => {
      const timer = setTimeout(() => resolve(new Response(JSON.stringify(body), { status })), ms);
      init.signal?.addEventListener("abort", () => {
        clearTimeout(timer);
        const err = new Error("aborted");
        err.name = "AbortError";
        reject(err);
      });
    }),
  );
}

const CALLS = [
  ["button", () => translateMessage(1, "m1", "ja")],
  ["preview", () => requestOutboundPreview("draft", 1, "en")],
] as const;

describe("翻訳の待ち時間", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("は 100 秒", () => expect(TRANSLATION_TIMEOUT_MS).toBe(100_000));

  it.each(CALLS)("%s: 30 秒かかる答えでも訳が出る", async (_name, call) => {
    vi.stubGlobal("fetch", slowFetch(30_000, 200, { translated_text: "ok" }));
    const result = call();
    await vi.advanceTimersByTimeAsync(30_000);
    await expect(result).resolves.toEqual({ translated_text: "ok" });
  });

  it.each(CALLS)("%s: 100 秒を超えると時間切れの文", async (_name, call) => {
    vi.stubGlobal("fetch", slowFetch(200_000, 200, {}));
    const result = call().catch((err: unknown) => getTranslationErrorKey(err));
    await vi.advanceTimersByTimeAsync(100_000);
    await expect(result).resolves.toBe("inbox.translationTimeout");
  });
});

describe("英訳の画面の失敗の文", () => {
  afterEach(() => vi.unstubAllGlobals());

  const view = (draftText: string) =>
    render(
      <OutboundTranslationPreview
        leadId={1}
        draftText={draftText}
        onConfirmedSend={vi.fn()}
        onClose={vi.fn()}
        disabled={false}
      />,
    );

  it.each([
    [503, { code: "translation_busy" }, "inbox.translationBusy"],
    [503, { code: "translation_not_ready" }, "inbox.translationNotReady"],
    [502, { code: "translation_failed" }, "inbox.translationError"],
    [429, { code: "translation_budget_exceeded" }, "inbox.translationBudgetExceeded"],
  ])("%s %o は表の文を出し、生の文を出さない", async (status, detail, key) => {
    await i18n.changeLanguage("en");
    vi.stubGlobal("fetch", slowFetch(0, status, { detail }));
    view("draft");
    expect((await screen.findByRole("alert")).textContent).toBe(i18n.t(key));
  });

  it("画面からサーバーに届かない時も表の文", async () => {
    await i18n.changeLanguage("en");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    view("draft");
    expect((await screen.findByRole("alert")).textContent).toBe(i18n.t("inbox.translationError"));
  });
});
