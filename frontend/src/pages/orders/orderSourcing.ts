/**
 * 仕入れ中ページの純粋な関数（invoice-order-link 便2-UI）。画面の部品も React も持たない。
 *
 * - 小計 = 数量 × 払い。見込み利益 = 請求（円）− 小計の合計（サーバーの profit_jpy と同じ決まり）。
 * - 保存に送る形は、id・row_id・manual のどれか1つと quantity。払いは直した行だけ付ける。
 */
import type { components } from "../../api/generated/schema";

export type AllocationItem = components["schemas"]["OrderAllocationItemResponse"];
export type Allocation = components["schemas"]["OrderAllocationResponse"];
export type AllocationsResponse = components["schemas"]["OrderAllocationsResponse"];

export type SourceKind = "A_own" | "B_feed" | "C_manual";

export type SourceRef =
  | { id: number }
  | { row_id: string }
  | { manual: { supplier_id: number } | { source_name: string } };

/** 画面で入力している仕入元の1行 */
export interface DraftRow {
  key: string;
  ref: SourceRef;
  kind: SourceKind;
  /** 名前を隠す会社の保存済みの行は null */
  name: string | null;
  supplierId: number | null;
  ownInventoryId: number | null;
  feedRowId: string | null;
  /** 0 は「空」 */
  quantity: number;
  /** 払い（円）の入力欄の文字。"" は空 */
  cost: string;
  costTouched: boolean;
  /** サーバーが返した小計（直していない商品に出す） */
  subtotal: number | null;
  reservedQty: number;
  shortQty: number;
}

/** 入力欄の文字を払い（円の整数）にする。空・数でない・0 未満・小数は null */
export function costValue(text: string): number | null {
  if (text.trim() === "") return null;
  const n = Number(text);
  return Number.isInteger(n) && n >= 0 ? n : null;
}

/** 払いの欄に入力があるのに、0 以上の整数でない */
export function costInvalid(text: string): boolean {
  return text.trim() !== "" && costValue(text) === null;
}

export function rowsFromItem(item: AllocationItem): DraftRow[] {
  return item.allocations.map((a) => ({
    key: `saved-${a.id}`,
    ref: { id: a.id },
    kind: a.source_kind as SourceKind,
    name: a.source_name,
    supplierId: a.supplier_id,
    ownInventoryId: a.own_inventory_id,
    feedRowId: a.feed_row_id,
    quantity: a.quantity,
    cost: a.unit_cost === null ? "" : String(a.unit_cost),
    costTouched: false,
    subtotal: a.subtotal,
    reservedQty: a.reserved_qty,
    shortQty: a.short_qty,
  }));
}

export interface ItemTotals {
  subtotals: (number | null)[];
  cost: number | null;
  profit: number | null;
}

/** 入力中の小計・小計の合計・見込み利益。行が無い・払いが空の行がある時は null */
export function computeTotals(billedJpy: number | null, rows: Pick<DraftRow, "quantity" | "cost">[]): ItemTotals {
  const subtotals = rows.map((row) => {
    const unit = costValue(row.cost);
    return unit === null ? null : unit * row.quantity;
  });
  const cost =
    subtotals.length === 0 || subtotals.some((v) => v === null)
      ? null
      : subtotals.reduce<number>((sum, v) => sum + (v as number), 0);
  return { subtotals, cost, profit: billedJpy === null || cost === null ? null : billedJpy - cost };
}

export type ProfitSign = "plus" | "minus" | "zero";

export function profitSign(profit: number): ProfitSign {
  return profit > 0 ? "plus" : profit < 0 ? "minus" : "zero";
}

/** 保存に送る割り当て。払いを見られない人の送る中身には unit_cost を入れない */
export function toAllocationInputs(rows: DraftRow[], canViewCost: boolean) {
  return rows.map((row) => ({
    ...row.ref,
    quantity: row.quantity,
    ...(canViewCost && row.costTouched ? { unit_cost: costValue(row.cost) } : {}),
  }));
}

export function allocatedTotal(rows: Pick<DraftRow, "quantity">[]): number {
  return rows.reduce((sum, row) => sum + row.quantity, 0);
}

export interface ConfirmProblem {
  /** 足りない数（多すぎる時は 0 未満） */
  shortage: number;
  costMissing: boolean;
}

/** 確定できない理由。無ければ null。払いを見られない人の払いの不足は決めつけない */
export function confirmProblem(
  item: Pick<AllocationItem, "quantity">,
  rows: Pick<DraftRow, "quantity" | "cost">[],
  canViewCost: boolean,
): ConfirmProblem | null {
  const shortage = item.quantity - allocatedTotal(rows);
  const costMissing = canViewCost && rows.some((row) => costValue(row.cost) === null);
  return shortage === 0 && !costMissing ? null : { shortage, costMissing };
}

/** 保存できる行か（数が1以上で、払いの欄に小数などが無い） */
export function rowsSavable(rows: Pick<DraftRow, "quantity" | "cost">[]): boolean {
  return rows.every((row) => row.quantity >= 1 && !costInvalid(row.cost));
}

/** 足した時に入る数: 足りない数（無ければ 1）。在庫の数が分かる時はそれを超えない */
export function newRowQuantity(required: number, rows: Pick<DraftRow, "quantity">[], stock: number | null): number {
  const shortage = Math.max(1, required - allocatedTotal(rows));
  return stock === null ? shortage : Math.max(1, Math.min(shortage, stock));
}
