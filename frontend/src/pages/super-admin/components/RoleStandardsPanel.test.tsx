/**
 * 運営の「ロールの標準」（ADR-1104・card-3-screens §3-8）: 効く会社の数・確かめの前は送らない・送る中身。
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { rowMenuLabelKey } from "../../../constants/menuPermissions";
import { queryClient } from "../../../lib/query/apiQuery";
import { RoleStandardsPanel } from "./RoleStandardsPanel";

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn(), put: vi.fn(), delete: vi.fn() }));
vi.mock("../../../lib/api", () => ({ api: mock }));
vi.mock("../../../contexts/AuthContext", () => ({ useAuth: () => ({ user: { uid: "uid-A" }, loading: false }) }));
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, options?: object) => (options ? `${key} ${JSON.stringify(options)}` : key),
  }),
  initReactI18next: { type: "3rdParty", init: () => {} },
}));

const role = {
  id: 5, name: "Shared sales", color: null, priority: 300, description: null, system_key: null,
  permission_ids: [10], effective_tenant_count: 4, customized_tenant_count: 1,
};
const permission = { id: 10, key: "customers.view", resource: "customers", action: "view", description: "Fixture Permission", category: "customers" };
const effect = 'roleStandards.effect {"count":4,"customized":1}';

beforeEach(() => {
  vi.resetAllMocks();
  mock.get.mockImplementation(async (url: string) => {
    if (url === "/super-admin/role-standards") return [role];
    if (url === "/permissions") return [permission];
    throw new Error(`Unexpected GET ${url}`);
  });
  mock.put.mockResolvedValue({});
});
afterEach(() => {
  cleanup();
  queryClient.clear();
});

const leadsRadio = (name: string) =>
  within(screen.getByRole("radiogroup", { name: rowMenuLabelKey("leads") })).getByRole("radio", { name }) as HTMLButtonElement;

describe("RoleStandardsPanel", () => {
  it("shows how many companies the standard reaches", async () => {
    render(<RoleStandardsPanel />);
    expect(await screen.findByText(effect)).toBeTruthy();
  });

  it("sends only after the confirmation, with the checked ids", async () => {
    render(<RoleStandardsPanel />);
    await screen.findByText(effect);
    await waitFor(() => expect(leadsRadio("roles.stateOff").disabled).toBe(false));
    const save = screen.getByRole("button", { name: "roles.saveChanges" }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    fireEvent.click(leadsRadio("roles.stateOff"));
    fireEvent.click(save);

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText(effect)).toBeTruthy();
    expect(within(dialog).getByText('roleStandards.confirmAdded {"count":0}')).toBeTruthy();
    expect(within(dialog).getByText('roleStandards.confirmRemoved {"count":1}')).toBeTruthy();
    expect(mock.put).not.toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole("button", { name: "roles.saveChanges" }));
    await waitFor(() =>
      expect(mock.put).toHaveBeenCalledExactlyOnceWith("/super-admin/role-standards/5/permissions", { permission_ids: [] }),
    );
  });
});
