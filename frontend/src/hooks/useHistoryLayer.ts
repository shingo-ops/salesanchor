/**
 * useHistoryLayer — 「一覧の上に1枚の画面を重ねる」を OS の戻るジェスチャー／
 * ブラウザの戻るに対応させる小さな hook。
 *
 * 便1（案A）: `frontend/src/pages/inbox/useInboxState.ts` の受信箱で初採用。
 * 便1.5 で在庫表の詳細ドロワー・タブレットのカルテパネルにも使い回す想定のため、
 * 受信箱固有のロジック（lead_id・markRead 等）は一切持たない。
 *
 * 参照: /root/swipe-back-evidence/00-design-A.md §3
 *
 * ## 仕組み
 * - `enabled`（スマホ幅のときだけ true にする。呼び出し側が `useIsMobile()` 等で決める）
 *   が true のときだけ `open()` が履歴を1つ積む（push）。false のときは常に
 *   現状どおり `replace: true` で URL を書き換える（PC・タブレットの挙動を変えない）。
 * - `open()` は、同じ値が既に URL にあるときは何もしない（連打で履歴が積み上がる
 *   のを防ぐ）。ただし `enabled: false` のときはこの重複排除をせず、常に書き込む
 *   （既存の PC の挙動を1ミリも変えないため）。
 * - `close()` は、自分で積んだ履歴の上にいる（history state の `marker` が立っている）
 *   ときは `navigate(-1)`、そうでない（直リンク・再読込）ときは `replace: true` で
 *   URL からパラメータを消す。
 * - URL→state の同期（`onPop`）は `useNavigationType() === "POP"`（戻る操作そのもの）
 *   のときだけ呼ぶ。PUSH/REPLACE では呼ばない（PC の自動選択を壊さないため。
 *   審査 D3 の再発防止）。
 * - 便2（docs/handoff/mobile-slide-transition/design.md §3-4）: OS の戻るジェスチャーで **ブラウザ側が既に画面を
 *   動かしている**とき（`popstate` の `event.hasUAVisualTransition === true`）は、
 *   `<html>` に一時的な印（`data-ua-visual-transition` 属性）を付け、次の描画
 *   フレームで外す。呼び出し側の CSS は「印が付いている間は transition: none」
 *   にすることで、OS の動きと自前のスライドの二重動作を避ける。印の付け外しは
 *   ここ1か所に集約し、各ページには散らさない。`hasUAVisualTransition` 未対応の
 *   環境では値が `undefined` になり（`=== true` が false）、従来どおり何もしない。
 */

import { useCallback, useEffect, useMemo } from "react";
import { useLocation, useNavigate, useNavigationType } from "react-router-dom";
import type { NavigateOptions, URLSearchParamsInit } from "react-router-dom";

/** OS 側が既に画面を動かした1回だけ、CSS 側の transition を止めるための印。
 *  CSS からは `html[data-ua-visual-transition]` で参照する（docs/handoff/mobile-slide-transition/design.md §3-4）。 */
export const UA_VISUAL_TRANSITION_ATTR = "data-ua-visual-transition";

/** 古い環境では hasUAVisualTransition が存在しないため optional に扱う */
type PopStateEventWithUATransition = PopStateEvent & { hasUAVisualTransition?: boolean };

type SetURLSearchParams = (
  nextInit: URLSearchParamsInit,
  navigateOpts?: NavigateOptions,
) => void;

export interface UseHistoryLayerOptions {
  /** true のときだけ push する（スマホ幅）。false のときは現状どおり常に replace */
  enabled: boolean;
  /** 読み書きする既存の searchParams（呼び出し側が持つものをそのまま渡す） */
  searchParams: URLSearchParams;
  setSearchParams: SetURLSearchParams;
  /** URL の query 名。値は呼び出し側の正本（受信箱なら inbox.types.ts の LEAD_ID_PARAM）から渡す */
  param: string;
  /** history state に置く目印のキー。値は呼び出し側の正本（受信箱なら INBOX_HISTORY_MARKER）から渡す */
  marker: string;
  /** いま開いているものの値。POP 同期で「既に一致しているか」の判定に使う */
  value: number | null;
  /** POP（戻る操作）で URL が変わったときだけ呼ばれる。次の値（無ければ null）を渡す */
  onPop: (next: number | null) => void;
}

export interface UseHistoryLayerReturn {
  /** 履歴を1つ積んで開く（enabled=false なら現状どおり replace） */
  open: (id: number) => void;
  /** 自分で積んだ履歴の上にいれば navigate(-1)、でなければ replace で閉じる */
  close: () => void;
}

function parseId(raw: string | null): number | null {
  return raw !== null && !isNaN(Number(raw)) ? Number(raw) : null;
}

