# ruff: noqa: F811
"""在庫表と同じ行を出す候補（invoice-order-link 便1-API）の PostgreSQL 試験。値はすべて架空。

使い捨て DB（LINE 解析の表つき）に、本物の移行と tenant.py で会社の部屋 tenant_961 / tenant_962 を作る。
受け口は本物の DB に HTTP で呼ぶ。使い捨て DB は試験ごとに作って消すので、共有 DB の行は消さない。
"""
from __future__ import annotations

import asyncio
import os
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import Depends
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.dependencies import get_current_tenant, get_current_user, set_tenant_context
from app.database import get_db
from app.services.tenant import create_tenant_schema
from tests.rls_bootstrap import (
    _MIGRATIONS_DIR,
    _PG_AFTER_TENANTS_MIGRATIONS,
    _apply_migration,
    _apply_migration_on_conn,
    _ensure_public_users,
    bootstrap_inventory_aggregation_rules,
    bootstrap_shared_roles,
    provision_packagings_sync,
)
from tests.seed_data import customer_statuses_seed_sql
from tests.test_inventory_distribution_rows_pg import _add_job, _add_row, _set_supplier, prepare_ids
from tests.test_line_analysis_v102_pg import patch_v102, write_v102
from tests.test_tcg_work_matching_integration import (
    SCHEMA,
    close_pg,
    connect_database,
    create_database,
    disposable_server,
    drop_database,
    open_pg,
    patch_pg,
    seed_products,
    write_pg,
)

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

TID = 961
OTHER = 962
USER_ID = 999
# 請求書・設定の受け口が読む public の表（本番と同じ移行を順に流す）
_PUBLIC_MIGRATIONS = (
    "070_add_spreadsheet_phase.sql",
    "20260604_050000_add_tenant_policy_columns.sql",
    "20260610_071110_add_paypal_config.sql",
    "20260628_170000_add_app_fx_rates.sql",
    "20261003_100000_create_app_fx_rate_history.sql",
    "20261002_160000_create_payment_fee_settings.sql",
    "20261229_100000_add_quote_invoice_item_sources.sql",
    "20261229_110000_add_order_item_allocations.sql",
    "20261229_120000_add_orders_trouble_reason.sql",
    "20270102_210000_add_order_item_returns_inspection.sql",
)
SALES_PERMS = frozenset({
    "products.view", "quotes.view", "quotes.create", "quotes.update", "quotes.approve", "quotes.delete",
    "invoices.view", "invoices.create",
})
ADMIN_PERMS = SALES_PERMS | {
    "invoices.update", "invoices.void", "inventory.settings.manage", "archive.view", "archive.manage",
    "products.update", "products.delete", "orders.view",
}


def _sql(env, statement: str, params: tuple = ()) -> list[tuple]:
    with env.pg[0].cursor() as cur:
        cur.execute(statement, params)
        return cur.fetchall() if cur.description else []


def _scalar(env, statement: str, params: tuple = ()):
    return _sql(env, statement, params)[0][0]


def _company(env, tenant_id: int) -> tuple[int, int]:
    s = f"tenant_{tenant_id}"
    key = uuid.uuid4().hex[:8]
    lead = _scalar(env, f"INSERT INTO {s}.leads (tenant_id, customer_name) VALUES (%s,'架空') RETURNING id", (tenant_id,))
    company = _scalar(
        env, f"INSERT INTO {s}.companies (tenant_id, company_code, lead_id, name) VALUES (%s,%s,%s,'架空商店') RETURNING id",
        (tenant_id, f"C-{key}", lead),
    )
    contact = _scalar(
        env,
        f"INSERT INTO {s}.contacts (tenant_id, company_id, contact_code, display_name) VALUES (%s,%s,%s,'架空担当') RETURNING id",
        (tenant_id, company, f"CT-{key}"),
    )
    _sql(env, f"INSERT INTO {s}.company_addresses (company_id, address_type, country_code, is_default) "
              "VALUES (%s,'billing','JP',TRUE)", (company,))
    return company, contact


