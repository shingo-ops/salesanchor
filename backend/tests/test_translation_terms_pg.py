"""ADR-1101: 認めた用語を選ぶ所の DB の試験（card-4a §3-6、design.md §4 の G6・G7・G11）。

PG（CI の使い捨て DB。pg fixture。読むのはアプリの役割 salesanchor_app）。表は本物の migration を流して作る。
テストデータはすべて架空。
"""

from __future__ import annotations

import os
import statistics
import time

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.services.translation_terms import load_terms_block, normalize_term
from tests.test_tcg_work_matching_integration import MIGRATIONS
from tests.test_tcg_work_matching_integration import pg as pg  # noqa: F401  fixture
from tests.test_translation_term_tables_pg import _card, _setup, _word, needs_ci_pg

SERIES_MIGRATION = "061_create_tcg_and_dex_masters.sql"


def _prepare(conn):
    cur = _setup(conn)
    cur.execute("SELECT to_regclass('public.tcg_series_master') IS NULL")
    if cur.fetchone()[0]:
        cur.execute((MIGRATIONS / SERIES_MIGRATION).read_text())
    cur.execute(
        "GRANT SELECT ON public.products, public.tcg_series_master, public.condition_definitions, public.line_units "
        "TO salesanchor_app"
    )
    return cur


def _approved(cur, tenant, words, *, kind="name", status="approved", condition=None, product=None):
    """カード1枚と語を入れる。words は (語, 言語, 役目)。"""
    card = _card(cur, tenant, status=status, kind=kind, condition=condition, product=product)
    for word, lang, role in words:
        _word(cur, card, tenant, normalize_term(word), status=status, lang=lang, role=role, word=word)
    return card


def _pair(cur, tenant, ja, en, **kwargs):
    return _approved(cur, tenant, [(ja, "ja", "official"), (en, "en", "official")], **kwargs)


async def _blocks(conn, calls):
    """(会社の番号, 文, 訳す先) ごとに、salesanchor_app で load_terms_block を呼ぶ。"""
    url = make_url(os.environ["RLS_TEST_DATABASE_URL"]).set(
        drivername="postgresql+asyncpg", database=conn.info.dbname
    )
    engine = create_async_engine(url)
    try:
        got = []
        for tenant, body, language in calls:
            async with AsyncSession(engine) as db:
                await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
                got.append(await load_terms_block(db, tenant, body, language))
        return got
    finally:
        await engine.dispose()


@needs_ci_pg
async def test_only_approved_cards_are_passed(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _prepare(conn)
    _pair(cur, 999, "みとめた語", "approved word")
    for status, ja in (("candidate", "あんの語"), ("rejected", "ことわった語"), ("removed", "はずした語")):
        _pair(cur, 999, ja, f"{status} word", status=status)
    [got] = await _blocks(conn, [(999, "みとめた語 あんの語 ことわった語 はずした語", "en")])
    assert got.split("\n")[1:] == ["- みとめた語 → approved word"]


@needs_ci_pg
async def test_other_company_words_are_not_passed(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _prepare(conn)
    _pair(cur, 999, "エー社の語", "company a word")
    _pair(cur, None, "きょうつうの語", "common word")
    cur.execute(
        "INSERT INTO public.products (tenant_id, name, name_en, is_active) "
        "VALUES (999, 'エー社だけの商品', 'Company A Only Item', true)"
    )
    body = "エー社の語 きょうつうの語 エー社だけの商品"
    a, b = await _blocks(conn, [(999, body, "en"), (998, body, "en")])
    assert "company a word" in a and "common word" in a and "Company A Only Item" in a
    assert "common word" in b
    assert "company a word" not in b and "Company A Only Item" not in b


@needs_ci_pg
async def test_linked_card_reads_the_name_from_the_master(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _prepare(conn)
    cur.execute(
        "INSERT INTO public.condition_definitions (code, name, name_en, is_active) "
        "VALUES ('TEST_SEALED', '架空の未開封', 'Imaginary Sealed', true) RETURNING id"
    )
    condition = cur.fetchone()[0]
    _approved(cur, 999, [("シュリンク付き", "ja", "alias")], kind="state", condition=condition)
    call = [(999, "シュリンク付きです", "en")]
    [before] = await _blocks(conn, call)
    assert "- シュリンク付き → Imaginary Sealed" in before
    cur.execute("UPDATE public.condition_definitions SET name_en = 'Renamed Sealed' WHERE id = %s", (condition,))
    [after] = await _blocks(conn, call)
    assert "- シュリンク付き → Renamed Sealed" in after
    cur.execute("UPDATE public.condition_definitions SET is_active = false WHERE id = %s", (condition,))
    assert await _blocks(conn, call) == [""]


@needs_ci_pg
async def test_master_names_of_each_table_are_read(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _prepare(conn)
    cur.execute(
        "INSERT INTO public.tcg_series_master (tcg_type, series_code, name_ja, name_en) "
        "VALUES ('one_piece', 'TEST-01', '架空のシリーズ', 'Imaginary Series')"
    )
    cur.execute(
        "INSERT INTO public.line_units (code, canonical, name_ja, name_en, is_active) "
        "VALUES ('UNTEST', 'IMAGINARY', '架空の単位', 'Imaginary Unit', true)"
    )
    [got] = await _blocks(conn, [(999, "架空のシリーズと架空の単位", "en")])
    assert got.split("\n")[1:] == ["- 架空のシリーズ → Imaginary Series", "- 架空の単位 → Imaginary Unit"]


@needs_ci_pg
async def test_load_is_fast_enough(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _prepare(conn)
    cur.execute(
        "INSERT INTO public.translation_term_cards (tenant_id, kind, status, decided_at) "
        "SELECT 999, 'name', 'approved', now() FROM generate_series(1, 1000)"
    )
    cur.execute(
        "INSERT INTO public.translation_term_words "
        "(card_id, card_status, tenant_id, owner_key, lang, role, word, word_norm) "
        "SELECT c.id, 'approved', 999, 999, l.lang, 'official', l.lang || ' word ' || c.id, l.lang || ' word ' || c.id "
        "FROM public.translation_term_cards c CROSS JOIN (VALUES ('ja'), ('en')) AS l(lang) WHERE c.tenant_id = 999"
    )
    cur.execute(
        "INSERT INTO public.products (name, name_en, is_active) "
        "SELECT '架空の商品' || n, 'Imaginary Item ' || n, true FROM generate_series(1, 1500) AS n"
    )
    cur.execute("ANALYZE public.translation_term_cards; ANALYZE public.translation_term_words; ANALYZE public.products")
    body = "架空の商品7を12箱お願いします。" * 20
    url = make_url(os.environ["RLS_TEST_DATABASE_URL"]).set(
        drivername="postgresql+asyncpg", database=conn.info.dbname
    )
    engine = create_async_engine(url)
    elapsed = []
    try:
        for _ in range(3):
            async with AsyncSession(engine) as db:
                await db.execute(text("SELECT set_config('app.tenant_id', '999', true)"))
                started = time.perf_counter()
                got = await load_terms_block(db, 999, body, "en")
                elapsed.append(time.perf_counter() - started)
    finally:
        await engine.dispose()
    assert "Imaginary Item 7" in got
    median = statistics.median(elapsed)
    print(f"load_terms_block median: {median:.4f}s (runs: {[round(e, 4) for e in elapsed]})")
    assert median <= 0.2
