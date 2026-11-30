"""振込先（銀行・Wise）の口を本物の PostgreSQL で確かめる（ADR-1061 便2-2c3。K1〜K7）。

- 会社 948 と 949（2026-11-30 に origin/main の backend/tests と migrations で数えて 0 件）。口の関数を直接呼ぶ。
- 版の手順と DB の見張り（便V）は、表の準備（bootstrap_tenant_schema）が作ったものをそのまま使う。
- 後始末で両方のスキーマを消す。ゲートは CI が設定する RLS_ADMIN_DATABASE_URL（前例 test_invoice_totals_pg.py）。
- 実 PostgreSQL は手元では立てない。CI だけで動く（ここでは skip と出てよい）。
"""
from __future__ import annotations

import os
from contextlib import suppress
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.auth.dependencies import set_tenant_context
from app.routers import invoice_payment_methods as router
from app.routers.invoice_payment_methods import _is_guard_refusal
from app.schemas.invoice_payment_methods import BankDetail, PaymentMethodBody, PaymentMethodResponse, WiseDetail
from app.services import invoice_payment_methods as pay
from tests.rls_bootstrap import (
    bootstrap_public_countries,
    bootstrap_tenant_schema,
    public_bootstrap_lock,
    tenant_schema_lock,
)

ADMIN_PG_URL = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")

_T1, _T2 = 948, 949
_S1 = f"tenant_{_T1:03d}"
_S2 = f"tenant_{_T2:03d}"
_USER = SimpleNamespace(id=1)
_KIND = "tenant_invoice_payment_methods"


def _bank_body(region="domestic", name="Main bank", number="1234567", **over) -> PaymentMethodBody:
    detail = BankDetail(
        account_holder="Holder", bank_name="Bank", bank_branch="Branch",
        bank_account_type="Ordinary", bank_account_number=number,
    )
    return PaymentMethodBody(region=region, method_type="bank", display_name=name, bank=detail, **over)


def _wise_body(region="overseas", name="Wise USD", iban=None, **over) -> PaymentMethodBody:
    detail = WiseDetail(account_holder="Holder", wise_currency="usd", wise_email="w@example.com", iban=iban)
    return PaymentMethodBody(region=region, method_type="wise", display_name=name, wise=detail, **over)


async def _ctx(db: AsyncSession, tenant_id: int) -> None:
    await set_tenant_context(db, tenant_id)


async def _create(db, body, tenant_id=_T1):
    await _ctx(db, tenant_id)
    row = await router.create_payment_method(data=body, db=db, tenant_id=tenant_id, current_user=_USER)
    return PaymentMethodResponse(**row)


async def _update(db, method_id, body, tenant_id=_T1):
    await _ctx(db, tenant_id)
    row = await router.update_payment_method(
        method_id=method_id, data=body, db=db, tenant_id=tenant_id, current_user=_USER,
    )
    return PaymentMethodResponse(**row)


async def _delete(db, method_id, tenant_id=_T1):
    await _ctx(db, tenant_id)
    return await router.delete_payment_method(method_id=method_id, db=db, tenant_id=tenant_id, current_user=_USER)


async def _list(db, region=None, tenant_id=_T1):
    await _ctx(db, tenant_id)
    rows = await router.list_payment_methods(region=region, db=db, tenant_id=tenant_id)
    return [PaymentMethodResponse(**r) for r in rows]


async def _count(db, schema=_S1) -> int:
    return (await db.execute(text(f"SELECT COUNT(*) FROM {schema}.{_KIND}"))).scalar_one()


async def _audit(db, action: str) -> list:
    result = await db.execute(
        text(f"SELECT record_id, old_data, new_data FROM {_S1}.audit_logs WHERE table_name = :t AND action = :a ORDER BY id"),
        {"t": _KIND, "a": action},
    )
    return result.mappings().all()


async def _expect(awaitable, status: int, detail):
    with pytest.raises(HTTPException) as info:
        await awaitable
    assert info.value.status_code == status
    assert info.value.detail == detail


async def _tenant_setting(db) -> str | None:
    return (await db.execute(text("SELECT current_setting('app.tenant_id', true)"))).scalar_one()


