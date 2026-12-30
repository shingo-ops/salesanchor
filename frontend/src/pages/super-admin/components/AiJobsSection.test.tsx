import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../../i18n";
import { api, ApiError } from "../../../lib/api";
import { AiJobsSection } from "./AiJobsSection";

vi.mock("../../../lib/api", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn() },
  ApiError: class extends Error {
    constructor(
      message: string,
      readonly status?: number,
      readonly responseDetail?: unknown,
    ) {
      super(message);
    }
  },
}));

const JOB_KEYS = [
  "line_extraction",
  "secretary_intent",
  "translation_inbound",
  "translation_inbound_escalation",
  "translation_outbound",
];
const ERROR_CODES = ["auth_failed", "timeout", "rate_limited", "http_error", "unreadable", "tool_used", "not_ready", "busy", "other"];
const PROVIDERS = ["gemini", "codex", "claude", "openai"];
const LOGIN_REASONS = ["auth_failed", "key_missing", "not_ready"];

function job(jobKey: string, over: Record<string, unknown> = {}) {
  const secretary = jobKey === "secretary_intent";
  return {
    job_key: jobKey,
    provider: secretary ? "claude" : "gemini",
    model: secretary ? "sonnet" : "gemini-3.1-flash-lite",
    choice_id: secretary ? 17 : 1,
    choices: secretary
      ? [
          { choice_id: 17, provider: "claude", model: "sonnet" },
          { choice_id: 18, provider: "claude", model: "test-model" },
        ]
      : [{ choice_id: 1, provider: "gemini", model: "gemini-3.1-flash-lite" }],
    login_ok: true,
    login_reason: null,
    last_ok_at: null,
    count_24h: 0,
    failed_24h: 0,
    last_error_code: null,
    last_error_at: null,
    login_refreshed_at: null,
    switchable: secretary,
    ...over,
  };
}

const HISTORY = {
  items: [
    { job_key: "secretary_intent", old: { provider: "claude", model: "sonnet" }, new: { provider: "claude", model: "test-model" }, changed_by_name: "Tanaka", changed_by_id: 7, changed_at: "2026-11-03T03:00:00Z" },
    { job_key: "secretary_intent", old: { provider: "claude", model: "test-model" }, new: { provider: "claude", model: "sonnet" }, changed_by_name: null, changed_by_id: 8, changed_at: "2026-11-03T02:00:00Z" },
    { job_key: "secretary_intent", old: { provider: "claude", model: "sonnet" }, new: { provider: "claude", model: "test-model" }, changed_by_name: null, changed_by_id: null, changed_at: "2026-11-03T01:00:00Z" },
  ],
};

function tenant(id: number, provider: string, over: Record<string, unknown> = {}) {
  const codex = provider === "codex";
  return {
    tenant_id: id,
    tenant_name: `Company ${id}`,
    provider,
    uses_global: false,
    account: "shared",
    choices: [
      { provider: "gemini", reason: null },
      { provider: "codex", reason: null },
      { provider: "openai", reason: null },
    ],
    models: [{ provider, model: codex ? "gpt-5.6-terra" : "gemini-3.5-flash-lite" }],
    login_ok: codex ? true : null,
    login_reason: null,
    login_refreshed_at: null,
    last_ok_at: null,
    last_error_code: null,
    last_error_at: null,
    ...over,
  };
}

function mockGets(jobs = JOB_KEYS.map((k) => job(k)), tenants: unknown[] = [], history: unknown = HISTORY) {
  vi.mocked(api.get).mockImplementation((path: string) => {
    if (path.startsWith("/super-admin/ai-jobs/history")) return Promise.resolve(history as never);
    return Promise.resolve({ jobs, tenants } as never);
  });
}

const L = (key: string, opt?: Record<string, unknown>) => i18n.t(`analysisRules.dashboard.aiJobs.${key}`, opt);
const tenantRow = (name: string) => screen.getAllByRole("row").find((r) => within(r).queryByText(name)) as HTMLElement;

const view = () => render(<AiJobsSection t={i18n.t.bind(i18n)} />);

