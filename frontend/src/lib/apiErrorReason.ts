import i18n from "../i18n";

/**
 * サーバーが失敗の応答の detail に文字列で返す、画面に共通の理由コード → 文言キーの対応表（ADR-1071 便2）。
 *
 * frontend/src/lib/api.ts が、detail がこの表のコードのときだけ i18n の文を ApiError.message にする。
 * 表に無いコードは今までどおり detail をそのまま message にする（コードを比べている画面を壊さないため）。
 * 新しいコードを足すときは、この表に 1 行と、ja.json・en.json の apiError に文を足す。
 * 突き合わせの試験: apiErrorReason.test.ts（画面側）・backend/tests/test_api_error_reason_sync.py（サーバー側）。
 */
export const API_ERROR_REASON_KEYS: Readonly<Record<string, string>> = {
  no_fields_to_update: "apiError.noFieldsToUpdate",
  conflict_constraint: "apiError.conflictConstraint",
  role_not_editable_here: "apiError.roleNotEditableHere",
  role_not_deletable: "apiError.roleNotDeletable",
  role_permissions_edit_forbidden: "apiError.rolePermissionsEditForbidden",
  role_permissions_not_editable_here: "apiError.rolePermissionsNotEditableHere",
  role_page_keys_not_savable: "apiError.rolePageKeysNotSavable",
  role_not_assignable: "apiError.roleNotAssignable",
  role_super_admin_only: "apiError.roleSuperAdminOnly",
  role_not_invitable: "apiError.roleNotInvitable",
  shared_role_not_editable: "apiError.sharedRoleNotEditable",
  role_has_no_standard: "apiError.roleHasNoStandard",
  "role_standard.unknown_permission": "apiError.roleStandardUnknownPermission",
  merge_target_archived: "apiError.mergeTargetArchived",
  bill_to_country: "apiError.billToCountry",
  recurrence_meet_not_allowed: "apiError.recurrenceMeetNotAllowed",
  recurrence_not_available: "apiError.recurrenceNotAvailable",
  recurrence_after_until: "apiError.recurrenceAfterUntil",
  recurrence_scope_not_allowed: "apiError.recurrenceScopeNotAllowed",
  recurrence_google_source: "apiError.recurrenceGoogleSource",
  recurrence_scope_required: "apiError.recurrenceScopeRequired",
  recurrence_occurrence_invalid: "apiError.recurrenceOccurrenceInvalid",
  recurrence_this_not_allowed: "apiError.recurrenceThisNotAllowed",
  duty_needs_carrier: "apiError.dutyNeedsCarrier",
  duty_rule_overlap: "apiError.dutyRuleOverlap",
  shipping_required: "apiError.shippingRequired",
  fx_rate: "apiError.fxRate",
  tax_rate: "apiError.taxRate",
  payment_method: "apiError.paymentMethod",
  payment_method_stale: "apiError.paymentMethodStale",
  contact_company_mismatch: "apiError.contactCompanyMismatch",
  invoice_not_draft: "apiError.invoiceNotDraft",
  payment_fee: "apiError.paymentFee",
  invalid_team_ids: "apiError.invalidTeamIds",
  invalid_team: "apiError.invalidTeam",
  existing_customer_is_automatic: "apiError.existingCustomerIsAutomatic",
  already_existing_customer: "apiError.alreadyExistingCustomer",
  "duplicate:own_inventory": "apiError.duplicateOwnInventory",
  own_inventory_reserved: "apiError.ownInventoryReserved",
  own_inventory_qty_changed: "apiError.ownInventoryQtyChanged",
  own_inventory_qty_below_reserved: "apiError.ownInventoryQtyBelowReserved",
  own_inventory_condition_unknown: "apiError.ownInventoryConditionUnknown",
  own_inventory_csv_not_csv: "apiError.ownInventoryCsvNotCsv",
  own_inventory_csv_empty: "apiError.ownInventoryCsvEmpty",
  own_inventory_csv_too_large: "apiError.ownInventoryCsvTooLarge",
  own_inventory_csv_not_utf8: "apiError.ownInventoryCsvNotUtf8",
  own_inventory_csv_changed: "apiError.ownInventoryCsvChanged",
  own_inventory_csv_has_errors: "apiError.ownInventoryCsvHasErrors",
  own_inventory_unit_unknown: "apiError.ownInventoryUnitUnknown",
  unit_unknown: "apiError.ownInventoryCsvUnitUnknown",
  bundle_size_invalid: "apiError.ownInventoryCsvBundleSizeInvalid",
  unit_column_required: "apiError.ownInventoryCsvUnitColumnRequired",
  item_source_row_gone: "apiError.itemSourceRowGone",
  item_source_not_allowed: "apiError.itemSourceNotAllowed",
  item_source_unit_mismatch: "apiError.itemSourceUnitMismatch",
  item_source_quantity_over: "apiError.itemSourceQuantityOver",
  item_source_total_over: "apiError.itemSourceTotalOver",
  item_source_duplicate: "apiError.itemSourceDuplicate",
  item_price_required: "apiError.itemPriceRequired",
  quote_already_invoiced: "apiError.quoteAlreadyInvoiced",
  archive_not_supported: "apiError.archiveNotSupported",
  archive_parent_missing: "apiError.archiveParentMissing",
  own_inventory_in_use: "apiError.ownInventoryInUse",
  supplier_names_hidden: "apiError.supplierNamesHidden",
  order_status_changed: "apiError.orderStatusChanged",
  order_status_not_allowed: "apiError.orderStatusNotAllowed",
  order_return_stale: "apiError.orderReturnStale",
  order_return_already_voided: "apiError.orderReturnAlreadyVoided",
  order_return_empty: "apiError.orderReturnEmpty",
  order_return_quantity_required: "apiError.orderReturnQuantityRequired",
  order_return_loose_required: "apiError.orderReturnLooseRequired",
  order_return_over: "apiError.orderReturnOver",
  order_return_condition_invalid: "apiError.orderReturnConditionInvalid",
  order_return_unit_required: "apiError.orderReturnUnitRequired",
  order_return_product_required: "apiError.orderReturnProductRequired",
  order_return_void_short: "apiError.orderReturnVoidShort",
  order_already_exists: "apiError.orderAlreadyExists",
  order_item_count_mismatch: "apiError.orderItemCountMismatch",
  order_stock_short: "apiError.orderStockShort",
  order_allocation_qty_mismatch: "apiError.orderAllocationQtyMismatch",
  order_allocation_cost_missing: "apiError.orderAllocationCostMissing",
  order_allocation_confirmed: "apiError.orderAllocationConfirmed",
  order_tracking_missing: "apiError.orderTrackingMissing",
  order_ship_stock_short: "apiError.orderShipStockShort",
  order_create_by_invoice: "apiError.orderCreateByInvoice",
  order_delete_use_cancel: "apiError.orderDeleteUseCancel",
  order_pay_by_invoice: "apiError.orderPayByInvoice",
  order_value_from_invoice: "apiError.orderValueFromInvoice",
  order_use_purchase_confirm: "apiError.orderUsePurchaseConfirm",
  order_shipping_row_fixed: "apiError.orderShippingRowFixed",
  own_inventory_reserved_by_order: "apiError.ownInventoryReservedByOrder",
  own_inventory_used_by_order: "apiError.ownInventoryUsedByOrder",
  paypal_invoice_changed: "apiError.paypalInvoiceChanged",
  paypal_invoice_number_conflict: "apiError.paypalInvoiceNumberConflict",
  paypal_status_unreadable: "apiError.paypalStatusUnreadable",
  paypal_cancel_failed: "apiError.paypalCancelFailed",
  paypal_not_connected_for_cancel: "apiError.paypalNotConnectedForCancel",
  paypal_already_paid: "apiError.paypalAlreadyPaid",
  paypal_status_not_allowed: "apiError.paypalStatusNotAllowed",
  knowledge_normalized_to_required: "apiError.knowledgeNormalizedToRequired",
  knowledge_pattern_required: "apiError.knowledgePatternRequired",
  order_shipping_fee_required: "apiError.orderShippingFeeRequired",
  order_shipping_fee_confirmed: "apiError.orderShippingFeeConfirmed",
  order_payment_not_recorded: "apiError.orderPaymentNotRecorded",
  order_costs_need_invoice: "apiError.orderCostsNeedInvoice",
  order_cost_cannot_be_blank: "apiError.orderCostCannotBeBlank",
  compensation_month_not_closed: "apiError.compensationMonthNotClosed",
  compensation_costs_missing: "apiError.compensationCostsMissing",
  compensation_sales_unassigned: "apiError.compensationSalesUnassigned",
  compensation_nothing_to_pay: "apiError.compensationNothingToPay",
  compensation_user_not_found: "apiError.compensationUserNotFound",
  compensation_order_paid: "apiError.compensationOrderPaid",
  compensation_month_paid: "apiError.compensationMonthPaid",
  compensation_own_only: "apiError.compensationOwnOnly",
  term_not_found: "apiError.termNotFound",
  term_wrong_status: "apiError.termWrongStatus",
  term_changed: "apiError.termChanged",
  term_word_duplicate: "apiError.termWordDuplicate",
  term_words_incomplete: "apiError.termWordsIncomplete",
  term_master_not_found: "apiError.termMasterNotFound",
  term_product_not_shared: "apiError.termProductNotShared",
};

