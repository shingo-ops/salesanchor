"""ロールを全社1か所に置く6表と、標準の値の元の DB の試験（role-shared-master 便1。card-1-tables §3-6）。

PG（CI の使い捨て DB。pg fixture。見え方はアプリの役割 salesanchor_app で確かめる）。表は本物の migration を流して作る。
テストデータはすべて架空。使い捨ての DB は試験の後に fixture が DB ごと消す。
会社 999・998 は架空の会社、会社 1・4 はシステム管理者を使える会社。
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import psycopg2
import pytest
from sqlalchemy.engine import make_url

from tests.test_tcg_work_matching_integration import MIGRATIONS
from tests.test_tcg_work_matching_integration import pg as pg  # noqa: F401  fixture

needs_ci_pg = pytest.mark.skipif(
    os.getenv("GITHUB_ACTIONS") != "true" or not os.getenv("RLS_TEST_DATABASE_URL"),
    reason="Disposable CI PostgreSQL service and app role required",
)

REPO = Path(__file__).resolve().parents[2]
NEW_MIGRATION = "20270102_200000_create_shared_role_tables.sql"
PERMISSIONS_MIGRATION = "002_add_permissions_master.sql"
SEED_SQL = REPO / "scripts" / "db" / "seed_shared_roles.sql"
EFFECTIVE_SQL = REPO / "docs" / "handoff" / "role-shared-master" / "proof" / "03-effective.sql"
RLS_CHECK_SCRIPT = REPO / "scripts" / "check_public_tenant_rls.py"

TABLES = (
    "roles",
    "role_permissions",
    "role_permission_customizations",
    "user_roles",
    "role_discord_links",
    "role_allowed_tenants",
)
# 付け先の表（引き金が「その会社で使えるロールか」を見る4表）
ATTACH_TABLES = ("user_roles", "role_permissions", "role_permission_customizations", "role_discord_links")

UNIQUE_VIOLATION = "23505"
CHECK_VIOLATION = "23514"
DENIED = "42501"

ROLE_CODES = {
    "オーナー": "owner",
    "システム管理者": "admin",
    "マネージャー": "manager",
    "営業": "sales",
    "CS": "cs",
    "仕入れ": "purchasing",
    "発送": "shipping",
}


def _expected(name, color, priority, is_system, system_key, permissions, description):
    return {
        "name": name, "color": color, "priority": priority, "is_system": is_system,
        "system_key": system_key, "permissions": permissions, "description": description,
    }  # fmt: skip


# 標準の値の元（scripts/db/seed_shared_roles.sql）が入れるはずの値。ファイルと別に試験の中に書く
EXPECTED_ROLES = (
    _expected("オーナー", "#6366f1", 1000, True, "owner", "ALL", "テナントの全権限を持つシステムロール"),
    _expected("システム管理者", "#a855f7", 900, True, "admin", "ALL_EXCEPT_SYSTEM_MANAGE",
              "システム設定以外の全機能を管理する管理者"),
    _expected("マネージャー", "#3b82f6", 500, False, "manager", [
        "dashboard.view", "reports.view", "reports.export",
        "customers.view", "customers.update",
        "leads.view", "leads.create", "leads.update", "leads.delete", "leads.convert",
        "leads.discord_invite", "leads.discord_resync", "leads.discord_remove_channel",
        "leads.discord_kick", "leads.discord_ban",
        "deals.view", "deals.update",
        "orders.view", "orders.confirm_purchase", "orders.view_cost",
        "teams.view", "teams.manage_members",
        "products.view",
        "quotes.view", "quotes.update", "quotes.approve",
        "invoices.view", "invoices.update",
        "shipping.view", "shipping.calculate",
        "suppliers.view",
        "purchase_orders.view", "purchase_orders.create", "purchase_orders.update", "purchase_orders.receive",
        "notifications.view",
        "staff_reports.view_own", "staff_reports.view_team", "staff_reports.create", "staff_reports.review",
        "archive.view",
        "goals.view", "goals.edit",
    ], "チーム単位でリードや案件を統括するマネージャー"),
    _expected("営業", "#22c55e", 300, False, None, [
        "dashboard.view", "reports.view",
        "customers.view", "customers.create", "customers.update",
        "leads.view", "leads.create", "leads.update", "leads.convert",
        "leads.discord_invite", "leads.discord_resync",
        "deals.view", "deals.create", "deals.update",
        "orders.view", "orders.create", "orders.update",
        "products.view",
        "quotes.view", "quotes.create", "quotes.update",
        "invoices.view", "invoices.create",
        "shipping.view", "shipping.calculate",
        "suppliers.view",
        "purchase_orders.view", "purchase_orders.create",
        "staff_reports.view_own", "staff_reports.create",
        "goals.view",
    ], "顧客獲得から受注までを担当する営業担当者"),
    _expected("CS", "#f97316", 300, False, None, [
        "dashboard.view", "reports.view",
        "customers.view", "customers.update",
        "leads.view",
        "deals.view",
        "orders.view",
        "teams.view",
        "products.view",
        "quotes.view",
        "invoices.view",
        "shipping.view",
        "staff_reports.view_own", "staff_reports.create",
        "goals.view",
    ], "顧客からの問い合わせ対応を担当するカスタマーサポート"),
    _expected("仕入れ", "#06b6d4", 450, False, None, [
        "dashboard.view", "reports.view",
        "orders.view", "orders.confirm_purchase", "orders.view_cost",
        "products.view",
        "suppliers.view", "suppliers.create", "suppliers.update",
        "purchase_orders.view", "purchase_orders.create",
        "purchase_orders.update", "purchase_orders.receive",
        "staff_reports.view_own", "staff_reports.create",
        "goals.view",
    ], "仕入先管理と発注業務を担当する仕入れ担当者"),
    _expected("発送", "#84cc16", 350, False, None, [
        "dashboard.view", "reports.view",
        "products.view",
        "orders.view", "orders.update",
        "shipping.view", "shipping.calculate", "shipping.manage",
        "staff_reports.view_own", "staff_reports.create",
        "goals.view",
    ], "受注後の梱包・出荷・配送を担当する発送担当者"),
)


def _app_conn(conn):
    """アプリの役割 salesanchor_app で同じ使い捨て DB へつなぐ。"""
    app_url = make_url(os.environ["RLS_TEST_DATABASE_URL"]).set(database=conn.info.dbname)
    return psycopg2.connect(
        dbname=app_url.database, host=app_url.host, port=app_url.port,
        user=app_url.username, password=app_url.password,
    )  # fmt: skip


def _setup(conn):
    """管理者の接続で、新しい migration を 2 回流し（冪等）、会社 999・998・1・4 を用意する。"""
    cur = conn.cursor()
    cur.execute("SELECT to_regclass('public.permissions') IS NULL")
    if cur.fetchone()[0]:
        cur.execute((MIGRATIONS / PERMISSIONS_MIGRATION).read_text())
    sql_text = (MIGRATIONS / NEW_MIGRATION).read_text()
    cur.execute(sql_text)
    cur.execute(sql_text)
    for tenant in (999, 998, 1, 4):
        cur.execute(
            "INSERT INTO public.tenants (id, tenant_code, tenant_name, company_name) "
            "VALUES (%s, %s, 'Test Tenant', 'Test Tenant') ON CONFLICT (id) DO NOTHING",
            (tenant, f"tenant_{tenant:03d}"),
        )
    cur.execute("GRANT SELECT ON public.permissions, public.tenants TO salesanchor_app")
    return cur


def _ctx(acur, *, tenant=None, operator=False):
    if tenant is not None:
        acur.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant),))
    if operator:
        acur.execute("SELECT set_config('app.is_operator', 'true', true)")


def _fails(conn, code, action):
    """action が pgcode=code で断られることを確かめ、取引を巻き戻す（autocommit の接続では何もしない）。"""
    with pytest.raises(psycopg2.Error) as exc_info:
        action()
    assert exc_info.value.pgcode == code, str(exc_info.value)
    conn.rollback()


def _role(cur, tenant, name, *, code=None):
    cur.execute(
        "INSERT INTO public.roles (tenant_id, code, name) VALUES (%s, %s, %s) RETURNING id", (tenant, code, name)
    )
    return cur.fetchone()[0]


def _perm(cur, key="dashboard.view"):
    cur.execute("SELECT id FROM public.permissions WHERE key = %s", (key,))
    return cur.fetchone()[0]


def _attach(cur, table, tenant, role, perm):
    """4 つの付け先の表と、使える会社の一覧へ 1 行足す。"""
    statements = {
        "user_roles": ("(tenant_id, role_id, user_id) VALUES (%s, %s, 5)", (tenant, role)),
        "role_permissions": ("(tenant_id, role_id, permission_id) VALUES (%s, %s, %s)", (tenant, role, perm)),
        "role_permission_customizations": ("(tenant_id, role_id) VALUES (%s, %s)", (tenant, role)),
        "role_discord_links": ("(tenant_id, role_id, discord_role_id) VALUES (%s, %s, %s)",
                               (tenant, role, f"fake-{tenant}-{role}")),
        "role_allowed_tenants": ("(tenant_id, role_id) VALUES (%s, %s)", (tenant, role)),
    }  # fmt: skip
    columns, params = statements[table]
    cur.execute(f"INSERT INTO public.{table} {columns}", params)


def _count(cur, table, tenant, role):
    column = "id" if table == "roles" else "role_id"
    cur.execute(
        f"SELECT count(*) FROM public.{table} WHERE {column} = %s AND tenant_id IS NOT DISTINCT FROM %s",
        (role, tenant),
    )
    return cur.fetchone()[0]


UPDATES = {
    "roles": "color = '#000000'",
    "role_permissions": "permission_id = permission_id",
    "role_permission_customizations": "updated_by = 1",
    "user_roles": "assigned_by = 1",
    "role_discord_links": "discord_role_id = discord_role_id",
    "role_allowed_tenants": "tenant_id = tenant_id",
}


def _update(cur, table, tenant, role):
    column = "id" if table == "roles" else "role_id"
    cur.execute(
        f"UPDATE public.{table} SET {UPDATES[table]} WHERE {column} = %s AND tenant_id IS NOT DISTINCT FROM %s",
        (role, tenant),
    )
    return cur.rowcount


def _delete(cur, table, tenant, role):
    column = "id" if table == "roles" else "role_id"
    cur.execute(
        f"DELETE FROM public.{table} WHERE {column} = %s AND tenant_id IS NOT DISTINCT FROM %s", (role, tenant)
    )
    return cur.rowcount


def _shape(cur):
    """列・決まり・索引・方針・引き金の数。"""
    shape = []
    for query in (
        "SELECT count(*) FROM information_schema.columns WHERE table_schema = 'public' AND table_name = ANY(%s)",
        "SELECT count(*) FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE t.relnamespace = 'public'::regnamespace AND t.relname = ANY(%s)",
        "SELECT count(*) FROM pg_indexes WHERE schemaname = 'public' AND tablename = ANY(%s)",
        "SELECT count(*) FROM pg_policies WHERE schemaname = 'public' AND tablename = ANY(%s)",
        "SELECT count(*) FROM pg_trigger g JOIN pg_class t ON t.oid = g.tgrelid "
        "WHERE t.relnamespace = 'public'::regnamespace AND t.relname = ANY(%s) AND NOT g.tgisinternal",
    ):
        cur.execute(query, (list(TABLES),))
        shape.append(cur.fetchone()[0])
    return shape


@needs_ci_pg
def test_migration_is_repeatable_and_inserts_no_rows(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    before = _shape(cur)
    cur.execute((MIGRATIONS / NEW_MIGRATION).read_text())
    assert _shape(cur) == before
    assert before[3] == 24  # 6 表 × 4 操作
    assert before[4] == 4
    for table in TABLES:
        cur.execute(f"SELECT count(*) FROM public.{table}")
        assert cur.fetchone()[0] == 0, table
    cur.execute("SELECT nextval('public.roles_shared_id_seq')")
    assert cur.fetchone()[0] == 100001


@needs_ci_pg
def test_visibility_and_writes_by_tenant(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    perm = _perm(cur)
    shared = _role(cur, None, "shared role", code="fake_shared")
    own_roles = {999: _role(cur, 999, "role A"), 998: _role(cur, 998, "role B")}
    # 表ごとの (会社の番号, ロール) の行。roles は行そのもの、ほかは共通ロールに付けた行
    rows = {table: [999, 998] for table in TABLES}
    rows["roles"] = [999, 998, None]
    rows["role_permissions"] = [999, 998, None]
    for table in TABLES[1:]:
        for tenant in rows[table]:
            _attach(cur, table, tenant, shared, perm)

    def role_of(table, tenant):
        if table == "roles":
            return shared if tenant is None else own_roles[tenant]
        return shared

    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        acur.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        assert acur.fetchone() == (False, False)
        app_conn.rollback()

        for own, other in ((999, 998), (998, 999)):
            for table in TABLES:
                readable_all = table == "role_allowed_tenants"
                writable = table != "role_allowed_tenants"
                _ctx(acur, tenant=own)
                assert _count(acur, table, own, role_of(table, own)) == 1, table
                assert _count(acur, table, other, role_of(table, other)) == (1 if readable_all else 0), table
                if None in rows[table]:
                    assert _count(acur, table, None, shared) == 1, table
                    assert _update(acur, table, None, shared) == 0, table
                    assert _delete(acur, table, None, shared) == 0, table
                assert _update(acur, table, other, role_of(table, other)) == 0, table
                assert _delete(acur, table, other, role_of(table, other)) == 0, table
                assert _update(acur, table, own, role_of(table, own)) == (1 if writable else 0), table
                assert _delete(acur, table, own, role_of(table, own)) == (1 if writable else 0), table
                app_conn.rollback()

        # 他社の行・共通の行は足せない（998 は共通ロールを使える会社なので、断るのは表の守り）
        for table in TABLES[1:]:
            _ctx(acur, tenant=999)
            _fails(app_conn, DENIED, lambda: _attach(acur, table, 998, shared, perm))
        _ctx(acur, tenant=999)
        _fails(app_conn, DENIED, lambda: _role(acur, 998, "into B"))
        _ctx(acur, tenant=999)
        _fails(app_conn, DENIED, lambda: _role(acur, None, "as shared", code="fake_other"))
        _ctx(acur, tenant=999)
        _fails(app_conn, DENIED, lambda: _attach(acur, "role_permissions", None, shared, _perm(cur, "leads.view")))
        _ctx(acur, tenant=999)
        _fails(app_conn, DENIED, lambda: _attach(acur, "role_allowed_tenants", 999, own_roles[999], perm))

        # 自社の行は足せる
        _ctx(acur, tenant=999)
        new_role = _role(acur, 999, "new role")
        for table in ATTACH_TABLES:
            _attach(acur, table, 999, new_role, perm)
        app_conn.rollback()

        # 運営の印: 共通の行と使える会社の一覧を書ける。会社の行は書けない
        _ctx(acur, operator=True)
        new_shared = _role(acur, None, "operator role", code="fake_operator")
        _attach(acur, "role_permissions", None, new_shared, perm)
        _attach(acur, "role_allowed_tenants", 999, new_shared, perm)
        assert _update(acur, "roles", None, shared) == 1
        assert _update(acur, "role_permissions", None, shared) == 1
        assert _update(acur, "role_allowed_tenants", 999, new_shared) == 1
        assert _delete(acur, "role_allowed_tenants", 999, new_shared) == 1
        assert _update(acur, "roles", 999, own_roles[999]) == 0
        assert _delete(acur, "role_permissions", None, shared) == 1
        app_conn.rollback()
        _ctx(acur, operator=True)
        _fails(app_conn, DENIED, lambda: _role(acur, 999, "operator into A"))
    finally:
        app_conn.close()


@needs_ci_pg
def test_no_context_sees_only_shared_rows(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    perm = _perm(cur)
    shared = _role(cur, None, "shared role", code="fake_shared")
    own = _role(cur, 999, "role A")
    for table in ATTACH_TABLES:
        _attach(cur, table, 999, own, perm)
    _attach(cur, "role_permissions", None, shared, perm)
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        acur.execute("SELECT id FROM public.roles")
        assert [r[0] for r in acur.fetchall()] == [shared]
        acur.execute("SELECT tenant_id FROM public.role_permissions")
        assert acur.fetchall() == [(None,)]
        for table in ("role_permission_customizations", "user_roles", "role_discord_links"):
            acur.execute(f"SELECT count(*) FROM public.{table}")
            assert acur.fetchone()[0] == 0, table
        app_conn.rollback()
        _fails(app_conn, DENIED, lambda: _role(acur, 999, "no context"))
        _fails(app_conn, DENIED, lambda: _role(acur, None, "no context", code="fake_none"))
        for table in ("role_permission_customizations", "user_roles", "role_discord_links"):
            _fails(app_conn, DENIED, lambda: _attach(acur, table, 999, shared, perm))
        _fails(app_conn, DENIED, lambda: _attach(acur, "role_permissions", None, shared, _perm(cur, "leads.view")))
    finally:
        app_conn.close()


@needs_ci_pg
def test_unusable_role_cannot_be_attached(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    perm = _perm(cur)
    admin_role = _role(cur, None, "fake admin", code="fake_admin")
    for tenant in (1, 4):
        _attach(cur, "role_allowed_tenants", tenant, admin_role, perm)
    other_role = _role(cur, 998, "role B")
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        for table in ATTACH_TABLES:
            for role in (other_role, admin_role):
                _ctx(acur, tenant=999)
                _fails(app_conn, CHECK_VIOLATION, lambda: _attach(acur, table, 999, role, perm))
            for tenant in (1, 4):
                _ctx(acur, tenant=tenant)
                _attach(acur, table, tenant, admin_role, perm)
                app_conn.rollback()
    finally:
        app_conn.close()
    # 管理者の接続（RLS を通らない）でも、他社のロールと、標準の権限への会社のロールは断られる
    for table in ATTACH_TABLES:
        _fails(conn, CHECK_VIOLATION, lambda: _attach(cur, table, 999, other_role, perm))
    _fails(conn, CHECK_VIOLATION, lambda: _attach(cur, "role_permissions", None, other_role, perm))


@needs_ci_pg
def test_role_uniqueness_and_code_rules(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    _role(cur, None, "same name", code="fake_one")
    _fails(conn, UNIQUE_VIOLATION, lambda: _role(cur, None, "same name", code="fake_two"))
    _fails(conn, UNIQUE_VIOLATION, lambda: _role(cur, None, "other name", code="fake_one"))
    _role(cur, 999, "same name")
    _fails(conn, UNIQUE_VIOLATION, lambda: _role(cur, 999, "same name"))
    _role(cur, 998, "same name")
    _fails(conn, CHECK_VIOLATION, lambda: _role(cur, None, "no code"))
    _fails(conn, CHECK_VIOLATION, lambda: _role(cur, 999, "with code", code="fake_three"))


@needs_ci_pg
def test_standard_permission_pair_is_unique(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    perm = _perm(cur)
    shared = _role(cur, None, "shared role", code="fake_shared")
    _attach(cur, "role_permissions", None, shared, perm)
    _fails(conn, UNIQUE_VIOLATION, lambda: _attach(cur, "role_permissions", None, shared, perm))
    _attach(cur, "role_permissions", 999, shared, perm)
    _fails(conn, UNIQUE_VIOLATION, lambda: _attach(cur, "role_permissions", 999, shared, perm))


@needs_ci_pg
def test_deleting_tenant_keeps_shared_rows(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    perm = _perm(cur)
    shared = _role(cur, None, "shared role", code="fake_shared")
    _attach(cur, "role_permissions", None, shared, perm)
    for tenant in (999, 998):
        role = _role(cur, tenant, "company role")
        for table in ATTACH_TABLES:
            _attach(cur, table, tenant, role, perm)
        _attach(cur, "role_allowed_tenants", tenant, shared, perm)

    cur.execute("DELETE FROM public.tenants WHERE id = 998")

    for table in TABLES:
        cur.execute(f"SELECT DISTINCT tenant_id FROM public.{table}")
        tenants = {r[0] for r in cur.fetchall()}
        assert 998 not in tenants, table
        assert 999 in tenants, table
    assert _count(cur, "roles", None, shared) == 1
    assert _count(cur, "role_permissions", None, shared) == 1


def _add_missing_permission_keys(cur):
    """標準の値の鍵で public.permissions に無いものを足す（この試験の使い捨て DB の中だけ）。"""
    keys = {"system.manage"}
    for role in EXPECTED_ROLES:
        if isinstance(role["permissions"], list):
            keys.update(role["permissions"])
    for key in sorted(keys):
        resource, action = key.split(".", 1)
        cur.execute(
            "INSERT INTO public.permissions (key, resource, action, description, category) "
            "VALUES (%s, %s, %s, 'fake', 'fake') ON CONFLICT (key) DO NOTHING",
            (key, resource, action),
        )


def _seed_standard(conn):
    """標準の値の元を、アプリの役割で（表の守りが効く状態で）流す。"""
    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()
        acur.execute(SEED_SQL.read_text(encoding="utf-8"))
        acur.execute("SELECT COALESCE(current_setting('app.is_operator', true), '')")
        assert acur.fetchone()[0] != "true", "運営の印が元に戻っていない"
        app_conn.commit()
    finally:
        app_conn.close()


def _standard_keys(cur, code):
    cur.execute(
        "SELECT p.key FROM public.role_permissions rp JOIN public.roles r ON r.id = rp.role_id "
        "JOIN public.permissions p ON p.id = rp.permission_id WHERE r.code = %s AND rp.tenant_id IS NULL",
        (code,),
    )
    return {r[0] for r in cur.fetchall()}


@needs_ci_pg
def test_seed_matches_default_roles(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    _add_missing_permission_keys(cur)
    _seed_standard(conn)

    cur.execute("SELECT key FROM public.permissions")
    every_key = {r[0] for r in cur.fetchall()}
    cur.execute("SELECT count(*), count(*) FILTER (WHERE tenant_id IS NULL) FROM public.roles")
    assert cur.fetchone() == (7, 7)
    assert {role["name"] for role in EXPECTED_ROLES} == set(ROLE_CODES)

    for role in EXPECTED_ROLES:
        code = ROLE_CODES[role["name"]]
        cur.execute(
            "SELECT name, color, priority, description, is_system, system_key FROM public.roles WHERE code = %s",
            (code,),
        )
        assert cur.fetchone() == (
            role["name"], role["color"], role["priority"], role["description"], role["is_system"],
            role["system_key"],
        ), code  # fmt: skip
        if role["permissions"] == "ALL":
            expected = every_key
        elif role["permissions"] == "ALL_EXCEPT_SYSTEM_MANAGE":
            expected = every_key - {"system.manage"}
        else:
            expected = set(role["permissions"])
        assert _standard_keys(cur, code) == expected, code

    cur.execute(
        "SELECT r.code, a.tenant_id FROM public.role_allowed_tenants a JOIN public.roles r ON r.id = a.role_id "
        "ORDER BY a.tenant_id"
    )
    assert cur.fetchall() == [("admin", 1), ("admin", 4)]


@needs_ci_pg
def test_seed_does_not_overwrite_edited_standard(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    _add_missing_permission_keys(cur)
    _seed_standard(conn)
    cur.execute(
        "DELETE FROM public.role_permissions WHERE tenant_id IS NULL AND permission_id = %s "
        "AND role_id = (SELECT id FROM public.roles WHERE code = 'sales')",
        (_perm(cur),),
    )
    assert cur.rowcount == 1
    cur.execute("UPDATE public.roles SET color = '#000000' WHERE code = 'sales'")
    edited = _standard_keys(cur, "sales")

    _seed_standard(conn)

    assert _standard_keys(cur, "sales") == edited
    assert "dashboard.view" not in edited
    cur.execute("SELECT color FROM public.roles WHERE code = 'sales'")
    assert cur.fetchone()[0] == "#000000"
    cur.execute("SELECT count(*) FROM public.roles")
    assert cur.fetchone()[0] == 7


@needs_ci_pg
def test_effective_permissions_follow_standard_and_customization(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    _add_missing_permission_keys(cur)
    _seed_standard(conn)
    cur.execute("SELECT id FROM public.roles WHERE code = 'sales'")
    sales = cur.fetchone()[0]
    query = EFFECTIVE_SQL.read_text(encoding="utf-8").replace(":tid", "%(tid)s").replace(":uid", "%(uid)s")
    added = "leads.delete"
    assert added not in _standard_keys(cur, "sales")

    app_conn = _app_conn(conn)
    try:
        acur = app_conn.cursor()

        def effective(tenant):
            _ctx(acur, tenant=tenant)
            acur.execute(query, {"tid": tenant, "uid": 5})
            keys = {r[0] for r in acur.fetchall()}
            app_conn.commit()
            return keys

        for tenant in (999, 998):
            _ctx(acur, tenant=tenant)
            _attach(acur, "user_roles", tenant, sales, None)
            app_conn.commit()
        _ctx(acur, tenant=998)
        _attach(acur, "role_permission_customizations", 998, sales, None)
        _attach(acur, "role_permissions", 998, sales, _perm(cur))
        app_conn.commit()

        _ctx(acur, operator=True)
        _attach(acur, "role_permissions", None, sales, _perm(cur, added))
        app_conn.commit()
        standard = _standard_keys(cur, "sales")
        assert added in standard
        assert effective(999) == standard
        assert effective(998) == {"dashboard.view"}

        _ctx(acur, tenant=998)
        assert _delete(acur, "role_permissions", 998, sales) == 1
        app_conn.commit()
        assert effective(998) == set()

        _ctx(acur, tenant=998)
        assert _delete(acur, "role_permission_customizations", 998, sales) == 1
        app_conn.commit()
        assert effective(998) == standard
    finally:
        app_conn.close()


@needs_ci_pg
def test_tables_are_covered_by_rls_check(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup(conn)
    spec = importlib.util.spec_from_file_location("check_public_tenant_rls", RLS_CHECK_SCRIPT)
    assert spec is not None and spec.loader is not None
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)

    found = check.find_tables_without_rls(conn)
    assert not set(TABLES) & set(found)
    # この試験の DB にある他の表は、ここでは許す（見るのはロールの6表だけ）
    allowlist = {name: "この試験では見ない" for name in found}
    assert check.run(conn, allowlist, report_only=False) == 0
    for table in TABLES:
        cur.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
        assert table in check.find_tables_without_rls(conn)
        assert check.run(conn, allowlist, report_only=False) == 1
        cur.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        assert check.run(conn, allowlist, report_only=False) == 0


def test_seed_is_not_called_by_deploy_paths():
    for path in ("scripts/run_all_migrations.sh", ".github/workflows/deploy.yml"):
        assert "seed_shared_roles" not in (REPO / path).read_text(encoding="utf-8"), path
