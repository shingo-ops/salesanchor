/**
 * ADR-1091 §4-3: カルテの下の帯（ActionBar）の出し分けの試験。
 * 帯はすべての段階で出す。大きいボタンは段階で決め、メニューのリンクは「登録が済んでいるか」だけで決める。
 * 試験の題は英語（lint の決まり local/no-japanese-literal）。
 */
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ja from "../../locales/ja.json";

const lookup = (key: string): string => {
  const v = key.split(".").reduce<unknown>(
    (o, k) => (o && typeof o === "object" ? (o as Record<string, unknown>)[k] : undefined),
    ja,
  );
  return typeof v === "string" ? v : key;
};

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: lookup, i18n: { language: "ja" } }),
}));
vi.mock("../../hooks/usePermissions", () => ({
  usePermissions: () => ({ loading: false, hasPermission: () => true }),
}));
vi.mock("../../lib/api", () => ({
  api: { get: vi.fn(() => Promise.resolve([])), post: vi.fn(() => Promise.resolve({})) },
}));
vi.mock("../../components/loading/Toast", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../components/loading/Toast")>();
  return { ...actual, toast: { ...actual.toast, success: vi.fn(), error: vi.fn(), info: vi.fn() } };
});

import { toast } from "../../components/loading/Toast";
import { api } from "../../lib/api";
import { ActionBar } from "./InboxKartePanel";
import type { RegistrationLinkInsertResult } from "./registrationLinkMessage";

const CONVERT = lookup("inbox.actionConvert");
const INVOICE = lookup("inbox.actionCreateInvoice");
const REGISTER = lookup("registration.generateLink");
const ADD_ADDRESS = lookup("registration.generateAddressLink");
const CHANGE_BILLING = lookup("registration.generateChangeBillingLink");

function renderBar(status: string, registrationCompleted: boolean, onInsertLink = vi.fn((): RegistrationLinkInsertResult => "inserted")) {
  return render(
    <ActionBar
      status={status}
      registrationCompleted={registrationCompleted}
      leadId={1}
      onConvertLead={vi.fn()}
      onCreateInvoice={vi.fn()}
      canMerge={true}
      onMerge={vi.fn()}
      onInsertLink={onInsertLink}
    />,
  );
}

describe("Karte action bar (ADR-1091)", () => {
  afterEach(cleanup);

  it.each([
    ["negotiating", INVOICE],
    ["follow_up_short", INVOICE],
    ["follow_up_long", INVOICE],
    ["existing_customer", INVOICE],
    ["lead", CONVERT],
  ])("status %s shows the primary button", (status, label) => {
    renderBar(status, false);
    expect(screen.getByTestId("karte-action-bar")).toBeTruthy();
    expect(screen.getByTestId("karte-action-primary").textContent).toBe(label);
  });

  it.each(["lost", "out_of_scope"])("status %s shows the bar without a primary button", (status) => {
    renderBar(status, false);
    expect(screen.getByTestId("karte-action-bar")).toBeTruthy();
    expect(screen.queryByTestId("karte-action-primary")).toBeNull();
    expect(screen.getByTestId("karte-action-overflow")).toBeTruthy();
  });

  it.each(["lead", "negotiating", "follow_up_short", "existing_customer", "lost"])(
    "status %s, not registered: menu has only the registration link",
    (status) => {
      renderBar(status, false);
      fireEvent.click(screen.getByTestId("karte-action-overflow"));
      expect(screen.getByText(REGISTER)).toBeTruthy();
      expect(screen.queryByText(ADD_ADDRESS)).toBeNull();
      expect(screen.queryByText(CHANGE_BILLING)).toBeNull();
    },
  );

  it.each(["lead", "negotiating", "follow_up_long", "existing_customer", "lost"])(
    "status %s, registered: menu has add-address and change-billing, no registration link",
    (status) => {
      renderBar(status, true);
      fireEvent.click(screen.getByTestId("karte-action-overflow"));
      expect(screen.queryByText(REGISTER)).toBeNull();
      expect(screen.getByText(ADD_ADDRESS)).toBeTruthy();
      expect(screen.getByText(CHANGE_BILLING)).toBeTruthy();
    },
  );
});

