# ruff: noqa: F811
"""在庫表に自社在庫を混ぜる（own-inventory-in-list 便1）の PostgreSQL 試験。値はすべて架空。

会社の部屋 tenant_961 に own_inventory を tenant.py の定義で作り、仕入元の行は LINE 解析の使い捨て DB に作る。
受け口は本物の DB に対して HTTP で呼ぶ。使い捨て DB は試験ごとに作って消す。
"""
from __future__ import annotations

import asyncio
import os
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import Depends
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_tenant, get_current_user, set_tenant_context, set_tenant_context_sync
from app.database import get_db
from app.services import tcg_distribution_svc as distribution
from app.services import tenant as tenant_svc
from app.services.inventory_sources import own_inventory_rows_select
from tests.rls_bootstrap import _apply_migration, bootstrap_tenant_schema
from tests.test_inventory_distribution_rows_pg import _add_job, _add_row, _set_supplier
from tests.test_inventory_distribution_rows_pg import ids as ids  # noqa: F401  fixture
from tests.test_line_analysis_v102_pg import v102 as v102  # noqa: F401  fixture
from tests.test_tcg_work_matching_integration import pg as pg  # noqa: F401  fixture

pytestmark = pytest.mark.skipif(os.getenv("GITHUB_ACTIONS") != "true", reason="Disposable CI PostgreSQL service required")

_ROOT = Path(__file__).resolve().parents[2]
_TID = 961
_OTHER = 962
_MIGRATION = "20261225_150000_add_own_inventory_source_kind.sql"
_CONSTRAINT = "chk_own_inventory_source_kind"
_FILTERS = dict.fromkeys(("q", "work_code", "category", "offer_type", "hide_supplier_ids", "hide_categories", "condition",
                          "condition_in", "unit_in", "offer_type_in", "qty_min", "qty_max", "price_min", "price_max"))


def _own_statements(schema: str) -> list[str]:
    """tenant.py の定義から own_inventory の表・索引・説明の文だけを取り出す。"""
    statements = tenant_svc.split_sql_preserving_do_blocks(tenant_svc.get_tenant_tables_sql(schema, _TID))
    found = [s for s in statements if re.search(rf"(TABLE IF NOT EXISTS|ON|ON TABLE|ON COLUMN)\s+{schema}\.own_inventory", s)]
    assert len(found) == 5, [s[:80] for s in found]
    return found


@pytest.fixture
def mixed(pg, ids):  # noqa: F811
    """LINE 解析の使い捨て DB に、会社の部屋 tenant_961 と own_inventory を足す。"""
    with pg[0].cursor() as cur:
        cur.execute(f"CREATE SCHEMA tenant_{_TID}")
        for statement in _own_statements(f"tenant_{_TID}"):
            cur.execute(statement)
        cur.execute("UPDATE public.products SET release_date = '2026-01-01' WHERE id = %s", (ids.p1,))
        cur.execute("UPDATE public.products SET release_date = '2026-03-01' WHERE id = %s", (ids.p2,))
    return SimpleNamespace(pg=pg, ids=ids)


def _own(env, product_id: int, *, condition: str = "Sealed box", physical: int = 10, reserved: int = 0,
         price: int | None = 1000, status: str = "active", tenant_id: int = _TID,
         unit: str | None = None, bundle_size: int | None = None, updated_at: str | None = None) -> int:
    with env.pg[0].cursor() as cur:
        cur.execute(
            f"""INSERT INTO tenant_{_TID}.own_inventory
                (tenant_id, product_id, physical_qty, reserved_qty, unit_price, condition, status,
                 unit, bundle_size, updated_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,COALESCE(%s::timestamptz, now())) RETURNING id""",
            (tenant_id, product_id, physical, reserved, price, condition, status, unit, bundle_size, updated_at),
        )
        return cur.fetchone()[0]


