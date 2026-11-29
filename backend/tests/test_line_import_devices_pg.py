"""Migration and device lifecycle checks in a disposable CI PostgreSQL database."""
import asyncio
import os
import uuid
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit, urlunsplit

import asyncpg
import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.schema import CreateTable

from app.models import Tenant, User
from app.services import line_import_devices as svc

ADMIN = os.getenv('RLS_ADMIN_DATABASE_URL', '')
APP = os.getenv('RLS_TEST_DATABASE_URL', '')
pytestmark = pytest.mark.skipif(not ADMIN or not APP, reason='Requires CI PostgreSQL')


@pytest_asyncio.fixture
async def pg():
    admin = urlsplit(ADMIN.replace('postgresql+asyncpg://','postgresql://'))
    assert admin.hostname in ('localhost', '127.0.0.1'), 'local test PostgreSQL only'
    name = 'line_device_test_' + uuid.uuid4().hex
    control = await asyncpg.connect(urlunsplit(admin))
    await control.execute(f'CREATE DATABASE {name}')
    app_url = urlsplit(APP)
    engine = owner = None
    try:
        owner = await asyncpg.connect(urlunsplit(admin._replace(path='/'+name)))
        for model in (Tenant, User):
            await owner.execute(str(CreateTable(model.__table__).compile(dialect=postgresql.dialect())))
        await owner.execute("INSERT INTO public.tenants (id,tenant_name,tenant_code,is_active) VALUES (1,'Device test','device-test',true)")
        await owner.execute("INSERT INTO public.users (id,username,email,tenant_id,is_active,is_super_admin) VALUES (1,'device-test','test@example.invalid',1,true,true)")
        await owner.execute('GRANT SELECT ON public.tenants,public.users TO salesanchor_app')
        migration = (Path(__file__).resolve().parents[2]/'migrations/20260912_160000_line_import_devices.sql').read_text()
        await owner.execute(migration)
        await owner.execute(migration)
        heartbeat_migration = (Path(__file__).resolve().parents[2]/'migrations/20261128_210000_add_line_import_device_heartbeat.sql').read_text()
        await owner.execute(heartbeat_migration)
        await owner.execute(heartbeat_migration)
        columns = await owner.fetch("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name='line_import_devices'")
        assert {'token_hash','owner_user_id','revoked_at','expires_at','last_heartbeat_at'} <= {r[0] for r in columns}
        assert 'token' not in {r[0] for r in columns}
        engine = create_async_engine(urlunsplit(app_url._replace(path='/'+name)), echo=False)
        yield async_sessionmaker(engine, expire_on_commit=False), owner
    finally:
        if engine: await engine.dispose()
        if owner: await owner.close()
        await control.execute(f'DROP DATABASE {name}')
        await control.close()


async def test_complete_device_lifecycle_and_revocation(pg):
    sessions, owner = pg
    token = 'sali1_' + 'a' * 43
    user = SimpleNamespace(id=1, email='test@example.invalid')
    async with sessions() as db:
        started = await svc.start(db, svc.digest(token), 'phone', 'local-test')
        assert started['scope'] == svc.SCOPE
        assert 'verification_uri' not in started
        assert (await svc.status(db, token))['status'] == 'pending'
        with pytest.raises(HTTPException): await svc.authenticate(db, token)
        approved = await svc.approve(db, user, started['user_code'])
        assert (await svc.status(db, token))['status'] == 'approved'
        verified = await svc.authenticate(db, token)
        assert verified.id == 1
        await svc.used(db, verified.device_id)
        items = await svc.list_devices(db, user)
        assert items[0]['last_used_at'] is not None
        assert 'token_hash' not in items[0]
        await owner.execute('UPDATE public.users SET is_super_admin=false WHERE id=1')
        with pytest.raises(HTTPException): await svc.authenticate(db, token)
        await owner.execute('UPDATE public.users SET is_super_admin=true WHERE id=1')
        await svc.revoke(db, user, uuid.UUID(approved['id']))
        with pytest.raises(HTTPException): await svc.authenticate(db, token)
        with pytest.raises(HTTPException): await svc.status(db, token)