export function useHistoryLayer(options: UseHistoryLayerOptions): UseHistoryLayerReturn {
  const { enabled, searchParams, setSearchParams, param, marker, value, onPop } = options;
  const navigate = useNavigate();
  const location = useLocation();
  const navigationType = useNavigationType();

  const open = useCallback((id: number) => {
    const next = new URLSearchParams(searchParams);
    next.set(param, String(id));
    if (!enabled) {
      // PC・タブレット: 現状どおり常に replace で書く（履歴を積まない）
      setSearchParams(next, { replace: true });
      return;
    }
    // スマホ: 同じ値が既に URL にあるときは書かない（戻る連打での履歴ループ防止）
    if (parseId(searchParams.get(param)) === id) return;
    setSearchParams(next, { state: { [marker]: true } });
  }, [enabled, searchParams, setSearchParams, param, marker]);

  const close = useCallback(() => {
    const state = location.state as Record<string, unknown> | null | undefined;
    if (state?.[marker] === true) {
      navigate(-1);
      return;
    }
    const next = new URLSearchParams(searchParams);
    next.delete(param);
    setSearchParams(next, { replace: true });
  }, [location.state, marker, navigate, searchParams, setSearchParams, param]);

  // URL→state の同期は POP のときだけ。PUSH/REPLACE では何もしない
  // （PC の自動選択は URL を書かないまま selectedLeadId を立てるため、ここで
  // 同期すると消してしまう。審査 D3 の再発防止）。
  useEffect(() => {
    // enabled が false のとき（PC・タブレット）は同期もしない。
    // ここを囲わないと「PC の挙動を一切変えない」という ADR-1105 の宣言と食い違う:
    // PC でも URL に lead_id が載る経路（明示的に会話を選ぶと replace で載る）があり、
    // 左のナビで /lead-chat を押すと lead_id 無しのエントリが push される。その後に
    // 戻ると POP 同期が走り、変更前は会話の表示が変わらなかったのに変わってしまう。
    // 独立審査の指摘 F1（2027-01-02）。
    if (!enabled) return;
    if (navigationType !== "POP") return;
    const next = parseId(searchParams.get(param));
    if (next === value) return;
    onPop(next);
    // value/onPop は毎描画で変わりうるが、比較対象として最新の値を使えば足りる。
    // POP 以外では実行しない作りなので依存に足すと value 変化のたびに再実行され、
    // POP 限定の意図が壊れる。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, navigationType, searchParams, param]);

  // OS の戻るジェスチャーで既に画面が動いているとき、その1回だけ自前の
  // スライドを止める（便2・docs/handoff/mobile-slide-transition/design.md §3-4）。popstate はルーター越しではなく
  // window に直接乗るブラウザイベントなので、router の navigationType とは別に
  // 監視する。enabled=false（PC・タブレット）は自前のスライド自体が無いので
  // listener を張らない。
  //
  // 独立審査の指摘（2027-01-02）への対応:
  // - rAF を1回だけだと、popstate → react-router の location 更新 → React の再描画
  //   （`thread-open` クラスが変わる）が rAF1 回分より後のコミットに回ることがあり
  //   （React 18 のバッチ処理）、印が「クラスが変わるより先に」外れてしまうと
  //   止めたかった transition がそのまま走ってしまう。rAF を2回ネスト（次のコミットを
  //   跨ぐ）させることで、クラス変更のコミットを確実に印で覆う。時間の直書き・
  //   --duration-slow の読み取りはしない（フレーム基準で対応する指示どおり）。
  // - タブが裏に回ると rAF は走らない（＝印が残り続け、復帰後もスライドが無効化
  //   されたままになる）。`visibilitychange`（hidden）と `pagehide` を保険の経路にし、
  //   その場合は即座に印を外す（非表示中は見た目に影響しないので安全に外せる）。
  // - 効果の後片付け（受信箱から別画面へ移る＝アンマウント）でも必ず印を外す。
  useEffect(() => {
    if (!enabled) return;

    let rafId1: number | null = null;
    let rafId2: number | null = null;

    const clearMark = () => {
      document.documentElement.removeAttribute(UA_VISUAL_TRANSITION_ATTR);
    };

    const cancelPendingFrames = () => {
      if (rafId1 !== null) { cancelAnimationFrame(rafId1); rafId1 = null; }
      if (rafId2 !== null) { cancelAnimationFrame(rafId2); rafId2 = null; }
    };

    const handlePopState = (event: PopStateEvent) => {
      if ((event as PopStateEventWithUATransition).hasUAVisualTransition !== true) return;
      cancelPendingFrames(); // 連続した戻る操作で前回分が残らないようにする
      document.documentElement.setAttribute(UA_VISUAL_TRANSITION_ATTR, "");
      rafId1 = requestAnimationFrame(() => {
        rafId1 = null;
        rafId2 = requestAnimationFrame(() => {
          rafId2 = null;
          clearMark();
        });
      });
    };

    // 保険の経路: rAF が走らない（タブが裏に回った）ときに印が残り続けるのを防ぐ。
    // 非表示中は transition が見えないので、ここで外しても利用者には影響しない。
    const forceClear = () => {
      cancelPendingFrames();
      clearMark();
    };
    // visibilitychange は hidden になった瞬間だけ反応（visible に戻る側では何もしない）
    const handleVisibilityChange = () => {
      if (document.visibilityState === "hidden") forceClear();
    };
    // pagehide はページ自体が離脱する経路（bfcache 格納・遷移・閉じる）なので無条件に外す
    const handlePageHide = () => forceClear();

    window.addEventListener("popstate", handlePopState);
    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("pagehide", handlePageHide);
    return () => {
      window.removeEventListener("popstate", handlePopState);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener("pagehide", handlePageHide);
      forceClear(); // 後片付けで必ず印を外す（アンマウント後に残さない）
    };
  }, [enabled]);

  // open/close を毎描画で新しいオブジェクトに包んで返すと、呼び出し側
  // （useInboxState の selectLead 等）の依存配列に historyLayer を入れたときに
  // その関数自体が毎描画で作り直されてしまう（受信箱の一覧行の memo 化が効かなくなる・
  // PC の自動選択の useEffect が毎描画で走る）。open/close 自体は useCallback で
  // 安定しているので、ここでそれをまとめた器だけを安定させる。
  return useMemo(() => ({ open, close }), [open, close]);
}