def _prepare_world(pg, ids) -> tuple[int, int]:
    """world の準備のうち、DB に書く部分。会社と担当者の番号を返す。"""

    async def _prepare():
        engine = create_async_engine(pg[2])
        try:
            # LINE 解析の使い捨て DB の public 表は列が少ないので、全部の移行は流し直さず、
            # 会社の部屋が指す表だけを移行で作り、部屋は tenant.py で作る
            async with engine.begin() as conn:
                await _ensure_public_users(conn)
                raw = await conn.get_raw_connection()
                for name in ("002_add_permissions_master.sql", *_PG_AFTER_TENANTS_MIGRATIONS):
                    sql = (_MIGRATIONS_DIR / name).read_text("utf-8").replace("BEGIN;", "").replace("COMMIT;", "")
                    await raw.driver_connection.execute(sql)
                await conn.execute(text("SELECT set_config('app.is_operator', 'true', true)"))
                await conn.exec_driver_sql(customer_statuses_seed_sql())
                await conn.execute(text("SELECT set_config('app.is_operator', '', true)"))
                for name in _PUBLIC_MIGRATIONS[:-4]:
                    await _apply_migration_on_conn(conn, name)
                for tenant_id in (TID, OTHER):
                    await conn.execute(
                        text("INSERT INTO public.tenants (id, tenant_code, tenant_name, company_name) "
                             "VALUES (:id, :code, :code, :code) ON CONFLICT (id) DO NOTHING"),
                        {"id": tenant_id, "code": f"tenant_{tenant_id}"},
                    )
                    await create_tenant_schema(conn, tenant_id, admin_db=conn)
            for name in _PUBLIC_MIGRATIONS[-4:]:
                await _apply_migration(engine, name)
            await bootstrap_inventory_aggregation_rules(engine)
            # 全社共通のロールの表と標準の行（ADR-1104）
            await bootstrap_shared_roles(engine)
        finally:
            await engine.dispose()

    asyncio.run(_prepare())
    with pg[0].cursor() as cur:
        provision_packagings_sync(cur)
    env = SimpleNamespace(pg=pg, ids=ids)
    for tenant_id in (TID, OTHER):
        _sql(env, "INSERT INTO public.tenant_settings (tenant_id) VALUES (%s) ON CONFLICT DO NOTHING", (tenant_id,))
    _sql(env, "UPDATE public.products SET release_date = '2026-01-01' WHERE id = %s", (ids.p1,))
    _sql(env, "UPDATE public.products SET release_date = '2026-03-01' WHERE id = %s", (ids.p2,))
    _sql(env, "INSERT INTO public.tax_rates (rate_percent, effective_from) VALUES (10, DATE '2020-01-01') "
              "ON CONFLICT DO NOTHING")
    return _company(env, TID)


@pytest.fixture(scope="module")
def world_template():
    """world のひな形 DB を、このファイル（module）ごとに1回だけ準備する。

    準備が終わったら接続は全部閉じる（接続があると CREATE DATABASE ... TEMPLATE が断られる）。
    """
    url = disposable_server()
    name = create_database(url)
    try:
        opened = open_pg(url, name)
        try:
            with pytest.MonkeyPatch.context() as mp:
                write_pg(opened)
                patch_pg(mp)
                masters, unit_id = write_v102(opened)
                patch_v102(mp, masters, unit_id)
                seed_products(opened[0])
                ids = prepare_ids(opened)
                company, contact = _prepare_world(opened, ids)
        finally:
            close_pg(opened)
        yield SimpleNamespace(name=name, masters=masters, unit_id=unit_id, ids=ids, company=company, contact=contact)
    finally:
        drop_database(url, name)


@pytest.fixture
def world(world_template, monkeypatch):
    """ひな形の複製を試験ごとに1つ作って渡し、終わりに消す。"""
    url = disposable_server()
    name = create_database(url, template=world_template.name)
    try:
        opened = open_pg(url, name)
        try:
            patch_pg(monkeypatch)
            patch_v102(monkeypatch, world_template.masters, world_template.unit_id)
            yield SimpleNamespace(pg=opened, ids=SimpleNamespace(**vars(world_template.ids)),
                                  company=world_template.company, contact=world_template.contact)
        finally:
            close_pg(opened)
    finally:
        drop_database(url, name)


