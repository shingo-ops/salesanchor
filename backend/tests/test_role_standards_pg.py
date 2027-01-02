"""全社共通の標準を直す・標準に戻すを実 PostgreSQL で確かめる（ADR-1104・card-3-screens §3-9）。

土台は test_role_store_pg.py（使い捨て DB・本物の移行・アプリの役割 salesanchor_app）。テストデータはすべて架空。
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.services import role_store
from tests.test_role_store_pg import (
    _A,
    _B,
    _USER_A,
    _USER_B,
    ADMIN_PG_URL,
    APP_PG_URL,
    _as,
    _assign_sales,
    _fresh,
    _keys,
    _own_rows,
    _permission_ids,
    _role_keys,
    _shared,
)

pytestmark = [
    pytest.mark.skipif(
        not ADMIN_PG_URL or not APP_PG_URL,
        reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / RLS_TEST_DATABASE_URL 未設定)。",
    ),
    pytest.mark.asyncio,
]

_TABLES = (
    "roles",
    "role_permissions",
    "role_permission_customizations",
    "user_roles",
    "role_allowed_tenants",
    "role_discord_links",
)


@pytest.fixture(autouse=True)
def bypass_permissions():
    """conftest.py の同名フィクスチャを上書きし、この試験では実関数を使う。"""
    yield


async def _save_standard(sessions, role_code: str, keys: list[str]):
    """運営の受け口を、会社 _A の super admin として呼ぶ。"""
    from app.routers.super_admin_role_standards import set_role_standard_permissions
    from app.schemas.role import RoleStandardPermissionAssign

    async with _as(sessions, _A) as db:
        role_id = await _shared(db, role_code)
        ids = await _permission_ids(db, *keys)
        user = SimpleNamespace(id=_USER_A, tenant_id=_A, is_super_admin=True)
        with patch("app.routers.super_admin_role_standards.record_audit_log", AsyncMock()) as audit, patch(
            "app.routers.super_admin_role_standards.invalidate_all_permissions", AsyncMock()
        ) as clear:
            response = await set_role_standard_permissions(
                role_id=role_id,
                data=RoleStandardPermissionAssign(permission_ids=ids),
                db=db,
                current_user=user,
            )
    return response, audit, clear


async def _company_rows(admin_engine) -> list[tuple]:
    async with admin_engine.connect() as conn:
        result = await conn.execute(
            text(
                "SELECT role_id, tenant_id, permission_id FROM public.role_permissions "
                "WHERE tenant_id IS NOT NULL ORDER BY 1, 2, 3"
            )
        )
        return [tuple(row) for row in result.fetchall()]


async def _customize_b(sessions, sales: int) -> None:
    async with _as(sessions, _B) as db:
        await role_store.replace_role_permissions(
            db, _B, sales, await _permission_ids(db, "dashboard.view"), _USER_B
        )


async def test_adding_to_the_standard_reaches_only_unmarked_companies():
    async with _fresh() as (admin_engine, sessions):
        sales = await _assign_sales(sessions)
        await _customize_b(sessions, sales)
        before = await _company_rows(admin_engine)
        standard = await _role_keys(sessions, _A, sales)
        assert "leads.delete" not in standard

        _response, audit, clear = await _save_standard(sessions, "sales", sorted(standard | {"leads.delete"}))

        assert "leads.delete" in await _keys(sessions, _A, _USER_A)
        assert await _keys(sessions, _B, _USER_B) == {"dashboard.view"}
        assert await _company_rows(admin_engine) == before
        assert audit.await_count == 1 and clear.await_count == 1


async def test_removing_from_the_standard_reaches_only_unmarked_companies():
    async with _fresh() as (admin_engine, sessions):
        sales = await _assign_sales(sessions)
        await _customize_b(sessions, sales)
        before = await _company_rows(admin_engine)
        standard = await _role_keys(sessions, _A, sales)
        removed = "dashboard.view"
        assert removed in standard

        await _save_standard(sessions, "sales", sorted(standard - {removed}))

        assert removed not in await _keys(sessions, _A, _USER_A)
        assert await _keys(sessions, _B, _USER_B) == {removed}
        assert await _company_rows(admin_engine) == before


async def test_saving_the_same_standard_records_nothing():
    async with _fresh() as (_admin, sessions):
        async with _as(sessions, _A) as db:
            sales = await _shared(db, "sales")
        standard = await _role_keys(sessions, _A, sales)
        _response, audit, clear = await _save_standard(sessions, "sales", sorted(standard))
        assert audit.await_count == 0 and clear.await_count == 0


async def test_company_counts_follow_the_companies_and_context_returns():
    async with _fresh() as (admin_engine, sessions):
        sales = await _assign_sales(sessions)
        await _customize_b(sessions, sales)
        async with _as(sessions, _A) as db:
            admin_role = await _shared(db, "admin")
        async with _as(sessions, 4) as db:
            await role_store.replace_role_permissions(
                db, 4, admin_role, await _permission_ids(db, "dashboard.view"), None
            )
        async with admin_engine.connect() as conn:
            active = (await conn.execute(text("SELECT count(*) FROM public.tenants WHERE is_active"))).scalar_one()

        async with _as(sessions, _A) as db:
            counts = await role_store.standard_tenant_counts(db, _A, [sales, admin_role])
            current = (await db.execute(text("SELECT current_setting('app.tenant_id')"))).scalar_one()
        assert counts[sales] == (active - 1, 1)
        # システム管理者は会社 1・4 だけが使える
        assert counts[admin_role] == (1, 1)
        assert current == str(_A)

        # 使っていない会社は数えない
        async with admin_engine.begin() as conn:
            await conn.execute(text("UPDATE public.tenants SET is_active = FALSE WHERE id = :t"), {"t": _B})
        async with _as(sessions, _A) as db:
            counts = await role_store.standard_tenant_counts(db, _A, [sales])
        assert counts[sales] == (active - 1, 0)


async def test_reset_returns_to_the_current_standard_and_keeps_other_companies():
    async with _fresh() as (_admin, sessions):
        sales = await _assign_sales(sessions)
        await _customize_b(sessions, sales)
        async with _as(sessions, _A) as db:
            await role_store.replace_role_permissions(
                db, _A, sales, await _permission_ids(db, "customers.view"), _USER_A
            )
        async with _as(sessions, 4) as db:
            standard = set((await role_store.standard_permission_ids_and_keys(db, sales)).values())
        async with _as(sessions, _B) as db:
            await role_store.reset_to_standard(db, _B, sales)

        assert await _own_rows(sessions, _B, sales) == (0, 0)
        assert await _role_keys(sessions, _B, sales) == standard
        assert await _own_rows(sessions, _A, sales) == (1, 1)
        assert await _role_keys(sessions, _A, sales) == {"customers.view"}


async def test_standard_cannot_be_written_without_the_operator_mark():
    async with _fresh() as (_admin, sessions):
        async with _as(sessions, _A) as db:
            sales = await _shared(db, "sales")
        standard = await _role_keys(sessions, _A, sales)
        async with _as(sessions, _A) as db:
            added = await _permission_ids(db, *sorted(standard | {"leads.delete"}))
            with pytest.raises(DBAPIError):
                await role_store.replace_standard_permissions(db, sales, added)
            await db.rollback()
        # 外すだけの書き込みは、表の守りで 1 行も対象にならない
        async with _as(sessions, _A) as db:
            await role_store.replace_standard_permissions(db, sales, [])
        assert await _role_keys(sessions, _A, sales) == standard


async def test_six_tables_force_row_level_security():
    async with _fresh() as (admin_engine, _sessions):
        async with admin_engine.connect() as conn:
            for table in _TABLES:
                row = (
                    await conn.execute(
                        text(
                            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
                            "WHERE oid = to_regclass(:name)"
                        ),
                        {"name": f"public.{table}"},
                    )
                ).one()
                assert tuple(row) == (True, True), table
