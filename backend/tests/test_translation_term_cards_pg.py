"""ADR-1101: 用語カードの動きと受け口の DB の試験（card-4b §3-7 の 1〜8、design.md §4 の G6・G7・G15・G18・G19）。

PG（CI の使い捨て DB。pg fixture。アプリの役割 salesanchor_app で、受け口と同じ文脈で呼ぶ）。
表は本物の migration を流して作る。テストデータはすべて架空。
"""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.dependencies import set_tenant_context
from app.routers import super_admin_translation_terms as operator_router
from app.routers import translation_terms as company_router
from app.schemas.translation_terms import TermCardIn, TermExpectedIn, TermWordIn
from app.services import translation_term_cards as tc
from tests.test_tcg_work_matching_integration import pg as pg  # noqa: F401  fixture
from tests.test_translation_term_tables_pg import needs_ci_pg
from tests.test_translation_terms_pg import _blocks, _prepare

A, B = 999, 998  # 会社 A・会社 B（利用者の番号も同じ）
OPERATOR = SimpleNamespace(id=997, tenant_id=999)


def _setup_db(conn):
    cur = _prepare(conn)
    cur.execute(
        "INSERT INTO public.users (id, tenant_id, username, email, full_name, role) "
        "VALUES (997, 999, 'testuser997', 'test997@example.com', 'Test Operator', 'admin') ON CONFLICT (id) DO NOTHING"
    )
    return cur


def _engine(conn):
    url = make_url(os.environ["RLS_TEST_DATABASE_URL"]).set(
        drivername="postgresql+asyncpg", database=conn.info.dbname
    )
    return create_async_engine(url, poolclass=NullPool)


@pytest.fixture
def audits(monkeypatch):
    """監査の記録を差し替えて、呼ばれた時の中身と文脈を残す（この試験の DB には監査の表が無い）。"""
    seen: list[dict] = []

    async def capture(**kwargs):
        row = await kwargs["db"].execute(
            text("SELECT current_setting('app.tenant_id', true), current_setting('app.is_operator', true)")
        )
        seen.append({**kwargs, "context": tuple(row.one())})

    monkeypatch.setattr(company_router, "record_audit_log", capture)
    monkeypatch.setattr(operator_router, "record_audit_log", capture)
    return seen


async def _company(engine, tenant, fn):
    """会社の文脈を張った 1 つの取引で fn(session) を呼ぶ。"""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        await set_tenant_context(session, tenant)
        try:
            result = await fn(session)
        except BaseException:
            await session.rollback()
            raise
        await session.commit()
        return result


def _data(*words, kind="name", **over) -> TermCardIn:
    return TermCardIn(kind=kind, words=[TermWordIn(lang=a, role=b, word=c) for a, b, c in words], **over)


def _pair(ja, en, **over) -> TermCardIn:
    return _data(("ja", "official", ja), ("en", "official", en), **over)


async def _new(engine, tenant, data) -> dict:
    async def work(db):
        change = await tc.create_card(db, tenant, tenant, data)
        return await tc.get_card(db, tenant, change.card_id)

    return await _company(engine, tenant, work)


async def _get(engine, tenant, card_id) -> dict:
    return await _company(engine, tenant, lambda db: tc.get_card(db, tenant, card_id))


async def _approve(engine, tenant, card) -> None:
    await _company(engine, tenant, lambda db: tc.approve_card(db, tenant, card["id"], tenant, card["updated_at"]))


async def _approved(engine, tenant, data) -> int:
    card = await _new(engine, tenant, data)
    await _approve(engine, tenant, card)
    return card["id"]


async def _proposed(engine, tenant, data) -> int:
    card_id = await _approved(engine, tenant, data)
    await _company(engine, tenant, lambda db: tc.propose_card(db, tenant, card_id))
    return card_id


async def _proposals(engine) -> list[dict]:
    async with AsyncSession(engine) as db:
        got = await operator_router.list_proposals(limit=100, offset=0, db=db)
    return got["items"]


async def _operator_approves(engine, card_id) -> dict:
    [item] = [p for p in await _proposals(engine) if p["card_id"] == card_id]
    async with AsyncSession(engine, expire_on_commit=False) as db:
        return await operator_router.approve_proposal(
            body=TermExpectedIn(expected_updated_at=item["updated_at"]), card_id=card_id, db=db, current_user=OPERATOR
        )


async def _approve_via_router(engine, tenant, card) -> dict:
    async with AsyncSession(engine, expire_on_commit=False) as db:
        await set_tenant_context(db, tenant)
        return await company_router.approve_term(
            body=TermExpectedIn(expected_updated_at=card["updated_at"]),
            card_id=card["id"],
            db=db,
            tenant_id=tenant,
            current_user=SimpleNamespace(id=tenant),
        )


