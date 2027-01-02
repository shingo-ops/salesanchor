/**
 * 返品の検品の窓のデータ（読み取り・試し見・保存・取り消し）。
 * 払いと仕入元名は画面に出すだけで、URL・ブラウザーの保存場所には入れない。
 */
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { useApiCache, useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import {
  lineState,
  newDraftLine,
  overLimit,
  patchLine,
  readyLines,
  toPayload,
  type PreviewLine,
  type PreviewResponse,
  type ReturnAllocation,
  type ReturnDraftLine,
  type ReturnsView,
} from "./orderReturns";

export const PREVIEW_DELAY_MS = 300;

/** ほかの人が先に検品・取り消しをした時に返る合言葉 */
const STALE_DETAILS: unknown[] = ["order_return_stale", "order_return_already_voided"];
const isStale = (e: unknown) => e instanceof ApiError && STALE_DETAILS.includes(e.responseDetail);

export function useOrderReturns(orderId: number) {
  const { t } = useTranslation();
  const path = `/orders/${orderId}/returns`;
  const query = useApiQuery<ReturnsView>(path);
  const cache = useApiCache();
  const invalidate = useInvalidateApi();
  // 前に開いた時の写しでは入力させない（開いた後に読めた中身だけを使う）
  const data = query.isFetchedAfterMount && !query.isError ? query.data ?? null : null;

  /** 直した割り当てだけを持つ */
  const [drafts, setDrafts] = useState<Record<number, ReturnDraftLine[]>>({});
  const [preview, setPreview] = useState<{ key: string; lines: PreviewLine[] } | null>(null);
  const [error, setError] = useState("");
  const [previewError, setPreviewError] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const seq = useRef(0);
  /** 最後に出した試し見の番号。番号の違う返事は捨てる */
  const requestRef = useRef(0);

  const linesOf = (allocation: ReturnAllocation) =>
    drafts[allocation.allocation_id] ??
    [newDraftLine(`${allocation.allocation_id}-0`, allocation.allocation_id)];
  const openAllocations = (data?.allocations ?? []).filter((a) => a.remaining_pieces > 0);
  const lines = openAllocations.flatMap(linesOf);
  const incomplete = openAllocations.some((a) => linesOf(a).some((line) => lineState(line, a) === "incomplete"));
  const over = openAllocations.some((a) => overLimit(linesOf(a), a));
  const sent = readyLines(lines, openAllocations);
  const payload =
    data !== null && sent.length > 0 && !incomplete && !over
      ? toPayload(lines, data.seen_count, openAllocations)
      : null;
  const key = payload === null ? null : JSON.stringify(payload);
  const shownPreview = preview !== null && preview.key === key ? preview.lines : null;

  const messageOf = (e: unknown) => (e instanceof Error ? e.message : t("common.saveError"));

  const setRows = (allocationId: number, rows: ReturnDraftLine[]) => {
    setDone("");
    setDrafts((prev) => ({ ...prev, [allocationId]: rows }));
  };
  const patch = (allocation: ReturnAllocation, lineKey: string, change: Partial<ReturnDraftLine>) =>
    setRows(
      allocation.allocation_id,
      linesOf(allocation).map((line) => (line.key === lineKey ? patchLine(line, change, allocation) : line)),
    );
  const addLine = (allocation: ReturnAllocation) =>
    setRows(allocation.allocation_id, [
      ...linesOf(allocation),
      newDraftLine(`${allocation.allocation_id}-${++seq.current}`, allocation.allocation_id),
    ]);
  const removeLine = (allocation: ReturnAllocation, lineKey: string) =>
    setRows(allocation.allocation_id, linesOf(allocation).filter((line) => line.key !== lineKey));

  /** ほかの人が先に変えた時は、入力と試し見を捨てて読み直す（失敗の文は残す） */
  const fail = async (e: unknown) => {
    setError(messageOf(e));
    if (!isStale(e)) return;
    setDrafts({});
    setPreview(null);
    await query.refetch();
  };

  useEffect(() => {
    const requestId = ++requestRef.current;
    // 入力が変わったら、前の試し見の結果はすぐ消す
    setPreview(null);
    setPreviewError("");
    if (key === null) return;
    const timer = window.setTimeout(() => {
      api
        .post<PreviewResponse>(`/orders/${orderId}/returns/preview`, JSON.parse(key))
        .then((response) => {
          if (requestRef.current !== requestId) return;
          setPreview({ key, lines: response.lines });
        })
        .catch((e: unknown) => {
          if (requestRef.current !== requestId) return;
          if (isStale(e)) void fail(e);
          else setPreviewError(messageOf(e));
        });
    }, PREVIEW_DELAY_MS);
    return () => window.clearTimeout(timer);
    // 送る中身（key）が変わった時だけ呼び直す
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, orderId]);

  // 部品が外れた後（窓を閉じた後）の返事は捨てる
  useEffect(
    () => () => {
      requestRef.current = -1;
    },
    [],
  );

  /** 保存と取り消し。二重に送らない。成功したら入力を空にして読み直す */
  const send = async (url: string, body: unknown, doneMessage: string) => {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    setDone("");
    try {
      const next = await api.post<ReturnsView>(url, body);
      cache.write(path, next);
      setDrafts({});
      setPreview(null);
      setDone(doneMessage);
      void invalidate(["orders"]);
      void invalidate(["own-inventory"]);
    } catch (e) {
      await fail(e);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  };

  const save = () => {
    if (payload === null || shownPreview === null) return;
    void send(`/orders/${orderId}/returns`, payload, t("orders.returns.saved"));
  };
  const voidReturn = (returnId: number) =>
    void send(`/orders/${orderId}/returns/${returnId}/void`, {}, t("orders.returns.voidDone"));

  return {
    data,
    loading: query.isFetching && data === null,
    loadError: query.isError && query.error instanceof Error ? query.error.message : "",
    reload: () => void query.refetch(),
    linesOf,
    patch,
    addLine,
    removeLine,
    sent,
    preview: shownPreview,
    previewError,
    canSave: shownPreview !== null,
    error,
    done,
    busy,
    save,
    voidReturn,
  };
}
