"""自社在庫（own_inventory）の読み書きと CSV の処理（own-inventory-menu 便1）。

設計: docs/handoff/own-inventory-menu/design.md §4・§5。
下見と確定は同じ関数（parse_csv → build_plan）で判定する。
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, UploadFile
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.own_inventory import INT_MAX, PRICE_MAX
from app.services.gemini_raw_copy_v102_product_first import FLAG_SINGLE_CANONICAL
from app.services.tcg_condition_review_svc import not_excluded_condition_sql

UNIQUE_INDEX = "uq_own_inventory_product_condition"
PRODUCT_FK = "own_inventory_product_id_fkey"

_SELECT = """
    SELECT oi.id, oi.tenant_id, oi.product_id,
           prod.product_code, prod.name AS product_name_ja, prod.name_en AS product_name_en,
           oi.physical_qty, oi.reserved_qty, oi.available_qty,
           oi.unit_price, oi.condition, oi.status,
           oi.note_ja, oi.note_en, oi.antique_ledger_id,
           oi.created_at, oi.updated_at
    FROM own_inventory oi
    LEFT JOIN public.products prod ON prod.id = oi.product_id
"""

CSV_COLUMNS = [
    "product_id", "product_code", "product_name", "condition", "physical_qty",
    "unit_price", "status", "note_ja", "note_en",
]
_REQUIRED_COLUMNS = [c for c in CSV_COLUMNS if c != "product_name"]
MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_CSV_ROWS = 5000
_STATUSES = ("active", "inactive", "sold_out")
_NOTE_MAX = 5000
_CONDITION_MAX = 50
_VALUE_MAX = 50

# 数式の無害化: 足す・外すを必ず対にする（design §5）
_FORMULA = re.compile(r"^'*[=+\-@\t\r]")
_ESCAPED = re.compile(r"^'+[=+\-@\t\r]")
_INT = re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)")
_PRICE = re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?")


# ── 読み取り ────────────────────────────────────────────────────────────────


def _like_pattern(search: str) -> str:
    escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def list_rows(
    db: AsyncSession,
    tenant_id: int,
    *,
    limit: int,
    offset: int,
    status_filter: str | None,
    search: str | None,
) -> list[dict[str, Any]]:
    conditions = ["oi.tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit, "offset": offset}
    if status_filter:
        conditions.append("oi.status = :status_filter")
        params["status_filter"] = status_filter
    if search:
        columns = ("prod.name", "prod.name_en", "prod.product_code", "oi.condition")
        conditions.append("(" + " OR ".join(f"{c} ILIKE :q ESCAPE '\\'" for c in columns) + ")")
        params["q"] = _like_pattern(search)
    result = await db.execute(
        text(f"{_SELECT} WHERE {' AND '.join(conditions)} ORDER BY oi.id DESC LIMIT :limit OFFSET :offset"),
        params,
    )
    return [dict(row) for row in result.mappings().all()]


async def get_row(db: AsyncSession, tenant_id: int, own_inventory_id: int) -> dict[str, Any] | None:
    result = await db.execute(
        text(f"{_SELECT} WHERE oi.id = :id AND oi.tenant_id = :tenant_id"),
        {"id": own_inventory_id, "tenant_id": tenant_id},
    )
    row = result.mappings().first()
    return dict(row) if row else None


async def lock_row(db: AsyncSession, tenant_id: int, own_inventory_id: int) -> dict[str, Any] | None:
    result = await db.execute(
        text(
            "SELECT id, tenant_id, product_id, physical_qty, reserved_qty, unit_price, condition,"
            " status, note_ja, note_en, antique_ledger_id"
            " FROM own_inventory WHERE id = :id AND tenant_id = :tenant_id FOR UPDATE"
        ),
        {"id": own_inventory_id, "tenant_id": tenant_id},
    )
    row = result.mappings().first()
    return dict(row) if row else None


async def product_is_visible(db: AsyncSession, product_id: int) -> bool:
    """この接続（会社の見え方の制限つき）から商品が見えるか。"""
    result = await db.execute(
        text("SELECT 1 FROM public.products WHERE id = :id"), {"id": product_id}
    )
    return result.first() is not None


async def condition_options(db: AsyncSession, tenant_id: int) -> list[str]:
    """状態の選択肢。有効・配信対象・単品の目印でないもの。同じ名前は1つ。"""
    result = await db.execute(
        text(
            "SELECT c.canonical FROM public.line_conditions c"
            " WHERE c.is_active = TRUE"
            f" AND {not_excluded_condition_sql('c')}"
            " AND c.canonical <> :flag_single"
            " AND (c.tenant_id IS NULL OR c.tenant_id = :tenant_id)"
            " GROUP BY c.canonical"
            " ORDER BY MIN(c.priority) NULLS LAST, c.canonical"
        ),
        {"tenant_id": tenant_id, "flag_single": FLAG_SINGLE_CANONICAL},
    )
    return [row[0] for row in result.fetchall()]


# ── 整合性の誤りの見分け ────────────────────────────────────────────────────


def integrity_http_error(exc: IntegrityError) -> HTTPException | None:
    """重複と「商品が無い」だけを画面向けの失敗にする。ほかは None（そのまま上げる）。"""
    message = str(exc.orig)
    if UNIQUE_INDEX in message:
        return HTTPException(status_code=409, detail="duplicate:own_inventory")
    if PRODUCT_FK in message:
        return HTTPException(status_code=404, detail="not_found:product")
    return None


# ── CSV 書き出し ────────────────────────────────────────────────────────────


def escape_cell(value: str) -> str:
    return "'" + value if _FORMULA.match(value) else value


def unescape_cell(value: str) -> str:
    return value[1:] if _ESCAPED.match(value) else value


async def export_csv(db: AsyncSession, tenant_id: int) -> bytes:
    result = await db.execute(
        text(f"{_SELECT} WHERE oi.tenant_id = :tenant_id ORDER BY oi.id"),
        {"tenant_id": tenant_id},
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_COLUMNS)
    for row in result.mappings().all():
        writer.writerow([
            row["product_id"],
            escape_cell(row["product_code"] or ""),
            escape_cell(row["product_name_ja"] or ""),
            escape_cell(row["condition"] or ""),
            row["physical_qty"],
            "" if row["unit_price"] is None else str(row["unit_price"]),
            row["status"],
            escape_cell(row["note_ja"] or ""),
            escape_cell(row["note_en"] or ""),
        ])
    return buf.getvalue().encode("utf-8-sig")


# ── CSV 取り込み ────────────────────────────────────────────────────────────


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


async def read_upload(file: UploadFile) -> bytes:
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(status_code=422, detail="own_inventory_csv_not_csv")
    raw = await file.read(MAX_CSV_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=422, detail="own_inventory_csv_empty")
    if len(raw) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="own_inventory_csv_too_large")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="own_inventory_csv_not_utf8") from exc
    if "\x00" in content:
        raise HTTPException(status_code=422, detail="own_inventory_csv_not_csv")
    return raw


def _error(row: int, code: str, column: str, value: str = "") -> dict[str, Any]:
    return {"row": row, "code": code, "column": column, "value": value[:_VALUE_MAX]}


def parse_csv(raw: bytes) -> tuple[list[tuple[int, dict[str, str]]], list[dict[str, Any]]]:
    """(行番号, 列名→値) の一覧と、ファイル全体の誤りを返す。空の行は飛ばす。"""
    try:
        records = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    except csv.Error as exc:
        raise HTTPException(status_code=422, detail="own_inventory_csv_not_csv") from exc
    header = [name.strip() for name in records[0]] if records else []
    missing = [c for c in _REQUIRED_COLUMNS if c not in header]
    if missing:
        return [], [_error(1, "missing_columns", ",".join(missing))]
    rows: list[tuple[int, dict[str, str]]] = []
    for number, record in enumerate(records[1:], start=2):
        if not any(cell.strip() for cell in record):
            continue
        cells = {name: (record[i] if i < len(record) else "") for i, name in enumerate(header)}
        rows.append((number, cells))
    if len(rows) > MAX_CSV_ROWS:
        return [], [_error(MAX_CSV_ROWS + 2, "too_many_rows", "")]
    return rows, []


@dataclass
class ImportPlan:
    total: int = 0
    inserts: list[dict[str, Any]] = field(default_factory=list)
    updates: list[tuple[dict[str, Any], dict[str, Any]]] = field(default_factory=list)
    unchanged: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)


def _product_id_cell(value: str) -> int | None:
    if len(value) > 10 or not re.fullmatch(r"[0-9]+", value):
        return None
    number = int(value)
    return number if 1 <= number <= INT_MAX else None


def _qty_cell(value: str) -> int | None:
    if len(value) > 20 or not _INT.fullmatch(value):
        return None
    number = int(value.replace(",", ""))
    return number if number <= INT_MAX else None


def _price_cell(value: str) -> tuple[bool, Decimal | None]:
    if value == "":
        return True, None
    if len(value) > 30 or not _PRICE.fullmatch(value):
        return False, None
    number = Decimal(value.replace(",", ""))
    return (True, number) if number <= PRICE_MAX else (False, None)


async def _load_products(
    db: AsyncSession, rows: list[tuple[int, dict[str, str]]]
) -> tuple[dict[int, str | None], dict[str, int]]:
    """CSV が指す商品をまとめて引く（id→商品番号、商品番号→id）。"""
    ids = {pid for _, c in rows if (pid := _product_id_cell(c["product_id"].strip())) is not None}
    codes = {code for _, c in rows if (code := unescape_cell(c["product_code"]).strip())}
    if not ids and not codes:
        return {}, {}
    result = await db.execute(
        text(
            "SELECT prod.id, prod.product_code FROM public.products prod"
            " WHERE prod.id = ANY(CAST(:ids AS integer[])) OR prod.product_code = ANY(CAST(:codes AS text[]))"
        ),
        {"ids": sorted(ids), "codes": sorted(codes)},
    )
    by_id: dict[int, str | None] = {}
    by_code: dict[str, int] = {}
    for product_id, code in result.fetchall():
        by_id[product_id] = code
        if code:
            by_code[code] = product_id
    return by_id, by_code


async def _load_existing(
    db: AsyncSession, tenant_id: int, *, lock: bool
) -> dict[tuple[int, str | None], dict[str, Any]]:
    suffix = " FOR UPDATE" if lock else ""
    result = await db.execute(
        text(
            "SELECT id, product_id, physical_qty, reserved_qty, unit_price, condition, status, note_ja, note_en"
            f" FROM own_inventory WHERE tenant_id = :tenant_id ORDER BY id{suffix}"
        ),
        {"tenant_id": tenant_id},
    )
    return {(row["product_id"], row["condition"]): dict(row) for row in result.mappings().all()}


def _same(old: dict[str, Any], new: dict[str, Any]) -> bool:
    return (
        old["physical_qty"] == new["physical_qty"]
        and old["unit_price"] == new["unit_price"]
        and old["status"] == new["status"]
        and (old["note_ja"] or None) == new["note_ja"]
        and (old["note_en"] or None) == new["note_en"]
    )


async def build_plan(db: AsyncSession, tenant_id: int, raw: bytes, *, lock: bool) -> ImportPlan:
    """下見と確定が共通で使う判定。lock=True は既存の行を id 順に押さえてから判定する。"""
    rows, file_errors = parse_csv(raw)
    plan = ImportPlan(total=len(rows), errors=list(file_errors))
    existing = await _load_existing(db, tenant_id, lock=lock)
    if file_errors:
        return plan
    by_id, by_code = await _load_products(db, rows)
    options = set(await condition_options(db, tenant_id))
    seen: set[tuple[int, str]] = set()

    for number, cells in rows:
        errors: list[dict[str, Any]] = []

        # 商品: product_id が正。空なら product_code
        id_text = cells["product_id"].strip()
        code = unescape_cell(cells["product_code"]).strip()
        product_id: int | None = None
        if id_text:
            candidate = _product_id_cell(id_text)
            if candidate is None or candidate not in by_id:
                errors.append(_error(number, "product_not_found", "product_id", id_text))
            elif code and by_code.get(code) != candidate:
                errors.append(_error(number, "product_mismatch", "product_code", code))
            else:
                product_id = candidate
        elif code:
            product_id = by_code.get(code)
            if product_id is None:
                errors.append(_error(number, "product_not_found", "product_code", code))
        else:
            errors.append(_error(number, "product_required", "product_id"))

        # 状態: 同じ商品・同じ名前の行があれば、正本から外れた名前でも受け付ける
        condition = unescape_cell(cells["condition"])
        if (product_id, condition) not in existing:
            condition = condition.strip()
        if not condition:
            errors.append(_error(number, "condition_required", "condition"))
        elif len(condition) > _CONDITION_MAX:
            errors.append(_error(number, "text_too_long", "condition", condition))
        elif condition not in options and (product_id, condition) not in existing:
            errors.append(_error(number, "condition_unknown", "condition", condition))

        qty_text = cells["physical_qty"].strip()
        qty = _qty_cell(qty_text)
        if qty is None:
            errors.append(_error(number, "qty_invalid", "physical_qty", qty_text))

        price_text = cells["unit_price"].strip()
        price_ok, price = _price_cell(price_text)
        if not price_ok:
            errors.append(_error(number, "price_invalid", "unit_price", price_text))

        status_text = cells["status"].strip()
        if status_text not in _STATUSES:
            errors.append(_error(number, "status_invalid", "status", status_text))

        notes: dict[str, str | None] = {}
        for column in ("note_ja", "note_en"):
            value = unescape_cell(cells[column])
            if len(value) > _NOTE_MAX:
                errors.append(_error(number, "text_too_long", column, value))
            notes[column] = value or None

        old: dict[str, Any] | None = None
        if product_id is not None and condition:
            key = (product_id, condition)
            if key in seen:
                errors.append(_error(number, "duplicate_row", "condition", condition))
            seen.add(key)
            old = existing.get(key)
            if old is not None and qty is not None and qty < old["reserved_qty"]:
                errors.append(_error(number, "qty_below_reserved", "physical_qty", qty_text))

        if errors:
            plan.errors.extend(errors)
            continue
        new = {
            "product_id": product_id,
            "condition": condition,
            "physical_qty": qty,
            "unit_price": price,
            "status": status_text,
            **notes,
        }
        if old is None:
            plan.inserts.append(new)
        elif _same(old, new):
            plan.unchanged += 1
        else:
            plan.updates.append((old, new))
    # 同時の取り込みが一意の索引で互いに待ち合わないよう、追加の順番をそろえる
    plan.inserts.sort(key=lambda new: (new["product_id"], new["condition"]))
    return plan
