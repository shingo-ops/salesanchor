/**
 * 汎用 SSE 接続フック（Phase 3）。
 * fetch() + ReadableStream で SSE を実装（EventSource は Authorization ヘッダー不可のため）。
 * 接続失敗・切断時は自動再接続（指数バックオフ）。
 *
 * useInboxSSE はこのフックのラッパーとして実装。
 *
 * Phase 3 直し（docs/handoff/sse-abort-leak/design.md）: 画面を離れる（effect が作り直される）
 * たびに、開いている接続を実際に中断する（AbortController）。「やめた印」は effect の実行ごとに
 * 持ち（共有の useRef をやめる）、一度やめた実行は二度と動かない。渡す関数は ref で最新を呼び、
 * effect の依存は endpoint だけにして、関数の同一性が変わるたびに接続が作り直されないようにする。
 */
import { useEffect, useRef } from "react";

import { getAccessToken, hasSession } from "../lib/auth/selfAuth";

const SSE_INIT_RETRY_MS = 2_000;
const SSE_MAX_RETRY_MS = 300_000; // 5 分
const SSE_BACKOFF = 2;

interface UseSSEOptions {
  /** SSE エンドポイントのパス（例: "/api/v1/conversations/stream"） */
  endpoint: string;
  /** update イベント受信時のコールバック */
  onUpdate: () => void;
}

function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

export function useSSE({ endpoint, onUpdate }: UseSSEOptions): void {
  // 最新の onUpdate を ref で持つ。effect の依存にしない（関数の同一性が変わっても接続を作り直さない）。
  const onUpdateRef = useRef(onUpdate);
  onUpdateRef.current = onUpdate;

  useEffect(() => {
    // 「やめた印」はこの effect の実行だけで閉じたローカル変数。次の実行には引き継がれない
    // （＝一度やめた実行は二度と動かない。取り残されたループが復活しない）。
    let stopped = false;
    let retry = SSE_INIT_RETRY_MS;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function connect(): Promise<void> {
      if (stopped) return;
      if (!hasSession()) {
        // ログイン状態がまだ復帰していないだけ。やめたわけではないので再接続を予約する
        // （RealtimeProvider.tsx と同じ型）。依存が endpoint だけなので、ここで予約し損ねると
        // 画面を開いている間ずっとつながらない。
        scheduleReconnect();
        return;
      }

      let token: string;
      try {
        token = await getAccessToken();
      } catch {
        scheduleReconnect();
        return;
      }
      if (stopped) return;

      let response: Response;
      try {
        response = await fetch(endpoint, {
          headers: {
            Authorization: `Bearer ${token}`,
            Accept: "text/event-stream",
            "Cache-Control": "no-cache",
          },
          signal: controller.signal,
        });
      } catch (err) {
        if (isAbortError(err)) return; // 中断は再接続を起こさない
        scheduleReconnect();
        return;
      }
      if (stopped) return;

      if (!response.ok || !response.body) {
        scheduleReconnect();
        return;
      }

      // 接続成功 → バックオフリセット
      retry = SSE_INIT_RETRY_MS;

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";

      try {
        while (!stopped) {
          const { done, value } = await reader.read();
          if (stopped || done) break;

          buf += decoder.decode(value, { stream: true });
          // SSE イベントは "\n\n" で区切られる
          const events = buf.split("\n\n");
          buf = events.pop() ?? "";

          for (const ev of events) {
            if (ev.includes("event: update")) {
              onUpdateRef.current();
            }
            // ": ping" ハートビートは無視
          }
        }
      } catch (err) {
        if (isAbortError(err)) return; // 中断は再接続を起こさない
        // それ以外の切断（通信エラー等）は下の scheduleReconnect() に任せる（RealtimeProvider.tsx と同じ型）。
      } finally {
        reader.cancel().catch(() => {
          // 中断済み・既に閉じている場合のエラーは無視
        });
      }

      if (!stopped) scheduleReconnect();
    }

    function scheduleReconnect(): void {
      if (stopped) return;
      const delay = retry;
      retry = Math.min(delay * SSE_BACKOFF, SSE_MAX_RETRY_MS);
      timer = setTimeout(() => {
        if (!stopped) connect();
      }, delay);
    }

    connect();

    return () => {
      stopped = true;
      controller.abort();
      if (timer) clearTimeout(timer);
    };
  }, [endpoint]);
}
