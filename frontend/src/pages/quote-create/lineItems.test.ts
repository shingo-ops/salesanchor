/* eslint-disable local/no-japanese-literal -- テスト: 試験の名前と試験の商品名を日本語で書く（ADR-027・precedent: DataTable.test.tsx） */
import { describe, expect, it } from "vitest";
import {
  INIT_ROWS,
  allRowsReady,
  applyCandidate,
  applyDefaultPrice,
  applyQuantity,
  applyUnitPrice,
  applyWeight,
  changeCategory,
  emptyRow,
  filledRows,
  handoffRows,
  isCompatible,
  newSourceQuantity,
  padRows,
  pricePending,
  reconvertPrices,
  rowStatus,
  sourceFromCandidate,
  sourceNotice,
  toInvoiceItem,
  toSourceInputs,
  totalWeight,
  yenToCurrency,
} from "./lineItems";
import type { LineItem } from "./quoteDraft";
import type { ItemCandidate } from "./useItemCandidates";

function candidate(over: Partial<ItemCandidate> = {}): ItemCandidate {
  return {
    row_id: "r1",
    source_kind: "B_feed",
    supplier_id: 3,
    own_inventory_id: null,
    source_name: "仕入元A",
    quantity: 3,
    unit_price: 12000,
    product_id: 7,
    product_name: "テスト商品",
    name_en: "Test Product",
    mark: "OP-01",
    work_code: "OP",
    condition: "Sealed box",
    unit: "box",
    bundle_size: null,
    box_weight_kg: 0.5,
    case_weight_kg: 6,
    ...over,
  };
}
/** 候補を選び、単価の初めの値（円）が届いた行 */
function chosen(c = candidate(), currency = "JPY", rate: number | null = null, yen: number | null = 15000): LineItem {
  return applyDefaultPrice([applyCandidate(emptyRow(), c, 1)], 1, yen, currency, rate)[0];
}

describe("yenToCurrency", () => {
  it("円はそのまま", () => expect(yenToCurrency(15000, "JPY", null)).toBe(15000));
  it("為替で割って小数2けたで切り捨て", () => expect(yenToCurrency(1000, "USD", 151.37)).toBe(6.6));
  it("割り切れる値は誤差で下がらない", () => expect(yenToCurrency(15000, "USD", 150)).toBe(100));
  it("為替が無ければ 0", () => expect(yenToCurrency(15000, "USD", null)).toBe(0));
  it("値段が無ければ 0", () => expect(yenToCurrency(null, "USD", 150)).toBe(0));
});

