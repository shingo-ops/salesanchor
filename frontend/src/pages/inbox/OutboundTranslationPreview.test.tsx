/* eslint-disable local/no-japanese-literal -- 試験の名前と架空データ（画面の文字ではない） */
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
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { __resetBodyScrollLockForTest } from "../../hooks/useBodyScrollLock";
import i18n from "../../i18n";
import { api } from "../../lib/api";
import { confirmOutboundDraft, requestOutboundPreview } from "../../lib/messages";

// 用語の入力（TermFormModal）が使う口。受け口とログインの利用者だけを差し替える
vi.mock("../../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() } }));
vi.mock("../../contexts/AuthContext", () => ({ useAuth: () => ({ user: { uid: "test-user" } }) }));
vi.mock("./translationError", () => ({ getTranslationErrorKey: () => "inbox.translationError" }));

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

const tr = (key: string, options?: Record<string, unknown>) => i18n.t(key, options) as string;
const outbound = (key: string, options?: Record<string, unknown>) => tr(`translation.outbound.${key}`, options);
const terms = (key: string) => tr(`translationTerms.${key}`);
const byName = (name: string) => screen.queryByRole("button", { name });

describe("OutboundTranslationPreview: 数の印と用語の登録", () => {
  beforeEach(async () => {
    vi.clearAllMocks();
    await i18n.changeLanguage("ja");
  });

  async function renderWithDraft(mismatch = { missing: [] as string[], extra: [] as string[] }) {
    vi.mocked(requestOutboundPreview).mockResolvedValueOnce({
      draft_id: 5,
      draft_text: "imaginary draft",
      confidence: 0.9,
      flagged_terms: [],
      model: "test",
      is_low_confidence: false,
      number_mismatch: mismatch,
    });
    const onClose = vi.fn();
    const onConfirmedSend = vi.fn();
    render(
      <OutboundTranslationPreview
        leadId={1}
        draftText="架空の下書き"
        onConfirmedSend={onConfirmedSend}
        onClose={onClose}
        disabled={false}
      />,
    );
    await screen.findByRole("textbox", { name: outbound("editAriaLabel") });
    return { onClose, onConfirmedSend };
  }

  const editor = () => screen.getByRole("textbox", { name: outbound("editAriaLabel") }) as HTMLTextAreaElement;
  const edit = (value: string) => fireEvent.change(editor(), { target: { value } });
  const openTermForm = () => {
    fireEvent.click(byName(outbound("proposeTerm"))!);
    return screen.getByRole("dialog", { name: terms("createTitle") });
  };

  it("数が食い違う時は印を出し、送信は押せる", async () => {
    await renderWithDraft({ missing: ["10"], extra: ["100", "7"] });
    const callout = screen.getByRole("alert");
    expect(within(callout).getByText(outbound("numberMismatchTitle"))).toBeTruthy();
    expect(within(callout).getByText(outbound("numberMissing", { numbers: "10" }))).toBeTruthy();
    expect(within(callout).getByText(outbound("numberExtra", { numbers: "100、7" }))).toBeTruthy();
    expect((byName(outbound("confirmSend")) as HTMLButtonElement).disabled).toBe(false);
  });

  it("食い違いが無い時は印を出さない", async () => {
    await renderWithDraft();
    expect(screen.queryByText(outbound("numberMismatchTitle"))).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("訳を直した時だけ、用語に登録を出す", async () => {
    await renderWithDraft();
    expect(byName(outbound("proposeTerm"))).toBeNull();
    edit("imaginary draft  \n");
    expect(byName(outbound("proposeTerm"))).toBeNull();
    edit("edited draft");
    expect(byName(outbound("proposeTerm"))).toBeTruthy();
    edit("imaginary draft");
    expect(byName(outbound("proposeTerm"))).toBeNull();
    edit("   ");
    expect(byName(outbound("proposeTerm"))).toBeNull();
  });

  it("入力の語の欄は空で、元の文と直した訳を参考に出す", async () => {
    await renderWithDraft();
    edit("edited draft");
    const dialog = openTermForm();
    expect(screen.getAllByRole("dialog")).toHaveLength(1);
    expect((within(dialog).getByLabelText(terms("officialJa")) as HTMLInputElement).value).toBe("");
    expect((within(dialog).getByLabelText(terms("officialEn")) as HTMLInputElement).value).toBe("");
    expect(within(dialog).getByText(`${terms("referenceOriginal")}: 架空の下書き`)).toBeTruthy();
    expect(within(dialog).getByText(`${terms("referenceEdited")}: edited draft`)).toBeTruthy();
  });

  it("入力を閉じると、直した文が残り、訳は作り直さない", async () => {
    await renderWithDraft();
    edit("edited draft");
    const dialog = openTermForm();
    fireEvent.click(within(dialog).getByRole("button", { name: tr("common.cancel") }));
    expect(editor().value).toBe("edited draft");
    expect(requestOutboundPreview).toHaveBeenCalledTimes(1);
  });

  it("入力で Esc を1回押すと、入力だけが閉じる", async () => {
    const { onClose } = await renderWithDraft();
    edit("edited draft");
    openTermForm();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: terms("createTitle") })).toBeNull();
    expect(screen.getByRole("dialog", { name: outbound("title") })).toBeTruthy();
    expect(editor().value).toBe("edited draft");
    expect(onClose).not.toHaveBeenCalled();
  });

  it("保存すると案を送り、送らずに送信前の画面へ戻る", async () => {
    vi.mocked(api.post).mockResolvedValue({ id: 1 });
    const { onConfirmedSend } = await renderWithDraft();
    edit("edited draft");
    const dialog = openTermForm();
    fireEvent.change(within(dialog).getByLabelText(terms("officialJa")), { target: { value: "架空の語" } });
    fireEvent.change(within(dialog).getByLabelText(terms("officialEn")), { target: { value: "imaginary word" } });
    await act(async () => {
      fireEvent.click(within(dialog).getByRole("button", { name: terms("propose") }));
    });
    expect(api.post).toHaveBeenCalledWith("/translation/terms", {
      kind: "name",
      note: null,
      words: [
        { lang: "ja", role: "official", word: "架空の語" },
        { lang: "en", role: "official", word: "imaginary word" },
      ],
    });
    expect(screen.getByText(outbound("proposedTitle"))).toBeTruthy();
    expect(screen.getByText(outbound("proposedBody"))).toBeTruthy();
    expect(editor().value).toBe("edited draft");
    expect(byName(outbound("proposeTerm"))).toBeTruthy();
    expect(onConfirmedSend).not.toHaveBeenCalled();
    expect(confirmOutboundDraft).not.toHaveBeenCalled();
    expect(requestOutboundPreview).toHaveBeenCalledTimes(1);
  });
});
