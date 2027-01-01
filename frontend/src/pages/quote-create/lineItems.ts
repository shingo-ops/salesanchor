/**
 * 請求書・見積の商品行の純粋な関数（invoice-create-portfolio design-v2 §3-3・§3-8）。
 *
 * - 値段・在庫数・重さはサーバーの候補（useItemCandidates）の値だけを使う。ここに値を直書きしない。
 * - 単価の初期値は「在庫表の円の値段 ÷ 為替」を小数 2 けたで切り捨て（PO 2026-11-18「1」）。円の請求書は直さない。
 *   為替が無い通貨は 0 にして作成を止める（手で直せる）。通貨を選び直したら、手で直していない行だけ入れ直す。
 * - 文言は文言キーで返し、t() は部品が呼ぶ（React も i18n も読まない）。
 */
import { isCreatableItem } from "../../lib/invoiceDraftContext";
import type { LineItem, QuoteHandoffState } from "./quoteDraft";
import { blankItem } from "./quoteDraft";
import type { ItemCandidate } from "./useItemCandidates";

/** 初期の行数と最大の行数（見本どおり。§3-3） */
export const INIT_ROWS = 12;
export const MAX_ROWS = 20;

/** 1商品行に入れられる仕入元の数（サーバーの MAX_SOURCES_PER_ITEM と同じ） */
export const MAX_SOURCES = 20;

/** 商品行に選んだ仕入元の1つ */
export interface LineSource {
  /** 在庫表の行を選んだ時の番号。控えてある行をそのまま残す時は null */
  row_id: string | null;
  /** 控えてある行の番号（下書きの選び直し） */
  source_id: number | null;
  quantity: number;
  kind: "A_own" | "B_feed" | "C_manual";
  /** 表示用の控え。名前を出さない会社と自社の行は null */
  name: string | null;
  supplier_id: number | null;
  own_inventory_id: number | null;
  unit_cost: number | null;
  /** 選べる数の上限。分からない・投稿に数が無い時は null */
  stock: number | null;
}

/** 空の行（商品が選ばれていない行。数量 0 は「空」の印で、保存には送らない） */
export function emptyRow(): LineItem {
  return {
    ...blankItem,
    quantity: 0,
    category_code: null,
    stock_limit: null,
    bundle_size: null,
    sources: [],
    price_yen: null,
    price_edited: false,
    zero_stock_warning: false,
  };
}

/** 行を INIT_ROWS まで空の行で足す（それより多ければそのまま。消さない） */
export function padRows(rows: LineItem[]): LineItem[] {
  const out = [...rows];
  while (out.length < INIT_ROWS) out.push(emptyRow());
  return out;
}

/** 在庫表の画面から持ってきた商品を先頭の行から入れる（§3-1）。状態・仕入元は候補を選んだ時に入る */
export function handoffRows(handoff: QuoteHandoffState): LineItem[] {
  const picked = (handoff?.selectedProducts ?? []).map((p) => ({
    ...emptyRow(),
    product_id: p.product_id,
    product_name: p.product_name,
    inventory_id: p.inventory_id ?? null,
    quantity: 1,
  }));
  return padRows(picked);
}

/** カテゴリを選び直す。変われば、その行の商品・状態・数量を空にする（§3-3） */
export function changeCategory(row: LineItem, code: string): LineItem {
  if ((row.category_code ?? "") === code) return row;
  return { ...emptyRow(), category_code: code === "" ? null : code };
}

/** 円 → 請求書の通貨。円はそのまま。為替が無い・0 以下は 0。ほかは小数 2 けたで切り捨て */
export function yenToCurrency(yen: number | null | undefined, currency: string, rate: number | null | undefined): number {
  if (yen === null || yen === undefined || !Number.isFinite(yen)) return 0;
  if (currency === "JPY") return yen;
  if (rate === null || rate === undefined || !(rate > 0)) return 0;
  return Math.floor((yen * 100) / rate + 1e-9) / 100;
}

/** 状態に合う 1 個の重さ。"Case" はケースの重さ、ほかは BOX の重さ。無ければ null */
export function weightForState(
  item: { box_weight_kg: number | null; case_weight_kg: number | null },
  state: string,
): number | null {
  const w = state === "Case" ? item.case_weight_kg : item.box_weight_kg;
  return w === null || w === undefined ? null : w;
}

