from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

ReservationTiming = Literal["on_issue", "on_payment", "on_purchase", "none"]

HIDEABLE_INVENTORY_COLUMNS = frozenset({"mark", "condition", "quantity", "unitPrice", "supplier", "note", "ship"})
INVENTORY_SORT_FIELDS = frozenset({"name", "category", "mark", "condition", "unit", "offer_type", "quantity", "unit_price", "supplier", "offered_at", "release_date"})


class InventoryCustomCondition(BaseModel):
    id: str = Field(min_length=1, max_length=64, description="条件ID")
    name: str = Field(min_length=1, max_length=80, description="条件名")
    price_min: int | None = Field(default=None, ge=0, description="単価下限")
    price_max: int | None = Field(default=None, ge=0, description="単価上限")
    qty_min: int | None = Field(default=None, ge=0, description="数量下限")
    qty_max: int | None = Field(default=None, ge=0, description="数量上限")
    sort_field: str | None = Field(default=None, max_length=40, description="並び替え列")
    sort_dir: str | None = Field(default=None, pattern="^(asc|desc)$", description="並び順")
    conditions: list[Annotated[str, Field(max_length=40)]] = Field(default_factory=list, max_length=50, description="状態")
    supplier_ids: list[int] = Field(default_factory=list, max_length=200, description="提供者")
    supplier_include_own: bool = Field(default=False, description="提供者に自社在庫を含める")
    collapse_method: Literal["none", "cheapest", "balanced"] = Field(default="none", description="同じ物のまとめ方")
    collapse_price_diff: int = Field(default=0, ge=0, le=10_000_000, description="balanced の値段の差（円以内）")
    collapse_qty_diff: int = Field(default=0, ge=0, le=1_000_000, description="balanced の在庫の差（個以上）")
    collapse_show_own: bool = Field(default=True, description="自社在庫が選ばれなかったときも別の行で出す")
    @model_validator(mode="after")
    def valid(self):
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("name must not be blank")
        if self.price_min is not None and self.price_max is not None and self.price_min > self.price_max:
            raise ValueError("price_min must not exceed price_max")
        if self.qty_min is not None and self.qty_max is not None and self.qty_min > self.qty_max:
            raise ValueError("qty_min must not exceed qty_max")
        if (self.sort_field is None) != (self.sort_dir is None):
            raise ValueError("sort_field and sort_dir must be specified together")
        if self.sort_field is not None and self.sort_field not in INVENTORY_SORT_FIELDS:
            raise ValueError("sort_field is not supported")
        if not any((self.price_min is not None, self.price_max is not None, self.qty_min is not None, self.qty_max is not None, self.sort_field is not None, bool(self.conditions), bool(self.supplier_ids), self.supplier_include_own, self.collapse_method != "none")):
            raise ValueError("at least one filter must be configured")
        return self

class ItemSourceSettings(BaseModel):
    """仕入元名の表示（invoice-order-link D8）。最初は表示。"""

    invoice_show_supplier_names: bool = Field(..., description="見積と請求書の画面で仕入元名を出すか")
    orders_show_supplier_names: bool = Field(..., description="受注管理で仕入元名を出すか")
    reservation_timing: ReservationTiming = Field(..., description="自社在庫を取り置くタイミング")


class ItemSourceSettingsUpdate(BaseModel):
    """送られた項目だけを変える。"""

    invoice_show_supplier_names: bool | None = Field(default=None, description="見積と請求書の画面で仕入元名を出すか")
    orders_show_supplier_names: bool | None = Field(default=None, description="受注管理で仕入元名を出すか")
    reservation_timing: ReservationTiming | None = Field(default=None, description="自社在庫を取り置くタイミング")


class InventorySharedSettings(BaseModel):
    hidden_columns: list[str] = Field(default_factory=list, max_length=7, description="非表示列")
    custom_conditions: list[InventoryCustomCondition] = Field(default_factory=list, max_length=6, description="保存条件")
    @model_validator(mode="after")
    def unique(self):
        if len(set(self.hidden_columns)) != len(self.hidden_columns):
            raise ValueError("hidden columns must be unique")
        if unknown := set(self.hidden_columns) - HIDEABLE_INVENTORY_COLUMNS:
            raise ValueError(f"unsupported hidden columns: {sorted(unknown)}")
        if len({x.id for x in self.custom_conditions}) != len(self.custom_conditions):
            raise ValueError("custom condition IDs must be unique")
        if len({x.name.strip() for x in self.custom_conditions}) != len(self.custom_conditions):
            raise ValueError("custom condition names must be unique")
        return self
