"""画面の理由コードの表（frontend/src/lib/apiErrorReason.ts）とサーバーの突き合わせ（ADR-1071 便2・便3）。

サーバーだけを変えた PR でも、表とサーバーの理由コードがずれていないことを確かめる。
画面だけを変えた PR は frontend/src/lib/apiErrorReason.test.ts が同じことを確かめる。
DB・ネットワークは使わない。
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TABLE = REPO / "frontend" / "src" / "lib" / "apiErrorReason.ts"
APP_DIR = REPO / "backend" / "app"

# 便2 の表の行（例 `  no_fields_to_update: "apiError.noFieldsToUpdate",`）
_ROW = re.compile(r'^\s+([a-z0-9_]+): "apiError\.[A-Za-z0-9]+",?$', re.MULTILINE)
# 便3 の表の行（例 `  lead: "apiError.notFoundTarget.lead",`。キーと対象が同じ名前のものだけ）
_TARGET_ROW = re.compile(r'^\s+([a-z0-9_]+): "apiError\.notFoundTarget\.\1",?$', re.MULTILINE)
# サーバーの「見つからない」の detail（例 "not_found:lead"）
_APP_TARGET = re.compile(r'"not_found:([a-z0-9_]+)"')


def _table() -> str:
    return TABLE.read_text(encoding="utf-8")


def _codes() -> list[str]:
    return _ROW.findall(_table())


def _targets() -> list[str]:
    return _TARGET_ROW.findall(_table())


def _app_sources() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(APP_DIR.rglob("*.py")))


def test_table_rows_are_read():
    assert _codes() == [
        "no_fields_to_update",
        "conflict_constraint",
        "role_not_editable_here",
        "role_not_deletable",
        "role_permissions_edit_forbidden",
        "role_permissions_not_editable_here",
        "role_page_keys_not_savable",
        "role_not_assignable",
        "role_super_admin_only",
        "role_not_invitable",
        "shared_role_not_editable",
        "role_has_no_standard",
        # "role_standard.unknown_permission" は点を含むので _ROW に入らない（画面側の突き合わせが確かめる）
        "merge_target_archived",
        "bill_to_country",
        "recurrence_meet_not_allowed",
        "recurrence_not_available",
        "recurrence_after_until",
        "recurrence_scope_not_allowed",
        "recurrence_google_source",
        "recurrence_scope_required",
        "recurrence_occurrence_invalid",
        "recurrence_this_not_allowed",
        "duty_needs_carrier",
        "duty_rule_overlap",
        "shipping_required",
        "fx_rate",
        "tax_rate",
        "payment_method",
        "payment_method_stale",
        "contact_company_mismatch",
        "invoice_not_draft",
        "payment_fee",
        "invalid_team_ids",
        "invalid_team",
        "existing_customer_is_automatic",
        "already_existing_customer",
        # "duplicate:own_inventory" は引用符つきの行なので _ROW に入らない（画面側の突き合わせが確かめる）
        "own_inventory_reserved",
        "own_inventory_qty_changed",
        "own_inventory_qty_below_reserved",
        "own_inventory_condition_unknown",
        "own_inventory_csv_not_csv",
        "own_inventory_csv_empty",
        "own_inventory_csv_too_large",
        "own_inventory_csv_not_utf8",
        "own_inventory_csv_changed",
        "own_inventory_csv_has_errors",
        "own_inventory_unit_unknown",
        "unit_unknown",
        "bundle_size_invalid",
        "unit_column_required",
        "item_source_row_gone",
        "item_source_not_allowed",
        "item_source_unit_mismatch",
        "item_source_quantity_over",
        "item_source_total_over",
        "item_source_duplicate",
        "item_price_required",
        "quote_already_invoiced",
        "archive_not_supported",
        "archive_parent_missing",
        "own_inventory_in_use",
        "supplier_names_hidden",
        "order_status_changed",
        "order_status_not_allowed",
        "order_return_stale",
        "order_return_already_voided",
        "order_return_empty",
        "order_return_quantity_required",
        "order_return_loose_required",
        "order_return_over",
        "order_return_condition_invalid",
        "order_return_unit_required",
        "order_return_product_required",
        "order_return_void_short",
        "order_already_exists",
        "order_item_count_mismatch",
        "order_stock_short",
        "order_allocation_qty_mismatch",
        "order_allocation_cost_missing",
        "order_allocation_confirmed",
        "order_tracking_missing",
        "order_ship_stock_short",
        "order_create_by_invoice",
        "order_delete_use_cancel",
        "order_pay_by_invoice",
        "order_value_from_invoice",
        "order_use_purchase_confirm",
        "order_shipping_row_fixed",
        "own_inventory_reserved_by_order",
        "own_inventory_used_by_order",
        "paypal_invoice_changed",
        "paypal_invoice_number_conflict",
        "paypal_status_unreadable",
        "paypal_cancel_failed",
        "paypal_not_connected_for_cancel",
        "paypal_already_paid",
        "paypal_status_not_allowed",
        "knowledge_normalized_to_required",
        "knowledge_pattern_required",
        "order_shipping_fee_required",
        "order_shipping_fee_confirmed",
        "order_payment_not_recorded",
        "order_costs_need_invoice",
        "order_cost_cannot_be_blank",
        "compensation_month_not_closed",
        "compensation_costs_missing",
        "compensation_sales_unassigned",
        "compensation_nothing_to_pay",
        "compensation_user_not_found",
        "compensation_order_paid",
        "compensation_month_paid",
        "compensation_own_only",
        "term_not_found",
        "term_wrong_status",
        "term_changed",
        "term_word_duplicate",
        "term_words_incomplete",
        "term_master_not_found",
        "term_product_not_shared",
    ]


def test_table_codes_are_used_in_app():
    sources = _app_sources()
    missing = [c for c in _codes() if f'"{c}"' not in sources]
    assert not missing, "表のコードがサーバーで使われていない: " + ", ".join(missing)


def test_not_found_table_rows_are_read():
    targets = _targets()
    assert len(targets) == 70
    assert len(set(targets)) == 70


def test_not_found_targets_match_app():
    used = set(_APP_TARGET.findall(_app_sources()))
    table = set(_targets())
    assert not used - table, "サーバーの not_found の対象が画面の表に無い: " + ", ".join(sorted(used - table))
    assert not table - used, "画面の表の対象がサーバーで使われていない: " + ", ".join(sorted(table - used))
