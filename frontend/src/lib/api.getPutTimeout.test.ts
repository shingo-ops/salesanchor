/* eslint-disable local/no-japanese-literal -- テスト: 試験の名前を日本語で書く（前例 translationError.test.ts） */
/** ADR-1096: api.get と api.put は待ち時間を渡せる（delete と同じ形）。渡さなければ今と同じ 25 秒。 */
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
  const fetchMock = vi.fn(
    (_url: string, init: RequestInit) =>
      new Promise((_resolve, reject) => {
        init.signal?.addEventListener("abort", () => {
          state.aborted = true;
          reject(Object.assign(new Error("aborted"), { name: "AbortError" }));
        });
      }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return { state, fetchMock };
}

const calls = {
  get: (ms?: number) => (ms === undefined ? api.get("/dummy") : api.get("/dummy", ms)),
  put: (ms?: number) => (ms === undefined ? api.put("/dummy", {}) : api.put("/dummy", {}, ms)),
};

describe("api.get / api.put の待ち時間", () => {
  it.each([
    ["get", undefined, 25_000],
    ["get", 40_000, 40_000],
    ["put", undefined, 25_000],
    ["put", 100_000, 100_000],
  ] as const)("%s に渡す値 %s は %s ミリ秒で打ち切り、時間切れはやり直さない", async (method, timeout, limit) => {
    const { state, fetchMock } = stubHang();
    const done = calls[method](timeout).catch((e: Error) => e.name);
    await vi.advanceTimersByTimeAsync(limit - 1);
    expect(state.aborted).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    expect(await done).toBe("AbortError");
    await vi.advanceTimersByTimeAsync(10_000);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
