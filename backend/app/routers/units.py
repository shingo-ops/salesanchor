"""
テナント用 単位マスタ API（CRUD）。

tenant_id = :tenant_id の行のみ操作。共用マスタ（tenant_id IS NULL）は参照不可。
ADR-072: write endpoint の db.commit() 直後に reset_tenant_context() 必須。
"""
from __future__ import annotations

import csv
import hashlib
import io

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
from app.routers._utils import log_hidden_error
from app.schemas.central_masters import UnitCreate, UnitResponse, UnitUpdate

_BOOL_TRUE = {"true", "1", "yes"}
_BOOL_FALSE = {"false", "0", "no"}
_MAX_CSV_BYTES = 2 * 1024 * 1024
_UNIT_REQUIRED_COLS = {"code", "canonical"}


def _compute_digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


async def _read_unit_upload(file: UploadFile) -> bytes:
    name = (file.filename or "").lower()
    if not name.endswith(".csv"):
        raise HTTPException(status_code=422, detail="UNIT_IMPORT_NOT_CSV")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=422, detail="UNIT_IMPORT_EMPTY_FILE")
    if len(raw) > _MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="UNIT_IMPORT_FILE_TOO_LARGE")
    try:
        raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="UNIT_IMPORT_NOT_UTF8") from exc
    return raw


def _parse_units(raw: bytes) -> tuple[list[dict], list[str]]:
    text_content = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text_content))
    rows: list[dict] = []
    errors: list[str] = []
    if not reader.fieldnames:
        return [], ["Empty CSV"]
    missing = _UNIT_REQUIRED_COLS - set(reader.fieldnames)
    if missing:
        return [], [f"Missing columns: {', '.join(sorted(missing))}"]
    for line_num, raw_row in enumerate(reader, start=2):
        code = (raw_row.get("code") or "").strip()
        canonical = (raw_row.get("canonical") or "").strip()
        if not code:
            errors.append(f"L{line_num}: code is required")
            continue
        if not canonical:
            errors.append(f"L{line_num}: canonical is required")
            continue
        is_active_raw = (raw_row.get("is_active") or "true").strip().lower()
        if is_active_raw not in (_BOOL_TRUE | _BOOL_FALSE):
            errors.append(f"L{line_num}: invalid is_active '{is_active_raw}' (must be true/false/1/0)")
            continue
        rows.append({
            "code": code,
            "canonical": canonical,
            "kubun": (raw_row.get("kubun") or "").strip() or None,
            "is_active": is_active_raw in _BOOL_TRUE,
            "_line": line_num,
        })
    return rows, errors

router = APIRouter()

_COLS = "id, code, canonical, kubun, is_active, created_at, updated_at"
_UPDATABLE = {"code", "canonical", "kubun", "is_active"}

# 全社共通の単位と同じ語を断る（ADR-1099）。「同じ語」の決めは DB の関数だけが持つ。
_SHARED_WORD_CODE = "unit_shared_word_conflict"
_SHARED_WORD_CONSTRAINT = "unit_shared_word"


async def _shared_word_conflict(db: AsyncSession, words: list[str | None]) -> dict | None:
    """words のどれかが全社共通の単位と同じ語なら、409 に返す detail を作る。"""
    result = await db.execute(
        text("SELECT word, shared_unit FROM public.unit_shared_word_match(CAST(:words AS text[]))"),
        {"words": words},
    )
    row = result.mappings().first()
    if not row:
        return None
    return {"detail": _SHARED_WORD_CODE, "word": row["word"], "shared_unit": row["shared_unit"]}


def _is_shared_word_violation(exc: Exception) -> bool:
    """DB の trigger（trg_line_units_shared_word）の断りかを見分ける。"""
    if not isinstance(exc, IntegrityError):
        return False
    cause = getattr(exc.orig, "__cause__", None)
    constraint = getattr(cause, "constraint_name", None)
    if constraint:
        return constraint == _SHARED_WORD_CONSTRAINT
    return _SHARED_WORD_CODE in str(exc.orig)


async def _trigger_conflict_detail(
    db: AsyncSession, exc: IntegrityError, words: list[str | None]
) -> dict:
    """trigger の断りから 409 の detail を作る。rollback の後に呼ぶ。"""
    cause = getattr(exc.orig, "__cause__", None)
    word = getattr(cause, "detail", None)
    shared_unit = getattr(cause, "hint", None)
    if word and shared_unit:
        return {"detail": _SHARED_WORD_CODE, "word": word, "shared_unit": shared_unit}
    conflict = await _shared_word_conflict(db, words)
    return conflict or {"detail": _SHARED_WORD_CODE, "word": word, "shared_unit": shared_unit}


async def _integrity_to_409(
    db: AsyncSession, exc: IntegrityError, words: list[str | None], where: str
) -> HTTPException:
    """追加・変更の IntegrityError を 409 にする（同じ語の断り、それ以外はコードの重複など）。"""
    await db.rollback()
    log_hidden_error(where, exc)
    if _is_shared_word_violation(exc):
        detail: str | dict = await _trigger_conflict_detail(db, exc, words)
    else:
        detail = "conflict_constraint"
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


