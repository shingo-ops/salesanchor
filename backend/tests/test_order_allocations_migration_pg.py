"""注文の仕入元の割り当てと返品（invoice-order-link 便2-DB）の移行の PostgreSQL 試験。値はすべて架空。

使い捨て DB を試験ごとに作って消す。表の定義は tenant.py と本物の移行だけを使い、写しを持たない。
tenant_971 は新しい会社の作り方のまま、tenant_972 は足した物を外してから移行を流す。
(b) の tenant_973 は 001・003 の古い守りを持つ形。(k) の tenant_973 は空の部屋、tenant_974 は相手の表が一部だけの部屋。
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
_MIGRATION = "20261229_110000_add_order_item_allocations.sql"
_RETURNS_MIGRATION = "20270102_210000_add_order_item_returns_inspection.sql"
_NEW = 971
_OLD = 972
_NEW_TABLES = ("order_item_allocations", "order_item_returns")
_TABLES = (*_NEW_TABLES, "orders", "order_items", "invoice_items")
_USER = 999  # bootstrap が public.users に入れる試験用の利用者


@asynccontextmanager
async def _database():
    """使い捨て DB に会社の部屋2つと public.tenant_settings を作る。admin と app の engine を渡す。"""
    url = make_url(_ADMIN_URL)
    assert url.host in ("localhost", "127.0.0.1") and url.database == "jarvis_test_db"
    name = "order_alloc_" + uuid.uuid4().hex[:12]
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
        f"DROP TABLE {schema}.order_item_returns",
        f"DROP TABLE {schema}.order_item_allocations",
        f"ALTER TABLE {schema}.order_items DROP CONSTRAINT order_items_invoice_item_fkey",
        f"ALTER TABLE {schema}.order_items DROP COLUMN invoice_item_id",
        f"ALTER TABLE {schema}.order_items DROP COLUMN bundle_size",
        f"ALTER TABLE {schema}.orders DROP CONSTRAINT orders_invoice_fkey",
        f"ALTER TABLE {schema}.orders DROP CONSTRAINT uq_orders_invoice_id",
        f"ALTER TABLE {schema}.orders DROP CONSTRAINT uq_orders_order_number",
        f"ALTER TABLE {schema}.orders DROP COLUMN reservation_timing",
        f"ALTER TABLE {schema}.invoice_items DROP CONSTRAINT uq_invoice_items_id_quantity_unit_price",
    ):
        await conn.execute(text(statement))


async def _migrate(admin) -> None:
    await _apply_migration(admin, _MIGRATION)
    await _apply_migration(admin, _MIGRATION)
    # 後の移行が返品の表に列を足すので、新しい会社の形と比べる前にそれも流す
    await _apply_migration(admin, _RETURNS_MIGRATION)
    await _apply_migration(admin, _RETURNS_MIGRATION)
    await admin.dispose()  # 列が変わるので、接続に残った準備済みの文を捨てる


async def _migrated_room(admin, schema: str) -> None:
    """外してから移行を流した部屋にする（守りが移行の物であることを確かめるため）。"""
    async with admin.begin() as conn:
        await _strip(conn, schema)
    await _migrate(admin)


async def _insert(conn, table: str, **values) -> int:
    columns = ", ".join(values)
    params = ", ".join(f":{c}" for c in values)
    return (await conn.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({params}) RETURNING id"), values)).scalar_one()


async def _seed(conn, schema: str, tenant_id: int) -> dict[str, int]:
    """指定の会社の請求書（商品行つき）・自社在庫の行・仕入元を入れる。注文は入れない。"""
    key = uuid.uuid4().hex[:8]
    product = await _insert(conn, "public.products", product_code=f"SK-{key}", name="架空")
    supplier = await _insert(conn, "public.suppliers", supplier_code=f"SP-{key}", name="架空の仕入元")
    lead = await _insert(conn, f"{schema}.leads", tenant_id=tenant_id, customer_name="架空")
    company = await _insert(conn, f"{schema}.companies", tenant_id=tenant_id, company_code=f"C-{key}",
                            lead_id=lead, name="架空商店")
    invoice = await _insert(conn, f"{schema}.invoices", tenant_id=tenant_id, company_id=company, total_amount=300)
    invoice_item = await _insert(conn, f"{schema}.invoice_items", invoice_id=invoice, product_id=product,
                                 product_name="架空", quantity=3, unit_price=100, subtotal=300)
    own = await _insert(conn, f"{schema}.own_inventory", tenant_id=tenant_id, product_id=product, physical_qty=5)
    return {"tenant": tenant_id, "product": product, "supplier": supplier, "company": company,
            "invoice": invoice, "invoice_item": invoice_item, "own": own}


async def _order(conn, schema: str, ids: dict[str, int], **over) -> int:
    row = {"tenant_id": ids["tenant"], "company_id": ids["company"], "order_number": "O-" + uuid.uuid4().hex[:12]}
    row.update(over)
    return await _insert(conn, f"{schema}.orders", **row)


async def _order_item(conn, schema: str, ids: dict[str, int], order: int, **over) -> int:
    row = {"tenant_id": ids["tenant"], "order_id": order, "product_id": ids["product"], "product_name": "架空",
           "quantity": 3, "unit_price": 100, "subtotal": 300}
    row.update(over)
    return await _insert(conn, f"{schema}.order_items", **row)


async def _seed_order_line(conn, schema: str, tenant_id: int) -> dict[str, int]:
    """_seed に、注文と注文の商品行を足す。"""
    ids = await _seed(conn, schema, tenant_id)
    ids["order"] = await _order(conn, schema, ids, invoice_id=ids["invoice"])
    ids["item"] = await _order_item(conn, schema, ids, ids["order"], invoice_item_id=ids["invoice_item"])
    return ids


def _allocation(ids: dict[str, int], kind: str = "C_manual", **over) -> dict:
    row = {"order_item_id": ids["item"], "source_kind": kind, "source_name": "架空の仕入元", "quantity": 1}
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


async def _statement_refused(admin, statement: str, constraint: str) -> None:
    with pytest.raises(IntegrityError, match=constraint):
        async with admin.begin() as conn:
            await conn.execute(text(statement))


async def _shape(conn, schema: str) -> dict[str, set]:
    """名前・型・既定値・自動計算の式・空の可否・守り・索引・分離・説明（列の並び順は比べない）。"""
    queries = {
        "columns": "SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, "
                   "CAST(a.attgenerated AS text), pg_get_expr(d.adbin, d.adrelid), col_description(c.oid, a.attnum) "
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
                assert {r[1] for r in fresh["policies"]} >= {f"tenant_isolation_{t}" for t in _NEW_TABLES}
                await _strip(conn, f"tenant_{_OLD}")
                stripped = await _shape(conn, f"tenant_{_OLD}")
                assert stripped["constraints"] != fresh["constraints"]
            await _migrate(admin)
            async with admin.begin() as conn:
                _assert_same_shape(await _shape(conn, f"tenant_{_OLD}"), fresh)
                _assert_same_shape(await _shape(conn, f"tenant_{_NEW}"), fresh)

    asyncio.run(_run())


# (b)
def test_b_rooms_with_the_old_guards_get_the_new_ones_beside_them():
    async def _run():
        async with _database() as (admin, _app):
            schema = "tenant_973"
            await bootstrap_tenant_schema(admin, 973)
            async with admin.begin() as conn:
                fresh = await _shape(conn, f"tenant_{_NEW}")
                await _strip(conn, schema)
                await conn.execute(text(
                    f"ALTER TABLE {schema}.orders ADD CONSTRAINT fk_orders_invoice "
                    f"FOREIGN KEY (invoice_id) REFERENCES {schema}.invoices(id)"))
                await conn.execute(text(
                    f"ALTER TABLE {schema}.orders ADD CONSTRAINT orders_order_number_key UNIQUE (order_number)"))
            await _migrate(admin)
            async with admin.begin() as conn:
                old = await _shape(conn, schema)
            # 新しい会社の tenant_id の既定値は部屋の番号なので _neutral でそろう
            for key in old:
                extra = old[key] ^ fresh[key]
                if key == "constraints":
                    assert {r[1] for r in extra} == {"fk_orders_invoice", "orders_order_number_key"}
                    assert extra <= old[key]
                elif key == "indexes":
                    assert {r[1] for r in extra} == {"orders_order_number_key"}
                    assert extra <= old[key]
                else:
                    assert extra == set(), key

    asyncio.run(_run())


# (c)
def test_c_one_order_per_invoice_and_number():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            await _migrated_room(admin, schema)
            async with admin.begin() as conn:
                ids = await _seed(conn, schema, _OLD)
                await _order(conn, schema, ids, invoice_id=ids["invoice"], order_number="O-1")
                await _order(conn, schema, ids)
                await _order(conn, schema, ids)  # invoice_id が空の注文は何件でも入る
            for name, over in (
                ("uq_orders_invoice_id", {"invoice_id": ids["invoice"]}),
                ("uq_orders_order_number", {"order_number": "O-1"}),
            ):
                with pytest.raises(IntegrityError, match=name):
                    async with admin.begin() as conn:
                        await _order(conn, schema, ids, **over)
            await _statement_refused(
                admin, f"DELETE FROM {schema}.invoices WHERE id = {ids['invoice']}", "orders_invoice_fkey")

    asyncio.run(_run())


# (d)
def test_d_order_lines_stay_in_step_with_invoice_lines():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            await _migrated_room(admin, schema)
            async with admin.begin() as conn:
                ids = await _seed(conn, schema, _OLD)
                order = await _order(conn, schema, ids, invoice_id=ids["invoice"])
            for over in ({"quantity": 2}, {"unit_price": 99}):
                with pytest.raises(IntegrityError, match="order_items_invoice_item_fkey"):
                    async with admin.begin() as conn:
                        await _order_item(conn, schema, ids, order, invoice_item_id=ids["invoice_item"], **over)
            async with admin.begin() as conn:
                await _order_item(conn, schema, ids, order, invoice_item_id=ids["invoice_item"])
                await _order_item(conn, schema, ids, order)  # invoice_item_id が空の行は入る
                await _order_item(conn, schema, ids, order, bundle_size=2)
            with pytest.raises(IntegrityError, match="uq_order_items_invoice_item_id"):
                async with admin.begin() as conn:
                    await _order_item(conn, schema, ids, order, invoice_item_id=ids["invoice_item"])
            with pytest.raises(IntegrityError, match="chk_order_items_bundle_size"):
                async with admin.begin() as conn:
                    await _order_item(conn, schema, ids, order, bundle_size=1)
            for column, value in (("quantity", 4), ("unit_price", 101)):
                await _statement_refused(
                    admin, f"UPDATE {schema}.invoice_items SET {column} = {value} WHERE id = {ids['invoice_item']}",
                    "order_items_invoice_item_fkey")

    asyncio.run(_run())


# (e)
def test_e_allocation_shapes_counts_and_subtotal():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            rel = f"{schema}.order_item_allocations"
            await _migrated_room(admin, schema)
            async with admin.begin() as conn:
                ids = await _seed_order_line(conn, schema, _OLD)
                for row in (
                    _allocation(ids, "A_own", quantity=2, reserved_qty=2, shipped_qty=1),
                    _allocation(ids, "B_feed"),
                    _allocation(ids, "C_manual", supplier_id=ids["supplier"]),
                    _allocation(ids, "C_manual"),
                ):
                    await _insert(conn, rel, **row)
            await _refused(admin, rel, "chk_order_item_allocations_ref",
                           _allocation(ids, "A_own", supplier_id=ids["supplier"]))
            for column in ("reserved_qty", "shipped_qty"):
                name = f"chk_order_item_allocations_{column}"
                await _refused(admin, rel, name, _allocation(ids, "A_own", **{column: -1}))
                await _refused(admin, rel, name, _allocation(ids, "A_own", quantity=2, **{column: 3}))
                await _refused(admin, rel, name, _allocation(ids, "B_feed", **{column: 1}))
                await _refused(admin, rel, name, _allocation(ids, "C_manual", **{column: 1}))

            async with admin.begin() as conn:
                for cost, quantity, subtotal in ((150, 3, 450), (None, 3, None), (2_000_000_000, 10, 20_000_000_000)):
                    row_id = await _insert(conn, rel, **_allocation(ids, unit_cost=cost, quantity=quantity))
                    got = (await conn.execute(text(f"SELECT subtotal FROM {rel} WHERE id = :i"), {"i": row_id})).scalar_one()
                    assert got == subtotal
            with pytest.raises(DBAPIError, match="subtotal"):
                async with admin.begin() as conn:
                    await _insert(conn, rel, **_allocation(ids, subtotal=1))

            await _refused(admin, rel, "chk_order_item_allocations_confirmed", _allocation(ids, confirmed_by=_USER))
            async with admin.begin() as conn:
                row_id = await _insert(conn, rel, **_allocation(ids))
                await conn.execute(text(
                    f"UPDATE {rel} SET confirmed_at = NOW(), confirmed_by = :u WHERE id = :i"), {"u": _USER, "i": row_id})

    asyncio.run(_run())


# (f)
def test_f_return_shapes():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            rel = f"{schema}.order_item_returns"
            await _migrated_room(admin, schema)
            async with admin.begin() as conn:
                ids = await _seed_order_line(conn, schema, _OLD)
                allocation = await _insert(conn, f"{schema}.order_item_allocations", **_allocation(ids, "A_own"))

            def _return(disposition: str, **over) -> dict:
                row = {"allocation_id": allocation, "quantity": 1, "disposition": disposition}
                row.update(over)
                return row

            restock = {"restock_own_inventory_id": ids["own"]}
            async with admin.begin() as conn:
                await _insert(conn, rel, **_return("discard"))
                await _insert(conn, rel, **_return("as_is", **restock))
                await _insert(conn, rel, **_return("changed_condition", restock_condition="damaged", **restock))
            name = "chk_order_item_returns_restock"
            for row in (
                _return("discard", **restock),
                _return("discard", restock_condition="damaged"),
                _return("as_is"),
                _return("changed_condition", restock_condition="damaged"),
                _return("changed_condition", **restock),
                _return("changed_condition", restock_condition="", **restock),
                _return("changed_condition", restock_condition="   ", **restock),
            ):
                await _refused(admin, rel, name, row)
            await _refused(admin, rel, "chk_order_item_returns_quantity", _return("discard", quantity=0))
            # 知らない値は disposition と restock の両方に当たる。どちらが先に出るかは名前の順
            await _refused(admin, rel, "chk_order_item_returns_(disposition|restock)", _return("other"))

    asyncio.run(_run())


# (g)
def test_g_recorded_rows_cannot_be_removed():
    async def _run_alloc_g():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            await _migrated_room(admin, schema)
            async with admin.begin() as conn:
                ids = await _seed_order_line(conn, schema, _OLD)
                restock = await _insert(conn, f"{schema}.own_inventory", tenant_id=_OLD, product_id=ids["product"],
                                        physical_qty=0, condition="damaged")
                own_alloc = await _insert(conn, f"{schema}.order_item_allocations", **_allocation(ids, "A_own"))
                await _insert(conn, f"{schema}.order_item_allocations", **_allocation(ids, "B_feed"))
                await _insert(conn, f"{schema}.order_item_returns", allocation_id=own_alloc, quantity=1,
                              disposition="as_is", restock_own_inventory_id=restock)
            for statement, constraint in (
                (f"DELETE FROM {schema}.order_items WHERE id = {ids['item']}", "order_item_allocations_item_fkey"),
                (f"DELETE FROM {schema}.orders WHERE id = {ids['order']}", "order_item_allocations_item_fkey"),
                (f"DELETE FROM {schema}.own_inventory WHERE id = {ids['own']}",
                 "order_item_allocations_own_inventory_fkey"),
                (f"DELETE FROM public.suppliers WHERE id = {ids['supplier']}", "order_item_allocations_supplier_fkey"),
                (f"DELETE FROM {schema}.order_item_allocations WHERE id = {own_alloc}",
                 "order_item_returns_allocation_fkey"),
                (f"DELETE FROM {schema}.own_inventory WHERE id = {restock}", "order_item_returns_restock_fkey"),
            ):
                await _statement_refused(admin, statement, constraint)

    asyncio.run(_run_alloc_g())


# (h)
def test_h_app_role_cannot_read_or_write_other_tenants_rows():
    async def _run():
        async with _database() as (admin, app):
            schema = f"tenant_{_OLD}"
            other_tenant = _OLD + 1000
            allocations, returns = (f"{schema}.{t}" for t in _NEW_TABLES)
            await _migrated_room(admin, schema)
            async with admin.begin() as conn:
                mine = await _seed_order_line(conn, schema, _OLD)
                other = await _seed_order_line(conn, schema, other_tenant)
                for ids in (mine, other):
                    ids["allocation"] = await _insert(conn, allocations, **_allocation(ids))
                    await _insert(conn, returns, allocation_id=ids["allocation"], quantity=1, disposition="discard")

            async def _as_mine(conn):
                await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(_OLD)})

            async with app.begin() as conn:
                assert (await conn.execute(text("SELECT current_user"))).scalar_one() == "salesanchor_app"
                await _as_mine(conn)
                seen = (await conn.execute(text(f"SELECT order_item_id FROM {allocations}"))).scalars().all()
                assert seen == [mine["item"]]
                seen = (await conn.execute(text(f"SELECT allocation_id FROM {returns}"))).scalars().all()
                assert seen == [mine["allocation"]]
                touched = await conn.execute(text(
                    f"UPDATE {allocations} SET source_name = 'x' WHERE order_item_id = :i"), {"i": other["item"]})
                assert touched.rowcount == 0
                await _insert(conn, allocations, **_allocation(mine))
                await _insert(conn, returns, allocation_id=mine["allocation"], quantity=1, disposition="discard")
            for table, row in (
                (allocations, _allocation(other)),
                (returns, {"allocation_id": other["allocation"], "quantity": 1, "disposition": "discard"}),
            ):
                with pytest.raises(DBAPIError, match="row-level security"):
                    async with app.begin() as conn:
                        await _as_mine(conn)
                        await _insert(conn, table, **row)

    asyncio.run(_run())


# (i)
def test_i_existing_rows_are_unchanged():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            tables = ("invoices", "invoice_items", "orders", "order_items")
            added = {"orders": {"reservation_timing"}, "order_items": {"bundle_size", "invoice_item_id"}}

            async def _rows(conn, table):
                rows = (await conn.execute(text(f"SELECT * FROM {schema}.{table} ORDER BY id"))).mappings().all()
                return [dict(r) for r in rows]

            async with admin.begin() as conn:
                await _strip(conn, schema)
                ids = await _seed(conn, schema, _OLD)
                order = await _order(conn, schema, ids)
                await _order_item(conn, schema, ids, order)
                before = {t: await _rows(conn, t) for t in tables}
            await _migrate(admin)
            async with admin.begin() as conn:
                for table in tables:
                    new_columns = added.get(table, set())
                    after = await _rows(conn, table)
                    assert len(after) == len(before[table]) == 1, table
                    assert [{k: v for k, v in r.items() if k not in new_columns} for r in after] == before[table], table
                    assert new_columns <= set(after[0])
                    assert all(after[0][k] is None for k in new_columns), table

    asyncio.run(_run())


# (j)
def test_j_reservation_timing_default_and_allowed_values():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            async with admin.begin() as conn:
                await conn.execute(text("INSERT INTO public.tenant_settings (tenant_id) VALUES (:a), (:b)"),
                                   {"a": _NEW, "b": _OLD})
            await _migrated_room(admin, schema)
            async with admin.begin() as conn:
                values = (await conn.execute(text("SELECT reservation_timing FROM public.tenant_settings"))).scalars().all()
                assert values == ["on_issue", "on_issue"]
                ids = await _seed(conn, schema, _OLD)
                for value in ("on_issue", "on_payment", "on_purchase", "none"):
                    await _order(conn, schema, ids, reservation_timing=value)
                    await conn.execute(text("UPDATE public.tenant_settings SET reservation_timing = :v"), {"v": value})
            await _statement_refused(admin, "UPDATE public.tenant_settings SET reservation_timing = 'later'",
                                     "tenant_settings_reservation_timing_check")
            with pytest.raises(IntegrityError, match="chk_orders_reservation_timing"):
                async with admin.begin() as conn:
                    await _order(conn, schema, ids, reservation_timing="later")

    asyncio.run(_run())


# (k)
def test_k_rooms_without_the_tables_are_skipped():
    async def _run():
        async with _database() as (admin, _app):
            await bootstrap_tenant_schema(admin, 974)  # 相手の表が一部だけの部屋にする

            async def _snapshot(conn) -> tuple[set, set]:
                columns = (await conn.execute(text(
                    "SELECT table_schema, table_name, column_name FROM information_schema.columns "
                    "WHERE table_schema IN ('tenant_973', 'tenant_974')"))).all()
                constraints = (await conn.execute(text(
                    "SELECT n.nspname, k.conname FROM pg_constraint k JOIN pg_namespace n ON n.oid = k.connamespace "
                    "WHERE n.nspname IN ('tenant_973', 'tenant_974')"))).all()
                return {tuple(r) for r in columns}, {tuple(r) for r in constraints}

            async with admin.begin() as conn:
                await conn.execute(text("CREATE SCHEMA tenant_973"))  # 空の部屋
                await _strip(conn, "tenant_974")
                await _strip(conn, f"tenant_{_OLD}")
                await conn.execute(text("ALTER TABLE tenant_974.own_inventory RENAME TO own_inventory_moved"))
                before = await _snapshot(conn)
            assert not {r for r in before[0] if r[0] == "tenant_973"}
            assert "orders" in {r[1] for r in before[0] if r[0] == "tenant_974"}
            await _migrate(admin)
            async with admin.begin() as conn:
                assert await _snapshot(conn) == before
                assert (await conn.execute(text(
                    f"SELECT to_regclass('tenant_{_OLD}.order_item_returns') IS NOT NULL"))).scalar_one()

    asyncio.run(_run())
