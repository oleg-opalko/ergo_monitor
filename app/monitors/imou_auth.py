"""Local persistence and refresh for Imou Open Platform credentials."""

import asyncio
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

from app.config import get_settings
from app.monitors.imou_api import ImouApiError, calculate_sign


class ImouCredentialsMissing(Exception):
    pass


_refresh_lock = asyncio.Lock()


def _credentials_path() -> Path:
    return get_settings().imou_credentials_path


def _read_credentials() -> dict[str, Any]:
    path = _credentials_path()
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    settings = get_settings()
    return {
        "app_id": settings.imou_app_id,
        "app_secret": settings.imou_app_secret,
    }


def _write_credentials(credentials: dict[str, Any]) -> None:
    path = _credentials_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(credentials), encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(path)
    path.chmod(0o600)


async def _request_access_token(
    app_id: str,
    app_secret: str,
    *,
    api_base_url: str | None = None,
    timeout: int | None = None,
) -> tuple[str, int]:
    settings = get_settings() if api_base_url is None or timeout is None else None
    api_base_url = api_base_url or settings.imou_api_base_url
    timeout = timeout if timeout is not None else settings.request_timeout_seconds
    timestamp = int(time.time())
    nonce = str(uuid.uuid4())
    payload = {
        "system": {
            "ver": "1.0",
            "appId": app_id,
            "sign": calculate_sign(timestamp, nonce, app_secret),
            "time": timestamp,
            "nonce": nonce,
        },
        "id": str(uuid.uuid4()),
        "params": {},
    }
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{api_base_url.rstrip('/')}/openapi/accessToken",
                json=payload,
                headers={"Content-Type": "application/json;charset=UTF-8"},
            )
            response.raise_for_status()
            body = response.json()
    except httpx.HTTPStatusError as exc:
        raise ImouApiError(f"Imou повернув HTTP {exc.response.status_code}") from exc
    except httpx.RequestError as exc:
        raise ImouApiError(f"Не вдалося з’єднатися з Imou ({type(exc).__name__})") from exc
    except ValueError as exc:
        raise ImouApiError("Imou повернув некоректну JSON-відповідь") from exc

    result = body.get("result") or {}
    if str(result.get("code")) != "0":
        raise ImouApiError(
            f"Imou не видав токен (код {result.get('code', 'невідомий')})"
        )
    data = result.get("data") or {}
    token = data.get("accessToken")
    expires_in = data.get("expireTime")
    if not token or not isinstance(expires_in, (int, float)):
        raise ImouApiError("У відповіді Imou немає токена або терміну його дії")
    return str(token), int(expires_in)


async def get_valid_credentials(force_refresh: bool = False) -> dict[str, Any]:
    async with _refresh_lock:
        credentials = _read_credentials()
        app_id = credentials.get("app_id")
        app_secret = credentials.get("app_secret")
        if not app_id or not app_secret:
            raise ImouCredentialsMissing

        if (
            not force_refresh
            and credentials.get("access_token")
            and credentials.get("expires_at", 0) > time.time() + 300
        ):
            return credentials

        token, expires_in = await _request_access_token(app_id, app_secret)
        credentials.update(
            access_token=token,
            expires_at=time.time() + expires_in,
        )
        _write_credentials(credentials)
        return credentials


async def authorize_and_save(app_id: str, app_secret: str) -> int:
    app_id = app_id.strip()
    app_secret = app_secret.strip()
    if not app_id or not app_secret:
        raise ValueError("App ID та App Secret обов’язкові")
    token, expires_in = await _request_access_token(app_id, app_secret)
    _write_credentials({
        "app_id": app_id,
        "app_secret": app_secret,
        "access_token": token,
        "expires_at": time.time() + expires_in,
    })
    return expires_in