def _feed(env, product_id: int, *, supplier: str = "甲提供者", price: int = 1000, note: str | None = None,
          condition: str = "Sealed box", basis: str | None = None, hours_ago: float = 1) -> int:
    job = _add_job(env.pg, hours_ago)
    supplier_id = _set_supplier(env.pg, job, supplier)
    _add_row(env.pg, job, product_id, env.ids.box if condition == "Sealed box" else env.ids.case,
             canonical=condition, unit="Box", price=price, note=note, basis=basis)
    return supplier_id


@asynccontextmanager
async def _client(env, *, settings: dict):
    from app.main import app
    from app.routers import inventory_offers as io

    engine = create_async_engine(env.pg[2])
    sessions = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _db():
        async with sessions() as session:
            yield session

    async def _tenant(db: AsyncSession = Depends(get_db)):
        await set_tenant_context(db, _TID)
        return _TID

    async def _user():
        return SimpleNamespace(id=999, tenant_id=_TID)

    saved = dict(app.dependency_overrides)
    app.dependency_overrides.update({get_db: _db, get_current_tenant: _tenant, get_current_user: _user})
    try:
        with patch("app.auth.dependencies.load_user_permissions", AsyncMock(return_value={"products.view"})), \
                patch.object(io, "load_distribution_settings", AsyncMock(return_value=settings)):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                yield client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)
        await engine.dispose()


def _get(env, *, settings: dict | None = None, **params) -> dict:
    async def _run():
        async with _client(env, settings={"max_age_hours": "48"} if settings is None else settings) as client:
            res = await client.get("/api/v1/inventory", params={"fresh_only": "false", **params})
        assert res.status_code == 200, res.text
        return res.json()

    return asyncio.run(_run())


def _updated_at(env, own_id: int) -> datetime:
    with env.pg[0].cursor() as cur:
        cur.execute(f"SELECT updated_at FROM tenant_{_TID}.own_inventory WHERE id = %s", (own_id,))
        return cur.fetchone()[0]


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _own_ids(body: dict) -> list[str]:
    return [r["id"] for r in body["items"] if r["source_kind"] == "A_own"]


# (a)
def test_a_only_sellable_own_rows_appear_with_available_quantity(mixed):
    ids_ = mixed.ids
    shown = _own(mixed, ids_.p1, physical=10, reserved=3)
    _own(mixed, ids_.p1, condition="Case", status="inactive")
    _own(mixed, ids_.p2, status="sold_out")
    _own(mixed, ids_.p2, condition="Case", physical=4, reserved=4)
    body = _get(mixed)
    assert body["total"] == 1
    (row,) = body["items"]
    assert (row["id"], row["quantity"], row["source_kind"]) == (f"own-{shown}", 7, "A_own")
    assert (row["own_inventory_id"], row["supplier_id"]) == (shown, None)
    assert _time(row["offered_at"]) == _time(row["posted_at"]) == _updated_at(mixed, shown)
    assert row["offer_type"] == "in_stock" and row["unit"] is None and row["extraction_item_ids"] == []
    assert body["suppliers"] == []  # 自社は仕入元の候補に入れない
    assert body["categories"] == ["C_A"] and body["conditions"] == ["Sealed box"]  # 分類と状態の候補には入る


# (b)
def test_b_supplier_filters_keep_parentheses(mixed):
    own = f"own-{_own(mixed, mixed.ids.p1)}"
    s1 = _feed(mixed, mixed.ids.p1, supplier="甲提供者")
    s2 = _feed(mixed, mixed.ids.p2, supplier="乙提供者")

    body = _get(mixed, supplier_ids="own")
    assert [r["id"] for r in body["items"]] == [own]
    body = _get(mixed, supplier_ids=f"own,{s1}")
    assert sorted(r["supplier_id"] or 0 for r in body["items"]) == [0, s1]
    body = _get(mixed, supplier_ids=str(s1))
    assert [r["supplier_id"] for r in body["items"]] == [s1] and _own_ids(body) == []
    body = _get(mixed, hide_supplier_ids=f"{s1},{s2}")
    assert [r["id"] for r in body["items"]] == [own]
    assert sorted(f["id"] for f in _get(mixed)["suppliers"]) == sorted([s1, s2])

    # どの行にも当たらない分類を重ねると0件（OR の囲み忘れを見つける）
    for params in ({"supplier_ids": "own"}, {"supplier_ids": f"own,{s1}"}, {"hide_supplier_ids": str(s1)}):
        body = _get(mixed, category="なし", **params)
        assert (body["total"], body["items"]) == (0, []), params


