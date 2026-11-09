
import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import get_settings
from app.registry import list_active_cameras
from app.monitors.imou import ImouClient, check_camera
from app.monitors.imou_api import ImouApiClient


logger = logging.getLogger(__name__)


async def run_monitoring_cycle(
    client: ImouClient | None = None,
) -> None:
    client = client or ImouApiClient()
    if isinstance(client, ImouApiClient):
        try:
            await client.refresh_device_cache()
        except Exception as exc:
            logger.exception("Не вдалося оновити список пристроїв Imou")
            client._devices_cache = {}
            client._cache_error = f"Imou API недоступний ({type(exc).__name__})"
    cameras = await list_active_cameras()

    if not cameras:
        logger.info("Немає активних камер для перевірки")
        return

    semaphore = asyncio.Semaphore(10)

    async def check_one(camera: dict) -> None:
        async with semaphore:
            try:
                result = await check_camera(
                    point_id=camera["point_id"],
                    camera_id=camera["camera_id"],
                    imou_device_id=camera["imou_device_id"],
                    client=client,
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
) -> AsyncIOScheduler:
    settings = get_settings()

    client = client or ImouApiClient()

    scheduler = AsyncIOScheduler()

    scheduler.add_job(
        run_monitoring_cycle,
        trigger="interval",
        seconds=settings.check_interval_seconds,
        args=[client],
        id="camera_monitoring",
        max_instances=1,
        coalesce=True,
    )

    return scheduler
