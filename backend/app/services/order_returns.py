"""返品の検品: 戻った品を自社在庫へ戻し、記録を残す・取り消す（order-returns 便4a・ADR-1098）。

設計: docs/handoff/order-returns/design.md §3-1。

- この部品は commit も rollback もしない。呼ぶ側が commit し、そのあと会社を付け直す（ADR-072）。
  表は会社の部屋を search_path が指している前提で読み書きする。
- 行の鍵は 注文 → （無い自社在庫の行を作る）→ 自社在庫（番号の小さい順にまとめて1文）→ 割り当て の順に取る。
- 検品の結果が空の行では、在庫も記録も変えない。戻し先の行は、画面の指定を使わずここで決める。
- 記録（監査）には番号・結果・数だけを書く（仕入元名・払い・メモの本文は書かない）。
- 返品の数は、戻し先の行の数え方（バラなら1個、ほかはまとめ1つ）で持つ。まとめの数を掛けるのは
  上限と代金の計算の時だけ。
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.order_return import OrderReturnLine, OrderReturnsCreate
from app.services import order_flow, own_inventory_svc
from app.services.audit import record_audit_log
from app.services.inventory_reservation import restock_qty, unrestock_qty
from app.services.inventory_sources import SOURCE_KIND_OWN
from app.services.order_flow import TROUBLE, Audit, OrderFlowError
from app.services.order_sales import load_tax_basis, tax_day

AS_IS = "as_is"
CHANGED_CONDITION = "changed_condition"
DISCARD = "discard"

_ALLOCATIONS = """
    SELECT a.id, a.order_item_id, a.source_kind, a.supplier_id, a.own_inventory_id, a.source_name,
           a.quantity, a.unit_cost, a.subtotal, a.unit, a.confirmed_at,
           i.product_id, i.product_name, i.condition AS item_condition, i.unit AS item_unit,
           i.bundle_size AS item_bundle
    FROM order_item_allocations a
    JOIN order_items i ON i.id = a.order_item_id
    WHERE i.order_id = :oid
    ORDER BY i.sort_order, i.id, a.sort_order, a.id
"""

_RETURNS = """
    SELECT r.id, r.allocation_id, r.quantity, r.disposition, r.is_loose, r.restock_condition,
           r.restock_own_inventory_id, r.inspected_at, r.voided_at, r.note
    FROM order_item_returns r
    JOIN order_item_allocations a ON a.id = r.allocation_id
    JOIN order_items i ON i.id = a.order_item_id
    WHERE i.order_id = :oid
    ORDER BY r.id
