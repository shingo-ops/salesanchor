/* eslint-disable local/no-japanese-literal -- テスト: 広い画面の対象外ボタンの検証（ADR-159 と同じ作法） */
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

import { InboxMessageThread } from "./InboxMessageThread";

type Props = ComponentProps<typeof InboxMessageThread>;

function renderThread(overrides: Partial<Props>) {
  const handleExclude = vi.fn();
  const handleRestore = vi.fn();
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
    handleExclude,
    handleRestore,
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
    ...overrides,
  } as unknown as Props;
  render(<InboxMessageThread {...props} />);
  return { handleExclude, handleRestore };
}

afterEach(cleanup);

describe("InboxMessageThread 広い画面の対象外ボタン", () => {
  it("(a) 対象外でない人: 「対象外にする」が1つ出て、押すと handleExclude が1回呼ばれる", () => {
    const { handleExclude, handleRestore } = renderThread({
      selectedConversation: { lead_id: 1, lead_status: "lead" } as Props["selectedConversation"],
    });
    const buttons = screen.getAllByLabelText("inbox.exclude");
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    expect(handleExclude).toHaveBeenCalledTimes(1);
    expect(handleRestore).not.toHaveBeenCalled();
    expect(screen.queryByLabelText("inbox.restoreFromOutOfScope")).toBeNull();
  });

  it("(b) 対象外の人: 「対象外から戻す」が1つ出て、押すと handleRestore が1回呼ばれる", () => {
    const { handleExclude, handleRestore } = renderThread({
      selectedConversation: { lead_id: 1, lead_status: "out_of_scope" } as Props["selectedConversation"],
    });
    const buttons = screen.getAllByLabelText("inbox.restoreFromOutOfScope");
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    expect(handleRestore).toHaveBeenCalledTimes(1);
    expect(handleExclude).not.toHaveBeenCalled();
    expect(screen.queryByLabelText("inbox.exclude")).toBeNull();
  });

  it("(c) 会話が無く leadDetail が対象外でも「対象外から戻す」が出る", () => {
    const { handleRestore } = renderThread({
      selectedConversation: null,
      leadDetail: { status: "out_of_scope" } as Props["leadDetail"],
    });
    const buttons = screen.getAllByLabelText("inbox.restoreFromOutOfScope");
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    expect(handleRestore).toHaveBeenCalledTimes(1);
    expect(screen.queryByLabelText("inbox.exclude")).toBeNull();
  });
});