/** detail が表のコードなら文言キー、そうでなければ null */
export function apiErrorReasonKey(detail: unknown): string | null {
  if (typeof detail !== "string") return null;
  return Object.prototype.hasOwnProperty.call(API_ERROR_REASON_KEYS, detail)
    ? API_ERROR_REASON_KEYS[detail]
    : null;
}

/** サーバーの「見つからない」の detail の頭（ADR-1071 便3）。後ろに対象のコードが付く（例 not_found:lead） */
export const NOT_FOUND_PREFIX = "not_found:";

/**
 * 「見つからない」の対象 → 名前の文言キーの対応表（ADR-1071 便3・design §12-5）。
 * 新しい対象を足すときは、この表に 1 行と、ja.json・en.json の apiError.notFoundTarget に名前を足す。
 * 突き合わせの試験は API_ERROR_REASON_KEYS と同じ 2 つ。
 */
export const NOT_FOUND_TARGET_KEYS: Readonly<Record<string, string>> = {
  lead: "apiError.notFoundTarget.lead",
  order: "apiError.notFoundTarget.order",
  company: "apiError.notFoundTarget.company",
  condition: "apiError.notFoundTarget.condition",
  product: "apiError.notFoundTarget.product",
  contact: "apiError.notFoundTarget.contact",
  alias: "apiError.notFoundTarget.alias",
  invoice: "apiError.notFoundTarget.invoice",
  supplier_master: "apiError.notFoundTarget.supplier_master",
  team: "apiError.notFoundTarget.team",
  bot: "apiError.notFoundTarget.bot",
  my_staff_profile: "apiError.notFoundTarget.my_staff_profile",
  calendar_event: "apiError.notFoundTarget.calendar_event",
  quote: "apiError.notFoundTarget.quote",
  order_purchase: "apiError.notFoundTarget.order_purchase",
  payment_fee_setting: "apiError.notFoundTarget.payment_fee_setting",
  product_category: "apiError.notFoundTarget.product_category",
  supplier: "apiError.notFoundTarget.supplier",
  role: "apiError.notFoundTarget.role",
  status: "apiError.notFoundTarget.status",
  unit: "apiError.notFoundTarget.unit",
  order_financial: "apiError.notFoundTarget.order_financial",
  order_shipping: "apiError.notFoundTarget.order_shipping",
  staff: "apiError.notFoundTarget.staff",
  condition_definition: "apiError.notFoundTarget.condition_definition",
  product_format: "apiError.notFoundTarget.product_format",
  quantity_unit: "apiError.notFoundTarget.quantity_unit",
  distribution_target: "apiError.notFoundTarget.distribution_target",
  line_import_job: "apiError.notFoundTarget.line_import_job",
  calendar_owner: "apiError.notFoundTarget.calendar_owner",
  calendar_category: "apiError.notFoundTarget.calendar_category",
  channel_master: "apiError.notFoundTarget.channel_master",
  goal: "apiError.notFoundTarget.goal",
  inventory_offer: "apiError.notFoundTarget.inventory_offer",
  message: "apiError.notFoundTarget.message",
  notice: "apiError.notFoundTarget.notice",
  notification_channel: "apiError.notFoundTarget.notification_channel",
  own_inventory: "apiError.notFoundTarget.own_inventory",
  product_master: "apiError.notFoundTarget.product_master",
  dex_entry: "apiError.notFoundTarget.dex_entry",
  knowledge_rule: "apiError.notFoundTarget.knowledge_rule",
  note_master: "apiError.notFoundTarget.note_master",
  product_kind: "apiError.notFoundTarget.product_kind",
  product_line: "apiError.notFoundTarget.product_line",
  tcg_series: "apiError.notFoundTarget.tcg_series",
  tcg_type: "apiError.notFoundTarget.tcg_type",
  tenant: "apiError.notFoundTarget.tenant",
  weight_class: "apiError.notFoundTarget.weight_class",
  archive_target: "apiError.notFoundTarget.archive_target",
  archive: "apiError.notFoundTarget.archive",
  badge: "apiError.notFoundTarget.badge",
  close_reason: "apiError.notFoundTarget.close_reason",
  deal: "apiError.notFoundTarget.deal",
  message_label: "apiError.notFoundTarget.message_label",
  meta_page: "apiError.notFoundTarget.meta_page",
  role_commission: "apiError.notFoundTarget.role_commission",
  purchase_order: "apiError.notFoundTarget.purchase_order",
  order_item: "apiError.notFoundTarget.order_item",
  order_item_allocation: "apiError.notFoundTarget.order_item_allocation",
  order_item_return: "apiError.notFoundTarget.order_item_return",
  user: "apiError.notFoundTarget.user",
  shift: "apiError.notFoundTarget.shift",
  shipping_zone: "apiError.notFoundTarget.shipping_zone",
  shipping_rate: "apiError.notFoundTarget.shipping_rate",
  staff_join_invite: "apiError.notFoundTarget.staff_join_invite",
  staff_report: "apiError.notFoundTarget.staff_report",
  discord_routing: "apiError.notFoundTarget.discord_routing",
  knowledge_link: "apiError.notFoundTarget.knowledge_link",
  team_member: "apiError.notFoundTarget.team_member",
  payment_method: "apiError.notFoundTarget.payment_method",
};

