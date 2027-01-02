"""標準に戻す受け口・運営の標準の受け口・ロール一覧の2つの欄の HTTP 試験（ADR-1104・card-3-screens §3-9）。

SQLite の client で動かす。共通ロールは tenant_id を NULL にして入れる。
"""
from contextlib import ExitStack
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import text

from app.auth.dependencies import get_current_user
from app.main import app
from tests.conftest import _mock_user

OWN = 999
OTHER = 901


async def _insert_role(db, name, *, tenant_id, system_key=None, priority=10, code=None):
    res = await db.execute(
        text(
            "INSERT INTO roles (tenant_id, code, name, priority, is_system, system_key) "
            "VALUES (:t, :c, :n, :p, FALSE, :k) RETURNING id"
        ),
        {"t": tenant_id, "c": code, "n": name, "p": priority, "k": system_key},
    )
    return res.scalar_one()


async def _permission_id(db, key):
    return (await db.execute(text("SELECT id FROM permissions WHERE key = :k"), {"k": key})).scalar_one()


async def _grant(db, role_id, key, tenant_id=None):
    await db.execute(
        text("INSERT INTO role_permissions (role_id, tenant_id, permission_id) VALUES (:r, :t, :p)"),
        {"r": role_id, "t": tenant_id, "p": await _permission_id(db, key)},
    )


async def _mark(db, role_id, tenant_id):
    await db.execute(
        text("INSERT INTO role_permission_customizations (tenant_id, role_id) VALUES (:t, :r)"),
        {"t": tenant_id, "r": role_id},
    )


async def _act_as(db, role_id):
    await db.execute(text("DELETE FROM user_roles WHERE user_id = 999"))
    await db.execute(text("INSERT INTO user_roles (user_id, role_id) VALUES (999, :r)"), {"r": role_id})
    await db.commit()


async def _rows_of(db, role_id, tenant_id):
    res = await db.execute(
        text(
            "SELECT p.key FROM role_permissions rp JOIN permissions p ON p.id = rp.permission_id "
            "WHERE rp.role_id = :r AND rp.tenant_id IS :t"
        ),
        {"r": role_id, "t": tenant_id},
    )
    return {row[0] for row in res.fetchall()}


@pytest.fixture
async def data(db_session):
    """共通の営業・会社だけのロール・編集できるオーナーと、使っている会社を2社用意する。"""
    for tid in (OWN, OTHER):
        await db_session.execute(
            text("INSERT OR IGNORE INTO tenants (id, tenant_code, is_active) VALUES (:t, :c, 1)"),
            {"t": tid, "c": f"tenant_{tid}"},
        )
    ids = {
        "sales": await _insert_role(db_session, "営業", tenant_id=None, code="sales", priority=300),
        "shared_owner": await _insert_role(
            db_session, "共通オーナー", tenant_id=None, code="owner", system_key="owner", priority=1000
        ),
        "owner": await _insert_role(db_session, "自社の責任者", tenant_id=OWN, system_key="owner", priority=1000),
        "company": await _insert_role(db_session, "会社だけ", tenant_id=OWN, priority=10),
    }
    await _grant(db_session, ids["sales"], "customers.view")
    await _grant(db_session, ids["sales"], "leads.view")
    await _act_as(db_session, ids["owner"])
    return ids


async def _customize(db, role_id, tenant_id, key):
    await _mark(db, role_id, tenant_id)
    await _grant(db, role_id, key, tenant_id)
    await db.commit()


def _reset_url(role_id):
    return f"/api/v1/roles/{role_id}/permissions/reset"


def _standard_url(role_id):
    return f"/api/v1/super-admin/role-standards/{role_id}/permissions"


def _as_super_admin():
    user = _mock_user()
    user.is_super_admin = True
    app.dependency_overrides[get_current_user] = lambda: user


# ---------- 一覧の2つの欄 ----------

@pytest.mark.parametrize("query", ["?scope=role_page", ""])
async def test_list_has_shared_and_customized_flags(client, db_session, data, query):
    await _customize(db_session, data["sales"], OWN, "customers.view")
    res = await client.get(f"/api/v1/roles{query}")
    assert res.status_code == 200, res.text
    by_id = {r["id"]: r for r in res.json()}
    assert by_id[data["sales"]]["is_shared"] is True
    assert by_id[data["sales"]]["is_customized"] is True
    assert by_id[data["company"]]["is_shared"] is False
    assert by_id[data["company"]]["is_customized"] is False


async def test_other_company_mark_does_not_make_my_role_customized(client, db_session, data):
    await _customize(db_session, data["sales"], OTHER, "customers.view")
    res = await client.get("/api/v1/roles?scope=role_page")
    assert {r["id"]: r["is_customized"] for r in res.json()}[data["sales"]] is False


# ---------- 標準に戻す ----------

async def test_reset_returns_to_standard_and_records(client, db_session, data):
    await _customize(db_session, data["sales"], OWN, "dashboard.view")
    await _customize(db_session, data["sales"], OTHER, "dashboard.view")
    with patch("app.routers.roles.record_audit_log", AsyncMock()) as audit:
        res = await client.post(_reset_url(data["sales"]))
    assert res.status_code == 200, res.text
    assert await _rows_of(db_session, data["sales"], OWN) == set()
    assert await _rows_of(db_session, data["sales"], OTHER) == {"dashboard.view"}
    assert audit.await_count == 1
    kwargs = audit.await_args.kwargs
    assert kwargs["action"] == "reset_permissions"
    assert kwargs["old_data"] == {"permission_ids": [await _permission_id(db_session, "dashboard.view")]}
    assert sorted(kwargs["new_data"]["permission_ids"]) == sorted(
        [await _permission_id(db_session, "customers.view"), await _permission_id(db_session, "leads.view")]
    )


