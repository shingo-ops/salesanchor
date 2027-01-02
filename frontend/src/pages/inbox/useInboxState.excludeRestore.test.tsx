/**
 * ADR-1091 What 9・10: 既存顧客を対象外にする前の確認と、対象外から戻す道（K1〜K4・K6・K11）。
 * 試験の題は英語（lint の決まり local/no-japanese-literal）。
 */
import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { queryClient } from "../../lib/query/apiQuery";

const listConversationsMock = vi.fn();
const apiGetMock = vi.fn();
const apiPatchMock = vi.fn();

vi.mock("react-router-dom", () => ({
  useNavigate: () => vi.fn(),
  useSearchParams: () => [new URLSearchParams(), vi.fn()],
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
    patch: (...args: unknown[]) => apiPatchMock(...args),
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

const conv = (leadId: number, status: string | null) => ({
  lead_id: leadId,
  lead_code: `LD-0000${leadId}`,
  customer_name: `Name${leadId}`,
  lead_status: status,
  platform: "messenger",
  page_id: "page-1",
  last_message_text: "hi",
  last_message_at: "2026-11-01T00:00:00Z",
  last_message_direction: "inbound",
  unread_count: 0,
  messaging_window_expires_at: null,
  is_new_assignment: false,
});

// 1: 既存顧客（開いている人）・2: リード・3: 既存顧客・4: 対象外
const CONVS = {
  conversations: [conv(1, "existing_customer"), conv(2, "lead"), conv(3, "existing_customer"), conv(4, "out_of_scope")],
  next_cursor: null,
};

async function setup() {
  const view = renderHook(() => useInboxState());
  await waitFor(() => expect(view.result.current.conversations).toHaveLength(4));
  await waitFor(() => expect(view.result.current.leadDetail?.id).toBe(1));
  return view;
}

const statusOf = (view: Awaited<ReturnType<typeof setup>>, id: number) =>
  view.result.current.conversations.find((c) => c.lead_id === id)?.lead_status;

describe("useInboxState - exclude confirm and restore (ADR-1091)", () => {
  beforeEach(() => {
    queryClient.clear();
    apiGetMock.mockReset().mockImplementation((path: string) => {
      const m = /^\/leads\/(\d+)$/.exec(path);
      if (m) return Promise.resolve({ id: Number(m[1]), status: "existing_customer" });
      return Promise.reject(new Error(`unexpected path: ${path}`));
    });
    apiPatchMock.mockReset().mockResolvedValue({});
    listConversationsMock.mockReset().mockResolvedValue(CONVS);
  });

  it("K1: asks first for an existing customer, and cancel sends nothing", async () => {
    const view = await setup();
    await act(async () => { await view.result.current.handleExclude(3); });
    expect(view.result.current.excludeConfirm).toEqual({ leadIds: [3], existingCount: 1, source: "single" });
    expect(apiPatchMock).not.toHaveBeenCalled();
    act(() => view.result.current.cancelExclude());
    expect(view.result.current.excludeConfirm).toBeNull();
    expect(apiPatchMock).not.toHaveBeenCalled();
    expect(statusOf(view, 3)).toBe("existing_customer");
  });

  it("K2: confirming sends out_of_scope and rewrites the row instead of removing it", async () => {
    const view = await setup();
    await act(async () => { await view.result.current.handleExclude(3); });
    await act(async () => { await view.result.current.confirmExclude(); });
    expect(apiPatchMock).toHaveBeenCalledWith("/leads/3", { status: "out_of_scope" });
    expect(statusOf(view, 3)).toBe("out_of_scope");
    expect(view.result.current.excludeConfirm).toBeNull();
    expect(view.result.current.excludeSaving).toBe(false);
  });

  it("K3: a non-customer is excluded without asking", async () => {
    const view = await setup();
    await act(async () => { await view.result.current.handleExclude(2); });
    expect(view.result.current.excludeConfirm).toBeNull();
    expect(apiPatchMock).toHaveBeenCalledWith("/leads/2", { status: "out_of_scope" });
    await waitFor(() => expect(statusOf(view, 2)).toBe("out_of_scope"));
  });

  it("K4: bulk asks with the count when existing customers are selected, and not otherwise", async () => {
    const view = await setup();
    act(() => { view.result.current.toggleSelectConv(2); view.result.current.toggleSelectConv(3); });
    await act(async () => { await view.result.current.handleBulkExclude(); });
    expect(view.result.current.excludeConfirm).toEqual({ leadIds: [2, 3], existingCount: 1, source: "bulk" });
    expect(apiPatchMock).not.toHaveBeenCalled();
    await act(async () => { await view.result.current.confirmExclude(); });
    expect(statusOf(view, 2)).toBe("out_of_scope");
    expect(statusOf(view, 3)).toBe("out_of_scope");
    expect(view.result.current.selectedLeadIds.size).toBe(0);

    const second = await setup();
    apiPatchMock.mockClear();
    act(() => { second.result.current.toggleSelectConv(4); });
    await act(async () => { await second.result.current.handleBulkExclude(); });
    expect(second.result.current.excludeConfirm).toBeNull();
    expect(apiPatchMock).toHaveBeenCalledWith("/leads/4", { status: "out_of_scope" });
  });

  it("K6: restore sends lead, rewrites the row with the returned status, and reloads the open karte", async () => {
    const view = await setup();
    apiPatchMock.mockResolvedValue({ status: "existing_customer" });
    apiGetMock.mockClear();
    await act(async () => { await view.result.current.handleRestore(1); });
    expect(apiPatchMock).toHaveBeenCalledWith("/leads/1", { status: "lead" });
    await waitFor(() => expect(statusOf(view, 1)).toBe("existing_customer"));
    expect(apiGetMock.mock.calls.map((c) => c[0])).toContain("/leads/1");

    apiPatchMock.mockResolvedValue({ status: "lead" });
    await act(async () => { await view.result.current.handleRestore(4); });
    await waitFor(() => expect(statusOf(view, 4)).toBe("lead"));
  });

  it("K11: a failed send keeps the stage and the confirm button is not left spinning", async () => {
    const view = await setup();
    await act(async () => { await view.result.current.handleExclude(3); });
    apiPatchMock.mockRejectedValue(new Error("boom"));
    await act(async () => { await view.result.current.confirmExclude(); });
    expect(statusOf(view, 3)).toBe("existing_customer");
    expect(view.result.current.excludeSaving).toBe(false);
    expect(view.result.current.excludeConfirm).toBeNull();
  });
});
