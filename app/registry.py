
from typing import Any
import secrets
import hashlib

from app.config import get_settings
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


async def set_router_model(point_id: int, model: str) -> None:
    model = model.strip()
    if not model or len(model) > 100:
        raise ValueError("Модель ERGO має містити від 1 до 100 символів")
    async with get_connection() as db:
        await db.execute(
            """INSERT INTO routers (point_id, name, model)
               VALUES (?, 'ERGO', ?)
               ON CONFLICT(point_id) DO UPDATE SET model = excluded.model""",
            (point_id, model),
        )
        await db.commit()


async def get_or_create_agent_token(point_id: int) -> str:
    async with get_connection() as db:
        cursor = await db.execute(
            "SELECT token FROM site_agents WHERE point_id = ?", (point_id,)
        )
        row = await cursor.fetchone()
        if row:
            return row["token"]
        token = secrets.token_urlsafe(32)
        await db.execute(
            "INSERT INTO site_agents (point_id, token) VALUES (?, ?)",
            (point_id, token),
        )
        await db.commit()
        return token


async def create_agent_pairing_code(point_id: int) -> str:
    code = secrets.token_urlsafe(9)
    code_hash = hashlib.sha256(code.encode()).hexdigest()
    async with get_connection() as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM agent_networks WHERE point_id = ?", (point_id,)
        )
        if (await cursor.fetchone())[0] == 0:
            raise ValueError("Спочатку додайте до об’єкта хоча б одну Ergo Wi-Fi мережу")
        await db.execute("DELETE FROM agent_pairing_codes WHERE point_id = ?", (point_id,))
        await db.execute(
            """INSERT INTO agent_pairing_codes (code_hash, point_id, expires_at)
               VALUES (?, ?, datetime('now', '+30 minutes'))""",
            (code_hash, point_id),
        )
        await db.commit()
    return code


async def enroll_agent_device(code: str, device_id: str) -> dict[str, Any] | None:
    code_hash = hashlib.sha256(code.encode()).hexdigest()
    async with get_connection() as db:
        await db.execute("BEGIN IMMEDIATE")
        cursor = await db.execute(
            """SELECT point_id, used_by FROM agent_pairing_codes
               WHERE code_hash = ? AND expires_at > CURRENT_TIMESTAMP""",
            (code_hash,),
        )
        pairing = await cursor.fetchone()
        if not pairing or (pairing["used_by"] and pairing["used_by"] != device_id):
            return None

        point_id = pairing["point_id"]
        cursor = await db.execute(
            "SELECT token FROM site_agents WHERE point_id = ?", (point_id,)
        )
        agent = await cursor.fetchone()
        token = agent["token"] if pairing["used_by"] and agent else secrets.token_urlsafe(32)
        if not pairing["used_by"] or not agent:
            await db.execute(
                """INSERT INTO site_agents (point_id, token) VALUES (?, ?)
                   ON CONFLICT(point_id) DO UPDATE SET token = excluded.token""",
                (point_id, token),
            )
        if not pairing["used_by"]:
            await db.execute(
                "UPDATE agent_pairing_codes SET used_by = ? WHERE code_hash = ?",
                (device_id, code_hash),
            )
        cursor = await db.execute(
            """SELECT id, label, model, ssid, password FROM agent_networks
               WHERE point_id = ? ORDER BY created_at, rowid LIMIT 5""",
            (point_id,),
        )
        networks = [dict(row) for row in await cursor.fetchall()]
        await db.commit()
        return {"token": token, "networks": networks}


