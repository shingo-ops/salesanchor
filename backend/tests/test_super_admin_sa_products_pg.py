"""商材とプランの API の実 PostgreSQL の試験（ADR-1061 便2b。design.md §8 A45・A31）。

CI の使い捨て DB（pg fixture）。書き込みはアプリの役割 salesanchor_app。手元では skip と出てよい（needs_ci_pg）。
テストデータはすべて架空。発行元は会社 999（tests/rls_bootstrap.py が作る）。
"""

from __future__ import annotations

from tests.test_super_admin_viewers import _api
from tests.test_tcg_work_matching_integration import pg as pg  # noqa: F401  fixture
from tests.test_viewer_contract_public_tables_pg import (
    _api_or_error,
    _app_conn_and_url,
    needs_ci_pg,
)
from tests.test_viewer_contract_public_tables_pg import (
    _setup as _base_setup,
)


def _setup(conn, async_url):
    """使い捨て DB でもアプリの役割が会社の表を読めるようにする（本番と同じ。前例 test_line_import_devices_pg.py:40）。"""
    cur = _base_setup(conn, async_url)
    cur.execute("GRANT SELECT ON public.tenants TO salesanchor_app")
    return cur

PRODUCTS = "/api/v1/super-admin/sa-products"
PLANS = "/api/v1/super-admin/sa-plans"
NO_SUCH_TENANT = 123456


