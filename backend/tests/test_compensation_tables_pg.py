"""報酬の置き場所（compensation-page card-1）の移行の PostgreSQL 試験。値はすべて架空。

使い捨て DB を試験ごとに作って消す。表の定義は tenant.py と本物の移行だけを使い、写しを持たない。
tenant_981 は新しい会社の作り方のまま、tenant_982 は足した物を外してから移行を流す。
(h) の tenant_983 は空の部屋、tenant_984 は相手の表が一部だけの部屋。
"""
from __future__ import annotations

import asyncio
import json
import os
import uuid
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.rls_bootstrap import _apply_migration, bootstrap_tenant_schema
from tests.test_order_allocations_migration_pg import _insert, _neutral, _order, _order_item, _seed

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

_ADMIN_URL = os.getenv("RLS_ADMIN_DATABASE_URL")
_APP_URL = os.getenv("RLS_TEST_DATABASE_URL")
_MIGRATION = "20270102_100000_add_compensation_tables.sql"
_NEW = 981
_OLD = 982
_NEW_TABLES = (
    "tenant_commission_setting_versions",
    "tenant_supplier_tax_settings",
    "commission_payouts",
    "commission_payout_lines",
    "order_refunds",
    "order_return_shipments",
    "order_return_shipment_items",
)
_TABLES = (*_NEW_TABLES, "leads", "orders", "order_commissions", "order_purchase_details")
_USER = 999  # bootstrap が public.users に入れる試験用の利用者
_ROLES = ("sales", "order", "ship", "purchase", "trouble", "sales_acquired", "sales_current")


@asynccontextmanager
async def _database():
    """使い捨て DB に会社の部屋2つと public.tenant_settings を作る。admin と app の engine を渡す。"""
    url = make_url(_ADMIN_URL)
    assert url.host in ("localhost", "127.0.0.1") and url.database == "jarvis_test_db"
    name = "compensation_" + uuid.uuid4().hex[:12]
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
    for table in reversed(_NEW_TABLES):
        await conn.execute(text(f"DROP TABLE {schema}.{table}"))
    for statement in (
        f"ALTER TABLE {schema}.leads DROP COLUMN acquired_by_user_id",
        f"ALTER TABLE {schema}.orders DROP COLUMN cancelled_at",
        f"ALTER TABLE {schema}.orders DROP COLUMN trouble_resolved_at",
        f"ALTER TABLE {schema}.order_commissions DROP COLUMN assigned_by",
        f"ALTER TABLE {schema}.order_commissions DROP COLUMN assigned_at",
        f"ALTER TABLE {schema}.order_commissions DROP CONSTRAINT order_commissions_role_check, "
        "ADD CONSTRAINT order_commissions_role_check CHECK ((role = ANY (ARRAY['sales'::text, 'order'::text, "
        "'ship'::text, 'purchase'::text, 'trouble'::text])))",
        f"ALTER TABLE {schema}.order_purchase_details ALTER COLUMN purchase_shipping SET DEFAULT 0",
    ):
        await conn.execute(text(statement))


async def _migrate(admin) -> None:
    await _apply_migration(admin, _MIGRATION)
    await _apply_migration(admin, _MIGRATION)
    await admin.dispose()  # 列が変わるので、接続に残った準備済みの文を捨てる


async def _migrated_room(admin, schema: str) -> None:
    """外してから移行を流した部屋にする（守りが移行の物であることを確かめるため）。"""
    async with admin.begin() as conn:
        await _strip(conn, schema)
    await _migrate(admin)


async def _seed_order_line(conn, schema: str, tenant_id: int) -> dict[str, int]:
    ids = await _seed(conn, schema, tenant_id)
    ids["order"] = await _order(conn, schema, ids)
    ids["item"] = await _order_item(conn, schema, ids, ids["order"])
    return ids


async def _refused(admin, table: str, constraint: str, row: dict) -> None:
    with pytest.raises(IntegrityError, match=constraint):
        async with admin.begin() as conn:
            await _insert(conn, table, **row)


def _payout(ids: dict[str, int], **over) -> dict:
    row = {"tenant_id": ids["tenant"], "user_id": _USER, "period_month": _date(2027, 1, 1), "total_amount": 1000}
    row.update(over)
    return row


