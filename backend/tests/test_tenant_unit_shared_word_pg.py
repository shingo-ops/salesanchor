"""会社独自の単位で、全社共通の単位と同じ語を断る（PostgreSQL・ADR-1099）。

使い捨て DB を試験ごとに作り、本物の migration を本番と同じ順で当てて、
アプリ接続役（NOBYPASSRLS）で HTTP の受け口を呼ぶ。
RLS_ADMIN_DATABASE_URL / RLS_TEST_DATABASE_URL が無ければ skip。会社番号は 961 / 962。
受け入れ基準 K1〜K9: docs/handoff/tenant-unit-shared-word-block/design.md §6。
"""
from __future__ import annotations

import os
import re
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit, urlunsplit

import pytest
from fastapi import Depends
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_super_admin,
    set_tenant_context,
)
from app.database import get_db
from tests.rls_bootstrap import _apply_migration, bootstrap_tenant_schema

ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")
APP_PG_URL = os.getenv("RLS_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.skipif(
        not ADMIN_PG_URL or not APP_PG_URL,
        reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / RLS_TEST_DATABASE_URL 未設定)。",
    ),
    pytest.mark.asyncio,
]

_A = 961
_B = 962
_UP = "20261229_130000_add_tenant_unit_shared_word_guard.sql"
_DOWN = "20261229_130001_add_tenant_unit_shared_word_guard_down.sql"
_URL = "/api/v1/units"
_CONFLICTS_URL = "/api/v1/super-admin/units/shared-word-conflicts"
_ALL_PERMS = {"suppliers.view"}
_FUNCTIONS = ("unit_word_norm", "unit_shared_word_match", "trg_line_units_shared_word")
_VIEW_COLS = [
    "id", "code", "canonical", "kubun", "is_active",
    "created_at", "updated_at", "tenant_id", "line_id",
]


def _with_db(url: str, name: str) -> str:
    return urlunsplit(urlsplit(url)._replace(path="/" + name))


@dataclass
class Env:
    client: AsyncClient
    admin: object
    who: dict

    async def sql(self, statement: str, params: dict | None = None) -> list:
        async with self.admin.begin() as conn:
            result = await conn.execute(text(statement), params or {})
            return [tuple(r) for r in result.fetchall()] if result.returns_rows else []

    async def tenant_rows(self) -> list:
        return await self.sql(
            "SELECT code, canonical, kubun, is_active FROM public.line_units "
            "WHERE tenant_id = :t ORDER BY id",
            {"t": self.who["tenant_id"]},
        )

    async def shared_rows(self) -> list:
        return await self.sql("SELECT * FROM public.line_units WHERE tenant_id IS NULL ORDER BY id")

    async def add_alias(self, code: str, alias: str) -> None:
        await self.sql(
            "INSERT INTO public.line_unit_aliases (unit_id, alias_text, lang) "
            "SELECT id, :a, 'ja' FROM public.line_units WHERE code = :c",
            {"a": alias, "c": code},
        )

    async def create(self, code: str, canonical: str, **extra):
        return await self.client.post(_URL, json={"code": code, "canonical": canonical, **extra})

    async def upload(self, path: str, content: str | bytes, **data):
        raw = content.encode("utf-8") if isinstance(content, str) else content
        return await self.client.post(
            f"{_URL}/import/{path}", files={"file": ("units.csv", raw, "text/csv")}, data=data
        )

    async def preview_and_commit(self, content: str | bytes):
        preview = await self.upload("preview", content)
        assert preview.status_code == 200, preview.text
        return preview.json(), await self.upload("commit", content, digest=preview.json()["digest"])


