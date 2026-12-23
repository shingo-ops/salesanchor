import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createInstance } from "i18next";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DiscordWebhookChannelsSection } from "./DiscordWebhookChannelsSection";
import NotificationsPage from "../notifications/NotificationsPage";
import en from "../../locales/en.json";
import { queryClient } from "../../lib/query/apiQuery";
import { usePermissions } from "../../hooks/usePermissions";
import { ApiError } from "../../lib/api";
import { RealtimeContext, type RealtimeHandler } from "../../lib/realtime/context";

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), delete: vi.fn(), patch: vi.fn() }));
vi.mock("../../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../../lib/api")>("../../lib/api");
  return { ...actual, api: mock };
});

let instance = createInstance();
let perms: string[] = [];
let statuses: { id: number; syncable: boolean; reason: string | null }[] = [];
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
  statuses = [{ id: 1, syncable: true, reason: null }];
  instance = createInstance();
  await instance.init({ lng: "en", resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  mock.get.mockImplementation(async (url: string) => {
    if (url === "/me/permissions") return { permissions: perms };
    if (url === "/notification-channels") return [channel];
    if (url === "/notification-event-types") return [];
    if (url === "/notification-channels/room-status") return statuses;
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
    expect(await screen.findByDisplayValue("Fixture Channel")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add channel" })).toBeTruthy();
  });

  it("(d) shows the copy at once and the spinner in the card head while refetching", async () => {
    perms = ["notifications.view", "notifications.manage"];
    const first = view(<DiscordWebhookChannelsSection />);
    await screen.findByDisplayValue("Fixture Channel");
    first.unmount();

    let resolveChannels: (v: unknown) => void = () => {};
    mock.get.mockImplementation(async (url: string) => {
      if (url === "/notification-channels") return new Promise<unknown>((r) => { resolveChannels = r; });
      if (url === "/me/permissions") return { permissions: perms };
      return [];
    });
    const { container } = view(<DiscordWebhookChannelsSection />);
    expect(await screen.findByDisplayValue("Fixture Channel")).toBeTruthy();
    await waitFor(() => expect(container.querySelector(".dc-card-head .sa-spinner")).not.toBeNull());
    await act(async () => { resolveChannels([channel]); });
    await waitFor(() => expect(container.querySelector(".dc-card-head .sa-spinner")).toBeNull());
  });
});

describe("destination cards (ADR-1095)", () => {
  const nameInput = () => screen.getByRole("textbox", { name: "Channel name" }) as HTMLInputElement;
  const urlInput = () => screen.getByRole("textbox", { name: "Webhook URL" }) as HTMLInputElement;
  beforeEach(() => { perms = ["notifications.view", "notifications.manage"]; });

  it("shows one card per row with the name and URL filled in", async () => {
    mock.get.mockImplementation(async (url: string) => {
      if (url === "/me/permissions") return { permissions: perms };
      if (url === "/notification-channels") return [channel, { ...channel, id: 2, channel_name: "Second", webhook_url: "https://example.invalid/two" }];
      if (url === "/notification-channels/room-status") return [{ id: 1, syncable: true, reason: null }, { id: 2, syncable: true, reason: null }];
      return [];
    });
    view(<DiscordWebhookChannelsSection />);
    await screen.findByTestId("dest-card-2");
    expect(screen.getByTestId("dest-card-1")).toBeTruthy();
    expect(screen.getByDisplayValue("Fixture Channel")).toBeTruthy();
    expect(screen.getByDisplayValue("https://example.invalid/two")).toBeTruthy();
  });

  it("sends only the changed name on save", async () => {
    mock.patch.mockResolvedValue({});
    view(<DiscordWebhookChannelsSection />);
    await screen.findByDisplayValue("Fixture Channel");
    fireEvent.change(nameInput(), { target: { value: "Renamed" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mock.patch).toHaveBeenCalledWith("/notification-channels/1", { channel_name: "Renamed" }));
  });

  it("makes the name read-only and shows the reason when not syncable", async () => {
    statuses = [{ id: 1, syncable: false, reason: "not_in_registered_server" }];
    view(<DiscordWebhookChannelsSection />);
    await screen.findByDisplayValue("Fixture Channel");
    await waitFor(() => expect(nameInput().readOnly).toBe(true));
    expect(screen.getByText(/not registered/)).toBeTruthy();
  });

  it("shows the reason in the card when Discord rejects the name (422)", async () => {
    mock.patch.mockRejectedValue(new ApiError("discord_rejected_name", 422, "discord_rejected_name"));
    view(<DiscordWebhookChannelsSection />);
    await screen.findByDisplayValue("Fixture Channel");
    fireEvent.change(nameInput(), { target: { value: "Bad" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Discord did not accept this name/)).toBeTruthy();
    expect(nameInput().value).toBe("Bad");
  });

  it("keeps unsaved input when a signal re-reads the list", async () => {
    let handler: RealtimeHandler = () => {};
    const rt = { clientId: "me", subscribe: (_t: readonly string[], h: RealtimeHandler) => { handler = h; return () => {}; } };
    view(<RealtimeContext.Provider value={rt}><DiscordWebhookChannelsSection /></RealtimeContext.Provider>);
    await screen.findByDisplayValue("Fixture Channel");
    fireEvent.change(nameInput(), { target: { value: "Typing" } });
    mock.get.mockImplementation(async (url: string) => {
      if (url === "/me/permissions") return { permissions: perms };
      if (url === "/notification-channels") return [{ ...channel, channel_name: "From Discord" }];
      if (url === "/notification-channels/room-status") return statuses;
      return [];
    });
    const before = channelReads().length;
    act(() => handler({ topic: "notification.channels", origin: "other" }));
    await waitFor(() => expect(channelReads().length).toBeGreaterThan(before), { timeout: 4000 });
    expect(nameInput().value).toBe("Typing");
    expect(urlInput().value).toBe("https://example.invalid/hook");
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
