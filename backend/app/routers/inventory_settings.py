"""テナント共有の在庫表設定。"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_tenant, get_current_user, require_permission, reset_tenant_context
from app.database import get_db
from app.models import User
from app.schemas.inventory_settings import InventorySharedSettings
from app.services.audit import record_audit_log

router = APIRouter()
_SELECT = "SELECT inventory_hidden_columns, inventory_custom_conditions FROM public.tenant_settings WHERE tenant_id = :tenant_id"

def _read(row: object) -> InventorySharedSettings:
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="tenant_settings_not_initialized")
    values = dict(row)
    for key in ("inventory_hidden_columns", "inventory_custom_conditions"):
        if isinstance(values.get(key), str):
            values[key] = json.loads(values[key])
    return InventorySharedSettings(hidden_columns=values.get("inventory_hidden_columns") or [], custom_conditions=values.get("inventory_custom_conditions") or [])

@router.get("/inventory/shared-settings", response_model=InventorySharedSettings, dependencies=[Depends(require_permission("products.view"))])
async def get_settings(db: AsyncSession = Depends(get_db), tenant_id: int = Depends(get_current_tenant), current_user: User = Depends(get_current_user)):  # noqa: ARG001
    return _read((await db.execute(text(_SELECT), {"tenant_id": tenant_id})).mappings().first())

@router.put("/inventory/shared-settings", response_model=InventorySharedSettings, dependencies=[Depends(require_permission("inventory.settings.manage"))])
async def put_settings(data: InventorySharedSettings, db: AsyncSession = Depends(get_db), tenant_id: int = Depends(get_current_tenant), current_user: User = Depends(get_current_user)):
    old = (await db.execute(text(_SELECT), {"tenant_id": tenant_id})).mappings().first()
    _read(old)
    values = data.model_dump(mode="json")
    await db.execute(text("UPDATE public.tenant_settings SET inventory_hidden_columns=CAST(:columns AS JSONB), inventory_custom_conditions=CAST(:conditions AS JSONB) WHERE tenant_id=:tenant_id"), {"tenant_id": tenant_id, "columns": json.dumps(values["hidden_columns"]), "conditions": json.dumps(values["custom_conditions"])})
    await record_audit_log(db=db, tenant_id=tenant_id, user_id=int(current_user.id), action="update", table_name="tenant_settings", record_id=tenant_id, old_data=dict(old), new_data=values)
    await db.commit(); await reset_tenant_context(db, tenant_id)
    return data
