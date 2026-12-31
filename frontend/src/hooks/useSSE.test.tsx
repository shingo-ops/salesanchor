/**
 * useSSE の守り手（Phase 3: SSE 接続漏れの直し）。
 * 詳細: docs/handoff/sse-abort-leak/design.md §4、原因の現物は recon.md。
 *
 * #1〜#3 は「直す前は赤・直した後は緑」、#4〜#5 は「直す前後どちらも緑」であることを確認する。
 */
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { registerTestDevSession } from "../test-utils/devSession";
import { useSSE } from "./useSSE";

const ENDPOINT = "/api/v1/conversations/stream";

interface FakeConnection {
  signal?: AbortSignal;
  controller: ReadableStreamDefaultController<Uint8Array>;
}

let connections: FakeConnection[] = [];

function stubOpenFetch() {
  const fetchMock = vi.fn((_endpoint: string, init?: RequestInit) => {
    let controller!: ReadableStreamDefaultController<Uint8Array>;
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        controller = c;
      },
    });
    connections.push({ signal: init?.signal ?? undefined, controller });
    return Promise.resolve({ ok: true, body } as Response);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function sendUpdate(conn: FakeConnection) {
  conn.controller.enqueue(new TextEncoder().encode("event: update\ndata: {}\n\n"));
}

async function flush() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

