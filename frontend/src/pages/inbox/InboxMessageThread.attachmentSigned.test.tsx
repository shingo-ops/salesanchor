/* eslint-disable local/no-japanese-literal -- テスト: 試験の名前を日本語で書く */
/**
 * 自社ディスク保管の添付は、署名付きの住所をそのまま <img src> に渡し、
 * Blob 取得（api.getBlob）はしないことの単体テスト
 * （attachment-delivery 便・design.md §2-5・§5「画面が Blob 取得をしていないこと」）。
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ComponentProps } from "react";
import { __resetBodyScrollLockForTest } from "../../hooks/useBodyScrollLock";

const { getBlobMock, getMock } = vi.hoisted(() => ({
  getBlobMock: vi.fn(() => Promise.reject(new Error("getBlob should not be called"))),
  getMock: vi.fn(() => Promise.resolve([])),
}));

vi.mock("react-router-dom", () => ({ useNavigate: () => vi.fn() }));
vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key, i18n: { language: "ja" } }),
}));
vi.mock("../../hooks/usePermissions", () => ({
  usePermissions: () => ({ hasPermission: () => false }),
}));
vi.mock("../../hooks/useIsMobile", () => ({ useIsMobile: () => false }));
vi.mock("../../lib/api", () => ({
  api: { get: getMock, post: vi.fn(() => Promise.resolve({})), getBlob: getBlobMock },
}));

import { InboxMessageThread } from "./InboxMessageThread";

type Props = ComponentProps<typeof InboxMessageThread>;

const SIGNED_URL =
  "/api/v1/attachments/signed/42?tenant_id=1&lead_id=1&expires=9999999999&sig=dummy";

function buildProps(attachmentUrl: string) {
  return {
    selectedLeadId: 1,
    selectedConversation: null,
    leadDetail: null,
    messagesData: {
      messages: [
        {
          id: 1,
          platform: "discord",
          sender_id: null,
          sender_name: null,
          message_text: null,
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
          attachment_url: attachmentUrl,
          attachment_type: "image",
        },
      ],
      lead: { id: 1, lead_code: null, customer_name: null, platform: "discord", source: null },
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

function renderThreadWithImage(attachmentUrl: string) {
  return render(<InboxMessageThread {...buildProps(attachmentUrl)} />);
}

afterEach(() => {
  cleanup();
  __resetBodyScrollLockForTest();
  getBlobMock.mockClear();
  getMock.mockClear();
});

describe("InboxMessageThread — 署名付き添付住所を直接 img に渡す", () => {
  it("renders <img src> with the signed path exactly as given (no blob rewrite)", () => {
    renderThreadWithImage(SIGNED_URL);
    const img = screen.getByAltText("inbox.imagePreviewAlt") as HTMLImageElement;
    expect(img.getAttribute("src")).toBe(SIGNED_URL);
  });

  it("never calls api.getBlob for a self-hosted attachment", async () => {
    renderThreadWithImage(SIGNED_URL);
    // 非同期の副作用（あれば）が出切るまで一呼吸置く
    await new Promise((r) => setTimeout(r, 0));
    expect(getBlobMock).not.toHaveBeenCalled();
  });

  // 独立審査の指摘 M3（design.md §8 判断7）: 旧形式（/leads/...）の attachment_url が
  // 来ても Blob 取得は絶対にしないことを別入力でも確かめる。もし将来誰かが旧コード
  // （attachment_url.startsWith("/leads/") で分岐して api.getBlob する実装）に戻したら、
  // このテストが赤くなって知らせる（いまは旧コードでも緑、という審査指摘の裏取り）。
  it("never calls api.getBlob even when attachment_url uses the legacy /leads/ shape", async () => {
    renderThreadWithImage("/leads/5/attachments/42");
    await new Promise((r) => setTimeout(r, 0));
    expect(getBlobMock).not.toHaveBeenCalled();
  });
});

const EXTERNAL_CDN_URL = "https://cdn.discordapp.com/attachments/1/2/pic.png";

/**
 * 自社配信画像の代替表示（継続 E4・design.md §4 守り手 #1〜#4）。
 * 直す前は #1・#2・#4 が赤、#3 のみ緑であることを
 * docs/handoff/inbox-selfhosted-image-fallback/measurement.md に実測で記録している。
 */
describe("InboxMessageThread — 自社配信画像の読み込み失敗時の代替表示（継続 E4）", () => {
  it("#1 自社配信の <img> が失敗したら代替表示の文言が出る", () => {
    renderThreadWithImage(SIGNED_URL);
    const img = screen.getByAltText("inbox.imagePreviewAlt");
    fireEvent.error(img);
    expect(screen.getByText("inbox.imageUnavailableReload")).toBeTruthy();
  });

  it("#2 自社配信の失敗時は api.get を一切呼ばない（独立審査 H1 の再発防止）", async () => {
    renderThreadWithImage(SIGNED_URL);
    const img = screen.getByAltText("inbox.imagePreviewAlt");
    fireEvent.error(img);
    await new Promise((r) => setTimeout(r, 0));
    // 代替表示が出ていること（出ていなければ「呼ばれない」ことに意味が無い＝#1 と同じ理由で赤になる）
    expect(screen.getByText("inbox.imageUnavailableReload")).toBeTruthy();
    expect(getMock).not.toHaveBeenCalled();
  });

  it("#3 外部CDN の <img> が失敗したら今までどおり api.get を呼ぶ（劣化していないことの確認）", async () => {
    renderThreadWithImage(EXTERNAL_CDN_URL);
    const img = screen.getByAltText("inbox.imagePreviewAlt");
    fireEvent.error(img);
    await new Promise((r) => setTimeout(r, 0));
    expect(getMock).toHaveBeenCalled();
  });

  it("#4 住所が変わったら、もう一度読みに行く（古い失敗を引きずらない）", () => {
    const { rerender } = renderThreadWithImage(SIGNED_URL);
    const img = screen.getByAltText("inbox.imagePreviewAlt");
    fireEvent.error(img);
    expect(screen.getByText("inbox.imageUnavailableReload")).toBeTruthy();

    const ROTATED_SIGNED_URL = SIGNED_URL.replace("expires=9999999999", "expires=8888888888");
    rerender(<InboxMessageThread {...buildProps(ROTATED_SIGNED_URL)} />);

    expect(screen.getByAltText("inbox.imagePreviewAlt")).toBeTruthy();
    expect(screen.queryByText("inbox.imageUnavailableReload")).toBeNull();
  });
});
