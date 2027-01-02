/**
 * 便1（案A）: スマホ幅で会話を開くと履歴を1つ積み、OS の戻るジェスチャー／
 * Android の戻る／ブラウザの戻るで一覧に戻れるようにする。
 * 設計: /root/swipe-back-evidence/00-design-A.md §4-1 の6本をここで固定する。
 *
 * react-router-dom は丸ごとモックする（他の useInboxState.*.test.tsx と同じ作法）。
 * `useNavigationType` / `useLocation` は useHistoryLayer が内部で使う分をここで用意する。
 * 「戻る」そのもの（ブラウザの戻る介入の有無）は実物のルーターで検証する別ファイル
 * （src/hooks/useHistoryLayer.test.tsx）に任せ、ここでは useInboxState 側の配線
 * （selectLead が push するか・backToList が navigate(-1) か replace か・
 * POP 同期の if/only）だけを見る。試験の題は英語（lint の決まり local/no-japanese-literal）。
 */
import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { queryClient } from "../../lib/query/apiQuery";

const listConversationsMock = vi.fn();
const setSearchParamsMock = vi.fn();
const navigateMock = vi.fn();

let searchParamsStub = new URLSearchParams();
let navigationTypeStub: "POP" | "PUSH" | "REPLACE" = "PUSH";
let locationStateStub: Record<string, unknown> | null = null;
let isMobileStub = false;

vi.mock("react-router-dom", () => ({
  useNavigate: () => navigateMock,
  useSearchParams: () => [searchParamsStub, setSearchParamsMock],
  useNavigationType: () => navigationTypeStub,
  useLocation: () => ({ state: locationStateStub }),
}));
const stableT = (key: string) => key;
vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: stableT }),
}));
vi.mock("../../hooks/useIsMobile", () => ({ useIsMobile: () => isMobileStub }));
vi.mock("../../hooks/useInboxSSE", () => ({ useInboxSSE: () => undefined }));
vi.mock("../../lib/api", () => ({
  api: {
    get: vi.fn(() => Promise.reject(new Error("not used in this test"))),
    post: vi.fn(() => Promise.resolve({})),
    patch: vi.fn(() => Promise.resolve({})),
    delete: vi.fn(() => Promise.resolve({})),
  },
  ApiError: class ApiError extends Error {
    status?: number;
  },
}));
vi.mock("../../lib/messages", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/messages")>();
  return {
    conversationsPath: actual.conversationsPath,
    messagesPath: actual.messagesPath,
    listConversations: (...args: unknown[]) => listConversationsMock(...args),
    markRead: vi.fn(() => Promise.resolve({ marked_count: 0 })),
    markUnread: vi.fn(() => Promise.resolve({ unmarked_count: 0 })),
    getMessages: vi.fn(() => Promise.resolve({ messages: [] })),
    sendMessage: vi.fn(),
    sendImageMessage: vi.fn(),
    inferPlatform: vi.fn(() => "messenger"),
  };
});

import { useInboxState } from "./useInboxState";

const conv = (leadId: number) => ({
  lead_id: leadId,
  lead_code: `LD-0000${leadId}`,
  customer_name: `Customer ${leadId}`,
  lead_status: null,
  platform: "messenger",
  page_id: null,
  last_message_text: "hi",
  last_message_at: "2027-01-02T00:00:00Z",
  last_message_direction: "inbound",
  unread_count: 0,
  messaging_window_expires_at: null,
  is_new_assignment: false,
});

const TWO_CONVERSATIONS = { conversations: [conv(1), conv(2)], next_cursor: null };

