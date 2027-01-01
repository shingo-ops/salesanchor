/**
 * 仕入れ中ページのデータ（割り当て・候補・仕入元の名簿を読み、保存と確定をする）。
 * 仕入元名と払いは URL・ブラウザーの保存場所に入れない（名簿は全部読んで画面で絞る）。
 */
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { useApiCache, useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import type { ItemCandidate } from "../quote-create/useItemCandidates";
import { candidateItems } from "../quote-create/useItemCandidates";
import {
  rowsFromItem,
  toAllocationInputs,
  type AllocationItem,
  type AllocationsResponse,
  type DraftRow,
} from "./orderSourcing";

export interface CatalogSupplier {
  id: number;
  name: string;
}

export function useSupplierCatalog() {
  const cache = useApiCache();
  return async (query: string) => {
    const path = "/suppliers/catalog";
    const all = await cache.fetch<CatalogSupplier[]>(path, () => api.get<CatalogSupplier[]>(path));
    const word = query.toLowerCase();
    return (all ?? [])
      .filter((s) => s.name.toLowerCase().includes(word))
      .map((s) => ({ value: String(s.id), label: s.name }));
  };
}

export function useSourceCandidates(orderId: number, orderItemId: number) {
  const query = useApiQuery<unknown>(`/orders/${orderId}/items/${orderItemId}/candidates?per_page=200`);
  const items: ItemCandidate[] = candidateItems(query.data);
  return { items, loading: query.isPending, error: query.error instanceof Error ? query.error.message : "" };
}

/** ほかの人が先に確定・キャンセルした時に返る合言葉 */
const STATUS_CHANGED_DETAILS: unknown[] = ["order_status_changed", "order_allocation_confirmed", "order_status_not_allowed"];
const isStatusChanged = (e: unknown) => e instanceof ApiError && STATUS_CHANGED_DETAILS.includes(e.responseDetail);

export function useOrderSourcing(orderId: number, canViewCost: boolean) {
  const { t } = useTranslation();
  const path = `/orders/${orderId}/allocations`;
  const query = useApiQuery<AllocationsResponse>(path);
  const cache = useApiCache();
  const invalidate = useInvalidateApi();
  /** 直した商品だけを持つ（無い商品はサーバーの値のまま） */
  const [drafts, setDrafts] = useState<Record<number, DraftRow[]>>({});
  const [itemErrors, setItemErrors] = useState<Record<number, string>>({});
  const [error, setError] = useState("");
  const [warnings, setWarnings] = useState<NonNullable<AllocationsResponse["warnings"]>>([]);
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);

  const without = <V,>(source: Record<number, V>, key: number): Record<number, V> => {
    const next = { ...source };
    delete next[key];
    return next;
  };

  const rowsOf = (item: AllocationItem) => drafts[item.order_item_id] ?? rowsFromItem(item);
  const isDirty = (item: AllocationItem) => item.order_item_id in drafts;
  const setRows = (orderItemId: number, rows: DraftRow[]) => {
    setDrafts((prev) => ({ ...prev, [orderItemId]: rows }));
    setItemErrors((prev) => without(prev, orderItemId));
  };

  const reload = () => {
    void invalidate(["orders"]);
    void invalidate(["own-inventory"]);
  };

  /** 状態がほかの人に変えられた時は、直していた内容を捨てて読み直す */
  const statusChanged = async (e: unknown) => {
    setDrafts({});
    setItemErrors({});
    setError(e instanceof Error ? e.message : t("common.saveError"));
    await query.refetch();
    reload();
  };

  const run = async (work: () => Promise<void>) => {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await work();
    } finally {
      lock.current = false;
      setBusy(false);
    }
  };

  /** 直した商品だけを、1つずつ順に送る。断られたらそこで止める */
  const save = () =>
    run(async () => {
      let saved = false;
      for (const item of query.data?.items ?? []) {
        const rows = drafts[item.order_item_id];
        if (!rows) continue;
        try {
          const next = await api.put<AllocationsResponse>(
            `/orders/${orderId}/items/${item.order_item_id}/allocations`,
            { allocations: toAllocationInputs(rows, canViewCost) },
          );
          cache.write(path, next);
          setDrafts((prev) => without(prev, item.order_item_id));
          saved = true;
        } catch (e) {
          if (isStatusChanged(e)) {
            await statusChanged(e);
            return;
          }
          setItemErrors((prev) => ({
            ...prev,
            [item.order_item_id]: e instanceof Error ? e.message : t("common.saveError"),
          }));
          break;
        }
      }
      if (saved) reload();
    });

  const confirm = (purchaseShipping: number) =>
    run(async () => {
      try {
        const next = await api.post<AllocationsResponse>(`/orders/${orderId}/purchase/confirm`, {
          purchase_shipping: purchaseShipping,
        });
        cache.write(path, next);
        setWarnings(next.warnings ?? []);
        reload();
      } catch (e) {
        if (isStatusChanged(e)) {
          await statusChanged(e);
          return;
        }
        setError(e instanceof Error ? e.message : t("common.saveError"));
      }
    });

  return {
    data: query.data ?? null,
    loading: query.isPending,
    loadError: query.error instanceof Error ? query.error.message : "",
    rowsOf,
    isDirty,
    hasDrafts: Object.keys(drafts).length > 0,
    setRows,
    itemErrors,
    error,
    warnings,
    busy,
    save,
    confirm,
  };
}