describe("行の操作", () => {
  it("初期は12行の空の行", () => {
    const rows = padRows([]);
    expect(rows).toHaveLength(INIT_ROWS);
    expect(rows.every((r) => rowStatus(r) === "empty")).toBe(true);
  });

  it("持ってきた商品は先頭の行から入る", () => {
    const rows = handoffRows({ selectedProducts: [{ product_id: 7, product_name: "テスト商品", unit_price: 15000 }] });
    expect(rows).toHaveLength(INIT_ROWS);
    expect(rows[0].product_id).toBe(7);
    expect(rows[0].quantity).toBe(1);
    expect(rows[0].unit_price).toBe(0);
    expect(rowStatus(rows[0])).toBe("needsState");
    expect(rowStatus(rows[1])).toBe("empty");
  });

  it("カテゴリを選び直すと商品・状態・数量が空になる", () => {
    const row = chosen();
    const next = changeCategory(row, "PK");
    expect(next.product_id).toBeNull();
    expect(next.condition).toBeNull();
    expect(next.quantity).toBe(0);
    expect(next.category_code).toBe("PK");
    expect(changeCategory(row, "OP")).toBe(row);
  });

  it("候補を選ぶと状態・単位・重さ・仕入元が入り、数量は1、単価は空", () => {
    const row = applyCandidate(emptyRow(), candidate(), 1);
    expect(row).toMatchObject({ condition: "Sealed box", unit: "box", weight: 0.5, quantity: 1, unit_price: 0 });
    expect(row.sources).toEqual([expect.objectContaining({ row_id: "r1", quantity: 1, stock: 3, unit_cost: 12000 })]);
    expect(pricePending(row)).toBe(true);
  });

  it("単位が空の行は空のまま、Case はケースの重さ", () => {
    expect(applyCandidate(emptyRow(), candidate({ unit: null }), 1).unit).toBeNull();
    expect(applyCandidate(emptyRow(), candidate({ condition: "Case" }), 1).weight).toBe(6);
  });

  it("単価の初めの値は通貨を直して入る。古い番号の答えと手で打った単価は変えない", () => {
    const row = chosen(candidate(), "USD", 150);
    expect(row.unit_price).toBe(100);
    expect(row.price_yen).toBe(15000);
    expect(rowStatus(row)).toBe("ready");
    const newer = applyCandidate(row, candidate({ row_id: "r2" }), 2);
    expect(applyDefaultPrice([newer], 1, 999, "JPY", null)[0]).toBe(newer);
    const typed = applyUnitPrice(newer, "80");
    expect(applyDefaultPrice([typed], 2, 999, "JPY", null)[0].unit_price).toBe(80);
  });

  it("単価の初めの値が無ければ空のまま", () => {
    const row = chosen(candidate(), "JPY", null, null);
    expect(row.unit_price).toBe(0);
    expect(row.price_loading).toBe(false);
    expect(rowStatus(row)).toBe("invalid");
    expect(pricePending(applyUnitPrice(row, "100"))).toBe(false);
  });

  it("仕入元が1つの時は数量と同じに動き、在庫で止まる。商品の数は止めない", () => {
    const row = chosen();
    expect(applyQuantity(row, "2").sources?.[0].quantity).toBe(2);
    expect(applyQuantity(row, "9").quantity).toBe(9);
    expect(applyQuantity(row, "9").sources?.[0].quantity).toBe(3);
    expect(applyQuantity(row, "").quantity).toBe(0);
  });

  it("2つ以上の仕入元は数量を変えても動かさない", () => {
    const row = chosen();
    const two = { ...row, sources: [...row.sources!, sourceFromCandidate(candidate({ row_id: "r2" }), 1)] };
    expect(applyQuantity(two, "9").sources?.map((s) => s.quantity)).toEqual([1, 1]);
  });

  it("仕入元の知らせ4つと、作れる・作れない", () => {
    const base = chosen(candidate({ quantity: 10 }));
    const with_ = (quantity: number, ...sources: number[]): LineItem => ({
      ...base,
      quantity,
      sources: sources.map((q, i) => ({ ...base.sources![0], row_id: `r${i}`, quantity: q, stock: 3 })),
    });
    expect(sourceNotice(with_(5, 4, 1))).toEqual({ kind: "overStock", n: 1, stock: 3 });
    expect(rowStatus(with_(5, 4, 1))).toBe("sources");
    expect(sourceNotice(with_(3, 3, 2))).toEqual({ kind: "totalOver", amount: 2 });
    expect(rowStatus(with_(3, 3, 2))).toBe("sources");
    expect(sourceNotice(with_(5, 3))).toEqual({ kind: "short", amount: 2 });
    expect(rowStatus(with_(5, 3))).toBe("ready");
    expect(sourceNotice(with_(5, 3, 2))).toEqual({ kind: "full", amount: 5 });
    expect(rowStatus(with_(5, 3, 2))).toBe("ready");
    expect(rowStatus(with_(3, 0, 3))).toBe("sources");
    expect(newSourceQuantity(with_(5, 3))).toBe(2);
  });

  it("追加できる候補は商品・状態・まとめの数が同じで、単位が同じか空", () => {
    const row = chosen();
    expect(isCompatible(row, candidate({ unit: null }))).toBe(true);
    for (const over of [{ product_id: 8 }, { condition: "Case" }, { bundle_size: 40 }, { unit: "pack" }]) {
      expect(isCompatible(row, candidate(over))).toBe(false);
    }
  });

  it("通貨を選び直すと、手で直していない行だけ入れ直す", () => {
    const auto = chosen(candidate(), "USD", 150);
    const edited = applyUnitPrice(auto, "80");
    const [a, e] = reconvertPrices([auto, edited], "USD", 100);
    expect(a.unit_price).toBe(150);
    expect(e.unit_price).toBe(80);
    expect(e.price_edited).toBe(true);
  });

  it("状態が無い行・重さが無い行は作れない", () => {
    const noState = handoffRows({ selectedProducts: [{ product_id: 7, product_name: "テスト商品", unit_price: null }] })[0];
    expect(rowStatus(noState)).toBe("needsState");
    expect(rowStatus(chosen(candidate({ box_weight_kg: null })))).toBe("weightMissing");
    expect(allRowsReady([noState, emptyRow()])).toBe(false);
  });

  it("K4: 打った重さは小数3けた。空・文字・マイナスは null", () => {
    const row = chosen(candidate({ box_weight_kg: null }));
    for (const text of ["", "  ", "abc", "-1"]) expect(applyWeight(row, text).weight).toBeNull();
    expect(applyWeight(row, "1.23456").weight).toBe(1.235);
    expect(applyWeight(row, "1.25")).toEqual({ ...row, weight: 1.25 });
  });

  it("K4: 0 と 99999.999 超は作れず、0.001 と 99999.999 は作れる", () => {
    const row = chosen();
    for (const text of ["0", "100000"]) expect(rowStatus(applyWeight(row, text))).toBe("weightMissing");
    for (const text of ["0.001", "99999.999"]) expect(rowStatus(applyWeight(row, text))).toBe("ready");
  });

  it("K5: 数の変更では打った重さが残り、候補の選び直しで登録値に戻る", () => {
    const typed = applyWeight(chosen(), "0.7");
    expect(applyQuantity(typed, "2").weight).toBe(0.7);
    expect(applyCandidate(typed, candidate(), 2).weight).toBe(0.5);
  });

  it("為替が無い通貨の行は単価 0 で作れない", () => {
    const row = chosen(candidate(), "EUR", null);
    expect(row.unit_price).toBe(0);
    expect(rowStatus(row)).toBe("invalid");
  });

  it("総重量と送る形（仕入元は行の番号と数だけ）", () => {
    const row = applyQuantity(chosen(), "2");
    const rows = [row, emptyRow()];
    expect(filledRows(rows)).toHaveLength(1);
    expect(totalWeight(rows)).toBe(1);
    expect(allRowsReady(rows)).toBe(true);
    expect(toInvoiceItem(row)).toEqual({
      product_id: 7,
      product_name: "テスト商品",
      name_en: "Test Product",
      condition: "Sealed box",
      unit: "box",
      quantity: 2,
      unit_price: 15000,
      weight: 0.5,
      bundle_size: null,
      sources: [{ row_id: "r1", quantity: 2 }],
    });
    expect(toSourceInputs([{ ...row.sources![0], row_id: null, source_id: 41 }])).toEqual([{ source_id: 41, quantity: 2 }]);
  });
});