def _new_product(url, code="prod-a", **extra):
    body = {"code": code, "name": "test product", "seller_tenant_id": 999, **extra}
    resp = _api(url, "POST", PRODUCTS, body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _new_plan(url, product_id, code="plan-a", **extra):
    body = {
        "code": code,
        "name": "test plan",
        "billing_type": "one_time",
        "unit_price_jpy": 200000,
        "feature_keys": [],
        **extra,
    }
    resp = _api(url, "POST", f"{PRODUCTS}/{product_id}/plans", body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _count(cur, sql, params=()):
    cur.execute(sql, params)
    return cur.fetchone()[0]


def _updated_at(cur, table, row_id):
    cur.execute(f"SELECT updated_at FROM public.{table} WHERE id = %s", (row_id,))
    return cur.fetchone()[0]


def _list(url):
    resp = _api(url, "GET", PRODUCTS)
    assert resp.status_code == 200, resp.text
    return resp.json()


@needs_ci_pg
def test_k1_create_product_and_list(pg):  # noqa: F811
    conn, _, async_url = pg
    cur = _setup(conn, async_url)
    _, url = _app_conn_and_url(conn)
    cur.execute("SELECT tenant_name FROM public.tenants WHERE id = 999")
    seller_name = cur.fetchone()[0]

    created = _new_product(url, default_payment_days=7)
    assert created["code"] == "prod-a"
    assert created["default_payment_days"] == 7
    assert created["is_active"] is True
    assert created["plans"] == []

    data = _list(url)
    assert [p["id"] for p in data["products"]] == [created["id"]]
    assert data["products"][0]["seller_tenant_name"] == seller_name
    assert 999 in [s["id"] for s in data["sellers"]]


@needs_ci_pg
def test_k2_product_code_taken_and_seller_not_found(pg):  # noqa: F811
    conn, _, async_url = pg
    cur = _setup(conn, async_url)
    _, url = _app_conn_and_url(conn)
    assert _count(cur, "SELECT count(*) FROM public.tenants WHERE id = %s", (NO_SUCH_TENANT,)) == 0
    _new_product(url)
    before = _count(cur, "SELECT count(*) FROM public.sa_products")

    resp = _api(url, "POST", PRODUCTS, {"code": "prod-a", "name": "other", "seller_tenant_id": 999})
    assert resp.status_code == 409
    assert resp.json()["detail"] == "sa_product.code_taken"
    resp = _api(url, "POST", PRODUCTS, {"code": "prod-b", "name": "other", "seller_tenant_id": NO_SUCH_TENANT})
    assert resp.status_code == 422
    assert resp.json()["detail"] == "sa_product.seller_not_found"
    assert _count(cur, "SELECT count(*) FROM public.sa_products") == before


@needs_ci_pg
def test_k3_update_product(pg):  # noqa: F811
    conn, _, async_url = pg
    cur = _setup(conn, async_url)
    _, url = _app_conn_and_url(conn)
    product = _new_product(url)
    pid = product["id"]

    resp = _api(url, "PUT", f"{PRODUCTS}/{pid}", {"name": "  renamed  ", "default_payment_days": 10, "is_active": False})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "renamed"
    assert resp.json()["default_payment_days"] == 10
    assert resp.json()["is_active"] is False
    cur.execute("SELECT name, default_payment_days, is_active FROM public.sa_products WHERE id = %s", (pid,))
    assert cur.fetchone() == ("renamed", 10, False)

    # 直せない項目は（値が null でも）422 で行は変わらない
    stamp = _updated_at(cur, "sa_products", pid)
    for body in ({"code": "zzz"}, {"seller_tenant_id": 999}, {"code": None}, {"seller_tenant_id": None}):
        resp = _api(url, "PUT", f"{PRODUCTS}/{pid}", {**body, "name": "should-not-apply"})
        assert resp.status_code == 422, body
        assert resp.json()["detail"] == "sa_product.immutable"
    cur.execute("SELECT code, name FROM public.sa_products WHERE id = %s", (pid,))
    assert cur.fetchone() == ("prod-a", "renamed")
    assert _updated_at(cur, "sa_products", pid) == stamp

    # null は 422 で行は変わらない
    resp = _api(url, "PUT", f"{PRODUCTS}/{pid}", {"name": None})
    assert resp.status_code == 422
    cur.execute("SELECT name FROM public.sa_products WHERE id = %s", (pid,))
    assert cur.fetchone()[0] == "renamed"
    assert _updated_at(cur, "sa_products", pid) == stamp

    # {} は 200 で updated_at だけ進む
    resp = _api(url, "PUT", f"{PRODUCTS}/{pid}", {})
    assert resp.status_code == 200
    assert _updated_at(cur, "sa_products", pid) > stamp

    resp = _api(url, "PUT", f"{PRODUCTS}/999999", {"name": "x"})
    assert resp.status_code == 404
    assert resp.json()["detail"] == "sa_product.not_found"


@needs_ci_pg
def test_k4_create_plan(pg):  # noqa: F811
    conn, _, async_url = pg
    cur = _setup(conn, async_url)
    _, url = _app_conn_and_url(conn)
    pid = _new_product(url)["id"]
    other_pid = _new_product(url, code="prod-b")["id"]

    plan = _new_plan(
        url, pid, code="monthly", billing_type="subscription", billing_interval="month",
        feature_keys=["sheet_distribution", "inventory_view"],
    )
    assert plan["billing_interval"] == "month"
    assert plan["feature_keys"] == ["inventory_view", "sheet_distribution"]
    listed = _list(url)["products"][0]["plans"][0]
    assert listed["feature_keys"] == ["inventory_view", "sheet_distribution"]

    base = {"code": "x", "name": "n", "unit_price_jpy": 1, "feature_keys": []}
    for body in (
        {**base, "billing_type": "one_time", "billing_interval": "month"},
        {**base, "billing_type": "subscription"},
        {**base, "billing_type": "subscription", "billing_interval": None},
    ):
        resp = _api(url, "POST", f"{PRODUCTS}/{pid}/plans", body)
        assert resp.status_code == 422, body
        assert resp.json()["detail"] == "sa_plan.billing_interval_mismatch"

    resp = _api(url, "POST", f"{PRODUCTS}/{pid}/plans",
                {**base, "code": "monthly", "billing_type": "one_time"})
    assert resp.status_code == 409
    assert resp.json()["detail"] == "sa_plan.code_taken"
    # 別の商材なら同じ code が通る
    _new_plan(url, other_pid, code="monthly")

    resp = _api(url, "POST", f"{PRODUCTS}/999999/plans", {**base, "billing_type": "one_time"})
    assert resp.status_code == 404
    assert resp.json()["detail"] == "sa_product.not_found"

    before = _count(cur, "SELECT count(*) FROM public.sa_plans")
    resp = _api(url, "POST", f"{PRODUCTS}/{pid}/plans",
                {**base, "code": "dup", "billing_type": "one_time", "feature_keys": ["inventory_view", "inventory_view"]})
    assert resp.status_code == 422
    assert resp.json()["detail"] == "sa_plan.feature_keys_duplicate"
    assert _count(cur, "SELECT count(*) FROM public.sa_plans") == before


@needs_ci_pg
def test_k5_update_plan(pg):  # noqa: F811
    conn, _, async_url = pg
    cur = _setup(conn, async_url)
    _, url = _app_conn_and_url(conn)
    pid = _new_product(url)["id"]
    plan = _new_plan(url, pid, feature_keys=["inventory_view", "sheet_distribution"])
    plan_id = plan["id"]
    features_sql = "SELECT count(*) FROM public.sa_plan_features WHERE plan_id = %s"

    resp = _api(url, "PUT", f"{PLANS}/{plan_id}", {"name": "renamed", "unit_price_jpy": 5000, "is_active": False})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["name"], resp.json()["unit_price_jpy"], resp.json()["is_active"]) == ("renamed", 5000, False)
    # feature_keys を送らないと機能の行は変わらない
    assert _count(cur, features_sql, (plan_id,)) == 2

    resp = _api(url, "PUT", f"{PLANS}/{plan_id}", {"feature_keys": ["sheet_distribution"]})
    assert resp.status_code == 200
    assert resp.json()["feature_keys"] == ["sheet_distribution"]
    resp = _api(url, "PUT", f"{PLANS}/{plan_id}", {"feature_keys": []})
    assert resp.status_code == 200
    assert _count(cur, features_sql, (plan_id,)) == 0

    cur.execute("SELECT code, billing_type, billing_interval FROM public.sa_plans WHERE id = %s", (plan_id,))
    before_row = cur.fetchone()
    stamp = _updated_at(cur, "sa_plans", plan_id)
    for body in ({"code": "zzz"}, {"billing_type": "subscription"}, {"billing_interval": "year"}, {"code": None}):
        resp = _api(url, "PUT", f"{PLANS}/{plan_id}", {**body, "name": "should-not-apply"})
        assert resp.status_code == 422, body
        assert resp.json()["detail"] == "sa_plan.immutable"
    cur.execute("SELECT code, billing_type, billing_interval FROM public.sa_plans WHERE id = %s", (plan_id,))
    assert cur.fetchone() == before_row
    cur.execute("SELECT name FROM public.sa_plans WHERE id = %s", (plan_id,))
    assert cur.fetchone()[0] == "renamed"
    assert _updated_at(cur, "sa_plans", plan_id) == stamp

    # null は 422 で行も機能の行も変わらない
    _api(url, "PUT", f"{PLANS}/{plan_id}", {"feature_keys": ["inventory_view"]})
    stamp = _updated_at(cur, "sa_plans", plan_id)
    for body in ({"name": None}, {"feature_keys": None}):
        resp = _api(url, "PUT", f"{PLANS}/{plan_id}", body)
        assert resp.status_code == 422, body
    assert _count(cur, features_sql, (plan_id,)) == 1
    assert _updated_at(cur, "sa_plans", plan_id) == stamp

    resp = _api(url, "PUT", f"{PLANS}/{plan_id}", {"feature_keys": ["inventory_view", "inventory_view"]})
    assert resp.status_code == 422
    assert resp.json()["detail"] == "sa_plan.feature_keys_duplicate"
    assert _count(cur, features_sql, (plan_id,)) == 1

    resp = _api(url, "PUT", f"{PLANS}/999999", {"name": "x"})
    assert resp.status_code == 404
    assert resp.json()["detail"] == "sa_plan.not_found"


@needs_ci_pg
def test_k6_inactive_rows_are_listed(pg):  # noqa: F811
    conn, _, async_url = pg
    _setup(conn, async_url)
    _, url = _app_conn_and_url(conn)
    pid = _new_product(url)["id"]
    plan_id = _new_plan(url, pid)["id"]
    assert _api(url, "PUT", f"{PLANS}/{plan_id}", {"is_active": False}).status_code == 200
    assert _api(url, "PUT", f"{PRODUCTS}/{pid}", {"is_active": False}).status_code == 200

    product = _list(url)["products"][0]
    assert product["is_active"] is False
    assert product["plans"][0]["is_active"] is False


@needs_ci_pg
def test_k7_writes_stop_without_operator_flag(pg, monkeypatch):  # noqa: F811
    """A31 の処理の動き: 印が張られないと書けず、行は変わらない。"""
    conn, _, async_url = pg
    cur = _setup(conn, async_url)
    _, url = _app_conn_and_url(conn)
    pid = _new_product(url)["id"]
    plan_id = _new_plan(url, pid, feature_keys=["inventory_view"])["id"]

    async def _no_flag(db):
        return None

    monkeypatch.setattr("app.routers.super_admin_sa_products.set_operator_context", _no_flag)

    status_code, message = _api_or_error(url, "POST", PRODUCTS, {"code": "prod-z", "name": "z", "seller_tenant_id": 999})
    assert status_code == 500
    assert message == "" or "row-level security" in message, message
    assert _count(cur, "SELECT count(*) FROM public.sa_products") == 1

    stamp = _updated_at(cur, "sa_products", pid)
    status_code, message = _api_or_error(url, "PUT", f"{PRODUCTS}/{pid}", {"name": "changed"})
    assert status_code == 500
    assert message == "" or "affected 0 rows" in message, message
    cur.execute("SELECT name FROM public.sa_products WHERE id = %s", (pid,))
    assert cur.fetchone()[0] == "test product"
    assert _updated_at(cur, "sa_products", pid) == stamp

    status_code, message = _api_or_error(url, "POST", f"{PRODUCTS}/{pid}/plans",
                                         {"code": "plan-z", "name": "z", "billing_type": "one_time", "unit_price_jpy": 1})
    assert status_code == 500
    assert _count(cur, "SELECT count(*) FROM public.sa_plans") == 1

    status_code, message = _api_or_error(url, "PUT", f"{PLANS}/{plan_id}", {"name": "changed", "feature_keys": []})
    assert status_code == 500
    cur.execute("SELECT name FROM public.sa_plans WHERE id = %s", (plan_id,))
    assert cur.fetchone()[0] == "test plan"
    assert _count(cur, "SELECT count(*) FROM public.sa_plan_features WHERE plan_id = %s", (plan_id,)) == 1
