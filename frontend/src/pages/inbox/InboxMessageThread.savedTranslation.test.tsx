/* eslint-disable local/no-japanese-literal -- テスト: 試験の名前と作り物の文を日本語で書く */
/**
 * 受信した文の下に、保存済みの和訳を何も押さずに出す
 * （docs/handoff/inbox-saved-translation/design.md 3-3・K4〜K8）。文はすべて作り物。
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ComponentProps } from "react";
import { __resetBodyScrollLockForTest } from "../../hooks/useBodyScrollLock";
import type { Message } from "../../lib/messages";

const { postWithTimeoutMock, lang } = vi.hoisted(() => ({
  postWithTimeoutMock: vi.fn(() =>
    Promise.resolve({ translated_text: "ボタンで取った訳", cached: false, engine: "test" }),
  ),
  lang: { current: "ja" },
}));

vi.mock("react-router-dom", () => ({ useNavigate: () => vi.fn() }));
vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key, i18n: { language: lang.current } }),
}));
vi.mock("../../hooks/usePermissions", () => ({
  usePermissions: () => ({ hasPermission: () => false }),
}));
vi.mock("../../hooks/useIsMobile", () => ({ useIsMobile: () => false }));
vi.mock("../../lib/api", () => ({
  ApiError: class ApiError extends Error {},
  api: {
    get: vi.fn(() => Promise.resolve([])),
    post: vi.fn(() => Promise.resolve({})),
    postWithTimeout: postWithTimeoutMock,
  },
}));

import { InboxMessageThread } from "./InboxMessageThread";

type Props = ComponentProps<typeof InboxMessageThread>;

const ORIGINAL = "Do you have this item in stock?";
const JA = "この商品の在庫はありますか";
const EN = "Saved English translation";

function message(overrides: Partial<Message> = {}): Message {
  return {
    id: 1,
    platform: "messenger",
    sender_id: null,
    sender_name: null,
    message_text: ORIGINAL,
    direction: "inbound",
    message_id: "mid-1",
    recipient_id: null,
    messaging_type: null,
    message_tag: null,
    sent_by_staff_id: null,
    error_code: null,
    error_message: null,
    seen_at: null,
    seen_by_staff_id: null,
    created_at: null,
    attachment_url: null,
    attachment_type: null,
    ...overrides,
  };
}

function buildProps(messages: Message[], leadId = 1) {
  return {
    selectedLeadId: leadId,
    selectedConversation: null,
    leadDetail: null,
    messagesData: {
      messages,
      lead: { id: leadId, lead_code: null, customer_name: null, platform: "messenger", source: null },
      messaging_window: {
        last_inbound_at: null,
        expires_at: null,
        can_send_response: true,
        requires_human_agent_tag: false,
        can_send_at_all: true,
      },
    },
    msgLoading: false,
    msgError: null,
    avatarErrors: new Set<number>(),
    handleAvatarError: vi.fn(),
    handleMarkUnread: vi.fn(),
    handleExclude: vi.fn(),
    handleRestore: vi.fn(),
    handleDeleteLead: vi.fn(),
    showKartePanel: false,
    openKartePanel: vi.fn(),
    closeKartePanel: vi.fn(),
    inboxSettings: { showRightPanel: false },
    messageListRef: { current: null },
    draft: "",
    setDraft: vi.fn(),
    sending: false,
    sendError: null,
    sendErrorReason: "generic",
    sendErrorCode: null,
    sendDisabled: false,
    canSend: true,
    discordChannelMissing: false,
    trimmedDraft: "",
    submitSend: vi.fn(),
    retrySend: vi.fn(),
    handleKeyDown: vi.fn(),
    attachedFile: null,
    setAttachedFile: vi.fn(),
    clearAttachment: vi.fn(),
    recipientLanguageSetting: "auto",
    setRecipientLanguage: vi.fn(),
    sendReaction: vi.fn(),
    deleteReaction: vi.fn(),
    onOutboundConfirmOpenChange: vi.fn(),
  } as unknown as Props;
}

function renderThread(messages: Message[]) {
  return render(<InboxMessageThread {...buildProps(messages)} />);
}

const showOriginalButton = () => screen.getByRole("button", { name: "inbox.showOriginal" });
const translateButton = () => screen.getByRole("button", { name: "inbox.translate" });

afterEach(() => {
  cleanup();
  __resetBodyScrollLockForTest();
  postWithTimeoutMock.mockClear();
  lang.current = "ja";
});

describe("InboxMessageThread — 保存済みの和訳を最初から出す", () => {
  it("K4 何も押さずに訳が出て、原文も残る", () => {
    renderThread([message({ translations: { ja: JA } })]);
    expect(screen.getByText(JA)).toBeTruthy();
    expect(screen.getByText(ORIGINAL)).toBeTruthy();
    expect(showOriginalButton().getAttribute("title")).toBe("inbox.showOriginal");
    expect(postWithTimeoutMock).not.toHaveBeenCalled();
  });

  it("K5 隠す・また出すは API を呼ばず、読み直しても隠したまま", () => {
    const { rerender } = renderThread([message({ translations: { ja: JA } })]);
    fireEvent.click(showOriginalButton());
    expect(screen.queryByText(JA)).toBeNull();

    rerender(<InboxMessageThread {...buildProps([message({ translations: { ja: JA } })])} />);
    expect(screen.queryByText(JA)).toBeNull();

    fireEvent.click(translateButton());
    expect(screen.getByText(JA)).toBeTruthy();
    expect(postWithTimeoutMock).not.toHaveBeenCalled();
  });

  it("K5 会話を替えて戻ると、隠した覚えは残らない", () => {
    const { rerender } = renderThread([message({ translations: { ja: JA } })]);
    fireEvent.click(showOriginalButton());
    rerender(<InboxMessageThread {...buildProps([], 2)} />);
    rerender(<InboxMessageThread {...buildProps([message({ translations: { ja: JA } })])} />);
    expect(screen.getByText(JA)).toBeTruthy();
  });

  it.each([
    ["原文と同じ訳", message({ translations: { ja: `  ${ORIGINAL}\n` } })],
    ["画面の言語の訳が無い", message({ translations: { en: EN } })],
    ["送信文", message({ direction: "outbound", translations: { ja: JA } })],
  ])("K6 %s は出さず、ボタンは今までどおり API を呼ぶ", async (_name, msg) => {
    const { container } = renderThread([msg]);
    expect(container.querySelector(".msg-translation")).toBeNull();

    fireEvent.click(translateButton());
    await waitFor(() => expect(screen.getByText("ボタンで取った訳")).toBeTruthy());
    expect(postWithTimeoutMock).toHaveBeenCalledTimes(1);

    fireEvent.click(showOriginalButton());
    expect(container.querySelector(".msg-translation")).toBeNull();
    expect(postWithTimeoutMock).toHaveBeenCalledTimes(1);
  });

  it("K7 画面が英語なら en の訳が出る", () => {
    lang.current = "en";
    renderThread([message({ message_text: "Texto de prueba", translations: { ja: JA, en: EN } })]);
    expect(screen.getByText(EN)).toBeTruthy();
    expect(screen.queryByText(JA)).toBeNull();
  });

  it("K8 後から訳が届いたら、押さずに出る", () => {
    const { rerender } = renderThread([message({ translations: {} })]);
    expect(screen.queryByText(JA)).toBeNull();
    rerender(<InboxMessageThread {...buildProps([message({ translations: { ja: JA } })])} />);
    expect(screen.getByText(JA)).toBeTruthy();
    expect(postWithTimeoutMock).not.toHaveBeenCalled();
  });

  it("K10 翻訳が失敗した後に保存済みの訳が届くと、訳だけが出て失敗の文は消える", async () => {
    postWithTimeoutMock.mockImplementationOnce(() => Promise.reject(new Error("failed")));
    const { container, rerender } = renderThread([message({ translations: {} })]);

    fireEvent.click(translateButton());
    await waitFor(() => expect(container.querySelector(".msg-translation--error")).not.toBeNull());

    rerender(<InboxMessageThread {...buildProps([message({ translations: { ja: JA } })])} />);
    expect(screen.getByText(JA)).toBeTruthy();
    expect(container.querySelector(".msg-translation--error")).toBeNull();
  });
});