@needs_ci_pg
async def test_g18_six_cases(pg, audits):  # noqa: F811
    conn, _, _ = pg
    _setup_db(conn)
    engine = _engine(conn)
    try:
        # ①「BOX」と「box」 ②「case」と「cases」
        for first, second in (("BOX", "box"), ("case", "cases")):
            await _approved(engine, A, _data(("both", "official", first)))
            other = await _new(engine, A, _data(("both", "official", second)))
            with pytest.raises(HTTPException) as err:
                await _approve_via_router(engine, A, other)
            assert (err.value.status_code, err.value.detail) == (409, "term_word_duplicate")
            assert (await _get(engine, A, other["id"]))["status"] == "candidate"

        # ③認めたカードに語を足す
        card_id = await _approved(engine, A, _pair("架空の語その三", "imaginary three"))
        with pytest.raises(tc.TermWrongStatus):
            await _company(
                engine,
                A,
                lambda db: tc.add_word(db, A, card_id, TermWordIn(lang="ja", role="alias", word="別名の語三")),
            )

        # ④提案中のカードを外す
        card_id = await _proposed(engine, A, _pair("架空の語その四", "imaginary four"))
        assert [p["card_id"] for p in await _proposals(engine)] == [card_id]
        await _company(engine, A, lambda db: tc.remove_card(db, A, card_id, A))
        removed = await _get(engine, A, card_id)
        assert (removed["status"], removed["share_status"]) == ("removed", "none")
        assert await _proposals(engine) == []

        # ⑤提案中のカードを直す
        card_id = await _proposed(engine, A, _pair("架空の語その五", "imaginary old five"))
        _, new = await _company(
            engine, A, lambda db: tc.replace_card(db, A, card_id, A, _pair("架空の語その五", "imaginary new five"))
        )
        old = await _get(engine, A, card_id)
        fresh = await _get(engine, A, new.card_id)
        assert (old["status"], old["share_status"]) == ("removed", "none")
        assert (fresh["status"], fresh["share_status"]) == ("approved", "none")
        [block] = await _blocks(conn, [(A, "架空の語その五", "en")])
        assert "imaginary new five" in block and "imaginary old five" not in block

        # ⑥運営が提案を認める
        card_id = await _proposed(engine, A, _pair("架空の語その六", "imaginary six"))
        decided = await _operator_approves(engine, card_id)
        assert decided["share_status"] == "approved" and decided["shared_card_id"] != card_id
        assert (await _get(engine, A, card_id))["share_status"] == "approved"
        assert (await _get(engine, A, decided["shared_card_id"]))["status"] == "approved"
    finally:
        await engine.dispose()


@needs_ci_pg
async def test_replace_that_collides_keeps_the_old_card(pg, audits):  # noqa: F811
    conn, _, _ = pg
    cur = _setup_db(conn)
    engine = _engine(conn)
    try:
        await _approved(engine, A, _pair("先にある語", "taken word"))
        card_id = await _approved(engine, A, _pair("直す前の語", "before word"))
        cur.execute("SELECT count(*) FROM public.translation_term_cards")
        count = cur.fetchone()[0]
        async with AsyncSession(engine, expire_on_commit=False) as db:
            await set_tenant_context(db, A)
            with pytest.raises(HTTPException) as err:
                await company_router.replace_term(
                    body=_pair("直す前の語", "taken word"),
                    card_id=card_id,
                    db=db,
                    tenant_id=A,
                    current_user=SimpleNamespace(id=A),
                )
        assert (err.value.status_code, err.value.detail) == (409, "term_word_duplicate")
        old = await _get(engine, A, card_id)
        assert old["status"] == "approved" and [w["word"] for w in old["words"]] == ["直す前の語", "before word"]
        cur.execute("SELECT count(*) FROM public.translation_term_cards")
        assert cur.fetchone()[0] == count
    finally:
        await engine.dispose()