describe("AiJobsSection", () => {
  beforeEach(async () => {
    vi.resetAllMocks();
    await i18n.changeLanguage("en");
  });

  it("shows 5 rows and the change button only on switchable rows (K3・K11)", async () => {
    mockGets();
    view();
    // 秘書の名前は履歴の表にも出るので、1つ以上あることを待つ（findByText だと複数で止まる）
    await screen.findAllByText(i18n.t("analysisRules.dashboard.aiJobs.job.secretary_intent"));
    for (const key of JOB_KEYS) {
      expect(screen.getAllByText(i18n.t(`analysisRules.dashboard.aiJobs.job.${key}`)).length).toBeGreaterThan(0);
    }
    expect(screen.getAllByRole("button", { name: i18n.t("analysisRules.dashboard.aiJobs.change") })).toHaveLength(1);
    expect(screen.getAllByText(i18n.t("analysisRules.dashboard.aiJobs.notSwitchable"))).toHaveLength(4);
  });

  it("shows the login reason when login is not ok", async () => {
    mockGets(JOB_KEYS.map((k) => (k === "line_extraction" ? job(k, { login_ok: false, login_reason: "key_missing" }) : job(k))));
    view();
    expect(await screen.findByText(i18n.t("analysisRules.dashboard.aiJobs.loginReason.key_missing"))).toBeTruthy();
  });

  it("changes the secretary in two steps and sends a numeric choice_id", async () => {
    mockGets();
    vi.mocked(api.put).mockResolvedValue(job("secretary_intent", { choice_id: 18, model: "test-model" }) as never);
    view();
    fireEvent.click(await screen.findByRole("button", { name: i18n.t("analysisRules.dashboard.aiJobs.change") }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText(i18n.t("analysisRules.dashboard.aiJobs.selectLabel")), { target: { value: "18" } });
    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("analysisRules.dashboard.aiJobs.next") }));
    expect(api.put).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: i18n.t("analysisRules.dashboard.aiJobs.change") }));
    await waitFor(() => expect(api.put).toHaveBeenCalledWith("/super-admin/ai-jobs/secretary_intent", { choice_id: 18 }));
  });

  it("shows name, ID or unknown for who changed", async () => {
    mockGets();
    view();
    expect(await screen.findByText("Tanaka")).toBeTruthy();
    expect(screen.getByText(i18n.t("analysisRules.dashboard.aiJobs.userId", { id: 8 }))).toBeTruthy();
    expect(screen.getByText(i18n.t("analysisRules.dashboard.aiJobs.unknownUser"))).toBeTruthy();
  });

  it("has ja and en keys for every job, provider, login reason and error code (K7)", () => {
    const keys = [
      ...JOB_KEYS.map((k) => `analysisRules.dashboard.aiJobs.job.${k}`),
      ...PROVIDERS.map((k) => `analysisRules.dashboard.aiJobs.provider.${k}`),
      ...LOGIN_REASONS.map((k) => `analysisRules.dashboard.aiJobs.loginReason.${k}`),
      ...ERROR_CODES.map((k) => `analysisRules.dashboard.aiJobs.errorCode.${k}`),
    ];
    for (const lng of ["ja", "en"]) {
      const missing = keys.filter((k) => !i18n.exists(k, { lng }));
      expect(missing).toEqual([]);
    }
  });

  it("uses 8 columns with role wording and puts the change button in the 4th cell (ja)", async () => {
    await i18n.changeLanguage("ja");
    mockGets(JOB_KEYS.map((k) => (k === "secretary_intent" ? job(k, { count_24h: 70, failed_24h: 0 }) : job(k))));
    view();
    await screen.findAllByText(i18n.t("analysisRules.dashboard.aiJobs.job.secretary_intent"));
    const table = screen.getAllByRole("table")[0];
    const headers = within(table).getAllByRole("columnheader");
    expect(headers).toHaveLength(8);
    const headerTexts = headers.map((h) => h.textContent);
    expect(headerTexts[0]).toBe(i18n.t("analysisRules.dashboard.aiJobs.colJob"));
    expect(headerTexts).toContain(i18n.t("analysisRules.dashboard.aiJobs.colAiModel"));
    expect(headerTexts).toContain(i18n.t("analysisRules.dashboard.aiJobs.col24h"));
    expect(table.textContent).not.toContain(String.fromCharCode(0x4ed5, 0x4e8b));
    const row = within(table).getAllByRole("row").find((r) => within(r).queryByRole("button", { name: i18n.t("analysisRules.dashboard.aiJobs.change") }));
    expect(row).toBeTruthy();
    const cells = within(row as HTMLElement).getAllByRole("cell");
    expect(within(cells[3]).getByRole("button", { name: i18n.t("analysisRules.dashboard.aiJobs.change") })).toBeTruthy();
    expect(cells[5].textContent).toBe(i18n.t("analysisRules.dashboard.aiJobs.count24h", { count: 70, failed: 0 }))
    expect(cells[5].textContent).toMatch(/^70 .+0.$/);
    expect(cells[1].textContent).toBe(i18n.t("analysisRules.dashboard.aiJobs.choiceLabel", { provider: "Claude", model: "sonnet" }));
  });

  it("shows calls in en as '70 calls (0 failed)'", async () => {
    mockGets(JOB_KEYS.map((k) => (k === "secretary_intent" ? job(k, { count_24h: 70, failed_24h: 0 }) : job(k))));
    view();
    expect(await screen.findByText("70 calls (0 failed)")).toBeTruthy();
  });

  it("shows the container login only for ChatGPT companies, and 'not ready' when it cannot be reached", async () => {
    mockGets(undefined, [
      tenant(1, "codex"),
      tenant(2, "gemini"),
      tenant(4, "codex", { login_ok: false, login_reason: "not_ready" }),
    ]);
    view();
    await screen.findByText("Company 1");
    expect(within(tenantRow("Company 1")).getByText(L("loginOk"))).toBeTruthy();
    expect(within(tenantRow("Company 2")).queryByText(L("loginOk"))).toBeNull();
    expect(within(tenantRow("Company 2")).queryByText(L("loginNg"))).toBeNull();
    expect(within(tenantRow("Company 4")).getByText(L("loginReason.not_ready"))).toBeTruthy();
  });

  const openTenantDialog = async () => {
    fireEvent.click(await screen.findByRole("button", { name: L("changeTenantAi") }));
    return screen.findByRole("dialog");
  };
  const choose = (dialog: HTMLElement, provider: string) =>
    fireEvent.change(within(dialog).getByLabelText(L("selectTenantAi")), { target: { value: provider } });

  it.each([
    ["gemini", "codex"],
    ["codex", "gemini"],
    ["gemini", "openai"],
  ])("switches a %s company to %s only after choosing and confirming", async (provider, target) => {
    mockGets(undefined, [tenant(4, provider)]);
    vi.mocked(api.put).mockResolvedValue(tenant(4, target) as never);
    view();
    const dialog = await openTenantDialog();
    const change = within(dialog).getByRole("button", { name: L("change") }) as HTMLButtonElement;
    expect(change.disabled).toBe(true); // 今の担当のままは変えられない
    choose(dialog, target);
    expect(api.put).not.toHaveBeenCalled();
    fireEvent.click(change);
    await waitFor(() =>
      expect(api.put).toHaveBeenCalledWith("/super-admin/ai-jobs/tenants/4", { provider: target }, 100_000),
    );
  });

  it.each([
    ["busy", "aiAccounts.useErrorBusy"],
    ["model_test_failed", "analysisRules.dashboard.aiJobs.switchTestFailed"],
    ["something_new", "analysisRules.dashboard.aiJobs.saveError"],
  ])("says why switching a company failed: %s", async (code, key) => {
    mockGets(undefined, [tenant(4, "gemini")]);
    vi.mocked(api.put).mockRejectedValue(new ApiError("raw", 409, { code }));
    view();
    const dialog = await openTenantDialog();
    choose(dialog, "codex");
    fireEvent.click(within(dialog).getByRole("button", { name: L("change") }));
    for (const lng of ["ja", "en"]) {
      expect(i18n.exists(key, { lng })).toBe(true);
    }
    expect(await within(dialog).findByText(i18n.t(key))).toBeTruthy();
  });

  it("disables the AI that cannot be chosen and says why", async () => {
    mockGets(undefined, [
      tenant(4, "gemini", {
        choices: [
          { provider: "gemini", reason: null },
          { provider: "codex", reason: "codex_not_allowed" },
          { provider: "openai", reason: "key_missing" },
        ],
      }),
    ]);
    view();
    const dialog = await openTenantDialog();
    const options = within(dialog).getAllByRole("option") as HTMLOptionElement[];
    expect(options.map((o) => [o.value, o.disabled])).toEqual([["gemini", false], ["codex", true], ["openai", true]]);
    expect(options[1].textContent).toContain(L("disabledReason.codex_not_allowed"));
    expect(options[2].textContent).toContain(L("disabledReason.key_missing"));
  });

  it("shows the key kind and the company-wide setting for a company without its own rows", async () => {
    mockGets(undefined, [
      tenant(1, "openai", { account: "own" }),
      tenant(2, "gemini", { account: "shared", uses_global: true }),
      tenant(3, "openai", { account: "none" }),
    ]);
    view();
    await screen.findByText("Company 1");
    expect(within(tenantRow("Company 1")).getByText(L("account.own"))).toBeTruthy();
    expect(within(tenantRow("Company 2")).getByText(L("account.shared"))).toBeTruthy();
    expect(within(tenantRow("Company 3")).getByText(L("account.none"))).toBeTruthy();
    const models = L("choiceLabel", { provider: "Gemini", model: "gemini-3.5-flash-lite" });
    expect(within(tenantRow("Company 2")).getByText(L("usesGlobal", { models }))).toBeTruthy();
  });

  it("warns on both rows when two companies use the same ChatGPT account, and says when it cannot check", async () => {
    mockGets(undefined, [
      tenant(1, "codex", { account: "own", account_duplicated: true }),
      tenant(4, "codex", { account: "own", account_duplicated: true }),
      tenant(5, "codex", { account: "unknown" }),
    ]);
    view();
    await screen.findByText("Company 1");
    for (const name of ["Company 1", "Company 4"]) {
      expect(within(tenantRow(name)).getByText(L("accountDuplicated"))).toBeTruthy();
    }
    expect(within(tenantRow("Company 5")).queryByText(L("accountDuplicated"))).toBeNull();
    expect(within(tenantRow("Company 5")).getByText(L("account.unknown"))).toBeTruthy();
    for (const lng of ["ja", "en"]) {
      expect(i18n.exists("analysisRules.dashboard.aiJobs.accountDuplicated", { lng })).toBe(true);
      expect(i18n.exists("analysisRules.dashboard.aiJobs.account.unknown", { lng })).toBe(true);
    }
  });

  it.each([
    [new Error("x"), "saveError"],
    [new ApiError("raw", 409, { code: "key_missing" }), "switchRefused"],
  ])("keeps the dialog open with a message when switching fails (%#)", async (error, key) => {
    mockGets(undefined, [tenant(1, "gemini")]);
    vi.mocked(api.put).mockRejectedValue(error);
    view();
    const dialog = await openTenantDialog();
    choose(dialog, "openai");
    fireEvent.click(within(dialog).getByRole("button", { name: L("change") }));
    const reason = L("disabledReason.key_missing");
    expect(await within(dialog).findByText(L(key, { reason }))).toBeTruthy();
  });

  it("shows the company of each history row: all, a company, a deleted company", async () => {
    const row = (tenant_id: number | null, tenant_name: string | null, at: string) => ({
      ...HISTORY.items[0], tenant_id, tenant_name, changed_at: at,
    });
    mockGets(undefined, [], {
      items: [
        row(null, null, "2026-12-23T01:00:00Z"),
        row(1, "Company 1", "2026-12-23T02:00:00Z"),
        row(9, null, "2026-12-23T03:00:00Z"),
      ],
    });
    view();
    expect(await screen.findByText(L("allCompanies"))).toBeTruthy();
    expect(screen.getByText("Company 1")).toBeTruthy();
    expect(screen.getByText(L("companyId", { id: 9 }))).toBeTruthy();
  });

  it("does not crash when the answer has no choices or account (older backend)", async () => {
    mockGets(
      JOB_KEYS.map((k) => job(k, { choices: undefined })),
      [tenant(1, "gemini", { choices: undefined, account: undefined })],
    );
    view();
    await screen.findByText("Company 1");
    expect(within(tenantRow("Company 1")).getAllByRole("cell")[2].textContent).toBe(L("none"));
    fireEvent.click(screen.getByRole("button", { name: L("change") }));
    const jobDialog = await screen.findByRole("dialog");
    expect(within(jobDialog).queryAllByRole("option")).toHaveLength(0);
    fireEvent.click(within(jobDialog).getByRole("button", { name: L("cancel") }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const tenantDialog = await openTenantDialog();
    expect(within(tenantDialog).queryAllByRole("option")).toHaveLength(0);
  });

  it("has ja and en keys for the merged column labels", () => {
    const keys = ["colAiModel", "col24h", "count24h"].map((k) => `analysisRules.dashboard.aiJobs.${k}`);
    for (const lng of ["ja", "en"]) {
      expect(keys.filter((k) => !i18n.exists(k, { lng }))).toEqual([]);
    }
  });
});

describe("AiJobsSection: company secretary column", () => {
  beforeEach(async () => {
    vi.resetAllMocks();
    await i18n.changeLanguage("en");
  });

  it("shows each company's secretary AI, the company-wide setting, and none without the entrance", async () => {
    mockGets(undefined, [
      tenant(1, "gemini", { secretary: { provider: "claude", model: "sonnet", uses_global: false } }),
      tenant(4, "gemini", { secretary: { provider: "codex", model: "gpt-5.6-terra", uses_global: true } }),
      tenant(5, "gemini", { secretary: null }),
    ]);
    view();
    await screen.findByText("Company 1");
    const cell = (name: string) => within(tenantRow(name)).getAllByRole("cell")[3].textContent;
    expect(cell("Company 1")).toBe(L("choiceLabel", { provider: "Claude", model: "sonnet" }));
    const models = L("choiceLabel", { provider: "ChatGPT", model: "gpt-5.6-terra" });
    expect(cell("Company 4")).toBe(L("usesGlobal", { models }));
    expect(cell("Company 5")).toBe(L("none"));
    for (const lng of ["ja", "en"]) {
      expect(i18n.exists("analysisRules.dashboard.aiJobs.colSecretary", { lng })).toBe(true);
    }
  });
});
