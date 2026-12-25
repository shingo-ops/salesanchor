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

vi.mock("../../contexts/AuthContext", () => ({
  useAuth: () => ({ user: { uid: "uid-A" }, loading: false }),
}));
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, params?: Record<string, string>) => (params?.hint ? `${key}:${params.hint}` : key),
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
    (await screen.findByText(titleKey)).closest("section") as HTMLElement;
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
