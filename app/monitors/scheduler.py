
import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiogram import Bot

from app.config import get_settings
from app.database_backup import create_database_backup
from app.registry import list_active_cameras, purge_old_status_events
from app.monitors.imou import ImouClient, check_camera
from app.monitors.imou_api import ImouApiClient
from app.monitors.notifications import notify_admins
from app.monitors.system_status import record_service_status
from app.monitors.status import get_device_status


logger = logging.getLogger(__name__)


async def run_monitoring_cycle(
    client: ImouClient | None = None,
    point_id: int | None = None,
    bot: Bot | None = None,
) -> None:
    offline_agents = await purge_old_status_events()
    for agent in offline_agents:
        await notify_admins(
            bot,
            f"🔴 Агент ESP32 на об’єкті «{agent['point_name']}» не надсилає звіти.",
        )
    client = client or ImouApiClient()
    api_recovered = False
    if isinstance(client, ImouApiClient):
        api_status = "online"
        api_error = None
        try:
            await client.refresh_device_cache()
        except Exception as exc:
            logger.exception("Не вдалося оновити список пристроїв Imou")
            client._devices_cache = {}
            client._cache_error = f"Imou API недоступний ({type(exc).__name__})"
            api_status = "offline"
            api_error = client._cache_error

        previous_status = await record_service_status(
            "imou_api", api_status, api_error
        )
        api_recovered = api_status == "online" and previous_status == "offline"
        if bot and api_status == "offline" and previous_status != "offline":
            await notify_admins(
                bot,
                "⚠️ Imou API недоступний або авторизація не пройшла. "
                "Статуси камер можуть бути невідомими.",
            )
        elif bot and api_status == "online" and previous_status == "offline":
            await notify_admins(
                bot,
                "✅ Зв’язок з Imou API відновлено. Перевірки камер продовжилися.",
            )
    cameras = await list_active_cameras()
    if point_id is not None:
        cameras = [camera for camera in cameras if camera["point_id"] == point_id]

    if not cameras:
        logger.info("Немає активних камер для перевірки")
        return

    semaphore = asyncio.Semaphore(10)

    async def check_one(camera: dict) -> None:
        async with semaphore:
            try:
                previous = await get_device_status(
                    camera["point_id"], "camera", camera["camera_id"]
                )
                result = await check_camera(
                    point_id=camera["point_id"],
                    camera_id=camera["camera_id"],
                    imou_device_id=camera["imou_device_id"],
                    client=client,
                )
                if (
                    bot
                    and not api_recovered
                    and previous
                    and previous["status"] != result.status
                    and result.status in {"online", "offline"}
                ):
                    await notify_admins(
                        bot,
                        f"{'🟢' if result.status == 'online' else '🔴'} Камера «{camera['camera_name']}» "
                        f"на об’єкті «{camera['point_name']}»: "
                        f"{previous['status'].upper()} → {result.status.upper()}.",
                    )

                logger.info(
                    "Камера %s (точка %s): %s",
                    camera["camera_name"],
                    camera["point_id"],
                    result.status,
                )
            except Exception:
                logger.exception(
                    "Помилка обробки камери %s",
                    camera["camera_id"],
                )

    await asyncio.gather(
        *(check_one(camera) for camera in cameras)
    )


def create_scheduler(
    client: ImouClient | None = None,
    bot: Bot | None = None,
) -> AsyncIOScheduler:
    settings = get_settings()

    client = client or ImouApiClient()

    scheduler = AsyncIOScheduler()

    scheduler.add_job(
        run_monitoring_cycle,
        trigger="interval",
        seconds=settings.check_interval_seconds,
        args=[client],
        kwargs={"bot": bot},
        id="camera_monitoring",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        create_database_backup,
        trigger="interval",
        days=1,
        id="database_backup",
        max_instances=1,
        coalesce=True,
    )

    return scheduler