# (c)
def test_c_other_tenants_rows_do_not_appear_even_without_rls(mixed):
    mine = _own(mixed, mixed.ids.p1)
    _own(mixed, mixed.ids.p2, tenant_id=_OTHER)
    body = _get(mixed)  # superuser の接続なので RLS は効かない
    assert body["total"] == 1 and [r["id"] for r in body["items"]] == [f"own-{mine}"]


# (d)
def _view(env, *, merge: bool, own_select: str | None, sort: str, order: str):
    from app.routers import inventory_offers as io

    age_condition, age_params = distribution._age_window(48)
    head, final = distribution.distribution_rows_parts(
        include_flag_single=False, age_condition=age_condition, merge_same_post=merge)
    conditions, params = io._build_view_filters(**_FILTERS, own_enabled=own_select is not None)
    assert conditions == []
    sql = io._build_inventory_view_sql(
        head=head, final_main=final, merge=merge, where="", sort_col=io._SORT_COLUMNS[sort], order_dir=order,
        expiry=True, own_select=own_select)
    params = {**params, **age_params, "expiry_hours": 48, "limit": 50, "offset": 0}
    if own_select is not None:
        params["own_tenant_id"] = _TID
    total, expiry, pages, facets = None, None, [], set()
    skip = {"sort_ord", "cond_block", "source_kind", "own_inventory_id", "bundle_size"}
    with Session(env.pg[1]) as session:
        set_tenant_context_sync(session, _TID)
        for r in session.execute(text(sql), params).mappings().all():
            r = dict(r)
            if r["__kind"] == "total":
                total, expiry = int(r["__total"]), r["__expiry_s"]
            elif r["__kind"] == "page":
                pages.append((r["__ord"], {k: v for k, v in r.items() if not k.startswith("__") and k not in skip}))
            else:
                facets.add((r["__f_supplier_id"], r["__f_provider"], r["__f_category"], r["__f_condition"], r["__f_unit"]))
    return total, int(expiry), [p for _, p in sorted(pages, key=lambda t: t[0])], facets


@pytest.mark.parametrize("merge", [True, False])
def test_d_without_own_rows_the_list_is_the_same_as_before(mixed, merge):
    p1, p2, box, case = mixed.ids.p1, mixed.ids.p2, mixed.ids.box, mixed.ids.case
    job1, job2 = _add_job(mixed.pg, 1), _add_job(mixed.pg, 3)
    _set_supplier(mixed.pg, job1, "甲提供者")
    _add_row(mixed.pg, job1, p1, box, note="X", basis="R2:甲", price=1000, qty=3)  # この2件はまとまる
    _add_row(mixed.pg, job1, p1, box, note="X", basis="R2:乙", price=900, qty=2)
    _add_row(mixed.pg, job1, p1, case, canonical="Case", price=5000)
    _add_row(mixed.pg, job2, p2, box, price=800, qty=1)
    _add_row(mixed.pg, job2, p2, case, canonical="Case", price=7000, qty=None)
    _add_row(mixed.pg, job2, p1, box, note="Y", price=950, qty=9)

    for sort, order in (("release_date", "DESC"), ("unit_price", "ASC")):
        before = _view(mixed, merge=merge, own_select=None, sort=sort, order=order)
        after = _view(mixed, merge=merge, own_select=own_inventory_rows_select(), sort=sort, order=order)
        assert before[0] == (5 if merge else 6)
        assert after[0] == before[0]
        assert [r["row_key"] for r in after[2]] == [r["row_key"] for r in before[2]]
        assert after[2] == before[2]
        assert after[3] == before[3]
        assert abs(after[1] - before[1]) <= 1


