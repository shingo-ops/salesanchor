"""
中央 admin 用 public.supplier_aliases CRUD + CSV import/export ルーター。

spec.md v1.1 F2 (Sprint 2) / AC2.2 / AC2.6 / AC2.7:
  - require_super_admin で保護
  - UNIQUE(supplier_id, alias_text, language) を IntegrityError 409 で返す

API:
  GET    /api/v1/super-admin/aliases
  POST   /api/v1/super-admin/aliases
  PATCH  /api/v1/super-admin/aliases/{id}
  DELETE /api/v1/super-admin/aliases/{id}
  GET    /api/v1/super-admin/aliases/export
  POST   /api/v1/super-admin/aliases/import
"""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_super_admin
from app.database import get_db
from app.models import User
from app.routers._utils import log_hidden_error
from app.schemas.central_masters import (
    SupplierAliasCreate,
    SupplierAliasResponse,
    SupplierAliasUpdate,
)
from app.services.knowledge_rule_categories import ALIAS_TEXT_REQUIRED, require_not_blank
from app.services.supplier_alias_rules import DEFAULT_SOURCE, parse_import_row

router = APIRouter()

_COLS = (
    "id, product_id, supplier_id, alias_text, language, confidence, source, "
    "created_by, created_at, updated_at"
)
_UPDATABLE = {"supplier_id", "alias_text", "language", "product_id", "confidence", "source"}


@router.get(
    "/super-admin/product-options",
    dependencies=[Depends(require_super_admin)],
)
async def list_product_options(
    q: str | None = Query(default=None, max_length=255),
    limit: int = Query(default=1000, ge=1, le=5000),
    db: AsyncSession = Depends(get_db),
):
    """個別ルールの「変換後（商品）」選択肢用。public.products の id / 名称を返す。

    supplier_aliases.product_id は public.products.id を参照するため、中央の
    public.products を一覧する（テナント別 products とは別）。
    """
    conditions: list[str] = []
    params: dict = {"limit": limit}
    if q:
        conditions.append("(name ILIKE :q OR name_en ILIKE :q OR id::text ILIKE :q)")
        params["q"] = f"%{q}%"
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    result = await db.execute(
        text(
            f"SELECT id, name, name_en FROM public.products {where} "
            "ORDER BY name LIMIT :limit"
        ),
        params,
    )
    return [dict(row) for row in result.mappings().all()]


@router.get(
    "/super-admin/aliases",
    response_model=list[SupplierAliasResponse],
    dependencies=[Depends(require_super_admin)],
)
async def list_aliases(
    supplier_id: int | None = Query(default=None),
    q: str | None = Query(default=None, max_length=255),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * per_page
    conditions: list[str] = []
    params: dict = {"limit": per_page, "offset": offset}
    if supplier_id is not None:
        conditions.append("supplier_id = :supplier_id")
        params["supplier_id"] = supplier_id
    if q:
        conditions.append("alias_text ILIKE :q")
        params["q"] = f"%{q}%"
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    result = await db.execute(
        text(
            f"SELECT {_COLS} FROM public.supplier_aliases {where} "
            f"ORDER BY supplier_id, alias_text LIMIT :limit OFFSET :offset"
        ),
        params,
    )
    return [SupplierAliasResponse(**dict(row)) for row in result.mappings().all()]


@router.post(
    "/super-admin/aliases",
    response_model=SupplierAliasResponse,
    status_code=201,
    dependencies=[Depends(require_super_admin)],
)
async def create_alias(
    data: SupplierAliasCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    try:
        require_not_blank(data.alias_text, ALIAS_TEXT_REQUIRED)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    params = {**data.model_dump(), "uid": current_user.id}
    if params["source"] is None:
        params["source"] = DEFAULT_SOURCE
    try:
        result = await db.execute(
            text(
                f"INSERT INTO public.supplier_aliases "
                f"(supplier_id, alias_text, language, product_id, confidence, source, created_by) "
                f"VALUES (:supplier_id, :alias_text, :language, :product_id, :confidence, :source, :uid) "
                f"RETURNING {_COLS}"
            ),
            params,
        )
    except IntegrityError as exc:
        await db.rollback()
        # AC2.6 / spec F1 AC1.2: UNIQUE 違反は 409
        log_hidden_error("super_admin_aliases.create_alias", exc)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="conflict_constraint",
        )
    row = result.mappings().first()
    await db.commit()
    return SupplierAliasResponse(**dict(row))


@router.patch(
    "/super-admin/aliases/{alias_id}",
    response_model=SupplierAliasResponse,
    dependencies=[Depends(require_super_admin)],
)
async def update_alias(
    alias_id: int,
    data: SupplierAliasUpdate,
    db: AsyncSession = Depends(get_db),
):
    update_data = data.model_dump(exclude_unset=True)
    update_data = {k: v for k, v in update_data.items() if k in _UPDATABLE}
    if not update_data:
        raise HTTPException(status_code=400, detail="no_fields_to_update")
    try:
        require_not_blank(update_data.get("alias_text"), ALIAS_TEXT_REQUIRED)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    set_clauses = ", ".join(f"{k} = :{k}" for k in update_data)
    update_data["id"] = alias_id
    try:
        result = await db.execute(
            text(
                f"UPDATE public.supplier_aliases SET {set_clauses}, updated_at = NOW() "
                f"WHERE id = :id RETURNING {_COLS}"
            ),
            update_data,
        )
    except IntegrityError as exc:
        await db.rollback()
        log_hidden_error("super_admin_aliases.update_alias", exc)
        raise HTTPException(status_code=409, detail="conflict_constraint")
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="not_found:alias")
    await db.commit()
    return SupplierAliasResponse(**dict(row))


