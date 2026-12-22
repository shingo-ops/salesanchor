"""Discord Bot Gateway client — B方式: 共通bot1台 + guild_id振り分け (ADR-146).

A方式（テナント別bot）から B方式（共通bot + guild_id → tenant_id 逆引き）へ移行。

受信フロー:
  on_message(guild) → _resolve_tenant_id(guild_id) → ticket_channel_writer(tenant_id)
  on_raw_reaction_add/remove → _resolve_tenant_id(guild_id) → reaction_writer(tenant_id)

DM は B方式の対象外（guild_id を持たないため逆引き不能 — ADR-146 F7/PO決定）。

2026-10-02: 在庫受信の休眠スタブ（_process_message / _resume_missed_messages /
_process_dm_message）は Discord 在庫取り込み機能の削除に伴い撤去した。
経緯: docs/handoff/remove-discord-inventory-parse/design.md
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any, Callable

import discord
from sqlalchemy import text

from app.cache import close_redis, get_redis, init_redis
from app.discord_gateway import (
    bot_texts,
    staff_join,
    staff_join_texts,
    ticket_channel_creator,
    ticket_channel_writer,
    viewer_bot_texts,
    viewer_interview_notice,
    viewer_trial,
)
from app.discord_gateway.config import SingleBotConfig
from app.discord_gateway.reaction_writer import ReactionWriter
from app.services import notice_room_sync

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# JarvisDiscordClient (ADR-146 B方式)
# ---------------------------------------------------------------------------


class JarvisDiscordClient(discord.Client):
    """ADR-146 B方式: 共通bot1台で全テナントのguildを受信し guild_id でテナントを振り分ける。

    - on_message(guild):           _resolve_tenant_id(guild_id) → ticket_channel_writer
    - on_message(DM):              スキップ（B方式対象外 — F7/PO決定）
    - on_resumed:                  no-op（ログのみ）
    - on_interaction:              guild_id → tenant_id 逆引き → ticket_channel_creator
    - on_raw_reaction_add/remove:  guild_id → tenant_id 逆引き → reaction_writer
    - on_guild_channel_delete:     チケット部屋削除 → ticket-start 再表示 + lead の部屋ID消去
    """

    def __init__(
        self,
        *,
        db_factory: Callable[[], Any] | None = None,
        database_url: str | None = None,
    ) -> None:
        """Args:
            db_factory: AsyncSession factory（テスト時に差し込み可能）。
                None なら `app.database.AsyncSessionLocal` を遅延 import。
            database_url: asyncpg 用 DB 接続 URL。
                None なら DATABASE_URL 環境変数を使用。
                postgresql+asyncpg:// スキームは asyncpg 形式に正規化する。
        """
        intents = discord.Intents.none()
        intents.guilds = True
        intents.guild_messages = True
        intents.message_content = True
        intents.members = True
        intents.reactions = True
        intents.webhooks = True  # WEBHOOKS_UPDATE（知らせの送り先の付け替え。特別な許可は不要）
        # DM は B方式対象外のため dm_messages intent は不要
        super().__init__(intents=intents)
        self._db_factory_override = db_factory
        self._resumed_completed: set[str] = set()
        self._reconcile_task: asyncio.Task[None] | None = None
        self._viewer_sweep_task: asyncio.Task[None] | None = None
        self._viewer_interview_task: asyncio.Task[None] | None = None
        self._staff_join_sweep_task: asyncio.Task[None] | None = None
        self._notice_resync_task: asyncio.Task[None] | None = None

        # asyncpg 用 DB URL（postgresql+asyncpg:// → postgresql:// に正規化）
        raw_url = database_url or os.environ.get(
            "DATABASE_URL", "postgresql://myapp_user:password@postgres:5432/myapp_db"
        )
        self._asyncpg_database_url = raw_url.replace(
            "postgresql+asyncpg://", "postgresql://", 1
        )
        self.reaction_writer: ReactionWriter = ReactionWriter(self._asyncpg_database_url)

    # --- helpers ---------------------------------------------------------

    def _db_factory(self) -> Any:
        if self._db_factory_override is not None:
            return self._db_factory_override
        from app.database import AsyncSessionLocal
        return AsyncSessionLocal

    async def _resolve_tenant_id(self, guild_id: str) -> int | None:
        """guild_id から tenant_id を逆引きする (ADR-146 K2/K3).

        public.tenant_discord_config.guild_id → tenant_id の1対1マッピング。
        UNIQUE(guild_id) 制約はマイグレーション 20260626_120000 で付与済み。
        未登録 guild は None を返す（ログのみ・例外なし）。
        """
        db_factory = self._db_factory()
        try:
            async with db_factory() as session:  # type: ignore[misc]
                result = await session.execute(
                    text(
                        "SELECT tenant_id FROM public.tenant_discord_config"
                        " WHERE guild_id = :gid AND purpose = 'customer' LIMIT 1"
                    ),
                    {"gid": guild_id},
                )
                row = result.fetchone()
                return int(row[0]) if row else None
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception(
                "[discord-gateway] tenant_id 逆引き失敗 guild_id=%s: %s",
                guild_id,
                exc,
            )
            return None

    async def _tenant_ids_for_guild_any_purpose(self, guild_id: str) -> list[int]:
        """guild_id → 会社の番号（purpose は問わない・ADR-1095）。_resolve_tenant_id（customer 限定）は変えない。"""
        db_factory = self._db_factory()
        try:
            async with db_factory() as session:  # type: ignore[misc]
                result = await session.execute(
                    # purpose は問わない（自社用サーバーの部屋も対象。ADR-1095）。列に出すのは漏れ止め試験に沿うため
                    text("SELECT DISTINCT tenant_id, purpose FROM public.tenant_discord_config WHERE guild_id = :gid"),
                    {"gid": guild_id},
                )
                return sorted({int(r[0]) for r in result.fetchall()})
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("[discord-gateway] 会社の逆引き失敗(notice) guild_id=%s: %s", guild_id, exc)
            return []

    async def _resync_notice_rooms(self, guild_id: str) -> None:
        """そのサーバーの会社の知らせの送り先の名前を Discord にそろえる。失敗は警告だけ（落とさない）。"""
        bot_token = os.environ.get("DISCORD_BOT_TOKEN") or None
        for tenant_id in await self._tenant_ids_for_guild_any_purpose(guild_id):
            try:
                n = await notice_room_sync.resync_tenant(self._db_factory(), tenant_id, bot_token)
                if n:
                    logger.info("[discord-gateway] notice room names resynced tenant_id=%d rows=%d", tenant_id, n)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("[discord-gateway] notice room resync failed tenant_id=%d: %s", tenant_id, exc)

    async def _resync_all_notice_rooms(self) -> None:
        """起動時に1回。止まっていた間の変更を拾う。"""
        bot_token = os.environ.get("DISCORD_BOT_TOKEN") or None
        db_factory = self._db_factory()
        try:
            async with db_factory() as session:  # type: ignore[misc]
                result = await session.execute(
                    text("SELECT DISTINCT tenant_id, purpose FROM public.tenant_discord_config"
                         " WHERE guild_id IS NOT NULL AND guild_id <> ''")
                )
                tenant_ids = sorted({int(r[0]) for r in result.fetchall()})
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("[discord-gateway] notice resync 起動時の会社一覧失敗: %s", exc)
            return
        for tenant_id in tenant_ids:
            try:
                await notice_room_sync.resync_tenant(self._db_factory(), tenant_id, bot_token)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("[discord-gateway] notice resync(起動時) failed tenant_id=%d: %s", tenant_id, exc)

    # --- lifecycle hooks -------------------------------------------------

    async def setup_hook(self) -> None:
        """discord.py が接続前に呼ぶライフサイクルフック。asyncpg pool を初期化する。"""
        await self.reaction_writer.initialize()
        await init_redis()

    async def close(self) -> None:
        """クライアント終了時に asyncpg pool をクローズする。"""
        if self._reconcile_task is not None and not self._reconcile_task.done():
            self._reconcile_task.cancel()
        if self._viewer_sweep_task is not None and not self._viewer_sweep_task.done():
            self._viewer_sweep_task.cancel()
        if self._viewer_interview_task is not None and not self._viewer_interview_task.done():
            self._viewer_interview_task.cancel()
        if self._staff_join_sweep_task is not None and not self._staff_join_sweep_task.done():
            self._staff_join_sweep_task.cancel()
        if self._notice_resync_task is not None and not self._notice_resync_task.done():
            self._notice_resync_task.cancel()
        await self.reaction_writer.close()
        await close_redis()
        await super().close()

    # --- event handlers --------------------------------------------------

    async def on_ready(self) -> None:
        user = self.user
        logger.info(
            "[discord-gateway] READY (ADR-146 B方式) bot=%s#%s id=%s guilds=%d",
            user.name if user else "?",
            user.discriminator if user else "?",
            user.id if user else "?",
            len(self.guilds),
        )
        # READY 処理を塞がないよう、起動時点検は別タスクで1回だけ走らせる
        if self._reconcile_task is None:
            self._reconcile_task = asyncio.create_task(self._reconcile_ticket_channels())
        if self._viewer_sweep_task is None:
            self._viewer_sweep_task = asyncio.create_task(self._viewer_room_sweep_loop())
        if self._viewer_interview_task is None:
            self._viewer_interview_task = asyncio.create_task(self._viewer_interview_loop())
        if self._staff_join_sweep_task is None:
            self._staff_join_sweep_task = asyncio.create_task(self._staff_join_sweep_loop())
        if self._notice_resync_task is None:
            self._notice_resync_task = asyncio.create_task(self._resync_all_notice_rooms())

    async def _staff_join_sweep_loop(self) -> None:
        """持ち主のいないスタッフ登録の個室を、起動時に1回・その後24時間ごとに片付ける（失敗は警告のみ）。"""
        while True:
            try:
                db_factory = self._db_factory()
                for tenant_id, guild_id in await staff_join.list_own_guilds(db_factory):
                    guild = self.get_guild(int(guild_id))
                    if guild is not None:
                        await staff_join.sweep_orphan_rooms(guild, db_factory, tenant_id)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("[staff-join] sweep loop failed: %s", type(exc).__name__)
            await asyncio.sleep(86400)

    async def _viewer_room_sweep_loop(self) -> None:
        """消された閲覧者の部屋を、起動時に1回・その後24時間ごとに片付ける（失敗は警告のみ）。"""
        while True:
            try:
                db_factory = self._db_factory()
                config = await viewer_trial.load_config(db_factory)
                if config is not None:
                    guild = self.get_guild(int(config.guild_id))
                    if guild is not None:
                        await viewer_trial.sweep_orphan_rooms(guild, db_factory, config)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("[viewer-trial] sweep loop failed: %s", exc)
            await asyncio.sleep(86400)

    async def _viewer_interview_loop(self) -> None:
        """お試し期限の前日に面談のお願いを部屋へ送る。1時間ごと（失敗は警告のみ）。"""
        while True:
            try:
                await viewer_interview_notice.run_once(
                    self._db_factory(), get_redis(), datetime.now(timezone.utc)
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("[viewer-interview] loop failed: %s", type(exc).__name__)
            await asyncio.sleep(viewer_interview_notice.LOOP_INTERVAL_SECONDS)

    async def _reconcile_ticket_channels(self) -> None:
        """Gateway 停止中に削除されたチケットチャンネルを復旧する（失敗は警告のみ）。"""
        for guild in list(self.guilds):
            try:
                tenant_id = await self._resolve_tenant_id(str(guild.id))
                if tenant_id is None:
                    continue
                await ticket_channel_creator.reconcile_deleted_ticket_channels(
                    guild, tenant_id, self._db_factory(), http=self.http
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "[discord-gateway] ticket reconcile failed guild_id=%s: %s",
                    guild.id,
                    exc,
                    exc_info=True,
                )

    async def on_guild_channel_update(
        self, before: discord.abc.GuildChannel, after: discord.abc.GuildChannel
    ) -> None:
        """部屋の名前が変わったとき、知らせの送り先の名前をそろえる（ADR-1095）。名前が同じなら何もしない。"""
        if getattr(before, "name", None) == getattr(after, "name", None):
            return
        await self._resync_notice_rooms(str(after.guild.id))

    async def on_webhooks_update(self, channel: discord.abc.GuildChannel) -> None:
        """Webhook が付け替えられたとき、同じくそろえる。"""
        await self._resync_notice_rooms(str(channel.guild.id))

    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        """チケットチャンネル削除時: ticket-start を再表示し lead の部屋番号を消す。"""
        if not isinstance(channel, discord.TextChannel):
            return
        guild = channel.guild
        tenant_id = await self._resolve_tenant_id(str(guild.id))
        if tenant_id is None:
            return
        try:
            restored = await ticket_channel_creator.restore_after_ticket_deleted(
                guild, tenant_id, channel.id, self._db_factory(), http=self.http
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "[discord-gateway] ticket delete restore failed tenant_id=%d channel=%s: %s",
                tenant_id,
                channel.id,
                exc,
                exc_info=True,
            )
            return
        if restored:
            logger.info(
                "[discord-gateway] ticket channel deleted → restored tenant_id=%d "
                "channel=%s leads=%d",
                tenant_id,
                channel.id,
                restored,
            )

    async def on_resumed(self) -> None:
        """no-op（ログのみ）."""
        logger.info("[discord-gateway] RESUMED")

    async def on_disconnect(self) -> None:
        logger.warning("[discord-gateway] DISCONNECT")

    async def on_interaction(self, interaction: discord.Interaction) -> None:
        """ボタン押下: ticket_open ボタンでプライベートチャンネルを自動発行する。

        B方式: guild_id → _resolve_tenant_id() でテナントを動的に解決する。
        custom_id が "ticket_open" で始まるボタン操作のみ処理する。
        """
        custom_id: str = (interaction.data or {}).get("custom_id", "")  # type: ignore[arg-type]
        if custom_id.startswith(viewer_bot_texts.VIEWER_CUSTOM_ID_PREFIX):
            try:
                await viewer_trial.handle_interaction(interaction, self._db_factory())
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                logger.warning("[viewer-trial] handler failed", exc_info=True)
            return
        if custom_id.startswith(staff_join_texts.CUSTOM_ID_PREFIX):
            try:
                await staff_join.handle_interaction(interaction, self._db_factory())
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                logger.warning("[staff-join] handler failed", exc_info=True)
            return
        if interaction.type != discord.InteractionType.component:
            return
        custom_id: str = (interaction.data or {}).get("custom_id", "")  # type: ignore[arg-type]
        if not custom_id.startswith(bot_texts.TICKET_BUTTON_CUSTOM_ID):
            return

        # 3 秒以内に応答しないと Discord がタイムアウトするため先に defer。
        # コンポーネント操作の defer() は DEFERRED_UPDATE_MESSAGE(6)＝ローディング表示なしの無言 ACK。
        # 成功時は何も送らない（新チャンネルが現れること自体が結果）。エラー時のみ followup で ephemeral 通知。
        try:
            await interaction.response.defer()
        except discord.HTTPException:
            return

        guild = interaction.guild
        member = interaction.user
        if guild is None or not isinstance(member, discord.Member):
            await interaction.followup.send(
                bot_texts.GUILD_ONLY, ephemeral=True
            )
            return

        # B方式: guild_id から tenant_id を動的解決
        tenant_id = await self._resolve_tenant_id(str(guild.id))
        if tenant_id is None:
            logger.warning(
                "[ticket] unknown guild_id=%s — tenant 未登録のため ticket 発行スキップ",
                guild.id,
            )
            await interaction.followup.send(
                bot_texts.GUILD_NOT_REGISTERED,
                ephemeral=True,
            )
            return

        db_factory = self._db_factory()
        async with db_factory() as session:
            config = await ticket_channel_creator.get_ticket_config(
                session, tenant_id
            )

        if config is None:
            logger.warning(
                "[ticket] config not set tenant_id=%d guild_id=%s", tenant_id, guild.id
            )
            await interaction.followup.send(
                bot_texts.TICKET_NOT_CONFIGURED,
                ephemeral=True,
            )
            return

        channel = await ticket_channel_creator.get_or_create_ticket_channel(
            guild=guild,
            config=config,
            member=member,
            tenant_id=tenant_id,
            db_factory=db_factory,
        )

        if channel is None:
            await interaction.followup.send(
                bot_texts.TICKET_CREATE_FAILED,
                ephemeral=True,
            )
            return

        logger.info(
            "[ticket] interaction handled tenant_id=%d guild_id=%s user=%s channel=%s",
            tenant_id,
            guild.id,
            member.id,
            channel.id,
        )

    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        """Process reaction add events from guild channels."""
        if not payload.guild_id:
            return  # DM は対象外
        await self._process_reaction(payload, action="add")

    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
        """Process reaction remove events from guild channels."""
        if not payload.guild_id:
            return
        await self._process_reaction(payload, action="remove")

    async def _process_reaction(self, payload: discord.RawReactionActionEvent, action: str) -> None:
        """guild_id → tenant_id 逆引き → reaction_writer に委譲する。"""
        guild_id = str(payload.guild_id)
        tenant_id = await self._resolve_tenant_id(guild_id)
        if tenant_id is None:
            logger.debug(
                "[discord-gateway] reaction: unknown guild_id=%s — 未登録 guild のため無視",
                guild_id,
            )
            return

        # Bot 自身のリアクション（受信箱から REST 経由で付与）も Gateway が唯一の書き手として記録する
        is_bot_reaction = bool(self.user and payload.user_id == self.user.id)

        try:
            await self.reaction_writer.process_reaction(
                tenant_id=tenant_id,
                channel_id=str(payload.channel_id),
                message_id=str(payload.message_id),
                user_id=str(payload.user_id),
                emoji=payload.emoji,
                member=payload.member,
                action=action,
                is_bot_reaction=is_bot_reaction,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "[discord-gateway] reaction routing failed tenant_id=%d msg=%s action=%s: %s",
                tenant_id,
                payload.message_id,
                action,
                exc,
                exc_info=True,
            )

    async def on_message(self, message: discord.Message) -> None:  # type: ignore[override]
        """MESSAGE_CREATE: guild メッセージのみ処理する (ADR-146 B方式).

        DM (guild=None): B方式対象外のためスキップ（F7/PO決定）。
        Guild メッセージ: guild_id → tenant_id 逆引き → ticket_channel_writer。
        """
        if getattr(message.author, "bot", False):
            return
        if message.guild is None:
            # DM は B方式対象外（guild_id を持たないため逆引き不能）
            logger.debug("[discord-gateway] DM skipped (B方式対象外 ADR-146 F7)")
            return
        await self._process_guild_message(message)

    async def _process_guild_message(self, message: discord.Message) -> None:
        """guild メッセージを guild_id → tenant_id 逆引きして ticket_channel_writer に委譲する."""
        guild_id = str(message.guild.id)  # type: ignore[union-attr]
        tenant_id = await self._resolve_tenant_id(guild_id)
        if tenant_id is None:
            logger.info(
                "[discord-gateway] unknown guild_id=%s — 未登録 guild のため無視",
                guild_id,
            )
            return

        try:
            await ticket_channel_writer.process_ticket_channel_message(
                self._db_factory(),
                tenant_id=tenant_id,
                message=message,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "[discord-gateway] ticket channel routing failed tenant_id=%d msg=%s: %s",
                tenant_id,
                getattr(message, "id", "?"),
                exc,
                exc_info=True,
            )


_MAX_RECONNECT_ATTEMPTS = 10


async def run_gateway(config: SingleBotConfig) -> None:
    """共通 Gateway 接続を維持する (ADR-146 B方式).

    reconnect=False で discord.py 内部の無制限再接続を無効化し、
    外側の while ループが指数バックオフで再接続を管理する。
    """
    backoff = 5
    max_backoff = 60
    reconnect_count = 0
    while True:
        client = JarvisDiscordClient()
        try:
            await client.start(config.bot_token, reconnect=False)
        except discord.LoginFailure:
            logger.critical(
                "[discord-gateway] LoginFailure — Token 不正/失効。"
                "Discord Developer Portal で Token を再発行し GitHub Secrets を更新すること"
            )
            raise
        except asyncio.CancelledError:
            logger.info("[discord-gateway] CancelledError — shutdown")
            await client.close()
            raise
        except Exception as exc:
            reconnect_count += 1
            logger.exception(
                "[discord-gateway] 例外発生 exc_type=%s, %d 秒後に再起動 (attempt %d/%d)",
                type(exc).__name__,
                backoff,
                reconnect_count,
                _MAX_RECONNECT_ATTEMPTS,
            )
            if reconnect_count >= _MAX_RECONNECT_ATTEMPTS:
                logger.critical(
                    "[discord-gateway] 最大再接続回数 (%d) を超えました — "
                    "手動で Bot Token を確認し再起動してください",
                    _MAX_RECONNECT_ATTEMPTS,
                )
                raise RuntimeError(
                    "Discord gateway max reconnect attempts reached"
                ) from exc
            try:
                await client.close()
            except Exception:
                pass
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, max_backoff)
        else:
            reconnect_count = 0
            logger.info(
                "[discord-gateway] 正常切断 — %d 秒後に再接続",
                backoff,
            )
            try:
                await client.close()
            except Exception:
                pass
            await asyncio.sleep(backoff)