# (e)
def test_e_own_row_without_price_is_null_and_not_cheapest(mixed):
    own = f"own-{_own(mixed, mixed.ids.p1, price=None)}"
    _feed(mixed, mixed.ids.p1, price=100, note="a")
    _feed(mixed, mixed.ids.p1, price=200, note="b")
    body = _get(mixed)
    by_id = {r["id"]: r for r in body["items"]}
    assert by_id[own]["unit_price"] is None and by_id[own]["badge_cheapest"] is False
    cheapest = [r["unit_price"] for r in body["items"] if r["badge_cheapest"]]
    assert cheapest == [100]


# (f)
def test_f_distribution_off_shows_only_own_rows(mixed):
    own = f"own-{_own(mixed, mixed.ids.p1)}"
    _feed(mixed, mixed.ids.p1, hours_ago=0)
    for params in ({}, {"fresh_only": "true"}):
        body = _get(mixed, settings={}, **params)
        assert [r["id"] for r in body["items"]] == [own], params
        assert body["total"] == 1 and body["window_hours"] is None


# (g)
def test_g_fresh_only_keeps_own_rows_and_unit_filter_drops_them(mixed):
    own = f"own-{_own(mixed, mixed.ids.p1)}"
    _feed(mixed, mixed.ids.p2, hours_ago=30)  # 24時間より古いので fresh_only で消える
    body = _get(mixed, fresh_only="true")
    assert [r["id"] for r in body["items"]] == [own]
    body = _get(mixed, unit_in="Box")
    assert body["total"] == 1 and _own_ids(body) == []


# (h)
def test_h_own_row_leads_only_in_the_default_order(mixed):
    own = f"own-{_own(mixed, mixed.ids.p1, price=150)}"
    _feed(mixed, mixed.ids.p1, price=100, note="a")
    _feed(mixed, mixed.ids.p1, price=200, note="b")
    default = _get(mixed)["items"]
    assert default[0]["id"] == own
    by_price = _get(mixed, sort="unit_price", order="asc")["items"]
    assert [r["unit_price"] for r in by_price] == [100, 150, 200]
    assert by_price[1]["id"] == own


# (p)
def test_p_the_list_works_before_the_source_kind_column_exists(mixed):
    own = f"own-{_own(mixed, mixed.ids.p1)}"
    with mixed.pg[0].cursor() as cur:
        cur.execute(f"ALTER TABLE tenant_{_TID}.own_inventory DROP COLUMN source_kind")
    body = _get(mixed)
    assert [(r["id"], r["source_kind"]) for r in body["items"]] == [(own, "A_own")]


def _unit_label(env, *, name_ja: str, name_en: str, tenant_id: int | None, code: str, canonical: str = "OWNPACK") -> None:
    with env.pg[0].cursor() as cur:
        cur.execute(
            "INSERT INTO public.line_units(code,canonical,kubun,is_active,name_ja,name_en,tenant_id) "
            "VALUES (%s,%s,'箱系',false,%s,%s,%s)",
            (code, canonical, name_ja, name_en, tenant_id),
        )


def _name_product(env, product_id: int) -> None:
    with env.pg[0].cursor() as cur:
        cur.execute("UPDATE public.products SET name = '架空の商品', name_en = 'Fiction item' WHERE id = %s", (product_id,))


# 便2 L3: 自社の行の商品名にセット数と単位が付く
def test_own_title_has_set_count_and_unit(mixed):
    _name_product(mixed, mixed.ids.p1)
    _unit_label(mixed, name_ja="パック", name_en="Pack", tenant_id=None, code="UN-T-OWN1")
    with_set = f"own-{_own(mixed, mixed.ids.p1, unit='OWNPACK', bundle_size=3)}"
    single = f"own-{_own(mixed, mixed.ids.p1, unit='OWNPACK')}"
    by_id = {r["id"]: r for r in _get(mixed)["items"]}
    assert (by_id[with_set]["product_name"], by_id[with_set]["name_en"]) == ("架空の商品 3パックセット", "Fiction item 3 Pack Set")
    assert (by_id[single]["product_name"], by_id[single]["name_en"]) == ("架空の商品", "Fiction item")