@router.delete(
    "/super-admin/aliases/{alias_id}",
    status_code=204,
    dependencies=[Depends(require_super_admin)],
)
async def delete_alias(alias_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("DELETE FROM public.supplier_aliases WHERE id = :id"),
        {"id": alias_id},
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="not_found:alias")
    await db.commit()


@router.get(
    "/super-admin/aliases/export",
    dependencies=[Depends(require_super_admin)],
)
async def export_csv(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text(f"SELECT {_COLS} FROM public.supplier_aliases ORDER BY id")
    )
    rows = result.mappings().all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "id", "product_id", "supplier_id", "alias_text", "language",
        "confidence", "source",
    ])
    for r in rows:
        writer.writerow([
            r["id"], r["product_id"], r["supplier_id"], r["alias_text"],
            r["language"],
            float(r["confidence"]) if r["confidence"] is not None else "",
            r["source"] or "",
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=supplier_aliases.csv"},
    )


_REQUIRED_CSV_COLS = {"supplier_id", "alias_text"}


@router.post(
    "/super-admin/aliases/import",
    dependencies=[Depends(require_super_admin)],
)
async def import_csv(
    file: UploadFile = File(...),
    dry_run: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    content = (await file.read()).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(content))
    if reader.fieldnames is None:
        raise HTTPException(status_code=400, detail="CSVが空、またはヘッダーがありません")
    missing = _REQUIRED_CSV_COLS - set(reader.fieldnames)
    if missing:
        raise HTTPException(status_code=400, detail=f"必須列が欠落: {sorted(missing)}")

    parsed: list[tuple[int, dict]] = []
    line_errors: list[tuple[int, str]] = []
    for idx, raw in enumerate(reader, start=2):
        try:
            parsed.append((idx, parse_import_row(raw)))
        except (TypeError, ValueError) as exc:
            line_errors.append((idx, str(exc)))

    rows: list[dict] = []
    if parsed:
        result = await db.execute(
            text("SELECT id FROM public.suppliers WHERE id = ANY(:ids)"),
            {"ids": sorted({row["supplier_id"] for _, row in parsed})},
        )
        known_ids = {found[0] for found in result.fetchall()}
        for idx, row in parsed:
            if row["supplier_id"] in known_ids:
                rows.append(row)
            else:
                line_errors.append((idx, f"supplier_id が存在しません: {row['supplier_id']}"))

    if line_errors:
        errors = [f"L{idx}: {reason}" for idx, reason in sorted(line_errors)]
        raise HTTPException(
            status_code=400,
            detail={
                "message": "CSV にエラーが含まれています",
                "errors": errors[:50],
                "valid_count": len(rows),
            },
        )
    if dry_run:
        return {"dry_run": True, "would_insert": len(rows), "preview": rows[:5]}

    # Sprint 2 Reviewer Minor F1 (PR #510) fix:
    #   ON CONFLICT DO NOTHING は IntegrityError を発生させないため
    #   try/except では UNIQUE 重複行を検出できない（旧実装では UNIQUE 衝突
    #   行もすべて inserted カウントに含めていた）。
    #   PostgreSQL の RETURNING 句で xmax = 0 を返すことで、各行が
    #   実際に新規挿入されたか既存衝突でスキップされたかを行単位で判定する。
    #   xmax = 0  → 新規挿入された
    #   xmax != 0 → 既存行で衝突しスキップされた
    #   ※ ON CONFLICT DO NOTHING + RETURNING はスキップ行も返す（PG 9.5+）
    # 全行を1つの取引で書く。1件でも失敗したら全部取り消す。
    inserted = 0
    skipped = 0
    try:
        for row in rows:
            result = await db.execute(
                text(
                    "INSERT INTO public.supplier_aliases "
                    "(supplier_id, alias_text, language, product_id, confidence, source, created_by) "
                    "VALUES (:supplier_id, :alias_text, :language, :product_id, :confidence, :source, :uid) "
                    "ON CONFLICT (supplier_id, alias_text, language) DO NOTHING "
                    "RETURNING id, (xmax = 0) AS inserted_flag"
                ),
                {**row, "uid": current_user.id},
            )
            returned = result.mappings().first()
            if returned is None:
                # RETURNING が 1 行も返らないケース: ON CONFLICT DO NOTHING で
                # 既存行と衝突した行。「衝突でスキップされた」と扱う。
                skipped += 1
            elif returned["inserted_flag"]:
                inserted += 1
            else:
                skipped += 1
        await db.commit()
    except Exception as exc:
        await db.rollback()
        log_hidden_error("super_admin_aliases.import_csv", exc)
        raise HTTPException(status_code=500, detail="ALIAS_IMPORT_COMMIT_ERROR") from exc
    return {
        "dry_run": False,
        "inserted": inserted,
        "skipped": skipped,
    }
