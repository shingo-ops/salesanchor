/**
 * 全社共通の単位と同じ語を断る画面（ADR-1099・design §6 K10）。
 * 文を作る部品と、それを使う3画面をまとめて確かめる。
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createElement, type ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../../lib/api";
import i18n from "../../i18n";
import { UnitMasterPanel } from "../super-admin/components/UnitMasterPanel";
import UnitImportPage from "./UnitImportPage";
import UnitsPage from "./UnitsPage";
import { sharedWordConflictMessage } from "./unitSharedWord";

vi.mock("../../lib/api", () => ({
  api: { get: vi.fn(), post: vi.fn(), postForm: vi.fn(), patch: vi.fn(), delete: vi.fn(), getBlob: vi.fn() },
  ApiError: class extends Error {
    constructor(message: string, readonly status: number, readonly responseDetail: unknown) {
      super(message);
    }
  },
}));
vi.mock("../../hooks/usePermissions", () => ({
  usePermissions: () => ({ hasPermission: () => true, loading: false }),
}));

const detail = { detail: "unit_shared_word_conflict", word: "WORD", shared_unit: "SHARED" };
const rejection = (extra: object = {}) => new ApiError("x", 409, { ...detail, ...extra });
const MESSAGE =
  '"WORD" is the same word as the shared unit "SHARED", so it cannot be registered. ' +
  "Use the shared unit, or contact the operator if you need a new one.";
const LINE_MESSAGE = `Line 3: ${MESSAGE}`;
const unit = { id: 1, code: "c1", canonical: "Name1", kubun: null, is_active: true, created_at: "", updated_at: "" };

function mount(element: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    createElement(QueryClientProvider, { client }, createElement(MemoryRouter, null, element)),
  );
}

beforeEach(async () => {
  vi.resetAllMocks();
  await i18n.changeLanguage("en");
});

afterEach(() => cleanup());

describe("sharedWordConflictMessage", () => {
  it("builds the message with and without a line number", () => {
    expect(sharedWordConflictMessage(rejection(), i18n.t)).toBe(MESSAGE);
    expect(sharedWordConflictMessage(rejection({ line: 3 }), i18n.t)).toBe(LINE_MESSAGE);
  });

  it("returns null for other failures", () => {
    expect(sharedWordConflictMessage(new ApiError("x", 409, "conflict_constraint"), i18n.t)).toBeNull();
    expect(sharedWordConflictMessage(new ApiError("x", 409, undefined), i18n.t)).toBeNull();
    expect(sharedWordConflictMessage(new Error("x"), i18n.t)).toBeNull();
  });

  it("asks to contact the operator in Japanese too", async () => {
    await i18n.changeLanguage("ja");
    expect(sharedWordConflictMessage(rejection(), i18n.t)).toContain(i18n.t("unitSharedWord.conflict", { word: "WORD", shared: "SHARED" }));
  });
});

describe("UnitsPage", () => {
  beforeEach(() => vi.mocked(api.get).mockResolvedValue([unit]));

  it("shows the rejection inside the create modal and clears it on reopen", async () => {
    vi.mocked(api.post).mockRejectedValue(rejection());
    mount(createElement(UnitsPage));
    fireEvent.click(await screen.findByTestId("units-new"));
    const dialog = screen.getByRole("dialog");
    fireEvent.submit(dialog.querySelector("form")!);
    expect(await within(dialog).findByText(MESSAGE)).toBeTruthy();

    fireEvent.click(within(dialog).getByText(i18n.t("common.cancel")));
    fireEvent.click(screen.getByTestId("units-new"));
    expect(screen.queryByText(MESSAGE)).toBeNull();
  });

  it("shows the rejection inside the edit modal", async () => {
    vi.mocked(api.patch).mockRejectedValue(rejection());
    mount(createElement(UnitsPage));
    fireEvent.click(await screen.findByText("Name1"));
    const dialog = screen.getByRole("dialog");
    fireEvent.submit(dialog.querySelector("form")!);
    expect(await within(dialog).findByText(MESSAGE)).toBeTruthy();
  });
});

describe("UnitImportPage", () => {
  const preview = { digest: "d", total: 1, inserts: 1, updates: 0, errors: [], conflicts: [], skipped_shared: 0 };
  const commitButton = () => screen.getByRole("button", { name: i18n.t("unitCsv.commit") }) as HTMLButtonElement;

  async function openPreview(response: object) {
    vi.mocked(api.postForm).mockResolvedValueOnce(response);
    const view = mount(createElement(UnitImportPage));
    const file = new File(["code,canonical\n"], "units.csv", { type: "text/csv" });
    fireEvent.change(view.container.querySelector('input[type="file"]')!, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: i18n.t("unitCsv.preview") }));
    await screen.findByRole("button", { name: i18n.t("unitCsv.commit") });
  }

  it("lists conflicting lines and disables commit", async () => {
    await openPreview({ ...preview, conflicts: [{ line: 3, word: "WORD", shared_unit: "SHARED" }], skipped_shared: 2 });
    expect(screen.getByText(LINE_MESSAGE)).toBeTruthy();
    expect(screen.getByText(i18n.t("unitSharedWord.skippedShared", { count: 2 }))).toBeTruthy();
    expect(commitButton().disabled).toBe(true);
  });

  it("shows the line message when commit is rejected", async () => {
    await openPreview(preview);
    vi.mocked(api.postForm).mockRejectedValueOnce(rejection({ line: 3 }));
    fireEvent.click(commitButton());
    expect(await screen.findByText(LINE_MESSAGE)).toBeTruthy();
    expect(screen.queryByText(i18n.t("unitCsv.digestMismatch"))).toBeNull();
  });

  it("keeps the digest message for other 409 responses", async () => {
    await openPreview(preview);
    vi.mocked(api.postForm).mockRejectedValueOnce(new ApiError("x", 409, "UNIT_IMPORT_DIGEST_MISMATCH"));
    fireEvent.click(commitButton());
    expect(await screen.findByText(i18n.t("unitCsv.digestMismatch"))).toBeTruthy();
  });
});

describe("UnitMasterPanel", () => {
  const PATH = "/super-admin/units/shared-word-conflicts";
  const row = {
    tenant_id: 1, tenant_name: "Company A", unit_id: 9, code: "t1", canonical: "Tray",
    word: "Tray", shared_unit: "SHARED",
  };
  const answer = (rows: object[]) =>
    vi.mocked(api.get).mockImplementation(async (path: string) => (path === PATH ? rows : []) as never);

  it("shows nothing when there is no overlap", async () => {
    answer([]);
    mount(createElement(UnitMasterPanel));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith(PATH));
    expect(screen.queryByText(i18n.t("unitSharedWord.adminTitle"))).toBeNull();
  });

  it("shows the warning and the table when there is an overlap", async () => {
    answer([row]);
    mount(createElement(UnitMasterPanel));
    expect(await screen.findByText(i18n.t("unitSharedWord.adminTitle"))).toBeTruthy();
    expect(screen.getByText(i18n.t("unitSharedWord.adminBody"))).toBeTruthy();
    for (const value of ["Company A", "t1", "Tray", "SHARED"]) {
      expect(screen.getByText(value)).toBeTruthy();
    }
  });
});
