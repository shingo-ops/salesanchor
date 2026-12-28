"""自社在庫の受け口と一意の索引（PostgreSQL・RLS）。own-inventory-menu 便1。

使い捨て DB を試験ごとに作り、本物の migration と tenant.py の定義を当てて、
アプリ接続役（NOBYPASSRLS）で HTTP の受け口を呼ぶ。
RLS_ADMIN_DATABASE_URL / RLS_TEST_DATABASE_URL が無ければ skip。会社番号は 961 / 962。
"""
from __future__ import annotations

import asyncio
import csv
import io
import os
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit, urlunsplit

import pytest
from fastapi import Depends
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.dependencies import get_current_tenant, get_current_user, set_tenant_context
from app.database import get_db
from app.services import own_inventory_svc as svc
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
_NO_TABLE = 963
_MIGRATION = "20261223_143700_add_own_inventory_unique.sql"
_UNIT_MIGRATION = "20261228_150000_add_own_inventory_unit_bundle.sql"
_UNIT_DOWN = "20261228_150001_add_own_inventory_unit_bundle_down.sql"
_INDEX = "uq_own_inventory_product_condition"
_URL = "/api/v1/own-inventory"
_ALL_PERMS = {"products.view", "products.create", "products.update", "products.delete"}
_CSV_HEADER = [
    "product_id", "product_code", "product_name", "condition", "physical_qty",
    "unit_price", "status", "note_ja", "note_en",
]
# 単位とセットの数の列がある表（_CSV_HEADER は2列の無い古い表）
_UNIT_HEADER = [*_CSV_HEADER[:4], "unit", "bundle_size", *_CSV_HEADER[4:]]


def _with_db(url: str, name: str) -> str:
    return urlunsplit(urlsplit(url)._replace(path="/" + name))


@dataclass
class Env:
    client: AsyncClient
    admin: object
    products: dict[str, int]
    who: dict

    def as_tenant(self, tenant_id: int, perms: set[str] | None = None) -> None:
        self.who["tenant_id"] = tenant_id
        self.who["perms"] = _ALL_PERMS if perms is None else perms

    async def sql(self, statement: str, params: dict | None = None) -> list:
        async with self.admin.begin() as conn:
            result = await conn.execute(text(statement), params or {})
            return [tuple(r) for r in result.fetchall()] if result.returns_rows else []

    async def rows(self, tenant_id: int = _A) -> list:
        return await self.sql(f"SELECT * FROM tenant_{tenant_id}.own_inventory ORDER BY id")


async def _setup_database(admin_engine) -> dict[str, int]:
    for tid in (_A, _B):
        await bootstrap_tenant_schema(admin_engine, tid)
    # 状態の正本: 本番と同じ順（TABLE を作る → line_conditions へ名前替え → effect を足す）
    await _apply_migration(admin_engine, "20260919_020000_master_ssot_public_tables.sql")
    async with admin_engine.begin() as conn:
        await conn.execute(text("ALTER TABLE public.conditions RENAME TO line_conditions"))
    await _apply_migration(admin_engine, "20260925_010000_conditions_add_match_type.sql")
    # 本番と同じ商品の見え方の制限（共通の商品と自社の商品だけが見える）
    await _apply_migration(admin_engine, "20260626_130000_force_rls_public_products.sql")
    async with admin_engine.begin() as conn:
        await conn.execute(text("ALTER TABLE public.line_conditions ADD COLUMN IF NOT EXISTS tenant_id INTEGER"))
        await conn.execute(
            text(
                "INSERT INTO public.line_conditions (code, canonical, is_active, priority, effect, tenant_id) VALUES "
                "('T01','Sealed box',TRUE,1,'OUTPUT',NULL),"
                "('T02','Case',TRUE,2,'OUTPUT',NULL),"
                "('T03','PSA10',TRUE,3,'OUTPUT',NULL),"
                "('T04','PSA10',TRUE,4,'OUTPUT',NULL),"
                "('T05','FLAG_SINGLE',TRUE,5,'OUTPUT',NULL),"
                "('T06','Error item',TRUE,6,'EXCLUDE',NULL),"
                "('T07','Old name',FALSE,7,'OUTPUT',NULL),"
                f"('T08','Only B',TRUE,8,'OUTPUT',{_B})"
            )
        )
        # 単位の正本: 本番と同じ名前替え（units → line_units）のあと、会社の番号と呼び名の列を足す
        await conn.execute(text("ALTER TABLE public.units RENAME TO line_units"))
        await conn.execute(
            text(
                "ALTER TABLE public.line_units ADD COLUMN IF NOT EXISTS tenant_id INTEGER,"
                " ADD COLUMN IF NOT EXISTS name_ja TEXT, ADD COLUMN IF NOT EXISTS name_en TEXT"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO public.line_units (code, canonical, is_active, tenant_id, name_ja) VALUES "
                "('U01','Box',TRUE,NULL,'共用の箱'),"
                "('U02','Case',TRUE,NULL,NULL),"
                "('U03','Old unit',FALSE,NULL,'旧単位'),"
                f"('U04','Only B',TRUE,{_B},'Bだけ'),"
                f"('U05','Box',TRUE,{_A},'A社の箱')"
            )
        )
        products: dict[str, int] = {}
        for code, name, name_en in (
            ("OI-1", "テスト商品1", "Alpha"),
            ("OI-2", "テスト商品2", "Beta"),
            ("OI-3", "100% Box", "Percent_Item"),
            ("OI-4", "100 Box", "PercentXItem"),
        ):
            products[code] = (
                await conn.execute(
                    text(
                        "INSERT INTO public.products (product_code, name, name_en) "
                        "VALUES (:c, :n, :e) RETURNING id"
                    ),
                    {"c": code, "n": name, "e": name_en},
                )
            ).scalar_one()
        for schema in ("public", f"tenant_{_A}", f"tenant_{_B}"):
            await conn.execute(text(f"GRANT USAGE ON SCHEMA {schema} TO salesanchor_app"))
            await conn.execute(
                text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {schema} TO salesanchor_app")
            )
            await conn.execute(text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO salesanchor_app"))
    return products


@asynccontextmanager
async def _env():
    from app.main import app  # 先頭で読むと、名前で取り込む側が差し替え前の権限確認をつかむ

    control =create_async_engine(ADMIN_PG_URL, isolation_level="AUTOCOMMIT")
    name = "own_inv_" + uuid.uuid4().hex[:12]
    async with control.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin_engine = create_async_engine(_with_db(ADMIN_PG_URL, name))
    app_engine = create_async_engine(_with_db(APP_PG_URL, name), pool_size=5)
    sessions = async_sessionmaker(app_engine, class_=AsyncSession, expire_on_commit=False)
    who: dict = {"tenant_id": _A, "perms": _ALL_PERMS}

    async def _db():
        async with sessions() as session:
            yield session

    async def _user():
        return SimpleNamespace(id=999, tenant_id=who["tenant_id"])

    async def _tenant(db: AsyncSession = Depends(get_db)):
        await set_tenant_context(db, who["tenant_id"])
        return who["tenant_id"]

    async def _perms(db, tenant_id, user_id):
        return set(who["perms"])

    saved = dict(app.dependency_overrides)
    try:
        products = await _setup_database(admin_engine)
        app.dependency_overrides.update(
            {get_db: _db, get_current_user: _user, get_current_tenant: _tenant}
        )
        with patch("app.auth.dependencies.load_user_permissions", AsyncMock(side_effect=_perms)):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                yield Env(client=client, admin=admin_engine, products=products, who=who)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)
        await app_engine.dispose()
        await admin_engine.dispose()
        async with control.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await control.dispose()