@needs_ci_pg
async def test_g15_approved_proposal_works_for_another_company(pg, audits):  # noqa: F811
    conn, _, _ = pg
    cur = _setup_db(conn)
    engine = _engine(conn)
    try:
        card_id = await _proposed(engine, A, _pair("架空の取引語", "imaginary trade word", note="エー社のメモ"))
        [before] = await _blocks(conn, [(B, "架空の取引語", "en")])
        assert before == ""
        decided = await _operator_approves(engine, card_id)
        [after] = await _blocks(conn, [(B, "架空の取引語", "en")])
        assert "imaginary trade word" in after

        cur.execute(
            "SELECT tenant_id, note, created_by, decided_by, share_status FROM public.translation_term_cards "
            "WHERE id = %s",
            (decided["shared_card_id"],),
        )
        assert cur.fetchone() == (None, None, OPERATOR.id, OPERATOR.id, "none")
        cur.execute(
            "SELECT DISTINCT tenant_id, owner_key FROM public.translation_term_words WHERE card_id = %s",
            (decided["shared_card_id"],),
        )
        assert cur.fetchall() == [(None, 0)]

        [audit] = audits
        assert audit["record_id"] == decided["shared_card_id"]
        assert audit["new_data"] == {"move": "approve_proposal"} and audit.get("old_data") is None
        assert audit["tenant_id"] == OPERATOR.tenant_id and audit["context"] == ("999", "")

        # 同じ語が全社共通にもうある時は断り、元の行は requested のまま
        second = await _proposed(engine, B, _pair("架空の取引語", "another word"))
        with pytest.raises(HTTPException) as err:
            await _operator_approves(engine, second)
        assert (err.value.status_code, err.value.detail) == (409, "term_word_duplicate")
        assert (await _get(engine, B, second))["share_status"] == "requested"
    finally:
        await engine.dispose()


@needs_ci_pg
async def test_g19_operator_does_not_see_unproposed_cards(pg):  # noqa: F811
    conn, _, _ = pg
    _setup_db(conn)
    engine = _engine(conn)
    try:
        hidden = await _approved(engine, A, _pair("出さない語", "private word"))
        shown = await _proposed(engine, A, _pair("出す語", "proposed word"))
        async with AsyncSession(engine) as db:
            await set_tenant_context(db, A)  # 先に会社の文脈を張ってから、受け口と同じ順番で切り替える
            async with operator_router.operator_context(db):
                items, total = await tc.list_proposals(db, limit=100, offset=0)
                shared, _ = await tc.list_cards(db, tc.SHARED_OWNER, status=None, q=None, limit=100, offset=0)
                cards_seen = await db.execute(
                    text("SELECT count(*) FROM public.translation_term_cards WHERE id = :id"), {"id": hidden}
                )
                words_seen = await db.execute(
                    text("SELECT count(*) FROM public.translation_term_words WHERE card_id = :id"), {"id": hidden}
                )
                assert cards_seen.scalar_one() == 0 and words_seen.scalar_one() == 0
        assert total == 1 and [p["card_id"] for p in items] == [shown]
        assert set(items[0]) == {
            "card_id", "kind", "condition_definition_id", "product_id", "master_ja", "master_en", "words", "updated_at",
        }  # fmt: skip
        assert shared == []
    finally:
        await engine.dispose()


@needs_ci_pg
async def test_operator_changes_only_two_columns_of_company_rows(pg, audits):  # noqa: F811
    conn, _, _ = pg
    cur = _setup_db(conn)
    engine = _engine(conn)

    def row(card_id):
        cur.execute("SELECT to_jsonb(c) FROM public.translation_term_cards c WHERE id = %s", (card_id,))
        card = cur.fetchone()[0]
        cur.execute(
            "SELECT to_jsonb(w) FROM public.translation_term_words w WHERE card_id = %s ORDER BY id", (card_id,)
        )
        return card, cur.fetchall()

    try:
        approve_id = await _proposed(engine, A, _pair("認める提案", "to approve", note="架空のメモ"))
        reject_id = await _proposed(engine, A, _pair("断る提案", "to reject"))
        before = {card_id: row(card_id) for card_id in (approve_id, reject_id)}
        await _operator_approves(engine, approve_id)
        async with AsyncSession(engine, expire_on_commit=False) as db:
            await operator_router.reject_proposal(card_id=reject_id, db=db, current_user=OPERATOR)
        assert audits[-1]["record_id"] is None and audits[-1]["new_data"] == {"move": "reject_proposal"}
        for card_id, share in ((approve_id, "approved"), (reject_id, "rejected")):
            card, words = row(card_id)
            old_card, old_words = before[card_id]
            assert words == old_words
            assert card["share_status"] == share
            changed = {key for key in card if card[key] != old_card[key]}
            assert changed == {"share_status", "decided_at"}
    finally:
        await engine.dispose()