"""


@dataclass
class _Planned:
    """保存する1行分の決めた内容。row は今ある戻し先（無ければ key で作る）。"""

    line: OrderReturnLine
    allocation: dict
    is_loose: bool
    row: dict | None = None
    key: tuple | None = None  # (商品, 状態, 単位, まとめの数)。戻さない時は None
    new_price: Decimal | None = None

    @property
    def disposition(self) -> str:
        return self.line.disposition

    @property
    def restocks(self) -> bool:
        return self.disposition != DISCARD

    @property
    def pieces(self) -> int:
        return _pieces(self.line.quantity, self.is_loose, self.allocation["item_bundle"])


def _pieces(quantity: int, is_loose: bool, bundle: int | None) -> int:
    """1個の単位にそろえた数。"""
    return quantity if is_loose else quantity * (bundle or 1)


def _total_pieces(allocation: dict) -> int:
    return allocation["quantity"] * (allocation["item_bundle"] or 1)


async def _load_allocations(db: AsyncSession, order_id: int) -> list[dict]:
    return [dict(r) for r in (await db.execute(text(_ALLOCATIONS), {"oid": order_id})).mappings().all()]


async def _load_returns(db: AsyncSession, order_id: int) -> list[dict]:
    return [dict(r) for r in (await db.execute(text(_RETURNS), {"oid": order_id})).mappings().all()]


def _returned_pieces(allocations: list[dict], returns: list[dict]) -> dict[int, int]:
    """割り当てごとの、取り消していない記録の個数の合計（「戻さない」も数える）。"""
    bundles = {a["id"]: a["item_bundle"] for a in allocations}
    found: dict[int, int] = {}
    for r in returns:
        if r["voided_at"] is None:
            found[r["allocation_id"]] = found.get(r["allocation_id"], 0) + _pieces(
                r["quantity"], bool(r["is_loose"]), bundles[r["allocation_id"]]
            )
    return found


def _check_limit(allocations: list[dict], returns: list[dict], planned: list[_Planned]) -> None:
    returned = _returned_pieces(allocations, returns)
    for p in planned:
        aid = p.allocation["id"]
        returned[aid] = returned.get(aid, 0) + p.pieces
        if returned[aid] > _total_pieces(p.allocation):
            raise OrderFlowError("order_return_over")


def _allocation_unit(allocation: dict, units: set[str]) -> tuple[bool, str | None]:
    """割り当ての控えから単位が決まるか。決まれば (True, 単位)。None は「単位なし」。"""
    if allocation["source_kind"] == SOURCE_KIND_OWN:
        unit = allocation["unit"]
        if not unit:
            return True, None
    else:
        unit = allocation["unit"] or allocation["item_unit"]
    if unit and unit in units:
        return True, unit
    return False, None


def _target_unit(allocation: dict, sent: str | None, units: set[str]) -> str | None:
    decided, unit = _allocation_unit(allocation, units)
    if decided:
        return unit
    if sent == "":
        return None
    if sent is None or sent not in units:
        raise OrderFlowError("order_return_unit_required", 422)
    return sent


async def _new_unit_prices(
    db: AsyncSession, order: dict, allocations: list[dict], planned: list[_Planned],
) -> None:
    """新しく作る行の単価（設計 D6）: 払いに税抜きの仕入先は消費税を足し、バラはまとめの数で割る。
    掛け算と割り算を全部してから、小数2桁で1回だけ切り捨てる。"""
    confirmed = max((a["confirmed_at"] for a in allocations if a["confirmed_at"] is not None), default=None)
    parts = [a for a in allocations if a["supplier_id"] is not None]
    basis = await load_tax_basis(
        db, lambda name: name, {order["id"]: tax_day(confirmed, order["shipped_at"])},
        {order["id"]: parts} if parts else {}, receives=False,
    )
    rate = basis.rate_of(order["id"])
    for p in planned:
        cost = p.allocation["unit_cost"]
        if not p.restocks or cost is None:
            continue
        numerator, denominator = Decimal(cost), Decimal(1)
        if basis.excludes_tax(p.allocation["supplier_id"]):
            if rate is None:
                continue
            numerator *= 100 + rate
            denominator *= 100
        if p.is_loose:
            denominator *= p.allocation["item_bundle"]
        p.new_price = (numerator / denominator).quantize(Decimal("0.01"), rounding=ROUND_DOWN)


async def _plan(
    db: AsyncSession, tenant_id: int, order: dict, data: OrderReturnsCreate,
) -> tuple[list[dict], list[_Planned]]:
    """保存と試し見が使う、確かめと戻し先の決め方。何も書かない。"""
    if order["shipped_at"] is None or order["status"] != TROUBLE:
        raise OrderFlowError("order_status_not_allowed")
    returns = await _load_returns(db, order["id"])
    if data.seen_count != len(returns):
        raise OrderFlowError("order_return_stale")
    lines = [line for line in data.lines if line.disposition is not None]
    if not lines:
        raise OrderFlowError("order_return_empty", 422)

    allocations = await _load_allocations(db, order["id"])
    by_id = {a["id"]: a for a in allocations}
    if any(line.allocation_id not in by_id for line in lines):
        raise OrderFlowError("not_found:order_item_allocation", 404)
    planned: list[_Planned] = []
    for line in lines:
        allocation = by_id[line.allocation_id]
        if line.quantity is None:
            raise OrderFlowError("order_return_quantity_required", 422)
        bundled = (allocation["item_bundle"] or 1) >= 2
        if bundled and line.is_loose is None:
            raise OrderFlowError("order_return_loose_required", 422)
        planned.append(_Planned(line=line, allocation=allocation, is_loose=bundled and bool(line.is_loose)))
    _check_limit(allocations, returns, planned)

    conditions: set[str] = set()
    units: set[str] = set()
    if any(p.restocks for p in planned):
        conditions = set(await own_inventory_svc.condition_options(db, tenant_id))
        units = {o["value"] for o in await own_inventory_svc.unit_options(db, tenant_id)}
    for p in planned:
        if p.restocks:
            await _decide_target(db, tenant_id, p, conditions, units)
    await _new_unit_prices(db, order, allocations, planned)
    return allocations, planned


async def _decide_target(
    db: AsyncSession, tenant_id: int, p: _Planned, conditions: set[str], units: set[str],
) -> None:
    allocation, line = p.allocation, p.line
    if p.disposition == CHANGED_CONDITION:
        if line.restock_condition not in conditions:
            raise OrderFlowError("order_return_condition_invalid", 422)
        condition = line.restock_condition
    else:
        condition = allocation["item_condition"]
    product_id = allocation["product_id"]
    if product_id is None:
        product_id = line.restock_product_id
        if product_id is None or not await own_inventory_svc.product_is_visible(db, product_id):
            raise OrderFlowError("order_return_product_required", 422)
    bundle = None if p.is_loose else allocation["item_bundle"]

    # 「そのまま」でまとめのまま戻す自社の行は、中身が今も商品行と同じなら元の行へ
    if p.disposition == AS_IS and not p.is_loose and allocation["source_kind"] == SOURCE_KIND_OWN:
        own = await own_inventory_svc.get_row(db, tenant_id, allocation["own_inventory_id"])
        if own is not None and (own["product_id"], own["condition"], own["bundle_size"]) == (
            product_id, condition, bundle,
        ):
            p.row = own
            p.key = (product_id, condition, own["unit"], bundle)
            return
    unit = _target_unit(allocation, line.restock_unit, units)
    p.key = (product_id, condition, unit, bundle)
    p.row = await own_inventory_svc.find_variant_row(db, tenant_id, *p.key)


def _key_order(key: tuple) -> tuple:
    """空を含む (商品, 状態, 単位, まとめの数) を並べる順。作る順をそろえて止まり合いを防ぐ。"""
    product_id, condition, unit, bundle = key
    return (product_id, condition is not None, condition or "", unit is not None, unit or "", bundle or 0)


def _new_rows(planned: list[_Planned]) -> dict[tuple, Decimal | None]:
    """作る行と、その単価（同じ行へ戻す行が複数ある時は、送られた順で先の行の単価）。"""
    found: dict[tuple, Decimal | None] = {}
    for p in planned:
        if p.restocks and p.row is None:
            found.setdefault(p.key, p.new_price)
    return found


async def _read_order(db: AsyncSession, order_id: int) -> dict:
    row = (await db.execute(
        text("SELECT id, order_number, status, shipped_at FROM orders WHERE id = :id"), {"id": order_id},
    )).mappings().first()
    if row is None:
        raise OrderFlowError("not_found:order", 404)
    return dict(row)


async def load_view(db: AsyncSession, tenant_id: int, order_id: int) -> dict:
    """検品の窓が読む中身。払いと仕入元名は、受け口の側で権限と設定に従って隠す。"""
    order = await _read_order(db, order_id)
    allocations = await _load_allocations(db, order_id)
    returns = await _load_returns(db, order_id)
    returned = _returned_pieces(allocations, returns)
    unit_options = await own_inventory_svc.unit_options(db, tenant_id)
    units = {o["value"] for o in unit_options}
    return {
        "order_id": order_id,
        "status": order["status"],
        "seen_count": len(returns),
        "condition_options": await own_inventory_svc.condition_options(db, tenant_id),
        "unit_options": unit_options,
        "allocations": [
            {
                "allocation_id": a["id"],
                "order_item_id": a["order_item_id"],
                "product_id": a["product_id"],
                "product_name": a["product_name"],
                "condition": a["item_condition"],
                "unit": a["item_unit"],
                "bundle_size": a["item_bundle"],
                "quantity": a["quantity"],
                "total_pieces": _total_pieces(a),
                "remaining_pieces": _total_pieces(a) - returned.get(a["id"], 0),
                "unit_cost": a["unit_cost"],
                "source_kind": a["source_kind"],
                "supplier_id": a["supplier_id"],
                "supplier_name": a["source_name"],
                "needs_unit": not _allocation_unit(a, units)[0],
                "needs_product": a["product_id"] is None,
                "returns": [
                    {k: v for k, v in r.items() if k != "allocation_id"}
                    for r in returns if r["allocation_id"] == a["id"]
                ],
            }
            for a in allocations
        ],
    }


async def preview(db: AsyncSession, tenant_id: int, order_id: int, data: OrderReturnsCreate) -> list[dict]:
    """保存した時の戻し先と単価を返す。何も書かない。"""
    order = await _read_order(db, order_id)
    _, planned = await _plan(db, tenant_id, order, data)
    new_rows = _new_rows(planned)
    lines = []
    for p in planned:
        product_id, condition, unit, bundle = p.key or (None, None, None, None)
        row = p.row or {}
        lines.append({
            "allocation_id": p.allocation["id"],
            "disposition": p.disposition,
            "is_loose": p.is_loose,
            "target": "none" if not p.restocks else "new" if p.row is None else "existing",
            "own_inventory_id": row.get("id"),
            "status": row.get("status"),
            "condition": condition,
            "unit": unit,
            "bundle_size": bundle,
            "unit_cost": p.allocation["unit_cost"],
            "current_unit_price": row.get("unit_price"),
            "new_unit_price": new_rows[p.key] if p.restocks and p.row is None else p.new_price,
            "add_quantity": p.line.quantity if p.restocks else 0,
        })
    return lines


async def create_returns(
    db: AsyncSession, tenant_id: int, order_id: int, data: OrderReturnsCreate, *, actor_user_id: int,
    audit: Audit = record_audit_log,
) -> None:
    """検品の結果を保存し、戻す分だけ自社在庫を増やす。"""
    order = await order_flow._lock_order(db, order_id)
    _, planned = await _plan(db, tenant_id, order, data)

    created: dict[tuple, int] = {}
    new_rows = _new_rows(planned)
    for key in sorted(new_rows, key=_key_order):
        try:
            created[key] = await own_inventory_svc.ensure_variant_row(
                db, tenant_id, *key, new_rows[key], actor_user_id=actor_user_id, audit=audit,
            )
        except LookupError as exc:  # 作ろうとした行が、ぶつかった後に見つからない
            raise OrderFlowError("order_return_stale") from exc
    targets = {id(p): p.row["id"] if p.row is not None else created[p.key] for p in planned if p.restocks}
    own_ids = sorted(set(targets.values()))
    if len(await order_flow._lock_own_rows(db, tenant_id, own_ids)) != len(own_ids):
        raise OrderFlowError("order_return_stale")  # 鍵を取る前に戻し先の行が消えた
    await order_flow._order_allocations(db, order_id, lock=True)
    _check_limit(await _load_allocations(db, order_id), await _load_returns(db, order_id), planned)

    records = []
    for p in planned:
        own_id = targets.get(id(p))
        if own_id is not None:
            await restock_qty(db, own_id, p.line.quantity, tenant_id)
        return_id = (await db.execute(
            text(
                "INSERT INTO order_item_returns (allocation_id, quantity, disposition, restock_condition,"
                " restock_own_inventory_id, inspected_by, note, is_loose) VALUES (:allocation_id, :quantity,"
                " :disposition, :condition, :own_id, :user, :note, :is_loose) RETURNING id"
            ),
            {
                "allocation_id": p.allocation["id"], "quantity": p.line.quantity, "disposition": p.disposition,
                "condition": p.key[1] if p.restocks else None, "own_id": own_id, "user": actor_user_id,
                "note": p.line.note or None, "is_loose": p.is_loose,
            },
        )).scalar_one()
        records.append({"id": return_id, "disposition": p.disposition, "quantity": p.line.quantity})

    await order_flow._audit(
        audit, db, tenant_id, actor_user_id, "return_inspect", order, before=order["status"],
        after=order["status"], returns=records,
    )


async def void_return(
    db: AsyncSession, tenant_id: int, order_id: int, return_id: int, *, actor_user_id: int,
    audit: Audit = record_audit_log,
) -> None:
    """検品を取り消す（行は消さず印を付ける）。戻した数が今も空いている時だけ。"""
    order = await order_flow._lock_order(db, order_id)
    if order["status"] != TROUBLE:
        raise OrderFlowError("order_status_not_allowed")
    record = next((r for r in await _load_returns(db, order_id) if r["id"] == return_id), None)
    if record is None:
        raise OrderFlowError("not_found:order_item_return", 404)
    if record["voided_at"] is not None:
        raise OrderFlowError("order_return_already_voided")
    if record["restock_own_inventory_id"] is not None:
        try:
            await unrestock_qty(db, record["restock_own_inventory_id"], record["quantity"], tenant_id)
        except ValueError as exc:
            raise OrderFlowError("order_return_void_short") from exc
    await db.execute(
        text("UPDATE order_item_returns SET voided_at = NOW(), voided_by = :user WHERE id = :id"),
        {"user": actor_user_id, "id": return_id},
    )
    await order_flow._audit(
        audit, db, tenant_id, actor_user_id, "return_void", order, before=order["status"], after=order["status"],
        returns=[{"id": return_id, "disposition": record["disposition"], "quantity": record["quantity"]}],
    )
