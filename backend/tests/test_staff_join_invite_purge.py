"""使い終わったスタッフ招待の片付け purge_staff_join_invites の試験（ADR-1068）。

消す・残すの試験は、実 PostgreSQL にアプリの DB の役（NOBYPASSRLS）で接続して確かめる。
用意・後片付け・skip の条件は test_staff_join_invites_rls.py のものを使う。
"""
from __future__ import annotations

import contextlib
import hashlib
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, text

from app.tasks import maintenance
from tests import test_staff_join_invites_rls as rls

# 984・985 は元の試験が使うので、並列で動いてもぶつからない番号にする
_TENANT_A = 959
_TENANT_B = 960
_ROWS = ("revoked", "expired_open", "live_open", "expired_submitted", "expired_linked")
_KEPT = {"live_open", "expired_submitted", "expired_linked"}


def _token(tenant_id: int, name: str) -> bytes:
    return hashlib.sha256(f"{tenant_id}.{name}".encode()).digest()


async def _seed(admin_engine):
    """2社に5種類の行を1本ずつ入れる。B の会社は停止中にする。"""
    now = datetime.now(timezone.utc)
    past = now - timedelta(hours=1)
    future = now + timedelta(hours=72)
    specs = {
        "revoked": ("revoked", future, None),
        "expired_open": ("open", past, None),
        "live_open": ("open", future, None),
        "expired_submitted": ("submitted", past, None),
        "expired_linked": ("linked", past, "900000000000000001"),
    }
    async with admin_engine.begin() as conn:
        await conn.execute(
            text("UPDATE public.tenants SET is_active = false WHERE id = :id"), {"id": _TENANT_B}
        )
        for tid in (_TENANT_A, _TENANT_B):
            for name in _ROWS:
                status, expires, channel = specs[name]
                await conn.execute(
                    text(
                        "INSERT INTO public.staff_join_invites "
                        "(tenant_id, role_id, created_by, token_hash, expires_at, status, discord_channel_id) "
                        "VALUES (:t, 1, :u, :h, :e, :s, :c)"
                    ),
                    {
                        "t": tid, "u": rls._CREATOR, "h": _token(tid, name),
                        "e": expires, "s": status, "c": channel,
                    },
                )


async def _remaining(admin_engine) -> set[tuple[int, bytes]]:
    async with admin_engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT tenant_id, token_hash FROM public.staff_join_invites "
                "WHERE tenant_id IN (:a, :b)"
            ),
            {"a": _TENANT_A, "b": _TENANT_B},
        )
        return {(r[0], bytes(r[1])) for r in rows}


# K4・K5
@pytest.mark.asyncio
async def test_purge_deletes_only_finished_rows_in_both_tenants():
    for mark in rls.pytestmark:
        if mark.name == "skipif" and mark.args[0]:
            pytest.skip(mark.kwargs["reason"])

    with patch.object(rls, "_TENANT_A", _TENANT_A), patch.object(rls, "_TENANT_B", _TENANT_B):
        admin_engine, app_engine = await rls._setup()
        sync_engine = create_engine(
            rls.APP_PG_URL.replace("postgresql+asyncpg://", "postgresql+psycopg2://")
        )
        try:
            await _seed(admin_engine)
            with patch.object(maintenance, "_get_sync_engine", return_value=sync_engine):
                result = maintenance.purge_staff_join_invites()

            assert await _remaining(admin_engine) == {
                (tid, _token(tid, name)) for tid in (_TENANT_A, _TENANT_B) for name in _KEPT
            }
            # ほかの試験の行にも左右されるので下限だけ見る
            assert result["deleted"] >= 4
        finally:
            sync_engine.dispose()
            async with admin_engine.begin() as conn:
                await conn.execute(
                    text("UPDATE public.tenants SET is_active = true WHERE id = :id"), {"id": _TENANT_B}
                )
            await rls._teardown(admin_engine, app_engine)


# K6
def test_one_tenant_failure_does_not_stop_the_others_and_raises():
    processed: list[int] = []

    def _context(_session, tenant_id):
        if tenant_id == 1:
            raise ValueError("fixture failure")
        processed.append(tenant_id)

    session = MagicMock()
    session.execute.side_effect = [[(1,), (2,)], MagicMock(rowcount=3)]

    with (
        patch.object(maintenance, "_get_sync_engine", return_value=MagicMock()),
        patch.object(maintenance, "sessionmaker", return_value=lambda: contextlib.nullcontext(session)),
        patch.object(maintenance, "set_tenant_context_sync", side_effect=_context),
        pytest.raises(RuntimeError, match="1社"),
    ):
        maintenance.purge_staff_join_invites()

    assert processed == [2]
    session.commit.assert_called_once()


# K7
def test_task_is_registered_and_scheduled():
    from celery.schedules import crontab

    from app.celery_app import celery_app

    assert maintenance.purge_staff_join_invites.name == "app.tasks.maintenance.purge_staff_join_invites"
    entry = celery_app.conf.beat_schedule["purge-staff-join-invites"]
    assert entry["task"] == "app.tasks.maintenance.purge_staff_join_invites"
    assert entry["schedule"] == crontab(hour=5, minute=15)
