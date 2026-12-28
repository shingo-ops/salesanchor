"""見積と請求書の商品行の仕入元の控え（invoice-order-link 便1-API）。確認・保存・写し・読み出し・知らせ。

この部品は commit しない。呼ぶ側が commit と会社の付け直し（ADR-072）をする。
表は各社の quote_item_sources / invoice_item_sources（search_path が会社の部屋を指す）。
仕入元の行の今の値は在庫表と同じ部品（read_inventory_view）から読む。
仕入元名・払いは、ログと監査の本文に書かない。
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.inventory_sources import SOURCE_KIND_FEED, SOURCE_KIND_OWN

SOURCE_KIND_MANUAL = "C_manual"
OWN_ROW_PREFIX = "own-"
# 自社の行は在庫表に提供者の名前が無い（画面が決める）。控えの名前は空にできないので固定の呼び名を入れる
OWN_SOURCE_NAME = "自社在庫"
MAX_SOURCES_PER_ITEM = 20
_INT_MAX = 2147483647

# 見積と請求書の違いは、控えの表と商品行の表と親の列だけ
_KINDS = {
    "quote": ("quote_item_sources", "quote_item_id"),
    "invoice": ("invoice_item_sources", "invoice_item_id"),
}
_COPY_COLUMNS = (
    "source_kind", "supplier_id", "own_inventory_id", "source_name", "quantity", "unit_cost",
    "feed_row_id", "feed_posted_at", "unit", "bundle_size", "sort_order",
)


# ---------------------------------------------------------------------------
# 送る形・返す形
# ---------------------------------------------------------------------------


class ManualSourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier_id: int | None = Field(default=None, ge=1, description="登録済みの仕入元")
    source_name: str | None = Field(default=None, max_length=255, description="登録の無い相手の名前")
    unit_cost: int | None = Field(default=None, ge=0, le=_INT_MAX, description="払い（円）。空可")

    @model_validator(mode="after")
    def _has_target(self):
        if self.source_name is not None:
            self.source_name = self.source_name.strip() or None
        if self.supplier_id is None and self.source_name is None:
            raise ValueError("supplier_id_or_source_name_required")
        return self


class ItemSourceInput(BaseModel):
    """仕入元1つの指定。source_id / row_id / manual のうちちょうど1つと quantity。"""

    model_config = ConfigDict(extra="forbid")
    source_id: int | None = Field(default=None, ge=1, description="控えてある行をそのまま残す")
    row_id: str | None = Field(default=None, min_length=1, max_length=64, description="在庫表の行の番号")
    manual: ManualSourceInput | None = Field(default=None, description="在庫表に無い仕入元")
    quantity: int = Field(ge=1, le=_INT_MAX, description="この仕入元から取る数")

    @model_validator(mode="after")
    def _exactly_one(self):
        if sum(v is not None for v in (self.source_id, self.row_id, self.manual)) != 1:
            raise ValueError("exactly_one_of_source_id_row_id_manual")
        return self


class AllocationInput(BaseModel):
    """仕入れ中の割り当て1つの指定（便2）。id / row_id / manual のうちちょうど1つと quantity。"""

    model_config = ConfigDict(extra="forbid")
    id: int | None = Field(default=None, ge=1, description="今ある割り当てをそのまま残す（番号は変わらない）")
    row_id: str | None = Field(default=None, min_length=1, max_length=64, description="在庫表の行の番号")
    manual: ManualSourceInput | None = Field(default=None, description="在庫表に無い仕入元")
    quantity: int = Field(ge=1, le=_INT_MAX, description="この仕入元から取る数")
    unit_cost: int | None = Field(
        default=None, ge=0, le=_INT_MAX, description="払い（円）。送った時だけ書き換える。null は空にする",
    )

    @model_validator(mode="after")
    def _exactly_one(self):
        if sum(v is not None for v in (self.id, self.row_id, self.manual)) != 1:
            raise ValueError("exactly_one_of_id_row_id_manual")
        return self

    def as_source(self) -> ItemSourceInput:
        return ItemSourceInput(source_id=self.id, row_id=self.row_id, manual=self.manual, quantity=self.quantity)


class SourceChange(BaseModel):
    """下書きの請求書の知らせ。code ごとの value は今の値（gone・product は無し）。"""

    code: str
    value: int | str | None = None


class ItemSourceResponse(BaseModel):
    id: int
    source_kind: str
    supplier_id: int | None
    own_inventory_id: int | None
    source_name: str | None
    quantity: int
    unit_cost: int | None
    unit: str | None
    bundle_size: int | None
    feed_posted_at: datetime | None
    changes: list[SourceChange] = []


# ---------------------------------------------------------------------------
# 在庫の今の値
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Item:
    """確かめる相手の商品行。"""

    product_id: int | None
    condition: str | None
    unit: str | None
    bundle_size: int | None
    quantity: int
    unit_price: Any


@dataclass(frozen=True)
class StockRow:
    """在庫の今の行（仕入元の行か自社の行）。"""

    kind: str
    row_id: str
    product_id: int
    condition: str
    unit: str | None
    bundle_size: int | None
    quantity: int | None  # 仕入元の行は空があり得る。自社の行は利用可能数
    unit_cost: int | None
    supplier_id: int | None = None
    name: str = ""
    posted_at: datetime | None = None
    own_inventory_id: int | None = None
    active: bool = True


def _round(value: Any) -> int | None:
    from app.routers.inventory_offers import round_half_up

    return None if value is None else round_half_up(value)


async def load_feed_rows(db: AsyncSession, tenant_id: int, row_ids: set[str]) -> dict[str, StockRow]:
    """在庫表に今出ている仕入元の行を番号で読む。出ていない番号は入らない。"""
    if not row_ids:
        return {}
    from app.routers.inventory_offers import load_bundle_sizes, read_inventory_view

    view = await read_inventory_view(db, tenant_id, row_keys=sorted(row_ids), per_page=len(row_ids))
    bundles = await load_bundle_sizes(db, tenant_id, view.page_rows)
    found: dict[str, StockRow] = {}
    for row in view.page_rows:
        if row.get("source_kind") != SOURCE_KIND_FEED:
            continue
        key = str(row["row_key"])
        supplier_id = row.get("supplier_id")
        found[key] = StockRow(
            kind=SOURCE_KIND_FEED, row_id=key, product_id=int(row["product_id"]),
            condition=str(row.get("condition") or ""), unit=row.get("unit_canonical") or None,
            bundle_size=bundles.get(key), quantity=_round(row.get("qty_num")),
            unit_cost=_round(row.get("price_num")),
            supplier_id=None if supplier_id is None else int(supplier_id),
            name=row.get("provider") or "", posted_at=row.get("posted_ts"),
        )
    return found


async def load_own_rows(db: AsyncSession, tenant_id: int, own_ids: set[int]) -> dict[int, StockRow]:
    """自社在庫の行（販売中でなくても読む。active で分かる）。"""
    if not own_ids:
        return {}
    rows = (await db.execute(
        text(
            "SELECT id, product_id, condition, unit, bundle_size, unit_price, available_qty, status "
            "FROM own_inventory WHERE tenant_id = :tid AND id = ANY(:ids)"
        ),
        {"tid": tenant_id, "ids": sorted(own_ids)},
    )).mappings().all()
    return {
        int(r["id"]): StockRow(
            kind=SOURCE_KIND_OWN, row_id=f"{OWN_ROW_PREFIX}{r['id']}", product_id=int(r["product_id"]),
            condition=str(r["condition"] or ""), unit=r["unit"] or None, bundle_size=r["bundle_size"],
            quantity=int(r["available_qty"]), unit_cost=_round(r["unit_price"]),
            own_inventory_id=int(r["id"]), name=OWN_SOURCE_NAME, active=r["status"] == "active",
        )
        for r in rows
    }


def _own_id_of(row_id: str) -> int | None:
    tail = row_id.removeprefix(OWN_ROW_PREFIX)
    if not row_id.startswith(OWN_ROW_PREFIX) or not tail.isascii() or not tail.isdigit():
        return None
    value = int(tail)
    return value if value <= _INT_MAX else None


async def _load_suppliers(db: AsyncSession, supplier_ids: set[int]) -> dict[int, tuple[str, bool]]:
    if not supplier_ids:
        return {}
    rows = (await db.execute(
        text("SELECT id, name, is_active FROM public.suppliers WHERE id = ANY(:ids)"),
        {"ids": sorted(supplier_ids)},
    )).mappings().all()
    return {int(r["id"]): (r["name"] or "", r["is_active"] is True) for r in rows}


class Stock:
    """1回の要求で使う在庫の値をまとめて読んだもの。"""

    def __init__(self, feed: dict[str, StockRow], own: dict[int, StockRow], suppliers: dict[int, tuple[str, bool]]):
        self.feed = feed
        self.own = own
        self.suppliers = suppliers

    @classmethod
    async def load(
        cls, db: AsyncSession, tenant_id: int, *, inputs: Sequence[ItemSourceInput] = (),
        stored: Sequence[dict] = (),
    ) -> "Stock":
        feed_ids: set[str] = set()
        own_ids: set[int] = set()
        supplier_ids: set[int] = set()
        for source in inputs:
            if source.row_id is not None:
                own_id = _own_id_of(source.row_id)
                if own_id is not None:
                    own_ids.add(own_id)
                else:
                    feed_ids.add(source.row_id)
            elif source.manual is not None and source.manual.supplier_id is not None:
                supplier_ids.add(source.manual.supplier_id)
        for row in stored:
            if row["feed_row_id"] is not None:
                feed_ids.add(str(row["feed_row_id"]))
            if row["own_inventory_id"] is not None:
                own_ids.add(int(row["own_inventory_id"]))
        feed = await load_feed_rows(db, tenant_id, feed_ids)
        supplier_ids.update(r.supplier_id for r in feed.values() if r.supplier_id is not None)
        return cls(feed, await load_own_rows(db, tenant_id, own_ids), await _load_suppliers(db, supplier_ids))


# ---------------------------------------------------------------------------
# 確認
# ---------------------------------------------------------------------------


def _refuse(code: str) -> HTTPException:
    return HTTPException(status_code=409, detail=code)


def _check_match(item: Item, row: StockRow) -> None:
    """D33・D53: 商品と状態が商品行と同じで、まとめの数が同じ、単位は両方ある時だけ同じ。"""
    if item.product_id is None or row.product_id != item.product_id or row.condition != (item.condition or ""):
        raise _refuse("item_source_not_allowed")
    if row.bundle_size != item.bundle_size or (row.unit and item.unit and row.unit != item.unit):
        raise _refuse("item_source_unit_mismatch")


def _check_quantity(quantity: int, row: StockRow) -> None:
    if row.quantity is not None and quantity > row.quantity:
        raise _refuse("item_source_quantity_over")


def _current_row(stock: Stock, source_row: dict) -> StockRow | None:
    if source_row["source_kind"] == SOURCE_KIND_OWN:
        return stock.own.get(int(source_row["own_inventory_id"]))
    if source_row["source_kind"] == SOURCE_KIND_FEED:
        return stock.feed.get(str(source_row["feed_row_id"]))
    return None


def _find_row(stock: Stock, row_id: str) -> StockRow:
    own_id = _own_id_of(row_id)
    row = stock.own.get(own_id) if own_id is not None else stock.feed.get(row_id)
    if row is None:
        raise _refuse("item_source_row_gone")
    return row


def _new_from_row(item: Item, row: StockRow, quantity: int, stock: Stock) -> dict:
    name = row.name
    if row.kind == SOURCE_KIND_OWN:
        if not row.active:
            raise _refuse("item_source_not_allowed")
    else:
        # 仕入元の番号が無い行は控えられない。無効の仕入元は新しく選べない（D49）
        supplier = stock.suppliers.get(row.supplier_id) if row.supplier_id is not None else None
        if supplier is None or not supplier[1]:
            raise _refuse("item_source_not_allowed")
        name = name or supplier[0]
    _check_match(item, row)
    _check_quantity(quantity, row)
    return {
        "source_kind": row.kind, "supplier_id": row.supplier_id, "own_inventory_id": row.own_inventory_id,
        "source_name": name, "quantity": quantity, "unit_cost": row.unit_cost,
        "feed_row_id": row.row_id if row.kind == SOURCE_KIND_FEED else None,
        "feed_posted_at": row.posted_at, "unit": row.unit, "bundle_size": row.bundle_size,
    }


def _new_manual(source: ItemSourceInput, stock: Stock) -> dict:
    manual = source.manual
    assert manual is not None  # 呼ぶ側が source_id・row_id でないことを確かめている
    name = manual.source_name
    if manual.supplier_id is not None:
        supplier = stock.suppliers.get(manual.supplier_id)
        if supplier is None or not supplier[1]:
            raise _refuse("item_source_not_allowed")
        name = supplier[0]
    if not name or not name.strip():
        raise _refuse("item_source_not_allowed")
    return {
        "source_kind": SOURCE_KIND_MANUAL, "supplier_id": manual.supplier_id, "own_inventory_id": None,
        "source_name": name, "quantity": source.quantity, "unit_cost": manual.unit_cost,
        "feed_row_id": None, "feed_posted_at": None, "unit": None, "bundle_size": None,
    }


def _kept(item: Item, source: ItemSourceInput, stored: dict, stock: Stock) -> dict:
    """控えてある行をそのまま残す。数を増やす時だけ元の行で確かめ直す（払いは引き直さない）。"""
    if source.quantity > stored["quantity"] and stored["source_kind"] != SOURCE_KIND_MANUAL:
        row = _current_row(stock, stored)
        if row is None:
            raise _refuse("item_source_row_gone")
        if not row.active:
            raise _refuse("item_source_not_allowed")
        _check_match(item, row)
        _check_quantity(source.quantity, row)
    return {**{c: stored[c] for c in _COPY_COLUMNS if c != "sort_order"}, "id": stored["id"], "quantity": source.quantity}


def _identity(row: dict) -> tuple:
    if row["source_kind"] == SOURCE_KIND_OWN:
        return ("own", int(row["own_inventory_id"]))
    if row["source_kind"] == SOURCE_KIND_FEED:
        return ("feed", str(row["feed_row_id"]))
    if row["supplier_id"] is not None:
        return ("supplier", int(row["supplier_id"]))
    return ("name", row["source_name"])


def own_ids_of(inputs: Sequence[AllocationInput]) -> set[int]:
    """指定のうち、自社在庫の行を指す番号（行の鍵を先に取るために使う）。"""
    found = (_own_id_of(s.row_id) for s in inputs if s.row_id is not None)
    return {own_id for own_id in found if own_id is not None}


def resolve_allocations(
    item: Item, inputs: list[AllocationInput], stock: Stock, *, stored: Sequence[dict],
) -> list[dict]:
    """仕入れ中の割り当ての入れ替えの確かめ（D33・D53・D54）。

    足す・選び直す・数を増やす時だけ在庫を確かめる。自社の行の残りには、この商品行の割り当てが
    自分で取り置いている数を足して比べる。払いは送られた時だけ書き換える。
    """
    held: dict[int, int] = {}
    for row in stored:
        if row["own_inventory_id"] is not None:
            own_id = int(row["own_inventory_id"])
            held[own_id] = held.get(own_id, 0) + row["reserved_qty"]
    own = {
        own_id: replace(row, quantity=(row.quantity or 0) + held.get(own_id, 0))
        for own_id, row in stock.own.items()
    }
    resolved, _ = resolve_sources(
        item, [s.as_source() for s in inputs], Stock(stock.feed, own, stock.suppliers),
        stored=stored, creating=False, require_price=False,
    )
    if sum(r["quantity"] for r in resolved) > item.quantity:
        raise _refuse("item_source_total_over")
    for source, values in zip(inputs, resolved):
        if "unit_cost" in source.model_fields_set:
            values["unit_cost"] = source.unit_cost
    return resolved


def resolve_sources(
    item: Item, inputs: list[ItemSourceInput], stock: Stock, *, stored: Sequence[dict] = (), creating: bool,
    require_price: bool = True,
) -> tuple[list[dict], Item]:
    """送られた仕入元を確かめ、控える値と（作る時は）商品行の単位・まとめの数を返す。1つでも外れたら例外。"""
    if not inputs:
        return [], item
    if require_price and not item.unit_price:
        raise _refuse("item_price_required")
    if creating:
        first = next((s.row_id for s in inputs if s.row_id is not None), None)
        if first is not None:
            row = _find_row(stock, first)
            item = Item(item.product_id, item.condition, row.unit, row.bundle_size, item.quantity, item.unit_price)
    stored_by_id = {int(r["id"]): r for r in stored}
    resolved: list[dict] = []
    seen: set[tuple] = set()
    for source in inputs:
        if source.source_id is not None:
            current = stored_by_id.get(source.source_id)
            if current is None:
                raise _refuse("item_source_not_allowed")
            values = _kept(item, source, current, stock)
        elif source.row_id is not None:
            values = _new_from_row(item, _find_row(stock, source.row_id), source.quantity, stock)
        else:
            values = _new_manual(source, stock)
        key = _identity(values)
        if key in seen:
            raise _refuse("item_source_duplicate")
        seen.add(key)
        resolved.append(values)
    return resolved, item


def check_issue(item: Item, stored: list[dict], stock: Stock) -> None:
    """発行の時の確かめ（D32・D33）。払いは引き直さない。投稿が消えた控えはそのまま通す。"""
    if not stored:
        return
    if not item.unit_price:
        raise _refuse("item_price_required")
    if sum(r["quantity"] for r in stored) > item.quantity:
        raise _refuse("item_source_total_over")
    for source in stored:
        row = _current_row(stock, source)
        if source["source_kind"] == SOURCE_KIND_OWN:
            if row is None:
                raise _refuse("item_source_row_gone")
            if not row.active:
                raise _refuse("item_source_not_allowed")
        if row is not None:
            _check_match(item, row)


# ---------------------------------------------------------------------------
# 保存・写し・読み出し
# ---------------------------------------------------------------------------


async def insert_sources(db: AsyncSession, kind: str, item_id: int, sources: list[dict], *, start: int = 0) -> None:
    table, parent = _KINDS[kind]
    columns = ", ".join(_COPY_COLUMNS)
    binds = ", ".join(f":{c}" for c in _COPY_COLUMNS)
    for index, source in enumerate(sources):
        await db.execute(
            text(f"INSERT INTO {table} ({parent}, {columns}) VALUES (:item_id, {binds})"),
            {**{c: source.get(c) for c in _COPY_COLUMNS}, "sort_order": source.get("sort_order", start + index),
             "item_id": item_id},
        )


async def replace_sources(db: AsyncSession, kind: str, item_id: int, resolved: list[dict], stored: list[dict]) -> None:
    """商品行の控えを全部入れ替える。残す行（id あり）は番号を変えず、数と順だけ直す。"""
    table, parent = _KINDS[kind]
    keep = {int(r["id"]) for r in resolved if "id" in r}
    drop = [int(r["id"]) for r in stored if int(r["id"]) not in keep]
    if drop:
        await db.execute(
            text(f"DELETE FROM {table} WHERE {parent} = :item_id AND id = ANY(:ids)"),
            {"item_id": item_id, "ids": drop},
        )
    for index, source in enumerate(resolved):
        if "id" in source:
            await db.execute(
                text(
                    f"UPDATE {table} SET quantity = :q, sort_order = :s, updated_at = NOW() "
                    f"WHERE id = :id AND {parent} = :item_id"
                ),
                {"q": source["quantity"], "s": index, "id": source["id"], "item_id": item_id},
            )
        else:
            await insert_sources(db, kind, item_id, [{**source, "sort_order": index}])


async def copy_quote_sources(db: AsyncSession, quote_item_id: int, invoice_item_id: int) -> None:
    """見積の商品行の控えを、請求書の商品行へ全項目写す。払いと数は引き直さない（D20）。"""
    columns = ", ".join(_COPY_COLUMNS)
    await db.execute(
        text(
            f"INSERT INTO invoice_item_sources (invoice_item_id, {columns}) "
            f"SELECT :iid, {columns} FROM quote_item_sources WHERE quote_item_id = :qid ORDER BY sort_order, id"
        ),
        {"iid": invoice_item_id, "qid": quote_item_id},
    )


async def load_sources(db: AsyncSession, kind: str, item_ids: list[int]) -> dict[int, list[dict]]:
    if not item_ids:
        return {}
    table, parent = _KINDS[kind]
    columns = ", ".join(_COPY_COLUMNS)
    placeholders = ", ".join(f":i{n}" for n in range(len(item_ids)))
    rows = (await db.execute(
        text(
            f"SELECT id, {parent} AS item_id, {columns} FROM {table} "
            f"WHERE {parent} IN ({placeholders}) ORDER BY sort_order, id"
        ),
        {f"i{n}": item_id for n, item_id in enumerate(item_ids)},
    )).mappings().all()
    grouped: dict[int, list[dict]] = {}
    for row in rows:
        grouped.setdefault(int(row["item_id"]), []).append(dict(row))
    return grouped


def _changes(item: Item, source: dict, stock: Stock) -> list[SourceChange]:
    """知らせ（D22・D38）。手入力の控えには付けない。"""
    if source["source_kind"] == SOURCE_KIND_MANUAL:
        return []
    row = _current_row(stock, source)
    if row is None or not row.active:
        return [SourceChange(code="gone")]
    found: list[SourceChange] = []
    if row.unit_cost != source["unit_cost"]:
        found.append(SourceChange(code="price", value=row.unit_cost))
    if row.quantity is not None and source["quantity"] > row.quantity:
        found.append(SourceChange(code="quantity", value=row.quantity))
    if (row.unit or None) != (source["unit"] or None):
        found.append(SourceChange(code="unit", value=row.unit))
    if row.bundle_size != source["bundle_size"]:
        found.append(SourceChange(code="bundle_size", value=row.bundle_size))
    if row.product_id != item.product_id:
        found.append(SourceChange(code="product"))
    if row.condition != (item.condition or ""):
        found.append(SourceChange(code="condition", value=row.condition))
    return found


async def attach_sources(
    db: AsyncSession, tenant_id: int, kind: str, items: list[dict], *, with_changes: bool = False,
) -> list[dict]:
    """詳細の応答の商品行に sources を付ける。名前を出さない設定の会社では名前と番号を消す（D39・D23）。"""
    grouped = await load_sources(db, kind, [i["id"] for i in items])
    if not grouped:
        return [{**item, "sources": []} for item in items]
    show_names = (await load_supplier_name_settings(db, tenant_id))[0]
    stock = None
    if with_changes:
        stock = await Stock.load(db, tenant_id, stored=[s for rows in grouped.values() for s in rows])
    result = []
    for item in items:
        target = Item(
            item["product_id"], item["condition"], item["unit"], item["bundle_size"],
            item["quantity"], item["unit_price"],
        )
        responses = []
        for source in grouped.get(item["id"], []):
            responses.append(ItemSourceResponse(
                id=source["id"], source_kind=source["source_kind"],
                supplier_id=source["supplier_id"] if show_names else None,
                own_inventory_id=source["own_inventory_id"] if show_names else None,
                source_name=source["source_name"] if show_names else None,
                quantity=source["quantity"], unit_cost=source["unit_cost"], unit=source["unit"],
                bundle_size=source["bundle_size"], feed_posted_at=source["feed_posted_at"],
                changes=_changes(target, source, stock) if stock is not None else [],
            ))
        result.append({**item, "sources": responses})
    return result


async def load_supplier_name_settings(db: AsyncSession, tenant_id: int) -> tuple[bool, bool]:
    """(請求書の側で仕入元名を出すか, 受注管理の側で出すか)。行が無ければ最初の値（出す）。"""
    row = (await db.execute(
        text(
            "SELECT invoice_show_supplier_names, orders_show_supplier_names "
            "FROM public.tenant_settings WHERE tenant_id = :tid"
        ),
        {"tid": tenant_id},
    )).first()
    if row is None:
        return True, True
    return bool(row[0]), bool(row[1])
