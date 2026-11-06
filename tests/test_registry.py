
import pytest

from app.config import get_settings
from app.database import init_db
from app.registry import (
    create_point,
    add_router,
    add_camera,
    list_points,
    list_cameras,
    record_status,
)


@pytest.mark.asyncio
async def test_device_registry(tmp_path):
    settings = get_settings()
    settings.database_path = tmp_path / "test.db"

    await init_db()

    point_id = await create_point(
        name="Точка №1",
        location="Київ",
        notes="Тестова точка",
    )

    router_id = await add_router(
        point_id=point_id,
        name="ERGO-001",
    )

    camera_id = await add_camera(
        point_id=point_id,
        name="Камера №1",
        model="Imou",
        imou_device_id="TEST-DEVICE-001",
    )

    await record_status(
        point_id=point_id,
        device_type="camera",
        device_ref=str(camera_id),
        status="online",
        source="test",
    )

    points = await list_points()
    cameras = await list_cameras(point_id)

    assert len(points) == 1
    assert points[0]["point_name"] == "Точка №1"
    assert points[0]["router_name"] == "ERGO-001"
    assert points[0]["camera_count"] == 1

    assert len(cameras) == 1
    assert cameras[0]["name"] == "Камера №1"

    assert router_id > 0
    assert camera_id > 0