async def _check_k1_k7(db: AsyncSession) -> None:
    # K1 銀行（国内用）と Wise（海外用）を足し、GET が今の版だけを sort_order, id の順に返す
    second = await _create(db, _bank_body(name="Second", sort_order=5))
    first = await _create(db, _bank_body(name="First", sort_order=1, number="7654321"))
    inactive = await _create(db, _bank_body(name="Off", sort_order=9, is_active=False))
    wise = await _create(db, _wise_body(iban="GB29NWBK60161331926819"))
    assert wise.wise.wise_currency == "USD" and wise.bank is None and first.wise is None
    assert [r.display_name for r in await _list(db)] == ["Wise USD", "First", "Second", "Off"]
    assert [r.id for r in await _list(db, "domestic")] == [first.id, second.id, inactive.id]
    assert [r.id for r in await _list(db, "overseas")] == [wise.id]
    assert (await _list(db, "domestic"))[2].is_active is False
    assert (await _list(db))[1].bank.bank_account_number == "7654321"

    # K7 詳細の無い一覧の行は返さない
    await db.execute(text(
        f"INSERT INTO {_S1}.{_KIND} (region, method_type, display_name) VALUES ('domestic', 'bank', 'No detail')"
    ))
    await db.commit()
    assert "No detail" not in [r.display_name for r in await _list(db)]

    # K2 PUT で新しい id が返り、GET には新しい id だけが出る。古い id の中身は PDF 用の読みで読める
    updated = await _update(db, first.id, _bank_body(name="First v2", sort_order=1, number="1111222"))
    assert updated.id > first.id and updated.display_name == "First v2"
    ids = [r.id for r in await _list(db, "domestic")]
    assert updated.id in ids and first.id not in ids
    old = await pay.load_payment_version(db, _T1, first.id)
    assert old is not None and old["display_name"] == "First" and old["account_number"] == "7654321"
    # sort_order・is_active だけの変更でも新しい版になる
    toggled = await _update(db, second.id, _bank_body(name="Second", sort_order=5, is_active=False))
    assert toggled.id > second.id and toggled.is_active is False

    # K3 古い id への PUT・DELETE は 409。消した id への PUT も 409。無い id は 404
    await _expect(_update(db, first.id, _bank_body()), 409, "payment_method_stale")
    await _expect(_delete(db, first.id), 409, "payment_method_stale")
    assert await _tenant_setting(db) == str(_T1)
    await _delete(db, wise.id)
    assert wise.id not in [r.id for r in await _list(db)]
    await _expect(_update(db, wise.id, _wise_body()), 409, "payment_method_stale")
    await _expect(_delete(db, wise.id), 409, "payment_method_stale")
    await _expect(_update(db, 999999, _bank_body()), 404, "not_found:payment_method")
    await _expect(_delete(db, 999999), 404, "not_found:payment_method")
    # 別の会社の文脈では、会社 948 の id は無い id と同じ 404（949 には一覧の行を入れない）
    await _expect(_update(db, updated.id, _bank_body(), tenant_id=_T2), 404, "not_found:payment_method")
    await _expect(_delete(db, updated.id, tenant_id=_T2), 404, "not_found:payment_method")
    assert await _count(db, _S2) == 0

    # K4 種類・地域を変える PUT は 422 で何も書かない
    before = await _count(db)
    await _expect(_update(db, updated.id, _wise_body(region="domestic")), 422, "payment_method.type_immutable")
    await _expect(_update(db, updated.id, _bank_body(region="overseas")), 422, "payment_method.region_immutable")
    assert await _count(db) == before

    # 決まり違いは 422 と欄ごとの理由で、何も書かない
    with pytest.raises(HTTPException) as info:
        await _create(db, PaymentMethodBody(region="domestic", method_type="bank", display_name="x", bank=BankDetail()))
    assert info.value.status_code == 422
    assert info.value.detail["fields"]["account_holder"] == "required"
    assert await _count(db) == before

    # K6 audit_logs に1行ずつ。口座番号と IBAN は下4桁
    created = await _audit(db, "create")
    assert len(created) == 4 and created[0]["old_data"] is None
    assert created[1]["new_data"]["bank"]["bank_account_number"] == "4321"
    assert created[3]["new_data"]["wise"]["iban"] == "6819"
    updates = await _audit(db, "update")
    assert len(updates) == 2
    assert updates[0]["record_id"] == updated.id
    assert updates[0]["old_data"]["bank"]["bank_account_number"] == "4321"
    assert updates[0]["new_data"]["bank"]["bank_account_number"] == "1222"
    deletes = await _audit(db, "delete")
    assert len(deletes) == 1 and deletes[0]["record_id"] == wise.id and deletes[0]["new_data"] is None
    assert deletes[0]["old_data"]["wise"]["iban"] == "6819"