async def test_reset_when_already_standard_records_nothing(client, db_session, data):
    with patch("app.routers.roles.record_audit_log", AsyncMock()) as audit:
        res = await client.post(_reset_url(data["sales"]))
    assert res.status_code == 200, res.text
    assert res.json()["permission_count"] == 2
    assert audit.await_count == 0


async def test_reset_of_a_company_role_is_400(client, data):
    res = await client.post(_reset_url(data["company"]))
    assert res.status_code == 400
    assert res.json()["detail"] == "role_has_no_standard"


async def test_reset_of_an_unknown_role_is_404(client, data):
    res = await client.post(_reset_url(987654))
    assert res.status_code == 404
    assert res.json()["detail"] == "not_found:role"


async def test_reset_by_a_non_editor_is_403(client, db_session, data):
    await _act_as(db_session, data["company"])
    res = await client.post(_reset_url(data["sales"]))
    assert res.status_code == 403
    assert res.json()["detail"] == "role_permissions_edit_forbidden"


async def test_reset_of_a_hidden_role_is_403(client, data):
    res = await client.post(_reset_url(data["shared_owner"]))
    assert res.status_code == 403
    assert res.json()["detail"] == "role_permissions_not_editable_here"


async def test_reset_cannot_add_permissions_i_do_not_have(client, db_session, data):
    await _customize(db_session, data["sales"], OWN, "customers.view")
    with patch("app.routers.roles.load_user_permissions", AsyncMock(return_value=set())):
        res = await client.post(_reset_url(data["sales"]))
    assert res.status_code == 403
    assert "leads.view" in res.json()["detail"]
    assert await _rows_of(db_session, data["sales"], OWN) == {"customers.view"}


# ---------- 運営の一覧と保存 ----------

async def test_role_standards_are_for_super_admin_only(client, data):
    assert (await client.get("/api/v1/super-admin/role-standards")).status_code == 403
    res = await client.put(_standard_url(data["sales"]), json={"permission_ids": []})
    assert res.status_code == 403


async def test_role_standards_list_shows_counts(client, db_session, data):
    await _customize(db_session, data["sales"], OTHER, "dashboard.view")
    active = (await db_session.execute(text("SELECT count(*) FROM tenants WHERE is_active = 1"))).scalar_one()
    _as_super_admin()
    res = await client.get("/api/v1/super-admin/role-standards")
    assert res.status_code == 200, res.text
    items = {r["id"]: r for r in res.json()}
    assert data["company"] not in items
    assert data["shared_owner"] not in items
    sales = items[data["sales"]]
    assert sales["effective_tenant_count"] == active - 1
    assert sales["customized_tenant_count"] == 1
    assert sorted(sales["permission_ids"]) == sorted(
        [await _permission_id(db_session, "customers.view"), await _permission_id(db_session, "leads.view")]
    )


@pytest.fixture
def standard_spies():
    with ExitStack() as stack:
        audit = stack.enter_context(
            patch("app.routers.super_admin_role_standards.record_audit_log", AsyncMock())
        )
        clear = stack.enter_context(
            patch("app.routers.super_admin_role_standards.invalidate_all_permissions", AsyncMock())
        )
        yield audit, clear


async def test_saving_the_standard_writes_audit_and_clears_cache(client, db_session, data, standard_spies):
    audit, clear = standard_spies
    await _customize(db_session, data["sales"], OWN, "dashboard.view")
    ids = [await _permission_id(db_session, "customers.view")]
    _as_super_admin()
    res = await client.put(_standard_url(data["sales"]), json={"permission_ids": ids})
    assert res.status_code == 200, res.text
    assert res.json()["permission_ids"] == ids
    assert await _rows_of(db_session, data["sales"], None) == {"customers.view"}
    assert await _rows_of(db_session, data["sales"], OWN) == {"dashboard.view"}
    assert audit.await_count == 1
    assert audit.await_args.kwargs["action"] == "update_role_standard"
    assert clear.await_count == 1


async def test_saving_the_same_standard_writes_nothing(client, db_session, data, standard_spies):
    audit, clear = standard_spies
    ids = [await _permission_id(db_session, "leads.view"), await _permission_id(db_session, "customers.view")]
    _as_super_admin()
    res = await client.put(_standard_url(data["sales"]), json={"permission_ids": ids})
    assert res.status_code == 200, res.text
    assert audit.await_count == 0
    assert clear.await_count == 0


@pytest.mark.parametrize("target", ["company", "shared_owner", None])
async def test_saving_an_uneditable_role_is_404(client, data, standard_spies, target):
    _as_super_admin()
    role_id = data[target] if target else 987654
    res = await client.put(_standard_url(role_id), json={"permission_ids": []})
    assert res.status_code == 404
    assert res.json()["detail"] == "not_found:role"


async def test_saving_an_unknown_permission_is_400(client, data, standard_spies):
    _as_super_admin()
    res = await client.put(_standard_url(data["sales"]), json={"permission_ids": [987654]})
    assert res.status_code == 400
    assert res.json()["detail"] == "role_standard.unknown_permission"


async def test_saving_a_role_page_key_is_422(client, db_session, data, standard_spies):
    _as_super_admin()
    ids = [await _permission_id(db_session, "roles.view")]
    res = await client.put(_standard_url(data["sales"]), json={"permission_ids": ids})
    assert res.status_code == 422
    assert res.json()["detail"] == "role_page_keys_not_savable"


async def test_extra_fields_are_rejected(client, data, standard_spies):
    _as_super_admin()
    res = await client.put(_standard_url(data["sales"]), json={"permission_ids": [], "tenant_id": 1})
    assert res.status_code == 422
