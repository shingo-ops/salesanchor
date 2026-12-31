"""受信の訳のあやしい語の列（translation-growth PR2）の移行の PostgreSQL 試験。値はすべて架空。

使い捨て DB を試験ごとに作って消す。表の定義は tenant.py と本物の移行だけを使い、写しを持たない。
tenant_992 は新しい会社の作り方のまま、tenant_993 は列を外してから移行を流す。
(c) の tenant_994 は message_translations の無い部屋。
"""
from __future__ import annotations

import asyncio
import os
import uuid
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.rls_bootstrap import _apply_migration, bootstrap_tenant_schema

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

_ADMIN_URL = os.getenv("RLS_ADMIN_DATABASE_URL")
_MIGRATION = "20270101_100000_add_message_translations_flagged_terms.sql"
_NEW = 992
_OLD = 993


@asynccontextmanager
async def _database():
    """使い捨て DB に会社の部屋2つを作る。admin の engine を渡す。"""
    url = make_url(_ADMIN_URL)
    assert url.host in ("localhost", "127.0.0.1") and url.database == "jarvis_test_db"
    name = "translation_flags_" + uuid.uuid4().hex[:12]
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
    """移行が足す物を外して、移行の前の形にする（説明は列と一緒に外れる）。"""
    await conn.execute(text(f"ALTER TABLE {schema}.message_translations DROP COLUMN flagged_terms"))


async def _migrate(admin) -> None:
    await _apply_migration(admin, _MIGRATION)
    await _apply_migration(admin, _MIGRATION)
    await admin.dispose()  # 列が変わるので、接続に残った準備済みの文を捨てる


async def _shape(conn, schema: str) -> set:
    """message_translations の列（型・空の可否・既定値・説明）。列の並び順は比べない。"""
    rows = (await conn.execute(text(
        "SELECT a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, "
        "pg_get_expr(d.adbin, d.adrelid), col_description(c.oid, a.attnum) "
        "FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped "
        "LEFT JOIN pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum "
        "WHERE c.oid = CAST(:t AS regclass)"), {"t": f"{schema}.message_translations"})).all()
    # 既定値に含まれる部屋の名前は、部屋ごとに違って当たり前なのでそろえる
    return {tuple(v.replace(schema, "S") if isinstance(v, str) else v for v in r) for r in rows}


# (a)
def test_a_migration_is_repeatable_and_matches_the_new_tenant_definition():
    async def _run():
        async with _database() as admin:
            async with admin.begin() as conn:
                fresh = await _shape(conn, f"tenant_{_NEW}")  # 新しい会社の作り方だけでそろう
                added = [r for r in fresh if r[0] == "flagged_terms"]
                assert added == [("flagged_terms", "jsonb", False, None,
                                  "AIがあやしいと答えた語の並び（term・reason）。空は、この列ができる前の訳")]
                await _strip(conn, f"tenant_{_OLD}")
                assert await _shape(conn, f"tenant_{_OLD}") != fresh
            await _migrate(admin)
            async with admin.begin() as conn:
                for schema in (f"tenant_{_OLD}", f"tenant_{_NEW}"):
                    assert await _shape(conn, schema) ^ fresh == set(), schema

    asyncio.run(_run())


# (b)
def test_b_existing_translations_are_unchanged():
    async def _run():
        async with _database() as admin:
            schema = f"tenant_{_OLD}"

            async def _rows(conn):
                rows = (await conn.execute(text(f"SELECT * FROM {schema}.message_translations ORDER BY id"))).mappings().all()
                return [dict(r) for r in rows]

            async with admin.begin() as conn:
                await _strip(conn, schema)
                for message_id, confidence in (("fictional-1", 0.4), ("fictional-2", None)):
                    await conn.execute(text(
                        f"INSERT INTO {schema}.message_translations "
                        "(message_id, target_language, translated_text, tenant_id, confidence, original_language) "
                        "VALUES (:m, 'ja', '架空の訳', :t, :c, 'en')"),
                        {"m": message_id, "t": _OLD, "c": confidence})
                before = await _rows(conn)
            await _migrate(admin)
            async with admin.begin() as conn:
                after = await _rows(conn)
                assert len(after) == len(before) == 2
                assert [{k: v for k, v in r.items() if k != "flagged_terms"} for r in after] == before
                assert [r["flagged_terms"] for r in after] == [None, None]

    asyncio.run(_run())


# (c)
def test_c_rooms_without_message_translations_are_skipped():
    async def _run():
        async with _database() as admin:
            async with admin.begin() as conn:
                await conn.execute(text("CREATE SCHEMA tenant_994"))  # message_translations の無い部屋
                await _strip(conn, f"tenant_{_OLD}")
            await _migrate(admin)
            async with admin.begin() as conn:
                assert (await conn.execute(
                    text("SELECT to_regclass('tenant_994.message_translations') IS NULL"))).scalar_one()
                assert "flagged_terms" in {r[0] for r in await _shape(conn, f"tenant_{_OLD}")}

    asyncio.run(_run())