# 便2 L4: 単位の呼び名は自分の会社の行が共用より先
def test_own_unit_label_prefers_the_company_row(mixed):
    _name_product(mixed, mixed.ids.p1)
    _unit_label(mixed, name_ja="他社の呼び名", name_en="Other", tenant_id=_OTHER, code="UN-T-OWN3")
    _unit_label(mixed, name_ja="共用の呼び名", name_en="Shared", tenant_id=None, code="UN-T-OWN1")
    _unit_label(mixed, name_ja="自社の呼び名", name_en="Mine", tenant_id=_TID, code="UN-T-OWN2")
    _own(mixed, mixed.ids.p1, unit="OWNPACK", bundle_size=2)
    body = _get(mixed)
    assert body["total"] == 1
    (row,) = body["items"]
    assert (row["product_name"], row["name_en"]) == ("架空の商品 2自社の呼び名セット", "Fiction item 2 Mine Set")


# 便2 L5: 自社の行の提供日は最後に直した日時。期限の秒数は仕入元の行だけで決まる
def test_own_offered_at_is_updated_at_and_does_not_move_the_expiry(mixed):
    own = _own(mixed, mixed.ids.p1, updated_at="2020-01-01 09:00:00+09")
    body = _get(mixed)
    assert body["next_expiry_in_seconds"] is None  # 仕入元の行が無ければ期限なし
    _feed(mixed, mixed.ids.p2, hours_ago=1)
    body = _get(mixed)
    assert 47 * 3600 - 120 <= body["next_expiry_in_seconds"] <= 47 * 3600
    row = next(r for r in body["items"] if r["id"] == f"own-{own}")
    assert _time(row["offered_at"]) == _time(row["posted_at"]) == _updated_at(mixed, own)
    _, expiry, rows, _ = _view(mixed, merge=False, own_select=own_inventory_rows_select(), sort="release_date", order="DESC")
    assert 47 * 3600 - 120 <= expiry <= 47 * 3600
    assert [r["posted_at"] for r in rows if r["row_key"] == f"own-{own}"] == ["2020-01-01 09:00:00"]


# 便2 L6: 1文の行の bundle_size は元の列と同じ
@pytest.mark.parametrize("merge", ["false", "true"])
def test_rows_carry_bundle_size_from_their_source(mixed, merge):
    job = _add_job(mixed.pg, 1)
    _set_supplier(mixed.pg, job, "甲提供者")
    bundled = _add_row(mixed.pg, job, mixed.ids.p1, mixed.ids.box, note="a")
    plain = _add_row(mixed.pg, job, mixed.ids.p1, mixed.ids.box, note="b")
    with mixed.pg[0].cursor() as cur:
        cur.execute(f"UPDATE {distribution.TCG_SCHEMA}.analysis_results SET bundle_size = 5 WHERE id = %s", (bundled,))
    own_bundled = f"own-{_own(mixed, mixed.ids.p1, bundle_size=4)}"
    own_plain = f"own-{_own(mixed, mixed.ids.p2)}"
    body = _get(mixed, merge_same_post=merge)
    assert {r["id"]: r["bundle_size"] for r in body["items"]} == {bundled: 5, plain: None, own_bundled: 4, own_plain: None}


# (j)
def test_j_paths_that_leave_the_company_do_not_read_own_stock():
    for path in ("app/routers/viewer.py", "app/tasks/viewer_inventory_cache.py", "app/services/tcg_distribution_svc.py"):
        assert "inventory_sources" not in (_ROOT / "backend" / path).read_text(encoding="utf-8"), path


# (i)
_ADMIN_URL = os.getenv("RLS_ADMIN_DATABASE_URL")

_COLUMN_SQL = text(
    "SELECT data_type, character_maximum_length, column_default, is_nullable FROM information_schema.columns "
    "WHERE table_schema = :s AND table_name = 'own_inventory' AND column_name = 'source_kind'")
