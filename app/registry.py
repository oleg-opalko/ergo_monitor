
from typing import Any

from app.database import get_connection


async def create_point(
    name: str,
    location: str | None = None,
    notes: str | None = None,
) -> int:
    name = name.strip()

    if not name:
        raise ValueError("Назва точки не може бути порожньою")

    async with get_connection() as db:
        cursor = await db.execute(
            """
            INSERT INTO points (name, location, notes)
            VALUES (?, ?, ?)
            """,
            (name, location, notes),
        )
        await db.commit()

        return cursor.lastrowid


async def delete_point(point_id: int) -> bool:
    async with get_connection() as db:
        cursor = await db.execute("DELETE FROM points WHERE id = ?", (point_id,))
        await db.commit()
        return cursor.rowcount == 1


async def add_router(
    point_id: int,
    name: str,
    model: str = "ERGO W02-CRC9",
    management_ip: str | None = None,
) -> int:
    name = name.strip()

    if not name:
        raise ValueError("Назва роутера не може бути порожньою")

    async with get_connection() as db:
        cursor = await db.execute(
            """
            INSERT INTO routers (
                point_id, name, model, management_ip
            )
            VALUES (?, ?, ?, ?)
            """,
            (point_id, name, model, management_ip),
        )
        await db.commit()

        return cursor.lastrowid


async def add_camera(
    point_id: int,
    name: str,
    model: str | None = None,
    imou_device_id: str | None = None,
) -> int:
    name = name.strip()

    if not name:
        raise ValueError("Назва камери не може бути порожньою")

    async with get_connection() as db:
        cursor = await db.execute(
            """
            INSERT INTO cameras (
                point_id, name, model, imou_device_id
            )
            VALUES (?, ?, ?, ?)
            """,
            (point_id, name, model, imou_device_id),
        )
        await db.commit()

        return cursor.lastrowid


async def list_points() -> list[dict[str, Any]]:
    async with get_connection() as db:
        cursor = await db.execute(
            """
            SELECT
                p.id AS point_id,
                p.name AS point_name,
                p.location,
                p.notes,
                p.is_active AS point_active,

                r.id AS router_id,
                r.name AS router_name,
                r.model AS router_model,
                r.management_ip,
                r.is_active AS router_active,

                COUNT(c.id) AS camera_count

            FROM points p

            LEFT JOIN routers r
                ON r.point_id = p.id

            LEFT JOIN cameras c
                ON c.point_id = p.id

            GROUP BY p.id, r.id
            ORDER BY p.id
            """
        )

        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def list_cameras(point_id: int) -> list[dict[str, Any]]:
    async with get_connection() as db:
        cursor = await db.execute(
            """
            SELECT *
            FROM cameras
            WHERE point_id = ?
            ORDER BY id
            """,
            (point_id,),
        )

        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def record_status(
    point_id: int,
    device_type: str,
    device_ref: str,
    status: str,
    source: str,
    details: str | None = None,
) -> int:
    if device_type not in {"router", "camera"}:
        raise ValueError("Невідомий тип пристрою")

    if status not in {"online", "offline", "unknown"}:
        raise ValueError("Невідомий статус пристрою")

    async with get_connection() as db:
        cursor = await db.execute(
            """
            INSERT INTO status_events (
                point_id,
                device_type,
                device_ref,
                status,
                source,
                details
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                point_id,
                device_type,
                device_ref,
                status,
                source,
                details,
            ),
        )
        await db.commit()

        return cursor.lastrowid

async def list_active_cameras() -> list[dict[str, Any]]:
    async with get_connection() as db:
        cursor = await db.execute(
            """
            SELECT
                c.id AS camera_id,
                c.point_id,
                c.name AS camera_name,
                c.model,
                c.imou_device_id
            FROM cameras c
            JOIN points p ON p.id = c.point_id
            WHERE c.is_active = 1
              AND p.is_active = 1
            ORDER BY c.point_id, c.id
            """
        )

        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
