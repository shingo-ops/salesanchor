"""振込先（銀行・Wise）の入力の決まり（ADR-1061 便2-2c3。design.md §3-4f）。

表の CHECK（tenant_invoice_payment_bank・_wise）と同じ決まりを、保存の前に欄ごとの理由の番号で返す。
理由の番号は画面が t() で文にする（ADR-027。ここに日本語の文を書かない）。DB は使わない。
"""

from __future__ import annotations

import re
from typing import Any

CURRENCY_RE = re.compile(r"[A-Z]{3}")
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+")
EMAIL_MAX = 255

BANK_FIELDS = (
    "account_holder", "bank_name", "bank_branch", "bank_account_type", "bank_account_number",
    "swift_code", "bank_address",
)
WISE_FIELDS = (
    "account_holder", "wise_currency", "wise_email", "iban", "swift_bic", "bank_name",
    "bank_address", "note",
)
_BANK_REQUIRED = ("account_holder", "bank_name", "bank_branch", "bank_account_type", "bank_account_number")
_WISE_REQUIRED = ("account_holder", "wise_currency", "wise_email")
# 履歴に全桁を残さない欄（design.md §3-4f D11）
_MASKED = {"bank": "bank_account_number", "wise": "iban"}


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip() or None
    return value


def _clean_detail(detail: dict[str, Any] | None, fields: tuple[str, ...]) -> dict[str, Any] | None:
    if detail is None:
        return None
    return {key: _clean(detail.get(key)) for key in fields}


def normalize_payment_payload(data: dict[str, Any]) -> dict[str, Any]:
    """前後の空白を取り、空は None にする。通貨は大文字。並び順・使うの既定を入れる。"""
    out = dict(data)
    out["display_name"] = _clean(out.get("display_name"))
    sort_order = out.get("sort_order")
    out["sort_order"] = 0 if sort_order is None else sort_order
    is_active = out.get("is_active")
    out["is_active"] = True if is_active is None else bool(is_active)
    out["bank"] = _clean_detail(out.get("bank"), BANK_FIELDS)
    out["wise"] = _clean_detail(out.get("wise"), WISE_FIELDS)
    wise = out["wise"]
    if wise is not None and wise.get("wise_currency"):
        wise["wise_currency"] = wise["wise_currency"].upper()
    return out


def check_payment_payload(data: dict[str, Any]) -> dict[str, str]:
    """決まりを確かめ、欄 → 理由の番号を返す。空なら決まりどおり（normalize の後に呼ぶ）。"""
    errors: dict[str, str] = {}
    method_type = data.get("method_type")
    bank, wise = data.get("bank"), data.get("wise")
    if not data.get("display_name"):
        errors["display_name"] = "required"
    if (method_type == "bank" and (bank is None or wise is not None)) or (
        method_type == "wise" and (wise is None or bank is not None)
    ):
        errors["method_type"] = "detail_mismatch"
        return errors
    if method_type == "bank":
        for key in _BANK_REQUIRED:
            if not bank.get(key):
                errors[key] = "required"
    elif method_type == "wise":
        for key in _WISE_REQUIRED:
            if not wise.get(key):
                errors[key] = "required"
        currency = wise.get("wise_currency")
        if currency and not CURRENCY_RE.fullmatch(currency):
            errors["wise_currency"] = "currency"
        email = wise.get("wise_email")
        if email and (len(email) > EMAIL_MAX or not EMAIL_RE.fullmatch(email)):
            errors["wise_email"] = "email"
    return errors


def mask_last4(value: str | None) -> str | None:
    """下4桁だけにする（4文字以下ならそのまま。None は None）。"""
    if value is None:
        return None
    return value if len(value) <= 4 else value[-4:]


def audit_payment_values(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """履歴に残す形。返す1行と同じ形で、口座番号と IBAN は下4桁。"""
    if row is None:
        return None
    out = dict(row)
    for kind, key in _MASKED.items():
        detail = out.get(kind)
        if detail is not None:
            out[kind] = {**detail, key: mask_last4(detail.get(key))}
    return out