def _line(ids: dict[str, int], **over) -> dict:
    row = {"tenant_id": ids["tenant"], "payout_id": ids["payout"], "order_id": ids["order"], "role": "ship",
           "basis": "gross", "rate": 0, "fixed_amount": 200, "amount": 200}
    row.update(over)
    return row


def _refund(ids: dict[str, int], **over) -> dict:
    row = {"tenant_id": ids["tenant"], "order_id": ids["order"], "amount_jpy": 100,
           "refunded_on": _date(2027, 1, 5), "reason_code": "damaged"}
    row.update(over)
    return row


def _date(year: int, month: int, day: int):
    from datetime import date

    return date(year, month, day)


async def _seed_all_tables(conn, schema: str, tenant_id: int) -> dict[str, int]:
    """7つの新しい表すべてに、指定の会社の行を1つずつ入れる。返り値は表の名前から行の id。"""
    ids = await _seed_order_line(conn, schema, tenant_id)
    rows = {}
    rows["tenant_commission_setting_versions"] = await _insert(
        conn, f"{schema}.tenant_commission_setting_versions", tenant_id=tenant_id, rates=json.dumps({}))
    rows["tenant_supplier_tax_settings"] = await _insert(
        conn, f"{schema}.tenant_supplier_tax_settings", tenant_id=tenant_id, supplier_id=ids["supplier"])
    # 支払いの一意の守りは (user_id, period_month) なので、会社ごとに月を変える
    rows["commission_payouts"] = ids["payout"] = await _insert(
        conn, f"{schema}.commission_payouts",
        **_payout(ids, period_month=_date(2027, 1 if tenant_id == _OLD else 2, 1)))
    rows["commission_payout_lines"] = await _insert(conn, f"{schema}.commission_payout_lines", **_line(ids))
    rows["order_refunds"] = await _insert(conn, f"{schema}.order_refunds", **_refund(ids))
    rows["order_return_shipments"] = await _insert(
        conn, f"{schema}.order_return_shipments", tenant_id=tenant_id, order_id=ids["order"])
    rows["order_return_shipment_items"] = await _insert(
        conn, f"{schema}.order_return_shipment_items", tenant_id=tenant_id,
        return_shipment_id=rows["order_return_shipments"], order_item_id=ids["item"], quantity=1)
    return rows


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
                for schema in (f"tenant_{_OLD}", f"tenant_{_NEW}"):
                    got = await _shape(conn, schema)
                    for key in fresh:
                        assert got[key] ^ fresh[key] == set(), (schema, key)

    asyncio.run(_run())


# (b)
def test_b_seven_roles_and_existing_rows_stay():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            rel = f"{schema}.order_commissions"
            async with admin.begin() as conn:
                await _strip(conn, schema)
                ids = await _seed_order_line(conn, schema, _OLD)
                await _insert(conn, rel, tenant_id=_OLD, order_id=ids["order"], role="sales", staff_id=_USER)
                before = (await conn.execute(text(f"SELECT * FROM {rel}"))).mappings().all()
                before = [dict(r) for r in before]
            await _migrate(admin)
            async with admin.begin() as conn:
                after = [dict(r) for r in (await conn.execute(text(f"SELECT * FROM {rel}"))).mappings().all()]
                assert [{k: v for k, v in r.items() if k not in ("assigned_by", "assigned_at")} for r in after] == before
                assert after[0]["assigned_by"] is None and after[0]["assigned_at"] is None
                for role in _ROLES[1:]:
                    await _insert(conn, rel, tenant_id=_OLD, order_id=ids["order"], role=role)
                count = (await conn.execute(text(f"SELECT count(*) FROM {rel}"))).scalar_one()
                assert count == len(_ROLES)
                other = await _order(conn, schema, ids)
            await _refused(admin, rel, "order_commissions_role_check",
                           {"tenant_id": _OLD, "order_id": other, "role": "unknown"})

    asyncio.run(_run())


