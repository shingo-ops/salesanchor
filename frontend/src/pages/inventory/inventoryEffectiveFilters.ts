import type { InventoryCustomCondition } from "./InventoryConditionForm";

/** 各欄の値（design.md §13-2 の 5）。数値は toNonNegInt 済み */
export interface IndividualFilters {
  supplierIds: string[];
  conditions: string[];
  priceMin: number | null;
  priceMax: number | null;
  qtyMin: number | null;
  qtyMax: number | null;
}
export interface EffectiveFilters extends IndividualFilters {
  /** 提供者かコンディションの重なりが空＝0件 */
  noMatch: boolean;
}

function mergeList(own: string[], saved: string[]): { list: string[]; empty: boolean } {
  if (own.length === 0) return { list: saved, empty: false };
  if (saved.length === 0) return { list: own, empty: false };
  const savedSet = new Set(saved);
  const list = own.filter((v) => savedSet.has(v));
  return { list, empty: list.length === 0 };
}
function lower(a: number | null, b: number | null): number | null {
  if (a === null) return b;
  if (b === null) return a;
  return Math.max(a, b);
}
function upper(a: number | null, b: number | null): number | null {
  if (a === null) return b;
  if (b === null) return a;
  return Math.min(a, b);
}

/** カスタム条件と各欄の両方に合う絞り込みを作る（design.md §13-2 の 5） */
export function buildEffectiveFilters(own: IndividualFilters, saved: InventoryCustomCondition | null): EffectiveFilters {
  if (!saved) return { ...own, noMatch: false };
  const savedSuppliers = [...(saved.supplier_include_own === true ? ["own"] : []), ...saved.supplier_ids.map(String)];
  const suppliers = mergeList(own.supplierIds, savedSuppliers);
  const conditions = mergeList(own.conditions, saved.conditions);
  return {
    supplierIds: suppliers.list,
    conditions: conditions.list,
    priceMin: lower(own.priceMin, saved.price_min),
    priceMax: upper(own.priceMax, saved.price_max),
    qtyMin: lower(own.qtyMin, saved.qty_min),
    qtyMax: upper(own.qtyMax, saved.qty_max),
    noMatch: suppliers.empty || conditions.empty,
  };
}
