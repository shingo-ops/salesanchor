"""請求書・見積・発注書の用紙の日付を日本時間にする試験（docs/handoff/pdf-date-jst/design.md の K1〜K6）。"""

from __future__ import annotations

import io
import re
from pathlib import Path

import pytest

from app.services.invoice_renderer import render_invoice_pdf, render_quote_pdf
from app.services.po_renderer import (
    PODataForRender,
    POItemForRender,
    SupplierInfo,
    TenantProfile,
    render_po_pdf,
)

_SERVICES = Path(__file__).resolve().parents[1] / "app" / "services"
# UTC 2026-12-31 18:00 は、日本時間では 2027-01-01 03:00
_UTC_EVENING = "2026-12-31T18:00:00+00:00"


def _extract_text(pdf_bytes: bytes) -> str:
    try:
        from pdfminer.high_level import extract_text
    except ImportError:
        pytest.skip("pdfminer.six 未インストール (requirements.txt 適用要)")
    return extract_text(io.BytesIO(pdf_bytes))


def _invoice_data() -> dict:
    return {
        "invoice_code": "IN-0001-01",
        "issued_at": _UTC_EVENING,
        "ship_to_snapshot": None,
        "bill_to_snapshot": None,
        "items": [{"name_en": "Item", "quantity": 1, "unit_price": 10.0, "subtotal": 10.0, "hs_code": None}],
        "subtotal": 10.0,
        "shipping_fee": 0.0,
        "tax_amount": 0.0,
        "total_amount": 10.0,
        "currency": "USD",
        "duty_amount": None,
        "fx_rate_snapshot": None,
        "notes": None,
    }


def _quote_data() -> dict:
    return {
        "quote_code": "QT-0001",
        "created_at": _UTC_EVENING,
        "ship_to_snapshot": None,
        "bill_to_snapshot": None,
        "items": [{"name_en": "Item", "quantity": 1, "unit_price": 10.0, "subtotal": 10.0, "hs_code": None}],
        "subtotal": 10.0,
        "shipping_fee": 0.0,
        "tax_amount": 0.0,
        "total_amount": 10.0,
        "currency": "USD",
        "notes": None,
    }


def _po_data() -> PODataForRender:
    return PODataForRender(
        po_id=1,
        po_number="PO-00001",
        total_amount=12000.0,
        notes=None,
        ordered_at=_UTC_EVENING,
        supplier=SupplierInfo(
            id=42,
            name="トレカ大卸 株式会社",
            name_en="TCG Wholesale Co.",
            supplier_type="corporate",
            default_language="ja",
            email="ops@example.com",
        ),
        tenant=TenantProfile(
            company_name="QA テナント株式会社",
            address="東京都渋谷区 X-Y-Z",
            phone="03-1234-5678",
            email="po@qa-tenant.example.com",
            default_language="ja",
        ),
        items=[
            POItemForRender(
                product_id=10,
                standard_name="リザードン eX",
                alias_text="リザ eX SAR",
                quantity=3,
                unit_cost=4000.0,
                subtotal=12000.0,
            ),
        ],
        unregistered_aliases=[],
    )


def test_invoice_pdf_date_is_jst():
    """K1"""
    body = _extract_text(render_invoice_pdf(_invoice_data(), {}))
    assert "Date: 2027-01-01" in body


def test_quote_pdf_date_is_jst():
    """K2"""
    body = _extract_text(render_quote_pdf(_quote_data(), {}))
    assert "Date: 2027-01-01" in body


def test_po_pdf_date_is_jst():
    """K3"""
    body = _extract_text(render_po_pdf(_po_data()))
    assert "2027-01-01" in body
    assert "2026-12-31" not in body


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-12-31T14:59:59+00:00", "2026-12-31"),
        ("2026-12-31T15:00:00+00:00", "2027-01-01"),
    ],
)
def test_jst_date_text_boundary(value: str, expected: str):
    """K4"""
    from app.services.time import jst_date_text

    assert jst_date_text(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # 時差が +09:00 の値は、そのままの日付
        ("2026-12-31T23:30:00+09:00", "2026-12-31"),
        ("2027-01-01T00:30:00+09:00", "2027-01-01"),
        # 時差の無い値は UTC とみなす
        ("2026-12-31T14:59:59", "2026-12-31"),
        ("2026-12-31T15:00:00", "2027-01-01"),
    ],
)
def test_jst_date_text_offset_and_naive(value: str, expected: str):
    """K5"""
    from app.services.time import jst_date_text

    assert jst_date_text(value) == expected


@pytest.mark.parametrize("filename", ["invoice_renderer.py", "po_renderer.py"])
def test_renderers_do_not_slice_timestamp(filename: str):
    """K6"""
    source = (_SERVICES / filename).read_text(encoding="utf-8")
    hits = [line for line in source.splitlines() if re.search(r"_at\[:10\]", line)]
    assert hits == []