describe("useSSE", () => {
  beforeEach(() => {
    connections = [];
    registerTestDevSession({ getAccessToken: async () => "test-token", hasSession: () => true });
  });

  afterEach(() => {
    for (const conn of connections) {
      try {
        conn.controller.close();
      } catch {
        // 既に閉じている・エラー状態なら無視
      }
    }
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  // design.md §4 守り手 #1: 画面を離れると、開いている通信が中断される（signal.aborted）
  it("#1 aborts the open connection on cleanup (signal.aborted)", async () => {
    stubOpenFetch();
    const onUpdate = vi.fn();
    const { unmount } = renderHook(() => useSSE({ endpoint: ENDPOINT, onUpdate }));

    await waitFor(() => expect(connections).toHaveLength(1));

    unmount();

    expect(connections[0].signal?.aborted).toBe(true);
  });

  // design.md §4 守り手 #2: 離れたあとに別の接続が始まっても、古いループが onUpdate を呼ばない（ゾンビにならない）
  it("#2 the old read loop does not call onUpdate after a new connection has started (no zombie)", async () => {
    stubOpenFetch();
    const onUpdate = vi.fn();
    const { rerender } = renderHook(({ endpoint }) => useSSE({ endpoint, onUpdate }), {
      initialProps: { endpoint: ENDPOINT },
    });

    await waitFor(() => expect(connections).toHaveLength(1));

    rerender({ endpoint: `${ENDPOINT}?rerun=1` });

    await waitFor(() => expect(connections).toHaveLength(2));

    const callsBefore = onUpdate.mock.calls.length;
    await act(async () => {
      sendUpdate(connections[0]); // Send on the stale (should-be-discarded) connection
    });
    await flush();

    expect(onUpdate.mock.calls.length).toBe(callsBefore);
  });

  // design.md §4 守り手 #3: 渡す関数の同一性が変わっても、接続が作り直されない
  it("#3 does not recreate the connection when the identity of onUpdate changes", async () => {
    const fetchMock = stubOpenFetch();
    const { rerender } = renderHook(({ onUpdate }) => useSSE({ endpoint: ENDPOINT, onUpdate }), {
      initialProps: { onUpdate: vi.fn() },
    });

    await waitFor(() => expect(connections).toHaveLength(1));

    rerender({ onUpdate: vi.fn() }); // Simulates a caller that creates a new function on every render
    rerender({ onUpdate: vi.fn() });

    await flush();

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  // design.md §4 守り手 #4: 接続が失敗したら、次の試行まで2秒以上待つ（バックオフは変わらない）
  it("#4 waits at least 2s before retrying after a failed connection (backoff unchanged)", async () => {
    vi.useFakeTimers();
    const fetchMock = vi.fn(() => Promise.resolve({ ok: false, body: null } as Response));
    vi.stubGlobal("fetch", fetchMock);
    const onUpdate = vi.fn();

    renderHook(() => useSSE({ endpoint: ENDPOINT, onUpdate }));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1_999);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  // design.md §4 守り手 #5: 最新の onUpdate が呼ばれる（ref 化しても古い関数を呼び続けない）
  it("#5 calls the latest onUpdate (ref'd, so it does not keep calling a stale function)", async () => {
    stubOpenFetch();
    const first = vi.fn();
    const second = vi.fn();
    const { rerender } = renderHook(({ onUpdate }) => useSSE({ endpoint: ENDPOINT, onUpdate }), {
      initialProps: { onUpdate: first },
    });

    await waitFor(() => expect(connections).toHaveLength(1));

    rerender({ onUpdate: second });
    await flush(); // Pre-fix, the effect is recreated, so wait for the new connection to be opened

    // Send on whichever connection is "live now" (post-fix: the only one; pre-fix: the recreated one)
    const latest = connections[connections.length - 1];
    await act(async () => {
      sendUpdate(latest);
    });
    await flush();

    expect(first).not.toHaveBeenCalled();
    expect(second).toHaveBeenCalledTimes(1);
  });

  // design.md §4 守り手 #6（2026-12-31 本番の実測で引き金が判明した後に追加）。
  // 現物の連鎖: frontend/src/pages/inbox/useInboxState.ts:622-626 の onUpdate 相当コールバックの
  // 依存に selectedLeadId が入っており、会話を切り替えるたびに関数の同一性が変わっていた
  // （→ useSSE.ts:107 の effect 依存にその同一性が入っていたため、切り替えるたびに接続が作り直されていた）。
  // 本番実測（PO のセッション）: 会話の切り替えが22回起き、常時接続は200がちょうど10本→以降すべて503。
  // 比較（正常系・同じ画面を切り替えずに90秒開き直した測り直し）: 接続は30秒ごとに2本ずつ張り替わるだけ
  // （API合計30回・常時接続6回すべて200）＝漏れない。
  it("#6 switching conversations 22 times (new onUpdate each time) does not recreate the connection", async () => {
    const fetchMock = stubOpenFetch();
    // useInboxState の「選択中の会話ごとに作り直されるコールバック」を模す。
    const onUpdateForLead = (leadId: number) => () => {
      void leadId;
    };
    const { rerender } = renderHook(({ onUpdate }) => useSSE({ endpoint: ENDPOINT, onUpdate }), {
      initialProps: { onUpdate: onUpdateForLead(1) },
    });

    await waitFor(() => expect(connections).toHaveLength(1));

    for (let leadId = 2; leadId <= 22; leadId++) {
      rerender({ onUpdate: onUpdateForLead(leadId) });
    }
    await flush();

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  // design.md §4 守り手 #7（独立審査 H1 への対応）。
  // 現物: useSSE.ts の effect は判断3で依存が endpoint だけになり、実質一度しか動かない。
  // そのため、mount 時点で hasSession() が偽のまま黙って return すると、
  // 画面を開いている間ずっとつながらない（直す前に起きていた不具合）。
  // 手本: frontend/src/lib/realtime/RealtimeProvider.tsx:62-64 と同じ形（hasSession() が偽でも
  // scheduleReconnect() を予約する）に揃える。
  it("#7 connects once hasSession() becomes true after an initial false (reconnect must be scheduled, not dropped)", async () => {
    vi.useFakeTimers();
    let sessionReady = false;
    registerTestDevSession({ getAccessToken: async () => "test-token", hasSession: () => sessionReady });
    const fetchMock = stubOpenFetch();
    const onUpdate = vi.fn();

    renderHook(() => useSSE({ endpoint: ENDPOINT, onUpdate }));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(fetchMock).not.toHaveBeenCalled(); // まだログイン状態が復帰していない

    sessionReady = true;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2_000);
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  // design.md §4 守り手 #8（独立審査 H2 への対応）。
  // 現物: useSSE.ts の読み取りループで AbortError 以外の例外を `throw err;` していたため、
  // :119 の `if (!stopped) scheduleReconnect();` に届かず、ストリーム途中の通信エラーから
  // 回復しなかった（直す前に起きていた不具合）。
  // 手本: RealtimeProvider.tsx:123-125 と同じ形（握りつぶして下の scheduleReconnect() に流す）。
  it("#8 reconnects 2s after a non-abort error mid-stream (recovers instead of dying)", async () => {
    vi.useFakeTimers();
    const fetchMock = stubOpenFetch();
    const onUpdate = vi.fn();

    renderHook(() => useSSE({ endpoint: ENDPOINT, onUpdate }));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);

    await act(async () => {
      connections[0].controller.error(new Error("stream broke")); // AbortError ではない通信エラー
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1); // まだバックオフ待ち

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2_000);
    });

    expect(fetchMock).toHaveBeenCalledTimes(2); // 2秒後に再接続した
  });
});
