import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Chip } from "./Chip";

afterEach(cleanup);

describe("Chip", () => {
  it("sets aria-pressed=true and the active class when active is true", () => {
    render(<Chip active>Selected</Chip>);
    const chip = screen.getByRole("button", { name: "Selected" });
    expect(chip.getAttribute("aria-pressed")).toBe("true");
    expect(chip.className).toContain("comp-chip--active");
  });

  it("sets aria-pressed=false and no active class by default", () => {
    render(<Chip>Default</Chip>);
    const chip = screen.getByRole("button", { name: "Default" });
    expect(chip.getAttribute("aria-pressed")).toBe("false");
    expect(chip.className).not.toContain("comp-chip--active");
  });

  it("calls onClick when clicked", () => {
    const onClick = vi.fn();
    render(<Chip onClick={onClick}>All</Chip>);
    fireEvent.click(screen.getByRole("button", { name: "All" }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });
});
