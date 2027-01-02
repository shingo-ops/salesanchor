"""ADR-1101: 送った訳の行を本物の PostgreSQL で読む試験（card-5c §3-7 の 6〜9）。

土台は tests/test_message_display_pg.py の会社 999・998（使い捨て DB）。テストデータはすべて架空。
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.services import translation_outbound_stats as stats
from tests.test_message_display_pg import _call, _exec, _tenants, needs_pg

NOW = datetime(2027, 7, 15, 3, 0, tzinfo=timezone.utc)


def _utc(*args) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


async def _draft(admin, confirmed_at, *, schema="tenant_999", tenant_id=999, message_id=1, edited=False):
    await _exec(
        admin,
        f"INSERT INTO {schema}.outbound_translation_drafts "
        "(tenant_id, lead_id, original_text, draft_text, model, meta_message_id, is_edited, "
        "final_text, created_at, confirmed_at) "
        "VALUES (:t, 1, 'source', 'draft', 'test', :mid, :edited, 'final', "
        "CAST(:c AS timestamptz) - INTERVAL '45 seconds', CAST(:c AS timestamptz))",
        {"t": tenant_id, "mid": message_id, "edited": edited, "c": confirmed_at},
    )


async def _fetch(app):
    return await _call(
        app, stats.fetch_sent_rows,
        tenant_id=999, drafts_table_ref="tenant_999.outbound_translation_drafts", now=NOW,
    )


@needs_pg
@pytest.mark.asyncio
async def test_only_sent_rows_and_texts_of_edited_rows():
    async with _tenants() as (admin, app):
        await _draft(admin, _utc(2027, 7, 1), message_id=None)
        await _draft(admin, _utc(2027, 7, 2))
        await _draft(admin, _utc(2027, 7, 3), edited=True)
        rows = sorted(await _fetch(app), key=lambda r: bool(r.is_edited))
        assert rows == [
            ("2027-07", False, 45.0, None, None),
            ("2027-07", True, 45.0, "draft", "final"),
        ]


@needs_pg
@pytest.mark.asyncio
async def test_month_is_japan_time():
    async with _tenants() as (admin, app):
        await _draft(admin, _utc(2027, 3, 31, 15, 0, 0))
        await _draft(admin, _utc(2027, 3, 31, 14, 59, 59))
        assert sorted(r.month for r in await _fetch(app)) == ["2027-03", "2027-04"]


@needs_pg
@pytest.mark.asyncio
async def test_window_is_six_months():
    async with _tenants() as (admin, app):
        await _draft(admin, _utc(2027, 1, 31, 14, 59, 59))  # 日本時間 2027-01（7か月前）
        await _draft(admin, _utc(2027, 1, 31, 15, 0, 0))  # 日本時間 2027-02-01 0時（端の月）
        assert [r.month for r in await _fetch(app)] == ["2027-02"]


@needs_pg
@pytest.mark.asyncio
async def test_other_tenant_rows_are_not_counted():
    async with _tenants() as (admin, app):
        await _draft(admin, _utc(2027, 7, 1))
        await _draft(admin, _utc(2027, 7, 1), tenant_id=998)
        await _draft(admin, _utc(2027, 7, 1), schema="tenant_998", tenant_id=998)
        assert len(await _fetch(app)) == 1
