"""LINE取込 端末の合図（heartbeat）の鮮度を見張る /api/health/line-import のテスト。

backend/tests/test_p1_fixes.py の health 試験の作法（FastAPI() に router を include して
dependency_overrides）に倣う。監視スクリプトは応答コードしか見ないため、各状態で
コードが正しいことを中心に検査する。
"""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.database import get_db
from app.routers import health_line_import

PATH = '/api/health/line-import'


def _app():
    app = FastAPI()
    app.include_router(health_line_import.router, prefix='/api')
    app.dependency_overrides[get_db] = lambda: MagicMock()
    return app


async def _get(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url='http://test') as client:
        return await client.get(PATH)


async def test_unknown_when_no_heartbeat_ever_sent_is_200():
    # 合図が一度も無い状態を200で返すのは意図的（端末更新までの間に赤を出さない）。
    app = _app()
    with patch.object(health_line_import, 'newest_heartbeat', new=AsyncMock(return_value=None)):
        resp = await _get(app)
    assert resp.status_code == 200
    assert resp.json() == {'status': 'unknown', 'last_heartbeat_at': None,
                            'gap_minutes': None, 'threshold_minutes': 120}


async def test_ok_within_threshold_is_200(monkeypatch):
    monkeypatch.setenv('LINE_IMPORT_HEARTBEAT_STALE_MINUTES', '120')
    last = datetime.now(timezone.utc) - timedelta(minutes=7)
    app = _app()
    with patch.object(health_line_import, 'newest_heartbeat', new=AsyncMock(return_value=last)):
        resp = await _get(app)
    assert resp.status_code == 200
    body = resp.json()
    assert body['status'] == 'ok'
    assert body['threshold_minutes'] == 120
    assert body['gap_minutes'] in (6, 7)
    assert body['last_heartbeat_at'] is not None


async def test_stale_beyond_threshold_is_503(monkeypatch):
    monkeypatch.setenv('LINE_IMPORT_HEARTBEAT_STALE_MINUTES', '60')
    last = datetime.now(timezone.utc) - timedelta(minutes=90)
    app = _app()
    with patch.object(health_line_import, 'newest_heartbeat', new=AsyncMock(return_value=last)):
        resp = await _get(app)
    assert resp.status_code == 503
    body = resp.json()
    assert body['status'] == 'stale'
    assert body['threshold_minutes'] == 60


async def test_db_failure_is_503_error():
    app = _app()
    with patch.object(health_line_import, 'newest_heartbeat', new=AsyncMock(side_effect=Exception('boom'))):
        resp = await _get(app)
    assert resp.status_code == 503
    assert resp.json() == {'status': 'error'}


async def test_non_numeric_threshold_env_falls_back_to_default(monkeypatch):
    monkeypatch.setenv('LINE_IMPORT_HEARTBEAT_STALE_MINUTES', 'not-a-number')
    app = _app()
    with patch.object(health_line_import, 'newest_heartbeat', new=AsyncMock(return_value=None)):
        resp = await _get(app)
    assert resp.json()['threshold_minutes'] == 120


async def test_zero_or_negative_threshold_env_falls_back_to_default(monkeypatch):
    for raw in ('0', '-5'):
        monkeypatch.setenv('LINE_IMPORT_HEARTBEAT_STALE_MINUTES', raw)
        app = _app()
        with patch.object(health_line_import, 'newest_heartbeat', new=AsyncMock(return_value=None)):
            resp = await _get(app)
        assert resp.json()['threshold_minutes'] == 120
