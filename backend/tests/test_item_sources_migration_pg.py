"""見積と請求書の仕入元の控え（invoice-order-link 便1-DB）の移行の PostgreSQL 試験。値はすべて架空。

使い捨て DB を試験ごとに作って消す。表の定義は tenant.py と本物の移行だけを使い、写しを持たない。
tenant_961 は新しい会社の作り方のまま、tenant_962 は足した物を外してから移行を流す。tenant_963 は空の部屋。
(h) の tenant_964 は足した物を外して表の名前を1つ変えた、相手の表が一部だけの部屋。
"""
from __future__ import annotations

import asyncio
import os
import re
import uuid
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.rls_bootstrap import _apply_migration, bootstrap_tenant_schema

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

_ADMIN_URL = os.getenv("RLS_ADMIN_DATABASE_URL")
_APP_URL = os.getenv("RLS_TEST_DATABASE_URL")
_MIGRATION = "20261229_100000_add_quote_invoice_item_sources.sql"
_NEW = 961
_OLD = 962
_SOURCE_TABLES = ("quote_item_sources", "invoice_item_sources")
_TABLES = (*_SOURCE_TABLES, "quotes", "quote_items", "invoices", "invoice_items", "own_inventory")
_PARENT = {"quote_item_sources": "quote_item_id", "invoice_item_sources": "invoice_item_id"}


@asynccontextmanager
async def _database():
    """使い捨て DB に会社の部屋2つと public.tenant_settings を作る。admin と app の engine を渡す。"""
    url = make_url(_ADMIN_URL)
    assert url.host in ("localhost", "127.0.0.1") and url.database == "jarvis_test_db"
    name = "item_src_" + uuid.uuid4().hex[:12]
    control = create_async_engine(url, isolation_level="AUTOCOMMIT")
    async with control.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin = create_async_engine(url.set(database=name))
    app = create_async_engine(make_url(_APP_URL).set(database=name))
    try:
        await bootstrap_tenant_schema(admin, _NEW)
        await bootstrap_tenant_schema(admin, _OLD)
        await _apply_migration(admin, "070_add_spreadsheet_phase.sql")
        yield admin, app
    finally:
        await app.dispose()
        await admin.dispose()
        async with control.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await control.dispose()


async def _strip(conn, schema: str) -> None:
    """移行が足す物をすべて外して、移行の前の形にする。"""
    for statement in (
        f"DROP TABLE {schema}.quote_item_sources",
        f"DROP TABLE {schema}.invoice_item_sources",
        f"ALTER TABLE {schema}.quotes DROP COLUMN internal_note",
        f"ALTER TABLE {schema}.invoices DROP COLUMN internal_note",
        f"ALTER TABLE {schema}.quote_items DROP COLUMN bundle_size",
        f"ALTER TABLE {schema}.invoice_items DROP COLUMN bundle_size",
        f"COMMENT ON COLUMN {schema}.own_inventory.unit_price IS NULL",
    ):
        await conn.execute(text(statement))


async def _migrate(admin) -> None:
    await _apply_migration(admin, _MIGRATION)
    await _apply_migration(admin, _MIGRATION)
    await admin.dispose()  # 列が変わるので、接続に残った準備済みの文を捨てる


