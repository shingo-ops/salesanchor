/**
 * design.md §4 の5本（429 で本文を消さない・応急）＋ §7（独立審査の指摘を受けた追補）の
 * #6・#7・カルテの502/503 回帰。
 * 直す前（起点）と直した後の両方でこのファイルをそのまま流し、生の出力を
 * docs/handoff/inbox-429-keep-content/measurement.md に記録する。
 *
 * #1 読み込み済みスレッドで429 → 本文が残るか（直す前は赤・直した後は緑）
 * #2 読み込み済みスレッドで429 → 文言が出るか
 * #3 新しいスレッドで429 → 文言が出るか（直す前後どちらも緑＝劣化なしの確認）
 * #4 スレッドを切り替えた直後の429 → 文言が出るか（3回まで見逃す方式にしていないことの守り手）
 * #5 502 が1回 → 本文が消えず文言も出ない（既存の3回まで見逃す方式の回帰）
 * #6 読み込み済みのカルテで429 → leadDetail が消えないか（直す前は赤・直した後は緑。design.md §7 判断1）
 * #7 #6と同じ429 → cardForm が空にされないか（直す前は赤・直した後は緑。design.md §7 判断2）
 * #8 カルテで502が1回 → 従来どおり倒れる（leadDetail が消え cardForm が空になる。429だけの特別扱いであることの回帰）
 *
 * モックは lib/api と lib/messages だけ差し替える（429/502 の判定は useInboxState の
 * 実コードをそのまま通す。ほかの vi.mock は useInboxState 系の既存試験と同じ、
 * Router・i18n・SSE・Auth を素通りさせるための土台）。
 * 試験の題は英語（lint の決まり local/no-japanese-literal）。
 */
import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const auth = vi.hoisted(() => ({ user: { uid: "uid-429" } as { uid: string } | null }));
const listConversationsMock = vi.fn();
const getMessagesMock = vi.fn();
const markReadMock = vi.fn((_leadId: number, _opened?: boolean) => Promise.resolve({ marked_count: 0 }));
const apiGetMock = vi.fn();
const apiPatchMock = vi.fn();
// useInboxSSE({ onUpdate }) に渡された onUpdate を捕まえ、直接呼んで「すでに開いているスレッドの
// 裏での再取得」を起こす（recon §1 のとおり、本文を壊す経路は catch の中だけなので、
// どの引き金（SSE・30秒ポーリング）でも通る catch そのものを試験する）。
let sseOnUpdate: (() => void) | undefined;

vi.mock("react-router-dom", () => ({
  useNavigate: () => vi.fn(),
  useSearchParams: () => [new URLSearchParams(), vi.fn()],
  // useHistoryLayer（便1・案A）が内部で使う。このファイルの検査は POP（戻る操作）を
  // 扱わないため、POP 以外の中立値・state 無しで固定する。
  useNavigationType: () => "PUSH" as const,
  useLocation: () => ({ state: null }),
}));
const stableT = (key: string) => key;
vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: stableT }),
}));
vi.mock("../../hooks/useIsMobile", () => ({ useIsMobile: () => false }));
vi.mock("../../hooks/useInboxSSE", () => ({
  useInboxSSE: (opts: { onUpdate: () => void }) => {
    sseOnUpdate = opts.onUpdate;
  },
}));
vi.mock("../../contexts/AuthContext", () => ({
  useAuth: () => ({ user: auth.user, loading: false }),
}));
vi.mock("../../lib/api", () => ({
  api: {
    get: (...args: unknown[]) => apiGetMock(...args),
    post: vi.fn(() => Promise.resolve({})),
    patch: (...args: unknown[]) => apiPatchMock(...args),
    delete: vi.fn(() => Promise.resolve({})),
  },
  // 実物の ApiError（frontend/src/lib/api.ts）と同じ形。status を実際に持たせないと
  // useInboxState の `e.status === 429` 等の判定が常に外れてしまう。
  ApiError: class ApiError extends Error {
    status: number;
    responseDetail: unknown;
    constructor(message: string, status: number, responseDetail?: unknown) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.responseDetail = responseDetail;
    }
  },
}));
vi.mock("../../lib/messages", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/messages")>();
  return {
    conversationsPath: actual.conversationsPath,
    messagesPath: actual.messagesPath,
    listConversations: (...args: unknown[]) => listConversationsMock(...args),
    markRead: (...args: [number, boolean?]) => markReadMock(...args),
    markUnread: vi.fn(() => Promise.resolve({ unmarked_count: 0 })),
    getMessages: (...args: unknown[]) => getMessagesMock(...args),
    sendMessage: vi.fn(),
    sendImageMessage: vi.fn(),
    inferPlatform: vi.fn(() => "messenger"),
  };
});