async def _check_k5(db: AsyncSession, monkeypatch) -> None:
    """K5 詳細の行を直接 UPDATE して P0001 を起こし、_is_guard_refusal が真になる。SQLSTATE の置き場所を返す。"""
    await _ctx(db, _T1)
    row = (await _list(db, "domestic"))[0]
    with pytest.raises(DBAPIError) as info:
        await db.execute(
            text(f"UPDATE {_S1}.tenant_invoice_payment_bank SET bank_name = 'changed' WHERE payment_method_id = :id"),
            {"id": row.id},
        )
    assert _is_guard_refusal(info.value) is True
    orig = info.value.orig
    cause = getattr(orig, "__cause__", None)
    where = {
        "orig.sqlstate": getattr(orig, "sqlstate", None),
        "orig.pgcode": getattr(orig, "pgcode", None),
        "orig.__cause__.sqlstate": getattr(cause, "sqlstate", None),
        "orig.__cause__.pgcode": getattr(cause, "pgcode", None),
    }
    print("K5 SQLSTATE placement:", where)
    assert "P0001" in where.values()
    await db.rollback()

    # 書く道の中で見張りが断ったら 409 payment_method_stale になり、文脈が戻る
    async def _refuse(session, tenant_id, user_id, values):
        await session.execute(
            text(f"UPDATE {_S1}.tenant_invoice_payment_bank SET bank_name = 'changed' WHERE payment_method_id = :id"),
            {"id": row.id},
        )
        return 0

    monkeypatch.setattr(router, "_insert_version", _refuse)
    before = await _count(db)
    await _expect(_create(db, _bank_body(name="Refused")), 409, "payment_method_stale")
    assert await _tenant_setting(db) == str(_T1)
    assert await _count(db) == before
    monkeypatch.undo()


@pytest.mark.skipif(
    not ADMIN_PG_URL,
    reason="実 PostgreSQL 環境が必要 (RLS_ADMIN_DATABASE_URL / TEST_PG_URL 未設定)。",
)
@pytest.mark.asyncio
async def test_invoice_payment_methods_pg_end_to_end(monkeypatch):
    admin_engine = create_async_engine(ADMIN_PG_URL, echo=False)
    try:
        await bootstrap_public_countries(admin_engine)
        async with tenant_schema_lock(admin_engine, _T1), tenant_schema_lock(admin_engine, _T2):
            assert await bootstrap_tenant_schema(admin_engine, _T1) == _S1
            assert await bootstrap_tenant_schema(admin_engine, _T2) == _S2
            try:
                async with AsyncSession(admin_engine, expire_on_commit=False) as db:
                    try:
                        await _check_k1_k7(db)
                        await _check_k5(db, monkeypatch)
                    finally:
                        await db.rollback()
            finally:
                async with public_bootstrap_lock(admin_engine):
                    async with admin_engine.begin() as conn:
                        await conn.execute(text(f"DROP SCHEMA IF EXISTS {_S1} CASCADE"))
                        await conn.execute(text(f"DROP SCHEMA IF EXISTS {_S2} CASCADE"))
                        with suppress(Exception):
                            await conn.execute(text("DELETE FROM public.tenants WHERE id IN (:a, :b)"), {"a": _T1, "b": _T2})
    finally:
        await admin_engine.dispose()
