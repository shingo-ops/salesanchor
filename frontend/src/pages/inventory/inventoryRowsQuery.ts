/**
 * 在庫表の問い合わせの引数を作る純粋な関数（invoice-order-link D7）。
 * 在庫表（InventoryPage）と、見積・請求書の商品の候補（useItemCandidates）が同じ物を使う。
 * 引数の順と値は、ここに移す前の InventoryPage の load と1文字も変えない。
 */
import type { EffectiveFilters } from "./inventoryEffectiveFilters";

export interface InventoryRowsQueryArgs {
  page: number;
  perPage: number;
  sortField: string;
  sortDir: "asc" | "desc";
  freshOnly: boolean;
  q: string;
  category: string;
  /** 作品の符号。"all" と空は絞らない */
  workCode: string;
  eff: EffectiveFilters;
  /** 詳細フィルタが有効か（非表示カテゴリー・形態・区分はこの時だけ効く） */
  filterEnabled: boolean;
  hiddenCategories: ReadonlySet<string>;
  showUnits: ReadonlySet<string>;
  showOfferTypes: ReadonlySet<string>;
  /** 同じ物を1行にまとめる指定。在庫表だけが渡す（候補は渡さない） */
  collapse?: { method: "cheapest" | "balanced"; priceDiff: number; qtyDiff: number; showOwn: boolean } | null;
}

export function buildInventoryRowsParams(a: InventoryRowsQueryArgs): URLSearchParams {
  const { eff } = a;
  const params = new URLSearchParams();
  params.set("page", String(a.page));
  params.set("per_page", String(a.perPage));
  params.set("sort", a.sortField);
  params.set("order", a.sortDir);
  params.set("merge_same_post", "false");
  params.set("fresh_only", a.freshOnly ? "true" : "false");
  if (a.q.trim()) params.set("q", a.q.trim());
  if (a.category) params.set("category", a.category);
  if (a.workCode !== "all" && a.workCode !== "") params.set("work_code", a.workCode);
  if (eff.supplierIds.length > 0) params.set("supplier_ids", eff.supplierIds.join(","));
  if (a.filterEnabled && a.hiddenCategories.size > 0) {
    params.set("hide_categories", Array.from(a.hiddenCategories).join(","));
  }
  // コンディション・数量・単価はツールバーの入力で、有効化スイッチに関わらず常に適用する。
  if (eff.conditions.length > 0) params.set("condition_in", eff.conditions.join(","));
  // ADR-093 表示条件（形態・在庫/予約はフィルタ有効時のみ適用）
  if (a.filterEnabled && a.showUnits.size > 0) params.set("unit_in", Array.from(a.showUnits).join(","));
  if (a.filterEnabled && a.showOfferTypes.size > 0) params.set("offer_type_in", Array.from(a.showOfferTypes).join(","));
  if (eff.qtyMin !== null) params.set("qty_min", String(eff.qtyMin));
  if (eff.qtyMax !== null) params.set("qty_max", String(eff.qtyMax));
  if (eff.priceMin !== null) params.set("price_min", String(eff.priceMin));
  if (eff.priceMax !== null) params.set("price_max", String(eff.priceMax));
  if (a.collapse) {
    params.set("collapse", a.collapse.method);
    if (a.collapse.method === "balanced") {
      params.set("collapse_price_diff", String(a.collapse.priceDiff));
      params.set("collapse_qty_diff", String(a.collapse.qtyDiff));
    }
    params.set("collapse_show_own", a.collapse.showOwn ? "true" : "false");
  }
  return params;
}
