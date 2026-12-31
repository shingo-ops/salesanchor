import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";

const mock = vi.hoisted(() => ({
  allowed: false,
  getVoice: vi.fn(),
  saveVoice: vi.fn(),
  apiGet: vi.fn(),
  apiPatch: vi.fn(),
  // useAuth の戻りは同じ参照を返す（UiPrefsProvider の読み直しを起こさない）
  auth: { user: { id: 1 }, loading: false },
}));

vi.mock("../../contexts/AuthContext", () => ({
  useAuth: () => mock.auth,
}));
vi.mock("../../lib/api", () => ({
  api: { get: mock.apiGet, patch: mock.apiPatch },
}));
vi.mock("../../contexts/ThemeContext", () => ({
  useTheme: () => ({ theme: "light", changeTheme: vi.fn() }),
}));
vi.mock("../../contexts/LocaleContext", () => ({
  useLocale: () => ({ locale: "en", changeLanguage: vi.fn() }),
}));
vi.mock("../../features/secretary/useSecretaryAccess", () => ({
  useSecretaryAccess: () => ({ ready: true, allowed: mock.allowed }),
}));
vi.mock("../../features/secretary/secretaryApi", () => ({
  getSecretaryVoice: mock.getVoice,
  saveSecretaryVoice: mock.saveVoice,
}));

import { UiPrefsProvider } from "../../contexts/UiPrefsContext";
import PreferencesSection from "./PreferencesSection";

const ME = { id: 1, surname_jp: "A", given_name_jp: "B", ui_preferences: null };

function renderWithPrefs(messageDisplay: string | null) {
  mock.apiGet.mockResolvedValue({ ...ME, message_display: messageDisplay });
  return render(
    <UiPrefsProvider>
      <PreferencesSection />
    </UiPrefsProvider>,
  );
}

const displaySelect = () =>
  screen.getByLabelText(i18n.t("accountSettings.messageDisplayLabel")) as HTMLSelectElement;
const optionValues = () => Array.from(displaySelect().options).map((o) => o.value);

const VOICES = {
  voices: ["Aoede", "Charon", "Erinome", "Zubenelgenubi"],
  default: "Charon",
  selected: "Charon",
};

beforeEach(async () => {
  mock.allowed = false;
  mock.getVoice.mockReset().mockResolvedValue(VOICES);
  mock.saveVoice.mockReset().mockResolvedValue({ ...VOICES, selected: "Aoede" });
  mock.apiGet.mockReset();
  mock.apiPatch.mockReset().mockResolvedValue({});
  await i18n.changeLanguage("en");
});
afterEach(() => cleanup());

describe("PreferencesSection message display", () => {
  it("shows the unset option for someone who has not chosen", async () => {
    renderWithPrefs(null);
    await waitFor(() => expect(mock.apiGet).toHaveBeenCalled());
    expect(displaySelect().value).toBe("");
    expect(optionValues()).toEqual(["", "ja", "en", "original"]);
    expect(screen.getByText(i18n.t("accountSettings.messageDisplayUnset"))).toBeTruthy();
    expect(screen.getByText(i18n.t("accountSettings.messageDisplayHelp"))).toBeTruthy();
  });

  it("shows the saved choice without the unset option", async () => {
    renderWithPrefs("original");
    await waitFor(() => expect(displaySelect().value).toBe("original"));
    expect(optionValues()).toEqual(["ja", "en", "original"]);
  });

  it("sends the choice and drops the unset option", async () => {
    renderWithPrefs(null);
    await waitFor(() => expect(mock.apiGet).toHaveBeenCalled());
    fireEvent.change(displaySelect(), { target: { value: "ja" } });
    await waitFor(() => expect(displaySelect().disabled).toBe(false));
    expect(mock.apiPatch).toHaveBeenCalledTimes(1);
    expect(mock.apiPatch).toHaveBeenCalledWith("/staff/me/message-display", { message_display: "ja" });
    expect(displaySelect().value).toBe("ja");
    expect(optionValues()).toEqual(["ja", "en", "original"]);
  });

  it("keeps the choice when the first /staff/me answers afterwards with the old value", async () => {
    let answer: (value: unknown) => void = () => {};
    mock.apiGet.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    render(
      <UiPrefsProvider>
        <PreferencesSection />
      </UiPrefsProvider>,
    );
    fireEvent.change(displaySelect(), { target: { value: "ja" } });
    await waitFor(() => expect(displaySelect().disabled).toBe(false));
    await act(async () => answer({ ...ME, message_display: "en" }));
    expect(displaySelect().value).toBe("ja");
  });

  it("goes back to the previous value and says so when saving fails", async () => {
    mock.apiPatch.mockRejectedValue(new Error("failed"));
    renderWithPrefs("en");
    await waitFor(() => expect(displaySelect().value).toBe("en"));
    fireEvent.change(displaySelect(), { target: { value: "ja" } });
    expect(await screen.findByText(i18n.t("accountSettings.messageDisplaySaveFailed"))).toBeTruthy();
    expect(displaySelect().value).toBe("en");
  });
});

describe("PreferencesSection secretary voice", () => {
  it("has no voice row for someone who cannot see the secretary", () => {
    render(<PreferencesSection />);
    expect(screen.queryByLabelText(i18n.t("accountSettings.secretaryVoiceLabel"))).toBeNull();
    expect(mock.getVoice).not.toHaveBeenCalled();
  });

  it("shows 4 options with the saved voice selected", async () => {
    mock.allowed = true;
    render(<PreferencesSection />);
    const select = (await screen.findByLabelText(i18n.t("accountSettings.secretaryVoiceLabel"))) as HTMLSelectElement;
    expect(Array.from(select.options).map((o) => o.value)).toEqual(VOICES.voices);
    expect(select.value).toBe("Charon");
  });

  it("saves the new voice once when changed", async () => {
    mock.allowed = true;
    render(<PreferencesSection />);
    const select = (await screen.findByLabelText(i18n.t("accountSettings.secretaryVoiceLabel"))) as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "Aoede" } });
    await waitFor(() => expect(mock.saveVoice).toHaveBeenCalledTimes(1));
    expect(mock.saveVoice).toHaveBeenCalledWith("Aoede");
    await waitFor(() => expect(select.value).toBe("Aoede"));
  });
});
