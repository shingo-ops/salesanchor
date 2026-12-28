# ruff: noqa: F811
"""抽出ルール設定の一覧 API が返す解析結果数（total_items）と unit_ng_count の PostgreSQL 試験（CI の使い捨て PostgreSQL 専用）。値はすべて架空。

pg fixture は試験ごとに DB を作って終わりに DROP するので、後始末は書かない（test_tcg_work_matching_integration.py の pg）。
"""
from __future__ import annotations

import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.routers.super_admin_suppliers import list_supplier_extraction_overview
from tests.test_tcg_work_matching_integration import pg as pg  # noqa: F401  fixture

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")


def _add_supplier(pg_fixture, name: str, *, tenant_id: int | None = None, is_active: bool = True) -> int:
    with pg_fixture[0].cursor() as cur:
        cur.execute(
            "INSERT INTO public.suppliers (name, tenant_id, is_active) VALUES (%s, %s, %s) RETURNING id",
            (name, tenant_id, is_active),
        )
        return cur.fetchone()[0]


def _add_channel(pg_fixture, supplier_id: int, unit_resolved: list[bool], *, message_active: bool = True) -> None:
    """チャンネル・投稿・仕事を1件ずつ作り、unit_resolved の要素ごとに項目と解析結果を1件入れる。"""
    channel_id, message_id, job_id = str(uuid4()), str(uuid4()), str(uuid4())
    with pg_fixture[0].cursor() as cur:
        cur.execute(
            "INSERT INTO public.supplier_channels (id, channel, is_active, supplier_id) VALUES (%s, 'line', true, %s)",
            (channel_id, supplier_id),
        )
        cur.execute(
            "INSERT INTO public.source_messages (id, supplier_channel_id, raw_text, raw_sha256, is_active) "
            "VALUES (%s, %s, '架空', %s, %s)",
            (message_id, channel_id, uuid4().hex, message_active),
        )
        cur.execute(
            "INSERT INTO public.extraction_jobs (id, source_message_id, status) VALUES (%s, %s, 'done')",
            (job_id, message_id),
        )
        for resolved in unit_resolved:
            item_id = str(uuid4())
            cur.execute("INSERT INTO public.extraction_items (id, extraction_job_id) VALUES (%s, %s)", (item_id, job_id))
            cur.execute(
                """INSERT INTO public.analysis_results
                       (extraction_item_id, pid_resolved, unit_resolved, condition_id, needs_review, engine_version)
                   SELECT %s, false, %s, id, false, 'test' FROM public.conditions ORDER BY id LIMIT 1""",
                (item_id, resolved),
            )


def _overview(pg_fixture, *names: str) -> list[tuple[str, int, int]]:
    """入れた仕入元だけを名前で選び、返った並びのまま (名前, total_items, unit_ng_count) にする。"""

    async def _fetch():
        engine = create_async_engine(pg_fixture[2])
        try:
            async with AsyncSession(engine) as db:
                return await list_supplier_extraction_overview(db=db)
        finally:
            await engine.dispose()

    return [(r.name, r.total_items, r.unit_ng_count) for r in asyncio.run(_fetch()) if r.name in names]


def test_counts_all_results_and_unit_ng(pg):
    _add_channel(pg, _add_supplier(pg, "架空A"), [True, True, False])
    assert _overview(pg, "架空A") == [("架空A", 3, 1)]


def test_supplier_without_channel_is_zero_and_sorted_after_unit_ng(pg):
    _add_supplier(pg, "架空A チャンネル無し")
    _add_channel(pg, _add_supplier(pg, "架空B 単位不明あり"), [False])
    assert _overview(pg, "架空A チャンネル無し", "架空B 単位不明あり") == [
        ("架空B 単位不明あり", 1, 1),
        ("架空A チャンネル無し", 0, 0),
    ]


def test_inactive_message_is_not_counted(pg):
    _add_channel(pg, _add_supplier(pg, "架空A"), [True, False], message_active=False)
    assert _overview(pg, "架空A") == [("架空A", 0, 0)]


def test_multiple_channels_are_summed(pg):
    supplier_id = _add_supplier(pg, "架空A")
    _add_channel(pg, supplier_id, [True, True])
    _add_channel(pg, supplier_id, [True])
    assert _overview(pg, "架空A") == [("架空A", 3, 0)]


def test_tenant_and_inactive_suppliers_are_not_returned(pg):
    _add_channel(pg, _add_supplier(pg, "架空 会社の仕入元", tenant_id=902), [True])
    _add_channel(pg, _add_supplier(pg, "架空 無効の仕入元", is_active=False), [True])
    assert _overview(pg, "架空 会社の仕入元", "架空 無効の仕入元") == []
