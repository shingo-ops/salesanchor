"""最高管理者の商材とプランの API（ADR-1061 便2b。design.md §3-4d・§3-4・§8 A45・A31）。

GET  /api/v1/super-admin/sa-products                        商材の一覧（プラン付き）と発行元の選択肢
POST /api/v1/super-admin/sa-products                        商材を足す
PUT  /api/v1/super-admin/sa-products/{product_id}           商材を直す（名前・既定の支払日数・使う/使わない）
POST /api/v1/super-admin/sa-products/{product_id}/plans     プランを足す
PUT  /api/v1/super-admin/sa-plans/{plan_id}                 プランを直す（名前・金額・含む機能・使う/使わない）

決まり:
- DELETE の道は作らない（消さずに「使わない」へ切り替える）。
- code・発行元・請求の種類と間隔は作った後は直せない（送られたら 422 *.immutable）。
- 含む機能の一覧の正本は sa_plan_features.feature_key の CHECK。FeatureKey の並びはその CHECK と同じにする。
- 3表は FORCE RLS。書き込みは app.is_operator='true' のときだけ通る。印は書く処理の中だけ張り、finally で戻す
  （super_admin_tax_rates.py と同じ寿命）。
- 誤りの detail はキーの文字だけ。画面が t() で文にする。
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, get_args

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints, model_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_super_admin, reset_operator_context, set_operator_context
from app.database import get_db

router = APIRouter(tags=["super-admin"])

# 含む機能の型。並びは移行の CHECK（ck_sa_plan_features_feature_key）と同じ。
FeatureKey = Literal["inventory_view", "sheet_distribution"]
_FEATURE_ORDER: tuple[str, ...] = get_args(FeatureKey)

ProductCode = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,49}$", description="英小文字・数字・ハイフン・下線の1〜50字")]
NameStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
PaymentDays = Annotated[int, Field(ge=1, le=90, description="支払日数（1〜90）")]
PriceJpy = Annotated[StrictInt, Field(ge=0, le=999_999_999_999, description="税抜の円（整数）")]

_NULL_NOT_ALLOWED = "null is not allowed"


# ── 返す形 ────────────────────────────────────────────────────


class SaPlanOut(BaseModel):
    id: int
    code: str
    name: str
    billing_type: Literal["one_time", "subscription"]
    billing_interval: Literal["month", "year"] | None = Field(description="one_time のときは null")
    unit_price_jpy: int = Field(description="税抜の円")
    is_active: bool
    feature_keys: list[FeatureKey] = Field(description="含む機能。FeatureKey の並びの順")


class SaProductOut(BaseModel):
    id: int
    code: str
    name: str
    seller_tenant_id: int
    seller_tenant_name: str = Field(description="発行元の会社の名前（public.tenants を読む）")
    default_payment_days: int
    is_active: bool
    plans: list[SaPlanOut]


class SellerOut(BaseModel):
    id: int
    tenant_name: str
    is_active: bool | None = Field(description="列が NULL を許すので null もありうる")


class SaProductListOut(BaseModel):
    products: list[SaProductOut]
    sellers: list[SellerOut] = Field(description="発行元の選択肢（public.tenants）")


# ── 受け取る形 ────────────────────────────────────────────────


def _reject_explicit_null(model: BaseModel, fields: tuple[str, ...]) -> None:
    for name in fields:
        if name in model.model_fields_set and getattr(model, name) is None:
            raise ValueError(f"{name}: {_NULL_NOT_ALLOWED}")


class SaProductCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ProductCode
    name: NameStr
    seller_tenant_id: int
    default_payment_days: PaymentDays = 3


class SaProductUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NameStr | None = None
    default_payment_days: PaymentDays | None = None
    is_active: bool | None = None
    # 直せない項目。送られたら（値が null でも）422 sa_product.immutable
    code: Any = None
    seller_tenant_id: Any = None

    @model_validator(mode="after")
    def _no_null(self) -> SaProductUpdateIn:
        _reject_explicit_null(self, ("name", "default_payment_days", "is_active"))
        return self


class SaPlanCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ProductCode
    name: NameStr
    billing_type: Literal["one_time", "subscription"]
    billing_interval: Literal["month", "year"] | None = None
    unit_price_jpy: PriceJpy
    feature_keys: list[FeatureKey] = Field(default_factory=list)


class SaPlanUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NameStr | None = None
    unit_price_jpy: PriceJpy | None = None
    is_active: bool | None = None
    feature_keys: list[FeatureKey] | None = None
    # 直せない項目。送られたら（値が null でも）422 sa_plan.immutable
    code: Any = None
    billing_type: Any = None
    billing_interval: Any = None

    @model_validator(mode="after")
    def _no_null(self) -> SaPlanUpdateIn:
        _reject_explicit_null(self, ("name", "unit_price_jpy", "is_active", "feature_keys"))
        return self


# ── 共通の読み書き ────────────────────────────────────────────


def _sqlstate(exc: IntegrityError) -> str | None:
    orig = exc.orig
    return getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)


def _sorted_features(keys: list[str]) -> list[str]:
    return sorted(keys, key=_FEATURE_ORDER.index)


async def _fetch_plans(db: AsyncSession, *, product_id: int | None = None, plan_id: int | None = None) -> list[dict[str, Any]]:
    """プランを id の順に返す。SQL は2本（プランと機能）。product_id か plan_id で絞れる。"""
    where = ""
    params: dict[str, Any] = {}
    if product_id is not None:
        where = "WHERE pl.product_id = :product_id"
        params["product_id"] = product_id
    elif plan_id is not None:
        where = "WHERE pl.id = :plan_id"
        params["plan_id"] = plan_id
    plan_rows = (
        await db.execute(
            text(
                "SELECT pl.id, pl.product_id, pl.code, pl.name, pl.billing_type, pl.billing_interval, "
                f"pl.unit_price_jpy, pl.is_active FROM public.sa_plans pl {where} ORDER BY pl.id"
            ),
            params,
        )
    ).mappings().all()
    feature_rows = (
        await db.execute(
            text(
                "SELECT f.plan_id, f.feature_key FROM public.sa_plan_features f "
                f"JOIN public.sa_plans pl ON pl.id = f.plan_id {where}"
            ),
            params,
        )
    ).mappings().all()
    features: dict[int, list[str]] = {}
    for row in feature_rows:
        features.setdefault(row["plan_id"], []).append(row["feature_key"])
    return [{**row, "feature_keys": _sorted_features(features.get(row["id"], []))} for row in plan_rows]


async def _fetch_products(db: AsyncSession, *, product_id: int | None = None) -> list[SaProductOut]:
    """商材を id の順にプラン付きで返す。SQL は3本（商材と会社名の JOIN・プラン・機能）。"""
    where = "WHERE p.id = :product_id" if product_id is not None else ""
    params: dict[str, Any] = {"product_id": product_id} if product_id is not None else {}
    product_rows = (
        await db.execute(
            text(
                "SELECT p.id, p.code, p.name, p.seller_tenant_id, t.tenant_name AS seller_tenant_name, "
                "p.default_payment_days, p.is_active FROM public.sa_products p "
                f"JOIN public.tenants t ON t.id = p.seller_tenant_id {where} ORDER BY p.id"
            ),
            params,
        )
    ).mappings().all()
    plans_by_product: dict[int, list[SaPlanOut]] = {}
    for plan in await _fetch_plans(db, product_id=product_id):
        plans_by_product.setdefault(plan["product_id"], []).append(SaPlanOut(**plan))
    return [SaProductOut(**row, plans=plans_by_product.get(row["id"], [])) for row in product_rows]


async def _fetch_plan(db: AsyncSession, plan_id: int) -> SaPlanOut:
    rows = await _fetch_plans(db, plan_id=plan_id)
    return SaPlanOut(**rows[0])


async def _product_exists(db: AsyncSession, product_id: int) -> bool:
    found = (
        await db.execute(text("SELECT id FROM public.sa_products WHERE id = :id"), {"id": product_id})
    ).scalar_one_or_none()
    return found is not None


async def _insert_features(db: AsyncSession, plan_id: int, feature_keys: list[str]) -> None:
    for key in feature_keys:
        await db.execute(
            text("INSERT INTO public.sa_plan_features (plan_id, feature_key) VALUES (:plan_id, :key)"),
            {"plan_id": plan_id, "key": key},
        )


# ── 口 ────────────────────────────────────────────────────────


@router.get(
    "/super-admin/sa-products",
    response_model=SaProductListOut,
    dependencies=[Depends(require_super_admin)],
)
async def list_sa_products(db: AsyncSession = Depends(get_db)) -> SaProductListOut:
    products = await _fetch_products(db)
    seller_rows = (
        await db.execute(text("SELECT id, tenant_name, is_active FROM public.tenants ORDER BY id"))
    ).mappings().all()
    return SaProductListOut(products=products, sellers=[SellerOut(**row) for row in seller_rows])


@router.post(
    "/super-admin/sa-products",
    response_model=SaProductOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_super_admin)],
)
async def create_sa_product(body: SaProductCreateIn, db: AsyncSession = Depends(get_db)) -> SaProductOut:
    seller = (
        await db.execute(text("SELECT id FROM public.tenants WHERE id = :id"), {"id": body.seller_tenant_id})
    ).scalar_one_or_none()
    if seller is None:
        raise HTTPException(status_code=422, detail="sa_product.seller_not_found")
    try:
        await set_operator_context(db)
        product_id = (
            await db.execute(
                text(
                    "INSERT INTO public.sa_products (code, name, seller_tenant_id, default_payment_days) "
                    "VALUES (:code, :name, :seller_tenant_id, :default_payment_days) RETURNING id"
                ),
                {
                    "code": body.code,
                    "name": body.name,
                    "seller_tenant_id": body.seller_tenant_id,
                    "default_payment_days": body.default_payment_days,
                },
            )
        ).scalar_one()
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if _sqlstate(exc) == "23505":
            raise HTTPException(status_code=409, detail="sa_product.code_taken") from exc
        raise
    except Exception:
        await db.rollback()
        raise
    finally:
        await reset_operator_context(db)
    return (await _fetch_products(db, product_id=product_id))[0]


@router.put(
    "/super-admin/sa-products/{product_id}",
    response_model=SaProductOut,
    dependencies=[Depends(require_super_admin)],
)
async def update_sa_product(product_id: int, body: SaProductUpdateIn, db: AsyncSession = Depends(get_db)) -> SaProductOut:
    if body.model_fields_set & {"code", "seller_tenant_id"}:
        raise HTTPException(status_code=422, detail="sa_product.immutable")
    if not await _product_exists(db, product_id):
        raise HTTPException(status_code=404, detail="sa_product.not_found")
    sets: list[str] = []
    params: dict[str, Any] = {"id": product_id}
    for column in ("name", "default_payment_days", "is_active"):
        if column in body.model_fields_set:
            sets.append(f"{column} = :{column}")
            params[column] = getattr(body, column)
    sets.append("updated_at = now()")
    try:
        await set_operator_context(db)
        updated = (
            await db.execute(text(f"UPDATE public.sa_products SET {', '.join(sets)} WHERE id = :id"), params)
        ).rowcount
        if updated != 1:
            raise RuntimeError(f"sa_products update affected {updated} rows")
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    finally:
        await reset_operator_context(db)
    return (await _fetch_products(db, product_id=product_id))[0]


@router.post(
    "/super-admin/sa-products/{product_id}/plans",
    response_model=SaPlanOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_super_admin)],
)
async def create_sa_plan(product_id: int, body: SaPlanCreateIn, db: AsyncSession = Depends(get_db)) -> SaPlanOut:
    if not await _product_exists(db, product_id):
        raise HTTPException(status_code=404, detail="sa_product.not_found")
    if (body.billing_type == "one_time") != (body.billing_interval is None):
        raise HTTPException(status_code=422, detail="sa_plan.billing_interval_mismatch")
    if len(set(body.feature_keys)) != len(body.feature_keys):
        raise HTTPException(status_code=422, detail="sa_plan.feature_keys_duplicate")
    try:
        await set_operator_context(db)
        plan_id = (
            await db.execute(
                text(
                    "INSERT INTO public.sa_plans (product_id, code, name, billing_type, billing_interval, unit_price_jpy) "
                    "VALUES (:product_id, :code, :name, :billing_type, :billing_interval, :unit_price_jpy) RETURNING id"
                ),
                {
                    "product_id": product_id,
                    "code": body.code,
                    "name": body.name,
                    "billing_type": body.billing_type,
                    "billing_interval": body.billing_interval,
                    "unit_price_jpy": body.unit_price_jpy,
                },
            )
        ).scalar_one()
        await _insert_features(db, plan_id, list(body.feature_keys))
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if _sqlstate(exc) == "23505":
            raise HTTPException(status_code=409, detail="sa_plan.code_taken") from exc
        raise
    except Exception:
        await db.rollback()
        raise
    finally:
        await reset_operator_context(db)
    return await _fetch_plan(db, plan_id)


@router.put(
    "/super-admin/sa-plans/{plan_id}",
    response_model=SaPlanOut,
    dependencies=[Depends(require_super_admin)],
)
async def update_sa_plan(plan_id: int, body: SaPlanUpdateIn, db: AsyncSession = Depends(get_db)) -> SaPlanOut:
    if body.model_fields_set & {"code", "billing_type", "billing_interval"}:
        raise HTTPException(status_code=422, detail="sa_plan.immutable")
    found = (
        await db.execute(text("SELECT id FROM public.sa_plans WHERE id = :id"), {"id": plan_id})
    ).scalar_one_or_none()
    if found is None:
        raise HTTPException(status_code=404, detail="sa_plan.not_found")
    if body.feature_keys is not None and len(set(body.feature_keys)) != len(body.feature_keys):
        raise HTTPException(status_code=422, detail="sa_plan.feature_keys_duplicate")
    sets: list[str] = []
    params: dict[str, Any] = {"id": plan_id}
    for column in ("name", "unit_price_jpy", "is_active"):
        if column in body.model_fields_set:
            sets.append(f"{column} = :{column}")
            params[column] = getattr(body, column)
    sets.append("updated_at = now()")
    try:
        await set_operator_context(db)
        updated = (
            await db.execute(text(f"UPDATE public.sa_plans SET {', '.join(sets)} WHERE id = :id"), params)
        ).rowcount
        if updated != 1:
            raise RuntimeError(f"sa_plans update affected {updated} rows")
        if body.feature_keys is not None:
            await db.execute(text("DELETE FROM public.sa_plan_features WHERE plan_id = :id"), {"id": plan_id})
            await _insert_features(db, plan_id, list(body.feature_keys))
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    finally:
        await reset_operator_context(db)
    return await _fetch_plan(db, plan_id)
