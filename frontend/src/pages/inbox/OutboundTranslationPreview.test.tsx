/**
 * OutboundTranslationPreview が実物の Modal（frontend/src/components/Modal.tsx）を
 * 描いていることを測る。
 *
 * 背面スクロール固定の検証（開くと hidden・閉じると復帰）は、
 * docs/handoff/inbox-dialogs-to-modal/design.md §2-4（送信下訳プレビューを Modal へ寄せる便）で
 * 責務が InboxMessageThread から Modal 自身（この部品の内側）へ移ったため、
 * InboxMessageThread.outboundConfirm.test.tsx からここへ移設した。
 *
 * 翻訳処理そのもの（API呼び出し・下訳表示・編集・確定送信）はこのファイルの対象外
 * （frontend/src/pages/inbox/translationRequests.test.tsx が担当）。ここでは
 * `../../lib/messages` の `requestOutboundPreview` / `confirmOutboundDraft` だけ差し替えて、
 * 箱まわり（a11y・Esc・暗幕・背面固定）だけを実物で確かめる。
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { __resetBodyScrollLockForTest } from "../../hooks/useBodyScrollLock";

// react-i18next は丸ごとモックしない（translationError.ts → lib/api.ts が src/i18n.ts の
// 初期化（initReactI18next）に依存しているため。frontend/src/pages/inbox/translationRequests.test.tsx
// と同じく実物の i18n をそのまま使う。ここで測りたいのは文言ではなく箱まわりの振る舞い）。
vi.mock("../../lib/messages", () => ({
  // 戻らない Promise にして「生成中」のまま止める。ここで測りたいのは箱まわりだけで、
  // 下訳の中身（成功・失敗・編集）は対象外のため、解決させる必要が無い。
  requestOutboundPreview: vi.fn(() => new Promise(() => undefined)),
  confirmOutboundDraft: vi.fn(),
}));

import { OutboundTranslationPreview } from "./OutboundTranslationPreview";

afterEach(() => {
  cleanup();
  __resetBodyScrollLockForTest();
});

function renderPreview() {
  const onClose = vi.fn();
  const view = render(
    <OutboundTranslationPreview
      leadId={1}
      draftText="Hello"
      onConfirmedSend={vi.fn()}
      onClose={onClose}
      disabled={false}
    />,
  );
  return { view, onClose };
}

describe("OutboundTranslationPreview", () => {
  it("renders as a Modal dialog (role=dialog, aria-modal=true)", () => {
    renderPreview();
    const dialog = screen.getByRole("dialog");
    expect(dialog.getAttribute("aria-modal")).toBe("true");
  });

  it("locks document.body scroll while open and restores it when closed (unmounted)", () => {
    document.body.style.overflow = "";
    const { view } = renderPreview();
    expect(document.body.style.overflow).toBe("hidden");

    view.unmount();
    expect(document.body.style.overflow).toBe("");
  });

  it("calls onClose when Escape is pressed", () => {
    const { onClose } = renderPreview();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("does not call onClose when the overlay is clicked (dismissOnOverlay=false)", () => {
    const { onClose } = renderPreview();
    fireEvent.click(screen.getByRole("dialog").parentElement as HTMLElement);
    expect(onClose).not.toHaveBeenCalled();
  });
});