async def _create(env: Env, code: str = "OI-1", condition: str = "Sealed box", **extra):
    body = {"product_id": env.products[code], "condition": condition, "physical_qty": 5, **extra}
    return await env.client.post(_URL, json=body)


def _csv(rows: list[list], header: list[str] | None = None) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header or _CSV_HEADER)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _file(raw: bytes, name: str = "own.csv") -> dict:
    return {"file": (name, raw, "text/csv")}


async def _preview(env: Env, raw: bytes):
    return await env.client.post(f"{_URL}/import/preview", files=_file(raw))


async def _commit(env: Env, raw: bytes, digest: str):
    return await env.client.post(f"{_URL}/import/commit", files=_file(raw), data={"digest": digest})


def _records(raw: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))


async def _index_defs(env: Env, schema: str) -> list:
    return await env.sql(
        "SELECT indexdef FROM pg_indexes WHERE schemaname = :s AND indexname = :i", {"s": schema, "i": _INDEX}
    )


# (1)
async def test_migration_runs_twice_and_skips_room_without_table():
    async with _env() as env:
        assert len(await _index_defs(env, f"tenant_{_A}")) == 1  # tenant.py の定義でも張られる
        await env.sql(f"DROP INDEX tenant_{_A}.{_INDEX}")
        await env.sql(f"CREATE SCHEMA tenant_{_NO_TABLE}")
        await _apply_migration(env.admin, _MIGRATION)
        await _apply_migration(env.admin, _MIGRATION)
        defs = await _index_defs(env, f"tenant_{_A}")
        assert len(defs) == 1
        assert "UNIQUE" in defs[0][0] and "NULLS NOT DISTINCT" in defs[0][0]
        assert await _index_defs(env, f"tenant_{_NO_TABLE}") == []


# (2)
async def test_duplicate_product_condition_is_409_and_null_condition_is_blocked_by_index():
    from sqlalchemy.exc import IntegrityError

    async with _env() as env:
        first = await _create(env)
        assert first.status_code == 201, first.text
        assert first.json()["product_code"] == "OI-1"
        assert first.json()["product_name_ja"] == "テスト商品1"
        assert first.json()["product_name_en"] == "Alpha"
        second = await _create(env)
        assert (second.status_code, second.json()["detail"]) == (409, "duplicate:own_inventory")

        other = await _create(env, condition="Case")
        assert other.status_code == 201
        patched = await env.client.patch(f"{_URL}/{other.json()['id']}", json={"condition": "Sealed box"})
        assert (patched.status_code, patched.json()["detail"]) == (409, "duplicate:own_inventory")

        missing = await env.client.post(_URL, json={"product_id": 999999, "condition": "Case"})
        assert (missing.status_code, missing.json()["detail"]) == (404, "not_found:product")

        insert = f"INSERT INTO tenant_{_A}.own_inventory (tenant_id, product_id) VALUES ({_A}, :p)"
        await env.sql(insert, {"p": env.products["OI-2"]})
        with pytest.raises(IntegrityError, match=_INDEX):
            await env.sql(insert, {"p": env.products["OI-2"]})


# (3)
async def test_concurrent_creates_leave_one_row():
    async with _env() as env:
        responses = await asyncio.gather(_create(env), _create(env))
        assert sorted(r.status_code for r in responses) == [201, 409]
        assert len(await env.rows()) == 1


