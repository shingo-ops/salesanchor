/**
 * 見積・請求書の商品の候補（invoice-order-link 便1-UI・D7・D35）。
 *
 * 候補は在庫表と同じ条件で GET /inventory/item-candidates を読む。引数は在庫表と同じ関数で作る。
 * 条件（すべての在庫・会社のカスタム条件）と「新しい投稿だけ」は、この画面の間だけの選び方で、
 * 変えても入力済みの商品行は変えない。
 */
import { useCallback, useState } from "react";
import { api } from "../../lib/api";
import { useApiQuery } from "../../lib/query/apiQuery";
import type { InventoryCustomCondition } from "../inventory/InventoryConditionForm";
import { buildEffectiveFilters } from "../inventory/inventoryEffectiveFilters";
import { buildInventoryRowsParams } from "../inventory/inventoryRowsQuery";

export const ITEM_CANDIDATES_PATH = "/inventory/item-candidates";

/** 商品の欄の候補の数 */
const SEARCH_PER_PAGE = 50;
/** 1商品の仕入元の候補の数（受け口の上限） */
const PRODUCT_PER_PAGE = 200;

/** 「新しい投稿だけ」の文字に出す時間。候補の応答に窓の値が無いので、backend の FRESH_WINDOW_HOURS と同じ値 */
export const FRESH_WINDOW_HOURS = 24;

/** backend/app/schemas/inventory_offers.py の ItemCandidateRow */
export interface ItemCandidate {
  row_id: string;
  source_kind: "A_own" | "B_feed";
  supplier_id: number | null;
  own_inventory_id: number | null;
  source_name: string | null;
  quantity: number | null;
  unit_price: number | null;
  product_id: number;
  product_name: string | null;
  name_en: string | null;
  mark: string | null;
  work_code: string | null;
  condition: string;
  unit: string | null;
  bundle_size: number | null;
  box_weight_kg: number | null;
  case_weight_kg: number | null;
}

export interface CandidateCategory {
  code: string;
  name_ja: string | null;
}

export interface CandidateQuery {
  q?: string;
  workCode?: string;
  productId?: number;
}

export interface ItemCandidatesState {
  conditions: InventoryCustomCondition[];
  conditionId: string;
  setConditionId: (id: string) => void;
  freshOnly: boolean;
  setFreshOnly: (next: boolean) => void;
  categories: CandidateCategory[];
  /** 候補の道。条件が重ならず0件と分かる時は null（問い合わせない） */
  path: (query: CandidateQuery) => string | null;
  search: (query: CandidateQuery) => Promise<ItemCandidate[]>;
  /** 請求単価の初めの値（円）。無ければ null */
  defaultPrice: (rowId: string, productId: number) => Promise<number | null>;
}

export function candidateItems(data: unknown): ItemCandidate[] {
  const items = (data as { items?: unknown } | null | undefined)?.items;
  return Array.isArray(items) ? (items as ItemCandidate[]) : [];
}

/** 選んだ条件から候補の引数を作る。条件が重ならなければ null */
export function candidateParams(
  condition: InventoryCustomCondition | null,
  freshOnly: boolean,
  query: CandidateQuery,
): URLSearchParams | null {
  const eff = buildEffectiveFilters(
    { supplierIds: [], conditions: [], priceMin: null, priceMax: null, qtyMin: null, qtyMax: null },
    condition,
  );
  if (eff.noMatch) return null;
  const sorted = condition?.sort_field && condition.sort_dir ? condition : null;
  const params = buildInventoryRowsParams({
    page: 1,
    perPage: query.productId === undefined ? SEARCH_PER_PAGE : PRODUCT_PER_PAGE,
    sortField: sorted?.sort_field ?? "release_date",
    sortDir: sorted?.sort_dir === "asc" ? "asc" : "desc",
    freshOnly,
    q: query.q ?? "",
    category: "",
    workCode: query.workCode ?? "",
    eff,
    filterEnabled: false,
    hiddenCategories: new Set(),
    showUnits: new Set(),
    showOfferTypes: new Set(),
  });
  // 候補の受け口は投稿をまとめないので、この引数は受けない
  params.delete("merge_same_post");
  if (query.productId !== undefined) params.set("product_id", String(query.productId));
  return params;
}

export function useItemCandidates(): ItemCandidatesState {
  const [conditionId, setConditionId] = useState("");
  const [freshOnly, setFreshOnly] = useState(true);
  // 読めない人・読めない時は「すべての在庫」だけになる
  const settingsQ = useApiQuery<{ custom_conditions: InventoryCustomCondition[] }>("/inventory/shared-settings");
  const conditions = Array.isArray(settingsQ.data?.custom_conditions) ? settingsQ.data.custom_conditions : [];
  const condition = conditions.find((c) => c.id === conditionId) ?? null;
  // カテゴリは在庫表の種別と同じ所から読む
  const typesQ = useApiQuery<CandidateCategory[]>("/products/tcg-types");
  const categories = Array.isArray(typesQ.data) ? typesQ.data : [];

  const path = useCallback(
    (query: CandidateQuery) => {
      const params = candidateParams(condition, freshOnly, query);
      return params === null ? null : `${ITEM_CANDIDATES_PATH}?${params.toString()}`;
    },
    [condition, freshOnly],
  );

  const search = useCallback(
    async (query: CandidateQuery) => {
      const url = path(query);
      return url === null ? [] : candidateItems(await api.get<unknown>(url));
    },
    [path],
  );

  const defaultPrice = useCallback(
    async (rowId: string, productId: number) => {
      const params = candidateParams(condition, freshOnly, { productId });
      if (params === null) return null;
      for (const key of ["page", "per_page", "sort", "order"]) params.delete(key);
      params.set("row_id", rowId);
      const answer = await api.get<{ unit_price: number | null }>(`${ITEM_CANDIDATES_PATH}/default-price?${params.toString()}`);
      return typeof answer?.unit_price === "number" ? answer.unit_price : null;
    },
    [condition, freshOnly],
  );

  return { conditions, conditionId: condition?.id ?? "", setConditionId, freshOnly, setFreshOnly, categories, path, search, defaultPrice };
}
