"""報酬の受け口（/compensation）の本文と返事の形。"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

CompensationBasis = Literal["sales", "gross"]
CompensationRole = Literal["sales_acquired", "sales_current", "order", "purchase", "ship", "trouble"]
CompensationPayStatus = Literal["paid", "unpaid", "none"]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CompensationRule(_Body):
    fixed: StrictInt = Field(..., ge=0, le=1_000_000_000)
    basis: CompensationBasis
    rate: Decimal = Field(..., ge=0, le=1, decimal_places=6)


class CompensationRates(_Body):
    sales_acquired: CompensationRule
    sales_current: CompensationRule
    order: CompensationRule
    purchase: CompensationRule
    ship: CompensationRule
    trouble: CompensationRule


class CompensationSettingsCreate(_Body):
    rates: CompensationRates
    include_tax_refund: StrictBool


class CompensationPayoutUpdate(_Body):
    month: str = Field(..., pattern=r"^2\d{3}-(0[1-9]|1[0-2])$")
    paid: StrictBool


class CompensationSupplierUpdate(_Body):
    price_excludes_tax: StrictBool
    partial_refund: StrictBool


class CompensationTaxRefundUpdate(_Body):
    receives_tax_refund: StrictBool


class CompensationRoleUpdate(_Body):
    user_id: StrictInt = Field(..., ge=1)


class CompensationRow(BaseModel):
    user_id: int
    name: str
    role_name: str | None
    amount: Decimal
    status: CompensationPayStatus
    paid_at: datetime | None
    paid_by_name: str | None
    blocked_reasons: list[str]


class CompensationPendingOrder(BaseModel):
    order_id: int
    order_number: str
    company_name: str | None
    missing_costs: list[str]


class CompensationUnassignedOrder(BaseModel):
    order_id: int
    order_number: str
    company_name: str | None
    roles: list[CompensationRole]


class CompensationMonthlyResponse(BaseModel):
    month: str
    calculated_at: datetime
    month_closed: bool
    rows: list[CompensationRow]
    pending_orders: list[CompensationPendingOrder]
    unassigned_orders: list[CompensationUnassignedOrder]


class CompensationLine(BaseModel):
    order_id: int
    order_number: str
    company_name: str | None
    role: CompensationRole
    shipped_date: date | None
    basis: CompensationBasis
    basis_amount: Decimal | None
    rate: Decimal
    fixed_amount: Decimal
    amount: Decimal
    editable: bool


class CompensationDetailResponse(BaseModel):
    month: str
    calculated_at: datetime
    month_closed: bool
    row: CompensationRow
    lines: list[CompensationLine]
    pending_orders: list[CompensationPendingOrder]


class CompensationRuleValue(BaseModel):
    fixed: int
    basis: CompensationBasis
    rate: Decimal


class CompensationSettingsVersion(BaseModel):
    id: int
    effective_from: datetime
    rates: dict[str, CompensationRuleValue]
    include_tax_refund: bool
    created_by: int | None
    created_by_name: str | None


class CompensationSupplier(BaseModel):
    supplier_id: int
    name: str
    price_excludes_tax: bool
    partial_refund: bool


class CompensationSettingsResponse(BaseModel):
    saved: bool
    effective_from: datetime | None
    rates: dict[str, CompensationRuleValue]
    include_tax_refund: bool
    history: list[CompensationSettingsVersion]
    suppliers: list[CompensationSupplier]
    receives_tax_refund: bool
    is_owner: bool


class CompensationTaxRefundResponse(BaseModel):
    receives_tax_refund: bool


class CompensationRoleResponse(BaseModel):
    order_id: int
    role: CompensationRole
    user_id: int