/** 重さを打つ。空・数でない・マイナスは null。ほかは小数 3 けたに丸める（保存の列が小数 3 けた） */
export function applyWeight(row: LineItem, text: string): LineItem {
  const n = Number(text);
  const weight = text.trim() === "" || !Number.isFinite(n) || n < 0 ? null : Math.round(n * 1000) / 1000;
  return { ...row, weight };
}

/** 仕入元の数は、その行の在庫で止める（在庫の数が分からなければ止めない） */
function limitToStock(quantity: number, stock: number | null): number {
  return stock !== null && quantity > stock ? stock : quantity;
}

/** 候補の行を仕入元にする。数は在庫で止め、1 より小さくしない */
export function sourceFromCandidate(c: ItemCandidate, quantity: number): LineSource {
  return {
    row_id: c.row_id,
    source_id: null,
    quantity: Math.max(1, limitToStock(quantity, c.quantity)),
    kind: c.source_kind,
    name: c.source_name,
    supplier_id: c.supplier_id,
    own_inventory_id: c.own_inventory_id,
    unit_cost: c.unit_price,
    stock: c.quantity,
  };
}

/**
 * 商品の欄で候補を選ぶ（仕入元の1つ目）。状態・単位・まとめの数・重さは選んだ行の値をそのまま入れる。
 * 単価は空にし、初めの値はこの後で別に頼む（ticket で答えを見分ける）。
 */
export function applyCandidate(row: LineItem, c: ItemCandidate, ticket: number): LineItem {
  const quantity = row.quantity >= 1 ? row.quantity : 1;
  return {
    ...emptyRow(),
    category_code: c.work_code ?? row.category_code ?? null,
    product_id: c.product_id,
    product_name: c.product_name ?? row.product_name,
    name_en: c.name_en,
    condition: c.condition,
    unit: c.unit || null,
    bundle_size: c.bundle_size,
    weight: weightForState(c, c.condition),
    box_weight_kg: c.box_weight_kg,
    case_weight_kg: c.case_weight_kg,
    quantity,
    sources: [sourceFromCandidate(c, quantity)],
    price_ticket: ticket,
    price_loading: true,
  };
}

/** 単価の初めの値の答えを、頼んだ行にだけ入れる。手で打った単価は変えない。null は空のまま */
export function applyDefaultPrice(
  rows: LineItem[],
  ticket: number,
  yen: number | null,
  currency: string,
  rate: number | null,
): LineItem[] {
  return rows.map((r) => {
    if (r.price_ticket !== ticket) return r;
    if (r.price_edited || yen === null) return { ...r, price_loading: false };
    return { ...r, price_loading: false, price_yen: yen, unit_price: yenToCurrency(yen, currency, rate) };
  });
}

/** 数量を打つ。整数でない・0 未満は 0。仕入元が1つだけの時は仕入元の数も同じに動く（在庫で止まる） */
export function applyQuantity(row: LineItem, text: string): LineItem {
  const n = Number(text);
  const q = text.trim() === "" || !Number.isFinite(n) || n < 0 ? 0 : Math.floor(n);
  const sources = row.sources ?? [];
  if (sources.length !== 1) return { ...row, quantity: q };
  return { ...row, quantity: q, sources: [{ ...sources[0], quantity: limitToStock(q, sources[0].stock) }] };
}

export function sourcesTotal(row: LineItem): number {
  return (row.sources ?? []).reduce((sum, s) => sum + s.quantity, 0);
}

export type SourceNotice =
  | { kind: "quantityMissing" }
  | { kind: "overStock"; n: number; stock: number }
  | { kind: "totalOver"; amount: number }
  | { kind: "short"; amount: number }
  | { kind: "full"; amount: number };

/** 仕入元の知らせ（1商品に1つ。上から先に当たった物） */
export function sourceNotice(row: LineItem): SourceNotice | null {
  const sources = row.sources ?? [];
  if (sources.length === 0) return null;
  if (sources.some((s) => s.quantity < 1)) return { kind: "quantityMissing" };
  const over = sources.findIndex((s) => s.stock !== null && s.quantity > s.stock);
  if (over >= 0) return { kind: "overStock", n: over + 1, stock: sources[over].stock ?? 0 };
  const total = sourcesTotal(row);
  if (total > row.quantity) return { kind: "totalOver", amount: total - row.quantity };
  if (total < row.quantity) return { kind: "short", amount: row.quantity - total };
  return { kind: "full", amount: total };
}

/** 作成を止める知らせか（不足はそのまま作れる） */
export function sourcesBlocked(row: LineItem): boolean {
  const notice = sourceNotice(row);
  return notice !== null && notice.kind !== "short" && notice.kind !== "full";
}

