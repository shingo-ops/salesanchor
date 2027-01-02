/**
 * 受信箱の背面スクロール固定。カルテパネル（右上の「顧客情報」で開く欄）の開閉で、
 * 共通の正本（frontend/src/hooks/useBodyScrollLock.ts）が効くことを測る。
 * 由来: docs/handoff/inbox-dialog-scroll-lock/design.md §2-1 で足した試験。
 * 同じ便で足した「連絡先カルテ」側の1本は、その画面を消した便
 * （docs/handoff/drop-inbox-profile-modal/design.md §2-5）で落とした。
 * 試験の題は英語（lint の決まり local/no-japanese-literal）。
 */
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { queryClient } from "../../lib/query/apiQuery";
import { __resetBodyScrollLockForTest } from "../../hooks/useBodyScrollLock";

const listConversationsMock = vi.fn();
const apiGetMock = vi.fn();
let searchParamsStub = new URLSearchParams();

vi.mock("react-router-dom", () => ({
  useNavigate: () => vi.fn(),
  useSearchParams: () => [searchParamsStub, vi.fn()],
  // useHistoryLayer（便1・案A）が内部で使う。このファイルの検査は POP（戻る操作）を
  // 扱わないため、POP 以外の中立値・state 無しで固定する。
  useNavigationType: () => "PUSH" as const,
  useLocation: () => ({ state: null }),
}));
const stableT = (key: string) => key;
vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: stableT }),
}));
vi.mock("../../hooks/useIsMobile", () => ({ useIsMobile: () => false }));
vi.mock("../../hooks/useInboxSSE", () => ({ useInboxSSE: () => undefined }));
vi.mock("../../contexts/AuthContext", () => ({
  useAuth: () => ({ user: { uid: "uid-test" }, loading: false }),
}));
vi.mock("../../lib/api", () => ({
  api: {
    get: (...args: unknown[]) => apiGetMock(...args),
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

describe("useInboxState - body scroll lock", () => {
  beforeEach(() => {
    queryClient.clear();
    apiGetMock.mockReset();
    listConversationsMock.mockReset().mockResolvedValue({ conversations: [], next_cursor: null });
    searchParamsStub = new URLSearchParams();
    document.body.style.overflow = "";
  });

  afterEach(() => {
    // 同じ hook の中で cleanup → reset の順に呼ぶ（前便 docs/handoff/modal-drawer-scroll-lock/design.md §4）。
    // hook 同士の前後は vitest の既定（sequence.hooks: "parallel"）では保証されないため。
    cleanup();
    __resetBodyScrollLockForTest();
  });

  it("locks document.body scroll while the karte panel is open and restores it on close", () => {
    const { result } = renderHook(() => useInboxState());
    expect(document.body.style.overflow).toBe("");

    act(() => {
      result.current.openKartePanel();
    });
    expect(document.body.style.overflow).toBe("hidden");

    act(() => {
      result.current.closeKartePanel();
    });
    expect(document.body.style.overflow).toBe("");
  });
});