async def add_agent_network(
    point_id: int, label: str, model: str, ssid: str, password: str
) -> str:
    network_id = secrets.token_hex(8)
    async with get_connection() as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM agent_networks WHERE point_id = ?", (point_id,)
        )
        if (await cursor.fetchone())[0] >= 5:
            raise ValueError("Для одного об’єкта можна додати максимум 5 Ergo")
        await db.execute(
            """INSERT INTO agent_networks (id, point_id, label, model, ssid, password)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (network_id, point_id, label, model, ssid, password),
        )
        await db.commit()
    return network_id


async def list_agent_networks(point_id: int) -> list[dict[str, Any]]:
    async with get_connection() as db:
        cursor = await db.execute(
            """SELECT id, label, model, ssid FROM agent_networks
               WHERE point_id = ? ORDER BY created_at, rowid""",
            (point_id,),
        )
        return [dict(row) for row in await cursor.fetchall()]


async def delete_agent_network(point_id: int, network_id: str) -> bool:
    async with get_connection() as db:
        cursor = await db.execute(
            "DELETE FROM agent_networks WHERE point_id = ? AND id = ?",
            (point_id, network_id),
        )
        await db.commit()
        return cursor.rowcount == 1


async def get_agent_network_config(token: str) -> list[dict[str, Any]] | None:
    async with get_connection() as db:
        cursor = await db.execute(
            """SELECT a.point_id FROM site_agents a WHERE a.token = ?""", (token,)
        )
        agent = await cursor.fetchone()
        if not agent:
            return None
        cursor = await db.execute(
            """SELECT id, label, model, ssid, password FROM agent_networks
               WHERE point_id = ? ORDER BY created_at, rowid LIMIT 5""",
            (agent["point_id"],),
        )
        return [dict(row) for row in await cursor.fetchall()]


async def record_agent_report(token: str, routers: list[dict[str, Any]]) -> bool:
    async with get_connection() as db:
        cursor = await db.execute(
            "SELECT point_id FROM site_agents WHERE token = ?", (token,)
        )
        agent = await cursor.fetchone()
        if not agent:
            return False
        point_id = agent["point_id"]
        cursor = await db.execute(
            "SELECT id FROM agent_networks WHERE point_id = ?", (point_id,)
        )
        network_ids = {row["id"] for row in await cursor.fetchall()}
        await db.execute(
            "UPDATE site_agents SET last_seen = CURRENT_TIMESTAMP WHERE point_id = ?",
            (point_id,),
        )
        for router in routers:
            if router["id"] not in network_ids:
                continue
            wifi = router["wifi_status"]
            internet = router["internet_status"]
            status = (
                "offline" if "offline" in {wifi, internet}
                else "online" if wifi == internet == "online"
                else "unknown"
            )
            label = str(router["label"])[:80]
            model = str(router.get("model") or "не вказана")[:80]
            latency = router.get("latency_ms")
            details = (
                f"{label} ({model}): Wi-Fi {wifi}; "
                f"зв’язок із сервером моніторингу {internet}"
            )
            if latency is not None:
                details += f"; затримка {latency} мс"
            await db.execute(
                """INSERT INTO status_events
                   (point_id, device_type, device_ref, status, source, details)
                   VALUES (?, 'router', ?, ?, 'esp32_agent', ?)""",
                (point_id, f"esp32:{router['id']}", status, details[:500]),
            )
        await db.commit()
        return True


async def get_agent_router_statuses(point_id: int) -> list[dict[str, Any]]:
    stale_seconds = get_settings().agent_interval_seconds * 3
    async with get_connection() as db:
        cursor = await db.execute(
            """SELECT device_ref,
                      CASE WHEN checked_at >= datetime('now', ?) THEN status
                           ELSE 'unknown' END AS status,
                      details, checked_at
               FROM status_events
               WHERE point_id = ? AND device_type = 'router'
                 AND source = 'esp32_agent'
                 AND EXISTS (
                     SELECT 1 FROM agent_networks n
                     WHERE n.point_id = status_events.point_id
                       AND status_events.device_ref = 'esp32:' || n.id
                 )
                 AND id IN (
                     SELECT MAX(id) FROM status_events
                     WHERE point_id = ? AND device_type = 'router'
                       AND source = 'esp32_agent'
                     GROUP BY device_ref
                 )
               ORDER BY device_ref""",
            (f"-{stale_seconds} seconds", point_id, point_id),
        )
        return [dict(row) for row in await cursor.fetchall()]


async def get_agent_last_seen(point_id: int) -> str | None:
    async with get_connection() as db:
        cursor = await db.execute(
            "SELECT last_seen FROM site_agents WHERE point_id = ?", (point_id,)
        )
        row = await cursor.fetchone()
        return row["last_seen"] if row else None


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
