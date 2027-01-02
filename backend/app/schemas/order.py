from __future__ import annotations

"""
注文（orders）テーブル用Pydanticスキーマ。

変更履歴:
  2026-04-17: Phase 2拡張（配送情報、ステータス拡張、invoice_id追加）
  2026-04-27: Phase 1-B-2 Step 5d — 旧 customer_id を撤去し、
    company_id / contact_id を必須化（新 B2B モデル唯一の正）
  2026-05-11: ADR-021 Phase 1 / Sprint 1 — 受注一覧 MVP に伴い
    OrderListResponse / OrderGroupCountsResponse を追加
    （JOIN 結果の company_name / contact_display_name と
     ステータスごとの集計件数を表現するための薄い拡張）
  2026-05-13: ADR-021 J1 fix — OrderStatus enum から `confirmed` を撤去し
    ADR-021 第 1 節の正本 6 値（pending / processing / shipped / delivered /
    returned / cancelled）に揃える。既存 `confirmed` 行は migration 051
    で `pending` に統合される。

    Note: `order_purchase_details.purchase_status='confirmed'`（仕入確定フラグ）
    は **別ドメイン** で本変更の対象外。
"""

from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.order_costs import MAX_YEN
from app.services.item_sources import MAX_SOURCES_PER_ITEM, AllocationInput


class OrderStatus(str, Enum):
    """受注ステータス 6 値（migration 090 で旧値から改名）。

    日本語ラベル対応（フロント側で持つ）:
      awaiting_payment  → 支払い待ち
      sourcing          → 仕入れ中
      awaiting_shipping → 発送待ち
      completed         → 完了
      trouble           → トラブル
      cancelled         → キャンセル
    """
    awaiting_payment = "awaiting_payment"
    sourcing = "sourcing"
    awaiting_shipping = "awaiting_shipping"
    completed = "completed"
    trouble = "trouble"
    cancelled = "cancelled"


class OrderCreate(BaseModel):
    """注文登録リクエスト（D3: company_id 直参照）"""
    company_id: int = Field(ge=1, description="会社ID（必須・D3 の正）")
    contact_id: int | None = Field(default=None, ge=1, description="担当者ID（指定時のみ所属検査）")
    invoice_id: int | None = Field(default=None, ge=1)
    order_number: str = Field(min_length=1, max_length=100)
    total_amount: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    currency: str = Field(default="JPY", max_length=10)
    status: OrderStatus = Field(default=OrderStatus.awaiting_payment)
    shipping_carrier: str | None = Field(default=None, max_length=50)
    shipping_fee: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    shipping_country: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=5000)


class OrderUpdate(BaseModel):
    """備考と送り先の担当に要る項目だけ（D29）。状態・番号・金額などが送られたら422。"""
    model_config = ConfigDict(extra="forbid")
    shipping_carrier: str | None = Field(default=None, max_length=50)
    tracking_number: str | None = Field(default=None, max_length=200)
    shipping_country: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=5000)


class OrderItemCreate(BaseModel):
    product_id: int | None = Field(default=None, ge=1)
    product_name: str = Field(min_length=1, max_length=255)
    name_en: str | None = Field(default=None, max_length=255)
    condition: str | None = Field(default=None, max_length=50)
    unit: str | None = Field(default=None, max_length=20)
    sku: str | None = Field(default=None, max_length=100)
    quantity: int = Field(ge=1)
    unit_price: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
    subtotal: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
    weight: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=3)
    hs_code: str | None = Field(default=None, max_length=20)
    usd_unit_value: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    exchange_rate_usd: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=4)
    sort_order: int = Field(default=0)


class OrderItemResponse(BaseModel):
    id: int
    order_id: int
    product_id: int | None
    product_name: str
    name_en: str | None = None
    condition: str | None = None
    unit: str | None = None
    sku: str | None = None
    quantity: int
    unit_price: Decimal
    subtotal: Decimal
    weight: Decimal | None
    hs_code: str | None = None
    usd_unit_value: Decimal | None = None
    exchange_rate_usd: Decimal | None = None
    sort_order: int
    bundle_size: int | None = None
    invoice_item_id: int | None = None

    model_config = {"from_attributes": True}


