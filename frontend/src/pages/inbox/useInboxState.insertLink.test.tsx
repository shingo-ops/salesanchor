/**
 * Inserting a karte registration link into the reply box without sending it.
 */
import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { queryClient } from "../../lib/query/apiQuery";

const listConversationsMock = vi.fn();
const getMessagesMock = vi.fn();
const sendMessageMock = vi.fn();
const sendImageMessageMock = vi.fn();
const apiGetMock = vi.fn();

vi.mock("react-router-dom", () => ({
  useNavigate: () => vi.fn(),
  useSearchParams: () => [new URLSearchParams(), vi.fn()],
  // useHistoryLayer（便1・案A）が内部で使う。このファイルの検査は POP（戻る操作）を
  // 扱わないため、POP 以外の中立値・state 無しで固定する。
  useNavigationType: () => "PUSH" as const,
  useLocation: () => ({ state: null }),
}));
const stableT = (key: string) => key;
const stableI18n = {
  getFixedT: (lng: string) => (key: string, o: { url: string }) => `${lng}|${key}|${o.url}`,
};
vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: stableT, i18n: stableI18n }),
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
    getMessages: (...args: unknown[]) => getMessagesMock(...args),
    sendMessage: (...args: unknown[]) => sendMessageMock(...args),
    sendImageMessage: (...args: unknown[]) => sendImageMessageMock(...args),
    inferPlatform: vi.fn(() => "messenger"),
  };
});

import type { RegistrationLinkInsertResult } from "./registrationLinkMessage";
import { useInboxState } from "./useInboxState";

const URL = "https://app.salesanchor.jp/register/token";

const CONVS = {
  conversations: [
    {
      lead_id: 1,
      lead_code: "LD-00001",
      customer_name: "Name1",
      lead_status: "lead",
      platform: "messenger",
      page_id: "page-1",
      last_message_text: "hi",
      last_message_at: "2026-11-01T00:00:00Z",
      last_message_direction: "inbound",
      unread_count: 0,
      messaging_window_expires_at: null,
      is_new_assignment: false,
    },
  ],
  next_cursor: null,
};

function mockMessages(canSendAtAll: boolean) {
  getMessagesMock.mockImplementation((leadId: number) =>
    Promise.resolve({
      messages: [],
      lead: { id: leadId, lead_code: `LD-0000${leadId}`, customer_name: `Name${leadId}`, platform: "messenger" },
      messaging_window: {
        last_inbound_at: null,
        expires_at: null,
        can_send_response: canSendAtAll,
        requires_human_agent_tag: false,
        can_send_at_all: canSendAtAll,
      },
    }),
  );
}

async function setup() {
  const view = renderHook(() => useInboxState());
  await waitFor(() => expect(view.result.current.selectedLeadId).toBe(1));
  await waitFor(() => expect(view.result.current.messagesData?.lead?.id).toBe(1));
  return view;
}

function insert(view: Awaited<ReturnType<typeof setup>>, leadId: number) {
  let result: RegistrationLinkInsertResult | undefined;
  act(() => { result = view.result.current.insertRegistrationLink(leadId, "register", URL); });
  return result;
}

const AUTO_MESSAGE = `en|registration.linkMessage.register|${URL}`;

