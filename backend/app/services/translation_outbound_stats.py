"""ADR-1101: 送った訳の手直しを月ごとに数える（design.md §2-6）。

正本は会社の outbound_translation_drafts だけ。読むだけで、何も書かない。
元の文（original_text）は読まない。文は数の計算にだけ使い、返さず、記録にも出さない。
"""

from __future__ import annotations

import statistics
from datetime import datetime
from difflib import SequenceMatcher
from typing import NamedTuple
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

MIN_COUNT = 20
MONTHS = 6
_JST = ZoneInfo("Asia/Tokyo")


class SentRow(NamedTuple):
    month: str
    is_edited: bool | None
    seconds: float
    draft_text: str | None
    final_text: str | None


class MonthStats(NamedTuple):
    month: str
    sent: int
    edited_rate: float | None
    changed_ratio: float | None
    confirm_seconds: int | None


def _month_start(year: int, month: int) -> datetime:
    """月の番号がはみ出してもよい（0 は前の年の12月、13 は次の年の1月）。"""
    years, month0 = divmod(month - 1, 12)
    return datetime(year + years, month0 + 1, 1, tzinfo=_JST)


def month_window(now: datetime) -> tuple[datetime, datetime]:
    """今の月（日本時間）を入れて新しい方から6か月の、始まりと終わり。終わりは含まない。"""
    local = now.astimezone(_JST)
    return (
        _month_start(local.year, local.month - (MONTHS - 1)),
        _month_start(local.year, local.month + 1),
    )


async def fetch_sent_rows(
    db: AsyncSession, *, tenant_id: int, drafts_table_ref: str, now: datetime
) -> list[SentRow]:
    """送った下書き（送信の番号が入った行）を、直近6か月分だけ取る。"""
    since, until = month_window(now)
    result = await db.execute(
        text(
            "SELECT to_char(confirmed_at AT TIME ZONE 'Asia/Tokyo', 'YYYY-MM') AS month, "
            "is_edited, "
            "EXTRACT(EPOCH FROM (confirmed_at - created_at)) AS seconds, "
            "CASE WHEN is_edited THEN draft_text END AS draft_text, "
            "CASE WHEN is_edited THEN final_text END AS final_text "
            f"FROM {drafts_table_ref} "
            "WHERE tenant_id = :tenant_id AND meta_message_id IS NOT NULL "
            "AND confirmed_at >= :since AND confirmed_at < :until"
        ),
        {"tenant_id": tenant_id, "since": since, "until": until},
    )
    return [
        SentRow(row.month, row.is_edited, float(row.seconds), row.draft_text, row.final_text)
        for row in result
    ]


def _changed(draft_text: str, final_text: str) -> float:
    return 1 - SequenceMatcher(None, draft_text, final_text, autojunk=False).ratio()


def summarize_months(rows: list[SentRow]) -> list[MonthStats]:
    """DB に触らない計算。新しい月が先。行の無い月は入れない。"""
    by_month: dict[str, list[SentRow]] = {}
    for row in rows:
        by_month.setdefault(row.month, []).append(row)

    months = []
    for month in sorted(by_month, reverse=True):
        items = by_month[month]
        sent = len(items)
        if sent < MIN_COUNT:
            months.append(MonthStats(month, sent, None, None, None))
            continue
        edited = [row for row in items if row.is_edited]
        ratios = [
            _changed(row.draft_text, row.final_text)
            for row in edited
            if row.draft_text is not None and row.final_text is not None
        ]
        months.append(
            MonthStats(
                month,
                sent,
                len(edited) / sent,
                sum(ratios) / len(ratios) if ratios else None,
                round(statistics.median(row.seconds for row in items)),
            )
        )
    return months
