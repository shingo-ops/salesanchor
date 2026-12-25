from __future__ import annotations

"""
Discord通知管理API + 通知送信サービス。

Webhook URL設定 + イベント発火時にDiscordに自動送信。

変更履歴:
  2026-04-17: 初版作成（Phase 4）
"""

import json
import logging
import os

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_tenant,
    get_current_user,
    require_permission,
    reset_tenant_context,
)
from app.database import get_db
from app.models import User
from app.schemas.notification import NotificationEventType
from app.services.audit import record_audit_log
from app.services.discord_rest import DiscordAPIError
from app.services.notice_room_sync import (
    REASON_NOT_REGISTERED,
    REASON_UNREACHABLE,
    REASON_UNRESOLVABLE,
    RoomInfo,
    RoomUnresolved,
    parse_webhook_id,
    registered_guild_ids,
    rename_room,
    resolve_room,
    room_status,
)

logger = logging.getLogger(__name__)
router = APIRouter()


class EventTypeResponse(BaseModel):
    code: str


class ChannelCreate(BaseModel):
    channel_name: str = Field(min_length=1, max_length=100)
    webhook_url: str = Field(min_length=1, max_length=500)
    event_types: list[NotificationEventType] = Field(default_factory=list)


class ChannelUpdate(BaseModel):
    channel_name: str | None = Field(default=None, max_length=100)
    webhook_url: str | None = Field(default=None, max_length=500)
    event_types: list[NotificationEventType] | None = None
    is_active: bool | None = None


class ChannelResponse(BaseModel):
    id: int
    channel_name: str
    webhook_url: str
    event_types: str
    is_active: bool
    created_at: str
    model_config = {"from_attributes": True}


_COLS = "id, channel_name, webhook_url, event_types, is_active, created_at, updated_at"
_UPDATABLE = {"channel_name", "webhook_url", "event_types", "is_active"}


def _channel_response(row) -> ChannelResponse:
    """行から返す形を作る。PostgreSQL は created_at を日時の型で返すので ISO の文字に直す（design.md §9）"""
    data = dict(row)
    value = data.get("created_at")
    if value is not None and not isinstance(value, str):
        data["created_at"] = value.isoformat()
    return ChannelResponse(**data)


def _audit_new_data(update_data: dict) -> dict:
    """監査記録用。Webhook の URL は鍵を含むので入れず、変えたことと webhook の番号だけ残す（ADR-129・ADR-1095）。"""
    data = {k: v for k, v in update_data.items() if k != "webhook_url"}
    if "webhook_url" in update_data:
        data["webhook_url_changed"] = True
        data["webhook_id"] = parse_webhook_id(update_data["webhook_url"])
    return data


def _bot_token() -> str | None:
    """Bot の鍵。自社サーバーの画面（discord_own_server._load_own_context）と同じ読み方。"""
    return os.environ.get("DISCORD_BOT_TOKEN") or None


async def _connected_room(db: AsyncSession, tenant_id: int, webhook_url: str,
                          bot_token: str | None) -> tuple[RoomInfo | None, str | None]:
    """部屋を引き、つながっているかを調べる。(部屋, つながっていない理由)。部屋が引けなければ (None, 理由)。"""
    try:
        room = await resolve_room(webhook_url, bot_token)
    except RoomUnresolved as exc:
        return None, exc.reason
    if room.guild_id not in await registered_guild_ids(db, tenant_id):
        return room, REASON_NOT_REGISTERED
    return room, None


def _rename_failure(exc: DiscordAPIError) -> HTTPException:
    """Discord が名前の変更を断ったときの API の答え（design.md §3-3）。応答の中身は載せない。"""
    code = exc.status_code
    if code == 429:
        return HTTPException(status_code=429, detail="discord_rate_limited")
    if code == 400:
        return HTTPException(status_code=422, detail="discord_rejected_name")
    if code == 403:
        return HTTPException(status_code=409, detail="bot_no_permission")
    return HTTPException(status_code=502, detail=REASON_UNREACHABLE)


async def _rename(room: RoomInfo, new_name: str, bot_token: str | None) -> str:
    if not bot_token:
        raise HTTPException(status_code=502, detail=REASON_UNREACHABLE)
    try:
        return await rename_room(room.channel_id, new_name, bot_token)
    except DiscordAPIError as exc:
        raise _rename_failure(exc) from None


@router.get("/notification-event-types", response_model=list[EventTypeResponse],
            dependencies=[Depends(require_permission("notifications.view"))])