async def _insert(conn, table: str, **values) -> int:
    columns = ", ".join(values)
    params = ", ".join(f":{c}" for c in values)
    return (await conn.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({params}) RETURNING id"), values)).scalar_one()


async def _seed(conn, schema: str, tenant_id: int) -> dict[str, int]:
    """指定の会社の見積と請求書を1件ずつ（商品行つき）と、自社在庫の行と仕入元を入れる。"""
    key = uuid.uuid4().hex[:8]
    product = await _insert(conn, "public.products", product_code=f"SK-{key}", name="架空")
    supplier = await _insert(conn, "public.suppliers", supplier_code=f"SP-{key}", name="架空の仕入元")
    lead = await _insert(conn, f"{schema}.leads", tenant_id=tenant_id, customer_name="架空")
    company = await _insert(conn, f"{schema}.companies", tenant_id=tenant_id, company_code=f"C-{key}",
                            lead_id=lead, name="架空商店")
    quote = await _insert(conn, f"{schema}.quotes", tenant_id=tenant_id, lead_id=lead, company_id=company,
                          notes="備考", total_amount=300)
    invoice = await _insert(conn, f"{schema}.invoices", tenant_id=tenant_id, company_id=company, quote_id=quote,
                            total_amount=300)
    item = {"product_id": product, "product_name": "架空", "quantity": 3, "unit_price": 100, "subtotal": 300}
    return {
        "product": product,
        "supplier": supplier,
        "quote_item_sources": await _insert(conn, f"{schema}.quote_items", quote_id=quote, **item),
        "invoice_item_sources": await _insert(conn, f"{schema}.invoice_items", invoice_id=invoice, **item),
        "own": await _insert(conn, f"{schema}.own_inventory", tenant_id=tenant_id, product_id=product, physical_qty=5),
    }


def _source(table: str, ids: dict[str, int], kind: str = "C_manual", **over) -> dict:
    row = {_PARENT[table]: ids[table], "source_kind": kind, "source_name": "架空の仕入元", "quantity": 1}
    if kind == "A_own":
        row["own_inventory_id"] = ids["own"]
    if kind == "B_feed":
        row.update(supplier_id=ids["supplier"], feed_row_id=uuid.uuid4())
    row.update(over)
    return row


async def _refused(admin, table: str, constraint: str, row: dict) -> None:
    with pytest.raises(IntegrityError, match=constraint):
        async with admin.begin() as conn:
            await _insert(conn, table, **row)


async def _shape(conn, schema: str) -> dict[str, set]:
    """名前・型・既定値・空の可否・守り・索引・分離・説明（列の並び順は比べない）。"""
    queries = {
        "columns": "SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, "
                   "pg_get_expr(d.adbin, d.adrelid), col_description(c.oid, a.attnum) "
                   "FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped "
                   "LEFT JOIN pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum "
                   "WHERE c.relnamespace = CAST(:s AS regnamespace) AND c.relname = ANY(:t)",
        "constraints": "SELECT c.relname, k.conname, pg_get_constraintdef(k.oid), k.convalidated "
                       "FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid "
                       "WHERE c.relnamespace = CAST(:s AS regnamespace) AND c.relname = ANY(:t)",
        "indexes": "SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = :s AND tablename = ANY(:t)",
        "policies": "SELECT tablename, policyname, permissive, CAST(roles AS text), cmd, qual, with_check "
                    "FROM pg_policies WHERE schemaname = :s AND tablename = ANY(:t)",
        "tables": "SELECT relname, relrowsecurity, relforcerowsecurity, obj_description(oid, 'pg_class') "
                  "FROM pg_class WHERE relnamespace = CAST(:s AS regnamespace) AND relname = ANY(:t)",
    }
    shape = {}
    for key, sql in queries.items():
        rows = (await conn.execute(text(sql), {"s": schema, "t": list(_TABLES)})).all()
        shape[key] = {tuple(_neutral(v, schema) for v in r) for r in rows}
    return shape


def _neutral(value, schema: str):
    """部屋ごとに違って当たり前の部分（部屋の名前と、tenant_id の既定値）をそろえる。"""
    if not isinstance(value, str):
        return value
    if value == schema.removeprefix("tenant_"):
        return "TENANT"
    return re.sub(rf"\b{schema}\b", "S", value)


def _assert_same_shape(left: dict[str, set], right: dict[str, set]) -> None:
    for key in left:
        assert left[key] ^ right[key] == set(), key


# (a)
def test_a_migration_is_repeatable_and_matches_the_new_tenant_definition():
    async def _run():
        async with _database() as (admin, _app):
            async with admin.begin() as conn:
                fresh = await _shape(conn, f"tenant_{_NEW}")  # 新しい会社の作り方だけで全部そろう
                assert {r[0] for r in fresh["tables"]} == set(_TABLES)
                assert {r[1] for r in fresh["policies"]} >= {f"tenant_isolation_{t}" for t in _SOURCE_TABLES}
                await _strip(conn, f"tenant_{_OLD}")
            await _migrate(admin)
            async with admin.begin() as conn:
                _assert_same_shape(await _shape(conn, f"tenant_{_OLD}"), fresh)
                _assert_same_shape(await _shape(conn, f"tenant_{_NEW}"), fresh)

    asyncio.run(_run())


# (b)
def test_b_ref_constraint_accepts_four_shapes_and_refuses_wrong_ones():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            async with admin.begin() as conn:
                await _strip(conn, schema)
            await _migrate(admin)
            async with admin.begin() as conn:
                ids = await _seed(conn, schema, _OLD)
            for table in _SOURCE_TABLES:
                rel = f"{schema}.{table}"
                async with admin.begin() as conn:
                    for row in (
                        _source(table, ids, "A_own"),
                        _source(table, ids, "B_feed"),
                        _source(table, ids, "C_manual", supplier_id=ids["supplier"]),
                        _source(table, ids, "C_manual"),
                    ):
                        await _insert(conn, rel, **row)
                ref = f"chk_{table}_ref"
                await _refused(admin, rel, ref, _source(table, ids, "A_own", supplier_id=ids["supplier"]))
                await _refused(admin, rel, ref, _source(table, ids, "B_feed", feed_row_id=None))
                await _refused(admin, rel, ref, _source(table, ids, "C_manual", own_inventory_id=ids["own"]))
                # 知らない値は kind と ref の両方に当たる。どちらが先に出るかは名前の順
                await _refused(admin, rel, f"chk_{table}_(kind|ref)", _source(table, ids, "X_other"))

    asyncio.run(_run())


# (c)
def test_c_quantity_cost_bundle_and_name_limits():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            async with admin.begin() as conn:
                await _strip(conn, schema)
            await _migrate(admin)
            async with admin.begin() as conn:
                ids = await _seed(conn, schema, _OLD)
            for table in _SOURCE_TABLES:
                rel = f"{schema}.{table}"
                for column, value, name in (
                    ("quantity", 0, "quantity"),
                    ("unit_cost", -1, "unit_cost"),
                    ("bundle_size", 1, "bundle_size"),
                    ("source_name", "   ", "name"),
                ):
                    await _refused(admin, rel, f"chk_{table}_{name}", _source(table, ids, **{column: value}))
                async with admin.begin() as conn:
                    await _insert(conn, rel, **_source(table, ids, unit_cost=None))
                    await _insert(conn, rel, **_source(table, ids, unit_cost=0, bundle_size=2))
            for table in ("quote_items", "invoice_items"):
                with pytest.raises(IntegrityError, match=f"chk_{table}_bundle_size"):
                    async with admin.begin() as conn:
                        await conn.execute(text(f"UPDATE {schema}.{table} SET bundle_size = 1"))

    asyncio.run(_run())


# (d)
def test_d_item_delete_cascades_and_referenced_rows_are_protected():
    async def _run_d():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            async with admin.begin() as conn:
                await _strip(conn, schema)
            await _migrate(admin)
            async with admin.begin() as conn:
                ids = await _seed(conn, schema, _OLD)
                for table in _SOURCE_TABLES:
                    await _insert(conn, f"{schema}.{table}", **_source(table, ids, "A_own"))
                    await _insert(conn, f"{schema}.{table}", **_source(table, ids, "B_feed"))
            for statement, constraint in (
                (f"DELETE FROM {schema}.own_inventory WHERE id = {ids['own']}", "own_inventory_fkey"),
                (f"DELETE FROM public.suppliers WHERE id = {ids['supplier']}", "supplier_fkey"),
            ):
                with pytest.raises(IntegrityError, match=constraint):
                    async with admin.begin() as conn:
                        await conn.execute(text(statement))
            async with admin.begin() as conn:
                for table, items in (("quote_item_sources", "quote_items"), ("invoice_item_sources", "invoice_items")):
                    await conn.execute(text(f"DELETE FROM {schema}.{items} WHERE id = :i"), {"i": ids[table]})
                    assert (await conn.execute(text(f"SELECT count(*) FROM {schema}.{table}"))).scalar_one() == 0

    asyncio.run(_run_d())


# (e)
def test_e_app_role_cannot_read_or_write_other_tenants_sources():
    async def _run():
        async with _database() as (admin, app):
            schema = f"tenant_{_OLD}"
            other_tenant = _OLD + 1000
            async with admin.begin() as conn:
                await _strip(conn, schema)
            await _migrate(admin)
            async with admin.begin() as conn:
                mine = await _seed(conn, schema, _OLD)
                other = await _seed(conn, schema, other_tenant)
                for table in _SOURCE_TABLES:
                    for ids in (mine, other):
                        await _insert(conn, f"{schema}.{table}", **_source(table, ids))

            async def _as_mine(conn):
                await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(_OLD)})

            for table in _SOURCE_TABLES:
                async with app.begin() as conn:
                    assert (await conn.execute(text("SELECT current_user"))).scalar_one() == "salesanchor_app"
                    await _as_mine(conn)
                    parents = (await conn.execute(text(f"SELECT {_PARENT[table]} FROM {schema}.{table}"))).scalars().all()
                    assert parents == [mine[table]]
                    await _insert(conn, f"{schema}.{table}", **_source(table, mine))
                with pytest.raises(DBAPIError, match="row-level security"):
                    async with app.begin() as conn:
                        await _as_mine(conn)
                        await _insert(conn, f"{schema}.{table}", **_source(table, other))

    asyncio.run(_run())


