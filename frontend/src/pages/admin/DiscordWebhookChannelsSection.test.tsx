import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { createInstance } from "i18next";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DiscordWebhookChannelsSection } from "./DiscordWebhookChannelsSection";
import NotificationsPage from "../notifications/NotificationsPage";
import en from "../../locales/en.json";
import { queryClient } from "../../lib/query/apiQuery";
import { usePermissions } from "../../hooks/usePermissions";

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), delete: vi.fn(), patch: vi.fn() }));
vi.mock("../../lib/api", () => ({ api: mock }));

let instance = createInstance();
let perms: string[] = [];
const channel = { id: 1, channel_name: "Fixture Channel", webhook_url: "https://example.invalid/hook", event_types: "[]", is_active: true, created_at: "" };

function view(ui: React.ReactElement) {
  return render(<I18nextProvider i18n={instance}>{ui}</I18nextProvider>);
}
function PermsReady() {
  const { loading } = usePermissions();
  return loading ? null : <span data-testid="perms-ready" />;
}
const channelReads = () => mock.get.mock.calls.filter((c) => c[0] === "/notification-channels");

beforeEach(async () => {
  vi.resetAllMocks();
  queryClient.clear();
  instance = createInstance();
  await instance.init({ lng: "en", resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  mock.get.mockImplementation(async (url: string) => {
    if (url === "/me/permissions") return { permissions: perms };
    if (url === "/notification-channels") return [channel];
    if (url === "/notification-event-types") return [];
    return [];
  });
});
afterEach(() => cleanup());

describe("DiscordWebhookChannelsSection", () => {
  it("(a) renders nothing and reads nothing without permissions", async () => {
    perms = [];
    const { container } = view(<><PermsReady /><DiscordWebhookChannelsSection /></>);
    await screen.findByTestId("perms-ready");
    expect(container.querySelector(".dc-card-head")).toBeNull();
    expect(channelReads()).toHaveLength(0);
  });

  it("(b) renders nothing and reads nothing with notifications.view only", async () => {
    perms = ["notifications.view"];
    const { container } = view(<><PermsReady /><DiscordWebhookChannelsSection /></>);
    await screen.findByTestId("perms-ready");
    expect(container.querySelector(".dc-card-head")).toBeNull();
    expect(channelReads()).toHaveLength(0);
  });

  it("(c) shows the list and the add button with view and manage", async () => {
    perms = ["notifications.view", "notifications.manage"];
    view(<DiscordWebhookChannelsSection />);
    expect(await screen.findByText("Fixture Channel")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add channel" })).toBeTruthy();
  });

  it("(d) shows the copy at once and the spinner in the card head while refetching", async () => {
    perms = ["notifications.view", "notifications.manage"];
    const first = view(<DiscordWebhookChannelsSection />);
    await screen.findByText("Fixture Channel");
    first.unmount();

    let resolveChannels: (v: unknown) => void = () => {};
    mock.get.mockImplementation(async (url: string) => {
      if (url === "/notification-channels") return new Promise<unknown>((r) => { resolveChannels = r; });
      if (url === "/me/permissions") return { permissions: perms };
      return [];
    });
    const { container } = view(<DiscordWebhookChannelsSection />);
    expect(await screen.findByText("Fixture Channel")).toBeTruthy();
    await waitFor(() => expect(container.querySelector(".dc-card-head .sa-spinner")).not.toBeNull());
    await act(async () => { resolveChannels([channel]); });
    await waitFor(() => expect(container.querySelector(".dc-card-head .sa-spinner")).toBeNull());
  });
});

describe("NotificationsPage", () => {
  it("does not read the webhook channels any more", async () => {
    perms = ["notifications.view", "notifications.manage"];
    view(<><PermsReady /><NotificationsPage /></>);
    await screen.findByTestId("perms-ready");
    expect(channelReads()).toHaveLength(0);
  });
});
