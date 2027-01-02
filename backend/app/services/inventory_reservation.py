"""
A在庫（own_inventory）の引当・解除・発送確定サービス。
B在庫（public.inventory）は引当処理をスキップ。

ADR-SA-04: 2段階引当
  physical_qty: 物理在庫数（実際に棚にある数）
  reserved_qty: 引当済み数（受注確定で増加、発送完了で減少）
  available_qty: 利用可能数 = physical_qty - reserved_qty（GENERATED ALWAYS AS）

変更履歴:
  2026-06-04: 初版作成（SA-Foundation PR#6）
  2026-12-29: 取れた分だけ引当てる reserve_available を追加。発送を D31 の決まりにする（便2-API）
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def reserve_qty(
    db: AsyncSession,
    own_inventory_id: int,
    qty: int,
    tenant_id: int,
) -> None:
    """qty を引当。available_qty < qty の場合は ValueError を raise。

    Args:
        db: データベースセッション
        own_inventory_id: own_inventory テーブルの ID
        qty: 引当数量（正の整数）
        tenant_id: テナント ID（RLS 検証用）

    Raises:
        ValueError: レコードが存在しない、または在庫不足の場合
    """
    if qty <= 0:
        raise ValueError(f"qty は 1 以上を指定してください: {qty}")

    result = await db.execute(
        text(
            "SELECT physical_qty, reserved_qty FROM own_inventory"
            " WHERE id = :id AND tenant_id = :tid FOR UPDATE"
        ),
        {"id": own_inventory_id, "tid": tenant_id},
    )
    row = result.fetchone()
    if not row:
        raise ValueError(f"own_inventory {own_inventory_id} が見つかりません")

    available = row.physical_qty - row.reserved_qty
    if available < qty:
        raise ValueError(
            f"在庫不足: 利用可能数 {available} < 引当要求数 {qty}"
        )

    await db.execute(
        text(
            "UPDATE own_inventory"
            " SET reserved_qty = reserved_qty + :qty, updated_at = NOW()"
            " WHERE id = :id AND tenant_id = :tid"
        ),
        {"qty": qty, "id": own_inventory_id, "tid": tenant_id},
    )


async def reserve_available(
    db: AsyncSession,
    own_inventory_id: int,
    qty: int,
    tenant_id: int,
) -> int:
    """取れる分だけ引当て、取れた数を返す（足りなくても断らない。入金の道で使う）。"""
    if qty <= 0:
        return 0
    row = (await db.execute(
        text(
            "SELECT physical_qty, reserved_qty FROM own_inventory"
            " WHERE id = :id AND tenant_id = :tid FOR UPDATE"
        ),
        {"id": own_inventory_id, "tid": tenant_id},
    )).fetchone()
    if not row:
        return 0
    got = min(qty, max(0, row.physical_qty - row.reserved_qty))
    if got:
        await reserve_qty(db, own_inventory_id, got, tenant_id)
    return got


async def release_reservation(
    db: AsyncSession,
    own_inventory_id: int,
    qty: int,
    tenant_id: int,
) -> None:
    """引当解除（注文キャンセル等）。reserved_qty を qty だけ減らす（0 未満にはならない）。

    Args:
        db: データベースセッション
        own_inventory_id: own_inventory テーブルの ID
        qty: 解除数量（正の整数）
        tenant_id: テナント ID（RLS 検証用）

    Raises:
        ValueError: qty が不正な場合
    """
    if qty <= 0:
        raise ValueError(f"qty は 1 以上を指定してください: {qty}")

    await db.execute(
        text(
            "UPDATE own_inventory"
            " SET reserved_qty = CASE WHEN reserved_qty - :qty < 0 THEN 0"
            "                        ELSE reserved_qty - :qty END,"
            "     updated_at = NOW()"
            " WHERE id = :id AND tenant_id = :tid"
        ),
        {"qty": qty, "id": own_inventory_id, "tid": tenant_id},
    )


async def restock_qty(
    db: AsyncSession,
    own_inventory_id: int,
    qty: int,
    tenant_id: int,
) -> None:
    """返品の検品で手持ちだけを増やす。「売り切れ」は「販売中」に戻す（「停止中」は変えない）。commit しない。"""
    if qty <= 0:
        raise ValueError(f"qty は 1 以上を指定してください: {qty}")
    await db.execute(
        text(
            "UPDATE own_inventory"
            " SET physical_qty = physical_qty + :qty,"
            "     status = CASE WHEN status = 'sold_out' THEN 'active' ELSE status END,"
            "     updated_at = NOW()"
            " WHERE id = :id AND tenant_id = :tid"
        ),
        {"qty": qty, "id": own_inventory_id, "tid": tenant_id},
    )


async def unrestock_qty(
    db: AsyncSession,
    own_inventory_id: int,
    qty: int,
    tenant_id: int,
) -> None:
    """検品の取り消しで手持ちだけを減らす。手持ち − 取り置き が足りなければ ValueError。commit しない。"""
    if qty <= 0:
        raise ValueError(f"qty は 1 以上を指定してください: {qty}")
    row = (await db.execute(
        text(
            "SELECT physical_qty, reserved_qty FROM own_inventory"
            " WHERE id = :id AND tenant_id = :tid FOR UPDATE"
        ),
        {"id": own_inventory_id, "tid": tenant_id},
    )).fetchone()
    if not row or row.physical_qty - row.reserved_qty < qty:
        raise ValueError("restock_already_used")
    await db.execute(
        text(
            "UPDATE own_inventory SET physical_qty = physical_qty - :qty, updated_at = NOW()"
            " WHERE id = :id AND tenant_id = :tid"
        ),
        {"qty": qty, "id": own_inventory_id, "tid": tenant_id},
    )


async def ship_qty(
    db: AsyncSession,
    own_inventory_id: int,
    qty: int,
    tenant_id: int,
    *,
    reserved: int | None = None,
) -> None:
    """発送確定（D31）: 手持ちを出した分 qty だけ、引当済みをこの出荷の取り置き分 reserved だけ減らす。

    Args:
        db: データベースセッション
        own_inventory_id: own_inventory テーブルの ID
        qty: 発送数量（正の整数）
        tenant_id: テナント ID（RLS 検証用）
        reserved: この出荷が取り置いている数。省くと qty（手での発送）

    Raises:
        ValueError: qty が不正な場合、または発送の後の手持ちが残る引当済みを下回る場合
            （ほかの注文と手での取り置きの分が足りなくなる）
    """
    if qty <= 0:
        raise ValueError(f"qty は 1 以上を指定してください: {qty}")
    release = qty if reserved is None else reserved

    row = (await db.execute(
        text(
            "SELECT physical_qty, reserved_qty FROM own_inventory"
            " WHERE id = :id AND tenant_id = :tid FOR UPDATE"
        ),
        {"id": own_inventory_id, "tid": tenant_id},
    )).fetchone()
    if not row:
        return
    if row.physical_qty - qty < max(0, row.reserved_qty - release):
        raise ValueError("ship_stock_short")

    await db.execute(
        text(
            "UPDATE own_inventory"
            " SET physical_qty = physical_qty - :qty,"
            "     reserved_qty = CASE WHEN reserved_qty - :rel < 0 THEN 0"
            "                        ELSE reserved_qty - :rel END,"
            "     updated_at = NOW()"
            " WHERE id = :id AND tenant_id = :tid"
        ),
        {"qty": qty, "rel": release, "id": own_inventory_id, "tid": tenant_id},
    )
