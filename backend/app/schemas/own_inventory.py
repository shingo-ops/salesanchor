from __future__ import annotations

"""
自社在庫（own_inventory）用 Pydantic スキーマ。

ADR SA-04/05: A在庫（テナント専用）の CRUD + 2段階引当 API スキーマ。

変更履歴:
  2026-06-04: 初版作成（SA-Foundation PR#6）
  2026-12-23: 商品名つきの応答・在庫数の置き換え・CSV 取り込みの応答を追加（own-inventory-menu 便1）
  2026-12-24: 在庫数の PATCH に開いた時の在庫数を必須化（own-inventory-stale-edit 便1）
  2026-12-28: 単位とセットの数を追加（inventory-collapse-same-item 便1）
"""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

_STATUS_VALUES = Literal["active", "inactive", "sold_out"]

# 列の型の範囲（int4 / NUMERIC(15,2)）
INT_MAX = 2_147_483_647
PRICE_MAX = Decimal("9999999999999.99")

# PATCH で明示の null を受けない項目
_NOT_NULLABLE = ("physical_qty", "condition", "status")


def _blank_to_none(value: object) -> object:
    """単位の "" と空白だけは「単位なし」（NULL）にする。索引は NULL と "" を別の値と数えるため。"""
    return None if isinstance(value, str) and not value.strip() else value


class OwnInventoryCreate(BaseModel):
    product_id: int = Field(ge=1, le=INT_MAX, description="商品マスタの id")
    physical_qty: int = Field(default=0, ge=0, le=INT_MAX, description="在庫数")
    reserved_qty: int = Field(default=0, ge=0, le=INT_MAX, description="引当済み数")
    unit_price: Decimal | None = Field(default=None, ge=0, le=PRICE_MAX, description="単価")
    condition: str = Field(min_length=1, max_length=50, description="状態の名前（状態マスタの canonical）")
    status: _STATUS_VALUES = Field(default="active", description="販売の状態")
    note_ja: str | None = Field(default=None, max_length=5000, description="メモ（日本語）")
    note_en: str | None = Field(default=None, max_length=5000, description="メモ（英語）")
    antique_ledger_id: int | None = Field(default=None, description="古物台帳の id")
    unit: str | None = Field(default=None, max_length=50, description="単位の名前（単位マスタの canonical。空は単位なし）")
    bundle_size: int | None = Field(default=None, ge=2, le=INT_MAX, description="セットの数（空は1つ売り）")

    _unit_blank = field_validator("unit", mode="before")(_blank_to_none)


class OwnInventoryUpdate(BaseModel):
    physical_qty: int | None = Field(default=None, ge=0, le=INT_MAX, description="在庫数（置き換え）")
    expected_physical_qty: int | None = Field(
        default=None, ge=0, le=INT_MAX, description="開いた時の在庫数（在庫数を直すときは必須）"
    )
    unit_price: Decimal | None = Field(default=None, ge=0, le=PRICE_MAX, description="単価")
    condition: str | None = Field(default=None, min_length=1, max_length=50, description="状態の名前")
    status: _STATUS_VALUES | None = Field(default=None, description="販売の状態")
    note_ja: str | None = Field(default=None, max_length=5000, description="メモ（日本語）")
    note_en: str | None = Field(default=None, max_length=5000, description="メモ（英語）")
    antique_ledger_id: int | None = Field(default=None, description="古物台帳の id")
    unit: str | None = Field(default=None, max_length=50, description="単位の名前（null は単位なし）")
    bundle_size: int | None = Field(default=None, ge=2, le=INT_MAX, description="セットの数（null は1つ売り）")

    _unit_blank = field_validator("unit", mode="before")(_blank_to_none)

    @model_validator(mode="after")
    def _reject_explicit_null(self) -> "OwnInventoryUpdate":
        for name in _NOT_NULLABLE:
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} は null にできません")
        if "physical_qty" in self.model_fields_set and self.expected_physical_qty is None:
            raise ValueError("在庫数を直すときは expected_physical_qty が必要です")
        return self


class OwnInventoryResponse(BaseModel):
    id: int = Field(description="自社在庫の id")
    tenant_id: int = Field(description="会社の id")
    product_id: int = Field(description="商品マスタの id")
    product_code: str | None = Field(default=None, description="商品番号")
    product_name_ja: str | None = Field(default=None, description="商品名")
    product_name_en: str | None = Field(default=None, description="商品の英語名")
    physical_qty: int = Field(description="在庫数")
    reserved_qty: int = Field(description="引当済み数")
    available_qty: int | None = Field(description="売れる数（在庫数 - 引当済み数）")
    unit_price: Decimal | None = Field(description="単価")
    condition: str | None = Field(description="状態の名前")
    status: str = Field(description="販売の状態")
    note_ja: str | None = Field(description="メモ（日本語）")
    note_en: str | None = Field(description="メモ（英語）")
    antique_ledger_id: int | None = Field(description="古物台帳の id")
    created_at: datetime = Field(description="登録日時")
    updated_at: datetime = Field(description="更新日時")
    unit: str | None = Field(description="単位の名前")
    bundle_size: int | None = Field(description="セットの数（null は1つ売り）")
    order_reserved_qty: int = Field(default=0, description="引当済みのうち、注文が取り置いている数")
    manual_reserved_qty: int = Field(default=0, description="引当済みのうち、手での数")

    model_config = {"from_attributes": True}


class OwnInventoryUnitOption(BaseModel):
    value: str = Field(description="単位の名前（保存する値）")
    label: str = Field(description="画面に出す呼び名")


class OwnInventoryImportError(BaseModel):
    row: int = Field(description="表計算の行番号（見出しが1）")
    code: str = Field(description="誤りのコード")
    column: str = Field(description="列の名前")
    value: str = Field(description="誤りの値（50文字まで）")


class OwnInventoryImportPreview(BaseModel):
    digest: str = Field(description="ファイルの指紋")
    total: int = Field(description="データの行数（空の行を除く）")
    inserts: int = Field(description="追加する行数")
    updates: int = Field(description="更新する行数")
    unchanged: int = Field(description="変わらない行数")
    errors: list[OwnInventoryImportError] = Field(description="誤りの一覧")


class OwnInventoryImportResult(BaseModel):
    inserted: int = Field(description="追加した行数")
    updated: int = Field(description="更新した行数")
    unchanged: int = Field(description="変わらなかった行数")


class QtyRequest(BaseModel):
    qty: int = Field(ge=1, description="操作対象の数量（1以上）")
