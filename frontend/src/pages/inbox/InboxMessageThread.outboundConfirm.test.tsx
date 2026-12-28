/**
 * The thread tells its parent while a confirmation screen is open before sending.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ComponentProps } from "react";
import { __resetBodyScrollLockForTest } from "../../hooks/useBodyScrollLock";

vi.mock("react-router-dom", () => ({ useNavigate: () => vi.fn() }));
vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key, i18n: { language: "ja" } }),
}));
vi.mock("../../hooks/usePermissions", () => ({
  usePermissions: () => ({ hasPermission: () => false }),
}));
vi.mock("../../hooks/useIsMobile", () => ({ useIsMobile: () => false }));
vi.mock("../../lib/api", () => ({
  api: { get: vi.fn(() => Promise.resolve([])), post: vi.fn(() => Promise.resolve({})) },
}));
// docs/handoff/inbox-dialogs-to-modal/design.md §2-4: 背面スクロール固定は OutboundTranslationPreview
// が内側で使う Modal（frontend/src/components/Modal.tsx）自身が持つようになり、呼び出し側
// （InboxMessageThread.tsx）はもう面倒を見ない。ここでは翻訳処理そのものを差し替えているため
// 実物の Modal は描かれないが、「開いている間は背面が止まる」という利用者から見た約束は
// 実物と同じ共通フック useBodyScrollLock で模す（動的 import は vi.mock のホイスト制約のため）。
vi.mock("./OutboundTranslationPreview", async () => {
  const { useBodyScrollLock } = await import("../../hooks/useBodyScrollLock");
  return {
    OutboundTranslationPreview: ({ onClose }: { onClose: () => void }) => {
      useBodyScrollLock(true);
      return (
        <button type="button" onClick={onClose}>close-preview</button>
      );
    },
  };
});

import { InboxMessageThread } from "./InboxMessageThread";

type Props = ComponentProps<typeof InboxMessageThread>;

function renderThread(overrides: Partial<Props>) {
  const onChange = vi.fn();
  const props = {
    selectedLeadId: 1,
    selectedConversation: null,
    leadDetail: null,
    messagesData: null,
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
    draft: "Hello",
    setDraft: vi.fn(),
    sending: false,
    sendError: null,
    sendErrorReason: "generic",
    sendErrorCode: null,
    sendDisabled: false,
    canSend: true,
    discordChannelMissing: false,
    trimmedDraft: "Hello",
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
    onOutboundConfirmOpenChange: onChange,
    ...overrides,
  } as unknown as Props;
  const view = render(<InboxMessageThread {...props} />);
  return { onChange, view };
}

// eslint-disable-next-line local/no-japanese-literal -- test input: kana fires the send guard
const KANA = "\u3042";

afterEach(() => {
  cleanup();
  __resetBodyScrollLockForTest();
});

describe("InboxMessageThread outbound confirmation state", () => {
  it("reports open and closed for the translation preview", () => {
    const { onChange } = renderThread({});
    fireEvent.click(screen.getByRole("button", { name: "translation.outbound.buttonTitle" }));
    expect(onChange).toHaveBeenLastCalledWith(true);
    fireEvent.click(screen.getByText("close-preview"));
    expect(onChange).toHaveBeenLastCalledWith(false);
  });

  it("reports open and closed for the send confirmation", () => {
    const { onChange } = renderThread({ draft: KANA, trimmedDraft: KANA });
    fireEvent.click(screen.getByRole("button", { name: "inbox.send" }));
    expect(onChange).toHaveBeenLastCalledWith(true);
    fireEvent.click(screen.getByText("translation.sendGuard.cancel"));
    expect(onChange).toHaveBeenLastCalledWith(false);
  });

  it("reports closed when the thread goes away while open", () => {
    const { onChange, view } = renderThread({});
    fireEvent.click(screen.getByRole("button", { name: "translation.outbound.buttonTitle" }));
    expect(onChange).toHaveBeenLastCalledWith(true);
    view.unmount();
    expect(onChange).toHaveBeenLastCalledWith(false);
  });

  it("locks document.body scroll while the translation preview is open and restores it on close", () => {
    document.body.style.overflow = "";
    renderThread({});
    expect(document.body.style.overflow).toBe("");

    fireEvent.click(screen.getByRole("button", { name: "translation.outbound.buttonTitle" }));
    expect(document.body.style.overflow).toBe("hidden");

    fireEvent.click(screen.getByText("close-preview"));
    expect(document.body.style.overflow).toBe("");
  });

  it("locks document.body scroll while the send guard confirmation is open and restores it on cancel", () => {
    document.body.style.overflow = "";
    renderThread({ draft: KANA, trimmedDraft: KANA });
    expect(document.body.style.overflow).toBe("");

    fireEvent.click(screen.getByRole("button", { name: "inbox.send" }));
    expect(document.body.style.overflow).toBe("hidden");

    fireEvent.click(screen.getByText("translation.sendGuard.cancel"));
    expect(document.body.style.overflow).toBe("");
  });

  it("renders the send guard confirmation as a Modal dialog that closes on Escape", () => {
    const { onChange } = renderThread({ draft: KANA, trimmedDraft: KANA });
    fireEvent.click(screen.getByRole("button", { name: "inbox.send" }));
    expect(onChange).toHaveBeenLastCalledWith(true);

    const dialog = screen.getByRole("dialog");
    expect(dialog.getAttribute("aria-modal")).toBe("true");

    fireEvent.keyDown(document, { key: "Escape" });
    expect(onChange).toHaveBeenLastCalledWith(false);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("does not close the send guard confirmation when the overlay is clicked", () => {
    const { onChange } = renderThread({ draft: KANA, trimmedDraft: KANA });
    fireEvent.click(screen.getByRole("button", { name: "inbox.send" }));
    expect(onChange).toHaveBeenLastCalledWith(true);

    fireEvent.click(screen.getByRole("dialog").parentElement as HTMLElement);

    expect(onChange).toHaveBeenLastCalledWith(true);
    expect(screen.getByRole("dialog")).not.toBeNull();
  });

  it("locks document.body scroll while the image lightbox is open and restores it on close", () => {
    document.body.style.overflow = "";
    expect(document.body.style.overflow).toBe("");
    renderThread({
      messagesData: {
        messages: [
          {
            id: 1,
            platform: "messenger",
            sender_id: null,
            sender_name: null,
            message_text: null,
            direction: "inbound",
            message_id: null,
            recipient_id: null,
            messaging_type: null,
            message_tag: null,
            sent_by_staff_id: null,
            error_code: null,
            error_message: null,
            seen_at: null,
            seen_by_staff_id: null,
            created_at: null,
            attachment_url: "https://example.com/photo.png",
            attachment_type: "image",
          },
        ],
        lead: { id: 1, lead_code: null, customer_name: null, platform: "messenger", source: null },
        messaging_window: {
          last_inbound_at: null,
          expires_at: null,
          can_send_response: true,
          requires_human_agent_tag: false,
          can_send_at_all: true,
        },
      },
    });

    fireEvent.click(screen.getByAltText("inbox.imagePreviewAlt"));
    expect(document.body.style.overflow).toBe("hidden");

    fireEvent.click(screen.getByRole("dialog", { name: "inbox.imagePreviewAlt" }));
    expect(document.body.style.overflow).toBe("");
  });
});
