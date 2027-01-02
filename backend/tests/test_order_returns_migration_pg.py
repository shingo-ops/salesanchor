"""返品の検品の列（order-returns 便4a）の移行の PostgreSQL 試験。値はすべて架空。

使い捨て DB を試験ごとに作って消す。表の定義は tenant.py と本物の移行だけを使い、写しを持たない。
tenant_978 は新しい会社の作り方のまま、tenant_979 は列を外してから移行を流す。
(d) の tenant_980 は order_item_returns の無い部屋。
"""
from __future__ import annotations

import asyncio
import os
import uuid
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.rls_bootstrap import _apply_migration, bootstrap_tenant_schema
from tests.test_order_allocations_migration_pg import _allocation, _insert, _seed_order_line

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

_ADMIN_URL = os.getenv("RLS_ADMIN_DATABASE_URL")
_MIGRATION = "20270102_210000_add_order_item_returns_inspection.sql"
_NEW = 978
_OLD = 979
_COLUMNS = ("is_loose", "voided_at", "voided_by")


@asynccontextmanager
async def _database():
    """使い捨て DB に会社の部屋2つを作る。admin の engine を渡す。"""
    url = make_url(_ADMIN_URL)
    assert url.host in ("localhost", "127.0.0.1") and url.database == "jarvis_test_db"
    name = "order_returns_" + uuid.uuid4().hex[:12]
    control = create_async_engine(url, isolation_level="AUTOCOMMIT")
    async with control.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin = create_async_engine(url.set(database=name))
    try:
        await bootstrap_tenant_schema(admin, _NEW)
        await bootstrap_tenant_schema(admin, _OLD)
        await _apply_migration(admin, "070_add_spreadsheet_phase.sql")
        yield admin
    finally:
        await admin.dispose()
        async with control.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await control.dispose()


async def _strip(conn, schema: str) -> None:
    """移行が足す物を外して、移行の前の形にする（守り・外部キー・説明は列と一緒に外れる）。"""
    for column in _COLUMNS:
        await conn.execute(text(f"ALTER TABLE {schema}.order_item_returns DROP COLUMN {column}"))


async def _migrate(admin) -> None:
    await _apply_migration(admin, _MIGRATION)
    await _apply_migration(admin, _MIGRATION)
    await admin.dispose()  # 列が変わるので、接続に残った準備済みの文を捨てる


async def _shape(conn, schema: str) -> dict[str, list]:
    """列（並び順どおり・型・空の可否・既定値・説明）と守り。"""
    queries = {
        "columns": "SELECT a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, "
                   "pg_get_expr(d.adbin, d.adrelid), col_description(c.oid, a.attnum) "
                   "FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped "
                   "LEFT JOIN pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum "
                   "WHERE c.oid = CAST(:t AS regclass) ORDER BY a.attnum",
        "constraints": "SELECT conname, pg_get_constraintdef(oid), convalidated "
                       "FROM pg_constraint WHERE conrelid = CAST(:t AS regclass) ORDER BY conname",
    }
    shape = {}
    for key, sql in queries.items():
        rows = (await conn.execute(text(sql), {"t": f"{schema}.order_item_returns"})).all()
        shape[key] = [tuple(v.replace(schema, "S") if isinstance(v, str) else v for v in r) for r in rows]
    return shape


# (a) 2回流しても同じ・新しい会社の形と移行の後の形が同じ
def test_a_migration_is_repeatable_and_matches_the_new_tenant_definition():
    async def _run():
        async with _database() as admin:
            async with admin.begin() as conn:
                fresh = await _shape(conn, f"tenant_{_NEW}")  # 新しい会社の作り方だけでそろう
                assert [r[0] for r in fresh["columns"]][-3:] == list(_COLUMNS)
                assert {"chk_order_item_returns_void", "order_item_returns_voided_by_fkey"} <= {
                    r[0] for r in fresh["constraints"]}
                await _strip(conn, f"tenant_{_OLD}")
                stripped = await _shape(conn, f"tenant_{_OLD}")
                assert stripped["columns"] != fresh["columns"]
                assert stripped["constraints"] != fresh["constraints"]
            await _migrate(admin)
            async with admin.begin() as conn:
                for schema in (f"tenant_{_OLD}", f"tenant_{_NEW}"):
                    assert await _shape(conn, schema) == fresh, schema

    asyncio.run(_run())


# (b) 既にある記録は変わらず、新しい列は初めの値になる
def test_b_existing_rows_keep_their_values():
    async def _run():
        async with _database() as admin:
            schema = f"tenant_{_OLD}"
            async with admin.begin() as conn:
                await _strip(conn, schema)
                ids = await _seed_order_line(conn, schema, _OLD)
                allocation = await _insert(conn, f"{schema}.order_item_allocations", **_allocation(ids))
                await _insert(conn, f"{schema}.order_item_returns", allocation_id=allocation, quantity=1,
                              disposition="discard", note="架空の備考")
            await _migrate(admin)
            async with admin.begin() as conn:
                row = (await conn.execute(text(
                    f"SELECT quantity, disposition, note, is_loose, voided_at, voided_by "
                    f"FROM {schema}.order_item_returns"))).one()
                assert tuple(row) == (1, "discard", "架空の備考", False, None, None)

    asyncio.run(_run())


# (c) 守りが効く
def test_c_void_guard_and_foreign_key():
    async def _run():
        async with _database() as admin:
            schema = f"tenant_{_OLD}"
            async with admin.begin() as conn:
                await _strip(conn, schema)  # 守りが移行の物であることを確かめるため
            await _migrate(admin)
            async with admin.begin() as conn:
                ids = await _seed_order_line(conn, schema, _OLD)
                allocation = await _insert(conn, f"{schema}.order_item_allocations", **_allocation(ids))
                user = (await conn.execute(text(
                    "INSERT INTO public.users (id) VALUES (999001) ON CONFLICT (id) DO UPDATE SET id = 999001 "
                    "RETURNING id"))).scalar_one()
                base = {"allocation_id": allocation, "quantity": 1, "disposition": "discard"}
                for extra in ({}, {"voided_at": _now()}, {"voided_at": _now(), "voided_by": user}):
                    await _insert(conn, f"{schema}.order_item_returns", **base, **extra)
            for extra, name in (
                ({"voided_by": user}, "chk_order_item_returns_void"),
                ({"voided_at": _now(), "voided_by": 999002}, "order_item_returns_voided_by_fkey"),
            ):
                with pytest.raises(IntegrityError, match=name):
                    async with admin.begin() as conn:
                        await _insert(conn, f"{schema}.order_item_returns", **base, **extra)

    asyncio.run(_run())


# (d) 表の無い部屋は飛ばす
def test_d_rooms_without_the_table_are_skipped():
    async def _run():
        async with _database() as admin:
            async with admin.begin() as conn:
                await conn.execute(text("CREATE SCHEMA tenant_980"))
                await _strip(conn, f"tenant_{_OLD}")
            await _migrate(admin)
            async with admin.begin() as conn:
                assert (await conn.execute(
                    text("SELECT to_regclass('tenant_980.order_item_returns') IS NULL"))).scalar_one()
                assert "is_loose" in {r[0] for r in (await _shape(conn, f"tenant_{_OLD}"))["columns"]}

    asyncio.run(_run())


def _now():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc)