@router.get(
    "/units",
    response_model=list[UnitResponse],
    dependencies=[Depends(require_permission("suppliers.view"))],
)
async def list_units(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=100, ge=1, le=500),
    search: str | None = Query(default=None, max_length=255),
    is_active: bool | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    offset = (page - 1) * per_page
    conditions = ["tenant_id = :tenant_id"]
    params: dict = {"tenant_id": tenant_id, "limit": per_page, "offset": offset}
    if search:
        conditions.append("(code ILIKE :search OR canonical ILIKE :search)")
        params["search"] = f"%{search}%"
    if is_active is not None:
        conditions.append("is_active = :is_active")
        params["is_active"] = is_active
    where = f"WHERE {' AND '.join(conditions)}"
    result = await db.execute(
        text(f"SELECT {_COLS} FROM public.units {where} ORDER BY code LIMIT :limit OFFSET :offset"),
        params,
    )
    return [UnitResponse(**dict(row)) for row in result.mappings().all()]


@router.post(
    "/units",
    response_model=UnitResponse,
    status_code=201,
    dependencies=[Depends(require_permission("suppliers.view"))],
)
async def create_unit(
    data: UnitCreate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    words = [data.code, data.canonical]
    conflict = await _shared_word_conflict(db, words)
    if conflict:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=conflict)
    try:
        result = await db.execute(
            text(
                f"INSERT INTO public.units (code, canonical, kubun, is_active, tenant_id) "
                f"VALUES (:code, :canonical, :kubun, :is_active, :tenant_id) "
                f"RETURNING {_COLS}"
            ),
            {**data.model_dump(), "tenant_id": tenant_id},
        )
    except IntegrityError as exc:
        raise await _integrity_to_409(db, exc, words, "units.create_unit") from exc
    row = result.mappings().first()
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072
    return UnitResponse(**dict(row))


@router.patch(
    "/units/{unit_id}",
    response_model=UnitResponse,
    dependencies=[Depends(require_permission("suppliers.view"))],
)
async def update_unit(
    unit_id: int,
    data: UnitUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    update_data = data.model_dump(exclude_unset=True)
    update_data = {k: v for k, v in update_data.items() if k in _UPDATABLE}
    if not update_data:
        raise HTTPException(status_code=400, detail="no_fields_to_update")
    set_clauses = ", ".join(f"{k} = :{k}" for k in update_data)
    # 画面は4項目を毎回送るので、「送られたか」ではなく今の行と比べる（trigger と同じ条件）
    current = (
        await db.execute(
            text(
                "SELECT code, canonical, is_active FROM public.units "
                "WHERE id = :id AND tenant_id = :tenant_id"
            ),
            {"id": unit_id, "tenant_id": tenant_id},
        )
    ).mappings().first()
    if not current:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:unit")
    after = {
        k: current[k] if update_data.get(k) is None else update_data[k]
        for k in ("code", "canonical", "is_active")
    }
    words = [after["code"], after["canonical"]]
    renamed = after["code"] != current["code"] or after["canonical"] != current["canonical"]
    if after["is_active"] and (renamed or not current["is_active"]):
        conflict = await _shared_word_conflict(db, words)
        if conflict:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=conflict)
    update_data["id"] = unit_id
    update_data["tenant_id"] = tenant_id
    try:
        result = await db.execute(
            text(
                f"UPDATE public.units SET {set_clauses}, updated_at = NOW() "
                f"WHERE id = :id AND tenant_id = :tenant_id RETURNING {_COLS}"
            ),
            update_data,
        )
    except IntegrityError as exc:
        raise await _integrity_to_409(db, exc, words, "units.update_unit") from exc
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:unit")
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072
    return UnitResponse(**dict(row))


