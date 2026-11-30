"""振込先（銀行・Wise）の入力の決まりの単体の試験（ADR-1061 便2-2c3。DB を使わない）。"""

from __future__ import annotations

import pytest

from app.routers.invoice_payment_methods import _is_guard_refusal
from app.services.invoice_payment_method_rules import (
    audit_payment_values,
    check_payment_payload,
    mask_last4,
    normalize_payment_payload,
)

_BANK = {
    "account_holder": "Holder", "bank_name": "Bank", "bank_branch": "Branch",
    "bank_account_type": "Ordinary", "bank_account_number": "1234567", "swift_code": None, "bank_address": None,
}
_WISE = {
    "account_holder": "Holder", "wise_currency": "USD", "wise_email": "w@example.com",
    "iban": None, "swift_bic": None, "bank_name": None, "bank_address": None, "note": None,
}


def _bank(**over):
    bank = {**_BANK, **over.pop("bank", {})}
    return {"region": "domestic", "method_type": "bank", "display_name": "Main", "bank": bank, "wise": None, **over}


def _wise(**over):
    wise = {**_WISE, **over.pop("wise", {})}
    return {"region": "overseas", "method_type": "wise", "display_name": "Wise", "bank": None, "wise": wise, **over}


def _errors(body):
    return check_payment_payload(normalize_payment_payload(body))


def test_valid_bank_and_wise_pass():
    assert _errors(_bank()) == {}
    assert _errors(_wise()) == {}


@pytest.mark.parametrize(
    "key", ["account_holder", "bank_name", "bank_branch", "bank_account_type", "bank_account_number"],
)
def test_bank_required_fields_one_by_one(key):
    assert _errors(_bank(bank={key: "  "})) == {key: "required"}


def test_display_name_required():
    assert _errors(_bank(display_name="  ")) == {"display_name": "required"}


def test_bank_optional_fields_may_be_empty():
    assert _errors(_bank(bank={"swift_code": "", "bank_address": "   "})) == {}


@pytest.mark.parametrize("key", ["account_holder", "wise_currency", "wise_email"])
def test_wise_required_fields_one_by_one(key):
    assert _errors(_wise(wise={key: ""})) == {key: "required"}


def test_wise_currency_is_uppercased_and_checked():
    body = normalize_payment_payload(_wise(wise={"wise_currency": " usd "}))
    assert body["wise"]["wise_currency"] == "USD"
    assert check_payment_payload(body) == {}
    assert _errors(_wise(wise={"wise_currency": "US"})) == {"wise_currency": "currency"}
    assert _errors(_wise(wise={"wise_currency": "USDT"})) == {"wise_currency": "currency"}


def test_wise_email_shape_and_length():
    assert _errors(_wise(wise={"wise_email": "a@b"})) == {}
    for bad in ("ab", "a b@c", "a@" + "b" * 254):
        assert _errors(_wise(wise={"wise_email": bad})) == {"wise_email": "email"}
    assert len("a@" + "b" * 254) == 256


def test_wise_optional_fields_may_be_empty():
    optional = {"iban": "", "swift_bic": " ", "bank_name": "", "bank_address": "", "note": ""}
    assert _errors(_wise(wise=optional)) == {}


def test_detail_mismatch():
    assert _errors(_bank(wise=dict(_WISE))) == {"method_type": "detail_mismatch"}
    body = _bank()
    body["bank"] = None
    assert _errors(body) == {"method_type": "detail_mismatch"}
    assert _errors(_wise(bank=dict(_BANK))) == {"method_type": "detail_mismatch"}
    body = _wise()
    body["wise"] = None
    assert _errors(body) == {"method_type": "detail_mismatch"}


def test_normalize_defaults():
    body = normalize_payment_payload(_bank(sort_order=None, is_active=None))
    assert body["sort_order"] == 0 and body["is_active"] is True


def test_mask_last4():
    assert mask_last4("1234567") == "4567"
    assert mask_last4("123") == "123"
    assert mask_last4("1234") == "1234"
    assert mask_last4(None) is None


def test_audit_values_mask_account_number_and_iban():
    row = {"id": 1, "bank": {**_BANK}, "wise": None}
    assert audit_payment_values(row)["bank"]["bank_account_number"] == "4567"
    assert row["bank"]["bank_account_number"] == "1234567"
    wise = {"id": 2, "bank": None, "wise": {**_WISE, "iban": "GB00IBAN9999"}}
    assert audit_payment_values(wise)["wise"]["iban"] == "9999"
    assert audit_payment_values(None) is None


class _Orig(Exception):
    def __init__(self, **attrs):
        super().__init__("fake")
        for key, value in attrs.items():
            setattr(self, key, value)


class _Wrapper(Exception):
    def __init__(self, orig):
        super().__init__("wrapped")
        self.orig = orig


def test_guard_refusal_reads_sqlstate_and_pgcode_and_cause():
    assert _is_guard_refusal(_Wrapper(_Orig(sqlstate="P0001"))) is True
    assert _is_guard_refusal(_Wrapper(_Orig(pgcode="P0001"))) is True
    assert _is_guard_refusal(_Wrapper(_Orig(sqlstate="23505"))) is False
    cause = _Orig(sqlstate="P0001")
    outer = _Orig()
    outer.__cause__ = cause
    assert _is_guard_refusal(_Wrapper(outer)) is True
    assert _is_guard_refusal(ValueError("no orig")) is False
