"""ADR-1012 守衛 便G1: 守衛の口 5 つの試験（KG3〜KG5・G1-1〜G1-7）。

DB を使う試験は、試験ごとに使い捨ての DB を作って本物の migration を流し、アプリのロール（salesanchor_app）で
口を叩く。後片付けは DB ごと消す（形は test_ops_case_router.py の env と同じ）。実 PostgreSQL が無ければ、
DB を使う試験は飛ばされる（飛ばされたものは合格と見なさない）。
/fire は _send_fire を差し替えて本物には送らない。時刻は _db_now を差し替える。
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from tests.conftest import (
    OPS_CASE_HAS_SECRET_DDL,
    OPS_CASE_PLAIN_DEMO_DDL,
    OPS_CASE_SMALL_PK_DDL,
    OPS_CASE_TENANT_LEADS_NO_EMAIL_DDL,
    OPS_CASE_TENANT_VIEWER_ACCOUNTS_DDL,
    OPS_CASE_TWO_PK_DDL,
)

ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")

pytestmark = pytest.mark.asyncio

_ROOT = Path(__file__).resolve().parents[2]
_MIGRATIONS_DIR = _ROOT / "migrations"
_BASE = "/api/v1/ops/guard"
_GUARD_KEY = "guard-key-" + uuid.uuid4().hex
_FIRE_KEY = "fire-key-" + uuid.uuid4().hex
_ROUTINE_ID = "trig_TestRoutine123"
_JST = timezone(timedelta(hours=9))
_FLOOR = "2026-12-01T00:00:00+09:00"
_OTHER_KEYS = (
    "OPS_API_TOKEN",
    "OPS_INGEST_TOKEN",
    "CASE_AGENT_TOKEN",
    "CASE_ADMIN_TOKEN",
    "ERROR_REPORT_AGENT_TOKEN",
)
_GUARD_MIGRATION = "20261201_100000_add_ops_guard_handout.sql"
_GUARD_MIGRATION_DOWN = "20261201_100001_add_ops_guard_handout_down.sql"


def _t(hour: int, minute: int = 0, second: int = 0, day: int = 2) -> datetime:
    """2026-12-<day> の日本時間の時刻（時差つき）。"""
    return datetime(2026, 12, day, hour, minute, second, tzinfo=_JST)


def _psycopg_url(dbname: str | None = None) -> str:
    url = ADMIN_PG_URL.replace("postgresql+asyncpg://", "postgresql://")
    if dbname:
        parts = urlsplit(url)
        url = urlunsplit(parts._replace(path="/" + dbname))
    return url


def _asyncpg_url(dbname: str) -> str:
    return _psycopg_url(dbname).replace("postgresql://", "postgresql+asyncpg://", 1)


def _read(fname: str) -> str:
    return (_MIGRATIONS_DIR / fname).read_text("utf-8")


def guard(extra: dict | None = None) -> dict:
    return {"Authorization": f"Bearer {_GUARD_KEY}", **(extra or {})}


def _set_keys(monkeypatch) -> None:
    for name in _OTHER_KEYS:
        monkeypatch.setenv(name, f"{name.lower()}-{uuid.uuid4().hex}")
    monkeypatch.setenv("OPS_GUARD_TOKEN", _GUARD_KEY)
    monkeypatch.setenv("OPS_GUARD_FLOOR", _FLOOR)
    monkeypatch.setenv("OPS_GUARD_FIRE_TOKEN", _FIRE_KEY)
    monkeypatch.setenv("OPS_GUARD_ROUTINE_ID", _ROUTINE_ID)


# ---------------------------------------------------------------------------------------------------
# DB なしの fixture（鍵の試験）
# ---------------------------------------------------------------------------------------------------
@pytest_asyncio.fixture
async def client_nodb(monkeypatch):
    from app.main import app

    _set_keys(monkeypatch)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


# ---------------------------------------------------------------------------------------------------
# 使い捨ての DB の fixture（test_ops_case_router.py の env と同じ順で migration を流す）
# ---------------------------------------------------------------------------------------------------
class _Base:
    def __init__(self, admin, dbname):
        self.admin = admin  # psycopg2（superuser・autocommit）
        self.dbname = dbname

    def one(self, sql, params=None):
        c = self.admin.cursor()
        c.execute(sql, params)
        return c.fetchone()[0]

    def rows(self, sql, params=None):
        c = self.admin.cursor()
        c.execute(sql, params)
        return c.fetchall()

    def run(self, sql, params=None):
        self.admin.cursor().execute(sql, params)


def _apply_through_case_migrations(a, dbname: str) -> None:
    """使い捨ての DB に、守衛の migration の前までを流す（本番と同じ順）。"""
    from tests.role_catalog_lock import role_catalog_lock

    with role_catalog_lock():
        a.execute("SELECT 1 FROM pg_roles WHERE rolname = 'salesanchor_app'")
        if a.fetchone() is None:
            a.execute("CREATE ROLE salesanchor_app NOLOGIN NOSUPERUSER NOBYPASSRLS")
        a.execute("SELECT 1 FROM pg_roles WHERE rolname = 'aic_owner'")
        if a.fetchone() is None:
            a.execute("CREATE ROLE aic_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS")
        a.execute(_read("20261017_130000_create_ai_reader_role.sql"))
        a.execute(_read("20261024_100100_create_ai_reader_cloud_role.sql"))
    a.execute(_read("20261016_100000_create_ops_incident_tables.sql"))
    a.execute(f'GRANT CREATE ON DATABASE "{dbname}" TO aic_owner')
    a.execute("ALTER SCHEMA public OWNER TO aic_owner")
    a.execute("SET ROLE aic_owner")
    a.execute(OPS_CASE_PLAIN_DEMO_DDL)
    a.execute(OPS_CASE_SMALL_PK_DDL)
    a.execute(OPS_CASE_HAS_SECRET_DDL)
    a.execute(OPS_CASE_TWO_PK_DDL)
    a.execute("CREATE SCHEMA tenant_001")
    a.execute(OPS_CASE_TENANT_LEADS_NO_EMAIL_DDL)
    a.execute(OPS_CASE_TENANT_VIEWER_ACCOUNTS_DDL)
    a.execute(_read("20261024_100000_create_ai_cloud_meta.sql"))
    a.execute(_read("20261024_100300_create_ai_cloud_views.sql"))
    a.execute("RESET ROLE")
    with role_catalog_lock():
        a.execute(_read("20261031_210000_create_ops_case.sql"))
    a.execute(_read("20261113_200000_add_ops_case_report_kind.sql"))
    a.execute(_read("20261115_110000_drop_ops_case_report_single_unique.sql"))


def _apply_guard_migration(a) -> None:
    a.execute(_read(_GUARD_MIGRATION))


@pytest_asyncio.fixture
async def base_db():
    """守衛の migration の前までを流した使い捨ての DB（G1-2 はこれだけを使う）。"""
    if not ADMIN_PG_URL:
        pytest.skip("実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / TEST_PG_URL 未設定)。")
    import psycopg2

    control = psycopg2.connect(_psycopg_url())
    control.autocommit = True
    cur = control.cursor()
    dbname = f"ops_guard_router_{uuid.uuid4().hex[:12]}"
    cur.execute(f'CREATE DATABASE "{dbname}"')
    admin_conn = psycopg2.connect(_psycopg_url(dbname))
    admin_conn.autocommit = True
    try:
        _apply_through_case_migrations(admin_conn.cursor(), dbname)
        yield _Base(admin_conn, dbname)
    finally:
        admin_conn.close()
        cur.execute(f'DROP DATABASE IF EXISTS "{dbname}" WITH (FORCE)')
        # 共通の役割はクラスタ全体で 1 つ。別の係が使っている途中で消すと落ちるため、試験では消さない
        control.close()


class _Env:
    def __init__(self, base: _Base, client, now_box: dict, fire_calls: list, fire_box: dict):
        self.base = base
        self.client = client
        self._now_box = now_box
        self.fire_calls = fire_calls
        self._fire_box = fire_box

    # --- DB の直接の読み書き（superuser） ---
    def one(self, sql, params=None):
        return self.base.one(sql, params)

    def rows(self, sql, params=None):
        return self.base.rows(sql, params)

    def run(self, sql, params=None):
        self.base.run(sql, params)

    # --- 時刻と /fire の差し替え ---
    @property
    def now(self) -> datetime:
        return self._now_box["now"]

    @now.setter
    def now(self, value: datetime) -> None:
        self._now_box["now"] = value

    def fire_returns(self, status: int | None = None, raises: bool = False) -> None:
        self._fire_box["status"] = status if status is not None else 200
        self._fire_box["raises"] = raises

    # --- 件の作り方 ---
    def mk(
        self,
        *,
        alertname: str = "ServiceDown",
        tier: str | None = "page",
        first: datetime | None = None,
        first_aid: str | None = None,
        source: str | None = None,
        count: int = 0,
        handed_at: datetime | None = None,
        ai_started: datetime | None = None,
        status: str = "firing",
        resolved_at: datetime | None = None,
    ) -> str:
        first = first or (self.now - timedelta(minutes=5))
        labels: dict = {}
        if tier is not None:
            labels["tier"] = tier
        if source is not None:
            labels["source"] = source
        c = self.base.admin.cursor()
        c.execute(
            "INSERT INTO public.ops_incidents (fingerprint, starts_at, alertname, severity, labels, status,"
            " first_notified_at, last_notified_at, first_aid_result, resolved_at, guard_handed_count,"
            " guard_handed_at, ai_started_at) VALUES (%s, %s, %s, 'critical', %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s)"
            " RETURNING id::text",
            (
                uuid.uuid4().hex,
                first,
                alertname,
                json.dumps(labels),
                status,
                first,
                first,
                first_aid,
                resolved_at,
                count,
                handed_at,
                ai_started,
            ),
        )
        return c.fetchone()[0]

    def handed_many(self, n: int, at: datetime) -> None:
        for _ in range(n):
            # 調べ係が動いた件（渡し直しの対象にならない）
            self.mk(tier="page", first=at - timedelta(minutes=1), count=1, handed_at=at, ai_started=at)

    def state(self, iid: str):
        """(guard_handed_count, guard_handed_at, ai_started_at)"""
        return self.rows(
            "SELECT guard_handed_count, guard_handed_at, ai_started_at FROM public.ops_incidents WHERE id = %s",
            (iid,),
        )[0]

    def set_halt(self, halted: bool) -> None:
        self.run(
            "INSERT INTO public.ops_control (id, halt_all, changed_by, reason) VALUES (1, %s, 'test', 'test')"
            " ON CONFLICT (id) DO UPDATE SET halt_all = EXCLUDED.halt_all",
            (halted,),
        )

    def guard_events(self, iid: str):
        return self.rows(
            "SELECT detail FROM public.ops_incident_events WHERE incident_id = %s AND actor = 'ops_guard'"
            " ORDER BY occurred_at",
            (iid,),
        )

    # --- 口 ---
    async def take(self) -> dict:
        resp = await self.client.post(f"{_BASE}/take", headers=guard())
        assert resp.status_code == 200, resp.text
        return resp.json()

    async def investigate(self, iid: str, playbook: str = "ServiceDown", request: str = "調べてください"):
        return await self.client.post(
            f"{_BASE}/incidents/{iid}/investigate",
            headers=guard(),
            json={"playbook": playbook, "request": request},
        )

    async def summary(self, iid: str, note: str = "まとめ", detail: dict | None = None):
        return await self.client.post(
            f"{_BASE}/incidents/{iid}/summary",
            headers=guard(),
            json={"note": note, "detail": detail if detail is not None else {}},
        )

    async def handed_incident(self) -> str:
        """渡した状態の件を 1 つ作る。"""
        return self.mk(count=1, handed_at=self.now - timedelta(minutes=1))


@pytest_asyncio.fixture
async def env(base_db, monkeypatch):
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker

    from app.database import get_db
    from app.main import app
    from app.routers import ops_guard

    _apply_guard_migration(base_db.admin.cursor())

    engine = create_async_engine(
        _asyncpg_url(base_db.dbname), echo=False, connect_args={"server_settings": {"role": "salesanchor_app"}}
    )
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    now_box = {"now": _t(12)}
    fire_calls: list = []
    fire_box = {"status": 200, "raises": False}

    async def fake_now(db):
        return now_box["now"]

    async def fake_send_fire(routine_id, fire_token, message):
        fire_calls.append({"routine_id": routine_id, "fire_token": fire_token, "message": message})
        if fire_box["raises"]:
            raise RuntimeError("fire exploded")
        return fire_box["status"]

    _set_keys(monkeypatch)
    monkeypatch.setattr(ops_guard, "_db_now", fake_now)
    monkeypatch.setattr(ops_guard, "_send_fire", fake_send_fire)
    app.dependency_overrides[get_db] = override_get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield _Env(base_db, client, now_box, fire_calls, fire_box)
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


# ---------------------------------------------------------------------------------------------------
# KG3 守衛の鍵は 5 つの口だけ
# ---------------------------------------------------------------------------------------------------
_GUARD_CALLS = [
    ("post", "/take", None),
    ("get", "/incidents/{iid}", None),
    ("post", "/incidents/{iid}/investigate", {"playbook": "ServiceDown", "request": "調べて"}),
    ("get", "/incidents/{iid}/report", None),
    ("post", "/incidents/{iid}/summary", {"note": "まとめ", "detail": {}}),
]


async def _guard_call(client, method, path, body, headers):
    url = _BASE + path.format(iid=str(uuid.uuid4()))
    kwargs = {"headers": headers}
    if method == "post":
        kwargs["json"] = body if body is not None else {}
    return await getattr(client, method)(url, **kwargs)


async def test_guard_key_is_rejected_on_existing_ops_routes(client_nodb):
    iid = str(uuid.uuid4())
    calls = [
        ("post", "/api/v1/ops/control/halt", {"reason": "x"}),
        ("post", "/api/v1/ops/control/resume", {"reason": "x"}),
        ("post", f"/api/v1/ops/incidents/{iid}/close", {}),
        ("post", "/api/v1/ops/incidents/human", {}),
        ("post", f"/api/v1/ops/incidents/{iid}/events", {"kind": "annotated"}),
    ]
    for method, path, body in calls:
        resp = await getattr(client_nodb, method)(path, headers=guard(), json=body)
        assert resp.status_code in (401, 403), (path, resp.status_code)


@pytest.mark.parametrize("method,path,body", _GUARD_CALLS)
async def test_guard_routes_reject_missing_wrong_and_other_keys(client_nodb, monkeypatch, method, path, body):
    resp = await _guard_call(client_nodb, method, path, body, {})
    assert resp.status_code == 401
    resp = await _guard_call(client_nodb, method, path, body, {"Authorization": "Bearer wrong"})
    assert resp.status_code == 401
    for name in _OTHER_KEYS:
        resp = await _guard_call(
            client_nodb, method, path, body, {"Authorization": f"Bearer {os.environ[name]}"}
        )
        assert resp.status_code == 401, name


@pytest.mark.parametrize("method,path,body", _GUARD_CALLS)
async def test_guard_routes_reject_everyone_when_guard_key_is_empty(client_nodb, monkeypatch, method, path, body):
    monkeypatch.setenv("OPS_GUARD_TOKEN", "")
    resp = await _guard_call(client_nodb, method, path, body, guard())
    assert resp.status_code == 401
    resp = await _guard_call(client_nodb, method, path, body, {"Authorization": "Bearer "})
    assert resp.status_code == 401


@pytest.mark.parametrize("other", _OTHER_KEYS)
@pytest.mark.parametrize("method,path,body", _GUARD_CALLS)
async def test_guard_routes_reject_all_when_guard_key_equals_another_key(
    client_nodb, monkeypatch, caplog, other, method, path, body
):
    monkeypatch.setenv(other, _GUARD_KEY)
    with caplog.at_level(logging.DEBUG):
        resp = await _guard_call(client_nodb, method, path, body, guard())
    assert resp.status_code == 401
    assert _GUARD_KEY not in caplog.text


# ---------------------------------------------------------------------------------------------------
# KG4 全停止で 0 回
# ---------------------------------------------------------------------------------------------------
async def test_halt_all_stops_take_and_investigate_and_nothing_is_sent(env):
    iid = env.mk()
    handed = await env.handed_incident()
    env.set_halt(True)

    data = await env.take()
    assert data == {"incident": None, "reason": "halted"}
    assert env.state(iid)[0] == 0

    resp = await env.investigate(handed)
    assert resp.status_code == 409
    assert resp.json()["detail"] == "OPS_GUARD_HALTED"
    assert len(env.fire_calls) == 0
    assert env.guard_events(handed) == []


async def test_after_resume_take_and_investigate_work_again(env):
    iid = env.mk()
    env.set_halt(True)
    assert (await env.take())["reason"] == "halted"
    env.set_halt(False)
    data = await env.take()
    assert data["reason"] == "handed"
    assert data["incident"]["id"] == iid


# ---------------------------------------------------------------------------------------------------
# KG5 数えと選び方
# ---------------------------------------------------------------------------------------------------
async def test_take_response_shape_and_state(env):
    iid = env.mk()
    data = await env.take()
    assert data["reason"] == "handed"
    inc = data["incident"]
    assert set(inc) == {
        "id",
        "alertname",
        "severity",
        "status",
        "labels",
        "annotations",
        "first_notified_at",
        "resolved_at",
        "first_aid_result",
    }
    assert inc["id"] == iid
    assert inc["labels"] == {"tier": "page"}
    count, handed_at, _ = env.state(iid)
    assert count == 1
    assert handed_at == env.now


async def test_none_when_nothing_to_hand(env):
    assert await env.take() == {"incident": None, "reason": "none"}


@pytest.mark.parametrize("floor", ["", "   ", "not-a-time", "2026-12-01T00:00:00"])
async def test_no_floor_when_empty_malformed_or_without_timezone(env, monkeypatch, floor):
    iid = env.mk()
    monkeypatch.setenv("OPS_GUARD_FLOOR", floor)
    assert await env.take() == {"incident": None, "reason": "no_floor"}
    assert env.state(iid)[0] == 0


async def test_incident_before_floor_is_not_handed_even_after_raising_floor(env, monkeypatch):
    old = env.mk(first=_t(0, 0, 0, day=1) - timedelta(hours=1))  # 下限の 1 時間前
    new = env.mk(first=_t(11))
    assert (await env.take())["incident"]["id"] == new
    assert env.state(old)[0] == 0
    # 下限を上げても、前の件は渡らない
    monkeypatch.setenv("OPS_GUARD_FLOOR", "2026-12-02T11:30:00+09:00")
    mid = env.mk(first=_t(11, 10))
    assert await env.take() == {"incident": None, "reason": "none"}
    assert env.state(mid)[0] == 0
    assert env.state(old)[0] == 0


async def test_same_incident_is_not_handed_twice(env):
    iid = env.mk()
    assert (await env.take())["incident"]["id"] == iid
    assert await env.take() == {"incident": None, "reason": "none"}
    assert env.state(iid)[0] == 1


async def test_rehand_once_after_fifteen_minutes_without_ai_start(env):
    iid = env.mk(count=1, handed_at=env.now - timedelta(minutes=16))
    data = await env.take()
    assert data["reason"] == "rehanded"
    assert data["incident"]["id"] == iid
    count, handed_at, _ = env.state(iid)
    assert count == 2
    assert handed_at == env.now
    # 渡し直しは 1 回だけ
    env.now = env.now + timedelta(minutes=30)
    assert await env.take() == {"incident": None, "reason": "none"}
    assert env.state(iid)[0] == 2


async def test_no_rehand_before_fifteen_minutes_or_after_ai_started_or_below_floor(env, monkeypatch):
    early = env.mk(count=1, handed_at=env.now - timedelta(minutes=14))
    started = env.mk(count=1, handed_at=env.now - timedelta(minutes=30), ai_started=env.now - timedelta(minutes=20))
    assert await env.take() == {"incident": None, "reason": "none"}
    assert env.state(early)[0] == 1 and env.state(started)[0] == 1
    # 15 分たって、下限を超えて上げると渡し直さない
    env.now = env.now + timedelta(minutes=10)
    monkeypatch.setenv("OPS_GUARD_FLOOR", "2026-12-02T12:00:00+09:00")
    assert await env.take() == {"incident": None, "reason": "none"}
    assert env.state(early)[0] == 1


async def test_discord_origin_is_not_handed(env):
    env.mk(source="discord")
    assert await env.take() == {"incident": None, "reason": "none"}


async def test_alertname_outside_the_twelve_is_not_handed(env):
    env.mk(alertname="TestAlert")
    assert await env.take() == {"incident": None, "reason": "none"}


async def test_resolved_incident_is_also_handed(env):
    iid = env.mk(status="resolved", resolved_at=env.now - timedelta(minutes=1))
    data = await env.take()
    assert data["reason"] == "handed"
    assert data["incident"]["id"] == iid
    assert data["incident"]["status"] == "resolved"


async def test_page_is_handed_right_away(env):
    iid = env.mk(tier="page", first=env.now - timedelta(seconds=1))
    assert (await env.take())["incident"]["id"] == iid


async def test_ticket_waits_for_nine_jst_and_for_a_previous_day(env):
    iid = env.mk(tier="ticket", first=_t(23, 0, day=1))  # 前の日
    env.now = _t(8, 59, 59)
    assert await env.take() == {"incident": None, "reason": "none"}
    env.now = _t(9, 0, 0)
    data = await env.take()
    assert data["reason"] == "handed"
    assert data["incident"]["id"] == iid


async def test_ticket_of_today_is_not_handed(env):
    env.mk(tier="ticket", first=_t(0, 10))
    env.now = _t(10)
    assert await env.take() == {"incident": None, "reason": "none"}


@pytest.mark.parametrize(
    "first_aid,expected",
    [(None, False), ("recovered", False), ("not_recovered", True), ("escalated", True)],
)
async def test_auto_is_handed_only_when_first_aid_did_not_recover(env, first_aid, expected):
    iid = env.mk(tier="auto", first_aid=first_aid)
    data = await env.take()
    if expected:
        assert data["incident"]["id"] == iid
        assert data["reason"] == "handed"
    else:
        assert data == {"incident": None, "reason": "none"}


async def test_page_comes_before_auto_before_ticket_and_older_first(env):
    env.now = _t(12)
    ticket = env.mk(tier="ticket", first=_t(8, 0, day=1))
    auto = env.mk(tier="auto", first_aid="escalated", first=_t(9, 0, day=1))
    page_new = env.mk(tier="page", first=_t(11, 30))
    page_old = env.mk(tier="page", first=_t(11, 0))
    order = []
    for _ in range(4):
        order.append((await env.take())["incident"]["id"])
    assert order == [page_old, page_new, auto, ticket]
    assert await env.take() == {"incident": None, "reason": "none"}


async def test_limit_day_on_the_21st_when_limit_not_hit_before(env):
    env.now = _t(12)
    # 今日の朝に 19 回渡した（直前の 60 分の外）
    env.handed_many(19, _t(9, 30))
    a = env.mk()
    b = env.mk()
    first = await env.take()
    assert first["reason"] == "handed"
    second = await env.take()
    assert second == {"incident": None, "reason": "limit_day"}
    assert env.state(a)[0] + env.state(b)[0] == 1


async def test_limit_day_checked_with_both_counts_over_the_limit(env):
    env.now = _t(0, 30, day=3)
    env.handed_many(20, _t(0, 10, day=3))  # 前 60 分にも今日にも 20 回
    env.mk(first=_t(0, 20, day=3))
    assert await env.take() == {"incident": None, "reason": "limit_day"}


async def test_limit_hour_across_midnight_and_counts_reset_in_the_new_day(env):
    env.handed_many(20, _t(23, 45))
    env.now = _t(0, 30, day=3)
    pending = env.mk(first=_t(0, 20, day=3))
    # 0:30 は前の 60 分に 20 回。今日はまだ 0 回
    assert await env.take() == {"incident": None, "reason": "limit_hour"}
    assert env.state(pending)[0] == 0
    # 60 分たてば、日が変わっているので渡る
    env.now = _t(1, 0, day=3) + timedelta(minutes=1)
    assert (await env.take())["reason"] == "handed"


async def test_day_boundary_pair_2330_and_0030(env):
    env.handed_many(20, _t(22, 45))
    pending = env.mk(first=_t(23, 0))
    env.now = _t(23, 30)
    assert await env.take() == {"incident": None, "reason": "limit_day"}
    # 日付が変わった 0:30 は、今日の数が 0・前の 60 分（23:30〜）の数も 0 になる
    env.now = _t(0, 30, day=3)
    data = await env.take()
    assert data["reason"] == "handed"
    assert data["incident"]["id"] == pending


async def test_concurrent_takes_hand_the_same_incident_only_once(env):
    iid = env.mk()
    r1, r2 = await asyncio.gather(
        env.client.post(f"{_BASE}/take", headers=guard()),
        env.client.post(f"{_BASE}/take", headers=guard()),
    )
    assert r1.status_code == 200 and r2.status_code == 200
    reasons = sorted([r1.json()["reason"], r2.json()["reason"]])
    assert reasons == ["handed", "none"]
    handed_ids = [r.json()["incident"]["id"] for r in (r1, r2) if r.json()["incident"]]
    assert handed_ids == [iid]
    assert env.state(iid)[0] == 1


async def test_concurrent_takes_respect_the_hourly_limit(env):
    env.now = _t(0, 30, day=3)
    env.handed_many(19, _t(23, 45))  # 前 60 分に 19 回・今日は 0 回
    env.mk(first=_t(0, 10, day=3))
    env.mk(first=_t(0, 11, day=3))
    r1, r2 = await asyncio.gather(
        env.client.post(f"{_BASE}/take", headers=guard()),
        env.client.post(f"{_BASE}/take", headers=guard()),
    )
    reasons = sorted([r1.json()["reason"], r2.json()["reason"]])
    assert reasons == ["handed", "limit_hour"]


# ---------------------------------------------------------------------------------------------------
# investigate・summary・GET・report
# ---------------------------------------------------------------------------------------------------
async def test_not_handed_incident_is_404_on_every_incident_route(env):
    iid = env.mk()  # 渡していない
    assert (await env.client.get(f"{_BASE}/incidents/{iid}", headers=guard())).status_code == 404
    assert (await env.investigate(iid)).status_code == 404
    assert (await env.client.get(f"{_BASE}/incidents/{iid}/report", headers=guard())).status_code == 404
    assert (await env.summary(iid)).status_code == 404
    assert len(env.fire_calls) == 0


async def test_get_incident_sets_ai_started_at_only_once_and_shows_investigate_detail(env):
    iid = await env.handed_incident()
    resp = await env.client.get(f"{_BASE}/incidents/{iid}", headers=guard())
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == iid and body["alertname"] == "ServiceDown"
    assert body["investigate"] is None
    assert env.state(iid)[2] == env.now
    # 2 回目は上書きしない
    env.now = env.now + timedelta(minutes=5)
    await env.client.get(f"{_BASE}/incidents/{iid}", headers=guard())
    assert env.state(iid)[2] == env.now - timedelta(minutes=5)
    # investigate の後は detail が見える
    assert (await env.investigate(iid, playbook="HighMemoryUsage", request="メモリを調べて")).status_code == 200
    body = (await env.client.get(f"{_BASE}/incidents/{iid}", headers=guard())).json()
    assert body["investigate"] == {
        "guard_step": "investigate",
        "playbook": "HighMemoryUsage",
        "request": "メモリを調べて",
    }


async def test_investigate_success_sends_fire_once_and_records_state(env):
    iid = await env.handed_incident()
    resp = await env.investigate(iid, playbook="ServiceDown", request="サービスが落ちています")
    assert resp.status_code == 200
    assert resp.json() == {"incident_id": iid, "fired": True}
    assert len(env.fire_calls) == 1
    call = env.fire_calls[0]
    assert call["routine_id"] == _ROUTINE_ID and call["fire_token"] == _FIRE_KEY
    assert iid in call["message"] and "ServiceDown" in call["message"] and len(call["message"]) <= 8000
    # 出来事 1 行・決まった 3 つの鍵だけ
    events = env.guard_events(iid)
    assert len(events) == 1
    assert events[0][0] == {
        "guard_step": "investigate",
        "playbook": "ServiceDown",
        "request": "サービスが落ちています",
    }
    # ai_started_at が入り、札が作られている
    assert env.state(iid)[2] == env.now
    ticket = re.search(r"札: (\S+)", call["message"]).group(1)
    stored = env.one("SELECT ticket_hash FROM ops_case.cases WHERE incident_id = %s", (iid,))
    assert stored == hashlib.sha256(ticket.encode("utf-8")).hexdigest()


async def test_investigate_second_call_is_409_and_fire_is_not_called_again(env):
    iid = await env.handed_incident()
    assert (await env.investigate(iid)).status_code == 200
    resp = await env.investigate(iid)
    assert resp.status_code == 409
    assert resp.json()["detail"] == "OPS_GUARD_ALREADY"
    assert len(env.fire_calls) == 1
    assert len(env.guard_events(iid)) == 1


async def test_investigate_rejects_unknown_playbook_with_422_even_when_fire_is_unconfigured(env, monkeypatch):
    iid = await env.handed_incident()
    monkeypatch.setenv("OPS_GUARD_FIRE_TOKEN", "")
    resp = await env.investigate(iid, playbook="TestAlert")
    assert resp.status_code == 422
    resp = await env.client.post(
        f"{_BASE}/incidents/{iid}/investigate", headers=guard(), json={"playbook": "ServiceDown", "request": ""}
    )
    assert resp.status_code == 422
    resp = await env.investigate(iid, request="あ" * 2001)
    assert resp.status_code == 422
    assert env.guard_events(iid) == []


@pytest.mark.parametrize(
    "token,routine",
    [("", _ROUTINE_ID), (_FIRE_KEY, ""), (_FIRE_KEY, "routine_1"), (_FIRE_KEY, "trig_a/../b"), (_FIRE_KEY, "trig_")],
    ids=["no_token", "no_routine", "routine_bad_prefix", "routine_path_chars", "routine_empty_suffix"],
)
async def test_investigate_503_when_fire_config_is_empty_or_malformed_and_nothing_is_written(
    env, monkeypatch, token, routine
):
    iid = await env.handed_incident()
    monkeypatch.setenv("OPS_GUARD_FIRE_TOKEN", token)
    monkeypatch.setenv("OPS_GUARD_ROUTINE_ID", routine)
    resp = await env.investigate(iid)
    assert resp.status_code == 503
    assert resp.json()["detail"] == "OPS_GUARD_FIRE_UNCONFIGURED"
    assert env.guard_events(iid) == []
    assert env.one("SELECT count(*) FROM ops_case.cases WHERE incident_id = %s", (iid,)) == 0
    assert env.state(iid)[2] is None
    assert len(env.fire_calls) == 0


async def test_ticket_never_leaks_on_success_failure_or_exception(env, caplog):
    # 成功: 応答は incident_id と fired だけ
    ok = await env.handed_incident()
    with caplog.at_level(logging.DEBUG):
        resp = await env.investigate(ok)
    ticket = re.search(r"札: (\S+)", env.fire_calls[-1]["message"]).group(1)
    assert resp.status_code == 200
    assert set(resp.json()) == {"incident_id", "fired"}
    assert ticket not in resp.text and ticket not in caplog.text

    # /fire が 2xx 以外
    bad = await env.handed_incident()
    env.fire_returns(500)
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        resp = await env.investigate(bad)
    ticket = re.search(r"札: (\S+)", env.fire_calls[-1]["message"]).group(1)
    assert resp.status_code == 502
    assert resp.json()["detail"] == "OPS_GUARD_FIRE_FAILED"
    assert ticket not in resp.text and ticket not in caplog.text
    assert _FIRE_KEY not in resp.text and _FIRE_KEY not in caplog.text
    # 出来事と札は残る。2 回目は 409 で /fire を呼ばない
    assert len(env.guard_events(bad)) == 1
    assert env.one("SELECT count(*) FROM ops_case.cases WHERE incident_id = %s", (bad,)) == 1
    calls_before = len(env.fire_calls)
    assert (await env.investigate(bad)).status_code == 409
    assert len(env.fire_calls) == calls_before

    # /fire が例外（時間切れなど）
    boom = await env.handed_incident()
    env.fire_returns(raises=True)
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        resp = await env.investigate(boom)
    ticket = re.search(r"札: (\S+)", env.fire_calls[-1]["message"]).group(1)
    assert resp.status_code == 502
    assert ticket not in resp.text and ticket not in caplog.text


async def test_summary_once_then_409_even_when_detail_carries_guard_step(env):
    iid = await env.handed_incident()
    resp = await env.summary(iid, note="調べた", detail={"guard_step": "investigate", "x": 1})
    assert resp.status_code == 200
    events = env.guard_events(iid)
    assert len(events) == 1
    assert events[0][0] == {
        "guard_step": "summary",
        "note": "調べた",
        "detail": {"guard_step": "investigate", "x": 1},
    }
    resp = await env.summary(iid, note="もう一度", detail={"guard_step": "summary"})
    assert resp.status_code == 409
    assert resp.json()["detail"] == "OPS_GUARD_ALREADY"
    resp = await env.summary(iid, note="もう一度", detail={"guard_step": "investigate"})
    assert resp.status_code == 409
    assert len(env.guard_events(iid)) == 1


async def test_summary_validation_and_size_limit(env):
    iid = await env.handed_incident()
    for body in (
        {"note": "", "detail": {}},
        {"note": "あ" * 2001, "detail": {}},
        {"note": "x"},
        {"note": "x", "detail": {}, "guard_step": "summary"},
        {"note": "x", "detail": {"blob": "a" * 8000}},
    ):
        resp = await env.client.post(f"{_BASE}/incidents/{iid}/summary", headers=guard(), json=body)
        assert resp.status_code == 422, body
    assert env.guard_events(iid) == []
    # 8000 バイトに収まる大きさは受ける
    resp = await env.summary(iid, detail={"blob": "a" * 7000})
    assert resp.status_code == 200


async def test_investigate_then_summary_are_separate_steps(env):
    iid = await env.handed_incident()
    assert (await env.investigate(iid)).status_code == 200
    assert (await env.summary(iid)).status_code == 200
    steps = sorted(e[0]["guard_step"] for e in env.guard_events(iid))
    assert steps == ["investigate", "summary"]


async def test_report_reads_only_the_investigation_row_and_404_when_missing(env):
    iid = await env.handed_incident()
    assert (await env.client.get(f"{_BASE}/incidents/{iid}/report", headers=guard())).status_code == 404
    assert (await env.investigate(iid)).status_code == 200  # 札（ops_case.cases の行）ができる
    assert (await env.client.get(f"{_BASE}/incidents/{iid}/report", headers=guard())).status_code == 404
    env.run(
        "INSERT INTO ops_case.reports (incident_id, kind, status, summary, cause, evidence, proposal, risk,"
        " needs_decision) VALUES (%s, 'verification', 'reported', '確かめ', NULL, '[]'::jsonb, '[]'::jsonb, NULL, NULL)",
        (iid,),
    )
    assert (await env.client.get(f"{_BASE}/incidents/{iid}/report", headers=guard())).status_code == 404
    env.run(
        "INSERT INTO ops_case.reports (incident_id, kind, status, summary, cause, evidence, proposal, risk,"
        " needs_decision) VALUES (%s, 'investigation', 'reported', '調べた', '原因', '[\"e\"]'::jsonb,"
        " '[\"p\"]'::jsonb, 'low', 'なし')",
        (iid,),
    )
    resp = await env.client.get(f"{_BASE}/incidents/{iid}/report", headers=guard())
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {
        "id",
        "incident_id",
        "kind",
        "status",
        "summary",
        "cause",
        "evidence",
        "proposal",
        "risk",
        "needs_decision",
        "received_at",
    }
    assert body["kind"] == "investigation" and body["summary"] == "調べた" and body["incident_id"] == iid


# ---------------------------------------------------------------------------------------------------
# G1-2 過去の行に値を書かない（migration）
# ---------------------------------------------------------------------------------------------------
async def test_migration_does_not_write_values_into_existing_rows_and_is_idempotent(base_db):
    c = base_db.admin.cursor()
    c.execute(
        "INSERT INTO public.ops_incidents (fingerprint, starts_at, alertname, status, first_notified_at,"
        " last_notified_at) VALUES ('before-migration', now(), 'ServiceDown', 'firing', now(), now())"
        " RETURNING id::text"
    )
    iid = c.fetchone()[0]
    _apply_guard_migration(c)
    _apply_guard_migration(c)  # 2 回流しても落ちない
    c.execute("SELECT guard_handed_count, guard_handed_at FROM public.ops_incidents WHERE id = %s", (iid,))
    assert c.fetchone() == (0, None)


async def test_migration_down_removes_columns_and_index_but_keeps_actor_rule(base_db):
    c = base_db.admin.cursor()
    _apply_guard_migration(c)
    c.execute(_read(_GUARD_MIGRATION_DOWN))
    c.execute(
        "SELECT count(*) FROM information_schema.columns WHERE table_schema = 'public'"
        " AND table_name = 'ops_incidents' AND column_name IN ('guard_handed_at', 'guard_handed_count')"
    )
    assert c.fetchone()[0] == 0
    c.execute("SELECT count(*) FROM pg_indexes WHERE indexname = 'ux_ops_incident_events_guard_step'")
    assert c.fetchone()[0] == 0
    c.execute(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ops_incident_events_actor_check'"
    )
    assert "ops_guard" in c.fetchone()[0]


async def test_guard_handed_count_rule_is_zero_to_two(base_db):
    import psycopg2

    c = base_db.admin.cursor()
    _apply_guard_migration(c)
    with pytest.raises(psycopg2.Error):
        c.execute(
            "INSERT INTO public.ops_incidents (fingerprint, starts_at, alertname, status, first_notified_at,"
            " last_notified_at, guard_handed_count) VALUES ('x', now(), 'ServiceDown', 'firing', now(), now(), 3)"
        )


# ---------------------------------------------------------------------------------------------------
# G1-4 指示書と種類の一覧が同じ・G1-7 app 側で閉じる
# ---------------------------------------------------------------------------------------------------
async def test_playbook_constant_matches_the_headings_of_the_instruction_document():
    from app.routers.ops_guard import PLAYBOOKS

    text = (_ROOT / "docs" / "ai-agents" / "ops-incident-agent.md").read_text("utf-8")
    found = re.findall(r"^### 3-(\d+)\. (\S+)\s*$", text, flags=re.MULTILINE)
    numbers = [int(n) for n, _ in found if 2 <= int(n) <= 13]
    names = [name for n, name in found if 2 <= int(n) <= 13]
    assert numbers == list(range(2, 14))
    assert len(names) == 12
    assert list(PLAYBOOKS) == names


async def test_nginx_closes_guard_on_app_side_and_limits_to_monitor_server_on_api_side():
    conf = (_ROOT / "nginx" / "nginx.conf").read_text("utf-8")
    block = re.compile(r"location \^~ /api/v1/ops/guard/ \{(.*?)\n    \}", re.DOTALL)
    blocks = block.findall(conf)
    assert len(blocks) == 2
    app_side = [b for b in blocks if "return 404;" in b]
    api_side = [b for b in blocks if "allow 49.212.160.98;" in b]
    assert len(app_side) == 1 and len(api_side) == 1
    assert "deny all;" in api_side[0]
    assert "client_max_body_size 64k;" in api_side[0]
    assert "limit_req zone=api burst=20;" in api_side[0]
    # app 側は /api/ の全部を通す location より前に置く
    guard_pos = conf.index("location ^~ /api/v1/ops/guard/")
    assert conf.index("return 404;", guard_pos) < conf.index("location /api/ {", guard_pos)