# (f) (g)
def test_f_existing_rows_are_unchanged_and_g_settings_default_to_true():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            tables = ("quotes", "quote_items", "invoices", "invoice_items")
            added = {"internal_note", "bundle_size"}

            async def _rows(conn, table):
                rows = (await conn.execute(text(f"SELECT * FROM {schema}.{table} ORDER BY id"))).mappings().all()
                return [dict(r) for r in rows]

            async with admin.begin() as conn:
                await _strip(conn, schema)
                await _seed(conn, schema, _OLD)
                await conn.execute(text("INSERT INTO public.tenant_settings (tenant_id) VALUES (:a), (:b)"),
                                   {"a": _NEW, "b": _OLD})
                before = {t: await _rows(conn, t) for t in tables}
            await _migrate(admin)
            async with admin.begin() as conn:
                for table in tables:
                    after = await _rows(conn, table)
                    assert len(after) == len(before[table]) == 1
                    new = [{k: v for k, v in r.items() if k in added} for r in after]
                    assert [{k: v for k, v in r.items() if k not in added} for r in after] == before[table], table
                    assert all(list(r.values()) == [None] for r in new), table
                settings = (await conn.execute(text(
                    "SELECT invoice_show_supplier_names, orders_show_supplier_names FROM public.tenant_settings"))).all()
                assert [tuple(r) for r in settings] == [(True, True), (True, True)]

    asyncio.run(_run())


