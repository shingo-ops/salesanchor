/**
 * 返品の検品の窓の純粋な関数（order-returns 便4a-UI）。画面の部品も React も持たない。
 *
 * - 粗利・代金・在庫の増え方はここで計算しない（サーバーの試し見の返事を出す）。
 * - 数は戻し先の数え方で送る。1個の単位にそろえるのは上限を確かめる時だけ。
 * - 単位の空の文字は「単位なし」、null は「未選択」。
 */
import type { components } from "../../api/generated/schema";

export type ReturnsView = components["schemas"]["OrderReturnsResponse"];
export type ReturnAllocation = components["schemas"]["OrderReturnAllocation"];
export type ReturnRecord = components["schemas"]["OrderReturnRecord"];
export type PreviewLine = components["schemas"]["OrderReturnPreviewLine"];
export type PreviewResponse = components["schemas"]["OrderReturnsPreviewResponse"];
export type ReturnsPayload = components["schemas"]["OrderReturnsCreate"];
export type ReturnLineInput = components["schemas"]["OrderReturnLine"];
export type Disposition = NonNullable<ReturnLineInput["disposition"]>;

/** 画面で入力している検品の1行 */
export interface ReturnDraftLine {
  key: string;
  allocationId: number;
  disposition: Disposition | null;
  quantity: string;
  isLoose: boolean | null;
  condition: string | null;
  unit: string | null;
  productId: number | null;
  productLabel: string;
  note: string;
}

export function newDraftLine(key: string, allocationId: number): ReturnDraftLine {
  return {
    key,
    allocationId,
    disposition: null,
    quantity: "",
    isLoose: null,
    condition: null,
    unit: null,
    productId: null,
    productLabel: "",
    note: "",
  };
}

export const isBundle = (allocation: Pick<ReturnAllocation, "bundle_size">) => (allocation.bundle_size ?? 1) >= 2;

/** 入力の文字を数にする。1以上の整数でなければ null */
export function quantityValue(text: string): number | null {
  if (!/^\d+$/.test(text.trim())) return null;
  const n = Number(text.trim());
  return n >= 1 ? n : null;
}

export type LineState = "untouched" | "incomplete" | "ready";

export function lineState(line: ReturnDraftLine, allocation: ReturnAllocation): LineState {
  if (line.disposition === null) return "untouched";
  const restocks = line.disposition !== "discard";
  const missing =
    quantityValue(line.quantity) === null ||
    (isBundle(allocation) && line.isLoose === null) ||
    (line.disposition === "changed_condition" && line.condition === null) ||
    (restocks && allocation.needs_unit && line.unit === null) ||
    (restocks && allocation.needs_product && line.productId === null);
  return missing ? "incomplete" : "ready";
}

/** 1個の単位の数 */
export function piecesOf(line: ReturnDraftLine, allocation: ReturnAllocation): number {
  const quantity = quantityValue(line.quantity) ?? 0;
  return line.isLoose ? quantity : quantity * (allocation.bundle_size ?? 1);
}

/** 同じ割り当ての、結果を選んだ行の合計が、残りの数を超える */
export function overLimit(lines: ReturnDraftLine[], allocation: ReturnAllocation): boolean {
  const total = lines
    .filter((line) => line.allocationId === allocation.allocation_id && line.disposition !== null)
    .reduce((sum, line) => sum + piecesOf(line, allocation), 0);
  return total > allocation.remaining_pieces;
}

/**
 * 行の欄を直す。結果の選べない組み合わせと、出ていない欄の値は未選択へ戻す。
 * 商品の無い行は、商品を選ぶまで「戻さない」しか選べない。
 */
export function patchLine(
  line: ReturnDraftLine,
  patch: Partial<ReturnDraftLine>,
  allocation: ReturnAllocation,
): ReturnDraftLine {
  const next = { ...line, ...patch };
  if (allocation.needs_product && next.productId === null && next.disposition !== "discard") next.disposition = null;
  if (next.disposition !== "changed_condition") next.condition = null;
  if (next.disposition === "discard") next.unit = null;
  if (next.disposition === null) next.note = "";
  return next;
}

/** 送る形の1行。使わない欄は null */
function toLine(line: ReturnDraftLine, allocation: ReturnAllocation): ReturnLineInput {
  const restocks = line.disposition !== "discard";
  return {
    allocation_id: line.allocationId,
    disposition: line.disposition,
    quantity: quantityValue(line.quantity),
    is_loose: isBundle(allocation) ? line.isLoose : null,
    restock_condition: line.disposition === "changed_condition" ? line.condition : null,
    restock_unit: restocks && allocation.needs_unit ? line.unit : null,
    restock_product_id: restocks && allocation.needs_product ? line.productId : null,
    note: line.note === "" ? null : line.note,
  };
}

/** 送れる行（欄がすべて埋まった行）。並びは送る順で、試し見の返事の並びと同じ */
export function readyLines(lines: ReturnDraftLine[], allocations: ReturnAllocation[]): ReturnDraftLine[] {
  const byId = new Map(allocations.map((a) => [a.allocation_id, a]));
  return lines.filter((line) => {
    const allocation = byId.get(line.allocationId);
    return allocation !== undefined && lineState(line, allocation) === "ready";
  });
}

export function toPayload(
  lines: ReturnDraftLine[],
  seenCount: number,
  allocations: ReturnAllocation[],
): ReturnsPayload {
  const byId = new Map(allocations.map((a) => [a.allocation_id, a]));
  return {
    seen_count: seenCount,
    lines: readyLines(lines, allocations).map((line) => toLine(line, byId.get(line.allocationId)!)),
  };
}
