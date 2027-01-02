/**
 * useHistoryLayer.uaVisualTransition.test.tsx — 便2（00-design-B.md §3-4）の単体試験。
 *
 * OS の戻るジェスチャーで `popstate` に `hasUAVisualTransition: true` が載っているときだけ、
 * `<html>` に一時的な印（UA_VISUAL_TRANSITION_ATTR）が付き、次の描画フレームで外れることを確かめる。
 * `false` や未対応環境（`undefined`）では印が付かないこと（＝従来どおり動く）も確かめる。
 *
 * requestAnimationFrame は jsdom に無いため、Popover.test.tsx の作法に倣い
 * コールバックを捕まえて手動で発火できるようにスタブする。
 */
import { useSearchParams } from "react-router-dom";
import { MemoryRouter } from "react-router-dom";
import { act, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { UA_VISUAL_TRANSITION_ATTR, useHistoryLayer } from "./useHistoryLayer";

let rafCallback: FrameRequestCallback | null = null;

beforeEach(() => {
  rafCallback = null;
  vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback): number => {
    rafCallback = cb;
    return 0;
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  document.documentElement.removeAttribute(UA_VISUAL_TRANSITION_ATTR);
});

/** 次の描画フレームを模す（捕まえておいた requestAnimationFrame のコールバックを発火） */
function flushRaf(): void {
  act(() => {
    rafCallback?.(0);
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
  it("hasUAVisualTransition=true marks <html> and clears it on the next frame", () => {
    renderHarness(true);

    dispatchPopState(true);
    expect(document.documentElement.hasAttribute(UA_VISUAL_TRANSITION_ATTR)).toBe(true);

    flushRaf();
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
});
