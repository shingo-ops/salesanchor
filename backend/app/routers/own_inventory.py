from __future__ import annotations

"""
自社在庫（own_inventory）CRUD + CSV + 2段階引当 API。

ADR SA-04/05: A在庫（テナント専用スキーマ）の管理エンドポイント。
  - GET    /own-inventory                    — 一覧（ページング・検索）
  - GET    /own-inventory/condition-options  — 状態の選択肢
  - GET    /own-inventory/unit-options       — 単位の選択肢
  - GET    /own-inventory/export             — CSV 書き出し
  - POST   /own-inventory/import/preview     — CSV 取り込みの下見
  - POST   /own-inventory/import/commit      — CSV 取り込みの確定
  - POST   /own-inventory                    — 作成
  - GET    /own-inventory/{id}               — 単件取得
  - PATCH  /own-inventory/{id}               — 更新（在庫数 / 単価 / 状態 / 販売の状態 / メモ）
  - DELETE /own-inventory/{id}               — 削除（引当済みがある行は断る）
  - POST   /own-inventory/{id}/reserve       — 引当
  - POST   /own-inventory/{id}/release       — 引当解除
  - POST   /own-inventory/{id}/ship          — 発送確定

固定の道は /own-inventory/{id} より前に宣言する。
ADR-072: db.commit() 直後に reset_tenant_context() 必須。

変更履歴:
  2026-06-04: 初版作成（SA-Foundation PR#6）
  2026-12-23: 検索・商品名・削除・CSV の往復・重複の拒否を追加（own-inventory-menu 便1）
  2026-12-28: 単位とセットの数を追加（inventory-collapse-same-item 便1）
"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_permission,
    reset_tenant_context,
)
from app.database import get_db
from app.models import User
from app.schemas.own_inventory import (
    OwnInventoryCreate,
    OwnInventoryImportPreview,
    OwnInventoryImportResult,
    OwnInventoryResponse,
    OwnInventoryUnitOption,
    OwnInventoryUpdate,
    QtyRequest,
)
from app.services import own_inventory_svc as svc
from app.services.audit import record_audit_log
from app.services.inventory_reservation import (
    release_reservation,
    reserve_qty,
    ship_qty,
)

router = APIRouter()

_UPDATABLE = {
    "physical_qty", "unit_price", "condition", "status", "note_ja", "note_en", "antique_ledger_id",
    "unit", "bundle_size",
}


async def _check_unit(db: AsyncSession, tenant_id: int, unit: str) -> None:
    if unit not in {option["value"] for option in await svc.unit_options(db, tenant_id)}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="own_inventory_unit_unknown",
        )


async def _raise_integrity(db: AsyncSession, tenant_id: int, exc: IntegrityError) -> None:
    """重複・商品なしは画面向けの失敗にする。ほかはそのまま上げる。"""
    error = svc.integrity_http_error(exc)
    if error is None:
        raise exc
    await db.rollback()
    await reset_tenant_context(db, tenant_id)  # ADR-072
    raise error from exc


async def _order_reserved(db: AsyncSession, own_ids: list[int]) -> dict[int, int]:
    """注文が取り置いている数（自社在庫の行ごと）。行の数だけ読みに行かず、1文でまとめて引く。"""
    if not own_ids:
        return {}
    params = {f"o{n}": own_id for n, own_id in enumerate(own_ids)}
    rows = (await db.execute(
        text(
            "SELECT own_inventory_id, SUM(reserved_qty) FROM order_item_allocations "
            f"WHERE own_inventory_id IN ({', '.join(f':{k}' for k in params)}) GROUP BY own_inventory_id"
        ),
        params,
    )).all()
    return {int(row[0]): int(row[1] or 0) for row in rows}


async def _responses(db: AsyncSession, rows: list) -> list[OwnInventoryResponse]:
    """引当済みを「注文の分」と「手での分」に分けて返す（D46）。"""
    held = await _order_reserved(db, [row["id"] for row in rows])
    return [
        OwnInventoryResponse(**{
            **row,
            "order_reserved_qty": held.get(row["id"], 0),
            "manual_reserved_qty": max(0, row["reserved_qty"] - held.get(row["id"], 0)),
        })
        for row in rows
    ]


async def _lock_and_check_manual(db: AsyncSession, tenant_id: int, own_inventory_id: int, qty: int) -> None:
    """手での解除と発送は、手での分まで（注文が取り置いている分は動かさない）。"""
    row = await svc.lock_row(db, tenant_id, own_inventory_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:own_inventory")
    held = (await _order_reserved(db, [own_inventory_id])).get(own_inventory_id, 0)
    if qty > max(0, row["reserved_qty"] - held):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="own_inventory_reserved_by_order")


async def _used_by_open_order(db: AsyncSession, own_inventory_id: int) -> bool:
    """発送もキャンセルもしていない注文の割り当てがあるか（取り置きが0でも数える。D57）。"""
    return (await db.execute(
        text(
            "SELECT 1 FROM order_item_allocations a JOIN order_items i ON i.id = a.order_item_id "
            "JOIN orders o ON o.id = i.order_id "
            "WHERE a.own_inventory_id = :id AND o.status <> 'cancelled' AND o.shipped_at IS NULL LIMIT 1"
        ),
        {"id": own_inventory_id},
    )).first() is not None


@router.get(
    "/own-inventory",
    response_model=list[OwnInventoryResponse],
    dependencies=[Depends(require_permission("products.view"))],
)
async def list_own_inventory(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status", max_length=20),
    search: str | None = Query(default=None, max_length=100),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> list[OwnInventoryResponse]:
    rows = await svc.list_rows(
        db,
        tenant_id,
        limit=per_page,
        offset=(page - 1) * per_page,
        status_filter=status_filter,
        search=search,
    )
    return await _responses(db, rows)


@router.get(
    "/own-inventory/condition-options",
    response_model=list[str],
    dependencies=[Depends(require_permission("products.view"))],
)
async def list_own_inventory_condition_options(
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> list[str]:
    return await svc.condition_options(db, tenant_id)


@router.get(
    "/own-inventory/unit-options",
    response_model=list[OwnInventoryUnitOption],
    dependencies=[Depends(require_permission("products.view"))],
)
async def list_own_inventory_unit_options(
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> list[OwnInventoryUnitOption]:
    return [OwnInventoryUnitOption(**option) for option in await svc.unit_options(db, tenant_id)]


@router.get(
    "/own-inventory/export",
    dependencies=[Depends(require_permission("products.view"))],
    response_class=Response,
)
async def export_own_inventory_csv(
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> Response:
    return Response(
        content=await svc.export_csv(db, tenant_id),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=own_inventory.csv"},
    )


@router.post(
    "/own-inventory/import/preview",
    response_model=OwnInventoryImportPreview,
    dependencies=[
        Depends(require_permission("products.create")),
        Depends(require_permission("products.update")),
    ],
)
async def preview_own_inventory_import(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> OwnInventoryImportPreview:
    raw = await svc.read_upload(file)
    plan = await svc.build_plan(db, tenant_id, raw, lock=False)
    return OwnInventoryImportPreview(
        digest=svc.digest(raw),
        total=plan.total,
        inserts=len(plan.inserts),
        updates=len(plan.updates),
        unchanged=plan.unchanged,
        errors=plan.errors,
    )


@router.post(
    "/own-inventory/import/commit",
    response_model=OwnInventoryImportResult,
    dependencies=[
        Depends(require_permission("products.create")),
        Depends(require_permission("products.update")),
    ],
)
async def commit_own_inventory_import(
    file: UploadFile = File(...),
    digest: str = Form(...),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> OwnInventoryImportResult:
    raw = await svc.read_upload(file)
    if svc.digest(raw) != digest:
        raise HTTPException(status_code=409, detail="own_inventory_csv_changed")
    user_id = current_user.id
    plan = await svc.build_plan(db, tenant_id, raw, lock=True)
    if plan.errors:
        await db.rollback()
        await reset_tenant_context(db, tenant_id)  # ADR-072
        raise HTTPException(status_code=422, detail="own_inventory_csv_has_errors")
    try:
        for new in plan.inserts:
            inserted = await db.execute(
                text(
                    "INSERT INTO own_inventory"
                    " (tenant_id, product_id, physical_qty, unit_price, condition, status, note_ja, note_en,"
                    "  unit, bundle_size)"
                    " VALUES (:tenant_id, :product_id, :physical_qty, :unit_price, :condition,"
                    "         :status, :note_ja, :note_en, :unit, :bundle_size)"
                    " RETURNING id"
                ),
                {"tenant_id": tenant_id, **new},
            )
            await record_audit_log(
                db=db, tenant_id=tenant_id, user_id=user_id,
                action="create", table_name="own_inventory", record_id=inserted.scalar_one(),
                new_data=new,
            )
        for old, new in plan.updates:
            await db.execute(
                text(
                    "UPDATE own_inventory SET physical_qty = :physical_qty, unit_price = :unit_price,"
                    " status = :status, note_ja = :note_ja, note_en = :note_en,"
                    " unit = :unit, bundle_size = :bundle_size, updated_at = NOW()"
                    " WHERE id = :id AND tenant_id = :tenant_id"
                ),
                {
                    "id": old["id"],
                    "tenant_id": tenant_id,
                    **{
                        k: new[k]
                        for k in (
                            "physical_qty", "unit_price", "status", "note_ja", "note_en", "unit", "bundle_size",
                        )
                    },
                },
            )
            await record_audit_log(
                db=db, tenant_id=tenant_id, user_id=user_id,
                action="update", table_name="own_inventory", record_id=old["id"],
                old_data=old, new_data=new,
            )
    except IntegrityError as exc:
        await _raise_integrity(db, tenant_id, exc)
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072
    return OwnInventoryImportResult(
        inserted=len(plan.inserts), updated=len(plan.updates), unchanged=plan.unchanged
    )


@router.post(
    "/own-inventory",
    response_model=OwnInventoryResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("products.create"))],
)
async def create_own_inventory(
    data: OwnInventoryCreate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> OwnInventoryResponse:
    if data.reserved_qty > data.physical_qty:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="reserved_qty は physical_qty 以下にしてください",
        )
    if data.condition not in await svc.condition_options(db, tenant_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="own_inventory_condition_unknown",
        )
    if data.unit is not None:
        await _check_unit(db, tenant_id, data.unit)
    if not await svc.product_is_visible(db, data.product_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:product",
        )
    user_id = current_user.id
    try:
        result = await db.execute(
            text(
                "INSERT INTO own_inventory"
                " (tenant_id, product_id, physical_qty, reserved_qty,"
                "  unit_price, condition, status, note_ja, note_en, antique_ledger_id, unit, bundle_size)"
                " VALUES (:tenant_id, :product_id, :physical_qty, :reserved_qty,"
                "         :unit_price, :condition, :status, :note_ja, :note_en, :antique_ledger_id,"
                "         :unit, :bundle_size)"
                " RETURNING id"
            ),
            {
                "tenant_id": tenant_id,
                "product_id": data.product_id,
                "physical_qty": data.physical_qty,
                "reserved_qty": data.reserved_qty,
                "unit_price": data.unit_price,
                "condition": data.condition,
                "status": data.status,
                "note_ja": data.note_ja,
                "note_en": data.note_en,
                "antique_ledger_id": data.antique_ledger_id,
                "unit": data.unit,
                "bundle_size": data.bundle_size,
            },
        )
    except IntegrityError as exc:
        await _raise_integrity(db, tenant_id, exc)
    new_id = result.scalar_one()
    row = await svc.get_row(db, tenant_id, new_id)
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=user_id,
        action="create", table_name="own_inventory", record_id=new_id,
        new_data=data.model_dump(exclude_none=True),
    )
    (response,) = await _responses(db, [row])
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072
    return response


@router.get(
    "/own-inventory/{own_inventory_id}",
    response_model=OwnInventoryResponse,
    dependencies=[Depends(require_permission("products.view"))],
)
async def get_own_inventory(
    own_inventory_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> OwnInventoryResponse:
    row = await svc.get_row(db, tenant_id, own_inventory_id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:own_inventory",
        )
    return (await _responses(db, [row]))[0]


@router.patch(
    "/own-inventory/{own_inventory_id}",
    response_model=OwnInventoryResponse,
    dependencies=[Depends(require_permission("products.update"))],
)
async def update_own_inventory(
    own_inventory_id: int,
    data: OwnInventoryUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> OwnInventoryResponse:
    user_id = current_user.id
    old_row = await svc.lock_row(db, tenant_id, own_inventory_id)
    if not old_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:own_inventory",
        )
    update_data = {k: v for k, v in data.model_dump(exclude_unset=True).items() if k in _UPDATABLE}
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="no_fields_to_update",
        )
    # 行を押さえた後に比べるので、比べてから書くまでに発送は入らない
    if "physical_qty" in update_data and old_row["physical_qty"] != data.expected_physical_qty:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="own_inventory_qty_changed",
        )
    if "physical_qty" in update_data and update_data["physical_qty"] < old_row["reserved_qty"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="own_inventory_qty_below_reserved",
        )
    # 終わっていない注文で使っている行は、単位・まとめの数・状態を変えられない（D57）
    if any(k in update_data and update_data[k] != old_row[k] for k in ("unit", "bundle_size", "condition")):
        if await _used_by_open_order(db, own_inventory_id):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="own_inventory_used_by_order")
    # 状態は変わるときだけ照合する（正本から外れた古い名前のままでも保存できる）
    if "condition" in update_data and update_data["condition"] != old_row["condition"]:
        if update_data["condition"] not in await svc.condition_options(db, tenant_id):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="own_inventory_condition_unknown",
            )
    # 単位も変わるときだけ照合する
    if update_data.get("unit") is not None and update_data["unit"] != old_row["unit"]:
        await _check_unit(db, tenant_id, update_data["unit"])
    set_clauses = ", ".join(f"{k} = :{k}" for k in update_data)
    try:
        await db.execute(
            text(
                f"UPDATE own_inventory SET {set_clauses}, updated_at = NOW()"
                " WHERE id = :id AND tenant_id = :tenant_id"
            ),
            {**update_data, "id": own_inventory_id, "tenant_id": tenant_id},
        )
    except IntegrityError as exc:
        await _raise_integrity(db, tenant_id, exc)
    row = await svc.get_row(db, tenant_id, own_inventory_id)
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=user_id,
        action="update", table_name="own_inventory", record_id=own_inventory_id,
        old_data=old_row, new_data=update_data,
    )
    (response,) = await _responses(db, [row])
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072
    return response


@router.delete(
    "/own-inventory/{own_inventory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("products.delete"))],
)
async def delete_own_inventory(
    own_inventory_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> None:
    user_id = current_user.id
    old_row = await svc.lock_row(db, tenant_id, own_inventory_id)
    if not old_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="not_found:own_inventory",
        )
    if old_row["reserved_qty"] > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="own_inventory_reserved",
        )
    try:
        await db.execute(
            text("DELETE FROM own_inventory WHERE id = :id AND tenant_id = :tenant_id"),
            {"id": own_inventory_id, "tenant_id": tenant_id},
        )
    except IntegrityError as exc:
        # 見積か請求書の仕入元の控え、注文の割り当て、返品の記録が参照している行は消せない（外部キー RESTRICT）
        if not any(name in str(exc.orig) for name in (
            "item_sources_own_inventory_fkey", "order_item_allocations_own_inventory_fkey",
            "order_item_returns_restock_fkey",
        )):
            raise
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="own_inventory_in_use",
        ) from exc
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=user_id,
        action="delete", table_name="own_inventory", record_id=own_inventory_id,
        old_data=old_row,
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072


@router.post(
    "/own-inventory/{own_inventory_id}/reserve",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("products.update"))],
)
async def reserve_own_inventory(
    own_inventory_id: int,
    body: QtyRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> None:
    try:
        await reserve_qty(db, own_inventory_id, body.qty, tenant_id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        ) from e
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="reserve", table_name="own_inventory", record_id=own_inventory_id,
        new_data={"qty": body.qty},
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072


@router.post(
    "/own-inventory/{own_inventory_id}/release",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("products.update"))],
)
async def release_own_inventory(
    own_inventory_id: int,
    body: QtyRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> None:
    await _lock_and_check_manual(db, tenant_id, own_inventory_id, body.qty)
    try:
        await release_reservation(db, own_inventory_id, body.qty, tenant_id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        ) from e
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="release_reservation", table_name="own_inventory", record_id=own_inventory_id,
        new_data={"qty": body.qty},
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072


@router.post(
    "/own-inventory/{own_inventory_id}/ship",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("products.update"))],
)
async def ship_own_inventory(
    own_inventory_id: int,
    body: QtyRequest,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> None:
    await _lock_and_check_manual(db, tenant_id, own_inventory_id, body.qty)
    try:
        await ship_qty(db, own_inventory_id, body.qty, tenant_id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        ) from e
    await record_audit_log(
        db=db, tenant_id=tenant_id, user_id=current_user.id,
        action="ship", table_name="own_inventory", record_id=own_inventory_id,
        new_data={"qty": body.qty},
    )
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072
