/* eslint-disable local/no-japanese-literal -- テスト: 試験の名前を日本語で書く（前例 translationError.test.ts） */
/**
 * ADR-1096 便 A: AI アカウントの画面の状態（自社の鍵・共通の鍵・権限なし・断られた・モデルを使えない・届かない）。
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
      if (params?.hint) return `${key}:${params.hint}`;
      if (key === "aiAccounts.useAi") return `${params?.provider}/${params?.model}`;
      if (key === "aiAccounts.changeConfirm") return `${key}:${params?.from}>${params?.to}`;
      if (key === "aiAccounts.choiceDisabled") return `${params?.ai}:${params?.reason}`;
      return key;
    },
  }),
  initReactI18next: { type: "3rdParty", init: () => {} },
}));
vi.mock("../../components/PageLayout", () => ({
  PageLayout: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

const SHARED = {
  translation: { provider: "gemini", model: "gemini-3.5-flash-lite" },
  gemini: { source: "shared", hint: null, verified_at: null, updated_at: null },
  can_manage: true,
};
const OWN = { ...SHARED, gemini: { source: "own", hint: "wxyz", verified_at: null, updated_at: null } };
const KEY = "fixture-key-0000000000000000";

const show = () =>
  render(
    <MemoryRouter>
      <AiAccountsPage />
    </MemoryRouter>,
  );

const typeAndSave = async () => {
  fireEvent.change(await screen.findByLabelText("aiAccounts.keyLabel"), { target: { value: KEY } });
  fireEvent.click(screen.getByRole("button", { name: "aiAccounts.save" }));
};

beforeEach(() => {
  queryClient.clear();
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("AiAccountsPage", () => {
  it("共通の鍵を使用中: 確かめと削除のボタンは出ない", async () => {
    vi.spyOn(api, "get").mockResolvedValue(SHARED);
    show();
    expect(await screen.findByText("aiAccounts.statusShared")).toBeTruthy();
    expect((screen.getByLabelText("aiAccounts.keyLabel") as HTMLInputElement).type).toBe("password");
    expect(screen.queryByRole("button", { name: "aiAccounts.test" })).toBeNull();
    expect(screen.queryByRole("button", { name: "aiAccounts.delete" })).toBeNull();
  });

  it("自社の鍵を使用中: 末尾4字を出し、確かめと削除ができる", async () => {
    vi.spyOn(api, "get").mockResolvedValue(OWN);
    const post = vi.spyOn(api, "post").mockResolvedValue(OWN);
    const del = vi.spyOn(api, "delete").mockResolvedValue(undefined);
    show();
    expect(await screen.findByText("aiAccounts.statusOwn:wxyz")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "aiAccounts.test" }));
    expect(await screen.findByText("aiAccounts.tested")).toBeTruthy();
    expect(post).toHaveBeenCalledWith("/integrations/ai/keys/gemini/test", {});

    fireEvent.click(screen.getByRole("button", { name: "aiAccounts.delete" }));
    expect(del).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("aiAccounts.deleteMessage")).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "aiAccounts.delete" }));
    await waitFor(() => expect(del).toHaveBeenCalledWith("/integrations/ai/keys/gemini"));
    expect(await screen.findByText("aiAccounts.deleted")).toBeTruthy();
  });

  it("権限なし: 読むだけで、欄もボタンも出ない", async () => {
    vi.spyOn(api, "get").mockResolvedValue({ ...OWN, can_manage: false });
    show();
    expect(await screen.findByText("aiAccounts.readOnly")).toBeTruthy();
    expect(screen.queryByLabelText("aiAccounts.keyLabel")).toBeNull();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("登録できたら欄を空にする", async () => {
    vi.spyOn(api, "get").mockResolvedValue(SHARED);
    const put = vi.spyOn(api, "put").mockResolvedValue(OWN);
    show();
    await typeAndSave();
    expect(await screen.findByText("aiAccounts.saved")).toBeTruthy();
    expect(put).toHaveBeenCalledWith("/integrations/ai/keys/gemini", { api_key: KEY });
    expect((screen.getByLabelText("aiAccounts.keyLabel") as HTMLInputElement).value).toBe("");
  });

  it.each([
    [422, "key_rejected", "aiAccounts.errorKeyRejected"],
    [422, "model_unavailable", "aiAccounts.errorModelUnavailable"],
    [503, "verify_unreachable", "aiAccounts.errorUnreachable"],
    [422, "invalid_key_format", "aiAccounts.errorKeyFormat"],
    [429, "rate_limited", "aiAccounts.errorRateLimited"],
  ])("登録の失敗 %s %s は決まった文を出し、生の文は出さない", async (status, code, key) => {
    vi.spyOn(api, "get").mockResolvedValue(SHARED);
    vi.spyOn(api, "put").mockRejectedValue(new ApiError("raw server text", status, { code }));
    show();
    await typeAndSave();
    expect(await screen.findByText(key)).toBeTruthy();
    expect(screen.queryByText("raw server text")).toBeNull();
  });

  const card = async (titleKey: string) =>
    (await screen.findByRole("region", { name: titleKey })) as HTMLElement;
  const NONE = { source: "none", hint: null, verified_at: null, updated_at: null };
  const WITH_OPENAI = { ...SHARED, openai: NONE };

  it("OpenAI API のカード: 未登録を出し、登録は openai の口へ送る", async () => {
    vi.spyOn(api, "get").mockResolvedValue(WITH_OPENAI);
    const put = vi.spyOn(api, "put").mockResolvedValue(WITH_OPENAI);
    show();
    const openai = await card("aiAccounts.openaiTitle");
    expect(within(openai).getByText("aiAccounts.statusNone")).toBeTruthy();
    expect(within(openai).queryByRole("button", { name: "aiAccounts.delete" })).toBeNull();
    const field = within(openai).getByLabelText("aiAccounts.openaiKeyLabel") as HTMLInputElement;
    expect(field.type).toBe("password");
    fireEvent.change(field, { target: { value: KEY } });
    fireEvent.click(within(openai).getByRole("button", { name: "aiAccounts.save" }));
    expect(await within(openai).findByText("aiAccounts.saved")).toBeTruthy();
    expect(put).toHaveBeenCalledWith("/integrations/ai/keys/openai", { api_key: KEY });
    expect(field.value).toBe("");
  });

  it("OpenAI API の鍵を使っている間の削除は、決まった文を出す", async () => {
    vi.spyOn(api, "get").mockResolvedValue({ ...SHARED, openai: { ...NONE, source: "own", hint: "abcd" } });
    const del = vi.spyOn(api, "delete").mockRejectedValue(new ApiError("raw", 409, { code: "key_in_use" }));
    show();
    const openai = await card("aiAccounts.openaiTitle");
    fireEvent.click(within(openai).getByRole("button", { name: "aiAccounts.delete" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("aiAccounts.openaiDeleteMessage")).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "aiAccounts.delete" }));
    await waitFor(() => expect(del).toHaveBeenCalledWith("/integrations/ai/keys/openai"));
    expect(await within(openai).findByText("aiAccounts.errorKeyInUse")).toBeTruthy();
  });

  it("状態を読めない時は読み込みの失敗を出す", async () => {
    vi.spyOn(api, "get").mockRejectedValue(new ApiError("raw", 500, "raw"));
    show();
    expect(await screen.findByText("aiAccounts.loadError")).toBeTruthy();
  });
});

describe("AiAccountsPage: AI の使い所の表", () => {
  const choice = (provider: string, model: string, reason: string | null = null) => ({ provider, model, reason });
  const use = (use_key: string, provider: string, model: string | null, over: Record<string, unknown> = {}) => ({
    use_key,
    provider,
    model,
    uses_default: false,
    account: "shared",
    changeable: use_key === "translation" || use_key === "secretary",
    choices: [],
    ...over,
  });
  const USES = [
    use("translation", "gemini", "model-g", {
      uses_default: true,
      choices: [
        choice("gemini", "model-g"),
        choice("codex", "model-c", "codex_not_allowed"),
        choice("openai", "model-o", "key_missing"),
      ],
    }),
    use("secretary", "codex", "model-c", {
      account: "own",
      choices: [choice("codex", "model-c"), choice("claude", "model-s"), choice("claude", "model-t", "not_ready")],
    }),
    use("secretary_voice", "google", null),
  ];
  const WITH_USES = { ...SHARED, uses: USES };

  const row = async (name: string) =>
    (await screen.findByText(name)).closest("tr") as HTMLElement;
  const openSecretary = async () => {
    fireEvent.click(within(await row("aiAccounts.useSecretary")).getByRole("button", { name: "aiAccounts.change" }));
    return screen.getByRole("dialog");
  };
  const pick = (dialog: HTMLElement, value: string) =>
    fireEvent.change(within(dialog).getByLabelText("aiAccounts.selectAi"), { target: { value } });
  const saveButton = (dialog: HTMLElement) =>
    within(dialog).getByRole("button", { name: "aiAccounts.change" }) as HTMLButtonElement;

  it("管理者: 3行を出し、変えられる2行だけに「変更」、変えられない行は理由の文", async () => {
    vi.spyOn(api, "get").mockResolvedValue(WITH_USES);
    show();
    const translation = await row("aiAccounts.useTranslation");
    expect(within(translation).getByText("aiAccounts.providerGemini/model-g")).toBeTruthy();
    expect(within(translation).getByText("aiAccounts.usesDefault")).toBeTruthy();
    expect(within(translation).getByText("aiAccounts.accountShared")).toBeTruthy();
    expect(within(translation).getByRole("button", { name: "aiAccounts.change" })).toBeTruthy();

    const secretary = await row("aiAccounts.useSecretary");
    expect(within(secretary).getByText("aiAccounts.accountOwn")).toBeTruthy();
    expect(within(secretary).queryByText("aiAccounts.usesDefault")).toBeNull();

    const voice = await row("aiAccounts.useVoice");
    expect(within(voice).getByText("aiAccounts.providerGoogle")).toBeTruthy();
    expect(within(voice).getByText("aiAccounts.useVoiceFixed")).toBeTruthy();
    expect(within(voice).queryByRole("button")).toBeNull();

    // 見出しの行と使い所の3行
    expect(screen.getAllByRole("row")).toHaveLength(4);
    expect(screen.queryByText("aiAccounts.translationNow")).toBeNull();
  });

  it("古いサーバーが解析の行を返しても、その行を出さず落ちない", async () => {
    // 型の外の使い所（配備の途中の古いサーバー）
    const old = use("line_extraction", "gemini", "model-e", { uses_default: true });
    vi.spyOn(api, "get").mockResolvedValue({ ...SHARED, uses: [...USES, old] });
    show();
    expect(await row("aiAccounts.useVoice")).toBeTruthy();
    expect(screen.getAllByRole("row")).toHaveLength(4);
    expect(screen.queryByText("aiAccounts.providerGemini/model-e")).toBeNull();
  });

  it("権限なし: 「変更」を出さない", async () => {
    vi.spyOn(api, "get").mockResolvedValue({ ...WITH_USES, can_manage: false });
    show();
    const translation = await row("aiAccounts.useTranslation");
    expect(within(translation).getByText("aiAccounts.changeAdminOnly")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "aiAccounts.change" })).toBeNull();
  });

  it("選べない AI は理由つきで選べない。同じ物のままは保存できない", async () => {
    vi.spyOn(api, "get").mockResolvedValue(WITH_USES);
    show();
    const dialog = await openSecretary();
    const options = within(dialog).getAllByRole("option") as HTMLOptionElement[];
    expect(options.map((o) => [o.value, o.disabled])).toEqual([
      ["codex|model-c", false],
      ["claude|model-s", false],
      ["claude|model-t", true],
    ]);
    expect(options[2].textContent).toBe("aiAccounts.providerClaude/model-t:aiAccounts.reasonNotReady");
    expect(saveButton(dialog).disabled).toBe(true);
  });

  it("保存: 変える前に確かめの文を出し、保存中は押せず、成功したら読み直す", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue(WITH_USES);
    let finish: () => void = () => {};
    const put = vi.spyOn(api, "put").mockImplementation(
      () => new Promise((resolve) => (finish = () => resolve(undefined as never))),
    );
    show();
    const dialog = await openSecretary();
    pick(dialog, "claude|model-s");
    expect(
      within(dialog).getByText(
        "aiAccounts.changeConfirm:aiAccounts.providerCodex/model-c>aiAccounts.providerClaude/model-s",
      ),
    ).toBeTruthy();
    expect(put).not.toHaveBeenCalled();
    const before = get.mock.calls.length;
    fireEvent.click(saveButton(dialog));
    expect(put).toHaveBeenCalledWith(
      "/integrations/ai/uses/secretary",
      { provider: "claude", model: "model-s" },
      100_000,
    );
    await waitFor(() => expect(saveButton(dialog).disabled).toBe(true));
    expect((within(dialog).getByRole("button", { name: "common.cancel" }) as HTMLButtonElement).disabled).toBe(true);
    finish();
    expect(await screen.findByText("aiAccounts.useSaved")).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(get.mock.calls.length).toBeGreaterThan(before);
  });

  it.each([
    [409, "codex_not_allowed", "aiAccounts.useErrorCodexNotAllowed"],
    [409, "key_missing", "aiAccounts.useErrorKeyMissing"],
    [409, "not_ready", "aiAccounts.useErrorNotReady"],
    [422, "choice_mismatch", "aiAccounts.useErrorChoiceMismatch"],
    [409, "secretary_not_enabled", "aiAccounts.useErrorSecretaryNotEnabled"],
    [500, "other", "aiAccounts.useErrorSave"],
  ])("失敗 %s %s: 窓を開いたまま次にすることを出し、生の文は出さない", async (status, code, key) => {
    vi.spyOn(api, "get").mockResolvedValue(WITH_USES);
    vi.spyOn(api, "put").mockRejectedValue(new ApiError("raw server text", status, { code }));
    show();
    const dialog = await openSecretary();
    pick(dialog, "claude|model-s");
    fireEvent.click(saveButton(dialog));
    expect(await within(dialog).findByText(key)).toBeTruthy();
    expect(screen.queryByText("raw server text")).toBeNull();
  });

  it("古いサーバーの答え（uses が無い）: 今の1行を出し、表は出さない", async () => {
    vi.spyOn(api, "get").mockResolvedValue(SHARED);
    show();
    expect(await screen.findByText("aiAccounts.translationNow")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("ja と en の aiAccounts のキーが同じ", () => {
    expect(Object.keys(en.aiAccounts).sort()).toEqual(Object.keys(ja.aiAccounts).sort());
  });
});