def _add_to_empty_own_inventory(env) -> None:
    count = f"SELECT count(*) FROM tenant_{TID}.own_inventory"
    assert _scalar(env, count) == 0
    own(env, env.ids.p1)
    assert _scalar(env, count) == 1


# world の複製: 2本のどちらが先でも、始めは0件
def test_t_a_copy_starts_empty_first(world):
    _add_to_empty_own_inventory(world)


def test_t_a_copy_starts_empty_second(world):
    _add_to_empty_own_inventory(world)


def _room_tables(connection) -> list[tuple]:
    """会社の部屋ごとの (部屋, 表の数, RLS が付いた表の数)。"""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT n.nspname, count(*), count(*) FILTER (WHERE c.relrowsecurity) FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.relkind IN ('r', 'p') AND n.nspname IN (%s, %s) "
            "GROUP BY n.nspname ORDER BY n.nspname",
            (f"tenant_{TID}", f"tenant_{OTHER}"),
        )
        return cur.fetchall()


def _database_level_settings(connection) -> tuple:
    """DB 単位の許可（datacl）と設定の数。どちらも複製されない。"""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT d.datacl, (SELECT count(*) FROM pg_db_role_setting s WHERE s.setdatabase = d.oid) "
            "FROM pg_database d WHERE d.datname = current_database()"
        )
        return cur.fetchone()


def test_t_b_copy_keeps_the_tables_and_rls_of_the_template(world, world_template):
    template = connect_database(disposable_server(), world_template.name)
    try:
        expected, settings = _room_tables(template), _database_level_settings(template)
    finally:
        template.close()
    assert [row[0] for row in expected] == [f"tenant_{TID}", f"tenant_{OTHER}"]
    assert all(tables > 0 and protected > 0 for _room, tables, protected in expected), expected
    assert _room_tables(world.pg[0]) == expected
    # ひな形に DB 単位の許可・設定があれば、複製にも付ける直しが要る
    assert settings == (None, 0)


def own(env, product_id: int, *, condition: str = "Sealed box", physical: int = 10, price: int | None = 700,
        status: str = "active", tenant_id: int = TID, unit: str | None = None, bundle: int | None = None) -> int:
    return _scalar(
        env,
        f"INSERT INTO tenant_{tenant_id}.own_inventory "
        "(tenant_id, product_id, physical_qty, unit_price, condition, status, unit, bundle_size) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (tenant_id, product_id, physical, price, condition, status, unit, bundle),
    )


def feed(env, product_id: int, *, supplier: str | None = "甲提供者", supplier_id: int | None = None, price: int = 1000,
         qty: int | None = 5, note: str | None = None, condition: str = "Sealed box", unit: str = "Box",
         bundle: int | None = None, hours_ago: float = 1) -> SimpleNamespace:
    """仕入元の投稿を1行作る。行の番号と仕入元の番号を返す。"""
    job = _add_job(env.pg, hours_ago)
    if supplier_id is None:
        supplier_id = _set_supplier(env.pg, job, supplier)
    else:
        _sql(env, f"UPDATE {SCHEMA}.source_messages SET supplier_channel_id = "
                  f"(SELECT id FROM {SCHEMA}.supplier_channels WHERE supplier_id = %s LIMIT 1) "
                  f"WHERE id = (SELECT source_message_id FROM {SCHEMA}.extraction_jobs WHERE id = %s)",
             (supplier_id, job))
    condition_id = env.ids.box if condition == "Sealed box" else env.ids.case
    row_id = _add_row(env.pg, job, product_id, condition_id, canonical=condition, unit=unit, price=price, qty=qty,
                      note=note)
    if bundle is not None:
        _sql(env, f"UPDATE {SCHEMA}.analysis_results SET bundle_size = %s WHERE id = %s", (bundle, row_id))
    return SimpleNamespace(row_id=row_id, supplier_id=supplier_id, job=job)


