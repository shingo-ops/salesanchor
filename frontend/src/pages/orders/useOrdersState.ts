/**
 * 受注管理ページの状態管理フック。
 * OrdersPage の全 useState / useEffect / useMemo / handler を集約する。
 */

import { useEffect, useMemo, useRef, useState, FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import type { EditForm, OrderListItem, GroupCountsResponse } from "./orders.types";
import { EDIT_FIELDS, emptyForm } from "./orders.types";

/** 金額を日本円フォーマットで表示 */
export const fmt = (n: number) =>
  n.toLocaleString("ja-JP", { style: "currency", currency: "JPY" });

/**
 * 通貨付き金額フォーマット（区切り4）。
 * JPY は整数表示、他通貨は小数点第 2 位まで。currency 未指定は JPY 扱い。
 */
export const fmtCurrency = (n: number, currency: string | null | undefined) => {
  const cur = (currency || "JPY").toUpperCase();
  const fractionDigits = cur === "JPY" ? 0 : 2;
  try {
    return n.toLocaleString("ja-JP", {
      style: "currency",
      currency: cur,
      minimumFractionDigits: fractionDigits,
      maximumFractionDigits: fractionDigits,
    });
  } catch {
    // 未知の通貨コードは数値 + コード表記でフォールバック
    return `${n.toLocaleString("ja-JP", {
      minimumFractionDigits: fractionDigits,
      maximumFractionDigits: fractionDigits,
    })} ${cur}`;
  }
};

/** 粗利率を小数 1 桁 % 表示 */
export const fmtRate = (n: number | null | undefined) => {
  if (n === null || n === undefined) return "-";
  return `${(n * 100).toFixed(1)}%`;
};

export function useOrdersState() {
  const { t } = useTranslation();

  const STATUS_LABELS: Record<string, string> = {
    awaiting_payment: t("orders.status_awaiting_payment"),
    sourcing: t("orders.status_sourcing"),
    awaiting_shipping: t("orders.status_awaiting_shipping"),
    completed: t("orders.status_completed"),
    trouble: t("orders.status_trouble"),
    cancelled: t("orders.status_cancelled"),
  };

  const SORT_OPTIONS = [
    { value: "updated_at", label: t("common.updatedAt") },
    { value: "created_at", label: t("common.createdAt") },
    { value: "total_amount", label: t("common.amount") },
    { value: "status", label: t("common.status") },
  ];

  const [statusFilter, setStatusFilter] = useState("");

  // ADR-021 Sprint 1: 検索 / ソート UI 状態
  const [searchInput, setSearchInput] = useState("");
  const [searchKeyword, setSearchKeyword] = useState("");
  const [sortBy, setSortBy] = useState("updated_at");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("desc");

  const [editTarget, setEditTarget] = useState<OrderListItem | null>(null);
  const [form, setForm] = useState<EditForm>(emptyForm);
  const [error, setError] = useState("");

  // ADR-021 Sprint 3・4: 発送パネルと仕入パネル
  const [shippingTarget, setShippingTarget] = useState<OrderListItem | null>(null);
  const [purchaseTarget, setPurchaseTarget] = useState<OrderListItem | null>(null);

  // 検索入力の debounce（300ms）
  const debounceTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (debounceTimer.current) clearTimeout(debounceTimer.current);
    debounceTimer.current = setTimeout(() => {
      setSearchKeyword(searchInput.trim());
    }, 300);
    return () => {
      if (debounceTimer.current) clearTimeout(debounceTimer.current);
    };
  }, [searchInput]);

  const queryString = useMemo(() => {
    const p = new URLSearchParams();
    if (statusFilter) p.set("status", statusFilter);
    if (searchKeyword) p.set("search", searchKeyword);
    p.set("sort_by", sortBy);
    p.set("sort_order", sortOrder);
    return p.toString();
  }, [statusFilter, searchKeyword, sortBy, sortOrder]);

  const groupCountsQueryString = useMemo(() => {
    const p = new URLSearchParams();
    if (searchKeyword) p.set("search", searchKeyword);
    return p.toString();
  }, [searchKeyword]);

  const ordersQ = useApiQuery<OrderListItem[]>(`/orders${queryString ? `?${queryString}` : ""}`);
  const orders = ordersQ.data ?? [];
  const groupCountsQ = useApiQuery<GroupCountsResponse>(
    `/orders/group-counts${groupCountsQueryString ? `?${groupCountsQueryString}` : ""}`,
    { keepPrevious: true },
  );
  const groupCounts = groupCountsQ.data ?? null;
  const loading = ordersQ.isPending;
  const refetching =
    (ordersQ.isFetching && !ordersQ.isPending) ||
    (groupCountsQ.isFetching && !groupCountsQ.isPending);
  const shownError = error || (ordersQ.error ? (ordersQ.error instanceof Error ? ordersQ.error.message : t("common.fetchError")) : "");
  const invalidate = useInvalidateApi();

  const loadOrders = () => {
    void invalidate(["orders"]);
  };

  const handleEdit = (o: OrderListItem) => {
    setEditTarget(o);
    setForm({
      notes: o.notes ?? "",
      shipping_carrier: o.shipping_carrier ?? "",
      tracking_number: o.tracking_number ?? "",
      shipping_country: o.shipping_country ?? "",
    });
  };

  const closeEdit = () => setEditTarget(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!editTarget) return;
    setError("");
    const payload: Record<string, string | null> = {};
    for (const field of EDIT_FIELDS) {
      if (form[field] !== (editTarget[field] ?? "")) payload[field] = form[field] === "" ? null : form[field];
    }
    if (Object.keys(payload).length === 0) {
      closeEdit();
      return;
    }
    try {
      await api.patch(`/orders/${editTarget.id}`, payload);
      closeEdit();
      loadOrders();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.saveError"));
    }
  };

  const toggleSortOrder = () => setSortOrder((prev) => (prev === "desc" ? "asc" : "desc"));

  return {
    orders, groupCounts,
    statusFilter, setStatusFilter,
    searchInput, setSearchInput,
    sortBy, setSortBy,
    sortOrder, toggleSortOrder,
    editTarget, closeEdit,
    form, setForm,
    error: shownError, loading, refetching,
    shippingTarget, setShippingTarget,
    purchaseTarget, setPurchaseTarget,
    STATUS_LABELS, SORT_OPTIONS,
    loadOrders,
    handleSubmit, handleEdit,
  };
}