async def list_event_types() -> list[EventTypeResponse]:
    """通知の種類の一覧（SSOT: NotificationEventType）"""
    return [EventTypeResponse(code=e.value) for e in NotificationEventType]


@router.get("/notification-channels", response_model=list[ChannelResponse],
            dependencies=[Depends(require_permission("notifications.view"))])
async def list_channels(db: AsyncSession = Depends(get_db),
                        tenant_id: int = Depends(get_current_tenant),
                        current_user: User = Depends(get_current_user)):
    result = await db.execute(text(f"SELECT {_COLS} FROM notification_channels ORDER BY channel_name"))
    return [_channel_response(row) for row in result.mappings().all()]


@router.get("/notification-channels/room-status",
            dependencies=[Depends(require_permission("notifications.view"))])
async def get_room_status(db: AsyncSession = Depends(get_db),
                          tenant_id: int = Depends(get_current_tenant),
                          current_user: User = Depends(get_current_user)):
    """各送り先が Discord の部屋の名前とそろえられるか（K5）。Discord に届かなくても 200 で返す。"""
    result = await db.execute(text("SELECT id, webhook_url FROM notification_channels ORDER BY id"))
    rows = [dict(r) for r in result.mappings().all()]
    return await room_status(db, tenant_id, rows, _bot_token())


@router.post("/notification-channels", response_model=ChannelResponse, status_code=201,
             dependencies=[Depends(require_permission("notifications.manage"))])
async def create_channel(data: ChannelCreate, db: AsyncSession = Depends(get_db),
                         tenant_id: int = Depends(get_current_tenant),
                         current_user: User = Depends(get_current_user)):
    channel_name = data.channel_name
    if parse_webhook_id(data.webhook_url):
        bot_token = _bot_token()
        room, locked = await _connected_room(db, tenant_id, data.webhook_url, bot_token)
        if room is not None and locked is None:
            # つながっている部屋: 入力した名前に Discord の部屋の名前も変え、返ってきた名前を入れる
            channel_name = await _rename(room, data.channel_name, bot_token)
    result = await db.execute(
        text(f"""
            INSERT INTO notification_channels (tenant_id, channel_name, webhook_url, event_types)
            VALUES (:tid, :name, :url, :events)
            RETURNING {_COLS}
        """),
        {"tid": tenant_id, "name": channel_name, "url": data.webhook_url,
         "events": json.dumps([e.value for e in data.event_types])},
    )
    row = result.mappings().first()
    await record_audit_log(db=db, tenant_id=tenant_id, user_id=current_user.id,
                           action="create", table_name="notification_channels", record_id=row["id"],
                           new_data={"channel_name": channel_name})
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5
    return _channel_response(row)


@router.patch("/notification-channels/{channel_id}", response_model=ChannelResponse,
              dependencies=[Depends(require_permission("notifications.manage"))])
async def update_channel(channel_id: int, data: ChannelUpdate, db: AsyncSession = Depends(get_db),
                         tenant_id: int = Depends(get_current_tenant),
                         current_user: User = Depends(get_current_user)):
    """通知チャンネルを部分更新する（event_types の振り分けを含む）"""
    update_data = {k: v for k, v in data.model_dump(exclude_unset=True).items()
                   if k in _UPDATABLE}
    if not update_data:
        raise HTTPException(status_code=400, detail="no_fields_to_update")
    if "event_types" in update_data:
        update_data["event_types"] = json.dumps(
            [e.value if hasattr(e, "value") else e for e in update_data["event_types"]])
    # 名前か URL を変えるときは Discord の部屋とそろえる（design.md §3-3）。event_types / is_active だけなら話しかけない
    wants_name = "channel_name" in update_data
    wants_url = "webhook_url" in update_data
    if wants_name or wants_url:
        cur = await db.execute(
            text("SELECT webhook_url, channel_name FROM notification_channels "
                 "WHERE id = :id AND tenant_id = :tenant_id"),
            {"id": channel_id, "tenant_id": tenant_id},
        )
        current = cur.mappings().first()
        if not current:
            raise HTTPException(status_code=404, detail="not_found:notification_channel")
        target_url = update_data.get("webhook_url") or current["webhook_url"]
        bot_token = _bot_token()
        room, locked = await _connected_room(db, tenant_id, target_url, bot_token)
        if room is None:
            if wants_url:
                if locked == REASON_UNREACHABLE:
                    raise HTTPException(status_code=502, detail=REASON_UNREACHABLE)
                raise HTTPException(status_code=422, detail=REASON_UNRESOLVABLE)
            raise HTTPException(
                status_code=502 if locked == REASON_UNREACHABLE else 409,
                detail=REASON_UNREACHABLE if locked == REASON_UNREACHABLE else f"room_locked:{locked}",
            )
        if wants_name and locked is not None:
            raise HTTPException(status_code=409, detail=f"room_locked:{locked}")
        if wants_name and locked is None:
            if update_data["channel_name"] != room.name:
                update_data["channel_name"] = await _rename(room, update_data["channel_name"], bot_token)
        elif wants_url and room is not None:
            # URL だけの変更: 新しい部屋の今の名前を入れる（K3・登録の有無を問わない。§3-3 手順4）
            update_data["channel_name"] = room.name
    set_clauses = ", ".join(f"{k} = :{k}" for k in update_data)
    update_data["id"] = channel_id
    # tenant_id も条件に入れる（多重防御）。他テナントの id を指定しても 404 になる。
    update_data["tenant_id"] = tenant_id
    result = await db.execute(
        text(f"UPDATE notification_channels SET {set_clauses}, updated_at = NOW() "
             f"WHERE id = :id AND tenant_id = :tenant_id RETURNING {_COLS}"),
        update_data,
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="not_found:notification_channel")
    await record_audit_log(db=db, tenant_id=tenant_id, user_id=current_user.id,
                           action="update", table_name="notification_channels",
                           record_id=channel_id, new_data=_audit_new_data(update_data))
    await db.commit()
    await reset_tenant_context(db, tenant_id)   # ADR-072 Phase 2.5
    return _channel_response(row)


