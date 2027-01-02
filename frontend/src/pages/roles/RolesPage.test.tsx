/**
 * ロール画面（ADR-1104・card-3-screens §3-7）: 札・共通ロールの扱い・標準に戻す。
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { rowMenuLabelKey } from "../../constants/menuPermissions";
import { queryClient } from "../../lib/query/apiQuery";
import RolesPage from "./RolesPage";

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn(), put: vi.fn(), delete: vi.fn() }));
vi.mock("../../lib/api", () => ({ api: mock }));
vi.mock("../../contexts/AuthContext", () => ({ useAuth: () => ({ user: { uid: "uid-A" }, loading: false }) }));
vi.mock("../../hooks/usePermissions", () => ({ usePermissions: () => ({ hasPermission: () => true, loading: false }) }));
vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
  initReactI18next: { type: "3rdParty", init: () => {} },
}));

const base = { color: null, priority: 300, is_system: false, description: null, created_at: "", updated_at: "" };
const standard = { ...base, id: 1, name: "Standard role", is_shared: true, is_customized: false };
const customized = { ...base, id: 2, name: "Customized role", is_shared: true, is_customized: true };
const company = { ...base, id: 3, name: "Company role", is_shared: false, is_customized: false };
const permission = { id: 10, key: "customers.view", resource: "customers", action: "view", description: "Fixture Permission", category: "customers" };

let resetDone = false;

beforeEach(() => {
  vi.resetAllMocks();
  resetDone = false;
  mock.get.mockImplementation(async (url: string) => {
    if (url === "/roles?scope=role_page") {
      return [standard, { ...customized, is_customized: !resetDone }, company];
    }
    if (url === "/permissions") return [permission];
    if (url === "/roles/2/permissions") return resetDone ? [permission] : [];
    if (url === "/roles/1/permissions" || url === "/roles/3/permissions") return [permission];
    throw new Error(`Unexpected GET ${url}`);
  });
  mock.post.mockImplementation(async () => {
    resetDone = true;
    return {};
  });
});
afterEach(() => {
  cleanup();
  queryClient.clear();
});

async function open(name?: string) {
  render(<RolesPage />);
  await screen.findAllByText(standard.name);
  if (name) fireEvent.click(screen.getByRole("button", { name }));
}
const leadsRadio = (name: string) =>
  within(screen.getByRole("radiogroup", { name: rowMenuLabelKey("leads") })).getByRole("radio", { name }) as HTMLButtonElement;

describe("shared role badges and buttons", () => {
  it("shows the standard badge and no edit or delete on a shared role", async () => {
    await open();
    expect(screen.getByText("roles.badgeStandard")).toBeTruthy();
    expect(screen.queryByText("roles.badgeCustomized")).toBeNull();
    expect(screen.getByText(/roles\.sharedRoleNote/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "common.edit" })).toBeNull();
    expect(screen.queryByRole("button", { name: "common.delete" })).toBeNull();
    expect(screen.queryByRole("button", { name: "roles.resetToStandard" })).toBeNull();
  });

  it("shows the customized badge and the reset button", async () => {
    await open(customized.name);
    expect(screen.getByText("roles.badgeCustomized")).toBeTruthy();
    expect(screen.getByRole("button", { name: "roles.resetToStandard" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "common.edit" })).toBeNull();
    expect(screen.queryByRole("button", { name: "common.delete" })).toBeNull();
  });

  it("keeps edit and delete on a company role, without badge or note", async () => {
    await open(company.name);
    expect(screen.getByRole("button", { name: "common.edit" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "common.delete" })).toBeTruthy();
    expect(screen.queryByText("roles.badgeStandard")).toBeNull();
    expect(screen.queryByText(/roles\.sharedRoleNote/)).toBeNull();
  });
});

describe("reset to standard", () => {
  it("asks first, then sends, and reads the list and permissions again", async () => {
    await open(customized.name);
    await waitFor(() => expect(leadsRadio("roles.stateOff").getAttribute("aria-checked")).toBe("true"));
    fireEvent.click(screen.getByRole("button", { name: "roles.resetToStandard" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("roles.resetConfirm")).toBeTruthy();
    expect(mock.post).not.toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole("button", { name: "roles.resetToStandard" }));
    await waitFor(() => expect(mock.post).toHaveBeenCalledExactlyOnceWith("/roles/2/permissions/reset", {}));
    await waitFor(() => expect(screen.getByText("roles.badgeStandard")).toBeTruthy());
    await waitFor(() => expect(leadsRadio("roles.stateView").getAttribute("aria-checked")).toBe("true"));
    expect(screen.queryByText(/roles\.unsavedChanges/)).toBeNull();
  });

  it("clears the failure message when a retry succeeds", async () => {
    mock.post.mockRejectedValueOnce(new Error("Fixture failure"));
    await open(customized.name);
    await waitFor(() => expect(leadsRadio("roles.stateOff").getAttribute("aria-checked")).toBe("true"));

    fireEvent.click(screen.getByRole("button", { name: "roles.resetToStandard" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "roles.resetToStandard" }));
    await waitFor(() => expect(screen.getByText("Fixture failure")).toBeTruthy());
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    fireEvent.click(screen.getByRole("button", { name: "roles.resetToStandard" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "roles.resetToStandard" }));
    await waitFor(() => expect(screen.getByText("roles.badgeStandard")).toBeTruthy());
    expect(mock.post).toHaveBeenCalledTimes(2);
    expect(screen.queryByText("Fixture failure")).toBeNull();
  });

  it("cannot be pressed while there are unsaved changes", async () => {
    await open(customized.name);
    await waitFor(() => expect(leadsRadio("roles.stateView").disabled).toBe(false));
    fireEvent.click(leadsRadio("roles.stateView"));
    expect((screen.getByRole("button", { name: "roles.resetToStandard" }) as HTMLButtonElement).disabled).toBe(true);
  });
});
