"""
中央 admin（マーケットプレイス Jarvis 運用 admin）マスタ用 Pydantic スキーマ。

spec.md v1.1 F2 (Sprint 2):
  - public.knowledge_rules
  - public.supplier_aliases
  - public.tcg_series_master
  - public.pokemon_dex, public.trainer_dex
  - public.suppliers (拡張)
  - public.supplier_discord_routing

すべて require_super_admin 経由で書込される public schema のマスタ。
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.supplier_rule_usage import RuleUsage
from app.services.tcg_status_values import VALID_EFFECTS, VALID_MATCH_TYPES

# ============================================================================
# knowledge_rules
# ============================================================================

# パーサ実装 + DB CHECK 制約(knowledge_rules_pattern_type_check) と一致させる。
# regex / prefix / substring / exact のみが inventory_parser で実装されている。
# （旧値 suffix / contains は未実装かつ DB 制約違反になるため廃止。部分一致 = substring）
_VALID_PATTERN_TYPES = {"regex", "exact", "prefix", "substring"}


class KnowledgeRuleBase(BaseModel):
    category: str = Field(min_length=1, max_length=50)
    pattern_type: str = Field(min_length=1, max_length=20)
    pattern: str = Field(min_length=1, max_length=500)
    # 変換後が要るかは種類で決まるので、口（resolve_normalized_to）で判定する。
    normalized_to: Optional[str] = Field(default=None, max_length=500)
    priority: int = Field(default=100, ge=0, le=10000)
    language: str = Field(default="ja", min_length=2, max_length=2)
    is_active: bool = True

    @field_validator("pattern_type")
    @classmethod
    def _validate_pattern_type(cls, v: str) -> str:
        if v not in _VALID_PATTERN_TYPES:
            raise ValueError(
                f"pattern_type must be one of {sorted(_VALID_PATTERN_TYPES)}"
            )
        return v


class KnowledgeRuleCreate(KnowledgeRuleBase):
    pass


class KnowledgeRuleUpdate(BaseModel):
    category: Optional[str] = Field(default=None, min_length=1, max_length=50)
    pattern_type: Optional[str] = Field(default=None, max_length=20)
    pattern: Optional[str] = Field(default=None, min_length=1, max_length=500)
    normalized_to: Optional[str] = Field(default=None, max_length=500)
    priority: Optional[int] = Field(default=None, ge=0, le=10000)
    language: Optional[str] = Field(default=None, max_length=2)
    is_active: Optional[bool] = None


# 返事の型は入力の型を継がない。入力の検査を継ぐと、1行のせいで一覧の全部が落ちる。
class KnowledgeRuleResponse(BaseModel):
    category: str
    pattern_type: str
    pattern: str
    normalized_to: Optional[str] = None
    priority: int
    language: str
    is_active: bool
    id: int
    created_by: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class KnowledgeRuleCategoryResponse(BaseModel):
    value: str
    normalized_to_required: bool
    used_in_analysis: bool


# ============================================================================
# supplier_aliases
# ============================================================================


class SupplierAliasBase(BaseModel):
    supplier_id: int
    alias_text: str = Field(min_length=1, max_length=500)
    language: str = Field(default="ja", min_length=2, max_length=2)
    product_id: Optional[int] = None
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    source: Optional[str] = Field(default=None, max_length=50)


class SupplierAliasCreate(SupplierAliasBase):
    pass


class SupplierAliasUpdate(BaseModel):
    supplier_id: Optional[int] = None
    alias_text: Optional[str] = Field(default=None, min_length=1, max_length=500)
    language: Optional[str] = Field(default=None, max_length=2)
    product_id: Optional[int] = None
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    source: Optional[str] = Field(default=None, max_length=50)


class SupplierAliasResponse(SupplierAliasBase):
    id: int
    created_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# tcg_series_master
# ============================================================================

# ADR-083: TCG 種別は public.type_master で管理（固定リスト廃止）。
# tcg_type の値検証は DB 側（type_master）に委ねる。code は安定キーのため不変。


class TcgTypeBase(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name_ja: str = Field(min_length=1, max_length=100)
    name_en: Optional[str] = Field(default=None, max_length=100)
    sort_order: int = Field(default=100, ge=0)
    is_active: bool = True


class TcgTypeCreate(TcgTypeBase):
    # QA 2026-05-31: code はユーザー入力させず内部で自動採番する。
    # 未指定なら backend が 'tcgtype_<連番>' を生成する。
    code: Optional[str] = Field(default=None, max_length=50)


class TcgTypeUpdate(BaseModel):
    # code は不変（既存シリーズが参照するため）。名称・並び順・有効フラグ・大分類のみ更新可。
    name_ja: Optional[str] = Field(default=None, min_length=1, max_length=100)
    name_en: Optional[str] = Field(default=None, max_length=100)
    sort_order: Optional[int] = Field(default=None, ge=0)
    is_active: Optional[bool] = None
    kind_id: Optional[int] = None


class TcgTypeResponse(TcgTypeBase):
    id: int
    kind_id: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class TcgSeriesBase(BaseModel):
    tcg_type: str = Field(min_length=1, max_length=50)
    series_code: str = Field(min_length=1, max_length=50)
    name_ja: str = Field(min_length=1, max_length=255)
    name_en: Optional[str] = Field(default=None, max_length=255)
    release_date: Optional[date] = None
    category: Optional[str] = Field(default=None, max_length=50)


class TcgSeriesCreate(TcgSeriesBase):
    pass


class TcgSeriesUpdate(BaseModel):
    tcg_type: Optional[str] = None
    series_code: Optional[str] = Field(default=None, min_length=1, max_length=50)
    name_ja: Optional[str] = Field(default=None, min_length=1, max_length=255)
    name_en: Optional[str] = Field(default=None, max_length=255)
    release_date: Optional[date] = None
    category: Optional[str] = Field(default=None, max_length=50)


class TcgSeriesResponse(TcgSeriesBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# pokemon_dex / trainer_dex
# ============================================================================


class DexEntryBase(BaseModel):
    dex_number: int = Field(ge=1)
    name_ja: str = Field(min_length=1, max_length=100)
    name_en: Optional[str] = Field(default=None, max_length=100)


class PokemonDexCreate(DexEntryBase):
    generation: Optional[int] = Field(default=None, ge=1, le=20)
    region: Optional[str] = Field(default=None, max_length=50)


class PokemonDexUpdate(BaseModel):
    dex_number: Optional[int] = Field(default=None, ge=1)
    name_ja: Optional[str] = Field(default=None, max_length=100)
    name_en: Optional[str] = Field(default=None, max_length=100)
    generation: Optional[int] = Field(default=None, ge=1, le=20)
    region: Optional[str] = Field(default=None, max_length=50)


class PokemonDexResponse(PokemonDexCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)


class TrainerDexCreate(DexEntryBase):
    era: Optional[str] = Field(default=None, max_length=50)


class TrainerDexUpdate(BaseModel):
    dex_number: Optional[int] = Field(default=None, ge=1)
    name_ja: Optional[str] = Field(default=None, max_length=100)
    name_en: Optional[str] = Field(default=None, max_length=100)
    era: Optional[str] = Field(default=None, max_length=50)


class TrainerDexResponse(TrainerDexCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# PokeAPI 取込 (ADR-084) — ポケモン図鑑のみ
# ============================================================================


class DexImportEntry(BaseModel):
    dex_number: int = Field(ge=1)
    name_ja: str = Field(min_length=1, max_length=100)
    name_en: Optional[str] = Field(default=None, max_length=100)
    generation: Optional[int] = Field(default=None, ge=1, le=20)


class DexImportPreviewResponse(BaseModel):
    source: str = "pokeapi"
    source_count: int  # PokeAPI 側の総数
    db_count: int  # 既存 pokemon_dex 件数
    added: list[DexImportEntry]  # DB に無い新規分
    added_count: int
    truncated: bool = False  # 新規が上限を超えて打ち切ったか


class DexImportApplyRequest(BaseModel):
    entries: list[DexImportEntry] = Field(default_factory=list)


class DexImportApplyResponse(BaseModel):
    inserted_count: int


# ============================================================================
# public.suppliers (拡張: supplier_type / default_language)
# ============================================================================

_VALID_SUPPLIER_TYPES = {"individual", "corporate"}
_VALID_DEFAULT_LANGUAGES = {"ja", "en", "ko", "zh"}


class CentralSupplierBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    supplier_type: str = Field(default="corporate")
    default_language: str = Field(default="ja", min_length=2, max_length=2)
    contact_name: Optional[str] = Field(default=None, max_length=255)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)
    address: Optional[str] = Field(default=None, max_length=5000)
    notes: Optional[str] = Field(default=None, max_length=5000)
    is_active: bool = True
    # ADR-093: LINE名 + 構造化住所
    line_name: Optional[str] = Field(default=None, max_length=255)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    prefecture: Optional[str] = Field(default=None, max_length=50)
    city: Optional[str] = Field(default=None, max_length=100)
    address1: Optional[str] = Field(default=None, max_length=255)
    address2: Optional[str] = Field(default=None, max_length=255)

    @field_validator("supplier_type")
    @classmethod
    def _validate_supplier_type(cls, v: str) -> str:
        if v not in _VALID_SUPPLIER_TYPES:
            raise ValueError(
                f"supplier_type must be one of {sorted(_VALID_SUPPLIER_TYPES)}"
            )
        return v

    @field_validator("default_language")
    @classmethod
    def _validate_default_language(cls, v: str) -> str:
        if v not in _VALID_DEFAULT_LANGUAGES:
            raise ValueError(
                f"default_language must be one of {sorted(_VALID_DEFAULT_LANGUAGES)}"
            )
        return v


class CentralSupplierCreate(CentralSupplierBase):
    pass


class CentralSupplierUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=255)
    supplier_type: Optional[str] = None
    default_language: Optional[str] = Field(default=None, max_length=2)
    contact_name: Optional[str] = Field(default=None, max_length=255)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)
    address: Optional[str] = Field(default=None, max_length=5000)
    notes: Optional[str] = Field(default=None, max_length=5000)
    is_active: Optional[bool] = None
    # ADR-093: LINE名 + 構造化住所
    line_name: Optional[str] = Field(default=None, max_length=255)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    prefecture: Optional[str] = Field(default=None, max_length=50)
    city: Optional[str] = Field(default=None, max_length=100)
    address1: Optional[str] = Field(default=None, max_length=255)
    address2: Optional[str] = Field(default=None, max_length=255)


class CentralSupplierResponse(CentralSupplierBase):
    id: int
    supplier_code: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    # 一覧表示用: 紐付け済み Discord チャンネル ID（list_suppliers のサブクエリで付与）
    discord_channel_id: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# supplier_discord_routing
# ============================================================================


class SupplierDiscordRoutingBase(BaseModel):
    supplier_id: int
    discord_guild_id: str = Field(min_length=1, max_length=64)
    discord_channel_id: str = Field(min_length=1, max_length=64)
    is_active: bool = True


class SupplierDiscordRoutingCreate(SupplierDiscordRoutingBase):
    pass


class SupplierDiscordRoutingUpdate(BaseModel):
    supplier_id: Optional[int] = None
    discord_guild_id: Optional[str] = Field(default=None, max_length=64)
    discord_channel_id: Optional[str] = Field(default=None, max_length=64)
    is_active: Optional[bool] = None


class SupplierDiscordRoutingResponse(SupplierDiscordRoutingBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# tenant_admin: inventory.visibility.* マトリクス UI
# ============================================================================


class RoleVisibilityPermission(BaseModel):
    """1 ロール × inventory.visibility.* 1 キーの割当状態。"""

    role_id: int
    role_name: str
    permission_key: str
    is_granted: bool


class RoleVisibilityMatrixResponse(BaseModel):
    """テナント admin の在庫表示権限マトリクス全体。"""

    visibility_keys: list[str]
    rows: list[RoleVisibilityPermission]


class RoleVisibilityAssign(BaseModel):
    """1 ロールに対する inventory.visibility.* キー集合の上書き。"""

    role_id: int
    visibility_keys: list[str]



# ============================================================================
# supplier extraction rules: 仕入元ごとの抽出ルール (public.suppliers 列)
# ============================================================================


class SupplierExtractionRulesResponse(BaseModel):
    supplier_id: int
    extraction_price_format: Optional[str] = None
    extraction_qty_format: Optional[str] = None
    extraction_order_pattern: Optional[str] = None
    extraction_default_unit: Optional[str] = None
    extraction_notes: Optional[str] = None
    extraction_state_format: Optional[str] = None
    extraction_example_text: Optional[str] = None
    extraction_ship_format: Optional[str] = None
    extraction_layout_rules: Optional[str] = None
    extraction_hard_cases: Optional[str] = None
    latest_raw_text: Optional[str] = None  # source_messages.raw_text の最新1件
    rule_usage: dict[str, RuleUsage] = Field(default_factory=dict)  # 設定ごとの働き。正本は app/services/supplier_rule_usage.py

    model_config = ConfigDict(from_attributes=True)


class SupplierExtractionRulesUpdate(BaseModel):
    extraction_price_format: Optional[str] = Field(default=None, max_length=5000)
    extraction_qty_format: Optional[str] = Field(default=None, max_length=5000)
    extraction_order_pattern: Optional[str] = Field(default=None, max_length=5000)
    extraction_default_unit: Optional[str] = Field(default=None, max_length=100)
    extraction_notes: Optional[str] = Field(default=None, max_length=50000)
    extraction_state_format: Optional[str] = Field(default=None, max_length=5000)
    extraction_example_text: Optional[str] = Field(default=None, max_length=50000)
    extraction_ship_format: Optional[str] = Field(default=None, max_length=5000)
    extraction_layout_rules: Optional[str] = Field(default=None, max_length=50000)
    extraction_hard_cases: Optional[str] = Field(default=None, max_length=50000)


class SupplierExtractionOverviewItem(BaseModel):
    supplier_id: int
    supplier_code: Optional[str] = None
    name: str
    has_extraction_rules: bool
    total_items: int  # 有効な投稿の analysis_results 件数
    unit_ng_count: int  # unit_resolved=false の analysis_results 件数

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# supplier source messages: 仕入元チャンネルの原文メッセージ一覧
# ============================================================================


class SupplierSourceMessage(BaseModel):
    id: UUID
    raw_text: str
    created_at: datetime


class SupplierSourceMessagesResponse(BaseModel):
    messages: list[SupplierSourceMessage]
    total: int


# ============================================================================
# conditions_master: 状態マスタ (public.conditions)
# ============================================================================


class CentralConditionBase(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    canonical: str = Field(min_length=1, max_length=100)
    app_kubun: Optional[str] = None
    is_active: bool = True
    priority: Optional[int] = None
    search_kw: str = ""
    exclude_kw: str = ""
    match_type: str = "KEYWORD"
    effect: str = "OUTPUT"
    condition_def_id: Optional[int] = None
    unit_id: Optional[int] = None
    note: str = ""


class CentralConditionCreate(CentralConditionBase):
    # code は省略可能 — 未指定時はバックエンドが CN<timestamp> を自動生成する
    code: Optional[str] = Field(default=None, max_length=50)


class CentralConditionUpdate(BaseModel):
    code: Optional[str] = Field(default=None, min_length=1, max_length=50)
    canonical: Optional[str] = Field(default=None, min_length=1, max_length=100)
    app_kubun: Optional[str] = None
    is_active: Optional[bool] = None
    priority: Optional[int] = None
    search_kw: Optional[str] = None
    exclude_kw: Optional[str] = None
    match_type: Optional[str] = None
    effect: Optional[str] = None
    condition_def_id: Optional[int] = None
    unit_id: Optional[int] = None
    note: Optional[str] = None


class CentralConditionResponse(CentralConditionBase):
    id: int
    tenant_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# public.units / public.unit_aliases
# ============================================================================


class UnitBase(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    canonical: str = Field(min_length=1, max_length=100)
    kubun: Optional[str] = Field(default=None, max_length=50)
    is_active: bool = True


class UnitCreate(UnitBase):
    pass


class UnitUpdate(BaseModel):
    code: Optional[str] = Field(default=None, min_length=1, max_length=50)
    canonical: Optional[str] = Field(default=None, min_length=1, max_length=100)
    kubun: Optional[str] = Field(default=None, max_length=50)
    is_active: Optional[bool] = None


class UnitResponse(UnitBase):
    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UnitAliasBase(BaseModel):
    unit_id: int
    alias_text: str = Field(min_length=1, max_length=500)
    lang: str = Field(default="ja", min_length=2, max_length=5)


class UnitAliasCreate(UnitAliasBase):
    pass


class UnitAliasResponse(UnitAliasBase):
    id: int
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# tcg_status_master
# ============================================================================

# 値は services/tcg_status_values.py の1か所の定数（読む側の v102_status_context と共有）
_VALID_MATCH_TYPES = VALID_MATCH_TYPES
_VALID_EFFECTS = VALID_EFFECTS


class TcgStatusMasterBase(BaseModel):
    status_id: str = Field(min_length=1, max_length=50)
    canonical: str = Field(min_length=1, max_length=255)
    search_pattern: str = Field(default="", max_length=1000)
    exclude_pattern: str = Field(default="", max_length=1000)
    priority: int = Field(ge=0, le=10000)
    enabled: bool = True
    note: str = Field(default="", max_length=1000)
    match_type: str = Field(min_length=1, max_length=20)
    effect: str = Field(min_length=1, max_length=20)

    @field_validator("match_type")
    @classmethod
    def _validate_match_type(cls, v: str) -> str:
        if v not in _VALID_MATCH_TYPES:
            raise ValueError(f"match_type must be one of {sorted(_VALID_MATCH_TYPES)}")
        return v

    @field_validator("effect")
    @classmethod
    def _validate_effect(cls, v: str) -> str:
        if v not in _VALID_EFFECTS:
            raise ValueError(f"effect must be one of {sorted(_VALID_EFFECTS)}")
        return v


class TcgStatusMasterCreate(TcgStatusMasterBase):
    # status_id is optional — backend auto-generates "ST<NNNN>" if omitted.
    status_id: Optional[str] = Field(default=None, max_length=50)


class TcgStatusMasterUpdate(BaseModel):
    status_id: Optional[str] = Field(default=None, min_length=1, max_length=50)
    canonical: Optional[str] = Field(default=None, min_length=1, max_length=255)
    search_pattern: Optional[str] = Field(default=None, max_length=1000)
    exclude_pattern: Optional[str] = Field(default=None, max_length=1000)
    priority: Optional[int] = Field(default=None, ge=0, le=10000)
    enabled: Optional[bool] = None
    note: Optional[str] = Field(default=None, max_length=1000)
    match_type: Optional[str] = Field(default=None, min_length=1, max_length=20)
    effect: Optional[str] = Field(default=None, min_length=1, max_length=20)


class TcgStatusMasterResponse(TcgStatusMasterBase):
    id: int
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# tcg_note_master
# ============================================================================

# 注記マスタの照合の種類。STATE_LITERAL は備考に加えて状態の欄も読む（design-keyword.md:472）
NOTE_MATCH_TYPES = ("LITERAL", "REGEX", "DEFAULT", "STATE_LITERAL")


class TcgNoteMasterBase(BaseModel):
    label_ja: str
    label_en: str
    enabled: bool = True
    search_keywords: str = ""
    exclude_keywords: str = ""
    category: str = ""
    priority: int
    match_type: str = "LITERAL"
    search_pattern: Optional[str] = None
    label_template: Optional[str] = None
    label_template_en: Optional[str] = None

    @field_validator("match_type")
    @classmethod
    def validate_match_type(cls, v: str) -> str:
        if v not in NOTE_MATCH_TYPES:
            raise ValueError(f"match_type must be one of {list(NOTE_MATCH_TYPES)}")
        return v


class TcgNoteMasterCreate(TcgNoteMasterBase):
    pass


class TcgNoteMasterUpdate(BaseModel):
    label_ja: Optional[str] = None
    label_en: Optional[str] = None
    enabled: Optional[bool] = None
    search_keywords: Optional[str] = None
    exclude_keywords: Optional[str] = None
    category: Optional[str] = None
    priority: Optional[int] = None
    match_type: Optional[str] = None
    search_pattern: Optional[str] = None
    label_template: Optional[str] = None
    label_template_en: Optional[str] = None

    @field_validator("match_type")
    @classmethod
    def validate_match_type(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in NOTE_MATCH_TYPES:
            raise ValueError(f"match_type must be one of {list(NOTE_MATCH_TYPES)}")
        return v


class TcgNoteMasterResponse(TcgNoteMasterBase):
    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# 共用 Knowledge ルール（抽出カテゴリ: block_delimiter / status_keyword）
# ============================================================================

class KnowledgeRuleSimpleResponse(BaseModel):
    """抽出カテゴリ専用の軽量レスポンス（既存 KnowledgeRuleResponse とは独立）"""
    id: int
    category: str
    pattern_type: str
    pattern: str
    normalized_to: Optional[str] = None
    description: Optional[str] = None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class KnowledgeRuleSimpleCreate(BaseModel):
    category: str = Field(max_length=50)
    pattern_type: str = Field(default="exact", max_length=20)
    pattern: str = Field(max_length=500)
    normalized_to: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = Field(default=None, max_length=500)


# ============================================================================
# 仕入元 Knowledge リンク（supplier_knowledge_links）
# ============================================================================

class SupplierKnowledgeLinkResponse(BaseModel):
    id: int
    supplier_id: int
    knowledge_rule_id: int
    category: str
    pattern: str
    normalized_to: Optional[str] = None
    description: Optional[str] = None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class SupplierKnowledgeLinkCreate(BaseModel):
    knowledge_rule_id: int


# ============================================================================
# line_unit_ignore_phrases（単位にしない言い回し）
# ============================================================================


class UnitIgnorePhraseCreate(BaseModel):
    phrase: str = Field(min_length=1, max_length=200, description="単位にしない言い回し（例: ONE PIECE）。重複不可")
    note: Optional[str] = Field(default=None, max_length=500, description="登録理由。省略可")
    is_active: bool = Field(default=True, description="有効フラグ。false の言い回しは解析で使わない")


class UnitIgnorePhraseUpdate(BaseModel):
    phrase: Optional[str] = Field(default=None, min_length=1, max_length=200, description="単位にしない言い回し。指定時のみ更新")
    note: Optional[str] = Field(default=None, max_length=500, description="登録理由。指定時のみ更新")
    is_active: Optional[bool] = Field(default=None, description="有効フラグ。指定時のみ更新")


class UnitIgnorePhraseResponse(BaseModel):
    id: int = Field(description="主キー")
    phrase: str = Field(description="単位にしない言い回し")
    note: Optional[str] = Field(default=None, description="登録理由")
    is_active: bool = Field(description="有効フラグ")
    created_at: datetime = Field(description="作成日時")
    updated_at: datetime = Field(description="最終更新日時")

    model_config = ConfigDict(from_attributes=True)
