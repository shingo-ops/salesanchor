/**
 * LeadCreateModal の試験: 保存で /leads へ15項目を送って閉じる／失敗の文を画面に出して閉じない。
 * 試験の題は英語（lint の決まり local/no-japanese-literal）。
 */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";
import { LeadCreateModal } from "./LeadCreateModal";
import { api } from "../../lib/api";
import { queryClient } from "../../lib/query/apiQuery";

vi.mock("../../lib/api", () => ({
  api: { get: vi.fn(() => Promise.resolve([])), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}));

beforeAll(async () => {
  await i18n.changeLanguage("ja");
});

afterEach(() => {
  cleanup();
  queryClient.clear();
  vi.mocked(api.post).mockReset();
});

function submitButton() {
  return screen.getAllByRole("button").find((b) => b.getAttribute("type") === "submit") as HTMLElement;
}

function fillName() {
  fireEvent.change(screen.getAllByRole("textbox")[0], { target: { value: "customer-1" } });
}

describe("LeadCreateModal", () => {
  it("posts the 15 fields to /leads and closes on success", async () => {
    vi.mocked(api.post).mockResolvedValue({});
    const onClose = vi.fn();
    render(<LeadCreateModal open onClose={onClose} />);
    fillName();
    fireEvent.click(submitButton());
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1));
    expect(api.post).toHaveBeenCalledTimes(1);
    const [path, payload] = vi.mocked(api.post).mock.calls[0] as [string, Record<string, unknown>];
    expect(path).toBe("/leads");
    expect(payload).toEqual({
      customer_name: "customer-1",
      company_name: null,
      email: null,
      phone: null,
      channel_type: null,
      initiative: null,
      type: null,
      status: "lead",
      temperature: null,
      estimated_scale: null,
      customer_type: null,
      response_speed: null,
      monthly_forecast: null,
      notes: null,
      country: null,
    });
  });

  it("shows an error inside the modal and does not close on failure", async () => {
    vi.mocked(api.post).mockRejectedValue(new Error("save-failed-message"));
    const onClose = vi.fn();
    render(<LeadCreateModal open onClose={onClose} />);
    fillName();
    fireEvent.click(submitButton());
    await waitFor(() => expect(screen.getByText("save-failed-message")).toBeTruthy());
    expect(onClose).not.toHaveBeenCalled();
  });
});
