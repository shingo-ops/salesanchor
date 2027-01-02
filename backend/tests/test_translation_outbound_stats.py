"""ADR-1101: 送った訳の手直しの数の計算と、受け口の権限の試験（card-5c §3-7 の 1〜5）。

SQLite。行を取る関数は AsyncMock に差し替える。
本物の PostgreSQL で読む試験は tests/test_translation_outbound_stats_pg.py。テストデータはすべて架空。
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from app.services import translation_outbound_stats as stats

URL = "/api/v1/translation/outbound-stats"


def _row(*, month="2027-01", edited=False, seconds=30.0, draft="abcd", final="abcd") -> stats.SentRow:
    return stats.SentRow(month, edited, seconds, draft if edited else None, final if edited else None)


def _only(monkeypatch, *keys):
    async def _perms(db, tenant_id, user_id):
        return set(keys)

    monkeypatch.setattr("app.auth.dependencies.load_user_permissions", _perms)


def test_rates_need_twenty_rows():
    rows = [_row(month="2026-12", edited=True, final="abxx") for _ in range(19)]
    rows += [_row(month="2027-01", edited=True, final="abxx") for _ in range(20)]
    newer, older = stats.summarize_months(rows)
    assert older == ("2026-12", 19, None, None, None)
    assert (newer.month, newer.sent, newer.edited_rate, newer.confirm_seconds) == ("2027-01", 20, 1.0, 30)
    assert newer.changed_ratio == pytest.approx(0.5)


def test_edited_rate_does_not_count_unknown_rows():
    rows = [_row(edited=True) for _ in range(5)]
    rows += [_row(edited=None) for _ in range(5)] + [_row(edited=False) for _ in range(10)]
    (month,) = stats.summarize_months(rows)
    assert month.edited_rate == 0.25


def test_changed_ratio_averages_edited_rows_only():
    rows = [_row(edited=True, draft="abcd", final="abcd"), _row(edited=True, draft="abcd", final="wxyz")]
    rows += [_row() for _ in range(18)]
    (month,) = stats.summarize_months(rows)
    assert month.changed_ratio == pytest.approx(0.5)

    (untouched,) = stats.summarize_months([_row() for _ in range(20)])
    assert (untouched.edited_rate, untouched.changed_ratio) == (0.0, None)


def test_confirm_seconds_is_the_median():
    rows = [_row(seconds=10.0) for _ in range(10)] + [_row(seconds=20.0) for _ in range(9)]
    (month,) = stats.summarize_months(rows + [_row(seconds=999999.0)])
    assert month.confirm_seconds == 15


@pytest.mark.asyncio
async def test_endpoint_needs_view_permission(client, monkeypatch):
    fetch = AsyncMock(return_value=[_row() for _ in range(3)])
    monkeypatch.setattr(stats, "fetch_sent_rows", fetch)

    _only(monkeypatch, "messaging.send")
    assert (await client.get(URL)).status_code == 403
    assert fetch.await_count == 0

    _only(monkeypatch, "messaging.view")
    resp = await client.get(URL)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "min_count": 20,
        "months": [
            {"month": "2027-01", "sent": 3, "edited_rate": None, "changed_ratio": None, "confirm_seconds": None}
        ],
    }
    assert fetch.await_args.kwargs["tenant_id"] == 999
