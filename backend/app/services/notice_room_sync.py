"""知らせの送り先の部屋の名前を Discord とそろえる共通の部品（ADR-1095・design.md §3-2）。

API（routers/notifications.py）・ゲートウェイ（discord_gateway/client.py）・設計図の照合
（routers/discord_own_server.py）の3つがこれだけを使う。Discord との話し口はここ1か所。

- 名前の正本は notification_channels.channel_name。部屋の番号は保存せず、毎回 Webhook から引く。
- Webhook の応答には token が入る。応答の中身を記録・例外の文・戻り値に入れない（戻すのは3つの値だけ）。
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Callable

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import reset_tenant_context, set_tenant_context
from app.realtime.publisher import publish_change
from app.realtime.topics import SCOPE_TENANT, TOPIC_NOTIFICATION_CHANNELS
from app.services.discord_rest import DiscordAPIError, discord_api_request

logger = logging.getLogger(__name__)

# 理由の語（design.md §3-1・§3-3）
REASON_UNRESOLVABLE = "webhook_unresolvable"
REASON_NOT_REGISTERED = "not_in_registered_server"
REASON_UNREACHABLE = "discord_unreachable"

_MAX_RETRIES = 1  # 画面の保存が分単位で待たないように、1回だけ

_WEBHOOK_URL_RE = re.compile(
    r"^https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/(\d+)/[^/?#\s]+/?(?:[?#].*)?$"
)


class RoomUnresolved(Exception):
    """部屋を引けなかった。reason は REASON_* のどれか。応答の中身は持たない。"""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class RoomInfo:
    channel_id: str
    guild_id: str
    name: str


def parse_webhook_id(url: str | None) -> str | None:
    """Webhook の URL から webhook の番号を取り出す。形が違えば None。"""
    if not url:
        return None
    m = _WEBHOOK_URL_RE.match(url.strip())
    return m.group(1) if m else None


async def resolve_room(webhook_url: str | None, bot_token: str | None) -> RoomInfo:
    """Webhook → 部屋（channel_id・guild_id・今の名前）。引けなければ RoomUnresolved(reason)。"""
    webhook_id = parse_webhook_id(webhook_url)
    if webhook_id is None:
        raise RoomUnresolved(REASON_UNRESOLVABLE)
    if not bot_token:
        raise RoomUnresolved(REASON_UNREACHABLE)
    try:
        hook = await discord_api_request(
            method="GET", path=f"/webhooks/{webhook_id}", bot_token=bot_token,
            expected_statuses=(200,), max_retries=_MAX_RETRIES,
        ) or {}
        channel_id = str(hook.get("channel_id") or "")
        guild_id = str(hook.get("guild_id") or "")
        del hook  # token を含むので手元に残さない
        if not channel_id:
            raise RoomUnresolved(REASON_UNRESOLVABLE)
        channel = await discord_api_request(
            method="GET", path=f"/channels/{channel_id}", bot_token=bot_token,
            expected_statuses=(200,), max_retries=_MAX_RETRIES,
        ) or {}
    except DiscordAPIError as exc:
        # 404 / 401 / 403 は「引けない」、それ以外（429・5xx・通信）は「届かない」
        if exc.status_code in (401, 403, 404):
            raise RoomUnresolved(REASON_UNRESOLVABLE) from None
        raise RoomUnresolved(REASON_UNREACHABLE) from None
    name = channel.get("name")
    if not isinstance(name, str) or not guild_id:
        raise RoomUnresolved(REASON_UNRESOLVABLE)
    return RoomInfo(channel_id=channel_id, guild_id=guild_id, name=name)


async def registered_guild_ids(db: AsyncSession, tenant_id: int) -> set[str]:
    """その会社に登録されたサーバーの番号（purpose は問わない・空は除く）。"""
    result = await db.execute(
        # purpose は問わない（design.md §3-1）。purpose を列に出すのは purpose 指定の漏れ止め試験に沿うため
        text("SELECT purpose, guild_id FROM public.tenant_discord_config WHERE tenant_id = :tid"),
        {"tid": tenant_id},
    )
    return {str(r[1]) for r in result.all() if r[1]}


async def room_status(
    db: AsyncSession, tenant_id: int, rows: list[dict[str, Any]], bot_token: str | None
) -> list[dict[str, Any]]:
    """各行が「つながっている」かを返す。Discord に届かなくても例外にしない。"""
    guilds = await registered_guild_ids(db, tenant_id)
    out: list[dict[str, Any]] = []
    for row in rows:
        try:
            room = await resolve_room(row.get("webhook_url"), bot_token)
        except RoomUnresolved as exc:
            out.append({"id": row["id"], "syncable": False, "reason": exc.reason})
            continue
        if room.guild_id not in guilds:
            out.append({"id": row["id"], "syncable": False, "reason": REASON_NOT_REGISTERED})
        else:
            out.append({"id": row["id"], "syncable": True, "reason": None})
    return out


async def rename_room(channel_id: str, new_name: str, bot_token: str) -> str:
    """部屋の名前を変え、Discord が返した名前を戻す（Discord が形を整えることがある）。

    失敗は DiscordAPIError（status_code つき）のまま出す。
    """
    result = await discord_api_request(
        method="PATCH", path=f"/channels/{channel_id}", bot_token=bot_token,
        json={"name": new_name}, expected_statuses=(200,), max_retries=_MAX_RETRIES,
    ) or {}
    name = result.get("name")
    return name if isinstance(name, str) and name else new_name


async def resync_tenant(db_factory: Callable[[], Any], tenant_id: int, bot_token: str | None) -> int:
    """会社の全行を Discord の名前にそろえる。違う行だけ UPDATE し、変えた行数を戻す。"""
    changed = 0
    async with db_factory() as db:
        await set_tenant_context(db, tenant_id)
        try:
            result = await db.execute(
                text("SELECT id, channel_name, webhook_url FROM notification_channels "
                     "WHERE tenant_id = :tid ORDER BY id"),
                {"tid": tenant_id},
            )
            rows = [dict(r) for r in result.mappings().all()]
            for row in rows:
                try:
                    room = await resolve_room(row["webhook_url"], bot_token)
                except RoomUnresolved as exc:
                    logger.warning(
                        "[notice_room_sync] 部屋を引けず飛ばす tenant=%s channel_row=%s reason=%s",
                        tenant_id, row["id"], exc.reason,
                    )
                    continue
                if room.name == row["channel_name"]:
                    continue
                await db.execute(
                    text("UPDATE notification_channels SET channel_name = :name, updated_at = NOW() "
                         "WHERE id = :id AND tenant_id = :tid"),
                    {"name": room.name, "id": row["id"], "tid": tenant_id},
                )
                changed += 1
            if changed:
                await db.commit()
        finally:
            await reset_tenant_context(db, tenant_id)
    if changed:
        await publish_change(TOPIC_NOTIFICATION_CHANNELS, SCOPE_TENANT, tenant_id)
    return changed
