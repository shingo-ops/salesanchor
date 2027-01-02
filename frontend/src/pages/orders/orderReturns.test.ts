// order-returns 便4a-UI (a)(b)(c): 検品の入力の状態・上限・送る形
import { describe, expect, it } from "vitest";
import {
  lineState,
  newDraftLine,
  overLimit,
  patchLine,
  toPayload,
  type ReturnAllocation,
  type ReturnDraftLine,
} from "./orderReturns";

const allocation = (patch: Partial<ReturnAllocation> = {}): ReturnAllocation => ({
  allocation_id: 101,
  order_item_id: 11,
  product_id: 1,
  product_name: "Box A",
  condition: "Sealed box",
  unit: "Box",
  bundle_size: null,
  quantity: 3,
  total_pieces: 3,
  remaining_pieces: 3,
  unit_cost: 800,
  source_kind: "B_feed",
  supplier_id: 5,
  supplier_name: "Supplier",
  needs_unit: false,
  needs_product: false,
  returns: [],
  ...patch,
});

const line = (patch: Partial<ReturnDraftLine> = {}): ReturnDraftLine => ({ ...newDraftLine("a", 101), ...patch });

describe("(a) lineState", () => {
  it("is untouched while no result is chosen", () => {
    expect(lineState(line({ quantity: "2" }), allocation())).toBe("untouched");
  });

  it.each(["", "0", "1.5", "-1", "abc", "1e2"])("is incomplete for the quantity %j", (quantity) => {
    expect(lineState(line({ disposition: "as_is", quantity }), allocation())).toBe("incomplete");
  });

  const everything = allocation({ bundle_size: 2, needs_unit: true, needs_product: true });
  const full = line({
    disposition: "changed_condition",
    quantity: "1",
    isLoose: false,
    condition: "Case",
    unit: "",
    productId: 7,
  });

  it("is ready when every needed field is filled, and an empty unit means no unit", () => {
    expect(lineState(full, everything)).toBe("ready");
  });

  it.each<[string, Partial<ReturnDraftLine>]>([
    ["quantity", { quantity: "" }],
    ["isLoose", { isLoose: null }],
    ["condition", { condition: null }],
    ["unit", { unit: null }],
    ["productId", { productId: null }],
  ])("is incomplete when %s is emptied", (_name, patch) => {
    expect(lineState({ ...full, ...patch }, everything)).toBe("incomplete");
  });

  it("does not need a unit or a product to discard", () => {
    expect(lineState(line({ disposition: "discard", quantity: "1", isLoose: false }), everything)).toBe("ready");
  });
});

describe("(b) overLimit", () => {
  const lines = [
    line({ key: "a", disposition: "as_is", quantity: "1", isLoose: false }),
    line({ key: "b", disposition: "as_is", quantity: "1", isLoose: true }),
  ];

  it("counts one bundle of two and one loose piece as three", () => {
    expect(overLimit(lines, allocation({ bundle_size: 2, remaining_pieces: 3 }))).toBe(false);
    expect(overLimit(lines, allocation({ bundle_size: 2, remaining_pieces: 2 }))).toBe(true);
  });

  it("counts discarded lines too, and ignores lines without a result or of another allocation", () => {
    const own = allocation({ remaining_pieces: 2 });
    expect(overLimit([line({ disposition: "as_is", quantity: "2" }), line({ key: "b", disposition: "discard", quantity: "1" })], own)).toBe(true);
    expect(overLimit([line({ quantity: "9" }), line({ key: "b", allocationId: 102, disposition: "as_is", quantity: "9" })], own)).toBe(false);
  });
});

describe("(c) toPayload", () => {
  const plain = allocation();
  const open = allocation({ allocation_id: 102, needs_unit: true });

  it("leaves out unfinished lines, keeps an empty unit and sends null for unused fields", () => {
    const payload = toPayload(
      [
        line({ key: "a" }),
        line({ key: "b", disposition: "as_is" }),
        line({ key: "c", disposition: "as_is", quantity: "2", isLoose: true, condition: "Case", unit: "Pack", productId: 9 }),
        line({ key: "d", allocationId: 102, disposition: "as_is", quantity: "1", unit: "" }),
        line({ key: "e", allocationId: 102, disposition: "discard", quantity: "1", unit: "Box", productId: 9, condition: "Case" }),
      ],
      4,
      [plain, open],
    );
    const empty = { is_loose: null, restock_condition: null, restock_unit: null, restock_product_id: null, note: null };
    expect(payload).toEqual({
      seen_count: 4,
      lines: [
        { ...empty, allocation_id: 101, disposition: "as_is", quantity: 2 },
        { ...empty, allocation_id: 102, disposition: "as_is", quantity: 1, restock_unit: "" },
        { ...empty, allocation_id: 102, disposition: "discard", quantity: 1 },
      ],
    });
  });
});

describe("patchLine", () => {
  const unlinked = allocation({ needs_product: true });

  it("keeps only 'discard' choosable while no product is chosen", () => {
    expect(patchLine(line(), { disposition: "as_is" }, unlinked).disposition).toBeNull();
    expect(patchLine(line(), { disposition: "discard" }, unlinked).disposition).toBe("discard");
    const chosen = patchLine(line(), { productId: 7 }, unlinked);
    const restock = patchLine(chosen, { disposition: "as_is" }, unlinked);
    expect(patchLine(restock, { productId: null }, unlinked).disposition).toBeNull();
  });

  it("clears the values of fields that are hidden", () => {
    const changed = line({ disposition: "changed_condition", condition: "Case", unit: "Box", note: "n" });
    expect(patchLine(changed, { disposition: "discard" }, allocation())).toMatchObject({ condition: null, unit: null, note: "n" });
    expect(patchLine(changed, { disposition: null }, allocation())).toMatchObject({ condition: null, note: "" });
  });
});