/** 同じ商品行に入れられる候補か（商品・状態・まとめの数が同じで、単位が同じか空） */
export function isCompatible(row: LineItem, c: ItemCandidate): boolean {
  return (
    c.product_id === row.product_id &&
    c.condition === row.condition &&
    (c.bundle_size ?? null) === (row.bundle_size ?? null) &&
    (!row.unit || !c.unit || c.unit === row.unit)
  );
}

/** 「仕入元を追加」の数の初めの値: 足りない数（無ければ 1） */
export function newSourceQuantity(row: LineItem): number {
  return Math.max(1, row.quantity - sourcesTotal(row));
}

/** 仕入元が選ばれているのに単価がまだ無い行（手で打つまで作成できない） */
export function pricePending(row: LineItem): boolean {
  return (row.sources ?? []).length > 0 && !row.price_edited && !(row.unit_price > 0);
}

/** 保存に送る仕入元（名前・払い・投稿の時刻は送らない。サーバーが引く） */
export function toSourceInputs(sources: LineSource[]) {
  return sources.map((s) =>
    s.row_id !== null ? { row_id: s.row_id, quantity: s.quantity } : { source_id: s.source_id, quantity: s.quantity },
  );
}

/** 単価を打つ。手で直した印を付ける（通貨を選び直しても入れ直さない） */
export function applyUnitPrice(row: LineItem, text: string): LineItem {
  const n = Number(text);
  return { ...row, unit_price: text.trim() === "" || !Number.isFinite(n) ? 0 : n, price_edited: true };
}

/** 通貨を選び直したとき、手で直していない行だけ単価を入れ直す（PO 2026-11-18「1」） */
export function reconvertPrices(rows: LineItem[], currency: string, rate: number | null): LineItem[] {
  return rows.map((r) =>
    r.price_edited || r.price_yen === null || r.price_yen === undefined
      ? r
      : { ...r, unit_price: yenToCurrency(r.price_yen, currency, rate) },
  );
}

export type RowStatus = "empty" | "needsState" | "weightMissing" | "invalid" | "sources" | "ready";

/** 1 個の重さの上限（商品の登録の上限と同じ。backend/app/routers/tcg_product_import.py） */
const MAX_WEIGHT_KG = 99999.999;

/** 行の状態。空の行は送らない。状態が無い・重さが正しくない（無い・0 以下・上限超え）・数や単価が正しくない行があれば作成を止める（§3-3・K20・K21） */
export function rowStatus(row: LineItem): RowStatus {
  if (row.product_id === null && row.product_name.trim() === "") return "empty";
  if (!row.condition) return "needsState";
  if (row.weight === null || row.weight === undefined || !(row.weight > 0) || row.weight > MAX_WEIGHT_KG) return "weightMissing";
  if (!isCreatableItem(row)) return "invalid";
  return sourcesBlocked(row) ? "sources" : "ready";
}

/** 商品の入った行だけ */
export function filledRows(rows: LineItem[]): LineItem[] {
  return rows.filter((r) => rowStatus(r) !== "empty");
}

/** 作れるか: 商品の入った行が 1 つ以上で、その全部が ready */
export function allRowsReady(rows: LineItem[]): boolean {
  const filled = filledRows(rows);
  return filled.length > 0 && filled.every((r) => rowStatus(r) === "ready");
}

/** 総重量（重さ×数量の和・小数 3 けた）。重さの無い行は数えない */
export function totalWeight(rows: LineItem[]): number {
  const sum = filledRows(rows).reduce((acc, r) => (r.weight === null || r.weight === undefined ? acc : acc + r.weight * r.quantity), 0);
  return Math.round(sum * 1000) / 1000;
}

/** 小計（画面の表示だけ。合計はサーバーの試算） */
export function rowSubtotal(row: LineItem): number {
  return Math.round(row.quantity * row.unit_price * 100) / 100;
}

/** 保存に送る形（今の InvoiceItemInput。画面だけの項目は送らない） */
export function toInvoiceItem(row: LineItem) {
  return {
    product_id: row.product_id,
    product_name: row.product_name,
    name_en: row.name_en ?? null,
    condition: row.condition ?? null,
    unit: row.unit ?? null,
    quantity: row.quantity,
    unit_price: row.unit_price,
    weight: row.weight,
    bundle_size: row.bundle_size ?? null,
    sources: toSourceInputs(row.sources ?? []),
  };
}
