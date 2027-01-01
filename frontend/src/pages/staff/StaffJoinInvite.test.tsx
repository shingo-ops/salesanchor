import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createInstance } from "i18next";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import StaffPage from "./StaffPage";
import { UiPrefsProvider } from "../../contexts/UiPrefsContext";
import en from "../../locales/en.json";
import { queryClient } from "../../lib/query/apiQuery";

const mock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  patch: vi.fn(),
  delete: vi.fn(),
  user: { uid: "fixture-user" },
}));
vi.mock("../../lib/api", () => ({ api: mock }));
vi.mock("../../contexts/AuthContext", () => ({ useAuth: () => ({ user: mock.user, loading: false }) }));

let instance = createInstance();
const tr = (key: string) => String(instance.t(key));
let writeText: ReturnType<typeof vi.fn>;
let permissions: string[];

const URL_1 = "https://app.example.test/staff-join#k=1.fixturekey";
const roles = [{ id: 2, name: "Fixture role" }];
// スタッフの一覧にだけあり、招待の一覧には無い役割
const NOT_INVITABLE = { id: 3, name: "Fixture hidden role" };
// 消した一覧のボタンの英語名（この試験の表示は英語）
const REMOVED_LIST_BUTTON = "Invite links";
const REVOKE_PATH = "/staff/join-invites/11/revoke";

function mount() {
  render(
    <I18nextProvider i18n={instance}>
      <MemoryRouter initialEntries={["/staff"]}>
        <UiPrefsProvider>
          <StaffPage />
        </UiPrefsProvider>
      </MemoryRouter>
    </I18nextProvider>,
  );
}

async function createInvite() {
  mount();
  fireEvent.click(await screen.findByRole("button", { name: tr("staff.join.createButton") }));
  const dialog = screen.getByRole("dialog", { name: tr("staff.join.createTitle") });
  fireEvent.change(within(dialog).getByLabelText(new RegExp(tr("staff.role"))), { target: { value: "2" } });
  fireEvent.click(within(dialog).getByRole("button", { name: tr("staff.join.create") }));
  await within(dialog).findByLabelText(tr("staff.join.inviteUrl"));
  return dialog;
}

function confirmRevoke() {
  const confirm = screen.getByRole("dialog", { name: tr("staff.join.revokeTitle") });
  fireEvent.click(within(confirm).getByRole("button", { name: tr("staff.join.revoke") }));
}

const revokePosts = () => mock.post.mock.calls.filter((call) => call[0] === REVOKE_PATH);

