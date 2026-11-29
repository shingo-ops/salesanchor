from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.auth.dependencies import require_super_admin
from app.database import get_db
from app.routers import line_import_devices as routes
from app.services import line_import_devices as svc

TOKEN = 'sali1_' + 'a' * 43
_PAST = datetime(2000, 1, 1, tzinfo=timezone.utc)  # 固定の過去日。読み込みのときに時計を読まないため


def row(**changes):
    value = dict(owner_user_id=1, revoked_at=None, expires_at=svc.now()+timedelta(days=1),
                 scope=svc.SCOPE, tcg_schema=svc.TCG_SCHEMA, user_active=True,
                 is_super_admin=True, tenant_active=True)
    value.update(changes)
    return value


@pytest.mark.parametrize('field,value', [('owner_user_id', None), ('revoked_at', _PAST),
    ('expires_at', _PAST),('scope', 'other'), ('tcg_schema','tenant_999'),
    ('user_active',False), ('is_super_admin',False), ('tenant_active',False)])
def test_invalid_grants_denied(field, value):
    assert not svc.valid(row(**{field:value}))


def test_just_expired_grant_denied():
    # 1秒前に切れた鍵も拒否する（時刻は試験本体で読む）。
    assert not svc.valid(row(expires_at=svc.now() - timedelta(seconds=1)))


def test_key_and_code_validation():
    assert svc.valid(row())
    assert svc.code_digest('ABCD-EFGH') == svc.code_digest('abcd efgh')
    assert svc.key_digest(TOKEN) == svc.digest(TOKEN)
    for bad in ['not-a-device-key', 'sali1_short', TOKEN+'\n']:
        with pytest.raises(HTTPException):
            svc.key_digest(bad)


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router, prefix='/api/v1')
    app.dependency_overrides[get_db] = lambda: MagicMock()
    with TestClient(app) as client:
        yield client, app


def test_device_token_does_not_grant_approval(client):
    cli, _ = client
    # A device key is not an app login token; it is rejected before the approval service can be called.
    with patch('app.auth.dependencies.is_token_blacklisted', new=AsyncMock(return_value=False)), patch('app.auth.dependencies.get_cached_jwt', new=AsyncMock(return_value=None)), patch('app.auth.dependencies.check_auth_rate_limit', new=AsyncMock(return_value=False)), patch('app.auth.dependencies.record_auth_failure', new=AsyncMock()), patch.object(svc,'approve',new_callable=AsyncMock) as approve:
        result = cli.post('/api/v1/tcg/line-devices/approve', headers={'Authorization':'Bearer '+TOKEN}, json={'user_code':'ABCD-EFGH'})
    assert result.status_code == 401
    approve.assert_not_called()


def test_approval_requires_existing_super_admin(client):
    cli, app = client
    app.dependency_overrides[require_super_admin] = lambda: SimpleNamespace(id=1)
    with patch.object(svc, 'approve', new=AsyncMock(return_value={'id':'example'})) as approve:
        result = cli.post('/api/v1/tcg/line-devices/approve', json={'user_code':'ABCD-EFGH'})
    assert result.status_code == 200
    assert result.headers['cache-control'] == 'no-store'
    assert approve.call_args.args[1].id == 1


def test_heartbeat_returns_204_and_records_signal(client):
    cli, app = client
    app.dependency_overrides[routes.device_user] = lambda: SimpleNamespace(id=1, email='test@example.invalid', device_id='device')
    with patch.object(svc, 'heartbeat', new=AsyncMock()) as heartbeat:
        result = cli.post('/api/v1/tcg/line-devices/heartbeat')
    assert result.status_code == 204
    assert result.content == b''
    assert result.headers['cache-control'] == 'no-store'
    heartbeat.assert_awaited_once()
    assert heartbeat.await_args.args[1] == 'device'


def test_heartbeat_rejects_invalid_token_format(client):
    cli, _ = client
    result = cli.post('/api/v1/tcg/line-devices/heartbeat', headers={'Authorization': 'Bearer not-a-device-key'})
    assert result.status_code == 401