@asynccontextmanager
async def client(env, *, perms: frozenset = ADMIN_PERMS, tenant_id: int = TID, settings: dict | None = None):
    from app.main import app
    from app.routers import inventory_offers as io

    engine = create_async_engine(env.pg[2])
    sessions = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _db():
        async with sessions() as session:
            yield session

    async def _tenant(db: AsyncSession = Depends(get_db)):
        await set_tenant_context(db, tenant_id)
        return tenant_id

    async def _user():
        return SimpleNamespace(id=USER_ID, tenant_id=tenant_id)

    saved = dict(app.dependency_overrides)
    app.dependency_overrides.update({get_db: _db, get_current_tenant: _tenant, get_current_user: _user})
    try:
        with patch("app.auth.dependencies.load_user_permissions", AsyncMock(return_value=set(perms))), \
                patch.object(io, "load_distribution_settings", AsyncMock(return_value=settings or {"max_age_hours": "48"})):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                yield c
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)
        await engine.dispose()


def call(env, method: str, path: str, *, status: int = 200, perms: frozenset = ADMIN_PERMS, tenant_id: int = TID, **kwargs):
    async def _run():
        async with client(env, perms=perms, tenant_id=tenant_id) as c:
            res = await c.request(method, f"/api/v1{path}", **kwargs)
        assert res.status_code == status, (path, res.status_code, res.text)
        return res.json() if res.content and res.headers.get("content-type", "").startswith("application/json") else res

    return asyncio.run(_run())


def candidates(env, **params) -> dict:
    return call(env, "GET", "/inventory/item-candidates", params={"fresh_only": "false", **params})


def inventory(env, **params) -> dict:
    return call(env, "GET", "/inventory", params={"fresh_only": "false", **params})


def _view_tuple(row: dict, *, row_key: str) -> tuple:
    return (row[row_key], row["source_kind"], row["unit_price"], row["quantity"], row["condition"], row["unit"],
            row["bundle_size"])


# (a)
def test_a_candidates_return_the_same_rows_as_the_inventory_list(world):
    p1, p2 = world.ids.p1, world.ids.p2
    own(world, p1, price=900, unit="Box")
    own(world, p2, price=None, bundle=40)
    s1 = feed(world, p1, price=1000, qty=5, note="a")
    feed(world, p1, price=1200, qty=None, note="b", supplier="乙提供者")
    feed(world, p2, price=3000, qty=30, bundle=40, supplier="丙提供者")
    feed(world, p2, price=5000, qty=2, condition="Case", supplier="丁提供者")
    for params in (
        {}, {"supplier_ids": str(s1.supplier_id)}, {"condition": "Sealed box"},
        {"price_min": 950, "price_max": 3000}, {"qty_min": 3, "qty_max": 10}, {"supplier_ids": "own"},
    ):
        view, found = inventory(world, **params), candidates(world, **params)
        assert [_view_tuple(r, row_key="id") for r in view["items"]] == \
            [_view_tuple(r, row_key="row_id") for r in found["items"]], params
        assert view["total"] == found["total"] > 0, params
    rows = {r["row_id"]: r for r in candidates(world)["items"]}
    assert {r["bundle_size"] for r in rows.values()} == {None, 40}
    assert {r["unit"] for r in rows.values() if r["source_kind"] == "A_own"} == {"Box", None}
    only = candidates(world, product_id=p2)["items"]
    assert only and {r["product_id"] for r in only} == {p2}


# (b)
def test_b_rows_without_a_product_are_in_neither_list(world):
    feed(world, world.ids.p1)
    orphan = feed(world, world.ids.p2, supplier="乙提供者")
    _sql(world, f"UPDATE {SCHEMA}.analysis_results SET product_id = NULL WHERE id = %s", (orphan.row_id,))
    for body in (inventory(world), candidates(world)):
        assert body["total"] == 1 and len(body["items"]) == 1


# (c)(D49)
def test_c_price_null_stays_null_and_inactive_supplier_rows_are_not_offered(world):
    mine = own(world, world.ids.p1, price=None)
    stopped = feed(world, world.ids.p1, supplier="停止提供者")
    _sql(world, "UPDATE public.suppliers SET is_active = FALSE WHERE id = %s", (stopped.supplier_id,))
    body = candidates(world)
    assert [(r["row_id"], r["unit_price"], r["source_name"]) for r in body["items"]] == [(f"own-{mine}", None, None)]
    assert body["suppliers"] == [] and body["total"] == 1


