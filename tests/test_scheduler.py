
import pytest

from app.config import get_settings
from app.database import init_db
from app.registry import create_point, add_camera
from app.monitors.status import get_latest_status
from app.monitors.imou import SimulatedImouClient
from app.monitors.scheduler import run_monitoring_cycle


@pytest.mark.asyncio
async def test_monitoring_cycle(tmp_path):
    get_settings().database_path = tmp_path / "scheduler.db"
    await init_db()

    point_id = await create_point("Точка №1")

    await add_camera(
        point_id=point_id,
        name="Imou №1",
        imou_device_id="TEST-SCHEDULER-001",
    )

    client = SimulatedImouClient("online")

    await run_monitoring_cycle(client)

    statuses = await get_latest_status(point_id)

    assert len(statuses) == 1
    assert statuses[0]["status"] == "online"
    assert statuses[0]["source"] == "imou"
