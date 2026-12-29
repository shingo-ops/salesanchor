"""テナント共有の在庫表設定の入力・権限・RLS契約。"""
from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.models import User
from app.schemas.inventory_settings import InventoryCustomCondition, InventorySharedSettings


def condition(**overrides):
    values = {"id": "condition-1", "name": "Current offers", "price_min": 100}
    values.update(overrides)
    return InventoryCustomCondition(**values)


def test_accepts_a_partial_condition_and_trims_its_name():
    result = condition(name="  Current offers  ")
    assert result.name == "Current offers"


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": "   "},
        {"price_min": None, "conditions": []},
        {"price_min": 200, "price_max": 100},
        {"qty_min": 2, "qty_max": 1},
        {"sort_field": "not-a-sort", "sort_dir": "asc"},
        {"sort_field": "name", "sort_dir": None},
    ],
)
def test_rejects_invalid_condition(overrides):
    with pytest.raises(ValidationError):
        condition(**overrides)


def test_accepts_own_stock_as_the_only_filter_and_reads_an_omitted_flag_as_false():
    assert condition(price_min=None, supplier_include_own=True).supplier_include_own is True
    assert condition().supplier_include_own is False
    with pytest.raises(ValidationError):
        condition(price_min=None, supplier_include_own=False)


def test_rejects_unknown_or_duplicate_hidden_columns():
    with pytest.raises(ValidationError):
        InventorySharedSettings(hidden_columns=["unknown"])
    with pytest.raises(ValidationError):
        InventorySharedSettings(hidden_columns=["mark", "mark"])


def test_rejects_more_than_six_conditions():
    with pytest.raises(ValidationError):
        InventorySharedSettings(
            custom_conditions=[condition(id=f"condition-{index}") for index in range(7)],
        )


class _Result:
    def __init__(self, row: dict[str, object] | None) -> None:
        self.row = row

    def mappings(self):
        return self

    def first(self):
        return self.row


