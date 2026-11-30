
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import get_settings
from app.database import get_connection


def mark_stale_device(event: dict[str, Any]) -> dict[str, Any]:
    if event["device_type"] == "camera":
        interval = get_settings().check_interval_seconds
    elif (
        event["device_type"] == "router"
        and event["source"] == "esp32_agent"
        and event["device_ref"] != "esp32:agent"
    ):
        interval = get_settings().agent_interval_seconds
    else:
        return event
    checked_at = datetime.strptime(event["checked_at"], "%Y-%m-%d %H:%M:%S").replace(
        tzinfo=timezone.utc
    )
    stale_after = interval * 3
    if datetime.now(timezone.utc) - checked_at > timedelta(seconds=stale_after):
        event["stale"] = True
        event["status"] = "unknown"
    return event


async def get_latest_status(
    point_id: int,
) -> list[dict[str, Any]]:
    async with get_connection() as db:
        cursor = await db.execute(
            """
            SELECT
                device_type,
                device_ref,
                status,
                source,
                details,
                checked_at
            FROM status_events
            WHERE point_id = ?
              AND id IN (
                  SELECT MAX(id)
                  FROM status_events
                  WHERE point_id = ?
                  GROUP BY device_type, device_ref
              )
            ORDER BY device_type, device_ref
            """,
            (point_id, point_id),
        )

        rows = await cursor.fetchall()
        return [mark_stale_device(dict(row)) for row in rows]


async def get_status_history(
    point_id: int,
) -> list[dict[str, Any]]:
    async with get_connection() as db:
        cursor = await db.execute(
            """
            SELECT
                device_type,
                device_ref,
                status,
                source,
                details,
                checked_at
            FROM status_events
            WHERE point_id = ?
              AND checked_at >= datetime('now', '-72 hours')
              AND (
                  device_type = 'camera'
                  OR (device_type = 'router' AND source = 'esp32_agent')
              )
            ORDER BY id DESC
            """,
            (point_id,),
        )

        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def get_point_status(point_id: int) -> str:
    statuses = [
        item["status"]
        for item in await get_latest_status(point_id)
        if item["device_type"] == "camera"
    ]

    if not statuses:
        return "unknown"

    if "online" in statuses:
        return "online"
    if all(status == "offline" for status in statuses):
        return "offline"
    return "unknown"

async def get_device_status(
    point_id: int,
    device_type: str,
    device_ref: str | int,
) -> dict[str, Any] | None:
    if device_type not in {"router", "camera"}:
        raise ValueError("Невідомий тип пристрою")

    async with get_connection() as db:
        cursor = await db.execute(
            """
            SELECT
                device_type,
                device_ref,
                status,
                source,
                details,
                checked_at
            FROM status_events
            WHERE point_id = ?
              AND device_type = ?
              AND device_ref = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (point_id, device_type, str(device_ref)),
        )

        row = await cursor.fetchone()
        return mark_stale_device(dict(row)) if row else None
