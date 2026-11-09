
from dataclasses import dataclass
from typing import Protocol

from app.registry import record_status


@dataclass
class CameraCheckResult:
    status: str
    details: str | None = None


class ImouClient(Protocol):
    async def check_device(
        self,
        device_id: str,
    ) -> CameraCheckResult:
        ...


class SimulatedImouClient:
    """
    Тестовий клієнт, який імітує відповіді Imou API.
    Не здійснює реальних мережевих запитів.
    """

    def __init__(self, simulated_status: str = "online"):
        if simulated_status not in {"online", "offline", "unknown"}:
            raise ValueError("Неприпустимий тестовий статус")

        self.simulated_status = simulated_status

    async def check_device(
        self,
        device_id: str,
    ) -> CameraCheckResult:
        if not device_id:
            return CameraCheckResult(
                status="unknown",
                details="Не вказаний ідентифікатор камери",
            )

        return CameraCheckResult(
            status=self.simulated_status,
            details="Симульована відповідь Imou API",
        )


async def check_camera(
    point_id: int,
    camera_id: int,
    imou_device_id: str | None,
    client: ImouClient,
) -> CameraCheckResult:
    if not imou_device_id:
        result = CameraCheckResult(
            status="unknown",
            details="Відсутній Imou Device ID",
        )
    else:
        try:
            result = await client.check_device(imou_device_id)
        except Exception as exc:
            result = CameraCheckResult(
                status="unknown",
                details=f"Помилка перевірки: {type(exc).__name__}",
            )

    await record_status(
        point_id=point_id,
        device_type="camera",
        device_ref=str(camera_id),
        status=result.status,
        source="imou",
        details=result.details,
    )

    return result
