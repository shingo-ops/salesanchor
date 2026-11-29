"""保守 API（ADR-1012 段階2 便B）の試験。実 PostgreSQL（アプリのロール）で口を叩く。"""
from __future__ import annotations

import os
import types
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from tests.ops_control_lock import ops_control_lock
from tests.rls_bootstrap import _apply_migration, public_bootstrap_lock

ADMIN_PG_URL = (
    os.getenv("RLS_ADMIN_DATABASE_URL")
    or os.getenv("TEST_PG_URL")
)
APP_PG_URL = os.getenv("RLS_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.skipif(
        not ADMIN_PG_URL or not APP_PG_URL,
        reason=(
            "実 PostgreSQL 環境が必要 "
            "(RLS_ADMIN_DATABASE_URL / RLS_TEST_DATABASE_URL 未設定)。"
        ),
    ),
    pytest.mark.asyncio,
]

_MIGRATION = "20261016_100000_create_ops_incident_tables.sql"
_BASE = "/api/v1/ops"


class _Env:
    def __init__(self, admin_engine, app_engine, client, ingest_token, api_token):
        self.admin_engine = admin_engine
        self.app_engine = app_engine
        self.client = client
        self.ingest_token = ingest_token
        self.api_token = api_token
        self.fingerprints: list[str] = []

    def new_fingerprint(self) -> str:
        fp = "test-ops-api-" + uuid.uuid4().hex
        self.fingerprints.append(fp)
        return fp

    def ingest_headers(self):
        return {"Authorization": f"Bearer {self.ingest_token}"}

    def api_headers(self):
        return {"Authorization": f"Bearer {self.api_token}"}

    async def admin_fetch(self, sql: str, params: dict | None = None):
        from sqlalchemy import text

        async with self.admin_engine.connect() as conn:
            result = await conn.execute(text(sql), params or {})
            return [dict(r) for r in result.mappings().all()]


def _alert(fingerprint: str, *, status="firing", starts_at=None, ends_at=None, **extra_labels):
    starts_at = starts_at or datetime(2026, 10, 16, 0, 0, 0, tzinfo=timezone.utc)
    alert = {
        "status": status,
        "labels": {"alertname": "TestAlert", "severity": "warning", **extra_labels},
        "annotations": {"summary": "test"},
        "startsAt": starts_at.isoformat(),
        "fingerprint": fingerprint,
    }
    if ends_at is not None:
        alert["endsAt"] = ends_at.isoformat()
    return alert


def _payload(*alerts):
    return {"receiver": "ops-test", "status": "firing", "groupKey": "g", "alerts": list(alerts)}


