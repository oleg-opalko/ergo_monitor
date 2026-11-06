
import pytest

from app.config import get_settings
from app.database import init_db
from app.registry import create_point, add_camera, record_status
from app.monitors.status import (
    get_latest_status,
    get_status_history,
    get_point_status,
)


@pytest.mark.asyncio
async def test_status_monitoring(tmp_path):
    settings = get_settings()
    settings.database_path = tmp_path / "test_status.db"

    await init_db()

    point_id = await create_point(
        name="Точка тестування",
        location="Київ",
    )

    camera_id = await add_camera(
        point_id=point_id,
        name="Imou Test",
        model="Ranger",
        imou_device_id="TEST-STATUS-001",
    )

    # Камера онлайн
    await record_status(
        point_id=point_id,
        device_type="camera",
        device_ref=str(camera_id),
        status="online",
        source="test",
    )

    assert await get_point_status(point_id) == "online"

    # Камера втратила зв'язок
    await record_status(
        point_id=point_id,
        device_type="camera",
        device_ref=str(camera_id),
        status="offline",
        source="test",
    )

    assert await get_point_status(point_id) == "offline"

    latest = await get_latest_status(point_id)

    assert len(latest) == 1
    assert latest[0]["status"] == "offline"

    history = await get_status_history(point_id)

    assert len(history) == 2
    assert history[0]["status"] == "offline"
    assert history[1]["status"] == "online"