describe("useInboxState - insert registration link", () => {
  beforeEach(() => {
    queryClient.clear();
    localStorage.clear();
    apiGetMock.mockReset().mockImplementation((path: string) => {
      const m = /^\/leads\/(\d+)$/.exec(path);
      if (m) return Promise.resolve({ id: Number(m[1]), status: "lead" });
      return Promise.reject(new Error(`unexpected path: ${path}`));
    });
    listConversationsMock.mockReset().mockResolvedValue(CONVS);
    getMessagesMock.mockReset();
    sendMessageMock.mockReset();
    sendImageMessageMock.mockReset();
    mockMessages(true);
  });

  it("fills an empty reply box and returns inserted without sending", async () => {
    const view = await setup();
    await waitFor(() => expect(view.result.current.canSend).toBe(true));
    expect(insert(view, 1)).toBe("inserted");
    expect(view.result.current.draft).toBe(AUTO_MESSAGE);
    expect(sendMessageMock).not.toHaveBeenCalled();
  });

  it("keeps the unsent text and appends after a blank line", async () => {
    const view = await setup();
    act(() => view.result.current.setDraft("Hello\n"));
    expect(insert(view, 1)).toBe("inserted");
    expect(view.result.current.draft).toBe(`Hello\n\n${AUTO_MESSAGE}`);
    expect(sendMessageMock).not.toHaveBeenCalled();
  });

  it("returns not_now for another lead and leaves the reply box", async () => {
    const view = await setup();
    act(() => view.result.current.setDraft("Hello"));
    expect(insert(view, 2)).toBe("not_now");
    expect(view.result.current.draft).toBe("Hello");
    expect(sendMessageMock).not.toHaveBeenCalled();
  });

  it("returns cannot_send when the conversation cannot be sent to", async () => {
    mockMessages(false);
    const view = await setup();
    expect(insert(view, 1)).toBe("cannot_send");
    expect(view.result.current.draft).toBe("");
    expect(sendMessageMock).not.toHaveBeenCalled();
  });

  it("returns cannot_send for Discord without a channel", async () => {
    getMessagesMock.mockImplementation((leadId: number) =>
      Promise.resolve({
        messages: [],
        lead: { id: leadId, lead_code: `LD-0000${leadId}`, customer_name: `Name${leadId}`, platform: "discord" },
        messaging_window: {
          last_inbound_at: null,
          expires_at: null,
          can_send_response: true,
          requires_human_agent_tag: false,
          can_send_at_all: true,
        },
      }),
    );
    const view = await setup();
    await waitFor(() => expect(view.result.current.leadDetail?.id).toBe(1));
    expect(view.result.current.discordChannelMissing).toBe(true);
    expect(insert(view, 1)).toBe("cannot_send");
    expect(view.result.current.draft).toBe("");
    expect(sendMessageMock).not.toHaveBeenCalled();
    expect(sendImageMessageMock).not.toHaveBeenCalled();
  });

  it("returns not_now while an image is attached", async () => {
    const view = await setup();
    act(() => view.result.current.setAttachedFile(new File(["x"], "a.png", { type: "image/png" })));
    expect(insert(view, 1)).toBe("not_now");
    expect(view.result.current.draft).toBe("");
    expect(sendMessageMock).not.toHaveBeenCalled();
    expect(sendImageMessageMock).not.toHaveBeenCalled();
  });

  it("uses Japanese only when the recipient language is Japanese", async () => {
    const view = await setup();
    act(() => view.result.current.setRecipientLanguage("ja"));
    expect(insert(view, 1)).toBe("inserted");
    expect(view.result.current.draft).toBe(`ja|registration.linkMessage.register|${URL}`);

    act(() => view.result.current.setDraft(""));
    act(() => view.result.current.setRecipientLanguage("auto"));
    expect(insert(view, 1)).toBe("inserted");
    expect(view.result.current.draft).toBe(AUTO_MESSAGE);
    expect(sendMessageMock).not.toHaveBeenCalled();
  });

  it("returns not_now while a confirmation screen is open", async () => {
    const view = await setup();
    await waitFor(() => expect(view.result.current.canSend).toBe(true));
    act(() => view.result.current.setDraft("Hello"));
    act(() => view.result.current.setOutboundConfirmOpen(true));
    expect(insert(view, 1)).toBe("not_now");
    expect(view.result.current.draft).toBe("Hello");

    act(() => view.result.current.setOutboundConfirmOpen(false));
    expect(insert(view, 1)).toBe("inserted");
    expect(view.result.current.draft).toBe(`Hello\n\n${AUTO_MESSAGE}`);
    expect(sendMessageMock).not.toHaveBeenCalled();
  });

  it("returns not_now while the conversation is still loading", async () => {
    let finish: (v: unknown) => void = () => undefined;
    getMessagesMock.mockReset().mockReturnValue(new Promise((r) => { finish = r; }));
    const view = renderHook(() => useInboxState());
    await waitFor(() => expect(view.result.current.selectedLeadId).toBe(1));
    expect(insert(view, 1)).toBe("not_now");
    expect(view.result.current.draft).toBe("");

    await act(async () => {
      finish({
        messages: [],
        lead: { id: 1, lead_code: "LD-00001", customer_name: "Name1", platform: "messenger" },
        messaging_window: {
          last_inbound_at: null,
          expires_at: null,
          can_send_response: true,
          requires_human_agent_tag: false,
          can_send_at_all: true,
        },
      });
    });
    await waitFor(() => expect(view.result.current.messagesData?.lead?.id).toBe(1));
  });

  it("returns not_now while a message is being sent", async () => {
    let finish: (v: unknown) => void = () => undefined;
    sendMessageMock.mockReturnValue(new Promise((r) => { finish = r; }));
    const view = await setup();
    await waitFor(() => expect(view.result.current.canSend).toBe(true));
    act(() => view.result.current.setDraft("Hello"));
    let pending: Promise<void> | void;
    act(() => { pending = view.result.current.submitSend(); });
    await waitFor(() => expect(view.result.current.sending).toBe(true));
    expect(insert(view, 1)).toBe("not_now");
    expect(view.result.current.draft).toBe("Hello");

    await act(async () => { finish({}); await pending; });
    await waitFor(() => expect(view.result.current.sending).toBe(false));
  });
});
