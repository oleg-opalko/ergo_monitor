
from typing import Any

from app.database import get_connection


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
        return [dict(row) for row in rows]


async def get_status_history(
    point_id: int,
    limit: int = 50,
) -> list[dict[str, Any]]:
    if limit < 1:
        raise ValueError("Ліміт має бути більшим за нуль")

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
            ORDER BY id DESC
            LIMIT ?
            """,
            (point_id, limit),
        )

        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def get_point_status(point_id: int) -> str:
    statuses = await get_latest_status(point_id)

    if not statuses:
        return "unknown"

    values = [item["status"] for item in statuses]

    if "offline" in values:
        return "offline"

    if "unknown" in values:
        return "unknown"

    return "online"
