import { act, render } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { RealtimeProvider } from "./RealtimeProvider";
import { registerTestDevSession } from "../../test-utils/devSession";

describe("RealtimeProvider", () => {
  const signals: AbortSignal[] = [];
  beforeEach(() => {
    registerTestDevSession({ getAccessToken: async () => "tok", hasSession: () => true });
    signals.length = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn((_url: string, init: RequestInit) => {
        signals.push(init.signal as AbortSignal);
        return new Promise<Response>(() => undefined);
      })
    );
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("aborts the in-flight stream request on unmount", async () => {
    const { unmount } = render(
      <RealtimeProvider>
        <div />
      </RealtimeProvider>
    );
    await vi.waitFor(() => expect(signals.length).toBe(1));
    expect(signals[0].aborted).toBe(false);
    unmount();
    expect(signals[0].aborted).toBe(true);
  });

  it("under StrictMode, the first (discarded) connection is aborted", async () => {
    render(
      <StrictMode>
        <RealtimeProvider>
          <div />
        </RealtimeProvider>
      </StrictMode>
    );
    await vi.waitFor(() => expect(signals.length).toBeGreaterThanOrEqual(1));
    const live = signals.filter((s) => !s.aborted);
    expect(live.length).toBe(1);
  });
});

/**
 * 再接続のばらつき（ジッター）の守り手（Phase 3: 常時接続の再発防止）。
 * useSSE.ts と同じ形の待ち時間（2秒・5分・倍率2）を持つため、同じ3本の守り手を置く。
 * 詳細: docs/handoff/sse-jitter-and-guard/design.md §5。
 *
 * #9 は「直す前は赤・直した後は緑」、#10・#11 は「直す前後どちらも緑」であることを確認する。
 * 上の describe とは別のブロックにして、偽タイマー・乱数の差し替えを独立させる。
 */
describe("RealtimeProvider reconnect jitter", () => {
  beforeEach(() => {
    registerTestDevSession({ getAccessToken: async () => "test-token", hasSession: () => true });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  function stubFailingFetch() {
    const fetchMock = vi.fn(() => Promise.resolve({ ok: false, body: null } as Response));
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  // design.md §5 守り手 #9（判断1）。
  // 直す前（固定の倍々のみ・Math.random 0件）は、Math.random の値に関わらず常に
  // ちょうど2秒で再接続するため、この2つの計測結果は一致してしまう（赤）。
  // 直した後は、同じ基準の待ち時間（2秒）でも乱数の値によって実際に待つ秒数が変わる（緑）。
  async function firstRetryFetchCount(advanceMs: number): Promise<number> {
    const fetchMock = stubFailingFetch();
    const { unmount } = render(<RealtimeProvider>{null}</RealtimeProvider>);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0); // 初回 fetch
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(advanceMs);
    });
    const count = fetchMock.mock.calls.length;
    unmount(); // 残ったタイマーを後片付け（次の計測に漏れないように）
    return count;
  }

  it("#9 the wait before the first retry is not the same every time (varies with randomness)", async () => {
    vi.useFakeTimers();
    const randomSpy = vi.spyOn(Math, "random");

    randomSpy.mockReturnValue(0);
    const countWithMinRandom = await firstRetryFetchCount(1_999);
    randomSpy.mockReturnValue(1);
    const countWithMaxRandom = await firstRetryFetchCount(1_999);

    expect(countWithMinRandom).not.toBe(countWithMaxRandom);
  });

  // design.md §5 守り手 #10（判断1）。ばらつかせても下限（delay/2）を下回らない。
  // 「直す前後どちらも緑」であるべき守り手なので、乱数が最小（0）でも
  // 下限（1000ms）より前には再接続しないことだけを見る（直す前は固定2秒でも満たす・
  // 直した後は乱数0でちょうど下限1000msで再接続するので、どちらも満たす）。
  it("#10 jitter never waits less than half the recorded delay (random()=0 edge case)", async () => {
    vi.useFakeTimers();
    vi.spyOn(Math, "random").mockReturnValue(0);
    const fetchMock = stubFailingFetch();

    render(<RealtimeProvider>{null}</RealtimeProvider>);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1); // 初回 fetch

    await act(async () => {
      await vi.advanceTimersByTimeAsync(999); // 下限（delay/2 = 1000ms）未満
    });
    expect(fetchMock).toHaveBeenCalledTimes(1); // まだ下限を下回って再接続していない
  });

  // design.md §5 守り手 #11（判断1・判断3）。ばらつかせても上限5分を超えない。
  // 乱数が最大（1）のとき、記録上の倍々（2000→4000→…→300000 で頭打ち）のたびに
  // 実際に待つ秒数は記録値と同じになる（= 上限を超えることは無い）ことを、
  // 上限に達したあとの境界（299999ms / 300000ms）で確認する。
  it("#11 jitter never exceeds the 5-minute cap even after many consecutive failures", async () => {
    vi.useFakeTimers();
    vi.spyOn(Math, "random").mockReturnValue(1);
    const fetchMock = stubFailingFetch();

    render(<RealtimeProvider>{null}</RealtimeProvider>);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1); // 初回 fetch

    // 2000 → 4000 → 8000 → … → 256000 で、次の記録値が上限300000に頭打ちになる
    const delaysBeforeCap = [2_000, 4_000, 8_000, 16_000, 32_000, 64_000, 128_000, 256_000];
    for (let i = 0; i < delaysBeforeCap.length; i++) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(delaysBeforeCap[i]);
      });
      expect(fetchMock).toHaveBeenCalledTimes(i + 2);
    }

    // ここでの待ちは上限の300000ms（5分）になっているはず。299999ms ではまだ再接続しない
    await act(async () => {
      await vi.advanceTimersByTimeAsync(299_999);
    });
    expect(fetchMock).toHaveBeenCalledTimes(delaysBeforeCap.length + 1);

    // 300000ms（5分）ちょうどで再接続する（＝上限を超えて待っていない）
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(fetchMock).toHaveBeenCalledTimes(delaysBeforeCap.length + 2);
  });

  // 独立審査 D-7（任意）への対応。#9〜#11 は乱数を0と1の両端でしか固定していなかったため、
  // 審査役の実測（待ちが1000msか2000msの二択になるよう壊しても#9〜#11は16件すべて緑だった）が
  // 通ってしまっていた。#9〜#11 自体は変えず（指摘ゼロのため）、中間値（0.5）を1本追加して、
  // 実際の待ち時間が delay/2 と delay の間の連続した値を取ることを確認する。
  it("D-7 jitter takes the exact midpoint delay for a mid-range random() value (not just the two edges)", async () => {
    vi.useFakeTimers();
    vi.spyOn(Math, "random").mockReturnValue(0.5);
    const fetchMock = stubFailingFetch();

    render(<RealtimeProvider>{null}</RealtimeProvider>);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1); // 初回 fetch

    // 初回の retry は2000ms。rand=0.5 なら 1000 + 0.5*1000 = 1500ms のはず
    // （1000ms＝下限のみ、2000ms＝上限のみに固定した壊し方では、ここで不一致が出る）。
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1_499);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1); // まだ1500ms未満

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(fetchMock).toHaveBeenCalledTimes(2); // 1500msちょうどで再接続した
  });
});
