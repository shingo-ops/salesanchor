from __future__ import annotations

"""
見積もり（quotes / quote_items）用Pydanticスキーマ。

変更履歴:
  2026-04-17: 初版作成（Phase 2）
  2026-04-27: Phase 1-B-2 Step 5d — 旧 customer_id を撤去し、
    company_id / contact_id を必須化（新 B2B モデル唯一の正）
"""

from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field

from app.services.item_sources import MAX_SOURCES_PER_ITEM, ItemSourceInput, ItemSourceResponse


class QuoteStatus(str, Enum):
    draft = "draft"
    sent = "sent"
    approved = "approved"
    rejected = "rejected"
    expired = "expired"


class QuoteItemInput(BaseModel):
    product_id: int | None = Field(default=None, ge=1)
    product_name: str = Field(min_length=1, max_length=255)
    # 海外顧客向け明細: name_en=英語タイトル / condition=状態 / unit=形態
    name_en: str | None = Field(default=None, max_length=255)
    condition: str | None = Field(default=None, max_length=50)
    unit: str | None = Field(default=None, max_length=20)
    quantity: int = Field(ge=1)
    unit_price: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
    weight: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=3)
    bundle_size: int | None = Field(default=None, ge=2, le=2147483647, description="まとめの数（空はまとめ無し）")
    sources: list[ItemSourceInput] = Field(default_factory=list, max_length=MAX_SOURCES_PER_ITEM, description="仕入元の控え")


class QuoteCreate(BaseModel):
    """見積登録リクエスト（Step 5d 以降は company_id + contact_id 必須）"""
    company_id: int = Field(ge=1, description="会社ID")
    contact_id: int = Field(ge=1, description="担当者ID")
    currency: str = Field(default="JPY", max_length=10)
    shipping_fee: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    tax_amount: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    shipping_country: str | None = Field(default=None, max_length=100)
    shipping_carrier: str | None = Field(default=None, max_length=50)
    delivery_info: str | None = Field(default=None, max_length=5000)
    notes: str | None = Field(default=None, max_length=5000)
    internal_note: str | None = Field(default=None, max_length=2000, description="備考（社内用）。お客様の用紙には載せない")
    validity_days: int = Field(default=30, ge=1, le=365)
    items: list[QuoteItemInput] = Field(min_length=1)


class QuoteUpdate(BaseModel):
    currency: str | None = Field(default=None, max_length=10)
    shipping_fee: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    tax_amount: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    shipping_country: str | None = Field(default=None, max_length=100)
    shipping_carrier: str | None = Field(default=None, max_length=50)
    delivery_info: str | None = Field(default=None, max_length=5000)
    notes: str | None = Field(default=None, max_length=5000)
    internal_note: str | None = Field(default=None, max_length=2000, description="備考（社内用）。お客様の用紙には載せない")


class QuoteItemResponse(BaseModel):
    id: int
    product_id: int | None
    product_name: str
    # 海外顧客向け明細: name_en=英語タイトル / condition=状態 / unit=形態
    name_en: str | None = None
    condition: str | None = None
    unit: str | None = None
    quantity: int
    unit_price: Decimal
    weight: Decimal | None
    subtotal: Decimal
    sort_order: int
    bundle_size: int | None = None
    sources: list[ItemSourceResponse] = []

    model_config = {"from_attributes": True}


class QuoteResponse(BaseModel):
    """見積情報レスポンス。

    Note: PR γ (Step 5d) で `contact_id` を必須化したが、対象は tenant_004 のみ
    (migration 035 の precondition で 0 件保証)。後発作成テナント (例: tenant_006
    /tenant_review) には migration 035 が遡及適用されず、demo/seed で
    contact_id IS NULL の行が存在しうる。一覧/詳細レスポンスがそれで 500 に
    ならないよう `int | None` で許容する (作成リクエスト QuoteCreate は引き続き必須)。
    """
    id: int
    quote_code: str | None
    lead_id: int | None
    company_id: int
    contact_id: int | None
    currency: str
    subtotal: Decimal | None
    shipping_fee: Decimal | None
    tax_amount: Decimal | None
    total_amount: Decimal | None
    status: str
    validity_date: date | None
    shipping_country: str | None
    shipping_carrier: str | None
    delivery_info: str | None
    pdf_url: str | None
    notes: str | None
    created_by: int | None
    created_at: datetime
    updated_at: datetime
    # 一覧表示用の表示名（list_quotes が JOIN で埋める。単票取得では None のまま）。
    # 見積履歴で「どの営業担当がどの顧客に出したか」をひと目で分かるようにするため。
    company_name: str | None = None
    contact_name: str | None = None
    created_by_name: str | None = None

    model_config = {"from_attributes": True}


class QuoteNoteResponse(QuoteResponse):
    """社内用の備考つきの見積（詳細と更新の応答だけ。一覧には足さない）。"""
    internal_note: str | None = None


class QuoteDetailResponse(QuoteNoteResponse):
    items: list[QuoteItemResponse] = []