@needs_ci_pg
async def test_g6_g7_other_company_and_unapproved_cards(pg):  # noqa: F811
    conn, _, _ = pg
    _setup_db(conn)
    engine = _engine(conn)
    try:
        card_id = await _approved(engine, A, _pair("エー社の語", "company a word"))
        card = await _get(engine, A, card_id)
        for action in (
            lambda db: tc.get_card(db, B, card_id),
            lambda db: tc.approve_card(db, B, card_id, B, card["updated_at"]),
            lambda db: tc.remove_card(db, B, card_id, B),
            lambda db: tc.propose_card(db, B, card_id),
        ):
            with pytest.raises(tc.TermNotFound):
                await _company(engine, B, action)
        items, total = await _company(
            engine, B, lambda db: tc.list_cards(db, B, status=None, q=None, limit=100, offset=0)
        )
        assert (items, total) == ([], 0)

        await _new(engine, A, _pair("あんの語", "candidate word"))
        rejected = await _new(engine, A, _pair("ことわった語", "rejected word"))
        await _company(engine, A, lambda db: tc.reject_card(db, A, rejected["id"], A))
        removed = await _approved(engine, A, _pair("はずした語", "removed word"))
        await _company(engine, A, lambda db: tc.remove_card(db, A, removed, A))
        [block] = await _blocks(conn, [(A, "エー社の語 あんの語 ことわった語 はずした語", "en")])
        assert block.split("\n")[1:] == ["- エー社の語 → company a word"]
    finally:
        await engine.dispose()