class OrderResponse(BaseModel):
    """注文情報レスポンス。

    Note: PR γ (Step 5d) で `contact_id` を必須化したが、対象は tenant_004 のみ
    (migration 035 の precondition で 0 件保証)。`orders.contact_id` は migration 032 で
    nullable に追加され NOT NULL 化されておらず、後発作成テナント (例: tenant_006) には
    demo/seed で contact_id IS NULL の行が存在しうる。一覧/詳細レスポンスがそれで 500 に
    ならないよう `int | None` で許容する (作成リクエスト OrderCreate は引き続き必須)。
    """
    id: int
    company_id: int
    contact_id: int | None
    invoice_id: int | None
    order_number: str
    total_amount: Decimal | None
    currency: str | None
    status: str
    shipping_carrier: str | None
    shipping_fee: Decimal | None
    tracking_number: str | None
    shipped_at: datetime | None
    delivered_at: datetime | None
    shipping_country: str | None
    # 支払済日時（NULL=未払い）。受注ステータスフロー判定の「支払済フラグ」。
    # migration 20260604_050000 で追加。後発テナント未適用に備え None 許容。
    paid_at: datetime | None = None
    notes: str | None
    # 請求書から作った注文は reservation_timing が入る
    invoice_number: str | None = None
    reservation_timing: str | None = None
    trouble_reason: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class OrderListResponse(OrderResponse):
    """注文一覧用レスポンス。

    ADR-021 Sprint 1: GET /orders から returns. JOIN で取得した
    company.name / contact.display_name を一覧表示用に同梱する。
    JOIN 失敗（FK 切れ / 削除済 etc.）の保険として null 許容。

    区切り4（2026-06-04）: 一覧の「発送先」列表示用に
    order_shipping_details.city / country_code を JOIN で同梱する。
    """
    company_name: str | None = None
    contact_display_name: str | None = None
    shipping_city: str | None = None
    shipping_country_code: str | None = None


class OrderPaidStatusUpdate(BaseModel):
    """`PATCH /orders/{id}/paid` 用の最小ボディ。

    paid（true=支払済 / false=未払いに戻す）を受け取り、orders.paid_at を
    NOW() / NULL に切り替える。将来は発注書送付フローと連動予定（現状は手動フラグ）。
    """
    paid: bool = Field(default=True, description="true=支払済にする / false=未払いに戻す")


class OrderAllocationResponse(BaseModel):
    """仕入れ中の割り当て1つ。名前を隠す会社では名前と番号が null。"""
    id: int
    source_kind: str
    supplier_id: int | None
    own_inventory_id: int | None
    source_name: str | None
    quantity: int
    unit_cost: int | None
    subtotal: int | None
    unit: str | None
    bundle_size: int | None
    feed_row_id: str | None
    feed_posted_at: datetime | None
    reserved_qty: int
    shipped_qty: int
    confirmed_at: datetime | None
    short_qty: int


class OrderAllocationItemResponse(BaseModel):
    """商品行ごとの請求・仕入元・払い・見込み利益。"""
    order_item_id: int
    product_id: int | None
    product_name: str
    condition: str | None
    unit: str | None
    bundle_size: int | None
    quantity: int
    unit_price: Decimal
    currency: str
    exchange_rate: Decimal | None
    billed_jpy: int | None
    allocations: list[OrderAllocationResponse]
    cost_jpy: int | None
    profit_jpy: int | None
    allocated_qty: int


class OrderAllocationWarning(BaseModel):
    product_name: str
    short_qty: int


class OrderAllocationsResponse(BaseModel):
    order_id: int
    status: str
    items: list[OrderAllocationItemResponse]
    warnings: list[OrderAllocationWarning] = Field(default_factory=list)
    # 今の仕入れ送料（円）。orders.view_cost が無い人には空
    purchase_shipping: Decimal | None = None


class OrderPurchaseConfirmRequest(BaseModel):
    """仕入れを確定する。仕入れ送料（円）は必須（無ければ0）。"""
    model_config = ConfigDict(extra="forbid")
    purchase_shipping: int = Field(ge=0, le=MAX_YEN)


class OrderAllocationsUpdate(BaseModel):
    """商品行の割り当てを全部入れ替える。残す行は id で送る。"""
    model_config = ConfigDict(extra="forbid")
    allocations: list[AllocationInput] = Field(max_length=MAX_SOURCES_PER_ITEM)


class OrderShipRequest(BaseModel):
    """発送を記録する。追跡番号は、送った時だけ発送情報へ書いてから進む。"""
    model_config = ConfigDict(extra="forbid")
    tracking_number: str | None = Field(default=None, max_length=200)
    # 発送の送料（円）。円に直せる確定送料が無い時は必須
    shipping_fee: int | None = Field(default=None, ge=0, le=MAX_YEN)

    @field_validator("tracking_number")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class OrderTroubleRequest(BaseModel):
    """トラブルにする。理由は、前後の空白・タブ・改行・全角空白を落として1〜1000字。"""
    model_config = ConfigDict(extra="forbid")
    reason: str

    @field_validator("reason")
    @classmethod
    def _trimmed(cls, value: str) -> str:
        value = value.strip()
        if not 1 <= len(value) <= 1000:
            raise ValueError("trouble_reason_length")
        return value


class OrderGroupCountsResponse(BaseModel):
    """ステータスごとの受注件数 + 合計。

    ADR-021 Sprint 1: GET /orders/group-counts から returns.
    `counts` は OrderStatus enum 全値をキーとして含み、件数 0 のステータスも
    0 で返す（フロントエンドのバッジ実装が undefined を気にしなくて済む）。
    `?search=` 指定時はその検索条件下での集計を返す（一覧と件数バッジの連動）。
    """
    counts: dict[str, int]
    total: int
