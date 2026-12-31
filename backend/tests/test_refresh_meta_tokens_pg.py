"""夜の札の点検を本物の PostgreSQL で確かめる（docs/handoff/meta-token-refresh-fix の K3・K4）。

専用の使い捨て DB を作り、本物の会社のスキーマ（同期のトリガーを含む）で流す。
夜の仕事の接続は、RLS が効く役 salesanchor_app にする。差し替えるのは Meta の呼び出しだけ。
札も鍵も作り物で、外へは何も送らない。
"""

from __future__ import annotations

import asyncio
import os
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit, urlunsplit

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker

from app.services import encryption
from app.services.meta_graph import MetaGraphAPIError
from app.tasks import refresh_meta_tokens as task

ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")

pytestmark = pytest.mark.skipif(
    not ADMIN_PG_URL, reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / TEST_PG_URL 未設定)。"
)

_ROUTING_MIGRATION = Path(__file__).resolve().parents[2] / "migrations" / "043_create_meta_page_routing.sql"
_APP_ROLE = "salesanchor_app"
_TOKEN = "test-token-current-pg"
_PAGE_ID = "test-page-1"
_IG_ID = "test-ig-1"


def _url(dbname: str, *, driver: str) -> str:
    parts = urlsplit(ADMIN_PG_URL.replace("postgresql+asyncpg://", "postgresql://"))
    return urlunsplit(parts._replace(scheme=driver, path="/" + dbname))


class _Db:
    def __init__(self, admin_engine, app_engine):
        self.admin = admin_engine
        self.session = sessionmaker(app_engine)

    def run(self, sql: str, params: dict | None = None) -> list[tuple]:
        """管理者（RLS を通らない）で流す。"""
        with self.admin.begin() as conn:
            result = conn.execute(text(sql), params or {})
            return [tuple(r) for r in result.fetchall()] if result.returns_rows else []