@needs_ci_pg
async def test_products_of_other_companies(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup_db(conn)

    def product(tenant, name):
        cur.execute(
            "INSERT INTO public.products (tenant_id, name, name_en, is_active) VALUES (%s, %s, %s, true) RETURNING id",
            (tenant, name, f"{name} en"),
        )
        return cur.fetchone()[0]

    of_b, of_a, shared = product(B, "ビー社の架空商品"), product(A, "エー社の架空商品"), product(None, "共通の架空商品")
    engine = _engine(conn)
    try:
        with pytest.raises(tc.TermMasterNotFound):
            await _new(engine, A, _data(("ja", "alias", "別名その一"), product_id=of_b))
        card_id = await _approved(engine, A, _data(("ja", "alias", "別名その二"), product_id=of_a))
        with pytest.raises(tc.TermProductNotShared):
            await _company(engine, A, lambda db: tc.propose_card(db, A, card_id))
        other = await _proposed(engine, A, _data(("ja", "alias", "別名その三"), product_id=shared))
        card = await _get(engine, A, other)
        assert (card["master_ja"], card["master_inactive"], card["share_status"]) == (
            "共通の架空商品",
            False,
            "requested",
        )
    finally:
        await engine.dispose()


@needs_ci_pg
async def test_changed_after_viewing_is_not_approved(pg):  # noqa: F811
    conn, _, _ = pg
    _setup_db(conn)
    engine = _engine(conn)
    try:
        seen = await _new(engine, A, _data(("both", "official", "seen word")))
        await _company(
            engine,
            A,
            lambda db: tc.add_word(db, A, seen["id"], TermWordIn(lang="ja", role="alias", word="後から足した語")),
        )
        with pytest.raises(tc.TermChanged):
            await _approve(engine, A, seen)
        now = await _get(engine, A, seen["id"])
        assert now["status"] == "candidate"
        await _approve(engine, A, now)
        assert (await _get(engine, A, seen["id"]))["status"] == "approved"
    finally:
        await engine.dispose()


@needs_ci_pg
async def test_official_words_merge_and_completeness(pg):  # noqa: F811
    conn, _, _ = pg
    _setup_db(conn)
    engine = _engine(conn)
    try:
        merged = await _new(engine, A, _pair("PSA10", "PSA10"))
        assert [(w["lang"], w["role"]) for w in merged["words"]] == [("both", "official")]
        half = await _new(engine, A, _data(("ja", "official", "片方だけの語")))
        with pytest.raises(tc.TermWordsIncomplete):
            await _approve(engine, A, half)
        # 後から同じ綴りの英語の正式な語を足すと、both の 1 行になる
        await _company(
            engine,
            A,
            lambda db: tc.add_word(db, A, half["id"], TermWordIn(lang="en", role="official", word="片方だけの語")),
        )
        now = await _get(engine, A, half["id"])
        assert [(w["lang"], w["word"]) for w in now["words"]] == [("both", "片方だけの語")]
        found, total = await _company(
            engine, A, lambda db: tc.list_cards(db, A, status="candidate", q="psa", limit=10, offset=0)
        )
        assert total == 1 and found[0]["id"] == merged["id"]
        _, none = await _company(engine, A, lambda db: tc.list_cards(db, A, status=None, q="%", limit=10, offset=0))
        assert none == 0
    finally:
        await engine.dispose()


def _product(cur, tenant, ja, en, *, active=True) -> int:
    cur.execute(
        "INSERT INTO public.products (tenant_id, name, name_en, is_active) VALUES (%s, %s, %s, %s) RETURNING id",
        (tenant, ja, en, active),
    )
    return cur.fetchone()[0]


def _condition(cur, code, ja, en, *, active=True) -> int:
    cur.execute(
        "INSERT INTO public.condition_definitions (code, name, name_en, is_active) "
        "VALUES (%s, %s, %s, %s) RETURNING id",
        (code, ja, en, active),
    )
    return cur.fetchone()[0]


async def _options(engine, tenant, master_type, q) -> list[int]:
    items = await _company(
        engine, tenant, lambda db: tc.list_master_options(db, tenant, master_type=master_type, q=q)
    )
    return [item["id"] for item in items]


@needs_ci_pg
async def test_master_options(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup_db(conn)
    used = _condition(cur, "TEST_OPT_ON", "架空候補の状態", "Imaginary Option State")
    _condition(cur, "TEST_OPT_OFF", "架空候補の停止中の状態", "Imaginary Stopped State", active=False)
    own = _product(cur, A, "架空候補の自社商品", "Imaginary Own Item")
    shared = _product(cur, None, "架空候補の共通商品", "Imaginary Shared Item")
    _product(cur, B, "架空候補の他社商品", "Imaginary Other Item")
    _product(cur, A, "架空候補の停止中の商品", "Imaginary Stopped Item", active=False)
    engine = _engine(conn)
    try:
        assert await _options(engine, A, "condition", "架空候補") == [used]
        assert await _options(engine, A, "condition", "imaginary option") == [used]
        assert sorted(await _options(engine, A, "product", "架空候補")) == sorted([own, shared])
        assert sorted(await _options(engine, A, "product", "IMAGINARY")) == sorted([own, shared])
        for master_type in ("condition", "product"):
            assert await _options(engine, A, master_type, "%") == []
            assert await _options(engine, A, master_type, "_") == []
        assert await _options(engine, A, "product", None) == []
        assert await _options(engine, A, "product", "  ") == []
        assert used in await _options(engine, A, "condition", None)
    finally:
        await engine.dispose()


@needs_ci_pg
async def test_operator_master_options(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup_db(conn)
    used = _condition(cur, "TEST_OP_OPT_ON", "架空運営の状態", "Imaginary Operator State")
    _condition(cur, "TEST_OP_OPT_OFF", "架空運営の停止中の状態", "Imaginary Operator Stopped State", active=False)
    shared = _product(cur, None, "架空運営の共通商品", "Imaginary Operator Shared Item")
    _product(cur, A, "架空運営の会社の商品", "Imaginary Operator Own Item")
    _product(cur, None, "架空運営の停止中の商品", "Imaginary Operator Stopped Item", active=False)
    engine = _engine(conn)

    async def options(master_type, q):
        async with AsyncSession(engine) as db:
            got = await operator_router.list_shared_term_master_options(master_type=master_type, q=q, db=db)
        return [item["id"] for item in got["items"]]

    try:
        assert await options("condition", "架空運営") == [used]
        assert await options("product", "架空運営") == [shared]
    finally:
        await engine.dispose()


@needs_ci_pg
async def test_search_finds_cards_by_master_name(pg):  # noqa: F811
    conn, _, _ = pg
    cur = _setup_db(conn)
    condition = _condition(cur, "TEST_SEARCH", "架空検索の状態", "Imaginary Searched State")
    product = _product(cur, None, "架空検索の商品", "Imaginary Searched Boxes")
    engine = _engine(conn)
    try:
        by_condition = await _new(
            engine, A, _data(("ja", "alias", "別名の壱"), kind="state", condition_definition_id=condition)
        )
        by_product = await _new(engine, A, _data(("ja", "alias", "別名の弐"), product_id=product))
        await _new(engine, B, _data(("ja", "alias", "別名の参"), product_id=product))

        async def search(q):
            items, total = await _company(
                engine, A, lambda db: tc.list_cards(db, A, status=None, q=q, limit=10, offset=0)
            )
            return [item["id"] for item in items], total

        assert await search("架空検索の状態") == ([by_condition["id"]], 1)
        assert await search("searched state") == ([by_condition["id"]], 1)
        assert await search("架空検索の商品") == ([by_product["id"]], 1)
        assert await search("SEARCHED BOXES") == ([by_product["id"]], 1)
    finally:
        await engine.dispose()