def _default(env, row_id: str, product_id: int) -> int | None:
    return call(env, "GET", "/inventory/item-candidates/default-price",
                params={"row_id": row_id, "product_id": product_id, "fresh_only": "false"})["unit_price"]


# (d)
def test_d_default_price_is_the_aggregate_of_the_same_group(world):
    p1 = world.ids.p1
    chosen = feed(world, p1, price=1050, qty=1, note="a")
    cheap = feed(world, p1, price=1000, qty=2, note="b", supplier="乙提供者")
    assert _default(world, chosen.row_id, p1) == 1000  # 同じ組の最安
    mine = own(world, p1, price=10)
    assert _default(world, f"own-{mine}", p1) is None  # 自社の行は入れない
    assert _default(world, chosen.row_id, p1) == 1000  # 自社の値段は混ぜない
    feed(world, p1, price=1, qty=1, unit="Pack", supplier="丙提供者")
    feed(world, p1, price=2, qty=1, bundle=40, supplier="丁提供者")
    assert _default(world, chosen.row_id, p1) == 1000  # 単位・まとめの数が違う行は別の組
    assert _default(world, cheap.row_id, p1) == 1000
    call(world, "GET", "/inventory/item-candidates/default-price", status=404,
         params={"row_id": str(uuid.uuid4()), "product_id": p1, "fresh_only": "false"})


def test_d2_default_price_falls_back_to_the_chosen_row_when_no_aggregate(world):
    p1 = world.ids.p1
    first = feed(world, p1, price=1500, note="a")
    feed(world, p1, price=100, note="b", supplier="乙提供者")
    with patch("app.routers.inventory_offers.aggregate_inventory_offers", return_value=[]):
        assert _default(world, first.row_id, p1) == 1500


# (e)
def test_e_hidden_supplier_names_are_not_in_the_answer(world):
    mine = own(world, world.ids.p1)
    row = feed(world, world.ids.p1, supplier="秘密の提供者")
    _sql(world, "UPDATE public.tenant_settings SET invoice_show_supplier_names = FALSE WHERE tenant_id = %s", (TID,))

    async def _raw():
        async with client(world) as c:
            return (await c.get("/api/v1/inventory/item-candidates", params={"fresh_only": "false"})).text

    body = asyncio.run(_raw())
    assert "秘密の提供者" not in body
    parsed = candidates(world)
    assert parsed["show_supplier_names"] is False and parsed["suppliers"] == []
    assert {(r["supplier_id"], r["own_inventory_id"], r["source_name"]) for r in parsed["items"]} == {(None, None, None)}
    assert {r["row_id"] for r in parsed["items"]} == {row.row_id, f"own-{mine}"}
    # 絞り込みは効いたまま
    assert [r["row_id"] for r in candidates(world, supplier_ids=str(row.supplier_id))["items"]] == [row.row_id]
    # 受注管理の側だけ切っても、候補の名前は出る
    _sql(world, "UPDATE public.tenant_settings SET invoice_show_supplier_names = TRUE, "
                "orders_show_supplier_names = FALSE WHERE tenant_id = %s", (TID,))
    assert "秘密の提供者" in {r["source_name"] for r in candidates(world)["items"]}


# (f)
def test_f_permissions_and_other_tenants_own_stock(world):
    mine = own(world, world.ids.p1)
    own(world, world.ids.p2, tenant_id=OTHER)
    body = candidates(world)
    assert [r["row_id"] for r in body["items"]] == [f"own-{mine}"]
    for path in ("/inventory/item-candidates", "/inventory/item-candidates/default-price"):
        call(world, "GET", path, status=403, perms=frozenset({"products.view"}),
             params={"row_id": "own-1", "product_id": world.ids.p1})
    # どちらか1つの権限で通る
    for perm in ("invoices.create", "quotes.create"):
        call(world, "GET", "/inventory/item-candidates", perms=frozenset({perm}))
