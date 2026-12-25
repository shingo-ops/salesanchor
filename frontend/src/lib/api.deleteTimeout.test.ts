/* eslint-disable local/no-japanese-literal -- テスト: 試験の名前を日本語で書く（前例 translationError.test.ts） */
/** ADR-1096 便 D: api.delete は待ち時間を渡せる。渡さなければ今と同じ 25 秒。 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "./api";
import { registerTestDevSession } from "../test-utils/devSession";

beforeEach(() => {
  registerTestDevSession({ getAccessToken: async () => "t", hasSession: () => true });
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

/** 返事をしない fetch。打ち切られたら AbortError。 */
function stubHang() {
  const state = { aborted: false };
  vi.stubGlobal(
    "fetch",
    vi.fn((_url: string, init: RequestInit) =>
      new Promise((_resolve, reject) => {
        init.signal?.addEventListener("abort", () => {
          state.aborted = true;
          reject(Object.assign(new Error("aborted"), { name: "AbortError" }));
        });
      }),
    ),
  );
  return state;
}

describe("api.delete の待ち時間", () => {
  it.each([
    [undefined, 25_000],
    [110_000, 110_000],
  ])("渡す値 %s は %s ミリ秒で打ち切る", async (timeout, limit) => {
    const state = stubHang();
    const done = (timeout === undefined ? api.delete("/dummy") : api.delete("/dummy", timeout)).catch((e: Error) => e.name);
    await vi.advanceTimersByTimeAsync(limit - 1);
    expect(state.aborted).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    expect(await done).toBe("AbortError");
  });
});