class _SettingsDb:
    """共有設定routerのHTTP権限試験だけに使う、最小のDB代替。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def execute(self, stmt, params=None):
        self.calls.append((str(stmt), dict(params or {})))
        return _Result({"inventory_hidden_columns": [], "inventory_custom_conditions": []})

    async def commit(self) -> None:
        return None


def _user(*, tenant_id: int = 966) -> User:
    user = User()
    user.id = 321
    user.tenant_id = tenant_id
    user.is_super_admin = False
    user.role = "sales"
    user.is_active = True
    return user


@asynccontextmanager
async def _client(*, permissions: frozenset[str], db: _SettingsDb | None = None):
    """実router/dependencyを通し、認証と権限の戻り値だけを固定する。"""
    from app.auth.dependencies import get_current_tenant, get_current_user
    from app.database import get_db
    from app.routers import inventory_settings

    fake = db or _SettingsDb()

    async def _db():
        yield fake

    app = FastAPI()
    app.include_router(inventory_settings.router, prefix="/api/v1")
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_tenant] = lambda: 966
    app.dependency_overrides[get_current_user] = _user
    try:
        with (
            patch("app.auth.dependencies.load_user_permissions", AsyncMock(return_value=permissions)),
            patch("app.routers.inventory_settings.record_audit_log", AsyncMock()),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                yield client, fake
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_put_shared_settings_is_forbidden_without_manage_permission():
    async with _client(permissions=frozenset({"products.view"})) as (client, db):
        response = await client.put(
            "/api/v1/inventory/shared-settings",
            json={"hidden_columns": ["mark"], "custom_conditions": []},
        )

    assert response.status_code == 403
    assert db.calls == []


@pytest.mark.asyncio
async def test_get_shared_settings_is_forbidden_without_products_view_permission():
    async with _client(permissions=frozenset({"inventory.settings.manage"})) as (client, db):
        response = await client.get("/api/v1/inventory/shared-settings")

    assert response.status_code == 403
    assert db.calls == []


_ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")
_APP_PG_URL = os.getenv("RLS_TEST_DATABASE_URL")
_TENANT_A = 966
_TENANT_B = 967


@pytest.mark.asyncio
@pytest.mark.skipif(
    not _ADMIN_PG_URL or not _APP_PG_URL,
    reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / RLS_TEST_DATABASE_URL)。",
)
async def test_tenant_a_shared_settings_put_leaves_tenant_b_row_unchanged():
    """本物のFORCE RLS下でAのrouter書込みがB行へ届かないことを示す。"""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.auth.dependencies import set_tenant_context
    from app.routers.inventory_settings import put_settings
    from tests.rls_bootstrap import _apply_migration
    from tests.test_tenant_budget_settings_rls import _fresh

    async with _fresh() as (admin_engine, app_engine):
        await _apply_migration(admin_engine, "20261216_100000_add_inventory_shared_settings.sql")
        session = async_sessionmaker(app_engine, expire_on_commit=False)()
        try:
            await set_tenant_context(session, _TENANT_A)
            with patch("app.routers.inventory_settings.record_audit_log", AsyncMock()):
                await put_settings(
                    InventorySharedSettings(hidden_columns=["mark"]),
                    db=session,
                    tenant_id=_TENANT_A,
                    current_user=_user(tenant_id=_TENANT_A),
                )
        finally:
            await session.close()

        async with admin_engine.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        "SELECT tenant_id, inventory_hidden_columns::text "
                        "FROM public.tenant_settings "
                        "WHERE tenant_id IN (:a, :b) ORDER BY tenant_id"
                    ),
                    {"a": _TENANT_A, "b": _TENANT_B},
                )
            ).all()

    assert rows == [(_TENANT_A, json.dumps(["mark"])), (_TENANT_B, "[]")]


@pytest.mark.asyncio
@pytest.mark.skipif(
    not _ADMIN_PG_URL or not _APP_PG_URL,
    reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / RLS_TEST_DATABASE_URL)。",
)
async def test_unfiltered_update_as_tenant_a_only_touches_tenant_a_row():
    """WHEREなしのUPDATEでもFORCE RLSがB行を守ることを示す。"""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.auth.dependencies import set_tenant_context
    from tests.rls_bootstrap import _apply_migration
    from tests.test_tenant_budget_settings_rls import _fresh

    async with _fresh() as (admin_engine, app_engine):
        await _apply_migration(admin_engine, "20261216_100000_add_inventory_shared_settings.sql")
        session = async_sessionmaker(app_engine, expire_on_commit=False)()
        try:
            await set_tenant_context(session, _TENANT_A)
            result = await session.execute(
                text("UPDATE public.tenant_settings SET inventory_hidden_columns = '[\"note\"]'::jsonb")
            )
            await session.commit()
            affected = result.rowcount
        finally:
            await session.close()

        async with admin_engine.connect() as conn:
            row_b = (
                await conn.execute(
                    text(
                        "SELECT inventory_hidden_columns::text "
                        "FROM public.tenant_settings WHERE tenant_id = :b"
                    ),
                    {"b": _TENANT_B},
                )
            ).scalar_one()

    assert affected == 1
    assert row_b == "[]"


class _CommitTrackingDb(_SettingsDb):
    def __init__(self) -> None:
        super().__init__()
        self.commits = 0

    async def commit(self) -> None:
        self.commits += 1


@pytest.mark.asyncio
async def test_put_shared_settings_saves_audits_and_commits():
    db = _CommitTrackingDb()
    payload = {
        "hidden_columns": ["mark"],
        "custom_conditions": [
            {"id": "condition-1", "name": "Current offers", "price_min": 100},
        ],
    }
    audit = AsyncMock()
    reset = AsyncMock()
    async with _client(permissions=frozenset({"inventory.settings.manage"}), db=db) as (client, _db):
        with (
            patch("app.routers.inventory_settings.record_audit_log", audit),
            patch("app.routers.inventory_settings.reset_tenant_context", reset),
        ):
            response = await client.put("/api/v1/inventory/shared-settings", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["hidden_columns"] == ["mark"]
    assert [c["id"] for c in body["custom_conditions"]] == ["condition-1"]
    assert audit.await_count == 1
    assert db.commits == 1
    assert reset.await_count == 1


def test_collapse_fields_are_saved_and_default_when_omitted():
    saved = condition(collapse_method="balanced", collapse_price_diff=500, collapse_qty_diff=3, collapse_show_own=False)
    assert (saved.collapse_method, saved.collapse_price_diff, saved.collapse_qty_diff, saved.collapse_show_own) == (
        "balanced", 500, 3, False)
    omitted = condition()
    assert (omitted.collapse_method, omitted.collapse_price_diff, omitted.collapse_qty_diff, omitted.collapse_show_own) == (
        "none", 0, 0, True)


@pytest.mark.parametrize(
    "overrides",
    [
        {"collapse_price_diff": 10_000_001},
        {"collapse_qty_diff": -1},
        {"collapse_method": "x"},
    ],
)
def test_rejects_out_of_range_collapse_fields(overrides):
    with pytest.raises(ValidationError):
        condition(**overrides)


def test_accepts_collapse_method_as_the_only_filter():
    assert condition(price_min=None, collapse_method="cheapest").collapse_method == "cheapest"


@pytest.mark.asyncio
async def test_put_shared_settings_with_out_of_range_collapse_is_422():
    payload = {"hidden_columns": [], "custom_conditions": [
        {"id": "condition-1", "name": "Collapse", "collapse_method": "cheapest", "collapse_price_diff": 10_000_001},
    ]}
    async with _client(permissions=frozenset({"inventory.settings.manage"}), db=_CommitTrackingDb()) as (client, _db):
        response = await client.put("/api/v1/inventory/shared-settings", json=payload)
    assert response.status_code == 422


def test_rejects_oversized_condition_and_hidden_column_lists():
    with pytest.raises(ValidationError):
        condition(conditions=["x" * 41])
    with pytest.raises(ValidationError):
        condition(conditions=["ok"] * 51)
    with pytest.raises(ValidationError):
        condition(supplier_ids=list(range(201)))
    with pytest.raises(ValidationError):
        InventorySharedSettings(hidden_columns=["mark"] * 8)
    # 上限ちょうどは通る
    assert condition(conditions=["x" * 40] * 50, supplier_ids=list(range(200)))