async def test_heartbeat_records_signal_without_extending_expiry(pg):
    sessions, owner = pg
    token = 'sali1_' + 'd' * 43
    user = SimpleNamespace(id=1, email='test@example.invalid')
    async with sessions() as db:
        # 承認前・端末がまだ一度も合図を送っていない状態では newest_heartbeat は None。
        assert await svc.newest_heartbeat(db) is None
        started = await svc.start(db, svc.digest(token), 'phone', 'local-test')
        approved = await svc.approve(db, user, started['user_code'])
        verified = await svc.authenticate(db, token)
        before = await owner.fetchval(
            'SELECT expires_at FROM public.line_import_devices WHERE id=$1', verified.device_id)
        await svc.heartbeat(db, verified.device_id)
        row = await owner.fetchrow(
            'SELECT expires_at, last_heartbeat_at FROM public.line_import_devices WHERE id=$1', verified.device_id)
        assert row['last_heartbeat_at'] is not None
        # used() と違い、合図だけでは expires_at を延ばさない（実取り込みに紐づけたままにする）。
        assert row['expires_at'] == before
        newest = await svc.newest_heartbeat(db)
        assert newest is not None
        # 失効した端末は newest_heartbeat の対象から外れる。
        await svc.revoke(db, user, uuid.UUID(approved['id']))
        assert await svc.newest_heartbeat(db) is None
        with pytest.raises(HTTPException): await svc.authenticate(db, token)


async def test_approval_is_single_use_even_concurrently(pg):
    sessions, _ = pg
    async with sessions() as db:
        started = await svc.start(db, svc.digest('sali1_'+'b'*43), 'phone', 'local-test')
    async def approve():
        async with sessions() as db:
            try:
                await svc.approve(db, SimpleNamespace(id=1), started['user_code'])
                return 'approved'
            except HTTPException:
                await db.rollback()
                return 'rejected'
    assert sorted(await asyncio.gather(approve(), approve())) == ['approved','rejected']


async def test_expiry_and_wrong_owner_cannot_be_bypassed(pg):
    sessions, owner = pg
    token = 'sali1_'+'c'*43
    async with sessions() as db:
        started = await svc.start(db, svc.digest(token), 'phone', 'local-test')
        await owner.execute("UPDATE public.line_import_devices SET pending_expires_at=now()-interval '1 second'")
        with pytest.raises(HTTPException): await svc.approve(db, SimpleNamespace(id=1), started['user_code'])
        await db.rollback()
        await owner.execute("UPDATE public.line_import_devices SET pending_expires_at=now()+interval '10 minutes'")
        approved = await svc.approve(db, SimpleNamespace(id=1), started['user_code'])
        with pytest.raises(HTTPException): await svc.revoke(db, SimpleNamespace(id=2), uuid.UUID(approved['id']))
        await db.rollback()
        await owner.execute("UPDATE public.line_import_devices SET expires_at=now()-interval '1 second'")
        with pytest.raises(HTTPException): await svc.authenticate(db, token)


async def test_registration_rate_limit_is_database_enforced(pg):
    sessions, _ = pg
    async with sessions() as db:
        for n in range(10):
            await svc.start(db, svc.digest(f'unique-hash-{n}'), 'phone', 'same-peer')
        with pytest.raises(HTTPException) as error:
            await svc.start(db, svc.digest('over-limit'), 'phone', 'same-peer')
        assert error.value.status_code == 429


async def test_source_alias_migration_is_idempotent_scoped_and_insert_only(pg):
    from sqlalchemy import text
    sessions, owner = pg
    migration = (Path(__file__).resolve().parents[2]/'migrations/20260912_170000_line_supplier_source_names.sql').read_text()
    await owner.execute(migration)
    await owner.execute(migration)
    columns = await owner.fetch("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name='line_supplier_source_names'")
    assert {'tcg_schema', 'source_format', 'display_name', 'supplier_id', 'evidence_sha256'} <= {r[0] for r in columns}
    assert not await owner.fetchval("SELECT has_table_privilege('salesanchor_app','public.line_supplier_source_names','UPDATE')")
    assert not await owner.fetchval("SELECT has_table_privilege('salesanchor_app','public.line_supplier_source_names','DELETE')")
    async with sessions() as db:
        for schema, fmt in [('tenant_001', 'android'), ('tenant_002', 'android'), ('tenant_001', 'pc')]:
            await db.execute(text('''INSERT INTO public.line_supplier_source_names
                (tcg_schema,source_format,display_name,supplier_id,evidence_sha256)
                VALUES (:schema,:fmt,'Example Full',:supplier,:proof)'''),
                {'schema': schema, 'fmt': fmt, 'supplier': uuid.uuid4(), 'proof': 'a'*64})
        await db.commit()
        assert (await db.execute(text('SELECT count(*) FROM public.line_supplier_source_names'))).scalar_one() == 3
    with pytest.raises(asyncpg.UniqueViolationError):
        await owner.execute("INSERT INTO public.line_supplier_source_names SELECT * FROM public.line_supplier_source_names LIMIT 1")
    with pytest.raises(asyncpg.CheckViolationError):
        await owner.execute("INSERT INTO public.line_supplier_source_names (tcg_schema,source_format,display_name,supplier_id,evidence_sha256) VALUES ('public','android','x',$1,$2)", uuid.uuid4(), 'a'*64)
