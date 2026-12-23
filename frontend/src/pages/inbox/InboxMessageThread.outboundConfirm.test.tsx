/**
 * The thread tells its parent while a confirmation screen is open before sending.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ComponentProps } from "react";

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
vi.mock("./OutboundTranslationPreview", () => ({
  OutboundTranslationPreview: ({ onClose }: { onClose: () => void }) => (
    <button type="button" onClick={onClose}>close-preview</button>
  ),
}));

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

afterEach(cleanup);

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
});
