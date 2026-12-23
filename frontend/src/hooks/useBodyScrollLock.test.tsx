/**
 * useBodyScrollLock.test.tsx — 参照カウントの増減とアンマウント時の解放を検査する
 */
import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { __resetBodyScrollLockForTest, useBodyScrollLock } from "./useBodyScrollLock";

afterEach(() => {
  __resetBodyScrollLockForTest();
  document.body.style.overflow = "";
});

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
