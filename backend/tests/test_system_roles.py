"""owner / admin の権限を check 時に計算する部品と、新テナント作成の状態の単体試験（DB 不要）。

- compute_permission_keys: 保存済みの付与 ∪ システムロールの計算結果（和集合）。
- create_tenant_schema: phase 'B'。共通ロールの標準の値は test_shared_role_tables_pg.py が守る。
実関数 load_user_permissions を PostgreSQL で流す試験は test_permission_resolution_pg.py。
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.auth.system_roles import (
    ALL_ROLE_KEYS,
    ROLE_KEY_ADMIN,
    ROLE_KEY_MANAGER,
    ROLE_KEY_OWNER,
    SYSTEM_MANAGE_KEY,
    compute_permission_keys,
)
from app.services import tenant as tenant_service

ALL_KEYS = {"customers.view", "roles.update", SYSTEM_MANAGE_KEY, "zz.new_key"}


class TestComputePermissionKeys:
    def test_owner_gets_all_keys(self):
        assert compute_permission_keys(set(), {ROLE_KEY_OWNER}, ALL_KEYS) == ALL_KEYS

    def test_admin_gets_all_but_system_manage(self):
        result = compute_permission_keys(set(), {ROLE_KEY_ADMIN}, ALL_KEYS)
        assert result == ALL_KEYS - {SYSTEM_MANAGE_KEY}

    def test_admin_with_other_role_granting_system_manage_keeps_it(self):
        """5b: 保存済みの付与との和集合（今と同じ。他ロールの system.manage は残る）。"""
        result = compute_permission_keys({SYSTEM_MANAGE_KEY}, {ROLE_KEY_ADMIN}, ALL_KEYS)
        assert SYSTEM_MANAGE_KEY in result
        assert result == ALL_KEYS

    def test_admin_union_with_other_role_grants(self):
        result = compute_permission_keys({"customers.view"}, {ROLE_KEY_ADMIN}, ALL_KEYS)
        assert result == ALL_KEYS - {SYSTEM_MANAGE_KEY}

    def test_owner_wins_over_admin(self):
        result = compute_permission_keys(set(), {ROLE_KEY_OWNER, ROLE_KEY_ADMIN}, ALL_KEYS)
        assert result == ALL_KEYS

    def test_normal_role_returns_exactly_its_stored_grants(self):
        stored = {"customers.view"}
        assert compute_permission_keys(stored, set(), ALL_KEYS) == stored

    def test_new_key_reaches_owner_and_admin_without_stored_rows(self):
        assert "zz.new_key" in compute_permission_keys(set(), {ROLE_KEY_OWNER}, ALL_KEYS)
        assert "zz.new_key" in compute_permission_keys(set(), {ROLE_KEY_ADMIN}, ALL_KEYS)
        assert "zz.new_key" not in compute_permission_keys({"customers.view"}, set(), ALL_KEYS)

    def test_inputs_are_not_mutated(self):
        stored, system_keys = {"customers.view"}, {ROLE_KEY_ADMIN}
        compute_permission_keys(stored, system_keys, ALL_KEYS)
        assert stored == {"customers.view"} and system_keys == {ROLE_KEY_ADMIN}


class TestComputeRolePageKeys:
    """ロール画面の鍵（roles.*）は役割から計算で決まる（ADR-147 追補 2026-11-09）。"""

    ALL = ALL_ROLE_KEYS | {"customers.view", SYSTEM_MANAGE_KEY}

    def test_manager_gets_all_role_keys_even_without_stored_rows(self):
        result = compute_permission_keys({"customers.view"}, {ROLE_KEY_MANAGER}, self.ALL)
        assert ALL_ROLE_KEYS <= result
        assert "customers.view" in result
        assert SYSTEM_MANAGE_KEY not in result

    def test_manager_stored_role_keys_are_replaced_by_computed(self):
        result = compute_permission_keys({"roles.view"}, {ROLE_KEY_MANAGER}, self.ALL)
        assert result == ALL_ROLE_KEYS

    def test_other_roles_lose_stored_role_keys(self):
        stored = {"customers.view", "roles.view", "roles.update"}
        assert compute_permission_keys(stored, set(), self.ALL) == {"customers.view"}
        assert compute_permission_keys(stored, {"inspector"}, self.ALL) == {"customers.view"}

    def test_owner_and_admin_keep_all_role_keys(self):
        assert ALL_ROLE_KEYS <= compute_permission_keys(set(), {ROLE_KEY_OWNER}, self.ALL)
        assert ALL_ROLE_KEYS <= compute_permission_keys(set(), {ROLE_KEY_ADMIN}, self.ALL)

    def test_inputs_are_not_mutated(self):
        stored = {"roles.view"}
        compute_permission_keys(stored, {ROLE_KEY_MANAGER}, self.ALL)
        assert stored == {"roles.view"}


def _captured_sql(mock: AsyncMock) -> list[tuple[str, dict]]:
    calls = []
    for call in mock.await_args_list:
        statement = str(call.args[0]) if call.args else ""
        params = call.args[1] if len(call.args) > 1 else {}
        calls.append((statement, params))
    return calls


@pytest.mark.asyncio
async def test_create_tenant_schema_seeds_phase_b(monkeypatch):
    db = AsyncMock()
    ddl_db = AsyncMock()

    async def noop(*args, **kwargs):
        return None

    monkeypatch.setattr(tenant_service, "_execute_statements_preserving_do_blocks", noop)
    monkeypatch.setattr(tenant_service, "_META_PAGE_ROUTING_TRIGGER_SQL", "SELECT 1")
    db.execute = AsyncMock()
    ddl_db.execute = AsyncMock()
    savepoint = MagicMock()
    savepoint.__aenter__ = AsyncMock(return_value=None)
    savepoint.__aexit__ = AsyncMock(return_value=False)
    db.begin_nested = MagicMock(return_value=savepoint)

    await tenant_service.create_tenant_schema(db, 7, admin_db=ddl_db)

    settings_sql = [s for s, _ in _captured_sql(db.execute) if "INSERT INTO public.tenant_settings" in s]
    assert len(settings_sql) == 1
    assert "VALUES (:tid, 'B'" in settings_sql[0]
    assert "VALUES (:tid, 'A'" not in settings_sql[0]


def test_keys_not_grantable_keep_same():
    from app.routers.roles import _keys_not_grantable

    assert _keys_not_grantable({"a", "b"}, {"a", "b"}, set()) == set()


def test_keys_not_grantable_remove_one():
    from app.routers.roles import _keys_not_grantable

    assert _keys_not_grantable({"a"}, {"a", "b"}, set()) == set()


def test_keys_not_grantable_add_owned():
    from app.routers.roles import _keys_not_grantable

    assert _keys_not_grantable({"a", "c"}, {"a"}, {"c"}) == set()


def test_keys_not_grantable_add_not_owned():
    from app.routers.roles import _keys_not_grantable

    assert _keys_not_grantable({"a", "x"}, {"a"}, {"c"}) == {"x"}