@router.delete(
    "/units/{unit_id}",
    status_code=204,
    dependencies=[Depends(require_permission("suppliers.view"))],
)
async def delete_unit(
    unit_id: int,
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        text(
            "UPDATE public.units SET is_active = FALSE, updated_at = NOW() "
            "WHERE id = :id AND tenant_id = :tenant_id"
        ),
        {"id": unit_id, "tenant_id": tenant_id},
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:unit")
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072


# ----------------------------------------------------------------------------
# CSV export / import (tenant)
# ----------------------------------------------------------------------------


@router.get(
    "/units/export",
    dependencies=[Depends(require_permission("suppliers.view"))],
    summary="テナント用 単位マスタ CSVエクスポート",
)
async def export_units_csv(
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> Response:
    result = await db.execute(
        text(
            "SELECT code, canonical, kubun, is_active "
            "FROM public.units "
            "WHERE (tenant_id = :tenant_id OR tenant_id IS NULL) "
            "ORDER BY id"
        ),
        {"tenant_id": tenant_id},
    )
    rows = result.mappings().all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["code", "canonical", "kubun", "is_active"])
    for r in rows:
        writer.writerow([
            r["code"] or "",
            r["canonical"] or "",
            r["kubun"] or "",
            str(r["is_active"]).lower() if r["is_active"] is not None else "true",
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=units.csv"},
    )


async def _plan_unit_import(
    db: AsyncSession, tenant_id: int, rows: list[dict]
) -> tuple[list[tuple[dict, bool]], list[dict], int]:
    """CSV の下見と確定で同じ規則を使う。

    返り値: （取り込む行と「同じ code の会社の行があるか」の組、同じ語の重なり、飛ばした共通の行数）
    """
    shared = await db.execute(text("SELECT code FROM public.units WHERE tenant_id IS NULL"))
    shared_codes = {r[0] for r in shared.fetchall()}

    targets: list[tuple[dict, bool]] = []
    conflicts: list[dict] = []
    skipped_shared = 0
    for row in rows:
        # 書き出した CSV に入っている全社共通の行は、照らさず・書かずに飛ばす
        if row["code"] in shared_codes:
            skipped_shared += 1
            continue
        current = (
            await db.execute(
                text(
                    "SELECT canonical, is_active FROM public.units "
                    "WHERE code = :code AND tenant_id = :tenant_id"
                ),
                {"code": row["code"], "tenant_id": tenant_id},
            )
        ).mappings().first()
        targets.append((row, current is not None))
        # 追加は有効な行だけ、更新は変更（PATCH）と同じ条件のときだけ照らす
        check = row["is_active"] and (
            current is None
            or row["canonical"] != current["canonical"]
            or not current["is_active"]
        )
        if check:
            conflict = await _shared_word_conflict(db, [row["code"], row["canonical"]])
            if conflict:
                conflicts.append(
                    {"line": row["_line"], "word": conflict["word"], "shared_unit": conflict["shared_unit"]}
                )
    return targets, conflicts, skipped_shared


@router.post(
    "/units/import/preview",
    dependencies=[Depends(require_permission("suppliers.view"))],
    summary="テナント用 単位マスタ CSVインポート プレビュー",
)
async def import_units_preview(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> dict:
    raw = await _read_unit_upload(file)
    rows, errors = _parse_units(raw)
    digest = _compute_digest(raw)

    targets, conflicts, skipped_shared = await _plan_unit_import(db, tenant_id, rows)
    updates = sum(1 for _, exists in targets if exists)

    preview_rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r, _ in targets]
    return {
        "digest": digest,
        "total": len(targets),
        "inserts": len(targets) - updates,
        "updates": updates,
        "errors": errors,
        "conflicts": conflicts,
        "skipped_shared": skipped_shared,
        "preview_rows": preview_rows,
    }


@router.post(
    "/units/import/commit",
    dependencies=[Depends(require_permission("suppliers.view"))],
    summary="テナント用 単位マスタ CSVインポート 確定",
)
async def import_units_commit(
    file: UploadFile = File(...),
    digest: str = Form(...),
    db: AsyncSession = Depends(get_db),
    tenant_id: int = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
) -> dict:
    raw = await _read_unit_upload(file)
    actual_digest = _compute_digest(raw)
    if actual_digest != digest:
        raise HTTPException(status_code=409, detail="UNIT_IMPORT_DIGEST_MISMATCH")

    rows, errors = _parse_units(raw)
    if errors:
        return {"inserted": 0, "updated": 0, "skipped_shared": 0, "errors": errors}

    inserted = updated = 0
    writing: dict | None = None
    try:
        targets, conflicts, skipped_shared = await _plan_unit_import(db, tenant_id, rows)
        if conflicts:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"detail": _SHARED_WORD_CODE, **conflicts[0]},
            )
        for row, _ in targets:
            writing = row
            data = {k: v for k, v in row.items() if not k.startswith("_")}
            exists_result = await db.execute(
                text("SELECT id FROM public.units WHERE code = :code AND tenant_id = :tenant_id"),
                {"code": data["code"], "tenant_id": tenant_id},
            )
            existing = exists_result.fetchone()
            if existing:
                await db.execute(
                    text(
                        "UPDATE public.units SET canonical = :canonical, kubun = :kubun, "
                        "is_active = :is_active, updated_at = NOW() "
                        "WHERE id = :id AND tenant_id = :tenant_id"
                    ),
                    {**data, "id": existing[0], "tenant_id": tenant_id},
                )
                updated += 1
            else:
                await db.execute(
                    text(
                        "INSERT INTO public.units (code, canonical, kubun, is_active, tenant_id) "
                        "VALUES (:code, :canonical, :kubun, :is_active, :tenant_id)"
                    ),
                    {**data, "tenant_id": tenant_id},
                )
                inserted += 1
        await db.commit()
        await reset_tenant_context(db, tenant_id)  # ADR-072
    except HTTPException:
        raise
    except Exception as exc:
        await db.rollback()
        log_hidden_error("units.import_units_commit", exc)
        if writing is not None and _is_shared_word_violation(exc):
            detail = await _trigger_conflict_detail(db, exc, [writing["code"], writing["canonical"]])
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={**detail, "line": writing["_line"]},
            ) from exc
        raise HTTPException(status_code=500, detail="UNIT_IMPORT_COMMIT_ERROR") from exc

    return {"inserted": inserted, "updated": updated, "skipped_shared": skipped_shared, "errors": []}
