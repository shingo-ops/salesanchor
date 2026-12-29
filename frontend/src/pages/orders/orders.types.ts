/**
 * 受注管理ページの型定義・定数。
 */

export interface OrderListItem {
  id: number;
  company_id: number;
  contact_id: number | null;
  invoice_id: number | null;
  order_number: string;
  total_amount: number | null;
  currency: string | null;
  status: string;
  paid_at: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
  company_name: string | null;
  contact_display_name: string | null;
  // 区切り4: 一覧「発送先」列用（order_shipping_details JOIN）。
  shipping_city: string | null;
  shipping_country_code: string | null;
  // 編集の窓で直す項目
  shipping_carrier: string | null;
  tracking_number: string | null;
  shipping_country: string | null;
  // 請求書から作った注文は reservation_timing が入る
  invoice_number: string | null;
  reservation_timing: string | null;
  shipped_at: string | null;
  trouble_reason: string | null;
}

export interface GroupCountsResponse {
  counts: Record<string, number>;
  total: number;
}

/**
 * 受注ステータス 6 値（migration 090 で旧値から改名）。
 */
export const STATUSES = [
  "awaiting_payment",
  "sourcing",
  "awaiting_shipping",
  "completed",
  "trouble",
  "cancelled",
] as const;

/** 編集の窓の項目（変えた項目だけを送る） */
export const EDIT_FIELDS = ["notes", "shipping_carrier", "tracking_number", "shipping_country"] as const;
export type EditField = (typeof EDIT_FIELDS)[number];
export type EditForm = Record<EditField, string>;

export const emptyForm: EditForm = {
  notes: "",
  shipping_carrier: "",
  tracking_number: "",
  shipping_country: "",
};