# (h)
def test_h_rooms_without_the_tables_are_skipped():
    async def _run():
        async with _database() as (admin, _app):
            await bootstrap_tenant_schema(admin, 964)  # 相手の表が一部だけの部屋にする

            async def _columns(conn) -> set[tuple]:
                rows = (await conn.execute(text(
                    "SELECT table_schema, table_name, column_name FROM information_schema.columns "
                    "WHERE table_schema IN ('tenant_963', 'tenant_964')"))).all()
                return {tuple(r) for r in rows}

            async with admin.begin() as conn:
                await conn.execute(text("CREATE SCHEMA tenant_963"))  # 空の部屋
                await _strip(conn, "tenant_964")
                await _strip(conn, f"tenant_{_OLD}")
                await conn.execute(text("ALTER TABLE tenant_964.own_inventory RENAME TO own_inventory_moved"))
                before = await _columns(conn)
            assert not {r for r in before if r[0] == "tenant_963"}
            assert "quotes" in {r[1] for r in before if r[0] == "tenant_964"}
            added = {(t, "internal_note") for t in ("quotes", "invoices")}
            added |= {(t, "bundle_size") for t in ("quote_items", "invoice_items")}
            assert not added & {(r[1], r[2]) for r in before}
            await _migrate(admin)
            async with admin.begin() as conn:
                assert await _columns(conn) == before
                assert (await conn.execute(text(
                    f"SELECT to_regclass('tenant_{_OLD}.quote_item_sources') IS NOT NULL"))).scalar_one()

    asyncio.run(_run())
