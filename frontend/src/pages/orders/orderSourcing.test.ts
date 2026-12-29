// invoice-order-link 便2-UI (a)(b): 小計・見込み利益と、保存に送る形
import { describe, expect, it } from "vitest";
import {
  computeTotals,
  confirmProblem,
  costInvalid,
  costValue,
  newRowQuantity,
  profitSign,
  rowsFromItem,
  rowsSavable,
  toAllocationInputs,
  type AllocationItem,
  type DraftRow,
} from "./orderSourcing";

const row = (quantity: number, cost: string) => ({ quantity, cost });

describe("(a) profit", () => {
  it.each([
    ["profit", 3000, [row(3, "800")], 2400, 600],
    ["loss", 3000, [row(3, "1100")], 3300, -300],
    ["zero", 3000, [row(3, "1000")], 3000, 0],
    ["several suppliers", 9077, [row(1, "2000"), row(2, "3000")], 8000, 1077],
  ])("%s", (_name, billed, rows, cost, profit) => {
    expect(computeTotals(billed, rows)).toMatchObject({ cost, profit });
  });

  it("has no cost and no profit while any unit cost is empty, or with no supplier", () => {
    expect(computeTotals(3000, [row(1, "800"), row(2, "")])).toEqual({ subtotals: [800, null], cost: null, profit: null });
    expect(computeTotals(3000, [])).toMatchObject({ cost: null, profit: null });
  });

  it("has no profit when the invoiced JPY amount is empty", () => {
    expect(computeTotals(null, [row(3, "800")])).toMatchObject({ cost: 2400, profit: null });
  });

  it("marks plus, minus and zero", () => {
    expect([profitSign(1), profitSign(-1), profitSign(0)]).toEqual(["plus", "minus", "zero"]);
  });
});

const item = {
  quantity: 5,
  allocations: [
    {
      id: 101, source_kind: "B_feed", supplier_id: 5, own_inventory_id: null, source_name: "S", quantity: 2,
      unit_cost: 800, subtotal: 1600, unit: null, bundle_size: null, feed_row_id: "r1", feed_posted_at: null,
      reserved_qty: 0, shipped_qty: 0, confirmed_at: null, short_qty: 0,
    },
  ],
} as unknown as AllocationItem;

const added = (patch: Partial<DraftRow>): DraftRow => ({ ...rowsFromItem(item)[0], ...patch });

describe("(b) the body that is sent", () => {
  const rows = [
    rowsFromItem(item)[0],
    added({ key: "b", ref: { row_id: "r2" }, quantity: 1, cost: "900" }),
    added({ key: "c", ref: { manual: { source_name: "Walk in" } }, quantity: 2, cost: "700", costTouched: true }),
  ];

  it("sends exactly one of id, row_id or manual, and unit_cost only for touched rows", () => {
    expect(toAllocationInputs(rows, true)).toEqual([
      { id: 101, quantity: 2 },
      { row_id: "r2", quantity: 1 },
      { manual: { source_name: "Walk in" }, quantity: 2, unit_cost: 700 },
    ]);
  });

  it("sends an emptied unit cost as null, and never sends it without the cost permission", () => {
    expect(toAllocationInputs([added({ cost: "", costTouched: true })], true)).toEqual([{ id: 101, quantity: 2, unit_cost: null }]);
    expect(toAllocationInputs(rows, false).some((input) => "unit_cost" in input)).toBe(false);
  });
});

describe("the unit cost is a whole number of yen", () => {
  it.each([
    ["1.5", null],
    ["-1", null],
    ["abc", null],
    ["", null],
    ["0", 0],
    ["1200.00", 1200],
  ])("costValue(%j) is %j", (text, value) => {
    expect(costValue(text)).toBe(value);
  });

  it("marks only a filled, unusable value as invalid, and blocks saving it", () => {
    expect(["", "0", "1.5", "-1"].map(costInvalid)).toEqual([false, false, true, true]);
    expect(rowsSavable([row(1, ""), row(1, "800")])).toBe(true);
    expect(rowsSavable([row(1, "800"), row(1, "1.5")])).toBe(false);
    expect(rowsSavable([row(0, "800")])).toBe(false);
  });
});

describe("confirm conditions and the initial quantity", () => {
  it("reports shortage, excess and missing costs", () => {
    expect(confirmProblem({ quantity: 3 }, [row(3, "1")], true)).toBeNull();
    expect(confirmProblem({ quantity: 3 }, [row(2, "1")], true)).toEqual({ shortage: 1, costMissing: false });
    expect(confirmProblem({ quantity: 3 }, [row(4, "1")], true)).toEqual({ shortage: -1, costMissing: false });
    expect(confirmProblem({ quantity: 3 }, [row(3, "")], true)).toEqual({ shortage: 0, costMissing: true });
    expect(confirmProblem({ quantity: 3 }, [row(3, "")], false)).toBeNull();
  });

  it("fills the missing number, capped by the stock shown", () => {
    expect(newRowQuantity(5, [row(2, "")], null)).toBe(3);
    expect(newRowQuantity(5, [row(2, "")], 2)).toBe(2);
    expect(newRowQuantity(5, [row(5, "")], null)).toBe(1);
  });
});