@router.delete("/notification-channels/{channel_id}", status_code=204,
               dependencies=[Depends(require_permission("notifications.manage"))])
async def delete_channel(channel_id: int, db: AsyncSession = Depends(get_db),
                         tenant_id: int = Depends(get_current_tenant),
                         current_user: User = Depends(get_current_user)):
    r = await db.execute(text("DELETE FROM notification_channels WHERE id = :id RETURNING id"), {"id": channel_id})
    if not r.first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found:notification_channel")
    await record_audit_log(db=db, tenant_id=tenant_id, user_id=current_user.id,
                           action="delete", table_name="notification_channels", record_id=channel_id)
    await db.commit()
    await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5


async def send_discord_notification(db: AsyncSession, tenant_id: int, event_type: str, title: str, message: str,
                                    mention_user_ids: list[str] | None = None) -> None:
    """Discord Webhookに通知を送信する（バックグラウンド実行用）"""
    try:
        result = await db.execute(
            # tenant_id を条件に入れるのは多重防御。search_path（ADR-072）が外れた場合でも
            # 他テナントの webhook_url を引かない（顧客情報を他社の Discord に送る事故の防止）。
            text("SELECT id, webhook_url FROM notification_channels "
                 "WHERE tenant_id = :tenant_id AND is_active = TRUE AND event_types LIKE :pattern"),
            {"tenant_id": tenant_id, "pattern": f"%{event_type}%"},
        )
        channels = result.mappings().all()
        async with httpx.AsyncClient(timeout=10.0) as client:
            for ch in channels:
                try:
                    payload: dict = {"embeds": [{"title": title, "description": message,
                                                 "color": 3447003}]}
                    if mention_user_ids:
                        # Discord 公式: embeds 内のメンションは通知されない。content に置く。
                        # https://docs.discord.com/developers/resources/message
                        payload["content"] = " ".join(f"<@{uid}>" for uid in mention_user_ids)
                        # 指定した相手だけを鳴らす（@everyone / @here / role の暴発を防ぐ）
                        payload["allowed_mentions"] = {"parse": [], "users": list(mention_user_ids)}
                    resp = await client.post(ch["webhook_url"], json=payload)
                    status_val = "sent" if resp.status_code < 300 else "failed"
                    await db.execute(
                        text("""
                            INSERT INTO notification_logs (tenant_id, channel_id, event_type, title, message, status, sent_at)
                            VALUES (:tid, :cid, :etype, :title, :msg, :status, NOW())
                        """),
                        {"tid": tenant_id, "cid": ch["id"], "etype": event_type,
                         "title": title, "msg": message, "status": status_val},
                    )
                except Exception as e:
                    logger.warning("Discord送信失敗 channel=%d: %s", ch["id"], e)
        await db.commit()
        await reset_tenant_context(db, tenant_id)  # ADR-072 Phase 2.5
    except Exception as e:
        logger.warning("Discord通知処理失敗: %s", e)
