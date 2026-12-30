/**
 * ADR-1054: 画面が取ったデータの写しの置き場（この 1 か所だけ）。
 * - QueryClient はここで 1 個だけ作る。ほかの場所で作らない。
 * - 取り方は useApiQuery だけ。中で今の api.get を呼ぶ（通信・送り直し・401 の扱いは api.ts のまま）。
 * - 写しは出すだけ。staleTime は既定の 0 のままにし、開くたび・タブに戻るたびに取り直す。
 *   例外は、取るのが重く他の処理を待たせる物（ChatGPT の使える AI の一覧）。呼ぶ側が staleTime を渡す。
 * - 写しはメモリだけに持つ（ブラウザの保存に書かない）。
 */
import { useCallback, useMemo } from "react";
import {
  QueryClient,
  useQueries,
  useQuery,
  type QueryKey,
  type UseQueryResult,
} from "@tanstack/react-query";

import { useAuth } from "../../contexts/AuthContext";
import { api } from "../api";

/** 使われない写しを捨てるまでの時間（30 分・ADR-1054。既定の 5 分だと 5 分を過ぎて戻った画面が初回と同じになる） */
const GC_TIME_MS = 30 * 60 * 1000;

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // api.ts が GET を 3 回まで送り直す（api.ts の MAX_RETRIES）。ここでも送り直すと最大 16 回になる
      retry: 0,
      gcTime: GC_TIME_MS,
    },
  },
});

/** path を最初の「?」で分け、前を「/」で区切った言葉（空は捨てる）と後ろ（無ければ空文字）にする。 */
export function splitApiPath(path: string): { words: string[]; query: string } {
  const at = path.indexOf("?");
  const head = at === -1 ? path : path.slice(0, at);
  const query = at === -1 ? "" : path.slice(at + 1);
  return { words: head.split("/").filter((word) => word !== ""), query };
}

/** 写しの名前。例: /companies?status=a → ["api", uid, "companies", { query: "status=a" }] */
export function apiQueryKey(uid: string, path: string): readonly unknown[] {
  const { words, query } = splitApiPath(path);
  return ["api", uid, ...words, { query }];
}

/**
 * 写しを出してから裏で取り直す取り方。ログインしていない間は取りに行かない。
 * keepPrevious: 条件（ページ・検索）を変えた時、前の条件の中身を出したまま取る。
 * queryClient を直接渡すので、QueryClientProvider の外（画面の試験）でも同じ 1 個を使う。
 * timeoutMs: api.get の待ち時間。staleTime: 覚える時間（取れた中身で変える時は関数。0 は覚えない）。
 * cacheName: 写しの名前を path と別にする（path の頭の言葉での取り直しに巻き込まない）。
 */
export function useApiQuery<T>(
  path: string,
  options?: {
    enabled?: boolean;
    keepPrevious?: boolean;
    timeoutMs?: number;
    staleTime?: number | ((data: T | undefined) => number);
    cacheName?: string;
  },
): UseQueryResult<T> {
  const { user } = useAuth();
  const uid = user?.uid ?? null;
  // 前の条件の中身は同じ人の写しの時だけ出す。利用者が変わった最初の描画では前の人の写しがまだ残っているため。
  // uid が変わったら関数を作り直す（同じ関数だと TanStack が前の結果を使い回す）。
  const keepSameUser = useCallback(
    <D,>(previousData: D | undefined, previousQuery: { queryKey: QueryKey } | undefined): D | undefined =>
      previousQuery?.queryKey[1] === uid ? previousData : undefined,
    [uid],
  );
  const timeoutMs = options?.timeoutMs;
  const staleTime = options?.staleTime;
  return useQuery(
    {
      queryKey: apiQueryKey(uid ?? "", options?.cacheName ?? path),
      queryFn: () => (timeoutMs === undefined ? api.get<T>(path) : api.get<T>(path, timeoutMs)),
      // 渡さない時は欄ごと置かない（既定の 0 のまま）
      ...(staleTime === undefined
        ? {}
        : {
            staleTime:
              typeof staleTime === "function"
                ? (query: { state: { data: unknown } }) => staleTime(query.state.data as T | undefined)
                : staleTime,
          }),
      enabled: uid !== null && (options?.enabled ?? true),
      placeholderData: options?.keepPrevious ? keepSameUser : undefined,
    },
    queryClient,
  );
}

