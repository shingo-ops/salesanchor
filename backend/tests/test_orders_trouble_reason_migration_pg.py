"""注文のトラブルの理由の列（invoice-order-link 便2-DB2）の移行の PostgreSQL 試験。値はすべて架空。

使い捨て DB を試験ごとに作って消す。表の定義は tenant.py と本物の移行だけを使い、写しを持たない。
tenant_975 は新しい会社の作り方のまま、tenant_976 は列を外してから移行を流す。
(d) の tenant_977 は orders の無い部屋。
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

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

_ADMIN_URL = os.getenv("RLS_ADMIN_DATABASE_URL")
_MIGRATION = "20261229_120000_add_orders_trouble_reason.sql"
_NEW = 975
_OLD = 976


@asynccontextmanager
async def _database():
    """使い捨て DB に会社の部屋2つを作る。admin の engine を渡す。"""
    url = make_url(_ADMIN_URL)
    assert url.host in ("localhost", "127.0.0.1") and url.database == "jarvis_test_db"
    name = "order_trouble_" + uuid.uuid4().hex[:12]
    control = create_async_engine(url, isolation_level="AUTOCOMMIT")
    async with control.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin = create_async_engine(url.set(database=name))
    try:
        await bootstrap_tenant_schema(admin, _NEW)
        await bootstrap_tenant_schema(admin, _OLD)
        yield admin
    finally:
        await admin.dispose()
        async with control.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await control.dispose()


async def _strip(conn, schema: str) -> None:
    """移行が足す物を外して、移行の前の形にする（守りと説明は列と一緒に外れる）。"""
    await conn.execute(text(f"ALTER TABLE {schema}.orders DROP COLUMN trouble_reason"))


async def _migrate(admin) -> None:
    await _apply_migration(admin, _MIGRATION)
    await _apply_migration(admin, _MIGRATION)
    await admin.dispose()  # 列が変わるので、接続に残った準備済みの文を捨てる


async def _insert(conn, table: str, **values) -> int:
    columns = ", ".join(values)
    params = ", ".join(f":{c}" for c in values)
    return (await conn.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({params}) RETURNING id"), values)).scalar_one()


async def _seed_company(conn, schema: str, tenant_id: int) -> dict[str, int]:
    key = uuid.uuid4().hex[:8]
    lead = await _insert(conn, f"{schema}.leads", tenant_id=tenant_id, customer_name="架空")
    company = await _insert(conn, f"{schema}.companies", tenant_id=tenant_id, company_code=f"C-{key}",
                            lead_id=lead, name="架空商店")
    return {"tenant": tenant_id, "company": company}


async def _order(conn, schema: str, ids: dict[str, int], **over) -> int:
    row = {"tenant_id": ids["tenant"], "company_id": ids["company"], "order_number": "O-" + uuid.uuid4().hex[:12]}
    row.update(over)
    return await _insert(conn, f"{schema}.orders", **row)


async def _shape(conn, schema: str) -> dict[str, set]:
    """orders の列（型・空の可否・既定値・説明）と守り。列の並び順は比べない。"""
    queries = {
        "columns": "SELECT a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, "
                   "pg_get_expr(d.adbin, d.adrelid), col_description(c.oid, a.attnum) "
                   "FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped "
                   "LEFT JOIN pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum "
                   "WHERE c.oid = CAST(:t AS regclass)",
        "constraints": "SELECT conname, pg_get_constraintdef(oid), convalidated "
                       "FROM pg_constraint WHERE conrelid = CAST(:t AS regclass)",
    }
    shape = {}
    for key, sql in queries.items():
        rows = (await conn.execute(text(sql), {"t": f"{schema}.orders"})).all()
        shape[key] = {tuple(_neutral(v, schema) for v in r) for r in rows}
    return shape


def _neutral(value, schema: str):
    """部屋ごとに違って当たり前の部分（部屋の名前と、tenant_id の既定値）をそろえる。"""
    if not isinstance(value, str):
        return value
    if value == schema.removeprefix("tenant_"):
        return "TENANT"
    return value.replace(schema, "S")


# (a)
def test_a_migration_is_repeatable_and_matches_the_new_tenant_definition():
    async def _run():
        async with _database() as admin:
            async with admin.begin() as conn:
                fresh = await _shape(conn, f"tenant_{_NEW}")  # 新しい会社の作り方だけでそろう
                assert "trouble_reason" in {r[0] for r in fresh["columns"]}
                assert "chk_orders_trouble_reason" in {r[0] for r in fresh["constraints"]}
                await _strip(conn, f"tenant_{_OLD}")
                stripped = await _shape(conn, f"tenant_{_OLD}")
                assert stripped["columns"] != fresh["columns"]
                assert stripped["constraints"] != fresh["constraints"]
            await _migrate(admin)
            async with admin.begin() as conn:
                for schema in (f"tenant_{_OLD}", f"tenant_{_NEW}"):
                    got = await _shape(conn, schema)
                    for key in fresh:
                        assert got[key] ^ fresh[key] == set(), (schema, key)

    asyncio.run(_run())


# (b)
def test_b_existing_orders_are_unchanged():
    async def _run():
        async with _database() as admin:
            schema = f"tenant_{_OLD}"

            async def _rows(conn):
                rows = (await conn.execute(text(f"SELECT * FROM {schema}.orders ORDER BY id"))).mappings().all()
                return [dict(r) for r in rows]

            async with admin.begin() as conn:
                await _strip(conn, schema)
                ids = await _seed_company(conn, schema, _OLD)
                await _order(conn, schema, ids, notes="架空の備考", total_amount=300)
                await _order(conn, schema, ids, status="shipped")
                before = await _rows(conn)
            await _migrate(admin)
            async with admin.begin() as conn:
                after = await _rows(conn)
                assert len(after) == len(before) == 2
                assert [{k: v for k, v in r.items() if k != "trouble_reason"} for r in after] == before
                assert [r["trouble_reason"] for r in after] == [None, None]

    asyncio.run(_run())


# (c)
def test_c_trouble_reason_allowed_values():
    async def _run():
        async with _database() as admin:
            schema = f"tenant_{_OLD}"
            async with admin.begin() as conn:
                await _strip(conn, schema)  # 守りが移行の物であることを確かめるため
            await _migrate(admin)
            async with admin.begin() as conn:
                ids = await _seed_company(conn, schema, _OLD)
                for value in ("あ", "あ" * 1000, None):
                    order = await _order(conn, schema, ids, trouble_reason=value)
                    got = (await conn.execute(
                        text(f"SELECT trouble_reason FROM {schema}.orders WHERE id = :i"), {"i": order})).scalar_one()
                    assert got == value
            for value in ("", "   ", "あ" * 1001):
                with pytest.raises(IntegrityError, match="chk_orders_trouble_reason"):
                    async with admin.begin() as conn:
                        await _order(conn, schema, ids, trouble_reason=value)

    asyncio.run(_run())


# (d)
def test_d_rooms_without_orders_are_skipped():
    async def _run():
        async with _database() as admin:
            async with admin.begin() as conn:
                await conn.execute(text("CREATE SCHEMA tenant_977"))  # orders の無い部屋
                await _strip(conn, f"tenant_{_OLD}")
            await _migrate(admin)
            async with admin.begin() as conn:
                assert (await conn.execute(text("SELECT to_regclass('tenant_977.orders') IS NULL"))).scalar_one()
                assert "trouble_reason" in {r[0] for r in (await _shape(conn, f"tenant_{_OLD}"))["columns"]}

    asyncio.run(_run())