# (c)
def test_c_payouts_and_lines_refuse_duplicates_and_bad_values():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            payouts = f"{schema}.commission_payouts"
            lines = f"{schema}.commission_payout_lines"
            await _migrated_room(admin, schema)
            async with admin.begin() as conn:
                ids = await _seed_order_line(conn, schema, _OLD)
                ids["payout"] = await _insert(conn, payouts, **_payout(ids))
                await _insert(conn, lines, **_line(ids))
            await _refused(admin, payouts, "commission_payouts_user_id_period_month_key", _payout(ids))
            await _refused(admin, payouts, "commission_payouts_period_month_check",
                           _payout(ids, period_month=_date(2027, 2, 2)))
            await _refused(admin, payouts, "commission_payouts_total_amount_check",
                           _payout(ids, period_month=_date(2027, 3, 1), total_amount=-1))
            await _refused(admin, lines, "commission_payout_lines_order_id_role_key", _line(ids))
            for column in ("fixed_amount", "amount"):
                await _refused(admin, lines, f"commission_payout_lines_{column}_check",
                               _line(ids, role="order", **{column: -1}))
            await _refused(admin, lines, "commission_payout_lines_rate_check", _line(ids, role="order", rate=1.5))
            await _refused(admin, lines, "commission_payout_lines_role_check", _line(ids, role="sales"))
            await _refused(admin, lines, "commission_payout_lines_basis_check", _line(ids, role="order", basis="x"))

    asyncio.run(_run())


# (d)
def test_d_refund_shapes():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            rel = f"{schema}.order_refunds"
            await _migrated_room(admin, schema)
            async with admin.begin() as conn:
                ids = await _seed_order_line(conn, schema, _OLD)
                await _insert(conn, rel, **_refund(ids))
                await _insert(conn, rel, **_refund(ids, order_item_id=ids["item"], quantity=1))
                await _insert(conn, rel, **_refund(ids, reason_code="other", reason_note="架空の理由"))
            await _refused(admin, rel, "order_refunds_quantity_check", _refund(ids, quantity=1))
            await _refused(admin, rel, "order_refunds_quantity_check",
                           _refund(ids, order_item_id=ids["item"], quantity=0))
            await _refused(admin, rel, "order_refunds_amount_jpy_check", _refund(ids, amount_jpy=0))
            await _refused(admin, rel, "order_refunds_reason_note_check", _refund(ids, reason_code="other"))
            await _refused(admin, rel, "order_refunds_reason_note_check",
                           _refund(ids, reason_code="other", reason_note="   "))
            await _refused(admin, rel, "order_refunds_reason_code_check", _refund(ids, reason_code="x"))

    asyncio.run(_run())


# (e)
def test_e_return_shipment_items():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            shipments = f"{schema}.order_return_shipments"
            items = f"{schema}.order_return_shipment_items"
            await _migrated_room(admin, schema)
            async with admin.begin() as conn:
                ids = await _seed_order_line(conn, schema, _OLD)
                second = await _order_item(conn, schema, ids, ids["order"])
                shipment = await _insert(conn, shipments, tenant_id=_OLD, order_id=ids["order"], carrier="fedex")
                for item in (ids["item"], second):
                    await _insert(conn, items, tenant_id=_OLD, return_shipment_id=shipment, order_item_id=item,
                                  quantity=1)
                other = await _insert(conn, shipments, tenant_id=_OLD, order_id=ids["order"])
            row = {"tenant_id": _OLD, "return_shipment_id": shipment, "order_item_id": ids["item"], "quantity": 1}
            await _refused(admin, items, "order_return_shipment_items_shipment_id_order_item_id_key", row)
            await _refused(admin, items, "order_return_shipment_items_quantity_check",
                           {**row, "return_shipment_id": other, "quantity": 0})
            base = {"tenant_id": _OLD, "order_id": ids["order"]}
            await _refused(admin, shipments, "order_return_shipments_carrier_check", {**base, "carrier": "x"})
            await _refused(admin, shipments, "order_return_shipments_return_fee_jpy_check",
                           {**base, "return_fee_jpy": -1})

    asyncio.run(_run())


