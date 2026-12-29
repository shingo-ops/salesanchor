/* eslint-disable local/no-japanese-literal -- テスト: 試験の名前を日本語で書く（ADR-027・precedent: DataTable.test.tsx） */
// invoice-order-link 便1-UI (a)(b): 在庫表の引数は移す前と同じ文字。候補の絞り込みの引数は在庫表と同じ。
import { describe, expect, it } from "vitest";
import { candidateParams } from "../quote-create/useItemCandidates";
import { buildEffectiveFilters } from "./inventoryEffectiveFilters";
import { buildInventoryRowsParams, type InventoryRowsQueryArgs } from "./inventoryRowsQuery";

const none = { supplierIds: [], conditions: [], priceMin: null, priceMax: null, qtyMin: null, qtyMax: null };
const base: InventoryRowsQueryArgs = {
  page: 1, perPage: 50, sortField: "release_date", sortDir: "desc", freshOnly: true, q: "", category: "",
  workCode: "all", eff: { ...none, noMatch: false }, filterEnabled: false,
  hiddenCategories: new Set(), showUnits: new Set(), showOfferTypes: new Set(),
};
const saved = {
  id: "c1", name: "Cond", price_min: 100, price_max: 900, qty_min: 2, qty_max: 8,
  sort_field: null, sort_dir: null, conditions: ["Case"], supplier_ids: [3, 4],
};

describe("buildInventoryRowsParams (a)", () => {
  it("絞り込みなし", () => {
    expect(buildInventoryRowsParams(base).toString()).toBe(
      "page=1&per_page=50&sort=release_date&order=desc&merge_same_post=false&fresh_only=true",
    );
  });

  it("全部入り", () => {
    const params = buildInventoryRowsParams({
      ...base, page: 2, sortField: "name", sortDir: "asc", freshOnly: false, q: " box ", category: "Pokemon",
      workCode: "one_piece",
      eff: { supplierIds: ["3", "own"], conditions: ["Case", "Sealed box"], priceMin: 1, priceMax: 2, qtyMin: 3, qtyMax: 4, noMatch: false },
      filterEnabled: true, hiddenCategories: new Set(["A"]), showUnits: new Set(["box"]), showOfferTypes: new Set(["in_stock"]),
    });
    expect(params.toString()).toBe(
      "page=2&per_page=50&sort=name&order=asc&merge_same_post=false&fresh_only=false&q=box&category=Pokemon&work_code=one_piece" +
        "&supplier_ids=3%2Cown&hide_categories=A&condition_in=Case%2CSealed+box&unit_in=box&offer_type_in=in_stock" +
        "&qty_min=3&qty_max=4&price_min=1&price_max=2",
    );
  });

  it("まとめる指定ありは4つの値を付ける。cheapest は差の2つを付けない", () => {
    const plain = buildInventoryRowsParams(base).toString();
    expect(buildInventoryRowsParams({ ...base, collapse: null }).toString()).toBe(plain);
    expect(buildInventoryRowsParams({ ...base, collapse: { method: "balanced", priceDiff: 500, qtyDiff: 3, showOwn: false } }).toString())
      .toBe(`${plain}&collapse=balanced&collapse_price_diff=500&collapse_qty_diff=3&collapse_show_own=false`);
    expect(buildInventoryRowsParams({ ...base, collapse: { method: "cheapest", priceDiff: 500, qtyDiff: 3, showOwn: true } }).toString())
      .toBe(`${plain}&collapse=cheapest&collapse_show_own=true`);
  });

  it("条件の重なりが空は noMatch（問い合わせない）", () => {
    const eff = buildEffectiveFilters({ ...none, supplierIds: ["9"] }, saved);
    expect(eff.noMatch).toBe(true);
    expect(candidateParams({ ...saved, supplier_ids: [3], conditions: [] }, true, {})?.get("supplier_ids")).toBe("3");
  });
});

describe("候補の引数 (b) K3", () => {
  const filterKeys = ["fresh_only", "supplier_ids", "condition_in", "qty_min", "qty_max", "price_min", "price_max", "work_code", "q"];
  const pick = (p: URLSearchParams) => filterKeys.map((k) => [k, p.get(k)]);

  it.each([null, saved])("同じ条件の絞り込みの引数が在庫表と同じ (%#)", (condition) => {
    const table = buildInventoryRowsParams({ ...base, q: "box", workCode: "one_piece", eff: buildEffectiveFilters(none, condition) });
    const candidates = candidateParams(condition, true, { q: "box", workCode: "one_piece" })!;
    expect(pick(candidates)).toEqual(pick(table));
    expect(candidates.has("merge_same_post")).toBe(false);
  });

  it("商品を指定した時は product_id と 200 件", () => {
    const p = candidateParams(null, false, { productId: 7 })!;
    expect([p.get("product_id"), p.get("per_page"), p.get("fresh_only")]).toEqual(["7", "200", "false"]);
  });
});
