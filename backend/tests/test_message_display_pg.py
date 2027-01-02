"""translation-growth card-1: メッセージの表示の3通りを本物の PostgreSQL で試す。

使い捨て DB を試験ごとに作り、本番の移行と tenant.py の表を使う。受け口の関数はアプリ接続役（NOBYPASSRLS）で呼ぶ。
テストデータはすべて架空。会社番号は 999（自社）と 998（別の会社）。
"""
from __future__ import annotations

import os
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.auth.dependencies import set_tenant_context
from app.routers.leads import _TranslateRequest, list_lead_messages, translate_message_endpoint
from app.routers.staff import get_my_staff, update_my_message_display
from app.services.message_translator import FlaggedTerm, _save_translation
from tests.rls_bootstrap import _apply_migration, _ensure_public_users, bootstrap_shared_roles, bootstrap_tenant_schema
from tests.test_users_rls import _GRANT_DDL, _with_db
from tests.test_users_rls import _MIGRATIONS as USERS_RLS_MIGRATIONS

ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")
APP_PG_URL = os.getenv("RLS_TEST_DATABASE_URL")

needs_pg = pytest.mark.skipif(
    not ADMIN_PG_URL or not APP_PG_URL,
    reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / RLS_TEST_DATABASE_URL 未設定)。",
)

MIGRATION = "20261231_200000_add_users_message_display.sql"
_ME = SimpleNamespace(id=999, tenant_id=999, is_super_admin=False)
_SAME_TENANT_USER = 9991
_OTHER_TENANT_USER = 9981


@asynccontextmanager
async def _database():
    control = create_async_engine(ADMIN_PG_URL, isolation_level="AUTOCOMMIT")
    name = "msg_display_" + uuid.uuid4().hex[:12]
    async with control.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin = create_async_engine(_with_db(ADMIN_PG_URL, name), echo=False)
    app = create_async_engine(_with_db(APP_PG_URL, name), echo=False)
    try:
        yield admin, app
    finally:
        await app.dispose()
        await admin.dispose()
        async with control.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await control.dispose()


async def _exec(engine, sql, params=None):
    async with engine.begin() as conn:
        result = await conn.execute(text(sql), params or {})
        return result.fetchall() if result.returns_rows else None


@asynccontextmanager
async def _tenants():
    """会社 999・998 の表と利用者3人を持つ DB。users の書込の守り（RLS）も流す。"""
    async with _database() as (admin, app):
        await bootstrap_tenant_schema(admin, 999)
        await bootstrap_tenant_schema(admin, 998)
        await bootstrap_shared_roles(admin)
        for uid, tid in ((_SAME_TENANT_USER, 999), (_OTHER_TENANT_USER, 998)):
            await _exec(
                admin,
                "INSERT INTO public.users (id, tenant_id, username, email) VALUES (:u, :t, :n, :e)",
                {"u": uid, "t": tid, "n": f"u{uid}", "e": f"u{uid}@example.com"},
            )
        for migration in USERS_RLS_MIGRATIONS:
            await _apply_migration(admin, migration)
        async with admin.begin() as conn:
            raw = await conn.get_raw_connection()
            await raw.driver_connection.execute(_GRANT_DDL)
            await raw.driver_connection.execute(
                "GRANT USAGE ON SCHEMA tenant_999 TO salesanchor_app;"
                "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA tenant_999 TO salesanchor_app;"
                "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA tenant_999 TO salesanchor_app;"
            )
        yield admin, app


async def _call(app_engine, func, **kwargs):
    async with AsyncSession(app_engine, expire_on_commit=False) as db:
        await set_tenant_context(db, 999)
        return await func(db=db, **kwargs)


async def _displays(admin):
    rows = await _exec(admin, "SELECT id, message_display FROM public.users ORDER BY id")
    return dict(rows)


@needs_pg
@pytest.mark.asyncio
async def test_migration_is_idempotent_and_check_limits_values():
    async with _database() as (admin, _app):
        async with admin.begin() as conn:
            await _ensure_public_users(conn)
        await _apply_migration(admin, MIGRATION)
        await _apply_migration(admin, MIGRATION)
        assert (await _displays(admin))[999] is None  # 既定値は無い
        for value in ("ja", "en", "original", None):
            await _exec(admin, "UPDATE public.users SET message_display = :v WHERE id = 999", {"v": value})
            assert (await _displays(admin))[999] == value
        for value in ("fr", "", "JA"):
            with pytest.raises(DBAPIError, match="ck_users_message_display"):
                await _exec(admin, "UPDATE public.users SET message_display = :v WHERE id = 999", {"v": value})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [{}, {"message_display": None}, {"message_display": ""}, {"message_display": "fr"}, {"message_display": 1}],
)
async def test_patch_rejects_other_values_with_400(payload):
    db = AsyncMock()
    with pytest.raises(HTTPException) as raised:
        await update_my_message_display(payload=payload, db=db, current_user=_ME)
    assert raised.value.status_code == 400
    db.execute.assert_not_called()
    db.commit.assert_not_called()