# (4)
async def test_condition_must_be_in_master_options():
    async with _env() as env:
        options = await env.client.get(f"{_URL}/condition-options")
        assert options.json() == ["Sealed box", "Case", "PSA10"]
        for condition in ("no such", "FLAG_SINGLE", "Error item", "Old name", "Only B"):
            response = await _create(env, condition=condition)
            assert (response.status_code, response.json()["detail"]) == (422, "own_inventory_condition_unknown")
        assert await env.rows() == []
        no_condition = await env.client.post(_URL, json={"product_id": env.products["OI-1"]})
        assert no_condition.status_code == 422

        created = (await _create(env)).json()
        unknown = await env.client.patch(f"{_URL}/{created['id']}", json={"condition": "FLAG_SINGLE"})
        assert (unknown.status_code, unknown.json()["detail"]) == (422, "own_inventory_condition_unknown")

        # 正本から外れた名前の行は、状態を変えなければ直せる
        await env.sql(f"UPDATE tenant_{_A}.own_inventory SET condition = 'Old name'")
        kept = await env.client.patch(
            f"{_URL}/{created['id']}", json={"condition": "Old name", "physical_qty": 8, "expected_physical_qty": 5}
        )
        assert kept.status_code == 200, kept.text
        assert kept.json()["physical_qty"] == 8

        env.as_tenant(_B)
        assert (await env.client.get(f"{_URL}/condition-options")).json() == ["Sealed box", "Case", "PSA10", "Only B"]


# (5)
async def test_patch_qty_and_delete_respect_reservation():
    async with _env() as env:
        row = (await _create(env)).json()
        url = f"{_URL}/{row['id']}"
        changed = await env.client.patch(url, json={
            "physical_qty": 9, "unit_price": "12.50", "status": "sold_out", "expected_physical_qty": 5,
        })
        assert changed.status_code == 200, changed.text
        assert (changed.json()["physical_qty"], changed.json()["unit_price"]) == (9, "12.50")
        assert changed.json()["product_name_ja"] == "テスト商品1"

        for body in ({"physical_qty": None}, {"condition": None}, {"status": None}, {"physical_qty": 2147483648, "expected_physical_qty": 9}):
            assert (await env.client.patch(url, json=body)).status_code == 422, body
        assert (await env.client.patch(url, json={"unit_price": "10000000000000"})).status_code == 422
        cleared = await env.client.patch(url, json={"unit_price": None})
        assert cleared.json()["unit_price"] is None

        assert (await env.client.post(f"{url}/reserve", json={"qty": 4})).status_code == 204
        low = await env.client.patch(url, json={"physical_qty": 3, "expected_physical_qty": 9})
        assert (low.status_code, low.json()["detail"]) == (422, "own_inventory_qty_below_reserved")
        assert (await env.client.patch(url, json={"physical_qty": 4, "expected_physical_qty": 9})).status_code == 200

        refused = await env.client.delete(url)
        assert (refused.status_code, refused.json()["detail"]) == (409, "own_inventory_reserved")
        assert len(await env.rows()) == 1
        assert (await env.client.post(f"{url}/release", json={"qty": 4})).status_code == 204
        assert (await env.client.delete(url)).status_code == 204
        assert await env.rows() == []
        assert (await env.client.delete(url)).status_code == 404
        audit = await env.sql(
            f"SELECT count(*) FROM tenant_{_A}.audit_logs WHERE table_name = 'own_inventory' AND action = 'delete'"
        )
        assert audit == [(1,)]


