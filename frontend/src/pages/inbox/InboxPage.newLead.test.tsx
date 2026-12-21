/**
 * 受信箱ヘッダーの「新規リード」入口の試験: PC・権限ありで出る／権限なし・スマホでは出ない。
 * 試験の題は英語（lint の決まり local/no-japanese-literal）。
 */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ja from "../../locales/ja.json";

const lookup = (key: string): string => {
  const v = key.split(".").reduce<unknown>(
    (o, k) => (o && typeof o === "object" ? (o as Record<string, unknown>)[k] : undefined),
    ja,
  );
  return typeof v === "string" ? v : key;
};

const mocks = vi.hoisted(() => ({ isMobile: false, allowed: true }));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: lookup, i18n: { language: "ja" } }),
}));
vi.mock("../../hooks/usePermissions", () => ({
  usePermissions: () => ({ loading: false, hasPermission: () => mocks.allowed }),
}));
vi.mock("../../hooks/useIsMobile", () => ({ useIsMobile: () => mocks.isMobile }));
vi.mock("../../hooks/useMobileTabbarHidden", () => ({ useHideMobileTabbar: () => undefined }));
vi.mock("../../lib/api", () => ({
  api: { get: vi.fn(() => Promise.resolve([])), post: vi.fn(() => Promise.resolve({})) },
}));
vi.mock("./useInboxState", () => ({
  useInboxState: () => ({
    t: lookup,
    inboxSettings: { showRightPanel: false },
    showSettings: false,
    setShowSettings: vi.fn(),
    updateInboxSetting: vi.fn(),
    selectedLeadId: null,
    statusTab: "all",
    unreadOnly: false,
    followUpOnly: false,
    platformFilter: "all",
    excludeConfirm: null,
    showKartePanel: false,
    showProfileModal: false,
    avatarErrors: {},
  }),
}));
vi.mock("./InboxConversationList", () => ({ InboxConversationList: () => null }));
vi.mock("./InboxConversationListMobile", () => ({ InboxConversationListMobile: () => null }));
vi.mock("./InboxMessageThread", () => ({ InboxMessageThread: () => null }));
vi.mock("./InboxKartePanel", () => ({ InboxKartePanel: () => null }));
vi.mock("./InboxSettingsModal", () => ({ InboxSettingsModal: () => null }));
vi.mock("./InboxProfileModal", () => ({ InboxProfileModal: () => null }));

import InboxPage from "./InboxPage";

function renderPage() {
  render(
    <MemoryRouter>
      <InboxPage />
    </MemoryRouter>,
  );
}

describe("InboxPage new lead entry", () => {
  beforeEach(() => {
    mocks.isMobile = false;
    mocks.allowed = true;
  });
  afterEach(cleanup);

  it("shows the button on PC with permission and opens the create modal", () => {
    renderPage();
    const button = screen.getAllByRole("button").find((b) => b.textContent === ja.inbox.newLead);
    expect(button).toBeTruthy();
    expect(screen.queryByText(ja.leads.newLeadTitle)).toBeNull();
    fireEvent.click(button as HTMLElement);
    expect(screen.getByText(ja.leads.newLeadTitle)).toBeTruthy();
  });

  it("hides the button without permission", () => {
    mocks.allowed = false;
    renderPage();
    expect(screen.queryByText(ja.inbox.newLead)).toBeNull();
  });

  it("hides the button on mobile", () => {
    mocks.isMobile = true;
    renderPage();
    expect(screen.queryByText(ja.inbox.newLead)).toBeNull();
  });
});