/**
 * 数が変わる path の並びを、1 本ずつ写しの置き場で取る（例: 一覧に出た人ごとの /leads/:id）。
 * 写しの名前と取り方は useApiQuery と同じ。ログインしていない間は取りに行かない。
 */
export function useApiQueries<T>(paths: readonly string[]): UseQueryResult<T>[] {
  const { user } = useAuth();
  const uid = user?.uid ?? null;
  return useQueries(
    {
      queries: paths.map((path) => ({
        queryKey: apiQueryKey(uid ?? "", path),
        queryFn: () => api.get<T>(path),
        enabled: uid !== null,
      })),
    },
    queryClient,
  );
}

/**
 * 頭の言葉が同じ写しを全部取り直す（条件や id が違う写しも含む）。
 * 例: invalidateApi(uid, ["companies"]) は /companies?… も /companies/5 も取り直す。
 */
export function invalidateApi(uid: string, head: readonly string[]): Promise<void> {
  const { words } = splitApiPath(head.join("/"));
  return queryClient.invalidateQueries({ queryKey: ["api", uid, ...words] });
}

/** 画面が書いた後に使う。今の人の写しのうち、頭の言葉が同じ物を取り直す。ログインしていない時は何もしない。 */
export function useInvalidateApi(): (head: readonly string[]) => Promise<void> {
  const { user } = useAuth();
  const uid = user?.uid ?? null;
  return useCallback(
    (head: readonly string[]) => (uid === null ? Promise.resolve() : invalidateApi(uid, head)),
    [uid],
  );
}

/** 写しを捨てて取り直す。前の中身を出し続けてはいけない時に使う（ログインの入れ替えなど）。 */
export function useResetApi(): (head: readonly string[]) => Promise<void> {
  const { user } = useAuth();
  const uid = user?.uid ?? null;
  return useCallback(
    (head: readonly string[]) => {
      if (uid === null) return Promise.resolve();
      const { words } = splitApiPath(head.join("/"));
      return queryClient.resetQueries({ queryKey: ["api", uid, ...words] });
    },
    [uid],
  );
}

/**
 * 写しを読み書きする道具（ADR-1054）。取りに行く時を画面が決める所（会話の画面）で使う。
 * 見張り（useApiQuery）は enabled:false で置き、取りに行くのはここの fetch だけにする。
 * 写しの名前は useApiQuery と同じ。ログインしていない時は取りに行かず、書きもしない。
 */
export interface ApiCache {
  /** 取りに行き、写しに書いて返す。同じ写しを取りに行っている途中なら、その 1 本を待つ。 */
  fetch<T>(path: string, fetcher: () => Promise<T>): Promise<T | undefined>;
  /** 今の写しを読む（無ければ undefined）。 */
  read<T>(path: string): T | undefined;
  /** 頭の言葉が同じ写しを全部書き換える。写しの無い物は書き換えない。 */
  update<T>(head: readonly string[], change: (old: T) => T): void;
  /** 1 つの写しに書く。 */
  write<T>(path: string, data: T): void;
}

export function useApiCache(): ApiCache {
  const { user } = useAuth();
  const uid = user?.uid ?? null;
  return useMemo<ApiCache>(
    () => ({
      fetch: <T,>(path: string, fetcher: () => Promise<T>) =>
        uid === null
          ? Promise.resolve(undefined)
          : queryClient.fetchQuery<T>({ queryKey: apiQueryKey(uid, path), queryFn: fetcher }),
      read: <T,>(path: string) =>
        uid === null ? undefined : queryClient.getQueryData<T>(apiQueryKey(uid, path)),
      update: <T,>(head: readonly string[], change: (old: T) => T) => {
        if (uid === null) return;
        const { words } = splitApiPath(head.join("/"));
        queryClient.setQueriesData<T>({ queryKey: ["api", uid, ...words] }, (old) =>
          old === undefined ? undefined : change(old),
        );
      },
      write: <T,>(path: string, data: T) => {
        if (uid === null) return;
        queryClient.setQueryData<T>(apiQueryKey(uid, path), data);
      },
    }),
    [uid],
  );
}
