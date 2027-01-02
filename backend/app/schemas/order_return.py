"""返品の検品の受け口の型（order-returns 便4a）。設計: docs/handoff/order-returns/design.md §3-1。"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.own_inventory import INT_MAX

Disposition = Literal["as_is", "changed_condition", "discard"]


class OrderReturnLine(BaseModel):
    allocation_id: int = Field(ge=1, le=INT_MAX)
    disposition: Disposition | None = None
    quantity: int | None = Field(default=None, ge=1, le=INT_MAX)
    is_loose: bool | None = None
    restock_condition: str | None = Field(default=None, max_length=50)
    restock_unit: str | None = Field(default=None, max_length=50)  # 空の文字は「単位なし」、null は未選択
    restock_product_id: int | None = Field(default=None, ge=1, le=INT_MAX)
    note: str | None = Field(default=None, max_length=1000)


class OrderReturnsCreate(BaseModel):
    seen_count: int = Field(ge=0)  # 画面を開いた時の、注文の返品の記録の件数（取り消した物も含む）
    lines: list[OrderReturnLine] = Field(min_length=1, max_length=200)


class OrderReturnRecord(BaseModel):
    id: int
    disposition: Disposition
    quantity: int
    is_loose: bool
    restock_condition: str | None = None
    restock_own_inventory_id: int | None = None
    inspected_at: datetime
    voided_at: datetime | None = None
    note: str | None = None


class OrderReturnAllocation(BaseModel):
    allocation_id: int
    order_item_id: int
    product_id: int | None = None
    product_name: str
    condition: str | None = None
    unit: str | None = None
    bundle_size: int | None = None
    quantity: int
    total_pieces: int
    remaining_pieces: int
    unit_cost: int | None = None
    source_kind: str
    supplier_id: int | None = None
    supplier_name: str | None = None
    needs_unit: bool
    needs_product: bool
    returns: list[OrderReturnRecord]


class OrderReturnUnitOption(BaseModel):
    value: str
    label: str


class OrderReturnsResponse(BaseModel):
    order_id: int
    status: str | None = None
    seen_count: int
    condition_options: list[str]
    unit_options: list[OrderReturnUnitOption]
    allocations: list[OrderReturnAllocation]


class OrderReturnPreviewLine(BaseModel):
    allocation_id: int
    disposition: Disposition
    is_loose: bool
    target: Literal["existing", "new", "none"]  # none は「戻さない」
    own_inventory_id: int | None = None
    status: str | None = None  # 今ある行の状態（inactive なら停止中）
    condition: str | None = None
    unit: str | None = None
    bundle_size: int | None = None
    unit_cost: int | None = None
    current_unit_price: Decimal | None = None
    new_unit_price: Decimal | None = None
    add_quantity: int


class OrderReturnsPreviewResponse(BaseModel):
    lines: list[OrderReturnPreviewLine]