@pytest.fixture()
def db(monkeypatch):
    import psycopg2

    from tests.rls_bootstrap import bootstrap_tenant_schema
    from tests.role_catalog_lock import role_catalog_lock

    name = f"meta_refresh_{uuid.uuid4().hex[:12]}"
    control = psycopg2.connect(ADMIN_PG_URL.replace("postgresql+asyncpg://", "postgresql://"))
    control.autocommit = True
    with role_catalog_lock():
        control.cursor().execute(
            f"DO $$ BEGIN CREATE ROLE {_APP_ROLE} NOLOGIN; EXCEPTION WHEN duplicate_object OR unique_violation THEN NULL; END $$"
        )
    control.cursor().execute(f'CREATE DATABASE "{name}"')
    admin_engine = app_engine = None
    try:
        async def _bootstrap() -> None:
            engine = create_async_engine(_url(name, driver="postgresql+asyncpg"))
            try:
                await bootstrap_tenant_schema(engine, 1)
            finally:
                await engine.dispose()

        asyncio.run(_bootstrap())
        # 会社のスキーマの同期トリガーが書く表（本物の migration 043）
        sync = psycopg2.connect(_url(name, driver="postgresql"))
        sync.autocommit = True
        sync.cursor().execute(_ROUTING_MIGRATION.read_text("utf-8"))
        sync.close()
        admin_engine = create_engine(_url(name, driver="postgresql"))
        built = _Db(admin_engine, None)
        for schema in ("public", "tenant_001"):
            built.run(f"GRANT USAGE ON SCHEMA {schema} TO {_APP_ROLE}")
            built.run(f"GRANT ALL ON ALL TABLES IN SCHEMA {schema} TO {_APP_ROLE}")
            built.run(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO {_APP_ROLE}")
        app_engine = create_engine(_url(name, driver="postgresql"), connect_args={"options": f"-c role={_APP_ROLE}"})
        built.session = sessionmaker(app_engine)

        monkeypatch.setenv("METADATA_FERNET_KEY", Fernet.generate_key().decode())
        monkeypatch.setenv("META_APP_ID", "test-app-id")
        monkeypatch.setenv("META_APP_SECRET", "test-secret")
        encryption.reset_cache()
        built.run(
            "INSERT INTO tenant_001.tenant_meta_config (id, tenant_id, page_id, page_name,"
            " page_access_token_encrypted, instagram_business_account_id)"
            " VALUES (1, 1, :p, 'test page', :t, :ig)",
            {"p": _PAGE_ID, "t": encryption.encrypt(_TOKEN).encode("ascii"), "ig": _IG_ID},
        )
        yield built
    finally:
        encryption.reset_cache()
        for engine in (app_engine, admin_engine):
            if engine is not None:
                engine.dispose()
        control.cursor().execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        control.close()


def _night(db: _Db) -> dict:
    """1 晩分。札は無効、確かめも 190。"""
    invalid = {"is_valid": False, "type": "PAGE", "expires_at": 0, "profile_id": _PAGE_ID}
    error = MetaGraphAPIError("Invalid OAuth access token.", status_code=400, error_type="OAuthException", error_code=190)
    with patch("app.services.meta_graph.inspect_token", new=AsyncMock(return_value=invalid)), \
         patch("app.services.meta_graph.get_page_subscribed_apps", new=AsyncMock(side_effect=error)), \
         db.session() as session:
        return task._process_tenant(session, 1)


def _age(db: _Db) -> None:
    """記録を 1 日分古くする（次の晩にする）。"""
    db.run("UPDATE tenant_001.audit_logs SET created_at = created_at - INTERVAL '1 day'")


def _state(db: _Db) -> tuple[bool, bool, list[str]]:
    config = db.run("SELECT is_active FROM tenant_001.tenant_meta_config WHERE id = 1")[0][0]
    routing = db.run("SELECT is_active FROM public.meta_page_routing WHERE tenant_id = 1 AND config_id = 1")[0][0]
    actions = [r[0] for r in db.run("SELECT action FROM tenant_001.audit_logs ORDER BY id")]
    return config, routing, actions


def test_k3_deactivates_only_on_the_third_night(db):
    failed, off = task.ACTION_REFRESH_FAILED, task.ACTION_DEACTIVATED

    assert _night(db)["failed"] == 1
    assert _state(db) == (True, True, [failed])
    _age(db)
    assert _night(db)["failed"] == 1
    assert _state(db) == (True, True, [failed, failed])
    _age(db)
    assert _night(db)["deactivated"] == 1
    assert _state(db) == (False, False, [failed, failed, failed, off])
    reasons = db.run("SELECT new_data->>'reason' FROM tenant_001.audit_logs WHERE action = :a", {"a": failed})
    assert reasons == [("token_invalid",)] * 3


def test_k4_old_failure_records_do_not_count(db):
    for days, reason in ((2, "meta_transport_error"), (1, "meta_transport_error"), (1, "meta_api_error")):
        db.run(
            "INSERT INTO tenant_001.audit_logs (tenant_id, user_id, action, table_name, record_id, new_data, created_at)"
            " VALUES (1, 0, :a, 'tenant_meta_config', 1, jsonb_build_object('reason', CAST(:r AS text)),"
            " NOW() - make_interval(days => :d))",
            {"a": task.ACTION_REFRESH_FAILED, "r": reason, "d": days},
        )

    summary = _night(db)

    assert (summary["failed"], summary["deactivated"]) == (1, 0)
    config, routing, actions = _state(db)
    assert (config, routing) == (True, True)
    assert actions == [task.ACTION_REFRESH_FAILED] * 4


def test_checked_record_fits_audit_logs_and_keeps_token(db):
    """新しい記録の名前が本物の audit_logs に入り、札は変わらない。"""
    before = db.run("SELECT page_access_token_encrypted::text FROM tenant_001.tenant_meta_config")
    valid = {"is_valid": True, "type": "PAGE", "expires_at": 0, "profile_id": _PAGE_ID}
    with patch("app.services.meta_graph.inspect_token", new=AsyncMock(return_value=valid)), \
         db.session() as session:
        summary = task._process_tenant(session, 1)

    assert summary["checked"] == 1
    assert _state(db) == (True, True, [task.ACTION_CHECKED])
    assert db.run("SELECT page_access_token_encrypted::text FROM tenant_001.tenant_meta_config") == before


def test_k13_notice_carries_real_company_name(db):
    """知らせの会社の名前は tenant_name から読む（本番の表に company_name の列は無い）。"""
    updated = db.run(
        "UPDATE public.tenants SET tenant_name = '試験の会社', company_name = '使わない列'"
        " WHERE id = 1 RETURNING id"
    )
    assert updated == [(1,)]

    summary = _night(db)

    assert len(summary["notices"]) == 1
    assert summary["notices"][0].startswith("試験の会社（test page）: ")
