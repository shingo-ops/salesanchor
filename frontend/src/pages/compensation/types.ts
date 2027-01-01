/**
 * 報酬の画面の型と、表示のための小さな変換。
 * 型は openapi から作った schema.d.ts の読み替え。金額の計算はしない（サーバーが返した値を整えて出すだけ）。
 */
import type { components } from "../../api/generated/schema";

type Schemas = components["schemas"];

export type MonthlyResponse = Schemas["CompensationMonthlyResponse"];
export type DetailResponse = Schemas["CompensationDetailResponse"];
export type Row = Schemas["CompensationRow"];
export type Line = Schemas["CompensationLine"];
export type PendingOrder = Schemas["CompensationPendingOrder"];
export type UnassignedOrder = Schemas["CompensationUnassignedOrder"];
export type SettingsResponse = Schemas["CompensationSettingsResponse"];
export type SettingsVersion = Schemas["CompensationSettingsVersion"];
export type Supplier = Schemas["CompensationSupplier"];
export type Role = Line["role"];
export type Basis = Line["basis"];
export type PayStatus = Row["status"];

export const ROLES: readonly Role[] = ["sales_acquired", "sales_current", "order", "purchase", "ship", "trouble"];

export const COMPENSATION_PATH = "/management-center/compensation";

export const MANAGE_PERMISSION = "compensation.manage";

const KNOWN_MISSING = [
  "purchase_shipping", "payment_fee", "shipping_fee", "purchase_cost", "exchange_rate", "tax_rate",
];

/** 足りない費用の名前の文言キー。知らない名前は「ほかの費用」 */
export function missingCostKey(name: string): string {
  return KNOWN_MISSING.includes(name) ? `financial.missing.${name}` : "compensation.otherCost";
}

export function formatYen(value: string | number): string {
  return Number(value).toLocaleString("ja-JP", { style: "currency", currency: "JPY" });
}

/** 値（"0.125"）を％の数字（"12.5"）にする。文字の桁を移すだけで、浮動小数の計算をしない */
export function rateToPercent(rate: string): string {
  const [int, frac = ""] = rate.split(".");
  const padded = frac.padEnd(2, "0");
  const whole = `${int}${padded.slice(0, 2)}`.replace(/^0+(?=\d)/, "");
  const rest = padded.slice(2).replace(/0+$/, "");
  return rest ? `${whole}.${rest}` : whole;
}

/** ％の入力（"12.5"）を保存する値（"0.125"）にする。percentError が null の入力だけを渡す */
export function percentToRate(percent: string): string {
  const [int, frac = ""] = percent.split(".");
  const padded = int.padStart(3, "0");
  return `${padded.slice(0, -2)}.${padded.slice(-2)}${frac}`;
}

/** ％の入力の誤りの文言キー。正しければ null（0〜100・小数は4桁まで） */
export function percentError(percent: string): string | null {
  const match = /^(\d{1,3})(\.\d{0,4})?$/.exec(percent);
  if (!match) return "compensation.settings.percentError";
  const int = Number(match[1]);
  const hasFraction = /[1-9]/.test(match[2] ?? "");
  return int > 100 || (int === 100 && hasFraction) ? "compensation.settings.percentError" : null;
}

const FIXED_MAX = 1_000_000_000;

/** 固定金額の入力の誤りの文言キー。正しければ null（0以上の整数） */
export function fixedError(fixed: string): string | null {
  return /^\d+$/.test(fixed) && Number(fixed) <= FIXED_MAX ? null : "compensation.settings.fixedError";
}

/** 日本時間の今月（YYYY-MM） */
export function currentMonth(now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Tokyo", year: "numeric", month: "2-digit",
  }).formatToParts(now);
  const pick = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return `${pick("year")}-${pick("month")}`;
}

/** 道の ?month= を読む。形が違う・今月より先なら今月 */
export function readMonth(value: string | null): string {
  const today = currentMonth();
  return value && /^2\d{3}-(0[1-9]|1[0-2])$/.test(value) && value <= today ? value : today;
}

export function shiftMonth(month: string, step: 1 | -1): string {
  const [year, mon] = month.split("-").map(Number);
  const index = year * 12 + (mon - 1) + step;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
}

export function formatDate(value: string): string {
  return new Date(value).toLocaleDateString("ja-JP", { timeZone: "Asia/Tokyo" });
}

export function formatDateTime(value: string): string {
  return new Date(value).toLocaleString("ja-JP", { timeZone: "Asia/Tokyo" });
}