# (f)
def test_f_app_role_cannot_read_or_write_other_tenants_rows():
    async def _run():
        async with _database() as (admin, app):
            schema = f"tenant_{_OLD}"
            other_tenant = _OLD + 1000
            await _migrated_room(admin, schema)
            async with admin.begin() as conn:
                mine = await _seed_all_tables(conn, schema, _OLD)
                other = await _seed_all_tables(conn, schema, other_tenant)

            async def _as_mine(conn):
                await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(_OLD)})

            async with app.begin() as conn:
                assert (await conn.execute(text("SELECT current_user"))).scalar_one() == "salesanchor_app"
                await _as_mine(conn)
                for table in _NEW_TABLES:
                    seen = (await conn.execute(text(f"SELECT id FROM {schema}.{table}"))).scalars().all()
                    assert seen == [mine[table]], table
                    touched = await conn.execute(text(
                        f"UPDATE {schema}.{table} SET created_at = NOW() WHERE id = :i"), {"i": other[table]})
                    assert touched.rowcount == 0, table
            # 自分の行を会社2のものに付け替える書き込みも断られる（新しい行も同じ守り）
            for table in _NEW_TABLES:
                with pytest.raises(DBAPIError, match="row-level security"):
                    async with app.begin() as conn:
                        await _as_mine(conn)
                        await conn.execute(text(
                            f"UPDATE {schema}.{table} SET tenant_id = :t WHERE id = :i"),
                            {"t": other_tenant, "i": mine[table]})
            with pytest.raises(DBAPIError, match="row-level security"):
                async with app.begin() as conn:
                    await _as_mine(conn)
                    await _insert(conn, f"{schema}.tenant_commission_setting_versions",
                                  tenant_id=other_tenant, rates=json.dumps({}))

    asyncio.run(_run())


# (g)
def test_g_purchase_shipping_has_no_default_and_old_zeros_stay():
    async def _run():
        async with _database() as (admin, _app):
            schema = f"tenant_{_OLD}"
            rel = f"{schema}.order_purchase_details"
            async with admin.begin() as conn:
                await _strip(conn, schema)
                ids = await _seed_order_line(conn, schema, _OLD)
                old = await _insert(conn, rel, tenant_id=_OLD, order_id=ids["order"])
            await _migrate(admin)
            async with admin.begin() as conn:
                second = await _order(conn, schema, ids)
                new = await _insert(conn, rel, tenant_id=_OLD, order_id=second)
                values = dict((await conn.execute(text(f"SELECT id, purchase_shipping FROM {rel}"))).all())
                assert values[old] == 0 and values[new] is None

    asyncio.run(_run())


# (h)
def test_h_rooms_without_the_tables_are_skipped_and_tax_refund_defaults_to_true():
    async def _run():
        async with _database() as (admin, _app):
            await bootstrap_tenant_schema(admin, 984)  # 相手の表が一部だけの部屋にする

            async def _snapshot(conn) -> tuple[set, set]:
                columns = (await conn.execute(text(
                    "SELECT table_schema, table_name, column_name FROM information_schema.columns "
                    "WHERE table_schema IN ('tenant_983', 'tenant_984')"))).all()
                constraints = (await conn.execute(text(
                    "SELECT n.nspname, k.conname FROM pg_constraint k JOIN pg_namespace n ON n.oid = k.connamespace "
                    "WHERE n.nspname IN ('tenant_983', 'tenant_984')"))).all()
                return {tuple(r) for r in columns}, {tuple(r) for r in constraints}

            async with admin.begin() as conn:
                await conn.execute(text("CREATE SCHEMA tenant_983"))  # 空の部屋
                await _strip(conn, "tenant_984")
                await _strip(conn, f"tenant_{_OLD}")
                await conn.execute(text("ALTER TABLE tenant_984.order_commissions RENAME TO order_commissions_moved"))
                await conn.execute(text(
                    "ALTER TABLE public.tenant_settings DROP COLUMN IF EXISTS receives_tax_refund"))
                await conn.execute(text("INSERT INTO public.tenant_settings (tenant_id) VALUES (:a), (:b)"),
                                   {"a": _NEW, "b": _OLD})
                before = await _snapshot(conn)
            await _migrate(admin)
            async with admin.begin() as conn:
                assert await _snapshot(conn) == before
                assert (await conn.execute(text(
                    f"SELECT to_regclass('tenant_{_OLD}.order_refunds') IS NOT NULL"))).scalar_one()
                values = (await conn.execute(text(
                    "SELECT receives_tax_refund FROM public.tenant_settings"))).scalars().all()
                assert values == [True, True]

    asyncio.run(_run())
