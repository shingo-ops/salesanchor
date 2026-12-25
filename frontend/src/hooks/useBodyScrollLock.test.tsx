/**
 * useBodyScrollLock.test.tsx — 参照カウントの増減とアンマウント時の解放を検査する
 */
import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { __resetBodyScrollLockForTest, useBodyScrollLock } from "./useBodyScrollLock";

afterEach(() => {
  __resetBodyScrollLockForTest();
  document.body.style.overflow = "";
  document.body.style.paddingRight = "";
  stubClientWidth(0); // jsdom の既定値へ戻す（他のテストへ持ち越さない）
});

/** `document.documentElement.clientWidth` を偽装してスクロールバー幅ぶんの差を作る。
 *  jsdom は読み取り専用の getter を持つため Object.defineProperty で上書きする。 */
function stubClientWidth(width: number): void {
  Object.defineProperty(document.documentElement, "clientWidth", {
    configurable: true,
    value: width,
  });
}

describe("useBodyScrollLock", () => {
  it("locks body scroll when locked is true", () => {
    renderHook(({ locked }) => useBodyScrollLock(locked), { initialProps: { locked: true } });
    expect(document.body.style.overflow).toBe("hidden");
  });

  it("does nothing when locked is false", () => {
    renderHook(({ locked }) => useBodyScrollLock(locked), { initialProps: { locked: false } });
    expect(document.body.style.overflow).toBe("");
  });

  it("restores the original overflow value when locked changes back to false", () => {
    document.body.style.overflow = "scroll";
    const { rerender } = renderHook(({ locked }) => useBodyScrollLock(locked), {
      initialProps: { locked: false },
    });
    rerender({ locked: true });
    expect(document.body.style.overflow).toBe("hidden");
    rerender({ locked: false });
    expect(document.body.style.overflow).toBe("scroll");
  });

  it("releases the lock on unmount", () => {
    const { unmount } = renderHook(() => useBodyScrollLock(true));
    expect(document.body.style.overflow).toBe("hidden");
    unmount();
    expect(document.body.style.overflow).toBe("");
  });

  it("keeps the lock while at least one caller still has it locked (reference count)", () => {
    const a = renderHook(() => useBodyScrollLock(true));
    const b = renderHook(() => useBodyScrollLock(true));
    expect(document.body.style.overflow).toBe("hidden");

    a.unmount();
    expect(document.body.style.overflow, "one holder released: still locked").toBe("hidden");

    b.unmount();
    expect(document.body.style.overflow, "all holders released: restored").toBe("");
  });
});

describe("useBodyScrollLock — scrollbar gutter compensation", () => {
  it("adds body right padding equal to the scrollbar gutter while locked", () => {
    stubClientWidth(window.innerWidth - 17); // 書類の幅が 17px 狭い＝スクロールバーの分
    renderHook(({ locked }) => useBodyScrollLock(locked), { initialProps: { locked: true } });
    expect(document.body.style.paddingRight).toBe("17px");
  });

  it("restores the original padding-right when released", () => {
    document.body.style.paddingRight = "4px";
    stubClientWidth(window.innerWidth - 17);
    const { rerender } = renderHook(({ locked }) => useBodyScrollLock(locked), {
      initialProps: { locked: false },
    });
    rerender({ locked: true });
    expect(document.body.style.paddingRight).toBe("17px");
    rerender({ locked: false });
    expect(document.body.style.paddingRight).toBe("4px");
  });

  it("adds nothing when documentElement.clientWidth is 0 (no layout, e.g. jsdom)", () => {
    stubClientWidth(0);
    renderHook(({ locked }) => useBodyScrollLock(locked), { initialProps: { locked: true } });
    expect(document.body.style.paddingRight).toBe("");
  });

  it("adds nothing when there is no gutter (mobile / inside .app-shell)", () => {
    stubClientWidth(window.innerWidth);
    renderHook(({ locked }) => useBodyScrollLock(locked), { initialProps: { locked: true } });
    expect(document.body.style.paddingRight).toBe("");
  });
});