beforeEach(async () => {
  vi.resetAllMocks();
  permissions = ["staff.create", "staff.update", "staff.delete"];
  writeText = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
  instance = createInstance();
  await instance.init({ lng: "en", resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  mock.get.mockImplementation(async (url: string) => {
    if (url === "/staff/me") throw new Error("Fixture staff unlinked");
    if (url === "/staff") return [];
    if (url === "/roles") return [...roles, NOT_INVITABLE];
    if (url === "/roles?scope=role_page") return roles;
    if (url === "/me/permissions") return { permissions };
    throw new Error("Unexpected GET " + url);
  });
  mock.post.mockImplementation(async (url: string) => {
    if (url === "/staff/join-invites") return { id: 11, url: URL_1, expires_at: "2030-01-01T00:00:00Z" };
    if (url === REVOKE_PATH) return { id: 11, status: "revoked" };
    throw new Error("Unexpected POST " + url);
  });
});
afterEach(() => {
  cleanup();
  queryClient.clear();
  vi.restoreAllMocks();
});

describe("StaffPage invite link modals (ADR-1068)", () => {
  it("creating an invite shows a read-only url and a copy button that copies it", async () => {
    mount();
    fireEvent.click(await screen.findByRole("button", { name: tr("staff.join.createButton") }));
    const dialog = screen.getByRole("dialog", { name: tr("staff.join.createTitle") });

    fireEvent.change(within(dialog).getByLabelText(new RegExp(tr("staff.role"))), { target: { value: "2" } });
    fireEvent.click(within(dialog).getByRole("button", { name: tr("staff.join.create") }));

    const field = (await within(dialog).findByLabelText(tr("staff.join.inviteUrl"))) as HTMLInputElement;
    expect(mock.post).toHaveBeenCalledWith("/staff/join-invites", { role_id: 2 });
    expect(field.value).toBe(URL_1);
    expect(field.readOnly).toBe(true);
    fireEvent.click(within(dialog).getByRole("button", { name: tr("staff.join.copy") }));
    expect(writeText).toHaveBeenCalledWith(URL_1);
    expect(await within(dialog).findByRole("button", { name: tr("staff.join.copied") })).toBeTruthy();
  });

  it("offers only the roles shown on the roles page", async () => {
    mount();
    fireEvent.click(await screen.findByRole("button", { name: tr("staff.join.createButton") }));
    const dialog = screen.getByRole("dialog", { name: tr("staff.join.createTitle") });

    expect(await within(dialog).findByRole("option", { name: "Fixture role" })).toBeTruthy();
    expect(within(dialog).queryByRole("option", { name: NOT_INVITABLE.name })).toBeNull();
  });

  it("has the create button and no invite list button", async () => {
    mount();
    expect(await screen.findByRole("button", { name: tr("staff.join.createButton") })).toBeTruthy();
    expect(screen.queryByRole("button", { name: REMOVED_LIST_BUTTON })).toBeNull();
  });

  it("revoke asks for confirmation, posts once, then removes the url", async () => {
    const dialog = await createInvite();

    fireEvent.click(within(dialog).getByRole("button", { name: tr("staff.join.revoke") }));
    expect(revokePosts()).toHaveLength(0);
    confirmRevoke();

    expect(await within(dialog).findByText(tr("staff.join.revoked"))).toBeTruthy();
    expect(revokePosts()).toEqual([[REVOKE_PATH, {}]]);
    expect(within(dialog).queryByLabelText(tr("staff.join.inviteUrl"))).toBeNull();

    // reopening starts again from the role selection
    fireEvent.click(within(dialog).getAllByRole("button", { name: tr("common.close") })[0]);
    expect(screen.queryByRole("dialog", { name: tr("staff.join.createTitle") })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: tr("staff.join.createButton") }));
    const reopened = screen.getByRole("dialog", { name: tr("staff.join.createTitle") });
    expect(within(reopened).getByLabelText(new RegExp(tr("staff.role")))).toBeTruthy();
    expect(within(reopened).queryByText(tr("staff.join.revoked"))).toBeNull();
  });

  it("keeps the url and shows the error when revoke fails", async () => {
    const dialog = await createInvite();
    mock.post.mockRejectedValueOnce(new Error("Fixture revoke failure"));

    fireEvent.click(within(dialog).getByRole("button", { name: tr("staff.join.revoke") }));
    confirmRevoke();

    expect(await within(dialog).findByText("Fixture revoke failure")).toBeTruthy();
    expect((within(dialog).getByLabelText(tr("staff.join.inviteUrl")) as HTMLInputElement).value).toBe(URL_1);
    expect(within(dialog).queryByText(tr("staff.join.revoked"))).toBeNull();
  });

  it("cannot be closed while revoke is being sent", async () => {
    const dialog = await createInvite();
    let finish: (value: unknown) => void = () => {};
    mock.post.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve; }));

    fireEvent.click(within(dialog).getByRole("button", { name: tr("staff.join.revoke") }));
    confirmRevoke();
    // the header close button is the first one
    fireEvent.click(within(dialog).getAllByRole("button", { name: tr("common.close") })[0]);
    expect(screen.getByRole("dialog", { name: tr("staff.join.createTitle") })).toBeTruthy();

    finish({ id: 11, status: "revoked" });
    expect(await within(dialog).findByText(tr("staff.join.revoked"))).toBeTruthy();
  });

  it("Escape on the revoke confirmation closes only the confirmation", async () => {
    const dialog = await createInvite();

    fireEvent.click(within(dialog).getByRole("button", { name: tr("staff.join.revoke") }));
    expect(screen.getByRole("dialog", { name: tr("staff.join.revokeTitle") })).toBeTruthy();
    fireEvent.keyDown(document, { key: "Escape" });

    expect(screen.queryByRole("dialog", { name: tr("staff.join.revokeTitle") })).toBeNull();
    expect(screen.getByRole("dialog", { name: tr("staff.join.createTitle") })).toBeTruthy();
    expect((within(dialog).getByLabelText(tr("staff.join.inviteUrl")) as HTMLInputElement).value).toBe(URL_1);
    expect(revokePosts()).toHaveLength(0);
  });

  it("people without staff.create do not see the invite buttons", async () => {
    permissions = ["staff.view"];
    mount();
    await waitFor(() => expect(mock.get).toHaveBeenCalledWith("/me/permissions"));
    await screen.findByText(tr("staff.noStaff"));

    expect(screen.queryByRole("button", { name: tr("staff.join.createButton") })).toBeNull();
  });
});
