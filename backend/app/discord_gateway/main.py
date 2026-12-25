import asyncio
import logging
import os
import signal
import sys

from app.container_alive import GATEWAY_ALIVE_PATH, TOUCH_INTERVAL_SECONDS, touch_alive
from app.discord_gateway.client import run_gateway
from app.discord_gateway.config import SingleBotConfig, get_log_level, load_single_bot_config
from app.log_redaction import install_webhook_log_redaction

logger = logging.getLogger(__name__)


def _fatal_cooldown_seconds() -> int:
    """致命的エラーで非ゼロ終了する前のクールダウン秒数（既定 60s）。

    Docker `restart: unless-stopped` は exit のたびにコンテナを再起動する。
    Token 失効等で起動直後に毎回 fatal になると、再起動→Discord 再接続が高頻度で
    繰り返され、短時間に大量接続 → Discord による Bot Token 自動リセットを招く
    （2026-06-02 実発生）。終了前にクールダウンを挟み再起動頻度を抑える。
    """
    try:
        return max(0, int(os.getenv("DISCORD_GATEWAY_FATAL_COOLDOWN", "60")))
    except ValueError:
        return 60


def _setup_logging() -> None:
    logging.basicConfig(
        level=get_log_level(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    install_webhook_log_redaction()


def _install_signal_handlers(stop_event: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop_event.set)


async def _run_with_shutdown(config: SingleBotConfig | None) -> int:
    stop_event = asyncio.Event()
    _install_signal_handlers(stop_event)

    if config is None:
        logger.warning(
            "[discord-gateway] DISCORD_BOT_TOKEN が未設定のため idle で待機します"
        )
        await stop_event.wait()
        return 0

    logger.info("[discord-gateway] 起動 (ADR-146 B方式: 共通bot1台)")

    gw_task = asyncio.create_task(run_gateway(config), name="gw-common")
    stop_task = asyncio.create_task(stop_event.wait(), name="gw-shutdown-wait")

    try:
        done, _ = await asyncio.wait(
            [gw_task, stop_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        if stop_task in done:
            logger.info("[discord-gateway] SIGTERM 受信、graceful shutdown 開始")
            gw_task.cancel()
            await asyncio.gather(gw_task, return_exceptions=True)
        else:
            stop_task.cancel()

        results = await asyncio.gather(gw_task, return_exceptions=True)
    except asyncio.CancelledError:
        gw_task.cancel()
        await asyncio.gather(gw_task, return_exceptions=True)
        raise

    fatal = [
        r
        for r in results
        if isinstance(r, Exception) and not isinstance(r, asyncio.CancelledError)
    ]
    if fatal:
        cooldown = _fatal_cooldown_seconds()
        logger.critical(
            "[discord-gateway] 致命的エラー、%d 秒クールダウン後に非ゼロ終了します"
            "（Docker 再起動の連打による Discord 再接続storm→token reset を防ぐ）",
            cooldown,
        )
        if cooldown > 0:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=cooldown)
            except asyncio.TimeoutError:
                pass
        return 1
    return 0


async def _alive_loop() -> None:
    """ADR-1012 段階3 便D: イベントループが回っている間、30 秒ごとに印を更新する。"""
    while True:
        touch_alive(GATEWAY_ALIVE_PATH)
        await asyncio.sleep(TOUCH_INTERVAL_SECONDS)


async def _main_async() -> int:
    alive_task = asyncio.create_task(_alive_loop(), name="gw-alive")
    try:
        try:
            config = load_single_bot_config()
        except RuntimeError as e:
            logger.warning("[discord-gateway] %s — idle で待機します", e)
            config = None
        return await _run_with_shutdown(config)
    finally:
        alive_task.cancel()
        await asyncio.gather(alive_task, return_exceptions=True)


def main() -> int:
    _setup_logging()
    try:
        return asyncio.run(_main_async())
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