async def _setup_database(admin_engine) -> None:
    for tid in (_A, _B):
        await bootstrap_tenant_schema(admin_engine, tid)
    # 本番と同じ順。view は作った時の列で固まるので、名前替えの前に列を足す
    await _apply_migration(admin_engine, "20260919_020000_master_ssot_public_tables.sql")
    async with admin_engine.begin() as conn:
        await conn.execute(text("ALTER TABLE public.units ADD COLUMN IF NOT EXISTS tenant_id INTEGER"))
        await conn.execute(text("ALTER TABLE public.units ADD COLUMN IF NOT EXISTS line_id INTEGER"))
    await _apply_migration(admin_engine, "20260922_080000_rename_line_analysis_tables.sql")
    await _apply_migration(admin_engine, "20261017_220100_add_line_units_display_names.sql")
    await _apply_migration(admin_engine, _UP)
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO public.line_units (code, canonical, name_ja, tenant_id) VALUES "
                "('Case','Case','カートン',NULL),"
                "('Box','Box','BOX',NULL),"
                "('Pack','Pack','パック',NULL)"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO public.line_unit_aliases (unit_id, alias_text, lang) "
                "SELECT u.id, a.alias, 'ja' FROM (VALUES "
                "('Case','ケース'),('Case','ｹース'),('Box','箱'),('Pack','PACK')"
                ") AS a(code, alias) JOIN public.line_units u ON u.code = a.code"
            )
        )
        await conn.execute(text("GRANT USAGE ON SCHEMA public TO salesanchor_app"))
        await conn.execute(
            text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO salesanchor_app")
        )
        await conn.execute(text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO salesanchor_app"))


@asynccontextmanager
async def _database(prefix: str):
    control = create_async_engine(ADMIN_PG_URL, isolation_level="AUTOCOMMIT")
    name = prefix + uuid.uuid4().hex[:12]
    async with control.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin_engine = create_async_engine(_with_db(ADMIN_PG_URL, name))
    try:
        yield name, admin_engine
    finally:
        await admin_engine.dispose()
        async with control.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await control.dispose()


@asynccontextmanager
async def _env():
    from app.main import app  # 先頭で読むと、名前で取り込む側が差し替え前の権限確認をつかむ

    async with _database("unit_word_") as (name, admin_engine):
        app_engine = create_async_engine(_with_db(APP_PG_URL, name), pool_size=5)
        sessions = async_sessionmaker(app_engine, class_=AsyncSession, expire_on_commit=False)
        who: dict = {"tenant_id": _A}

        async def _db():
            async with sessions() as session:
                yield session

        async def _user():
            return SimpleNamespace(id=999, tenant_id=who["tenant_id"])

        async def _tenant(db: AsyncSession = Depends(get_db)):
            await set_tenant_context(db, who["tenant_id"])
            return who["tenant_id"]

        saved = dict(app.dependency_overrides)
        try:
            await _setup_database(admin_engine)
            app.dependency_overrides.update(
                {
                    get_db: _db,
                    get_current_user: _user,
                    get_current_tenant: _tenant,
                    require_super_admin: _user,
                }
            )
            with patch(
                "app.auth.dependencies.load_user_permissions",
                AsyncMock(return_value=set(_ALL_PERMS)),
            ):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    yield Env(client=client, admin=admin_engine, who=who)
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(saved)
            await app_engine.dispose()


def _conflict(word: str, shared_unit: str, **extra) -> dict:
    return {"detail": "unit_shared_word_conflict", "word": word, "shared_unit": shared_unit, **extra}


def _four(code: str, canonical: str, kubun: str | None = None, is_active: bool = True) -> dict:
    """画面の変更が毎回送る4項目。"""
    return {"code": code, "canonical": canonical, "kubun": kubun, "is_active": is_active}


_HEADER = "code,canonical,kubun,is_active\n"


async def test_setup_matches_production_columns_and_kana_table():
    async with _env() as env:
        cols = "SELECT column_name FROM information_schema.columns " \
               "WHERE table_schema = 'public' AND table_name = :t ORDER BY ordinal_position"
        assert [r[0] for r in await env.sql(cols, {"t": "units"})] == _VIEW_COLS
        assert [r[0] for r in await env.sql(cols, {"t": "line_units"})] == [*_VIEW_COLS, "name_ja", "name_en"]
    sql = (Path(__file__).resolve().parents[2] / "migrations" / _UP).read_text("utf-8")
    hira, kata = re.findall(r"^\s+'([ぁ-ゖ]+)',\n\s+'([ァ-ヶ]+)'$", sql, re.MULTILINE)[0]
    assert hira == "".join(chr(c) for c in range(0x3041, 0x3097))
    assert kata == "".join(chr(c) for c in range(0x30A1, 0x30F7))
    assert len(hira) == len(kata) == 86


async def test_k1_create_with_shared_word_is_rejected():
    async with _env() as env:
        cases = [
            ("ケース", "カートン"), ("ｹース", "カートン"), ("けーす", "カートン"),
            ("PACK", "パック"), ("箱", "BOX"), ("BOX", "BOX"), ("Ｐ ａ ｃ ｋ", "パック"),
        ]
        for i, (word, shared) in enumerate(cases):
            res = await env.create(f"k1-{i}", word)
            assert res.status_code == 409, (word, res.text)
            assert res.json()["detail"] == _conflict(word, shared)
        assert await env.tenant_rows() == []


async def test_k2_create_with_different_word_is_accepted():
    async with _env() as env:
        for i, word in enumerate(("マイ箱", "Tray")):
            res = await env.create(f"k2-{i}", word)
            assert res.status_code == 201, res.text
        assert [r[1] for r in await env.tenant_rows()] == ["マイ箱", "Tray"]


async def test_k3_code_is_checked_too():
    async with _env() as env:
        res = await env.create("box", "My tray")
        assert res.status_code == 409, res.text
        assert res.json()["detail"] == _conflict("box", "BOX")


async def test_k4_update_checks_only_new_words_and_reactivation():
    async with _env() as env:
        unit_id = (await env.create("t1", "Tray")).json()["id"]
        await env.add_alias("Case", "tray")  # 後から共通の呼び方が増えて、会社の行が重なる
        url = f"{_URL}/{unit_id}"

        res = await env.client.patch(url, json=_four("t1", "pack"))
        assert res.status_code == 409, res.text
        assert res.json()["detail"] == _conflict("pack", "パック")

        res = await env.client.patch(url, json=_four("t1", "Tray", kubun="k"))
        assert res.status_code == 200, res.text
        res = await env.client.patch(url, json=_four("t1", "Tray", kubun="k", is_active=False))
        assert res.status_code == 200, res.text
        # 無効にした重なりの行を有効に戻すのは断る
        res = await env.client.patch(url, json=_four("t1", "Tray", kubun="k"))
        assert res.status_code == 409, res.text
        assert res.json()["detail"] == _conflict("Tray", "カートン")
        assert await env.tenant_rows() == [("t1", "Tray", "k", False)]

        res = await env.client.patch(f"{_URL}/999999", json=_four("t1", "Tray"))
        assert res.status_code == 404
        env.who["tenant_id"] = _B
        res = await env.client.patch(url, json=_four("t1", "pack"))
        assert res.status_code == 404


async def test_k5_direct_sql_is_rejected_by_trigger():
    async with _env() as env:
        with pytest.raises(IntegrityError) as caught:
            await env.sql(
                "INSERT INTO public.units (code, canonical, tenant_id) VALUES ('d1', 'Case', :t)",
                {"t": _A},
            )
        cause = caught.value.orig.__cause__
        assert cause.sqlstate == "23514"
        assert cause.constraint_name == "unit_shared_word"
        assert (cause.detail, cause.hint) == ("Case", "カートン")
        await env.sql("INSERT INTO public.line_units (code, canonical, tenant_id) VALUES ('d2', 'Case', NULL)")
        assert await env.tenant_rows() == []


async def test_trigger_rejection_becomes_the_same_409():
    """アプリの照らしをすり抜けた場合（下見の後に共通単位が増えた等）も同じ 409。"""
    async with _env() as env:
        unit_id = (await env.create("t1", "Tray")).json()["id"]
        with patch("app.routers.units._shared_word_conflict", AsyncMock(return_value=None)):
            res = await env.create("g1", "ケース")
            assert res.status_code == 409, res.text
            assert res.json()["detail"] == _conflict("ケース", "カートン")

            res = await env.client.patch(f"{_URL}/{unit_id}", json=_four("t1", "箱"))
            assert res.status_code == 409, res.text
            assert res.json()["detail"] == _conflict("箱", "BOX")

            content = _HEADER + "g2,Mine,,true\ng3,BOX,,true\n"
            _, res = await env.preview_and_commit(content)
            assert res.status_code == 409, res.text
            assert res.json()["detail"] == _conflict("BOX", "BOX", line=3)
        assert await env.tenant_rows() == [("t1", "Tray", None, True)]


async def test_k6_csv_conflicts_write_nothing():
    async with _env() as env:
        content = _HEADER + "c1,Mine,,true\nc2,BOX,,true\nc3,ケース,,false\n"
        preview, res = await env.preview_and_commit(content)
        assert preview["conflicts"] == [{"line": 3, "word": "BOX", "shared_unit": "BOX"}]
        assert preview["errors"] == []
        assert res.status_code == 409, res.text
        assert res.json()["detail"] == _conflict("BOX", "BOX", line=3)
        assert await env.tenant_rows() == []


async def test_k6_csv_update_of_kubun_only_is_accepted():
    async with _env() as env:
        assert (await env.create("t1", "Tray")).status_code == 201
        await env.add_alias("Case", "tray")
        preview, res = await env.preview_and_commit(_HEADER + "t1,Tray,newkubun,true\n")
        assert preview["conflicts"] == []
        assert res.status_code == 200, res.text
        assert res.json() == {"inserted": 0, "updated": 1, "skipped_shared": 0, "errors": []}
        assert await env.tenant_rows() == [("t1", "Tray", "newkubun", True)]


async def test_k6_exported_csv_skips_shared_rows():
    async with _env() as env:
        assert (await env.create("t1", "Mine")).status_code == 201
        before = await env.shared_rows()
        exported = await env.client.get(f"{_URL}/export")
        assert exported.status_code == 200
        preview, res = await env.preview_and_commit(exported.content)
        assert preview["skipped_shared"] == len(before) == 3
        assert (preview["total"], preview["inserts"], preview["updates"]) == (1, 0, 1)
        assert preview["conflicts"] == []
        assert res.status_code == 200, res.text
        assert res.json() == {"inserted": 0, "updated": 1, "skipped_shared": 3, "errors": []}
        assert await env.shared_rows() == before


async def test_k7_super_admin_lists_only_overlapping_units():
    async with _env() as env:
        assert (await env.create("t1", "Tray")).status_code == 201
        assert (await env.create("t2", "Other")).status_code == 201
        res = await env.client.get(_CONFLICTS_URL)
        assert res.status_code == 200, res.text
        assert res.json() == []

        await env.add_alias("Case", "tray")
        (unit_id,), = await env.sql("SELECT id FROM public.line_units WHERE code = 't1'")
        (tenant_name,), = await env.sql("SELECT tenant_name FROM public.tenants WHERE id = :t", {"t": _A})
        res = await env.client.get(_CONFLICTS_URL)
        assert res.json() == [
            {
                "tenant_id": _A,
                "tenant_name": tenant_name,
                "unit_id": unit_id,
                "code": "t1",
                "canonical": "Tray",
                "word": "Tray",
                "shared_unit": "カートン",
            }
        ]


async def _guard_counts(admin_engine) -> tuple[int, int]:
    async with admin_engine.connect() as conn:
        triggers = (
            await conn.execute(text("SELECT count(*) FROM pg_trigger WHERE tgname = 'trg_line_units_shared_word'"))
        ).scalar_one()
        functions = (
            await conn.execute(
                text("SELECT count(*) FROM pg_proc WHERE proname = ANY(:n)"), {"n": list(_FUNCTIONS)}
            )
        ).scalar_one()
    return triggers, functions


async def test_k8_migration_is_repeatable_and_reversible():
    async with _env() as env:
        await _apply_migration(env.admin, _UP)
        assert await _guard_counts(env.admin) == (1, 3)
        await _apply_migration(env.admin, _DOWN)
        assert await _guard_counts(env.admin) == (0, 0)
        await _apply_migration(env.admin, _DOWN)
        await _apply_migration(env.admin, _UP)
        assert await _guard_counts(env.admin) == (1, 3)


async def test_k8_migration_applies_to_minimal_table():
    """CI の migration-test の最小の表（tenant_id も呼び方の表も無い）でも作れて戻せる。"""
    async with _database("unit_word_min_") as (_, admin_engine):
        async with admin_engine.begin() as conn:
            await conn.execute(
                text(
                    "CREATE TABLE public.line_units (id SERIAL PRIMARY KEY, code VARCHAR NOT NULL, "
                    "canonical TEXT NOT NULL, is_active BOOLEAN NOT NULL DEFAULT true)"
                )
            )
        for _ in range(2):
            await _apply_migration(admin_engine, _UP)
            assert await _guard_counts(admin_engine) == (1, 3)
            await _apply_migration(admin_engine, _DOWN)
            assert await _guard_counts(admin_engine) == (0, 0)


async def test_k9_duplicate_code_is_409_not_500():
    async with _env() as env:
        first = await env.create("dup", "Mine")
        assert first.status_code == 201
        res = await env.create("dup", "Other")
        assert res.status_code == 409, res.text
        assert res.json()["detail"] == "conflict_constraint"

        second = (await env.create("dup2", "Second")).json()["id"]
        res = await env.client.patch(f"{_URL}/{second}", json=_four("dup", "Second"))
        assert res.status_code == 409, res.text
        assert res.json()["detail"] == "conflict_constraint"
