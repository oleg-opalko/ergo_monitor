
import pytest

from app.config import get_settings
from app.database import init_db
from app.registry import create_point, add_camera
from app.monitors.imou import (
    SimulatedImouClient,
    check_camera,
)


@pytest.mark.asyncio
async def test_imou_online(tmp_path):
    get_settings().database_path = tmp_path / "imou_online.db"
    await init_db()

    point_id = await create_point("Тестова точка")

    camera_id = await add_camera(
        point_id=point_id,
        name="Imou Test",
        model="Ranger",
        imou_device_id="TEST-001",
    )

    client = SimulatedImouClient("online")

    result = await check_camera(
        point_id,
        camera_id,
        "TEST-001",
        client,
    )

    assert result.status == "online"


@pytest.mark.asyncio
async def test_imou_offline(tmp_path):
    get_settings().database_path = tmp_path / "imou_offline.db"
    await init_db()

    point_id = await create_point("Тестова точка")

    camera_id = await add_camera(
        point_id=point_id,
        name="Imou Test",
        imou_device_id="TEST-002",
    )

    client = SimulatedImouClient("offline")

    result = await check_camera(
        point_id,
        camera_id,
        "TEST-002",
        client,
    )

    assert result.status == "offline"


@pytest.mark.asyncio
async def test_imou_missing_device_id(tmp_path):
    get_settings().database_path = tmp_path / "imou_unknown.db"
    await init_db()

    point_id = await create_point("Тестова точка")

    camera_id = await add_camera(
        point_id=point_id,
        name="Imou Test",
    )

    client = SimulatedImouClient("online")

    result = await check_camera(
        point_id,
        camera_id,
        None,
        client,
    )

    assert result.status == "unknown"
