
import base64
import hashlib
import hmac
import time
import uuid
from typing import Any

import httpx

from app.config import get_settings


class ImouApiError(Exception):
    """Помилка взаємодії з Imou Open API."""


def calculate_sign(timestamp: int, nonce: str, app_secret: str) -> str:
    """Формує підпис відповідно до специфікації Imou."""

    source = (
        f"time:{timestamp},"
        f"nonce:{nonce},"
        f"appSecret:{app_secret}"
    )

    password = hashlib.sha256(
        app_secret.encode("utf-8")
    ).hexdigest().lower()

    digest = hmac.new(
        password.encode("utf-8"),
        source.encode("utf-8"),
        hashlib.sha256,
    ).digest()

    return base64.b64encode(digest).decode("utf-8")


class ImouApiClient:
    def __init__(self, credentials_provider=None, *, base_url=None, timeout=None):
        settings = None
        if base_url is None or timeout is None:
            settings = get_settings()
        self.settings = settings
        self.base_url = (
            base_url if base_url is not None else settings.imou_api_base_url
        ).rstrip("/")
        self.timeout = timeout if timeout is not None else settings.request_timeout_seconds
        self.credentials_provider = credentials_provider
        self._devices_cache: dict[str, dict[str, Any]] | None = None
        self._cache_error: str | None = None

    async def request(
        self,
        method: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:

        url = f"{self.base_url}/openapi/{method}"
        for attempt in range(2):
            if self.credentials_provider is None:
                from app.monitors.imou_auth import get_valid_credentials

                credentials = await get_valid_credentials(force_refresh=attempt == 1)
            else:
                credentials = await self.credentials_provider.get_valid_credentials(
                    force_refresh=attempt == 1
                )
            timestamp = int(time.time())
            nonce = str(uuid.uuid4())
            request_params = dict(params or {})
            request_params["token"] = credentials["access_token"]
            payload = {
                "system": {
                    "ver": "1.0",
                    "appId": credentials["app_id"],
                    "sign": calculate_sign(timestamp, nonce, credentials["app_secret"]),
                    "time": timestamp,
                    "nonce": nonce,
                },
                "id": str(uuid.uuid4()),
                "params": request_params,
            }
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        url,
                        json=payload,
                        headers={"Content-Type": "application/json;charset=UTF-8"},
                    )
                    response.raise_for_status()
                    data = response.json()
            except httpx.HTTPStatusError as exc:
                raise ImouApiError(f"HTTP-помилка Imou: {exc.response.status_code}") from exc
            except httpx.RequestError as exc:
                raise ImouApiError(f"Помилка з'єднання з Imou: {type(exc).__name__}") from exc
            except ValueError as exc:
                raise ImouApiError("Imou повернув некоректну JSON-відповідь") from exc

            result = data.get("result") or {}
            code = str(result.get("code", ""))
            if code == "TK1002" and attempt == 0:
                continue
            if code != "0":
                raise ImouApiError(
                    f"Imou API помилка {code}: {result.get('msg', 'Невідома помилка')}"
                )
            return result.get("data") or {}

    async def list_devices(self) -> list[dict[str, Any]]:
        """Return every device currently visible in the Imou account."""
        devices: list[dict[str, Any]] = []
        page = 1
        while True:
            data = await self.request(
                "v2/device.detail.page",
                {"page": page, "pageSize": 50, "source": "bindAndShare"},
            )
            batch = data.get("deviceList") or []
            devices.extend(batch)
            if len(batch) < 50:
                return devices
            page += 1

    async def refresh_device_cache(self) -> None:
        self._devices_cache = {
            str(item.get("deviceId")): item
            for item in await self.list_devices()
            if item.get("deviceId")
        }
        self._cache_error = None

    async def check_device(self, device_id: str):
        from app.monitors.imou import CameraCheckResult

        if self._devices_cache is None:
            await self.refresh_device_cache()
        if self._cache_error:
            return CameraCheckResult("unknown", self._cache_error)
        device = self._devices_cache.get(device_id)
        if not device:
            return CameraCheckResult("unknown", "Камеру не знайдено в Imou Cloud")
        status = str(device.get("deviceStatus", "")).lower()
        # Imou status fields are commonly 1/0; handle both documented forms.
        online = status in {"1", "online", "on"}
        offline = status in {"0", "offline", "off", "sleep"}
        return CameraCheckResult(
            status="online" if online else "offline" if offline else "unknown",
            details=f"Imou deviceStatus={status or 'missing'}",
        )
