/**
 * useHistoryLayer の単体試験。
 *
 * react-router-dom を丸ごとモックせず、実物の `<MemoryRouter>` の上で検証する。
 * 戻る操作（POP）は画面内の「←」ボタン（= layer.close()）ではなく、
 * 本物のルーターの `navigate(-1)` で模す（コーディネーター指示 2027-01-02）。
 * 理由:
 *   - Chromium の History Manipulation Intervention は「ブラウザの戻る／ジェスチャー」
 *     にだけ効き、`history.back()`（＝ close() が自分で呼ぶ navigate(-1) も含む、
 *     アプリ内操作）には効かない（Chromium 公式 docs/history_manipulation_intervention.md）。
 *     「←」ボタンの検査だけでは、実際の戻る操作でしか起きない退行を見逃す。
 *   - よって「戻る操作そのもの」を検査したい試験（open が本当に履歴を1つ積むか／
 *     replace が履歴を増やさないか）は、このファイルのように別の `useNavigate()`
 *     インスタンス（`goBack`）から `navigate(-1)` を呼んで確かめる。
 *   - 「←」ボタン自体の分岐（navigate(-1) か replace か）は
 *     useInboxState.historyLayer.test.tsx 側で backToList を直接呼んで確かめる
 *     （そちらは layer.close() の分岐ロジックの検査であり、ブラウザの戻る介入とは無関係）。
 */
import { useState } from "react";
import { act, render } from "@testing-library/react";
import { MemoryRouter, useNavigate, useSearchParams } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { useHistoryLayer } from "./useHistoryLayer";
import type { UseHistoryLayerReturn } from "./useHistoryLayer";

function parseLeadId(sp: URLSearchParams): number | null {
  const raw = sp.get("lead_id");
  return raw !== null && !isNaN(Number(raw)) ? Number(raw) : null;
}

interface Snapshot {
  layer: UseHistoryLayerReturn;
  search: string;
  value: number | null;
  goBack: () => void;
}

function Harness({ enabled, onSnapshot }: { enabled: boolean; onSnapshot: (s: Snapshot) => void }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const [value, setValue] = useState<number | null>(() => parseLeadId(searchParams));

  const layer = useHistoryLayer({
    enabled,
    searchParams,
    setSearchParams,
    param: "lead_id",
    marker: "layer",
    value,
    onPop: (next) => setValue(next),
  });

  onSnapshot({ layer, search: searchParams.toString(), value, goBack: () => navigate(-1) });
  return null;
}

function renderHarness(enabled: boolean, initialEntries: string[]) {
  let snapshot: Snapshot = null as unknown as Snapshot;
  const utils = render(
    <MemoryRouter initialEntries={initialEntries}>
      <Harness enabled={enabled} onSnapshot={(s) => { snapshot = s; }} />
    </MemoryRouter>,
  );
  return { ...utils, get snapshot() { return snapshot; } };
}

describe("useHistoryLayer", () => {
  it("open() with enabled=true pushes a real history entry (goBack returns to the previous one)", () => {
    const h = renderHarness(true, ["/inbox"]);

    act(() => { h.snapshot.layer.open(5); });
    expect(h.snapshot.search).toBe("lead_id=5");

    // 本物のルーターの戻る（アプリ内 close() ではない）で、積んだ分だけ戻る
    act(() => { h.snapshot.goBack(); });
    expect(h.snapshot.search).toBe("");
    expect(h.snapshot.value).toBeNull();
  });

  it("open() with enabled=false replaces instead of pushing (goBack skips past it)", () => {
    // 2つ前の履歴（/start）を用意し、置き換えなら1回の goBack で /start まで飛ぶことを確かめる
    const h = renderHarness(false, ["/start", "/inbox"]);

    act(() => { h.snapshot.layer.open(9); });
    expect(h.snapshot.search).toBe("lead_id=9");

    act(() => { h.snapshot.goBack(); });
    // replace だったので履歴は1つのまま→1回の戻るで /start（lead_id 無し）に着く
    expect(h.snapshot.search).toBe("");
  });

  it("does not push a second entry when opening the same lead_id again (no back-button loop)", () => {
    const h = renderHarness(true, ["/inbox"]);

    act(() => { h.snapshot.layer.open(3); });
    act(() => { h.snapshot.layer.open(3); }); // 連打
    expect(h.snapshot.search).toBe("lead_id=3");

    // 1回の戻るだけで最初の状態に戻る（2回押していたら2回必要になる）
    act(() => { h.snapshot.goBack(); });
    expect(h.snapshot.search).toBe("");
  });

  it("close() navigates back when on its own pushed layer (marker set)", () => {
    const h = renderHarness(true, ["/inbox"]);

    act(() => { h.snapshot.layer.open(7); });
    expect(h.snapshot.search).toBe("lead_id=7");

    act(() => { h.snapshot.layer.close(); });
    expect(h.snapshot.search).toBe("");
    // navigate(-1) は本物の POP を起こすので onPop 経由で value も同期される
    expect(h.snapshot.value).toBeNull();
  });

  it("close() replaces (does not navigate back) when not on its own pushed layer (direct link)", () => {
    // 直リンクで開いた想定: 最初から URL に lead_id がある状態で1エントリしかない
    const h = renderHarness(true, ["/inbox?lead_id=11"]);
    expect(h.snapshot.value).toBe(11);

    act(() => { h.snapshot.layer.close(); });
    // marker が無いので navigate(-1) ではなく replace で lead_id を消す
    expect(h.snapshot.search).toBe("");
  });
});