import { ApiError } from "../../lib/api";
import { queryClient } from "../../lib/query/apiQuery";
import { useInboxState } from "./useInboxState";

const conv = (leadId: number, name: string) => ({
  lead_id: leadId,
  lead_code: `LD-0000${leadId}`,
  customer_name: name,
  lead_status: null,
  platform: "messenger",
  page_id: "page-1",
  last_message_text: "hi",
  last_message_at: "2026-11-01T00:00:00Z",
  last_message_direction: "inbound",
  unread_count: 0,
  messaging_window_expires_at: null,
  is_new_assignment: false,
});
const CONVS = { conversations: [conv(1, "Alice"), conv(2, "Bob")], next_cursor: null };
const MESSAGES_1 = { lead: { id: 1, platform: "messenger" }, messages: [{ id: 10, text: "hello-1" }] };
// カルテ側（design.md §7）の固定の中身。customer_name を目印にする
const LEAD_1 = { id: 1, lead_code: "LD-00001", customer_name: "Alice", status: "negotiating" };

const rateLimitError = () => new ApiError("rate limited (429)", 429, { detail: "rate limited" });
const badGatewayError = () => new ApiError("bad gateway (502)", 502, "raw");

describe("useInboxState - 429 keeps message body (design.md §4)", () => {
  beforeEach(() => {
    queryClient.clear();
    localStorage.clear();
    auth.user = { uid: "uid-429" };
    sseOnUpdate = undefined;
    listConversationsMock.mockReset().mockResolvedValue(CONVS);
    getMessagesMock.mockReset();
    markReadMock.mockClear();
    apiGetMock.mockReset().mockImplementation((path: string) => Promise.reject(new Error(`not used: ${path}`)));
    apiPatchMock.mockReset().mockResolvedValue({ status: "existing_customer" });
  });

  it("#1 keeps the message body when an already-loaded thread hits 429", async () => {
    getMessagesMock.mockResolvedValueOnce(MESSAGES_1);
    const view = renderHook(() => useInboxState());
    await waitFor(() => expect(view.result.current.selectedLeadId).toBe(1));
    await waitFor(() => expect(view.result.current.messagesData?.messages).toHaveLength(1));

    getMessagesMock.mockRejectedValueOnce(rateLimitError());
    act(() => {
      sseOnUpdate?.();
    });
    await waitFor(() => expect(view.result.current.msgError).not.toBe(""));
    expect(view.result.current.messagesData?.messages).toHaveLength(1);
    view.unmount();
  });

  it("#2 shows an error message when an already-loaded thread hits 429", async () => {
    getMessagesMock.mockResolvedValueOnce(MESSAGES_1);
    const view = renderHook(() => useInboxState());
    await waitFor(() => expect(view.result.current.selectedLeadId).toBe(1));
    await waitFor(() => expect(view.result.current.messagesData?.messages).toHaveLength(1));

    getMessagesMock.mockRejectedValueOnce(rateLimitError());
    act(() => {
      sseOnUpdate?.();
    });
    await waitFor(() => expect(view.result.current.msgError).toBe("rate limited (429)"));
    view.unmount();
  });

  it("#3 shows an error message when a never-loaded thread hits 429 (no regression)", async () => {
    getMessagesMock.mockRejectedValueOnce(rateLimitError());
    const view = renderHook(() => useInboxState());
    await waitFor(() => expect(view.result.current.selectedLeadId).toBe(1));
    await waitFor(() => expect(view.result.current.msgError).toBe("rate limited (429)"));
    expect(view.result.current.messagesData).toBeNull();
    view.unmount();
  });

  it("#4 shows an error message right after switching threads hits 429 (guards against a 3-strike retry scheme)", async () => {
    getMessagesMock.mockResolvedValueOnce(MESSAGES_1);
    const view = renderHook(() => useInboxState());
    await waitFor(() => expect(view.result.current.selectedLeadId).toBe(1));
    await waitFor(() => expect(view.result.current.messagesData?.messages).toHaveLength(1));

    // 3回に満たない1回目の429でも、スレッドを切り替えた直後は必ず文言が出る
    // （msgTransientErrorCountRef はスレッド切替のたびに0に戻るため、3回方式では
    // ここが赤くならない＝recon §2 の穴そのもの）。
    getMessagesMock.mockRejectedValue(rateLimitError());
    act(() => {
      view.result.current.selectLead(2);
    });
    await waitFor(() => expect(view.result.current.selectedLeadId).toBe(2));
    await waitFor(() => expect(view.result.current.msgError).toBe("rate limited (429)"));
    // 2番のスレッドは一度も読み込めていないので、本文は null のまま（将来 keepPrevious が
    // 付いたときに「別の会話の本文が混ざる」退行を捕まえる守り手。design.md §7 判断4・F4）
    expect(view.result.current.messagesData).toBeNull();
    view.unmount();
  });

  it("#5 a single 502 keeps the body and stays silent (existing 3-strike behavior unchanged)", async () => {
    getMessagesMock.mockResolvedValueOnce(MESSAGES_1);
    const view = renderHook(() => useInboxState());
    await waitFor(() => expect(view.result.current.selectedLeadId).toBe(1));
    await waitFor(() => expect(view.result.current.messagesData?.messages).toHaveLength(1));

    getMessagesMock.mockRejectedValueOnce(badGatewayError());
    act(() => {
      sseOnUpdate?.();
    });
    await waitFor(() => expect(view.result.current.msgLoading).toBe(false));
    // 1回目の502は「3回まで見逃す」方式でまだ数えている途中なので、本文も文言も変わらない
    expect(view.result.current.msgError).toBe("");
    expect(view.result.current.messagesData?.messages).toHaveLength(1);
    view.unmount();
  });

  // #6・#7: design.md §7（独立審査の指摘を受けた追補）。
  // loadLeadDetail は SSE・30秒ポーリングのどちらからも呼ばれない（recon §1 で確認済み）ので、
  // 本文側（#1〜#5）のように sseOnUpdate で2回目の取得を起こせない。代わりに handleRestore が
  // 同じ lead を選んだまま loadLeadDetail を呼び直す経路を使い、その呼び出しだけ429にする。
  it("#6 keeps leadDetail when an already-loaded card hits 429", async () => {
    getMessagesMock.mockResolvedValue(MESSAGES_1);
    apiGetMock.mockReset().mockImplementation((path: string) =>
      path === "/leads/1" ? Promise.resolve(LEAD_1) : Promise.reject(new Error(`not used: ${path}`)),
    );
    const view = renderHook(() => useInboxState());
    await waitFor(() => expect(view.result.current.leadDetail?.id).toBe(1));

    // 2回目の /leads/1 だけ429にする（本文側の2回目相当）
    apiGetMock.mockReset().mockImplementation((path: string) =>
      path === "/leads/1" ? Promise.reject(rateLimitError()) : Promise.reject(new Error(`not used: ${path}`)),
    );
    await act(async () => {
      await view.result.current.handleRestore(1);
    });

    expect(view.result.current.leadDetail?.id).toBe(1);
    view.unmount();
  });

  it("#7 keeps cardForm when an already-loaded card hits 429", async () => {
    getMessagesMock.mockResolvedValue(MESSAGES_1);
    apiGetMock.mockReset().mockImplementation((path: string) =>
      path === "/leads/1" ? Promise.resolve(LEAD_1) : Promise.reject(new Error(`not used: ${path}`)),
    );
    const view = renderHook(() => useInboxState());
    await waitFor(() => expect(view.result.current.leadDetail?.id).toBe(1));
    expect(view.result.current.cardForm.customer_name).toBe("Alice");

    apiGetMock.mockReset().mockImplementation((path: string) =>
      path === "/leads/1" ? Promise.reject(rateLimitError()) : Promise.reject(new Error(`not used: ${path}`)),
    );
    await act(async () => {
      await view.result.current.handleRestore(1);
    });

    // 中身が在るのに空の欄を見せる（利用者への嘘）を作らない（design.md §7 判断2）
    expect(view.result.current.cardForm.customer_name).toBe("Alice");
    view.unmount();
  });

  it("#8 a single 502 still clears the card (429 only is special-cased)", async () => {
    getMessagesMock.mockResolvedValue(MESSAGES_1);
    apiGetMock.mockReset().mockImplementation((path: string) =>
      path === "/leads/1" ? Promise.resolve(LEAD_1) : Promise.reject(new Error(`not used: ${path}`)),
    );
    const view = renderHook(() => useInboxState());
    await waitFor(() => expect(view.result.current.leadDetail?.id).toBe(1));
    expect(view.result.current.cardForm.customer_name).toBe("Alice");

    apiGetMock.mockReset().mockImplementation((path: string) =>
      path === "/leads/1" ? Promise.reject(badGatewayError()) : Promise.reject(new Error(`not used: ${path}`)),
    );
    await act(async () => {
      await view.result.current.handleRestore(1);
    });

    // カルテの catch には本文側のような「3回まで見逃す」仕組みが無い（recon §2）ので、
    // 429以外は1回目から従来どおり倒れる（leadDetail が null・cardForm が空）
    expect(view.result.current.leadDetail).toBeNull();
    expect(view.result.current.cardForm.customer_name).toBeUndefined();
    view.unmount();
  });
});
