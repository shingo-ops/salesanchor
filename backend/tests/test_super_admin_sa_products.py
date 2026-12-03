"""商材とプランの API の試験（DB を使わない部分。ADR-1061 便2b。design.md §8 A45）。

403・入力の形の 422・機能の型と移行の CHECK の並び・DELETE の道が無いこと。実 PostgreSQL の試験は
test_super_admin_sa_products_pg.py。テストデータはすべて架空。
"""

from __future__ import annotations

import re
from typing import get_args

import pytest

from app.database import get_db
from tests.test_super_admin_viewers import _call, _make_user
from tests.test_super_admin_viewers import override_user as override_user  # noqa: F401  fixture
from tests.test_tcg_work_matching_integration import MIGRATIONS

PRODUCTS = "/api/v1/super-admin/sa-products"
PLANS = "/api/v1/super-admin/sa-plans"
NEW_MIGRATION = "20261112_150000_create_viewer_contract_public_tables.sql"

GOOD_PRODUCT = {"code": "p-1", "name": "test product", "seller_tenant_id": 999, "default_payment_days": 3}
GOOD_PLAN = {
    "code": "plan-1",
    "name": "test plan",
    "billing_type": "one_time",
    "unit_price_jpy": 1000,
    "feature_keys": [],
}

ROUTES = [
    ("GET", PRODUCTS, None),
    ("POST", PRODUCTS, GOOD_PRODUCT),
    ("PUT", f"{PRODUCTS}/1", {"name": "x"}),
    ("POST", f"{PRODUCTS}/1/plans", GOOD_PLAN),
    ("PUT", f"{PLANS}/1", {"name": "x"}),
]


async def _validation_status(method, path, body):
    from app.main import app

    async def _no_db():
        yield None

    app.dependency_overrides[get_db] = _no_db
    return (await _call(method, path, body)).status_code


async def test_non_super_admin_gets_403_on_all_routes(override_user):  # noqa: F811
    override_user(_make_user(is_super_admin=False))
    for method, path, body in ROUTES:
        resp = await _call(method, path, body)
        assert resp.status_code == 403, (method, path)


@pytest.mark.parametrize(
    "path,method,body",
    [
        # 商材の POST
        (PRODUCTS, "POST", {**GOOD_PRODUCT, "code": "A-1"}),
        (PRODUCTS, "POST", {**GOOD_PRODUCT, "code": "-a"}),
        (PRODUCTS, "POST", {**GOOD_PRODUCT, "code": "a" * 51}),
        (PRODUCTS, "POST", {**GOOD_PRODUCT, "name": ""}),
        (PRODUCTS, "POST", {**GOOD_PRODUCT, "name": "   "}),
        (PRODUCTS, "POST", {**GOOD_PRODUCT, "name": "a" * 101}),
        (PRODUCTS, "POST", {**GOOD_PRODUCT, "default_payment_days": 0}),
        (PRODUCTS, "POST", {**GOOD_PRODUCT, "default_payment_days": 91}),
        (PRODUCTS, "POST", {**GOOD_PRODUCT, "extra": 1}),
        # プランの POST
        (f"{PRODUCTS}/1/plans", "POST", {**GOOD_PLAN, "code": "A-1"}),
        (f"{PRODUCTS}/1/plans", "POST", {**GOOD_PLAN, "name": "   "}),
        (f"{PRODUCTS}/1/plans", "POST", {**GOOD_PLAN, "unit_price_jpy": -1}),
        (f"{PRODUCTS}/1/plans", "POST", {**GOOD_PLAN, "unit_price_jpy": 1.5}),
        (f"{PRODUCTS}/1/plans", "POST", {**GOOD_PLAN, "unit_price_jpy": 1_000_000_000_000}),
        (f"{PRODUCTS}/1/plans", "POST", {**GOOD_PLAN, "billing_type": "weekly"}),
        (f"{PRODUCTS}/1/plans", "POST", {**GOOD_PLAN, "feature_keys": ["x"]}),
        (f"{PRODUCTS}/1/plans", "POST", {**GOOD_PLAN, "extra": 1}),
        # 商材の PUT
        (f"{PRODUCTS}/1", "PUT", {"name": ""}),
        (f"{PRODUCTS}/1", "PUT", {"name": None}),
        (f"{PRODUCTS}/1", "PUT", {"default_payment_days": 0}),
        (f"{PRODUCTS}/1", "PUT", {"is_active": None}),
        (f"{PRODUCTS}/1", "PUT", {"extra": 1}),
        # プランの PUT
        (f"{PLANS}/1", "PUT", {"unit_price_jpy": -1}),
        (f"{PLANS}/1", "PUT", {"name": None}),
        (f"{PLANS}/1", "PUT", {"feature_keys": None}),
        (f"{PLANS}/1", "PUT", {"is_active": None}),
        (f"{PLANS}/1", "PUT", {"extra": 1}),
    ],
)
async def test_body_validation_422(override_user, path, method, body):  # noqa: F811
    override_user(_make_user(is_super_admin=True))
    assert await _validation_status(method, path, body) == 422


def test_feature_key_order_matches_migration_check():
    """T3: router の FeatureKey の並びが、移行の CHECK の IN の中の並びと同じ（A45）。"""
    from app.routers.super_admin_sa_products import FeatureKey

    sql = (MIGRATIONS / NEW_MIGRATION).read_text()
    match = re.search(r"ck_sa_plan_features_feature_key\s+CHECK\s*\(\s*feature_key\s+IN\s*\(([^)]*)\)", sql)
    assert match is not None
    in_list = re.findall(r"'([^']+)'", match.group(1))
    assert list(get_args(FeatureKey)) == in_list


def test_no_delete_route_for_sa_products_and_plans():
    """T4: 消す道が無い（A45）。"""
    from app.main import app

    for route in app.routes:
        path = getattr(route, "path", "")
        methods = getattr(route, "methods", None) or set()
        if path.startswith(PRODUCTS) or path.startswith(PLANS):
            assert "DELETE" not in methods, path