def test_upload_requires_valid_device_and_preserves_raw_text(client):
    cli, app = client
    app.dependency_overrides[routes.device_user] = lambda: SimpleNamespace(id=1, email='test@example.invalid', device_id='device')
    answer = {'status':'imported','review_status':'ok','message_count':1,'provider_count':1,'unresolved_count':0,'unresolved_display_names':[],'skipped_message_count':0,'import_job_id':'job'}
    with patch.object(routes,'upload_android_line_export',new=AsyncMock(return_value=answer)) as upload, patch.object(svc,'used',new=AsyncMock()) as used:
        result = cli.post('/api/v1/tcg/line-devices/import', files={'file':('talk.txt','2026/9/12(土)\n12:00\tA\tbody')})
    assert result.status_code == 200
    assert upload.call_args.kwargs['window_hours'] == 0
    assert upload.call_args.kwargs['current_user'].id == 1
    used.assert_awaited_once()


def test_upload_passes_plain_values_not_form_defaults(client):
    """端末からの取り込みが、FastAPI の Form 既定値をそのまま下流へ渡さないこと。

    このエンドポイントは upload_android_line_export を Python の関数として直接呼ぶため、
    渡さなかった引数には Form(...) オブジェクトが入る（None にならない）。2026-09-24 に
    PR #3719 が window_start / window_end を追加した際、ここで渡し忘れたため
    取り込み処理の時刻比較が TypeError になり、本番が約2時間停止した。
    引数が増えたときに気づけるよう、下流へ渡る値が全て素の値であることを検査する。
    """
    from fastapi import params as fastapi_params

    cli, app = client
    app.dependency_overrides[routes.device_user] = lambda: SimpleNamespace(
        id=1, email='test@example.invalid', device_id='device')
    answer = {'status': 'imported', 'review_status': 'ok', 'message_count': 1, 'provider_count': 1,
              'unresolved_count': 0, 'unresolved_display_names': [], 'skipped_message_count': 0,
              'import_job_id': 'job'}
    with patch.object(routes, 'upload_android_line_export', new=AsyncMock(return_value=answer)) as upload, \
            patch.object(svc, 'used', new=AsyncMock()):
        result = cli.post('/api/v1/tcg/line-devices/import',
                          files={'file': ('talk.txt', '2026/9/12(土)\n12:00\tA\tbody')})
    assert result.status_code == 200
    leaked = {name: value for name, value in upload.call_args.kwargs.items()
              if isinstance(value, fastapi_params.Param) or isinstance(value, fastapi_params.Body)}
    assert not leaked, f"FastAPI の既定値オブジェクトが下流へ渡っています: {sorted(leaked)}"


async def test_pending_key_cannot_authenticate():
    with patch.object(svc, 'lookup', new=AsyncMock(return_value=row(owner_user_id=None))):
        with pytest.raises(HTTPException) as error:
            await svc.authenticate(MagicMock(), TOKEN)
    assert error.value.status_code == 401


def test_start_uses_real_ip_not_forwarded_for(client):
    cli, _ = client
    with patch.object(svc, 'start', new=AsyncMock(return_value={'status': 'pending'})) as start:
        cli.post('/api/v1/tcg/line-devices/start',
                 headers={'X-Real-IP': '203.0.113.7', 'X-Forwarded-For': '198.51.100.9'},
                 json={'token_hash': 'a' * 64, 'name': 'Termux'})
    assert start.await_args.args[3] == '203.0.113.7'


def test_start_falls_back_to_socket_peer_without_headers(client):
    cli, _ = client
    with patch.object(svc, 'start', new=AsyncMock(return_value={'status': 'pending'})) as start:
        cli.post('/api/v1/tcg/line-devices/start', json={'token_hash': 'a' * 64, 'name': 'Termux'})
    assert start.await_args.args[3] == 'testclient'
