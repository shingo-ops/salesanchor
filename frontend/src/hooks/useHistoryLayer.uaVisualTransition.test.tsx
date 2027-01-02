/**
 * useHistoryLayer.uaVisualTransition.test.tsx — 便2（docs/handoff/mobile-slide-transition/design.md §3-4）の単体試験。
 *
 * OS の戻るジェスチャーで `popstate` に `hasUAVisualTransition: true` が載っているときだけ、
 * `<html>` に一時的な印（UA_VISUAL_TRANSITION_ATTR）が付くことを確かめる。
 * `false` や未対応環境（`undefined`）では印が付かないこと（＝従来どおり動く）も確かめる。
 *
 * 独立審査の指摘（2027-01-02）への対応を確かめる試験を追加:
 * - rAF を2回（ネスト）進めないと印が外れないこと（1回だけでは外れない）＝
 *   popstate → react-router の location 更新 → React の再描画（`thread-open` クラス変更）
 *   が rAF1回分より後のコミットに回っても、印がクラス変更のコミットを覆っていること。
 * - 効果のアンマウントで印が残らないこと。
 *
 * requestAnimationFrame / cancelAnimationFrame は jsdom に無いため、Popover.test.tsx の
 * 作法に倣いコールバックを捕まえて手動で発火できるようにスタブする
 * （id で個別に管理し、nested な再スケジュールにも対応する）。
 */
import { useSearchParams } from "react-router-dom";
import { MemoryRouter } from "react-router-dom";
import { act, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { UA_VISUAL_TRANSITION_ATTR, useHistoryLayer } from "./useHistoryLayer";

let rafCallbacks: Map<number, FrameRequestCallback>;
let nextRafId: number;

beforeEach(() => {
  rafCallbacks = new Map();
  nextRafId = 1;
  vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback): number => {
    const id = nextRafId++;
    rafCallbacks.set(id, cb);
    return id;
  });
  vi.stubGlobal("cancelAnimationFrame", (id: number) => {
    rafCallbacks.delete(id);
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  document.documentElement.removeAttribute(UA_VISUAL_TRANSITION_ATTR);
  // visibilitychange の試験で document 本体に直接定義した own property を外し、
  // 既定の（prototype の）visibilityState に戻す（他の試験への漏れ出し防止）
  delete (document as unknown as Record<string, unknown>).visibilityState;
});

/**
 * 「次の描画フレーム」を1回分だけ進める。いま溜まっているコールバックだけを
 * 取り出して実行する（実行中に新しく requestAnimationFrame が呼ばれても、それは
 * 次回の flushOneFrame() まで実行しない＝本物の rAF のフレーム境界と同じ型）。
 */
function flushOneFrame(): void {
  const callbacks = Array.from(rafCallbacks.values());
  rafCallbacks.clear(); // 同じ Map を使い続ける（再代入すると古い参照を掴んだままのクロージャが万一あっても拾えなくなる）
  act(() => {
    callbacks.forEach((cb) => cb(0));
  });
}

function dispatchPopState(hasUAVisualTransition?: boolean): void {
  const event = new PopStateEvent("popstate", { state: null });
  if (hasUAVisualTransition !== undefined) {
    // PopStateEvent のコンストラクタには無いプロパティのため、ブラウザの実挙動に合わせて直接定義する
    Object.defineProperty(event, "hasUAVisualTransition", { value: hasUAVisualTransition });
  }
  act(() => {
    window.dispatchEvent(event);
  });
}

function Harness({ enabled }: { enabled: boolean }) {
  const [searchParams, setSearchParams] = useSearchParams();
  useHistoryLayer({
    enabled,
    searchParams,
    setSearchParams,
    param: "lead_id",
    marker: "layer",
    value: null,
    onPop: () => {},
  });
  return null;
}

function renderHarness(enabled: boolean) {
  return render(
    <MemoryRouter initialEntries={["/inbox"]}>
      <Harness enabled={enabled} />
    </MemoryRouter>,
  );
}

describe("useHistoryLayer: hasUAVisualTransition", () => {
  it("hasUAVisualTransition=true marks <html> immediately, stays marked after one frame, and clears only after two frames", () => {
    renderHarness(true);

    dispatchPopState(true);
    expect(document.documentElement.hasAttribute(UA_VISUAL_TRANSITION_ATTR)).toBe(true);

    // 1回目の rAF: まだ外れない（React 18 のバッチでクラス変更が次のコミットに
    // 回っても、印がそれを覆えているかを確かめる＝独立審査の指摘2）
    flushOneFrame();
    expect(document.documentElement.hasAttribute(UA_VISUAL_TRANSITION_ATTR)).toBe(true);

    // 2回目の rAF（ネストした内側）でようやく外れる
    flushOneFrame();
    expect(document.documentElement.hasAttribute(UA_VISUAL_TRANSITION_ATTR)).toBe(false);
  });

  it("hasUAVisualTransition=false does not mark <html>", () => {
    renderHarness(true);

    dispatchPopState(false);
    expect(document.documentElement.hasAttribute(UA_VISUAL_TRANSITION_ATTR)).toBe(false);
  });

  it("hasUAVisualTransition missing (old environment / undefined) does not mark <html> either", () => {
    renderHarness(true);

    dispatchPopState(undefined);
    expect(document.documentElement.hasAttribute(UA_VISUAL_TRANSITION_ATTR)).toBe(false);
  });

  it("enabled=false (PC/tablet) attaches no listener: no mark even when hasUAVisualTransition=true", () => {
    renderHarness(false);

    dispatchPopState(true);
    expect(document.documentElement.hasAttribute(UA_VISUAL_TRANSITION_ATTR)).toBe(false);
  });

  it("unmounting the effect clears the mark even if it was still pending (no residual when leaving the page)", () => {
    const { unmount } = renderHarness(true);

    dispatchPopState(true);
    expect(document.documentElement.hasAttribute(UA_VISUAL_TRANSITION_ATTR)).toBe(true);

    // rAF を1回も進めないうちにアンマウント（別画面へ移る経路を模す）しても、
    // 後片付けで印が残らないこと
    act(() => {
      unmount();
    });
    expect(document.documentElement.hasAttribute(UA_VISUAL_TRANSITION_ATTR)).toBe(false);
  });

  it("tab backgrounding (visibilitychange to hidden) clears the mark even though rAF never runs", () => {
    renderHarness(true);

    dispatchPopState(true);
    expect(document.documentElement.hasAttribute(UA_VISUAL_TRANSITION_ATTR)).toBe(true);

    // バックグラウンドのタブでは rAF が走らない。visibilityState を hidden にして
    // visibilitychange を発火し、保険の経路だけで印が外れることを確かめる
    // （flushOneFrame() は呼ばない＝rAF が無効な状況を再現する）。
    Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(document.documentElement.hasAttribute(UA_VISUAL_TRANSITION_ATTR)).toBe(false);
  });
});