@pytest_asyncio.fixture
async def env(monkeypatch):
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker

    from app.database import get_db
    from app.main import app

    admin_engine = create_async_engine(ADMIN_PG_URL, echo=False)
    app_engine = create_async_engine(APP_PG_URL, echo=False)
    async with public_bootstrap_lock(admin_engine):
        await _apply_migration(admin_engine, _MIGRATION)

    ingest_token = "test-ingest-" + uuid.uuid4().hex
    api_token = "test-api-" + uuid.uuid4().hex
    monkeypatch.setenv("OPS_INGEST_TOKEN", ingest_token)
    monkeypatch.setenv("OPS_API_TOKEN", api_token)

    factory = sessionmaker(app_engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            holder = _Env(admin_engine, app_engine, client, ingest_token, api_token)
            yield holder
    finally:
        app.dependency_overrides.clear()
        async with admin_engine.begin() as conn:
            for fp in holder.fingerprints:
                await conn.execute(
                    text(
                        "DELETE FROM public.ops_incident_events WHERE incident_id IN "
                        "(SELECT id FROM public.ops_incidents WHERE fingerprint = :fp)"
                    ),
                    {"fp": fp},
                )
                await conn.execute(
                    text(
                        "UPDATE public.ops_incidents SET recurrence_of = NULL "
                        "WHERE fingerprint = :fp"
                    ),
                    {"fp": fp},
                )
                await conn.execute(
                    text("DELETE FROM public.ops_incidents WHERE fingerprint = :fp"),
                    {"fp": fp},
                )
        await admin_engine.dispose()
        await app_engine.dispose()


async def _clear_control(env: _Env):
    from sqlalchemy import text

    # 共有 DB の後片付けは public_bootstrap_lock の中で commit まで終える
    async with public_bootstrap_lock(env.admin_engine):
        async with env.admin_engine.begin() as conn:
            await conn.execute(text("DELETE FROM public.ops_control WHERE id = 1"))


async def _incidents(env: _Env, fp: str):
    return await env.admin_fetch(
        "SELECT * FROM public.ops_incidents WHERE fingerprint = :fp ORDER BY starts_at",
        {"fp": fp},
    )


async def _events(env: _Env, incident_id):
    return await env.admin_fetch(
        "SELECT * FROM public.ops_incident_events WHERE incident_id = :id ORDER BY occurred_at",
        {"id": incident_id},
    )


async def test_ingest_creates_incident_and_event(env):
    fp = env.new_fingerprint()
    resp = await env.client.post(
        f"{_BASE}/alertmanager", json=_payload(_alert(fp)), headers=env.ingest_headers()
    )
    assert resp.status_code == 200
    assert resp.json() == {"received": 1, "created": 1, "updated": 0}

    rows = await _incidents(env, fp)
    assert len(rows) == 1
    assert rows[0]["notify_count"] == 1
    assert rows[0]["status"] == "firing"
    events = await _events(env, rows[0]["id"])
    assert len(events) == 1
    assert events[0]["kind"] == "notified"
    assert events[0]["actor"] == "alertmanager"


async def test_ingest_same_alert_twice_merges(env):
    fp = env.new_fingerprint()
    body = _payload(_alert(fp))
    for _ in range(2):
        resp = await env.client.post(
            f"{_BASE}/alertmanager", json=body, headers=env.ingest_headers()
        )
        assert resp.status_code == 200
    assert resp.json() == {"received": 1, "created": 0, "updated": 1}

    rows = await _incidents(env, fp)
    assert len(rows) == 1
    assert rows[0]["notify_count"] == 2
    assert len(await _events(env, rows[0]["id"])) == 2


async def test_ingest_resolved_sets_resolved_at(env):
    fp = env.new_fingerprint()
    starts = datetime(2026, 10, 16, 0, 0, 0, tzinfo=timezone.utc)
    ends = starts + timedelta(minutes=5)
    await env.client.post(
        f"{_BASE}/alertmanager",
        json=_payload(_alert(fp, starts_at=starts)),
        headers=env.ingest_headers(),
    )
    resp = await env.client.post(
        f"{_BASE}/alertmanager",
        json=_payload(_alert(fp, status="resolved", starts_at=starts, ends_at=ends)),
        headers=env.ingest_headers(),
    )
    assert resp.status_code == 200
    rows = await _incidents(env, fp)
    assert len(rows) == 1
    assert rows[0]["status"] == "resolved"
    assert rows[0]["resolved_at"] == ends


async def test_ingest_recurrence_links_previous(env):
    fp = env.new_fingerprint()
    first = datetime(2026, 10, 16, 0, 0, 0, tzinfo=timezone.utc)
    second = first + timedelta(hours=1)
    for starts in (first, second):
        resp = await env.client.post(
            f"{_BASE}/alertmanager",
            json=_payload(_alert(fp, starts_at=starts)),
            headers=env.ingest_headers(),
        )
        assert resp.status_code == 200
    rows = await _incidents(env, fp)
    assert len(rows) == 2
    assert rows[0]["recurrence_of"] is None
    assert rows[1]["recurrence_of"] == rows[0]["id"]


async def test_ingest_rejects_missing_wrong_or_empty_token(env, monkeypatch):
    fp = env.new_fingerprint()
    body = _payload(_alert(fp))
    resp = await env.client.post(f"{_BASE}/alertmanager", json=body)
    assert resp.status_code == 401
    resp = await env.client.post(
        f"{_BASE}/alertmanager", json=body, headers=env.api_headers()
    )
    assert resp.status_code == 401

    monkeypatch.setenv("OPS_INGEST_TOKEN", "")
    for token in ("", "anything", env.ingest_token):
        resp = await env.client.post(
            f"{_BASE}/alertmanager",
            json=body,
            headers={"Authorization": f"Bearer {token}"} if token else {},
        )
        assert resp.status_code == 401
    assert await _incidents(env, fp) == []


async def test_ingest_payload_limits_return_413(env):
    fp = env.new_fingerprint()
    big = _alert(fp)
    big["annotations"] = {"summary": "x" * 300000}
    resp = await env.client.post(
        f"{_BASE}/alertmanager", json=_payload(big), headers=env.ingest_headers()
    )
    assert resp.status_code == 413
    assert await _incidents(env, fp) == []

    alerts = []
    for _ in range(101):
        alerts.append(_alert(env.new_fingerprint()))
    resp = await env.client.post(
        f"{_BASE}/alertmanager", json=_payload(*alerts), headers=env.ingest_headers()
    )
    assert resp.status_code == 413
    for a in alerts:
        assert await _incidents(env, a["fingerprint"]) == []


async def test_reader_rejects_ingest_token_and_empty_env(env, monkeypatch):
    resp = await env.client.get(
        f"{_BASE}/incidents", headers={"Authorization": f"Bearer {env.ingest_token}"}
    )
    assert resp.status_code == 401

    monkeypatch.setenv("OPS_API_TOKEN", "")
    resp = await env.client.get(
        f"{_BASE}/incidents", headers={"Authorization": f"Bearer {env.api_token}"}
    )
    assert resp.status_code == 401


async def test_list_and_detail_with_ops_token(env):
    fp = env.new_fingerprint()
    await env.client.post(
        f"{_BASE}/alertmanager", json=_payload(_alert(fp)), headers=env.ingest_headers()
    )
    resp = await env.client.get(
        f"{_BASE}/incidents?limit=100", headers=env.api_headers()
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    mine = [i for i in items if i["fingerprint"] == fp]
    assert len(mine) == 1

    resp = await env.client.get(
        f"{_BASE}/incidents/{mine[0]['id']}", headers=env.api_headers()
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["incident"]["fingerprint"] == fp
    assert len(data["events"]) == 1

    resp = await env.client.get(
        f"{_BASE}/incidents/{uuid.uuid4()}", headers=env.api_headers()
    )
    assert resp.status_code == 404


async def test_annotate_updates_allowed_fields_only(env):
    fp = env.new_fingerprint()
    await env.client.post(
        f"{_BASE}/alertmanager", json=_payload(_alert(fp)), headers=env.ingest_headers()
    )
    row = (await _incidents(env, fp))[0]

    resp = await env.client.post(
        f"{_BASE}/incidents/{row['id']}/events",
        json={
            "kind": "annotated",
            "note": "memo",
            "fields": {"root_cause": "disk full", "fix_pr": 4400},
        },
        headers=env.api_headers(),
    )
    assert resp.status_code == 200
    assert resp.json()["updated_fields"] == ["fix_pr", "root_cause"]

    after = (await _incidents(env, fp))[0]
    assert after["root_cause"] == "disk full"
    assert after["fix_pr"] == 4400
    events = await _events(env, row["id"])
    assert [e["kind"] for e in events].count("annotated") == 1

    resp = await env.client.post(
        f"{_BASE}/incidents/{row['id']}/events",
        json={"kind": "annotated", "fields": {"status": "resolved"}},
        headers=env.api_headers(),
    )
    assert resp.status_code == 422
    assert (await _incidents(env, fp))[0]["status"] == "firing"


async def test_halt_with_ops_token_resume_requires_super_admin(env, monkeypatch):
    async def make_user(is_super_admin: bool):
        async def fake_get_current_user(request, cred, db):
            return types.SimpleNamespace(id=777, is_super_admin=is_super_admin)

        monkeypatch.setattr("app.routers.ops.get_current_user", fake_get_current_user)

    user_headers = {"Authorization": "Bearer login-token-" + uuid.uuid4().hex}
    async with ops_control_lock(env.admin_engine):
        try:
            resp = await env.client.post(
                f"{_BASE}/control/halt", json={"reason": "test halt"}, headers=env.api_headers()
            )
            assert resp.status_code == 200
            assert resp.json()["halt_all"] is True
            assert resp.json()["changed_by"] == "ops_token"

            resp = await env.client.post(
                f"{_BASE}/control/resume", json={"reason": "test"}, headers=env.api_headers()
            )
            assert resp.status_code == 403

            await make_user(False)
            resp = await env.client.post(
                f"{_BASE}/control/resume", json={"reason": "test"}, headers=user_headers
            )
            assert resp.status_code == 403

            await make_user(True)
            resp = await env.client.post(
                f"{_BASE}/control/resume", json={"reason": "test resume"}, headers=user_headers
            )
            assert resp.status_code == 200
            assert resp.json()["halt_all"] is False
            assert resp.json()["changed_by"] == "super_admin:777"

            resp = await env.client.get(f"{_BASE}/control", headers=env.api_headers())
            assert resp.status_code == 200
            assert resp.json()["halt_all"] is False
        finally:
            await _clear_control(env)


async def test_ingest_continues_while_halted(env):
    fp = env.new_fingerprint()
    async with ops_control_lock(env.admin_engine):
        try:
            resp = await env.client.post(
                f"{_BASE}/control/halt", json={"reason": "test halt"}, headers=env.api_headers()
            )
            assert resp.status_code == 200
            resp = await env.client.post(
                f"{_BASE}/alertmanager",
                json=_payload(_alert(fp)),
                headers=env.ingest_headers(),
            )
            assert resp.status_code == 200
            assert len(await _incidents(env, fp)) == 1
        finally:
            await _clear_control(env)


async def test_rows_invisible_without_operator_flag_after_request(env):
    from sqlalchemy import text

    fp = env.new_fingerprint()
    resp = await env.client.post(
        f"{_BASE}/alertmanager", json=_payload(_alert(fp)), headers=env.ingest_headers()
    )
    assert resp.status_code == 200
    assert len(await _incidents(env, fp)) == 1

    async with env.app_engine.connect() as conn:
        result = await conn.execute(
            text("SELECT count(*) FROM public.ops_incidents WHERE fingerprint = :fp"),
            {"fp": fp},
        )
        assert result.scalar_one() == 0


# ---------------------------------------------------------------------------
# discord-pdca 便1.5: Discord 発の件の口（人の報告・閉じる・round・大きさ・欄の絞り）
# ---------------------------------------------------------------------------


def _discord_report(env: _Env, *, test: bool | None = None, posted_at=None):
    message_id = str(uuid.uuid4().int)[:18]
    env.fingerprints.append(f"discord:{message_id}")
    posted_at = posted_at or datetime(2026, 10, 23, 1, 0, 0, tzinfo=timezone.utc)
    body = {
        "message_id": message_id,
        "posted_at": posted_at.isoformat(),
        "message_url": f"https://discord.com/channels/1/2/{message_id}",
    }
    if test is not None:
        body["test"] = test
    return body


async def _new_discord_incident(env: _Env, **kw):
    body = _discord_report(env, **kw)
    resp = await env.client.post(f"{_BASE}/incidents/human", json=body, headers=env.api_headers())
    assert resp.status_code == 200
    return body, resp.json()["incident_id"]


def _round(**kw):
    return {"step": "start", "n": 1, "at": "2026-10-23T01:05:00+00:00", **kw}


def _as_dict(value):
    # jsonb の戻りが文字列の環境でも比べられるようにする
    import json

    return json.loads(value) if isinstance(value, str) else value


def _fp_of(body: dict) -> str:
    return f"discord:{body['message_id']}"


async def test_human_creates_discord_incident_and_accept_event(env):
    body, incident_id = await _new_discord_incident(env)

    rows = await _incidents(env, _fp_of(body))
    assert len(rows) == 1
    row = rows[0]
    posted = datetime.fromisoformat(body["posted_at"])
    assert str(row["id"]) == incident_id
    assert row["alertname"] == "discord-bug-report"
    assert row["detection_path"] == "human"
    assert row["status"] == "firing"
    assert _as_dict(row["labels"]) == {"source": "discord", "message_url": body["message_url"]}
    assert row["starts_at"] == posted
    assert row["first_notified_at"] == posted
    assert row["last_notified_at"] == posted
    assert row["human_noticed_at"] == posted
    assert row["ai_started_at"] is None
    assert row["notify_count"] == 1
    events = await _events(env, row["id"])
    assert len(events) == 1
    assert events[0]["kind"] == "notified"
    assert events[0]["actor"] == "ops_token"
    detail = _as_dict(events[0]["detail"])
    assert detail["round"]["step"] == "accept"
    assert detail["round"]["n"] == 1
    assert detail["round"]["at"]


async def test_human_same_message_returns_existing_row(env):
    body = _discord_report(env)
    first = await env.client.post(f"{_BASE}/incidents/human", json=body, headers=env.api_headers())
    second = await env.client.post(f"{_BASE}/incidents/human", json=body, headers=env.api_headers())
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["inserted"] is True
    assert second.json()["inserted"] is False
    assert second.json()["incident_id"] == first.json()["incident_id"]
    rows = await _incidents(env, _fp_of(body))
    assert len(rows) == 1
    assert len(await _events(env, rows[0]["id"])) == 1
    assert rows[0]["notify_count"] == 1


async def test_human_test_flag_sets_label(env):
    body_t, _ = await _new_discord_incident(env, test=True)
    body_f, _ = await _new_discord_incident(env, test=False)
    labels_t = _as_dict((await _incidents(env, _fp_of(body_t)))[0]["labels"])
    labels_f = _as_dict((await _incidents(env, _fp_of(body_f)))[0]["labels"])
    assert labels_t["test"] == "true"
    assert "test" not in labels_f


async def test_human_rejects_bad_input_and_ingest_token(env):
    base = _discord_report(env)
    url = f"{_BASE}/incidents/human"
    bad_bodies = [
        {**base, "message_id": "abc"},
        {**base, "message_url": "https://discord.com/channels/1/2/999"},
        {**base, "message_url": f"https://example.com/channels/1/2/{base['message_id']}"},
        {**base, "posted_at": "2026-10-23T01:00:00"},
        {**base, "body": "x"},
    ]
    for bad in bad_bodies:
        resp = await env.client.post(url, json=bad, headers=env.api_headers())
        assert resp.status_code == 422, bad
    resp = await env.client.post(url, json=base, headers=env.ingest_headers())
    assert resp.status_code == 401
    assert await _incidents(env, _fp_of(base)) == []
    assert await _incidents(env, "discord:abc") == []


async def test_close_resolves_discord_incident(env):
    body, incident_id = await _new_discord_incident(env)
    resp = await env.client.post(
        f"{_BASE}/incidents/{incident_id}/close",
        json={"n": 2, "session_id": "s-1"},
        headers=env.api_headers(),
    )
    assert resp.status_code == 200
    assert resp.json()["closed"] is True
    row = (await _incidents(env, _fp_of(body)))[0]
    assert row["status"] == "resolved"
    assert row["resolved_at"] is not None
    events = await _events(env, row["id"])
    assert len(events) == 2
    last = [e for e in events if e["kind"] == "resolved"]
    assert len(last) == 1
    rd = _as_dict(last[0]["detail"])["round"]
    assert rd["step"] == "result"
    assert rd["result"] == "pass"
    assert rd["n"] == 2
    assert rd["session_id"] == "s-1"
    assert rd["at"]


async def test_close_twice_adds_no_second_event(env):
    body, incident_id = await _new_discord_incident(env)
    url = f"{_BASE}/incidents/{incident_id}/close"
    payload = {"n": 2, "session_id": "s-1"}
    await env.client.post(url, json=payload, headers=env.api_headers())
    row1 = (await _incidents(env, _fp_of(body)))[0]
    count1 = len(await _events(env, row1["id"]))
    resp = await env.client.post(url, json=payload, headers=env.api_headers())
    assert resp.status_code == 200
    assert resp.json()["closed"] is False
    row2 = (await _incidents(env, _fp_of(body)))[0]
    assert len(await _events(env, row2["id"])) == count1
    assert row2["resolved_at"] == row1["resolved_at"]


async def test_close_rejects_alertmanager_incident(env):
    fp = env.new_fingerprint()
    await env.client.post(
        f"{_BASE}/alertmanager", json=_payload(_alert(fp)), headers=env.ingest_headers()
    )
    row = (await _incidents(env, fp))[0]
    before = len(await _events(env, row["id"]))
    resp = await env.client.post(
        f"{_BASE}/incidents/{row['id']}/close",
        json={"n": 1, "session_id": "s-1"},
        headers=env.api_headers(),
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "OPS_INCIDENT_NOT_DISCORD"
    assert (await _incidents(env, fp))[0]["status"] == "firing"
    assert len(await _events(env, row["id"])) == before


async def test_close_unknown_incident_returns_404(env):
    resp = await env.client.post(
        f"{_BASE}/incidents/{uuid.uuid4()}/close",
        json={"n": 1, "session_id": "s-1"},
        headers=env.api_headers(),
    )
    assert resp.status_code == 404


async def test_annotate_round_written_into_detail(env):
    body, incident_id = await _new_discord_incident(env)
    url = f"{_BASE}/incidents/{incident_id}/events"
    rd = _round(session_id="s-1", reservation_id="r-1")
    resp = await env.client.post(
        url, json={"kind": "ai", "note": "start", "round": rd}, headers=env.api_headers()
    )
    assert resp.status_code == 200
    events = [e for e in await _events(env, incident_id) if e["kind"] == "ai"]
    assert len(events) == 1
    detail = _as_dict(events[0]["detail"])
    assert set(detail.keys()) == {"fields", "note", "user_id", "round"}
    assert detail["round"] == rd

    resp = await env.client.post(
        url,
        json={
            "kind": "ai",
            "round": _round(step="result", result="fail", reason="failed"),
        },
        headers=env.api_headers(),
    )
    assert resp.status_code == 200

    resp = await env.client.post(
        url,
        json={"kind": "ai", "round": _round(at="2026-10-23T10:05:00+09:00")},
        headers=env.api_headers(),
    )
    assert resp.status_code == 200
    events = [e for e in await _events(env, incident_id) if e["kind"] == "ai"]
    ats = [_as_dict(e["detail"])["round"]["at"] for e in events]
    assert ats.count("2026-10-23T01:05:00+00:00") == 3


async def test_annotate_round_rejects_bad_values(env):
    body, incident_id = await _new_discord_incident(env)
    url = f"{_BASE}/incidents/{incident_id}/events"
    before = len(await _events(env, incident_id))
    bad_payloads = [
        {"kind": "ai", "round": _round(step="accept")},
        {"kind": "ai", "round": _round(n=0)},
        {"kind": "ai", "round": _round(n=100)},
        {"kind": "ai", "round": {**_round(), "extra": 1}},
        {"kind": "ai", "round": _round(step="result", result="pass")},
        {"kind": "ai", "round": _round(step="result")},
        {"kind": "ai", "round": _round(step="start", result="fail")},
        {"kind": "annotated", "round": _round()},
        {"kind": "ai", "note": "x" * 501, "round": _round()},
        {"kind": "ai", "round": _round(session_id="s" * 65)},
    ]
    for bad in bad_payloads:
        resp = await env.client.post(url, json=bad, headers=env.api_headers())
        assert resp.status_code == 422, bad
    assert len(await _events(env, incident_id)) == before


async def test_annotate_without_round_keeps_detail_shape(env):
    fp = env.new_fingerprint()
    await env.client.post(
        f"{_BASE}/alertmanager", json=_payload(_alert(fp)), headers=env.ingest_headers()
    )
    row = (await _incidents(env, fp))[0]
    resp = await env.client.post(
        f"{_BASE}/incidents/{row['id']}/events",
        json={"kind": "annotated", "note": "memo"},
        headers=env.api_headers(),
    )
    assert resp.status_code == 200
    ev = [e for e in await _events(env, row["id"]) if e["kind"] == "annotated"][0]
    assert set(_as_dict(ev["detail"]).keys()) == {"fields", "note", "user_id"}


async def test_annotate_detail_size_limit(env):
    fp = env.new_fingerprint()
    await env.client.post(
        f"{_BASE}/alertmanager", json=_payload(_alert(fp)), headers=env.ingest_headers()
    )
    row = (await _incidents(env, fp))[0]
    url = f"{_BASE}/incidents/{row['id']}/events"
    resp = await env.client.post(
        url, json={"kind": "annotated", "note": "😀" * 1950}, headers=env.api_headers()
    )
    assert resp.status_code == 200
    before = len(await _events(env, row["id"]))
    resp = await env.client.post(
        url,
        json={"kind": "annotated", "note": "😀" * 2000, "fields": {"root_cause": "x"}},
        headers=env.api_headers(),
    )
    assert resp.status_code == 422
    assert resp.json()["detail"] == "OPS_DETAIL_TOO_LARGE"
    assert (await _incidents(env, fp))[0]["root_cause"] is None
    assert len(await _events(env, row["id"])) == before


async def test_annotate_discord_row_rejects_locked_fields(env):
    body, incident_id = await _new_discord_incident(env)
    url = f"{_BASE}/incidents/{incident_id}/events"
    before = len(await _events(env, incident_id))
    locked = [
        {"ai_started_at": "2026-10-23T01:10:00+00:00"},
        {"detection_path": "ai"},
        {"first_aid_started_at": "2026-10-23T01:10:00+00:00"},
        {"first_aid_done_at": "2026-10-23T01:10:00+00:00"},
        {"first_aid_result": "recovered"},
        {"ai_started_at": None},
    ]
    for fields in locked:
        resp = await env.client.post(
            url, json={"kind": "annotated", "fields": fields}, headers=env.api_headers()
        )
        assert resp.status_code == 422, fields
        assert resp.json()["detail"] == "OPS_FIELD_LOCKED_FOR_DISCORD", fields
    row = (await _incidents(env, _fp_of(body)))[0]
    assert row["ai_started_at"] is None
    assert row["detection_path"] == "human"
    assert len(await _events(env, incident_id)) == before
    resp = await env.client.post(
        url,
        json={
            "kind": "annotated",
            "fields": {"review_note": "r", "human_noticed_at": "2026-10-23T01:20:00+00:00"},
        },
        headers=env.api_headers(),
    )
    assert resp.status_code == 200
    row = (await _incidents(env, _fp_of(body)))[0]
    assert row["review_note"] == "r"
    assert row["human_noticed_at"] == datetime(2026, 10, 23, 1, 20, 0, tzinfo=timezone.utc)


async def test_annotate_alert_row_still_accepts_locked_fields(env):
    fp = env.new_fingerprint()
    await env.client.post(
        f"{_BASE}/alertmanager", json=_payload(_alert(fp)), headers=env.ingest_headers()
    )
    row = (await _incidents(env, fp))[0]
    resp = await env.client.post(
        f"{_BASE}/incidents/{row['id']}/events",
        json={
            "kind": "annotated",
            "fields": {"ai_started_at": "2026-10-23T01:10:00+00:00", "detection_path": "ai"},
        },
        headers=env.api_headers(),
    )
    assert resp.status_code == 200
    after = (await _incidents(env, fp))[0]
    assert after["detection_path"] == "ai"
    assert after["ai_started_at"] == datetime(2026, 10, 23, 1, 10, 0, tzinfo=timezone.utc)


async def test_discord_endpoints_record_while_halted(env):
    async with ops_control_lock(env.admin_engine):
        try:
            resp = await env.client.post(
                f"{_BASE}/control/halt", json={"reason": "test halt"}, headers=env.api_headers()
            )
            assert resp.status_code == 200
            body, incident_id = await _new_discord_incident(env)
            resp = await env.client.post(
                f"{_BASE}/incidents/{incident_id}/events",
                json={"kind": "ai", "round": _round()},
                headers=env.api_headers(),
            )
            assert resp.status_code == 200
            resp = await env.client.post(
                f"{_BASE}/incidents/{incident_id}/close",
                json={"n": 1, "session_id": "s-1"},
                headers=env.api_headers(),
            )
            assert resp.status_code == 200
            assert resp.json()["closed"] is True
        finally:
            await _clear_control(env)


# ---------------------------------------------------------------------------
# 便F（ADR-1012 段階3）: auto で未処置の一覧・直近の出来事
# ---------------------------------------------------------------------------


async def _ingest_one(env: _Env, fp: str, **labels):
    resp = await env.client.post(
        f"{_BASE}/alertmanager",
        json=_payload(_alert(fp, **labels)),
        headers=env.ingest_headers(),
    )
    assert resp.status_code == 200
    return (await _incidents(env, fp))[0]


async def test_list_incidents_auto_pending_filter(env):
    auto_fp = env.new_fingerprint()
    page_fp = env.new_fingerprint()
    resolved_fp = env.new_fingerprint()
    auto_row = await _ingest_one(env, auto_fp, tier="auto", service="celery-worker")
    await _ingest_one(env, page_fp, tier="page", service="celery-worker")
    starts = datetime(2026, 10, 16, 0, 0, 0, tzinfo=timezone.utc)
    await _ingest_one(env, resolved_fp, tier="auto", service="celery-beat")
    resp = await env.client.post(
        f"{_BASE}/alertmanager",
        json=_payload(
            _alert(
                resolved_fp,
                status="resolved",
                starts_at=starts,
                ends_at=starts + timedelta(minutes=5),
                tier="auto",
                service="celery-beat",
            )
        ),
        headers=env.ingest_headers(),
    )
    assert resp.status_code == 200

    mine = {auto_fp, page_fp, resolved_fp}
    resp = await env.client.get(
        f"{_BASE}/incidents?tier=auto&first_aid=pending&limit=100",
        headers=env.api_headers(),
    )
    assert resp.status_code == 200
    got = [i["fingerprint"] for i in resp.json()["items"] if i["fingerprint"] in mine]
    assert got == [auto_fp]

    resp = await env.client.post(
        f"{_BASE}/incidents/{auto_row['id']}/events",
        json={
            "kind": "first_aid",
            "fields": {"first_aid_started_at": datetime.now(timezone.utc).isoformat()},
        },
        headers=env.api_headers(),
    )
    assert resp.status_code == 200

    resp = await env.client.get(
        f"{_BASE}/incidents?tier=auto&first_aid=pending&limit=100",
        headers=env.api_headers(),
    )
    assert resp.status_code == 200
    got = [i["fingerprint"] for i in resp.json()["items"] if i["fingerprint"] in mine]
    assert got == []

    resp = await env.client.get(
        f"{_BASE}/incidents?tier=auto&limit=100", headers=env.api_headers()
    )
    assert resp.status_code == 200
    got = sorted(i["fingerprint"] for i in resp.json()["items"] if i["fingerprint"] in mine)
    assert got == sorted([auto_fp, resolved_fp])


async def test_list_events_kind_service_since_filter(env):
    before = datetime.now(timezone.utc) - timedelta(seconds=5)
    worker_fp = env.new_fingerprint()
    beat_fp = env.new_fingerprint()
    worker_row = await _ingest_one(env, worker_fp, tier="auto", service="celery-worker")
    beat_row = await _ingest_one(env, beat_fp, tier="auto", service="celery-beat")
    for row in (worker_row, beat_row):
        resp = await env.client.post(
            f"{_BASE}/incidents/{row['id']}/events",
            json={
                "kind": "first_aid",
                "fields": {"first_aid_started_at": datetime.now(timezone.utc).isoformat()},
            },
            headers=env.api_headers(),
        )
        assert resp.status_code == 200
    mine = {worker_row["id"], beat_row["id"]}
    mine_str = {str(x) for x in mine}

    resp = await env.client.get(
        f"{_BASE}/events",
        params={"kind": "first_aid", "service": "celery-worker", "since": before.isoformat(), "limit": 100},
        headers=env.api_headers(),
    )
    assert resp.status_code == 200
    got = [e for e in resp.json()["items"] if e["incident_id"] in mine_str]
    assert len(got) == 1
    assert got[0]["incident_id"] == str(worker_row["id"])
    assert got[0]["kind"] == "first_aid"
    assert got[0]["service"] == "celery-worker"
    assert got[0]["alertname"] == "TestAlert"
    assert "first_aid_started_at" in _as_dict(got[0]["detail"])["fields"]

    resp = await env.client.get(
        f"{_BASE}/events",
        params={"kind": "notified", "service": "celery-beat", "since": before.isoformat(), "limit": 100},
        headers=env.api_headers(),
    )
    assert resp.status_code == 200
    got = [e["incident_id"] for e in resp.json()["items"] if e["incident_id"] in mine_str]
    assert got == [str(beat_row["id"])]

    future = datetime.now(timezone.utc) + timedelta(hours=1)
    resp = await env.client.get(
        f"{_BASE}/events",
        params={"kind": "first_aid", "since": future.isoformat(), "limit": 100},
        headers=env.api_headers(),
    )
    assert resp.status_code == 200
    assert [e for e in resp.json()["items"] if e["incident_id"] in mine_str] == []


async def test_list_events_rejects_missing_or_ingest_token(env):
    resp = await env.client.get(f"{_BASE}/events")
    assert resp.status_code == 401
    resp = await env.client.get(
        f"{_BASE}/events", headers={"Authorization": f"Bearer {env.ingest_token}"}
    )
    assert resp.status_code == 401


async def test_new_filters_reject_bad_values(env):
    for path in (
        f"{_BASE}/incidents?tier=AUTO",
        f"{_BASE}/incidents?first_aid=done",
        f"{_BASE}/events?kind=first-aid;",
        f"{_BASE}/events?service=Celery%20Worker",
        f"{_BASE}/events?limit=101",
    ):
        resp = await env.client.get(path, headers=env.api_headers())
        assert resp.status_code == 422, path


# ---------------------------------------------------------------------------
# ADR-1012 段階4 便4a: round の step・reason の追加と round_step の絞り
# ---------------------------------------------------------------------------
_OLD_STEPS = [
    "start", "launch_failed", "kept", "closed", "measure", "result", "stop", "notify_failed", "suspicious",
]
_OLD_REASONS = [
    "failed-3", "unknown", "halt", "interrupted", "lost", "full", "not_ready", "failed", "cwd_invalid",
    "needs_decision", "blocked", "waiting_60m", "no-reply", "leftover",
]


async def test_new_round_steps_and_reasons_are_recorded(env):
    """T1 approve・wake・wake_skipped・wake_failed と reason limit・no_report が入り、detail の round に残る。"""
    _, incident_id = await _new_discord_incident(env)
    url = f"{_BASE}/incidents/{incident_id}/events"
    cases = [
        ("approve", None),
        ("wake", None),
        ("wake_skipped", "limit"),
        ("wake_skipped", "no_report"),
        ("wake_failed", None),
    ]
    for n, (step, reason) in enumerate(cases, start=1):
        rd = _round(step=step, n=n, **({"reason": reason} if reason else {}))
        resp = await env.client.post(
            url, json={"kind": "ai", "note": "role=execute", "round": rd}, headers=env.api_headers()
        )
        assert resp.status_code == 200, (step, reason, resp.text)
        events = [e for e in await _events(env, incident_id) if e["kind"] == "ai"]
        assert _as_dict(events[-1]["detail"])["round"] == rd


async def test_old_round_steps_and_reasons_still_pass_and_unknown_step_is_422(env):
    """T2 今の 9 つの step と 14 個の reason は通る。知らない step は 422。"""
    _, incident_id = await _new_discord_incident(env)
    url = f"{_BASE}/incidents/{incident_id}/events"
    for step in _OLD_STEPS:
        extra = {"result": "fail"} if step == "result" else {}
        resp = await env.client.post(
            url, json={"kind": "ai", "round": _round(step=step, **extra)}, headers=env.api_headers()
        )
        assert resp.status_code == 200, step
    for reason in _OLD_REASONS:
        resp = await env.client.post(
            url, json={"kind": "ai", "round": _round(reason=reason)}, headers=env.api_headers()
        )
        assert resp.status_code == 200, reason
    before = len(await _events(env, incident_id))
    resp = await env.client.post(
        url, json={"kind": "ai", "round": _round(step="approved")}, headers=env.api_headers()
    )
    assert resp.status_code == 422
    resp = await env.client.post(
        url, json={"kind": "ai", "round": _round(reason="nope")}, headers=env.api_headers()
    )
    assert resp.status_code == 422
    assert len(await _events(env, incident_id)) == before


async def test_list_events_round_step_filter(env):
    """T3 round_step=wake は wake の出来事だけ返す。case_report・start は返らない。"""
    _, incident_id = await _new_discord_incident(env)
    url = f"{_BASE}/incidents/{incident_id}/events"
    for step in ("start", "approve", "wake"):
        resp = await env.client.post(
            url, json={"kind": "ai", "round": _round(step=step)}, headers=env.api_headers()
        )
        assert resp.status_code == 200
    # round を持たない出来事（case_report の代わり。この試験の DB は便2a の移行を流さないため annotated を使う）
    resp = await env.client.post(
        url, json={"kind": "annotated", "note": "report-like"}, headers=env.api_headers()
    )
    assert resp.status_code == 200
    resp = await env.client.get(
        f"{_BASE}/events", params={"round_step": "wake", "limit": 100}, headers=env.api_headers()
    )
    assert resp.status_code == 200
    mine = [e for e in resp.json()["items"] if e["incident_id"] == str(incident_id)]
    assert len(mine) == 1
    assert _as_dict(mine[0]["detail"])["round"]["step"] == "wake"
    assert mine[0]["kind"] == "ai"
    resp = await env.client.get(f"{_BASE}/events?round_step=Wake;", headers=env.api_headers())
    assert resp.status_code == 422


async def test_approve_note_over_500_chars_is_422(env):
    """T5 approve の注記の note が 501 字なら 422。500 字は通る。"""
    _, incident_id = await _new_discord_incident(env)
    url = f"{_BASE}/incidents/{incident_id}/events"
    resp = await env.client.post(
        url, json={"kind": "ai", "note": "あ" * 501, "round": _round(step="approve")}, headers=env.api_headers()
    )
    assert resp.status_code == 422
    resp = await env.client.post(
        url, json={"kind": "ai", "note": "あ" * 500, "round": _round(step="approve")}, headers=env.api_headers()
    )
    assert resp.status_code == 200