@needs_pg
@pytest.mark.asyncio
async def test_patch_changes_only_own_row_and_staff_me_returns_it():
    async with _tenants() as (admin, app):
        await _exec(
            admin,
            "INSERT INTO tenant_999.staff (tenant_id, user_id, staff_code, surname_jp, given_name_jp) "
            "VALUES (999, 999, 'EMP-1', 'Test', 'User')",
        )

        me = await _call(app, get_my_staff, tenant_id=999, current_user=_ME)
        assert me.message_display is None

        # 本文の id は見ない
        saved = await _call(
            app, update_my_message_display,
            payload={"message_display": "en", "id": _SAME_TENANT_USER}, current_user=_ME,
        )
        assert saved == {"message_display": "en"}
        assert await _displays(admin) == {999: "en", _SAME_TENANT_USER: None, _OTHER_TENANT_USER: None}
        assert (await _call(app, get_my_staff, tenant_id=999, current_user=_ME)).message_display == "en"

        # 会社が合わなければ 0 行で 404。値は変わらない
        wrong = SimpleNamespace(id=999, tenant_id=998, is_super_admin=False)
        with pytest.raises(HTTPException) as raised:
            await _call(app, update_my_message_display, payload={"message_display": "ja"}, current_user=wrong)
        assert raised.value.status_code == 404
        assert await _displays(admin) == {999: "en", _SAME_TENANT_USER: None, _OTHER_TENANT_USER: None}


async def _seed_conversation(admin) -> dict[str, int]:
    await _exec(
        admin,
        "INSERT INTO tenant_999.leads (id, tenant_id, customer_name, lead_code) VALUES (1, 999, 'Customer', 'LD-1')",
    )
    ids = {}
    for key, direction in (("in", "inbound"), ("out", "outbound"), ("nodraft", "outbound"), ("unflagged", "outbound")):
        rows = await _exec(
            admin,
            "INSERT INTO tenant_999.meta_messages "
            "(tenant_id, lead_id, platform, sender_id, message_text, direction, message_id) "
            "VALUES (999, 1, 'messenger', 'S', :body, :direction, :mid) RETURNING id",
            {"body": f"text {key}", "direction": direction, "mid": f"mid-{key}"},
        )
        ids[key] = rows[0][0]
        for language, translated in (("ja", f"ja {key}"), ("en", f"en {key}")):
            await _exec(
                admin,
                "INSERT INTO tenant_999.message_translations "
                "(message_id, target_language, translated_text, tenant_id) VALUES (:mid, :lang, :t, 999)",
                {"mid": f"mid-{key}", "lang": language, "t": translated},
            )
    drafts = [
        # (schema, tenant_id, meta_message_id, original_text, is_edited)
        ("tenant_999", 999, ids["out"], "old source", False),
        ("tenant_999", 999, ids["out"], "new source", True),
        ("tenant_999", 999, ids["unflagged"], "unflagged source", None),
        # 別の会社の下書き（同じ番号。自社の表に紛れた行と、別の会社の表の行）
        ("tenant_999", 998, ids["out"], "other tenant row", False),
        ("tenant_999", 998, ids["nodraft"], "other tenant row", False),
        ("tenant_998", 998, ids["nodraft"], "other tenant schema", False),
    ]
    for schema, tenant_id, message_id, source, edited in drafts:
        await _exec(
            admin,
            f"INSERT INTO {schema}.outbound_translation_drafts "
            "(tenant_id, lead_id, original_text, draft_text, model, meta_message_id, is_edited) "
            "VALUES (:t, 1, :source, 'draft', 'test', :mid, :edited)",
            {"t": tenant_id, "source": source, "mid": message_id, "edited": edited},
        )
    return ids


@needs_pg
@pytest.mark.asyncio
async def test_message_list_per_display_choice():
    async with _tenants() as (admin, app):
        await _seed_conversation(admin)

        async def _list(choice):
            await _exec(admin, "UPDATE public.users SET message_display = :v WHERE id = 999", {"v": choice})
            body = await _call(
                app, list_lead_messages,
                lead_id=1, before=None, limit=50, tenant_id=999, current_user=_ME,
            )
            return {m["message_id"].removeprefix("mid-"): m for m in body["messages"]}

        both = lambda key: {"ja": f"ja {key}", "en": f"en {key}"}  # noqa: E731
        sent = ("out", "nodraft", "unflagged")

        for choice in (None, "original"):
            messages = await _list(choice)
            assert messages["in"]["translations"] == both("in")
            for key in sent:
                assert messages[key]["translations"] == {}
            for message in messages.values():
                assert (message["source_text"], message["source_edited"]) == (None, False)

        messages = await _list("ja")
        for key in ("in", *sent):
            assert messages[key]["translations"] == both(key)
        got = {key: (m["source_text"], m["source_edited"]) for key, m in messages.items()}
        assert got == {
            "in": (None, False),
            "out": ("new source", True),
            "nodraft": (None, False),
            "unflagged": ("unflagged source", False),
        }

        messages = await _list("en")
        for key in ("in", *sent):
            assert messages[key]["translations"] == both(key)
        for message in messages.values():
            assert (message["source_text"], message["source_edited"]) == (None, False)