describe("useInboxState - history layer back navigation (design-A)", () => {
  beforeEach(() => {
    queryClient.clear();
    setSearchParamsMock.mockClear();
    navigateMock.mockClear();
    searchParamsStub = new URLSearchParams();
    navigationTypeStub = "PUSH";
    locationStateStub = null;
    isMobileStub = false;
    listConversationsMock.mockReset().mockResolvedValue(TWO_CONVERSATIONS);
  });

  // 1. スマホ幅で会話を開くと履歴が1つ増える（replace ではない）
  it("mobile: selectLead pushes a history entry instead of replacing", async () => {
    isMobileStub = true;
    const { result } = renderHook(() => useInboxState());
    await waitFor(() => expect(result.current.conversations.length).toBe(2));

    act(() => { result.current.selectLead(1); });

    await waitFor(() => expect(setSearchParamsMock).toHaveBeenCalled());
    const [params, opts] = setSearchParamsMock.mock.calls[0] as [URLSearchParams, { replace?: boolean; state?: unknown }];
    expect(params.get("lead_id")).toBe("1");
    expect(opts?.replace).not.toBe(true);
    expect(opts?.state).toEqual({ inboxLayer: true });
  });

  // 2. PC 幅では履歴が増えない（replace のまま）
  it("desktop: selectLead still replaces (no history growth)", async () => {
    isMobileStub = false;
    const { result } = renderHook(() => useInboxState());
    // PC の自動選択（先頭会話）が走るのを待つ
    await waitFor(() => expect(result.current.selectedLeadId).toBe(1));
    setSearchParamsMock.mockClear(); // 自動選択分の呼び出し（無ければそのまま）をここで捨てる

    act(() => { result.current.selectLead(2); });

    await waitFor(() => expect(setSearchParamsMock).toHaveBeenCalled());
    const [params, opts] = setSearchParamsMock.mock.calls[0] as [URLSearchParams, { replace?: boolean; state?: unknown }];
    expect(params.get("lead_id")).toBe("2");
    expect(opts?.replace).toBe(true);
    expect(opts?.state).toBeUndefined();
  });

  // 3. 同じ会話を続けて開いても履歴は増えない
  it("mobile: re-opening the same lead_id does not push again (no back-button loop)", async () => {
    isMobileStub = true;
    searchParamsStub = new URLSearchParams("lead_id=1"); // 既に開いている状態で開始
    const { result } = renderHook(() => useInboxState());
    await waitFor(() => expect(result.current.selectedLeadId).toBe(1));
    setSearchParamsMock.mockClear();

    act(() => { result.current.selectLead(1); });

    // 同じ lead_id なので historyLayer.open は書き込みをしない（dedup）
    expect(setSearchParamsMock).not.toHaveBeenCalled();
  });

  // 4. POP で URL から lead_id が消えたら selectedLeadId が null になる
  it("POP with lead_id removed from the URL clears selectedLeadId", async () => {
    isMobileStub = true;
    searchParamsStub = new URLSearchParams("lead_id=1");
    navigationTypeStub = "PUSH"; // 最初は POP ではない（通常の開いた直後の状態)
    const { result, rerender } = renderHook(() => useInboxState());
    await waitFor(() => expect(result.current.selectedLeadId).toBe(1));

    // ブラウザ／OS の戻るで URL が変わった状態を模す
    searchParamsStub = new URLSearchParams();
    navigationTypeStub = "POP";
    rerender();

    await waitFor(() => expect(result.current.selectedLeadId).toBeNull());
  });

  // 5. POP 以外（PUSH）では selectedLeadId を勝手に消さない（自動選択の回帰試験）
  it("non-POP URL change does not clear selectedLeadId (auto-select regression guard)", async () => {
    isMobileStub = false; // PC: 自動選択が先頭会話を選ぶ
    searchParamsStub = new URLSearchParams(); // 自動選択は URL を書かない
    navigationTypeStub = "PUSH";
    const { result, rerender } = renderHook(() => useInboxState());
    await waitFor(() => expect(result.current.selectedLeadId).toBe(1));

    // URL は変わるが navigationType は POP ではない（例: 他の絞り込みが push/replace した）
    searchParamsStub = new URLSearchParams("page_id=abc");
    rerender();

    // 自動選択で入った selectedLeadId が POP 以外の同期で消されていないこと
    expect(result.current.selectedLeadId).toBe(1);
  });

  // 6. 直リンクで開いたときの「←」は navigate(-1) ではなく replace で閉じる
  it("backToList on a direct-link open (no marker) replaces instead of navigating back", async () => {
    isMobileStub = true;
    searchParamsStub = new URLSearchParams("lead_id=1");
    locationStateStub = null; // 直リンク・再読込＝自分で積んだ目印が無い
    const { result } = renderHook(() => useInboxState());
    await waitFor(() => expect(result.current.selectedLeadId).toBe(1));

    act(() => { result.current.backToList(); });

    expect(navigateMock).not.toHaveBeenCalled();
    expect(setSearchParamsMock).toHaveBeenCalled();
    const [params, opts] = setSearchParamsMock.mock.calls[setSearchParamsMock.mock.calls.length - 1] as
      [URLSearchParams, { replace?: boolean }];
    expect(params.get("lead_id")).toBeNull();
    expect(opts?.replace).toBe(true);
    expect(result.current.selectedLeadId).toBeNull();
  });

  // 7. 受け入れ基準 A6: 払って戻ったときに下書きを消さない
  //    （selectLead は setDraft("") するが、POP 経由の同期は draft に触らない）
  it("POP does not clear the draft (acceptance A6)", async () => {
    isMobileStub = true;
    searchParamsStub = new URLSearchParams("lead_id=1");
    navigationTypeStub = "PUSH";
    const { result, rerender } = renderHook(() => useInboxState());
    await waitFor(() => expect(result.current.selectedLeadId).toBe(1));

    act(() => { result.current.setDraft("draft-in-progress"); });
    await waitFor(() => expect(result.current.draft).toBe("draft-in-progress"));

    // ブラウザ／OS の戻りで一覧へ
    searchParamsStub = new URLSearchParams();
    navigationTypeStub = "POP";
    rerender();

    await waitFor(() => expect(result.current.selectedLeadId).toBeNull());
    expect(result.current.draft).toBe("draft-in-progress");
  });

  // 8. 独立審査 F1: PC 幅では POP 同期そのものが走らない
  //    （ADR-1105 の「PC・タブレットは一切変えない」を機械で固定する）
  it("desktop: POP does not sync state from the URL at all (F1 guard)", async () => {
    isMobileStub = false; // PC
    searchParamsStub = new URLSearchParams("lead_id=2");
    navigationTypeStub = "PUSH";
    const { result, rerender } = renderHook(() => useInboxState());
    await waitFor(() => expect(result.current.selectedLeadId).toBe(2));

    // PC で「戻る」が起きて URL から lead_id が消えた状態を模す
    searchParamsStub = new URLSearchParams();
    navigationTypeStub = "POP";
    rerender();

    // スマホなら null になるが、PC では同期しないので 2 のまま（変更前と同じ挙動）
    expect(result.current.selectedLeadId).toBe(2);
  });

  // 9. 独立審査 F3: 画面内の「←」でもカルテが畳まれる
  //    （OS の戻るでは onPop 経由で畳まれるため、揃っていないと結果が2通りになる）
  it("backToList also closes the karte panel (F3 guard)", async () => {
    isMobileStub = true;
    searchParamsStub = new URLSearchParams("lead_id=1");
    locationStateStub = { inboxLayer: true }; // 自分で積んだ履歴の上
    const { result } = renderHook(() => useInboxState());
    await waitFor(() => expect(result.current.selectedLeadId).toBe(1));

    act(() => { result.current.openKartePanel(); });
    await waitFor(() => expect(result.current.showKartePanel).toBe(true));

    act(() => { result.current.backToList(); });

    expect(result.current.showKartePanel).toBe(false);
    expect(navigateMock).toHaveBeenCalledWith(-1);
  });
});