/**
 * detail が `not_found:<対象>` なら画面の言語の文、そうでなければ null。
 * 表に無い対象は名前なしの文（apiError.notFoundUnknown）。コードの生の値は画面に出さない。
 * detail をそのまま i18n.t に渡さない（":" は i18next の名前空間の区切りのため）。
 */
export function notFoundMessage(detail: unknown): string | null {
  if (typeof detail !== "string" || !detail.startsWith(NOT_FOUND_PREFIX)) return null;
  const target = detail.slice(NOT_FOUND_PREFIX.length);
  if (!Object.prototype.hasOwnProperty.call(NOT_FOUND_TARGET_KEYS, target)) {
    return i18n.t("apiError.notFoundUnknown");
  }
  return i18n.t("apiError.notFound", { target: i18n.t(NOT_FOUND_TARGET_KEYS[target]) });
}

/**
 * detail が辞書で code が文字の時の文。表に無い code・code の無い辞書は null（呼び出し側の今の扱いのまま）。
 * 在庫不足は、商品名・必要な数・残りの数がそろえば数の入った文にする。
 */
function dictReasonMessage(detail: unknown): string | null {
  if (typeof detail !== "object" || detail === null) return null;
  const { code, product_name, required, available } = detail as Record<string, unknown>;
  const key = apiErrorReasonKey(code);
  if (!key) return null;
  if (code === "order_stock_short" && typeof product_name === "string" && typeof required === "number" && typeof available === "number") {
    return i18n.t("apiError.orderStockShortDetail", { product: product_name, required, available });
  }
  return i18n.t(key);
}

/** 共通の理由コード（便2）か「見つからない」（便3）なら画面の言語の文、どちらでもなければ null */
export function apiErrorReasonMessage(detail: unknown): string | null {
  const dict = dictReasonMessage(detail);
  if (dict) return dict;
  const key = apiErrorReasonKey(detail);
  if (key) return i18n.t(key);
  return notFoundMessage(detail);
}
