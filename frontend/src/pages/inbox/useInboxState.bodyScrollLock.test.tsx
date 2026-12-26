/**
 * 連絡先カルテ（showProfileModal）も、カルテパネルと同じ正本（useBodyScrollLock）で
 * 背面スクロールを止める（docs/handoff/inbox-dialog-scroll-lock/design.md 2-1）。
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

describe("useInboxState - body scroll lock for the profile modal (showProfileModal)", () => {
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

  it("locks document.body scroll when opened and restores it when closed", () => {
    const { result } = renderHook(() => useInboxState());
    expect(document.body.style.overflow).toBe("");

    act(() => {
      result.current.setShowProfileModal(true);
    });
    expect(document.body.style.overflow).toBe("hidden");

    act(() => {
      result.current.setShowProfileModal(false);
    });
    expect(document.body.style.overflow).toBe("");
  });
});
