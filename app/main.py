
import asyncio
import logging

from aiogram import Bot, Dispatcher

from app.config import get_settings
from app.database import init_db
from app.bot.handlers import router
from app.monitors.imou_api import ImouApiClient
from app.monitors.agent_server import start_agent_server
from app.monitors.scheduler import (
    create_scheduler,
    run_monitoring_cycle,
)

from aiogram.fsm.storage.memory import MemoryStorage

from app.database_backup import create_database_backup

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger("ergo_monitor")


async def main() -> None:
    settings = get_settings()

    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN не заданий у .env")

    if not settings.admin_ids:
        raise RuntimeError("TELEGRAM_ADMIN_IDS не заданий у .env")

    logger.info("Starting %s", settings.app_name)

    await init_db()
    logger.info("Database initialized")
    try:
        backup_path = await asyncio.to_thread(create_database_backup)
        logger.info("Database backup created: %s", backup_path)
    except Exception:
        logger.exception("Could not create database backup")

    client = ImouApiClient()

    bot = Bot(token=settings.telegram_bot_token)
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.include_router(router)

    scheduler = create_scheduler(client, bot)
    agent_server = await start_agent_server(bot)

    try:
        scheduler.start()

        logger.info(
            "Scheduler started. Interval: %s seconds",
            settings.check_interval_seconds,
        )

        await run_monitoring_cycle(client, bot=bot)

        logger.info("Telegram bot is starting")

        await dispatcher.start_polling(
            bot,
            imou_client=client,
        )

    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)

        await agent_server.cleanup()

        await bot.session.close()

        logger.info("ERGO Monitor stopped")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutdown requested")
