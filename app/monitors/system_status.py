from typing import Any

from app.database import get_connection


async def record_service_status(
    service_name: str,
    status: str,
    details: str | None = None,
) -> str | None:
    async with get_connection() as db:
        await db.execute("BEGIN IMMEDIATE")
        cursor = await db.execute(
            "SELECT status FROM system_status WHERE service_name = ?",
            (service_name,),
        )
        row = await cursor.fetchone()
        previous_status = row["status"] if row else None
        if row is None:
            await db.execute(
                "INSERT INTO system_status (service_name, status, details) VALUES (?, ?, ?)",
                (service_name, status, details),
            )
            await db.execute(
                "INSERT INTO system_events (service_name, status, details) VALUES (?, ?, ?)",
                (service_name, status, details),
            )
        else:
            await db.execute(
                """UPDATE system_status SET status = ?, details = ?,
                   checked_at = CURRENT_TIMESTAMP WHERE service_name = ?""",
                (status, details, service_name),
            )
            if previous_status != status:
                await db.execute(
                    "INSERT INTO system_events (service_name, status, details) VALUES (?, ?, ?)",
                    (service_name, status, details),
                )
        await db.commit()
        return previous_status


async def get_service_status(service_name: str) -> dict[str, Any] | None:
    async with get_connection() as db:
        cursor = await db.execute(
            "SELECT service_name, status, details, checked_at FROM system_status WHERE service_name = ?",
            (service_name,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def get_service_history(
    service_name: str,
) -> list[dict[str, Any]]:
    async with get_connection() as db:
        cursor = await db.execute(
            """SELECT service_name, status, details, checked_at
               FROM system_events
               WHERE service_name = ?
                 AND checked_at >= datetime('now', '-72 hours')
               ORDER BY id DESC""",
            (service_name,),
        )
        return [dict(row) for row in await cursor.fetchall()]
