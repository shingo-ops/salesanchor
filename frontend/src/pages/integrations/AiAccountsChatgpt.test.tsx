/* eslint-disable local/no-japanese-literal -- テスト: 試験の名前を日本語で書く（前例 translationError.test.ts） */
/**
 * ADR-1096 便 D: 月額の ChatGPT のカード（状態・ログインの開始と完了・取り消し・失敗・期限切れ・409・429・
 * 容器に届かない・解除・開けないアドレス・権限なし）。コードとアドレスは作り物。
 */
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AiAccountsPage from "./AiAccountsPage";
import { api, ApiError } from "../../lib/api";
import { queryClient } from "../../lib/query/apiQuery";
import en from "../../locales/en.json";
import ja from "../../locales/ja.json";

vi.mock("../../contexts/AuthContext", () => ({
  useAuth: () => ({ user: { uid: "uid-A" }, loading: false }),
}));
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, params?: Record<string, string>) => (params?.time ? `${key}:${params.time}` : key),
  }),
  initReactI18next: { type: "3rdParty", init: () => {} },
}));
vi.mock("../../components/PageLayout", () => ({
  PageLayout: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

const CODE = "TEST-CODE1";
const URL_OK = "https://auth.openai.com/codex/device";
const START = { verification_url: URL_OK, user_code: CODE, expires_in_seconds: 900 };
const page = (chatgpt: unknown, canManage = true) => ({
  translation: { provider: "codex", model: "gpt-5.6-terra" },
  gemini: { source: "shared", hint: null, verified_at: null, updated_at: null },
  openai: { source: "none", hint: null, verified_at: null, updated_at: null },
  can_manage: canManage,
  chatgpt,
});
const state = (value: string, over: Record<string, unknown> = {}) => ({
  state: value,
  same_as_shared: false,
  login_pending: false,
  ...over,
});

let pageAnswer: unknown;
let statusAnswers: unknown[];

function mockApi() {
  const get = vi.spyOn(api, "get").mockImplementation((path: string) => {
    if (path === "/integrations/ai") return Promise.resolve(pageAnswer as never);
    // 使える AI の一覧の口（このファイルの試験の対象外なので、取れないと答える）
    if (path === "/integrations/ai/chatgpt/models") return Promise.resolve({ available: false, plan: null, uses: [] } as never);
    const next = statusAnswers.length > 1 ? statusAnswers.shift() : statusAnswers[0];
    return next instanceof Error ? Promise.reject(next) : Promise.resolve(next as never);
  });
  return { get };
}

const statusCalls = (get: ReturnType<typeof mockApi>["get"]) =>
  get.mock.calls.filter((c) => c[0] === "/integrations/ai/chatgpt/login").length;

/** 偽の時計を進めて、たまった約束も流す */
const tick = async (ms = 0) => {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
};

async function show() {
  const view = render(
    <MemoryRouter>
      <AiAccountsPage />
    </MemoryRouter>,
  );
  await tick();
  return view;
}

const card = () => screen.getByRole("region", { name: "aiAccounts.chatgptTitle" });
const button = (name: string) => within(card()).queryByRole("button", { name });
const press = async (name: string) => {
  fireEvent.click(within(card()).getByRole("button", { name }));
  await tick();
};
const has = (key: string) => within(card()).queryByText(key) !== null;

beforeEach(() => {
  vi.useFakeTimers();
  queryClient.clear();
  pageAnswer = page(state("shared"));
  statusAnswers = [{ status: "pending" }];
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("ChatGPT のカード", () => {
  it("月額の対象でない会社にはカードを出さない", async () => {
    pageAnswer = page(null);
    mockApi();
    await show();
    expect(screen.getByText("aiAccounts.openaiTitle")).toBeTruthy();
    expect(screen.queryByText("aiAccounts.chatgptTitle")).toBeNull();
  });

  it.each([
    ["own", "aiAccounts.chatgptStateOwn", true],
    ["own_unready", "aiAccounts.chatgptStateOwnUnready", true],
    ["shared", "aiAccounts.chatgptStateShared", false],
    ["none", "aiAccounts.chatgptStateNone", false],
    ["unknown", "aiAccounts.chatgptStateUnknown", false],
  ])("状態 %s を出し、解除は登録がある時だけ", async (value, key, removable) => {
    pageAnswer = page(state(value));
    mockApi();
    await show();
    expect(has(key)).toBe(true);
    expect(button("aiAccounts.chatgptRemove") !== null).toBe(removable);
    expect(has("aiAccounts.chatgptSameAsShared")).toBe(false);
  });

  it("共通と同じアカウントの時は注意を出す（止めない）", async () => {
    pageAnswer = page(state("own", { same_as_shared: true }));
    mockApi();
    await show();
    expect(has("aiAccounts.chatgptSameAsShared")).toBe(true);
    expect(button("aiAccounts.chatgptLogin")).not.toBeNull();
  });

  it("権限が無い人は読むだけ", async () => {
    pageAnswer = page(state("own"), false);
    mockApi();
    await show();
    expect(has("aiAccounts.chatgptStateOwn")).toBe(true);
    expect(within(card()).queryAllByRole("button")).toHaveLength(0);
  });

  it("開始: アドレスとコードと残り時間を出し、3秒おきに確かめ、完了で「登録した」を出す", async () => {
    const { get } = mockApi();
    const post = vi.spyOn(api, "post").mockResolvedValue(START);
    statusAnswers = [{ status: "pending" }, { status: "completed" }];
    await show();
    await press("aiAccounts.chatgptLogin");
    expect(post).toHaveBeenCalledWith("/integrations/ai/chatgpt/login", {});
    const link = within(card()).getByRole("link", { name: "aiAccounts.chatgptOpen" });
    expect(link.getAttribute("href")).toBe(URL_OK);
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(has(CODE)).toBe(true);
    expect(has("aiAccounts.chatgptRemaining:15:00")).toBe(true);
    expect(statusCalls(get)).toBe(0);
    await tick(2999);
    expect(statusCalls(get)).toBe(0);
    await tick(1);
    expect(statusCalls(get)).toBe(1);
    expect(has("aiAccounts.chatgptRemaining:14:57")).toBe(true);
    pageAnswer = page(state("own"));
    await tick(3000);
    expect(statusCalls(get)).toBe(2);
    await tick(1); // 読み直した写しを画面へ知らせる分
    expect(has("aiAccounts.chatgptRegistered")).toBe(true);
    expect(has(CODE)).toBe(false);
    expect(has("aiAccounts.chatgptStateOwn")).toBe(true);
    await tick(10_000);
    expect(statusCalls(get)).toBe(2);
  });

  it.each([
    ["failed", "aiAccounts.chatgptFailed"],
    ["expired", "aiAccounts.chatgptExpired"],
    ["none", "aiAccounts.chatgptRestart"],
  ])("状態 %s になったら理由を出して確かめを止める", async (status, key) => {
    const { get } = mockApi();
    vi.spyOn(api, "post").mockResolvedValue(START);
    statusAnswers = [{ status }];
    await show();
    await press("aiAccounts.chatgptLogin");
    await tick(3000);
    expect(has(key)).toBe(true);
    expect(has(CODE)).toBe(false);
    await tick(9000);
    expect(statusCalls(get)).toBe(1);
  });

  it.each([
    [409, "login_in_progress", "aiAccounts.chatgptInProgress"],
    [429, "rate_limited", "aiAccounts.errorRateLimited"],
    [502, "login_failed", "aiAccounts.chatgptFailed"],
    [503, "not_ready", "aiAccounts.chatgptNotReady"],
  ])("開始の失敗 %s %s は決まった文を出し、生の文は出さない", async (status, code, key) => {
    // 開始の失敗の後に状態を1回読むので、自社の手続きが無い時の答えにする
    statusAnswers = [{ status: "none" }];
    mockApi();
    vi.spyOn(api, "post").mockRejectedValue(new ApiError("raw server text", status, { code }));
    await show();
    await press("aiAccounts.chatgptLogin");
    expect(has(key)).toBe(true);
    expect(has("raw server text")).toBe(false);
  });

  it("確かめの途中で容器に届かない時は出し、確かめを続ける", async () => {
    const { get } = mockApi();
    vi.spyOn(api, "post").mockResolvedValue(START);
    statusAnswers = [new ApiError("raw", 503, { code: "not_ready" }), { status: "pending" }];
    await show();
    await press("aiAccounts.chatgptLogin");
    await tick(3000);
    expect(has("aiAccounts.chatgptNotReady")).toBe(true);
    await tick(3000);
    expect(statusCalls(get)).toBe(2);
    expect(has("aiAccounts.chatgptNotReady")).toBe(false);
  });

  it("画面を閉じたら確かめを止める", async () => {
    const { get } = mockApi();
    vi.spyOn(api, "post").mockResolvedValue(START);
    const view = await show();
    await press("aiAccounts.chatgptLogin");
    await tick(3000);
    view.unmount();
    await tick(12_000);
    expect(statusCalls(get)).toBe(1);
  });

  it("途中で画面を開き直した時は、コードを出さずに途中と出し、取り消せる", async () => {
    pageAnswer = page(state("shared", { login_pending: true }));
    const { get } = mockApi();
    await show();
    expect(has("aiAccounts.chatgptPending")).toBe(true);
    expect(button("aiAccounts.chatgptCancel")).not.toBeNull();
    await tick(3000);
    expect(statusCalls(get)).toBe(1);
  });

  it.each([
    ["none", "aiAccounts.chatgptCanceled"],
    ["completed", "aiAccounts.chatgptRegistered"],
  ])("取り消しの答えが %s の時の文", async (status, key) => {
    mockApi();
    const post = vi.spyOn(api, "post").mockImplementation((path: string) =>
      Promise.resolve((path.endsWith("/cancel") ? { status } : START) as never),
    );
    await show();
    await press("aiAccounts.chatgptLogin");
    await press("aiAccounts.chatgptCancel");
    expect(post).toHaveBeenCalledWith("/integrations/ai/chatgpt/login/cancel", {});
    expect(has(key)).toBe(true);
    expect(has(CODE)).toBe(false);
  });

  it.each([
    "http://auth.openai.com/device",
    "https://openai.com.example.test/device",
    "https://evilopenai.com/device",
    "javascript:alert(1)",
  ])("開けないアドレス %s は失敗にして、ログインを取り消す", async (url) => {
    mockApi();
    const post = vi.spyOn(api, "post").mockImplementation((path: string) =>
      Promise.resolve((path.endsWith("/cancel") ? { status: "none" } : { ...START, verification_url: url }) as never),
    );
    await show();
    await press("aiAccounts.chatgptLogin");
    expect(has("aiAccounts.chatgptUnsafeUrl")).toBe(true);
    expect(within(card()).queryByRole("link")).toBeNull();
    expect(has(CODE)).toBe(false);
    expect(post).toHaveBeenCalledWith("/integrations/ai/chatgpt/login/cancel", {});
  });

  it("chatgpt.com の下の名前は開ける", async () => {
    mockApi();
    vi.spyOn(api, "post").mockResolvedValue({ ...START, verification_url: "https://auth.chatgpt.com/device" });
    await show();
    await press("aiAccounts.chatgptLogin");
    expect(within(card()).getByRole("link").getAttribute("href")).toBe("https://auth.chatgpt.com/device");
  });

  const removeByDialog = async () => {
    await press("aiAccounts.chatgptRemove");
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("aiAccounts.chatgptRemoveMessage")).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "aiAccounts.chatgptRemove" }));
    await tick();
  };

  it("解除は確認してから、110秒待つ形で送り、待つ間の表示を出す", async () => {
    pageAnswer = page(state("own"));
    const { get } = mockApi();
    let done: () => void = () => {};
    const del = vi.spyOn(api, "delete").mockReturnValue(new Promise<void>((resolve) => (done = resolve)));
    await show();
    await removeByDialog();
    expect(del).toHaveBeenCalledWith("/integrations/ai/chatgpt", 110_000);
    expect(has("aiAccounts.chatgptRemoving")).toBe(true);
    const reads = get.mock.calls.length;
    pageAnswer = page(state("shared"));
    done();
    await tick();
    expect(get.mock.calls.length).toBeGreaterThan(reads);
    expect(has("aiAccounts.chatgptRemoved")).toBe(true);
    expect(has("aiAccounts.chatgptStateShared")).toBe(true);
  });

  it.each([
    [new ApiError("raw", 429, { code: "busy" }), "aiAccounts.chatgptBusy"],
    [new ApiError("raw", 504, { code: "timeout" }), "aiAccounts.chatgptTimeout"],
    [Object.assign(new Error("aborted"), { name: "AbortError" }), "aiAccounts.chatgptTimeout"],
  ])("解除の失敗・途中で切れた時は状態を読み直す (%#)", async (error, key) => {
    pageAnswer = page(state("own"));
    const { get } = mockApi();
    vi.spyOn(api, "delete").mockRejectedValue(error);
    await show();
    const reads = get.mock.calls.length;
    await removeByDialog();
    expect(has(key)).toBe(true);
    expect(get.mock.calls.length).toBeGreaterThan(reads);
  });

  const aborted = () => Object.assign(new Error("aborted"), { name: "AbortError" });

  it("時間切れ: 開始はその操作の文を出す", async () => {
    statusAnswers = [{ status: "none" }];
    mockApi();
    vi.spyOn(api, "post").mockRejectedValue(aborted());
    await show();
    await press("aiAccounts.chatgptLogin");
    expect(has("aiAccounts.chatgptStartTimeout")).toBe(true);
    expect(has("aiAccounts.chatgptTimeout")).toBe(false);
  });

  it("時間切れ: 状態の確かめはその操作の文を出し、確かめ直す", async () => {
    const { get } = mockApi();
    vi.spyOn(api, "post").mockResolvedValue(START);
    statusAnswers = [aborted(), { status: "pending" }];
    await show();
    await press("aiAccounts.chatgptLogin");
    await tick(3000);
    expect(has("aiAccounts.chatgptCheckTimeout")).toBe(true);
    expect(has("aiAccounts.chatgptTimeout")).toBe(false);
    await tick(3000);
    expect(statusCalls(get)).toBe(2);
  });

  it("時間切れ: 取り消しはその操作の文を出し、もう一度取り消せる", async () => {
    mockApi();
    vi.spyOn(api, "post").mockImplementation((path: string) =>
      path.endsWith("/cancel") ? Promise.reject(aborted()) : Promise.resolve(START as never),
    );
    await show();
    await press("aiAccounts.chatgptLogin");
    await press("aiAccounts.chatgptCancel");
    expect(has("aiAccounts.chatgptCancelTimeout")).toBe(true);
    expect(has("aiAccounts.chatgptTimeout")).toBe(false);
    expect(button("aiAccounts.chatgptCancel")).not.toBeNull();
  });

  it.each([
    ["409 で pending", () => new ApiError("raw", 409, { code: "login_in_progress" }), { status: "pending" }, null],
    [
      "409 で none",
      () => new ApiError("raw", 409, { code: "login_in_progress" }),
      { status: "none" },
      "aiAccounts.chatgptInProgress",
    ],
    ["返事が無く pending", aborted, { status: "pending" }, null],
    ["返事が無く読めない", aborted, new Error("down"), "aiAccounts.chatgptStartTimeout"],
  ])("開始の失敗の後に状態を1回読む: %s", async (_name, error, answer, errorKey) => {
    statusAnswers = [answer];
    const { get } = mockApi();
    vi.spyOn(api, "post").mockRejectedValue(error());
    await show();
    await press("aiAccounts.chatgptLogin");
    expect(statusCalls(get)).toBe(1);
    expect(has("aiAccounts.chatgptPending")).toBe(errorKey === null);
    expect(button("aiAccounts.chatgptCancel") !== null).toBe(errorKey === null);
    expect(button("aiAccounts.chatgptLogin") !== null).toBe(errorKey !== null);
    expect(card().querySelector(".error-message")?.textContent ?? null).toBe(errorKey);
  });

  it("状態を読み終わるまで開始のボタンは押せない", async () => {
    const get = vi.spyOn(api, "get").mockImplementation((path: string) =>
      path === "/integrations/ai" ? Promise.resolve(pageAnswer as never) : new Promise<never>(() => {}),
    );
    vi.spyOn(api, "post").mockRejectedValue(aborted());
    await show();
    await press("aiAccounts.chatgptLogin");
    expect(get).toHaveBeenCalledWith("/integrations/ai/chatgpt/login");
    expect((button("aiAccounts.chatgptLogin") as HTMLButtonElement).disabled).toBe(true);
  });

  it("文の鍵は ja と en の両方にある", () => {
    const keys = [
      "Title", "Hint", "StateOwn", "StateOwnUnready", "StateShared", "StateNone", "StateUnknown", "SameAsShared",
      "Login", "Open", "Code", "Remaining", "Pending", "Cancel", "Canceled", "Registered", "Failed", "Expired",
      "Restart", "InProgress", "NotReady", "UnsafeUrl", "Remove", "RemoveTitle", "RemoveMessage", "Removing",
      "Removed", "Busy", "Timeout", "StartTimeout", "CheckTimeout", "CancelTimeout",
    ].map((k) => `chatgpt${k}`);
    for (const dict of [ja, en]) {
      const own = dict.aiAccounts as Record<string, string>;
      expect(keys.filter((k) => !own[k])).toEqual([]);
    }
  });
});