# (6)
async def test_csv_round_trip_leaves_every_row_unchanged():
    async with _env() as env:
        notes = ["=1+1", "'=1+1", "''x", "a,b", "line1\nline2\r\nline3", "", "\t=x", "-5", "@a", "+1"]
        conditions = ["Sealed box", "Case", "PSA10"]
        codes = ["OI-1", "OI-2", "OI-3", "OI-4"]
        for i, note in enumerate(notes):
            response = await _create(
                env,
                code=codes[i // 3],
                condition=conditions[i % 3],
                unit_price=None if i % 2 else "1234.56",
                note_ja=note,
                note_en=note or None,
            )
            assert response.status_code == 201, response.text
        before = await env.rows()

        exported = await env.client.get(f"{_URL}/export")
        assert exported.status_code == 200
        assert exported.content.startswith(b"\xef\xbb\xbf")
        records = _records(exported.content)
        assert [r["note_ja"] for r in records[:4]] == ["'=1+1", "''=1+1", "''x", "a,b"]

        preview = (await _preview(env, exported.content)).json()
        assert preview["errors"] == []
        assert (preview["total"], preview["unchanged"], preview["inserts"], preview["updates"]) == (10, 10, 0, 0)
        committed = await _commit(env, exported.content, preview["digest"])
        assert committed.json() == {"inserted": 0, "updated": 0, "unchanged": 10}
        assert await env.rows() == before  # updated_at も同じ
        assert (await env.client.get(f"{_URL}/export")).content == exported.content


# (7)
async def test_csv_with_errors_reports_rows_and_writes_nothing():
    async with _env() as env:
        row = (await _create(env)).json()
        assert (await env.client.post(f"{_URL}/{row['id']}/reserve", json={"qty": 3})).status_code == 204
        before = await env.rows()
        p1, p2 = env.products["OI-1"], env.products["OI-2"]
        raw = _csv([
            [p2, "", "", "Case", "1", "", "active", "multi\nline", ""],  # 2: 正しい
            [999999, "", "", "Case", "1", "", "active", "", ""],  # 3
            [p2, "OI-1", "", "Case", "1", "", "active", "", ""],  # 4
            ["", "", "", "Case", "1", "", "active", "", ""],  # 5
            [p2, "", "", "", "1", "", "active", "", ""],  # 6
            [p2, "", "", "FLAG_SINGLE", "-1", "1.234", "gone", "", ""],  # 7
            ["", "", "", "", "", "", "", "", ""],  # 8: 空の行
            [p2, "", "", "Case", "1", "", "active", "", ""],  # 9: 2 行目と重複
            [p1, "", "", "Sealed box", "2", "", "active", "", ""],  # 10: 引当済み 3 より小さい
            [p2, "", "", "PSA10", "2147483648", "", "active", "x" * 5001, ""],  # 11
        ])
        preview = (await _preview(env, raw)).json()
        assert [(e["row"], e["code"]) for e in preview["errors"]] == [
            (3, "product_not_found"),
            (4, "product_mismatch"),
            (5, "product_required"),
            (6, "condition_required"),
            (7, "condition_unknown"),
            (7, "qty_invalid"),
            (7, "price_invalid"),
            (7, "status_invalid"),
            (9, "duplicate_row"),
            (10, "qty_below_reserved"),
            (11, "qty_invalid"),
            (11, "text_too_long"),
        ]
        assert all(len(e["value"]) <= 50 for e in preview["errors"])
        response = await _commit(env, raw, preview["digest"])
        assert (response.status_code, response.json()["detail"]) == (422, "own_inventory_csv_has_errors")
        assert await env.rows() == before

        missing = (await _preview(env, _csv([["1"]], header=["product_id"]))).json()
        assert [e["code"] for e in missing["errors"]] == ["missing_columns"]
        many = _csv([[p1, "", "", "Case", "1", "", "active", "", ""]] * 5001)
        assert [e["code"] for e in (await _preview(env, many)).json()["errors"]] == ["too_many_rows"]

        for name, body, status_code, detail in (
            ("own.txt", raw, 422, "own_inventory_csv_not_csv"),
            ("own.csv", b"", 422, "own_inventory_csv_empty"),
            ("own.csv", b"a" * (2 * 1024 * 1024 + 1), 413, "own_inventory_csv_too_large"),
            ("own.csv", "状態".encode("cp932"), 422, "own_inventory_csv_not_utf8"),
        ):
            bad = await env.client.post(f"{_URL}/import/preview", files=_file(body, name))
            assert (bad.status_code, bad.json()["detail"]) == (status_code, detail)


# (8)
async def test_csv_import_replaces_qty_and_keeps_absent_rows():
    async with _env() as env:
        kept = (await _create(env, code="OI-2", condition="Case", physical_qty=7)).json()
        target = (await _create(env, physical_qty=5)).json()
        raw = _csv([
            [env.products["OI-1"], "", "", "Sealed box", "1,200", "1,000.5", "inactive", "memo", ""],
            ["", "OI-3", "", "PSA10", "2", "", "active", "", ""],
        ])
        preview = (await _preview(env, raw)).json()
        assert (preview["inserts"], preview["updates"], preview["unchanged"], preview["errors"]) == (1, 1, 0, [])
        assert len(await env.rows()) == 2  # 下見は何も書かない
        committed = await _commit(env, raw, preview["digest"])
        assert committed.json() == {"inserted": 1, "updated": 1, "unchanged": 0}

        listed = {r["id"]: r for r in (await env.client.get(_URL)).json()}
        assert len(listed) == 3
        assert listed[kept["id"]]["physical_qty"] == 7
        assert listed[target["id"]]["physical_qty"] == 1200
        assert listed[target["id"]]["unit_price"] == "1000.50"
        audit = await env.sql(
            f"SELECT action, old_data, new_data FROM tenant_{_A}.audit_logs "
            "WHERE table_name = 'own_inventory' AND action = 'update'"
        )
        assert len(audit) == 1 and audit[0][1] and audit[0][2]


# (9)
async def test_csv_commit_with_other_digest_is_409():
    async with _env() as env:
        raw = _csv([[env.products["OI-1"], "", "", "Case", "1", "", "active", "", ""]])
        digest = (await _preview(env, raw)).json()["digest"]
        changed = raw.replace(b"active", b"inactive")
        response = await _commit(env, changed, digest)
        assert (response.status_code, response.json()["detail"]) == (409, "own_inventory_csv_changed")
        assert await env.rows() == []


# (10)
async def test_other_tenant_rows_are_invisible():
    async with _env() as env:
        env.as_tenant(_B)
        theirs = await _create(env, code="OI-2", condition="Case", note_ja="B の在庫")
        assert theirs.status_code == 201, theirs.text
        # 部屋ごとの連番なので、id が同じなら「自分の行」を指す。相手だけにある id を作る
        second = (await _create(env, code="OI-3", condition="Case")).json()
        env.as_tenant(_A)
        mine = (await _create(env)).json()
        before = await env.rows(_B)
        env.as_tenant(_A)
        url = f"{_URL}/{second['id']}"

        assert [r["id"] for r in (await env.client.get(_URL)).json()] == [mine["id"]]
        exported = _records((await env.client.get(f"{_URL}/export")).content)
        assert [r["product_code"] for r in exported] == ["OI-1"]
        assert (await env.client.get(url)).status_code == 404
        assert (await env.client.patch(url, json={"physical_qty": 1, "expected_physical_qty": 5})).status_code == 404
        assert (await env.client.delete(url)).status_code == 404
        assert await env.rows(_B) == before


# (11)
async def test_import_needs_both_create_and_update():
    async with _env() as env:
        raw = _csv([[env.products["OI-1"], "", "", "Case", "1", "", "active", "", ""]])
        digest = (await _preview(env, raw)).json()["digest"]
        for perms in ({"products.view", "products.create"}, {"products.view", "products.update"}):
            env.as_tenant(_A, perms)
            assert (await _preview(env, raw)).status_code == 403
            assert (await _commit(env, raw, digest)).status_code == 403
        env.as_tenant(_A, {"products.view"})
        assert (await _create(env)).status_code == 403
        assert (await env.client.delete(f"{_URL}/1")).status_code == 403
        assert await env.rows() == []


# (12)
async def test_search_treats_percent_and_underscore_as_text():
    async with _env() as env:
        for code, condition in (("OI-1", "Sealed box"), ("OI-3", "Case"), ("OI-4", "PSA10")):
            assert (await _create(env, code=code, condition=condition)).status_code == 201

        async def found(term: str) -> list[str]:
            response = await env.client.get(_URL, params={"search": term})
            assert response.status_code == 200, response.text
            return [r["product_code"] for r in response.json()]

        assert await found("%") == ["OI-3"]
        assert await found("_") == ["OI-3"]
        assert await found("\\") == []
        assert await found("テスト") == ["OI-1"]
        assert await found("alpha") == ["OI-1"]
        assert await found("oi-4") == ["OI-4"]
        assert await found("psa") == ["OI-4"]
        assert await found("100") == ["OI-4", "OI-3"]  # id の大きい順


# (13)
async def test_create_rejects_product_invisible_to_the_tenant():
    async with _env() as env:
        env.products["OI-B"] = (
            await env.sql(
                "INSERT INTO public.products (product_code, name, tenant_id) "
                "VALUES ('OI-B', 'B だけの商品', :t) RETURNING id",
                {"t": _B},
            )
        )[0][0]

        env.as_tenant(_A)
        hidden = await _create(env, code="OI-B")
        assert (hidden.status_code, hidden.json()["detail"]) == (404, "not_found:product")
        missing = await env.client.post(_URL, json={"product_id": 999999, "condition": "Case"})
        assert (missing.status_code, missing.json()["detail"]) == (404, "not_found:product")
        assert await env.rows(_A) == []

        env.as_tenant(_B)
        own = await _create(env, code="OI-B")
        assert own.status_code == 201, own.text


async def _stock(env: Env) -> list:
    return await env.sql(f"SELECT physical_qty, reserved_qty FROM tenant_{_A}.own_inventory")


# (14)
async def test_concurrent_reserve_and_edit_keep_reserved_within_stock():
    async with _env() as env:
        url = f"{_URL}/{(await _create(env)).json()['id']}"
        reserved, edited = await asyncio.gather(
            env.client.post(f"{url}/reserve", json={"qty": 4}),
            env.client.patch(url, json={"physical_qty": 3, "expected_physical_qty": 5}),
        )
        # どちらが先でも、後の方が断られる
        assert (reserved.status_code, edited.status_code) in ((204, 422), (422, 200))
        stock = await _stock(env)
        assert stock == ([(5, 4)] if reserved.status_code == 204 else [(3, 0)])
        assert all(reserved_qty <= physical for physical, reserved_qty in stock)


# (15)
async def test_concurrent_reserve_and_delete_never_drop_a_reservation():
    async with _env() as env:
        url = f"{_URL}/{(await _create(env)).json()['id']}"
        reserved, deleted = await asyncio.gather(
            env.client.post(f"{url}/reserve", json={"qty": 4}),
            env.client.delete(url),
        )
        assert (reserved.status_code, deleted.status_code) in ((204, 409), (422, 204))
        assert await _stock(env) == ([(5, 4)] if reserved.status_code == 204 else [])


# (16)
async def test_csv_commit_rejects_reservation_made_after_preview():
    async with _env() as env:
        row = (await _create(env)).json()
        raw = _csv([[env.products["OI-1"], "", "", "Sealed box", "2", "", "active", "", ""]])
        preview = (await _preview(env, raw)).json()
        assert (preview["errors"], preview["updates"]) == ([], 1)

        assert (await env.client.post(f"{_URL}/{row['id']}/reserve", json={"qty": 4})).status_code == 204
        before = await env.rows()
        response = await _commit(env, raw, preview["digest"])
        assert (response.status_code, response.json()["detail"]) == (422, "own_inventory_csv_has_errors")
        assert await env.rows() == before


# (17)
async def test_csv_commit_failing_midway_leaves_no_csv_row():
    async with _env() as env:
        first, second = env.products["OI-1"], env.products["OI-2"]
        raw = _csv([
            [first, "", "", "Case", "1", "", "active", "", ""],
            [second, "", "", "Case", "1", "", "active", "", ""],
        ])
        digest = (await _preview(env, raw)).json()["digest"]
        real_build_plan = svc.build_plan

        async def build_then_collide(*args, **kwargs):
            plan = await real_build_plan(*args, **kwargs)
            assert [new["product_id"] for new in plan.inserts] == [first, second]
            # 判定の後に、2行目と同じ組の行がほかから入る
            await env.sql(
                f"INSERT INTO tenant_{_A}.own_inventory (tenant_id, product_id, condition, physical_qty) "
                "VALUES (:t, :p, 'Case', 9)",
                {"t": _A, "p": second},
            )
            return plan

        with patch.object(svc, "build_plan", build_then_collide):
            response = await _commit(env, raw, digest)
        assert (response.status_code, response.json()["detail"]) == (409, "duplicate:own_inventory")
        left = await env.sql(f"SELECT product_id, physical_qty FROM tenant_{_A}.own_inventory")
        assert left == [(second, 9)]
        audit = await env.sql(f"SELECT count(*) FROM tenant_{_A}.audit_logs WHERE table_name = 'own_inventory'")
        assert audit == [(0,)]


# (18)
async def test_concurrent_csv_commits_in_reverse_order_do_not_fail():
    async with _env() as env:
        ids = [env.products["OI-1"], env.products["OI-2"]]
        lines = [[pid, "", "", "Case", "1", "", "active", "", ""] for pid in ids]
        files = [_csv(lines), _csv(lines[::-1])]
        digests = [(await _preview(env, raw)).json()["digest"] for raw in files]
        real_build_plan = svc.build_plan
        both_planned = asyncio.Barrier(2)

        async def build_then_wait(*args, **kwargs):
            plan = await real_build_plan(*args, **kwargs)
            await asyncio.wait_for(both_planned.wait(), 30)  # 両方が「追加2行」と判定してから書き始める
            return plan

        with patch.object(svc, "build_plan", build_then_wait):
            responses = await asyncio.gather(*(_commit(env, raw, d) for raw, d in zip(files, digests)))
        assert sorted(r.status_code for r in responses) == [200, 409], [r.text for r in responses]
        left = await env.sql(f"SELECT product_id, condition FROM tenant_{_A}.own_inventory ORDER BY product_id")
        assert left == [(pid, "Case") for pid in sorted(ids)]


async def _create_and_ship_three(env: Env) -> str:
    """在庫10で作り、3個を引当して発送する（開いた画面は10のまま、実際は7）。"""
    url = f"{_URL}/{(await _create(env, physical_qty=10)).json()['id']}"
    assert (await env.client.post(f"{url}/reserve", json={"qty": 3})).status_code == 204
    assert (await env.client.post(f"{url}/ship", json={"qty": 3})).status_code == 204
    return url


async def _update_audits(env: Env) -> list:
    return await env.sql(
        f"SELECT new_data FROM tenant_{_A}.audit_logs "
        "WHERE table_name = 'own_inventory' AND action = 'update' ORDER BY id"
    )


# (19)
async def test_stale_qty_edit_is_409_and_writes_nothing():
    async with _env() as env:
        url = await _create_and_ship_three(env)
        before = await _update_audits(env)
        stale = await env.client.patch(url, json={"physical_qty": 12, "expected_physical_qty": 10})
        assert (stale.status_code, stale.json().get("detail")) == (409, "own_inventory_qty_changed")
        assert await _stock(env) == [(7, 0)]
        assert await _update_audits(env) == before

        fresh = await env.client.patch(url, json={"physical_qty": 12, "expected_physical_qty": 7})
        assert fresh.status_code == 200, fresh.text
        assert fresh.json()["physical_qty"] == 12
        audits = await _update_audits(env)
        assert len(audits) == len(before) + 1
        assert "expected_physical_qty" not in str(audits[-1][0])


# (20)
async def test_price_only_edit_after_shipping_keeps_the_shipped_qty():
    async with _env() as env:
        url = await _create_and_ship_three(env)
        priced = await env.client.patch(url, json={"unit_price": "100"})
        assert priced.status_code == 200, priced.text
        assert await _stock(env) == [(7, 0)]


# (21)
async def test_qty_edit_requires_expected_qty():
    async with _env() as env:
        url = f"{_URL}/{(await _create(env)).json()['id']}"
        for body in ({"physical_qty": 8}, {"physical_qty": 8, "expected_physical_qty": None}):
            assert (await env.client.patch(url, json=body)).status_code == 422, body
        assert await _stock(env) == [(5, 0)]
        alone = await env.client.patch(url, json={"expected_physical_qty": 5})
        assert (alone.status_code, alone.json()["detail"]) == (400, "no_fields_to_update")


# (22)
async def test_concurrent_ship_and_stale_edit_never_lose_the_shipment():
    async with _env() as env:
        url = f"{_URL}/{(await _create(env)).json()['id']}"
        assert (await env.client.post(f"{url}/reserve", json={"qty": 2})).status_code == 204
        shipped, edited = await asyncio.gather(
            env.client.post(f"{url}/ship", json={"qty": 2}),
            env.client.patch(url, json={"physical_qty": 8, "expected_physical_qty": 5}),
        )
        outcome = (shipped.status_code, edited.status_code, await _stock(env))
        assert outcome in ((204, 409, [(3, 0)]), (204, 200, [(6, 0)])), outcome


# (23)
async def test_stale_qty_is_reported_before_the_reservation_check():
    async with _env() as env:
        url = f"{_URL}/{(await _create(env)).json()['id']}"
        assert (await env.client.post(f"{url}/reserve", json={"qty": 4})).status_code == 204
        response = await env.client.patch(url, json={"physical_qty": 3, "expected_physical_qty": 6})
        assert (response.status_code, response.json().get("detail")) == (409, "own_inventory_qty_changed")
        assert await _stock(env) == [(5, 4)]


# ── 単位とセットの数（inventory-collapse-same-item 便1・card-bin1 §3-5）──────────


async def _shape(env: Env, schema: str) -> tuple:
    """(索引の列数, 仮の名前の索引の数, 単位とセットの列の数)"""
    keys = await env.sql(
        "SELECT i.indnatts FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
        "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = :s AND c.relname = :i",
        {"s": schema, "i": _INDEX},
    )
    temporary = await env.sql(
        "SELECT count(*) FROM pg_indexes WHERE schemaname = :s AND indexname LIKE '%\\_tmp'", {"s": schema}
    )
    columns = await env.sql(
        "SELECT count(*) FROM information_schema.columns WHERE table_schema = :s "
        "AND table_name = 'own_inventory' AND column_name IN ('unit', 'bundle_size')",
        {"s": schema},
    )
    return (keys[0][0] if keys else None, temporary[0][0], columns[0][0])


# 便1 (1)
async def test_unit_bundle_migration_runs_twice_and_survives_the_old_migration():
    async with _env() as env:
        schema = f"tenant_{_A}"
        assert await _shape(env, schema) == (5, 0, 2)  # tenant.py の定義
        await env.sql(f"CREATE SCHEMA tenant_{_NO_TABLE}")
        await _apply_migration(env.admin, _UNIT_DOWN)  # 本番の今の形にする
        assert await _shape(env, schema) == (3, 0, 0)
        await _apply_migration(env.admin, _UNIT_MIGRATION)
        await _apply_migration(env.admin, _UNIT_MIGRATION)
        assert await _shape(env, schema) == (5, 0, 2)
        await _apply_migration(env.admin, _MIGRATION)  # 全件流し直しの再現
        assert await _shape(env, schema) == (5, 0, 2)
        assert await _index_defs(env, f"tenant_{_NO_TABLE}") == []


# 便1 (2)
async def test_different_unit_or_bundle_is_a_separate_row():
    async with _env() as env:
        for extra in ({}, {"unit": "Box"}, {"unit": "Case"}, {"bundle_size": 3}, {"unit": "Box", "bundle_size": 3}):
            response = await _create(env, **extra)
            assert response.status_code == 201, response.text
            assert response.json()["unit"] == extra.get("unit")
            assert response.json()["bundle_size"] == extra.get("bundle_size")
        assert len(await env.rows()) == 5


# 便1 (3)
async def test_same_five_keys_is_409_including_nulls():
    async with _env() as env:
        for extra in ({}, {"unit": "Box", "bundle_size": 3}):
            assert (await _create(env, **extra)).status_code == 201
            again = await _create(env, **extra)
            assert (again.status_code, again.json()["detail"]) == (409, "duplicate:own_inventory")
        assert len(await env.rows()) == 2


# 便1 (4)
async def test_unknown_unit_and_small_bundle_are_rejected():
    async with _env() as env:
        for unit in ("no such", "Old unit", "Only B"):
            response = await _create(env, unit=unit)
            assert (response.status_code, response.json()["detail"]) == (422, "own_inventory_unit_unknown")
        for size in (1, 0):
            assert (await _create(env, bundle_size=size)).status_code == 422
        assert await env.rows() == []

        row = (await _create(env)).json()
        patched = await env.client.patch(f"{_URL}/{row['id']}", json={"unit": "Old unit"})
        assert (patched.status_code, patched.json()["detail"]) == (422, "own_inventory_unit_unknown")
        assert (await env.client.patch(f"{_URL}/{row['id']}", json={"bundle_size": 1})).status_code == 422

        p2 = env.products["OI-2"]
        raw = _csv(
            [
                [p2, "", "", "Case", "no such", "", "1", "", "active", "", ""],
                [p2, "", "", "Case", "", "1", "1", "", "active", "", ""],
                [p2, "", "", "Case", "", "x", "1", "", "active", "", ""],
            ],
            header=_UNIT_HEADER,
        )
        errors = (await _preview(env, raw)).json()["errors"]
        assert [(e["row"], e["code"]) for e in errors] == [
            (2, "unit_unknown"),
            (3, "bundle_size_invalid"),
            (4, "bundle_size_invalid"),
        ]


# 便1 (5)
async def test_unit_bundle_down_migration_stops_with_values_and_restores_the_old_shape():
    from asyncpg.exceptions import RaiseError

    async with _env() as env:
        schema = f"tenant_{_A}"
        assert (await _create(env, unit="Box")).status_code == 201
        with pytest.raises(RaiseError):
            await _apply_migration(env.admin, _UNIT_DOWN)
        assert await _shape(env, schema) == (5, 0, 2)
        await env.sql(f"UPDATE {schema}.own_inventory SET unit = NULL")
        await _apply_migration(env.admin, _UNIT_DOWN)
        await _apply_migration(env.admin, _UNIT_DOWN)
        assert await _shape(env, schema) == (3, 0, 0)
        await _apply_migration(env.admin, _UNIT_MIGRATION)
        assert await _shape(env, schema) == (5, 0, 2)


# 便1 (6)
async def test_csv_round_trip_with_units_leaves_rows_unchanged():
    async with _env() as env:
        for extra in ({}, {"unit": "Box"}, {"unit": "Box", "bundle_size": 3}, {"bundle_size": 2}):
            assert (await _create(env, **extra)).status_code == 201
        before = await env.rows()
        exported = (await env.client.get(f"{_URL}/export")).content
        assert [(r["unit"], r["bundle_size"]) for r in _records(exported)] == [
            ("", ""), ("Box", ""), ("Box", "3"), ("", "2"),
        ]
        preview = (await _preview(env, exported)).json()
        assert preview["errors"] == []
        assert (preview["unchanged"], preview["inserts"], preview["updates"]) == (4, 0, 0)
        committed = await _commit(env, exported, preview["digest"])
        assert committed.json() == {"inserted": 0, "updated": 0, "unchanged": 4}
        assert await env.rows() == before


# 便1 (7)
async def test_old_csv_without_unit_columns():
    async with _env() as env:
        target = (await _create(env, unit="Box", bundle_size=3)).json()
        p1, p2 = env.products["OI-1"], env.products["OI-2"]
        raw = _csv([
            [p1, "", "", "Sealed box", "9", "", "active", "", ""],
            [p2, "", "", "Case", "1", "", "active", "", ""],
        ])
        preview = (await _preview(env, raw)).json()
        assert (preview["errors"], preview["inserts"], preview["updates"]) == ([], 1, 1)
        assert (await _commit(env, raw, preview["digest"])).status_code == 200
        listed = {r["product_id"]: r for r in (await env.client.get(_URL)).json()}
        assert (listed[p1]["id"], listed[p1]["physical_qty"]) == (target["id"], 9)
        assert (listed[p1]["unit"], listed[p1]["bundle_size"]) == ("Box", 3)
        assert (listed[p2]["unit"], listed[p2]["bundle_size"]) == (None, None)

        assert (await _create(env)).status_code == 201  # 同じ商品・状態の行が2件になる
        before = await env.rows()
        blocked = (await _preview(env, raw)).json()
        assert [(e["row"], e["code"]) for e in blocked["errors"]] == [(2, "unit_column_required")]
        assert (await _commit(env, raw, blocked["digest"])).status_code == 422
        assert await env.rows() == before


# 便1 (8)
async def test_csv_rows_that_differ_only_by_unit_become_separate_rows():
    async with _env() as env:
        p1 = env.products["OI-1"]
        raw = _csv(
            [
                [p1, "", "", "Case", "Box", "", "1", "", "active", "", ""],
                [p1, "", "", "Case", "Case", "", "2", "", "active", "", ""],
            ],
            header=_UNIT_HEADER,
        )
        preview = (await _preview(env, raw)).json()
        assert (preview["errors"], preview["inserts"]) == ([], 2)
        assert (await _commit(env, raw, preview["digest"])).status_code == 200
        assert sorted(r["unit"] for r in (await env.client.get(_URL)).json()) == ["Box", "Case"]

        # 名簿から外れた単位でも、既存の行にある値なら取り込める
        await env.sql("UPDATE public.line_units SET is_active = FALSE WHERE canonical = 'Case'")
        again = (await _preview(env, raw)).json()
        assert (again["errors"], again["unchanged"]) == ([], 2)


# 便1 (9)
async def test_reserve_release_ship_work_on_a_row_with_unit_and_bundle():
    async with _env() as env:
        url = f"{_URL}/{(await _create(env, unit='Box', bundle_size=3)).json()['id']}"
        assert (await env.client.post(f"{url}/reserve", json={"qty": 3})).status_code == 204
        assert (await env.client.post(f"{url}/release", json={"qty": 1})).status_code == 204
        assert (await env.client.post(f"{url}/ship", json={"qty": 2})).status_code == 204
        assert await _stock(env) == [(3, 0)]


# 便1 (10)
async def test_unit_options_hide_inactive_and_other_tenants_and_merge_names():
    async with _env() as env:
        options = await env.client.get(f"{_URL}/unit-options")
        assert options.json() == [
            {"value": "Box", "label": "A社の箱"},
            {"value": "Case", "label": "Case"},
        ]
        env.as_tenant(_B)
        assert (await env.client.get(f"{_URL}/unit-options")).json() == [
            {"value": "Box", "label": "共用の箱"},
            {"value": "Case", "label": "Case"},
            {"value": "Only B", "label": "Bだけ"},
        ]


# 便1 (11)
async def test_blank_unit_is_saved_as_null():
    async with _env() as env:
        first = await _create(env, unit="")
        assert first.status_code == 201, first.text
        assert first.json()["unit"] is None
        again = await _create(env, unit="   ")
        assert (again.status_code, again.json()["detail"]) == (409, "duplicate:own_inventory")


# 便1 (12)
async def test_patch_changes_and_clears_unit_and_bundle():
    async with _env() as env:
        url = f"{_URL}/{(await _create(env)).json()['id']}"
        changed = await env.client.patch(url, json={"unit": "Box", "bundle_size": 3})
        assert changed.status_code == 200, changed.text
        assert (changed.json()["unit"], changed.json()["bundle_size"]) == ("Box", 3)
        cleared = await env.client.patch(url, json={"unit": None, "bundle_size": None})
        assert cleared.status_code == 200, cleared.text
        assert (cleared.json()["unit"], cleared.json()["bundle_size"]) == (None, None)


# 便1 (13)
async def test_csv_mixed_empty_and_value_keys_do_not_fail():
    async with _env() as env:
        p1 = env.products["OI-1"]
        raw = _csv(
            [
                [p1, "", "", "Case", "Box", "3", "1", "", "active", "", ""],
                [p1, "", "", "Case", "", "", "1", "", "active", "", ""],
                [p1, "", "", "Case", "Box", "", "1", "", "active", "", ""],
                [p1, "", "", "Case", "", "3", "1", "", "active", "", ""],
            ],
            header=_UNIT_HEADER,
        )
        preview = await _preview(env, raw)
        assert preview.status_code == 200, preview.text
        assert (preview.json()["errors"], preview.json()["inserts"]) == ([], 4)
        committed = await _commit(env, raw, preview.json()["digest"])
        assert committed.status_code == 200, committed.text
        assert len(await env.rows()) == 4
