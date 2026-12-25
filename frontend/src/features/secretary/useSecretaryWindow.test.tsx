import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useSecretaryWindow } from "./useSecretaryWindow";

const mock = vi.hoisted(() => ({ allowed: true }));

vi.mock("./useSecretaryAccess", () => ({
  useSecretaryAccess: () => ({ ready: true, allowed: mock.allowed }),
}));

beforeEach(() => {
  mock.allowed = true;
});

describe("useSecretaryWindow", () => {
  it("stays closed after access is lost and granted again", () => {
    const { result, rerender } = renderHook(() => useSecretaryWindow());
    act(() => result.current.openWindow());
    expect(result.current.open).toBe(true);

    mock.allowed = false;
    rerender();
    expect(result.current.visible).toBe(false);

    mock.allowed = true;
    rerender();
    expect(result.current.visible).toBe(true);
    expect(result.current.open).toBe(false);
  });

  it("is not visible after forbid", () => {
    const { result } = renderHook(() => useSecretaryWindow());
    expect(result.current.visible).toBe(true);
    act(() => result.current.forbid());
    expect(result.current.visible).toBe(false);
  });
});
