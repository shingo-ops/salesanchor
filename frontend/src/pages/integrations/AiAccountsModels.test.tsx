/* eslint-disable local/no-japanese-literal -- テスト: 試験の名前を日本語で書く（前例 translationError.test.ts） */
/**
 * ADR-1096: ログインした ChatGPT で使える AI を画面で見て選ぶ（chatgpt-model-select の design.md §5）。
 * 契約の種類・使える AI・未確認の印・取得中・取得できない・理由つきで選べない・5分覚える・切り替え中・緑の帯。
 * モデルの名前は作り物。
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
    t: (key: string, params?: Record<string, string>) => {
      if (key === "aiAccounts.useAi") return `${params?.provider}/${params?.model}`;
      if (key === "aiAccounts.modelUnverified") return `${params?.ai}[unverified]`;
      if (key === "aiAccounts.changeConfirm") return `${key}:${params?.from}>${params?.to}`;
      if (key === "aiAccounts.choiceDisabled") return `${params?.ai}:${params?.reason}`;
      if (key === "aiAccounts.chatgptPlan") return `${key}:${params?.plan}`;
      return key;
    },
  }),
  initReactI18next: { type: "3rdParty", init: () => {} },
}));
vi.mock("../../components/PageLayout", () => ({
  PageLayout: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

const PAGE = "/integrations/ai";
const MODELS = "/integrations/ai/chatgpt/models";

const aiUse = (use_key: string, provider: string, model: string, choices: unknown[]) => ({
  use_key,
  provider,
  model,
  uses_default: false,
  account: "own",
  changeable: true,
  choices,
});
const choice = (provider: string, model: string, reason: string | null = null) => ({ provider, model, reason });
const page = (state = "own", canManage = true) => ({
  translation: { provider: "codex", model: "model-a" },
  gemini: { source: "shared", hint: null, verified_at: null, updated_at: null },
  openai: { source: "none", hint: null, verified_at: null, updated_at: null },
  can_manage: canManage,
  chatgpt: { state, same_as_shared: false, login_pending: false },
  uses: [
    aiUse("translation", "codex", "model-a", [choice("gemini", "model-g"), choice("codex", "model-a")]),
    aiUse("secretary", "codex", "model-old", [choice("codex", "model-old"), choice("claude", "model-s")]),
  ],
});
const option = (model: string, name: string, verified = false, reason: string | null = null) => ({
  model,
  name,
  verified,
  reason,
});
const models = (over: Record<string, unknown> = {}) => ({
  available: true,
  plan: "plus",
  uses: [
    { use_key: "translation", choices: [option("model-a", "Model A", true), option("model-n", "Model N")] },
    {
      use_key: "secretary",
      choices: [option("model-old", "model-old", true, "model_unavailable"), option("model-n", "Model N")],
    },
  ],
  ...over,
});

let pageAnswer: unknown;
let modelsAnswer: () => Promise<unknown>;

function mockApi() {
  return vi.spyOn(api, "get").mockImplementation((path: string) => {
    if (path === PAGE) return Promise.resolve(pageAnswer as never);
    if (path === MODELS) return modelsAnswer() as never;
    return Promise.resolve({ status: "completed" } as never);
  });
}
const modelCalls = (get: ReturnType<typeof mockApi>) => get.mock.calls.filter((c) => c[0] === MODELS);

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
  await tick(1);
  return view;
}
const card = () => screen.getByRole("region", { name: "aiAccounts.chatgptTitle" });
const row = (name: string) => screen.getByText(name).closest("tr") as HTMLElement;
const openUse = async (name: string) => {
  fireEvent.click(within(row(name)).getByRole("button", { name: "aiAccounts.change" }));
  await tick();
  return screen.getByRole("dialog");
};
const options = (dialog: HTMLElement) => within(dialog).getAllByRole("option") as HTMLOptionElement[];
const pick = (dialog: HTMLElement, value: string) =>
  fireEvent.change(within(dialog).getByLabelText("aiAccounts.selectAi"), { target: { value } });
const saveButton = (dialog: HTMLElement) =>
  within(dialog).getByRole("button", { name: "aiAccounts.change" }) as HTMLButtonElement;

beforeEach(() => {
  vi.useFakeTimers();
  queryClient.clear();
  pageAnswer = page();
  modelsAnswer = () => Promise.resolve(models());
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("ChatGPT の欄の契約と使える AI", () => {
  it("契約の種類と使える AI を出し、未確認の印を付ける。一覧の口には 40 秒を渡す", async () => {
    const get = mockApi();
    await show();
    expect(modelCalls(get)).toEqual([[MODELS, 40_000]]);
    expect(within(card()).getByText("aiAccounts.chatgptPlan:aiAccounts.planPlus")).toBeTruthy();
    expect(within(card()).getByText("aiAccounts.chatgptPlanNote")).toBeTruthy();
    expect(within(card()).getByText("Model A")).toBeTruthy();
    expect(within(card()).getByText("Model N[unverified]")).toBeTruthy();
    // 今の担当で一覧に無い物は「使える AI」に数えない
    expect(within(card()).queryByText(/model-old/)).toBeNull();
  });

  it.each([
    ["mystery_plan", "aiAccounts.planOther"],
    [null, "aiAccounts.planUnknown"],
  ])("契約の種類 %s は %s", async (plan, key) => {
    modelsAnswer = () => Promise.resolve(models({ plan }));
    mockApi();
    await show();
    expect(within(card()).getByText(`aiAccounts.chatgptPlan:${key}`)).toBeTruthy();
  });

  it("取得中は読み込みの印を出し、選択欄は今の選択肢のまま", async () => {
    modelsAnswer = () => new Promise(() => {});
    mockApi();
    await show();
    expect(within(card()).getByRole("status", { name: "aiAccounts.chatgptModelsLoading" })).toBeTruthy();
    const dialog = await openUse("aiAccounts.useTranslation");
    expect(within(dialog).getByRole("status", { name: "aiAccounts.chatgptModelsLoading" })).toBeTruthy();
    expect(options(dialog).map((o) => o.value)).toEqual(["gemini|model-g", "codex|model-a"]);
  });

  it.each([
    ["サーバーが取れないと答える", () => Promise.resolve(models({ available: false, plan: null, uses: [] }))],
    ["通信が失敗する", () => Promise.reject(new ApiError("raw server text", 500, "raw"))],
  ])("取得できない（%s）時はそう出し、生の文は出さない", async (_name, answer) => {
    modelsAnswer = answer;
    mockApi();
    await show();
    expect(within(card()).getByText("aiAccounts.chatgptModelsUnavailable")).toBeTruthy();
    expect(within(card()).queryByText(/chatgptPlan/)).toBeNull();
    expect(screen.queryByText("raw server text")).toBeNull();
    const dialog = await openUse("aiAccounts.useTranslation");
    expect(within(dialog).getByText("aiAccounts.chatgptModelsUnavailable")).toBeTruthy();
    expect(options(dialog).map((o) => o.value)).toEqual(["gemini|model-g", "codex|model-a"]);
  });

  it.each([
    ["権限なし", page("own", false)],
    ["未ログイン", page("none")],
    ["登録に不備", page("own_unready")],
  ])("%s の時は一覧を取りに行かない", async (_name, answer) => {
    pageAnswer = answer;
    const get = mockApi();
    await show();
    expect(modelCalls(get)).toHaveLength(0);
    expect(within(card()).queryByText("aiAccounts.chatgptModels")).toBeNull();
  });
});

describe("選択欄", () => {
  it("一覧の AI を名前で出し、未確認の印は確認の文にも出す", async () => {
    mockApi();
    await show();
    const dialog = await openUse("aiAccounts.useTranslation");
    expect(options(dialog).map((o) => [o.value, o.textContent])).toEqual([
      ["gemini|model-g", "aiAccounts.providerGemini/model-g"],
      ["codex|model-a", "aiAccounts.providerCodex/Model A"],
      ["codex|model-n", "aiAccounts.providerCodex/Model N[unverified]"],
    ]);
    pick(dialog, "codex|model-n");
    expect(
      within(dialog).getByText(
        "aiAccounts.changeConfirm:aiAccounts.providerCodex/model-a>aiAccounts.providerCodex/Model N[unverified]",
      ),
    ).toBeTruthy();
  });

  it("今の AI が一覧に無い時は画面に出し、理由つきで選べない", async () => {
    mockApi();
    await show();
    expect(within(row("aiAccounts.useSecretary")).getByText("aiAccounts.modelMissingNow")).toBeTruthy();
    expect(within(row("aiAccounts.useTranslation")).queryByText("aiAccounts.modelMissingNow")).toBeNull();
    const dialog = await openUse("aiAccounts.useSecretary");
    const current = options(dialog).find((o) => o.value === "codex|model-old") as HTMLOptionElement;
    expect(current.disabled).toBe(true);
    expect(current.textContent).toBe("aiAccounts.providerCodex/model-old:aiAccounts.reasonModelUnavailable");
    expect(options(dialog).map((o) => o.value)).toEqual(["codex|model-old", "codex|model-n", "claude|model-s"]);
  });

  it("切り替え中は「試しています」と出して押せなくし、100 秒を渡す", async () => {
    const get = mockApi();
    let finish: () => void = () => {};
    const put = vi.spyOn(api, "put").mockImplementation(
      () => new Promise((resolve) => (finish = () => resolve(undefined as never))),
    );
    await show();
    const dialog = await openUse("aiAccounts.useTranslation");
    pick(dialog, "codex|model-n");
    expect(within(dialog).queryByText("aiAccounts.useTesting")).toBeNull();
    fireEvent.click(saveButton(dialog));
    await tick();
    expect(put).toHaveBeenCalledWith(`${PAGE}/uses/translation`, { provider: "codex", model: "model-n" }, 100_000);
    expect(within(dialog).getByText("aiAccounts.useTesting")).toBeTruthy();
    expect(saveButton(dialog).disabled).toBe(true);
    await act(async () => finish());
    await tick(1);
    expect(screen.queryByRole("dialog")).toBeNull();
    // 切り替えの後は一覧を取り直さない（画面側で 5 分覚える）
    expect(modelCalls(get)).toHaveLength(1);
  });

  it.each([
    [new ApiError("raw server text", 409, { code: "model_test_failed" }), "aiAccounts.useErrorModelTestFailed"],
    [new ApiError("raw server text", 409, { code: "busy" }), "aiAccounts.useErrorBusy"],
    [Object.assign(new Error("raw server text"), { name: "AbortError" }), "aiAccounts.useErrorTimeout"],
  ])("失敗 %s は次にすることを出す", async (error, key) => {
    mockApi();
    vi.spyOn(api, "put").mockRejectedValue(error);
    await show();
    const dialog = await openUse("aiAccounts.useTranslation");
    pick(dialog, "codex|model-n");
    fireEvent.click(saveButton(dialog));
    await tick();
    await tick(1);
    expect(within(dialog).getByText(key)).toBeTruthy();
    expect(screen.queryByText("raw server text")).toBeNull();
  });
});

describe("一覧を覚える時間", () => {
  it("5分は開き直しても取り直さず、過ぎたら取り直す", async () => {
    const get = mockApi();
    (await show()).unmount();
    await tick(4 * 60_000);
    (await show()).unmount();
    expect(modelCalls(get)).toHaveLength(1);
    await tick(2 * 60_000);
    await show();
    expect(modelCalls(get)).toHaveLength(2);
  });

  it("取れなかった答えは覚えない。開き直すと取り直し、取り直す間は読み込みの印を出す", async () => {
    modelsAnswer = () => Promise.resolve(models({ available: false, plan: null, uses: [] }));
    const get = mockApi();
    (await show()).unmount();
    expect(modelCalls(get)).toHaveLength(1);
    let finish: () => void = () => {};
    modelsAnswer = () => new Promise((resolve) => (finish = () => resolve(models())));
    await show();
    expect(modelCalls(get)).toHaveLength(2);
    expect(within(card()).getByRole("status", { name: "aiAccounts.chatgptModelsLoading" })).toBeTruthy();
    await act(async () => finish());
    await tick(1);
    expect(within(card()).getByText("Model A")).toBeTruthy();
  });

  it("ログインの解除の後は取り直し、前の一覧を出し続けない", async () => {
    const get = mockApi();
    vi.spyOn(api, "delete").mockResolvedValue(undefined);
    await show();
    modelsAnswer = () => new Promise(() => {});
    fireEvent.click(within(card()).getByRole("button", { name: "aiAccounts.chatgptRemove" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "aiAccounts.chatgptRemove" }));
    await tick();
    await tick(1);
    expect(modelCalls(get)).toHaveLength(2);
    expect(within(card()).queryByText("Model A")).toBeNull();
    expect(within(card()).getByRole("status", { name: "aiAccounts.chatgptModelsLoading" })).toBeTruthy();
  });

  it("ログインの登録の後は取り直す", async () => {
    const get = mockApi();
    vi.spyOn(api, "post").mockResolvedValue({
      verification_url: "https://auth.openai.com/codex/device",
      user_code: "TEST-CODE1",
      expires_in_seconds: 900,
    });
    await show();
    fireEvent.click(within(card()).getByRole("button", { name: "aiAccounts.chatgptLogin" }));
    await tick();
    await tick(3000);
    await tick(1);
    expect(within(card()).getByText("aiAccounts.chatgptRegistered")).toBeTruthy();
    expect(modelCalls(get)).toHaveLength(2);
  });
});

describe("緑の帯はボタンの並びの中", () => {
  const inActions = (text: string) => screen.getByText(text).parentElement?.classList.contains("form-actions");

  it("鍵のカード", async () => {
    mockApi();
    vi.spyOn(api, "put").mockResolvedValue({});
    await show();
    fireEvent.change(screen.getByLabelText("aiAccounts.keyLabel"), { target: { value: "fixture-key-000000" } });
    fireEvent.click(
      within(screen.getByRole("region", { name: "aiAccounts.geminiTitle" })).getByRole("button", {
        name: "aiAccounts.save",
      }),
    );
    await tick();
    await tick(1);
    expect(inActions("aiAccounts.saved")).toBe(true);
  });

  it("ChatGPT のカード", async () => {
    mockApi();
    vi.spyOn(api, "delete").mockResolvedValue(undefined);
    await show();
    fireEvent.click(within(card()).getByRole("button", { name: "aiAccounts.chatgptRemove" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "aiAccounts.chatgptRemove" }));
    await tick();
    await tick(1);
    expect(inActions("aiAccounts.chatgptRemoved")).toBe(true);
  });

  it("使い所の表", async () => {
    mockApi();
    vi.spyOn(api, "put").mockResolvedValue(undefined);
    await show();
    const dialog = await openUse("aiAccounts.useTranslation");
    pick(dialog, "gemini|model-g");
    fireEvent.click(saveButton(dialog));
    await tick();
    await tick(1);
    expect(inActions("aiAccounts.useSaved")).toBe(true);
  });
});

describe("文は ja と en の両方にある", () => {
  it.each([
    "chatgptPlan",
    "chatgptPlanNote",
    "planFree",
    "planGo",
    "planPlus",
    "planPro",
    "planTeam",
    "planBusiness",
    "planEnterprise",
    "planEdu",
    "planOther",
    "planUnknown",
    "chatgptModels",
    "chatgptModelsLoading",
    "chatgptModelsUnavailable",
    "modelUnverified",
    "modelMissingNow",
    "reasonModelUnavailable",
    "useTesting",
    "useErrorModelTestFailed",
    "useErrorBusy",
    "useErrorTimeout",
  ])("aiAccounts.%s", (key) => {
    expect((ja.aiAccounts as Record<string, string>)[key]).toBeTruthy();
    expect((en.aiAccounts as Record<string, string>)[key]).toBeTruthy();
  });
});