async def _seed_marks(admin) -> None:
    """受信文。自信の高低×あやしい語の有無、この列ができる前の行（flagged_terms が空）、基準値と同じ数。"""
    term = '[{"term": "slab", "reason": "r"}]'
    await _exec(
        admin,
        "INSERT INTO tenant_999.leads (id, tenant_id, customer_name, lead_code) VALUES (1, 999, 'Customer', 'LD-1')",
    )
    rows = (
        # (key, confidence, flagged_terms)
        ("high", 0.99, "[]"),
        ("low", 0.10, "[]"),
        ("highterm", 0.99, term),
        ("lowterm", 0.10, term),
        ("oldhigh", 0.99, None),
        ("oldlow", 0.10, None),
        ("threshold", 0.70, "[]"),  # 基準値と同じ数は印を出さない（列は real）
    )
    for key, confidence, flagged in rows:
        await _exec(
            admin,
            "INSERT INTO tenant_999.meta_messages "
            "(tenant_id, lead_id, platform, sender_id, message_text, direction, message_id) "
            "VALUES (999, 1, 'messenger', 'S', :body, 'inbound', :mid)",
            {"body": f"text {key}", "mid": f"mid-{key}"},
        )
        await _exec(
            admin,
            "INSERT INTO tenant_999.message_translations "
            "(message_id, target_language, translated_text, tenant_id, confidence, flagged_terms) "
            "VALUES (:mid, 'ja', 'ja', 999, :c, CAST(:f AS jsonb))",
            {"mid": f"mid-{key}", "c": confidence, "f": flagged},
        )
    # 別の会社の印の付く訳（同じ message_id。別の会社の表の行と、自社の表に紛れた行）
    for schema in ("tenant_998", "tenant_999"):
        await _exec(
            admin,
            f"INSERT INTO {schema}.message_translations "
            "(message_id, target_language, translated_text, tenant_id, confidence, flagged_terms) "
            "VALUES ('mid-high', 'en', 'other', 998, 0.1, CAST(:f AS jsonb))",
            {"f": term},
        )


async def _marks(app) -> dict:
    body = await _call(app, list_lead_messages, lead_id=1, before=None, limit=50, tenant_id=999, current_user=_ME)
    return {m["message_id"].removeprefix("mid-"): m["translation_marks"] for m in body["messages"]}


@needs_pg
@pytest.mark.asyncio
async def test_message_list_translation_marks():
    async with _tenants() as (admin, app):
        await _seed_marks(admin)
        terms = [{"term": "slab", "reason": "r"}]

        assert await _marks(app) == {
            "high": {},
            "low": {"ja": {"needs_review": True, "flagged_terms": []}},
            "highterm": {"ja": {"needs_review": True, "flagged_terms": terms}},
            "lowterm": {"ja": {"needs_review": True, "flagged_terms": terms}},
            "oldhigh": {},
            "oldlow": {"ja": {"needs_review": True, "flagged_terms": []}},
            "threshold": {},
        }


@needs_pg
@pytest.mark.asyncio
async def test_saved_terms_give_same_mark_in_list_and_translate_endpoint():
    async with _tenants() as (admin, app):
        await _seed_marks(admin)

        async def _save_and_read(term: str):
            async with AsyncSession(app, expire_on_commit=False) as db:
                await set_tenant_context(db, 999)
                await _save_translation(
                    db, "tenant_999.message_translations", 999, "mid-high", "ja",
                    "ja", "test", 0.99, "en", [FlaggedTerm(term=term, reason="r")],
                )
                await db.commit()
            answer = await _call(
                app, translate_message_endpoint,
                lead_id=1, message_id="mid-high", body=_TranslateRequest(target_language="ja"),
                tenant_id=999, current_user=_ME,
            )
            expected = {"needs_review": True, "flagged_terms": [{"term": term, "reason": "r"}]}
            assert answer["cached"] is True
            assert {key: answer[key] for key in expected} == expected
            assert (await _marks(app))["high"] == {"ja": expected}

        await _save_and_read("first")
        await _save_and_read("second")  # 同じ文を保存し直すと語も替わる
