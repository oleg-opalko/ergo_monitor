import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from aiogram import Bot

from app.config import get_settings


logger = logging.getLogger(__name__)


async def notify_admins(bot: Bot | None, message: str) -> None:
    if bot is None:
        return
    timestamp = datetime.now(timezone.utc).astimezone(ZoneInfo("Europe/Kyiv"))
    text = f"{message}\n🕒 {timestamp:%d.%m %H:%M} за Києвом"
    for admin_id in get_settings().admin_ids:
        try:
            await bot.send_message(admin_id, text)
        except Exception:
            logger.exception("Could not send status notification to admin %s", admin_id)
