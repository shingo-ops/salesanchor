import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RemovableChips } from "./RemovableChips";

afterEach(cleanup);

const items = ["Alpha", "Beta", "Gamma", "Delta", "Epsilon"].map((label) => ({ value: label.toLowerCase(), label }));

const renderChips = (list = items, onRemove = vi.fn()) => {
  render(
    <RemovableChips
      items={list}
      onRemove={onRemove}
      removeLabel={(label) => `Remove ${label}`}
      moreLabel={(n) => `+${n} more`}
      testId="chips"
    />,
  );
  return onRemove;
};

describe("RemovableChips", () => {
  it("shows 3 chips and the rest as a text for 5 items", () => {
    renderChips();
    expect(screen.getAllByTestId("chips-chip")).toHaveLength(3);
    expect(screen.getByTestId("chips-more").textContent).toBe("+2 more");
  });

  it("calls onRemove with the value when x is pressed", () => {
    const onRemove = renderChips();
    fireEvent.click(screen.getByRole("button", { name: "Remove Beta" }));
    expect(onRemove).toHaveBeenCalledWith("beta");
  });

  it("renders nothing for no items", () => {
    renderChips([]);
    expect(screen.queryByTestId("chips")).toBeNull();
  });

  it("has no 'more' text for 3 items", () => {
    renderChips(items.slice(0, 3));
    expect(screen.queryByTestId("chips-more")).toBeNull();
  });
});