describe("Karte action bar registration link", () => {
  const URL = "https://app.salesanchor.jp/register/token";

  beforeEach(() => {
    vi.mocked(api.post).mockReset().mockResolvedValue({ registration_url: URL });
    vi.mocked(toast.success).mockReset();
    vi.mocked(toast.error).mockReset();
    vi.mocked(toast.info).mockReset();
  });
  afterEach(cleanup);

  async function clickRegister() {
    fireEvent.click(screen.getByTestId("karte-action-overflow"));
    await act(async () => { fireEvent.click(screen.getByText(REGISTER)); });
  }

  it("closes the menu and notifies when the link goes into the reply box", async () => {
    const onInsertLink = vi.fn((): RegistrationLinkInsertResult => "inserted");
    renderBar("lead", false, onInsertLink);
    await clickRegister();
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
    expect(onInsertLink).toHaveBeenCalledTimes(1);
    expect(onInsertLink).toHaveBeenCalledWith(1, "register", URL);
    expect(toast.success).toHaveBeenCalledTimes(1);
  });

  it("shows the link and the copy button when it cannot be inserted", async () => {
    renderBar("lead", false, vi.fn((): RegistrationLinkInsertResult => "not_now"));
    await clickRegister();
    expect(screen.getByText(URL)).toBeTruthy();
    expect(screen.getByText(lookup("registration.copyLink"))).toBeTruthy();
    expect(toast.success).not.toHaveBeenCalled();
  });

  it("notifies the failure and keeps the menu open", async () => {
    vi.mocked(api.post).mockRejectedValue(new Error("boom"));
    const onInsertLink = vi.fn((): RegistrationLinkInsertResult => "inserted");
    renderBar("lead", false, onInsertLink);
    await clickRegister();
    expect(toast.error).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("menu")).toBeTruthy();
    expect(onInsertLink).not.toHaveBeenCalled();
  });

  it("does nothing when the bar is gone before the link arrives", async () => {
    let resolve: (v: unknown) => void = () => undefined;
    vi.mocked(api.post).mockReturnValue(new Promise((r) => { resolve = r; }));
    const onInsertLink = vi.fn((): RegistrationLinkInsertResult => "inserted");
    const view = renderBar("lead", false, onInsertLink);
    await clickRegister();
    view.unmount();
    await act(async () => { resolve({ registration_url: URL }); });
    expect(onInsertLink).not.toHaveBeenCalled();
    expect(toast.success).not.toHaveBeenCalled();
    expect(toast.error).not.toHaveBeenCalled();
  });

  it("opens the closed menu again and tells where the link is", async () => {
    let resolve: (v: unknown) => void = () => undefined;
    vi.mocked(api.post).mockReturnValue(new Promise((r) => { resolve = r; }));
    renderBar("lead", false, vi.fn((): RegistrationLinkInsertResult => "not_now"));
    await clickRegister();
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("menu")).toBeNull();
    await act(async () => { resolve({ registration_url: URL }); });
    expect(screen.getByText(URL)).toBeTruthy();
    expect(screen.getByText(lookup("registration.copyLink"))).toBeTruthy();
    expect(toast.info).toHaveBeenCalledTimes(1);
    expect(toast.info).toHaveBeenCalledWith(lookup("registration.linkReady"));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("tells why the link is not in the reply box when the conversation cannot be sent to", async () => {
    renderBar("lead", false, vi.fn((): RegistrationLinkInsertResult => "cannot_send"));
    await clickRegister();
    expect(screen.getByText(URL)).toBeTruthy();
    expect(screen.getByText(lookup("registration.copyLink"))).toBeTruthy();
    expect(toast.info).toHaveBeenCalledTimes(0);
    const note = screen.getByRole("alert");
    expect(note.textContent).toBe(lookup("registration.linkNotInserted"));
    const item = screen.getByText(REGISTER);
    expect(item.compareDocumentPosition(note) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(note.compareDocumentPosition(screen.getByText(URL)) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(toast.success).not.toHaveBeenCalled();
  });

  it("keeps the note with the link when the menu is closed and opened again", async () => {
    renderBar("lead", false, vi.fn((): RegistrationLinkInsertResult => "cannot_send"));
    await clickRegister();
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("menu")).toBeNull();
    fireEvent.click(screen.getByTestId("karte-action-overflow"));
    expect(screen.getByRole("alert").textContent).toBe(lookup("registration.linkNotInserted"));
    expect(screen.getByText(URL)).toBeTruthy();
  });

  it("removes the note when the link goes into the reply box on the next try", async () => {
    const onInsertLink = vi.fn((): RegistrationLinkInsertResult => "inserted")
      .mockReturnValueOnce("cannot_send");
    renderBar("lead", false, onInsertLink);
    await clickRegister();
    expect(screen.getByRole("alert")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByText(REGISTER)); });
    expect(onInsertLink).toHaveBeenCalledTimes(2);
    fireEvent.click(screen.getByTestId("karte-action-overflow"));
    expect(screen.getByRole("menu")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText(URL)).toBeNull();
  });

  it.each([
    [ADD_ADDRESS, "add_address"],
    [CHANGE_BILLING, "change_billing"],
  ])("passes the link type for each menu item: %s", async (label, type) => {
    const onInsertLink = vi.fn((): RegistrationLinkInsertResult => "inserted");
    renderBar("lead", true, onInsertLink);
    fireEvent.click(screen.getByTestId("karte-action-overflow"));
    await act(async () => { fireEvent.click(screen.getByText(label)); });
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(api.post).toHaveBeenCalledWith("/registration-tokens", { lead_id: 1, type });
    expect(onInsertLink).toHaveBeenCalledTimes(1);
    expect(onInsertLink).toHaveBeenCalledWith(1, type, URL);
  });
});
