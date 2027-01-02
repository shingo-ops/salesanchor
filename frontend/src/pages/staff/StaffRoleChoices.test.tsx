import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createInstance } from "i18next";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import StaffPage from "./StaffPage";
import StaffEditPage from "./StaffEditPage";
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

// 一覧に無い役割を、今持っている人
const CURRENT_ROLE = "Fixture current role";
const person = {
  id: 5,
  tenant_id: 1,
  user_id: 50,
  staff_code: "EMP-FIXTURE",
  surname_jp: "Fixture",
  given_name_jp: "Person",
  surname_kana: null,
  given_name_kana: null,
  surname_en: "Fixture",
  given_name_en: "Person",
  primary_email: "person@example.test",
  discord_user_id: null,
  role_id: 1,
  role_name: CURRENT_ROLE,
  status: "active",
  emails: [],
  ui_preferences: null,
  created_at: "2030-01-01T00:00:00Z",
  updated_at: "2030-01-01T00:00:00Z",
};
const roles = [{ id: 2, name: "Fixture role" }];

function mount(path: string) {
  render(
    <I18nextProvider i18n={instance}>
      <MemoryRouter initialEntries={[path]}>
        <UiPrefsProvider>
          <Routes>
            <Route path="/staff" element={<StaffPage />} />
            <Route path="/staff/:id/edit" element={<StaffEditPage />} />
          </Routes>
        </UiPrefsProvider>
      </MemoryRouter>
    </I18nextProvider>,
  );
}

function expectCurrentRoleSelected(select: HTMLSelectElement) {
  expect(select.value).toBe("1");
  expect(select.selectedOptions[0].textContent).toBe(CURRENT_ROLE);
}

beforeEach(async () => {
  vi.resetAllMocks();
  instance = createInstance();
  await instance.init({ lng: "en", resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  mock.get.mockImplementation(async (url: string) => {
    if (url === "/staff/me") throw new Error("Fixture staff unlinked");
    if (url === "/staff") return [person];
    if (url === "/staff/5") return person;
    if (url === "/roles" || url === "/roles?scope=role_page") return roles;
    if (url === "/me/permissions") return { permissions: ["staff.create", "staff.update"] };
    throw new Error("Unexpected GET " + url);
  });
});
afterEach(() => {
  cleanup();
  queryClient.clear();
  vi.restoreAllMocks();
});

describe("current role that is not in the role list", () => {
  it("stays selected in the edit drawer", async () => {
    mount("/staff");
    await waitFor(() => expect(screen.getByRole("button", { name: tr("common.edit") })).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: tr("common.edit") }));

    const dialog = await screen.findByRole("dialog", { name: tr("staff.editStaff") });
    expectCurrentRoleSelected(within(dialog).getByLabelText(new RegExp(tr("staff.role"))) as HTMLSelectElement);
  });

  it("stays selected in the full edit page", async () => {
    mount("/staff/5/edit");

    expectCurrentRoleSelected((await screen.findByLabelText(new RegExp(tr("staff.role")))) as HTMLSelectElement);
  });

  it("is not offered when registering a new person", async () => {
    mount("/staff");
    fireEvent.click(await screen.findByRole("button", { name: tr("staff.newStaff") }));

    const dialog = screen.getByRole("dialog", { name: tr("staff.newStaff") });
    expect(await within(dialog).findByRole("option", { name: "Fixture role" })).toBeTruthy();
    expect(within(dialog).queryByRole("option", { name: CURRENT_ROLE })).toBeNull();
  });
});