_CONSTRAINT_SQL = text(
    "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
    "WHERE conrelid = CAST(:r AS regclass) AND conname = :n")
_COMMENT_SQL = text("SELECT obj_description(CAST(:r AS regclass), 'pg_class')")
_COLUMN_COMMENT_SQL = text(
    "SELECT col_description(attrelid, attnum) FROM pg_attribute "
    "WHERE attrelid = CAST(:r AS regclass) AND attname = 'source_kind'")


async def _shape(conn, schema: str) -> tuple:
    rel = f"{schema}.own_inventory"
    column = (await conn.execute(_COLUMN_SQL, {"s": schema})).one()
    constraint = (await conn.execute(_CONSTRAINT_SQL, {"r": rel, "n": _CONSTRAINT})).one()
    comments = (
        (await conn.execute(_COMMENT_SQL, {"r": rel})).scalar_one(),
        (await conn.execute(_COLUMN_COMMENT_SQL, {"r": rel})).scalar_one(),
    )
    return tuple(column), tuple(constraint), comments


def test_i_migration_is_repeatable_and_matches_the_new_tenant_definition():
    from sqlalchemy.engine import make_url

    async def _run():
        url = make_url(_ADMIN_URL)
        assert url.host in ("localhost", "127.0.0.1") and url.database == "jarvis_test_db"
        name = "own_src_" + uuid.uuid4().hex[:12]
        control = create_async_engine(url, isolation_level="AUTOCOMMIT")
        async with control.connect() as conn:
            await conn.execute(text(f'CREATE DATABASE "{name}"'))
        engine = create_async_engine(url.set(database=name))
        try:
            await bootstrap_tenant_schema(engine, _TID)
            await bootstrap_tenant_schema(engine, _OTHER)
            # 説明を付ける相手の2表は、本物の移行で作る（定義の写しを持たない）
            for filename in ("081_create_inventory.sql", "20260921_110000_pipeline_tables_public.sql"):
                await _apply_migration(engine, filename)
            async with engine.begin() as conn:
                fresh = await _shape(conn, f"tenant_{_TID}")  # 新しい会社の作り方だけで説明まで付く
                assert fresh[2][0].startswith("自社在庫（A在庫）の正本")
                # 片方は移行前の形に戻す（列が無い会社の部屋）
                await conn.execute(text(f"ALTER TABLE tenant_{_OTHER}.own_inventory DROP COLUMN source_kind"))
                await conn.execute(text(f"COMMENT ON TABLE tenant_{_OTHER}.own_inventory IS NULL"))
                await conn.execute(text("CREATE SCHEMA tenant_963"))  # 表の無い部屋は飛ばす
            await _apply_migration(engine, _MIGRATION)
            await _apply_migration(engine, _MIGRATION)
            async with engine.begin() as conn:
                assert await _shape(conn, f"tenant_{_OTHER}") == fresh
                assert await _shape(conn, f"tenant_{_TID}") == fresh
                feed = (await conn.execute(_COMMENT_SQL, {"r": "public.analysis_results"})).scalar_one()
                legacy = (await conn.execute(_COMMENT_SQL, {"r": "public.inventory"})).scalar_one()
                assert feed.startswith("仕入元の在庫（B在庫）の正本") and legacy.startswith("旧い仕入元オファーの表")
                product = (await conn.execute(text(
                    "INSERT INTO public.products (product_code, name) VALUES ('SK-1','架空') RETURNING id"))).scalar_one()
            with pytest.raises(IntegrityError, match=_CONSTRAINT):
                async with engine.begin() as conn:
                    await conn.execute(text(
                        f"INSERT INTO tenant_{_OTHER}.own_inventory (tenant_id, product_id, source_kind) "
                        f"VALUES ({_OTHER}, :p, 'B_feed')"), {"p": product})
        finally:
            await engine.dispose()
            async with control.connect() as conn:
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            await control.dispose()

    asyncio.run(_run())
