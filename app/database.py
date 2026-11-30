
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

import aiosqlite

from app.config import get_settings


SCHEMA = """
CREATE TABLE IF NOT EXISTS points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    location TEXT,
    notes TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS routers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    point_id INTEGER NOT NULL UNIQUE,
    name TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT 'ERGO W02-CRC9',
    management_ip TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (point_id)
        REFERENCES points(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS cameras (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    point_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    model TEXT,
    imou_device_id TEXT UNIQUE,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (point_id)
        REFERENCES points(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS site_agents (
    point_id INTEGER PRIMARY KEY,
    token TEXT NOT NULL UNIQUE,
    last_seen TEXT,
    FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS agent_pairing_codes (
    code_hash TEXT PRIMARY KEY,
    point_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    used_by TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS agent_networks (
    id TEXT PRIMARY KEY,
    point_id INTEGER NOT NULL,
    label TEXT NOT NULL,
    model TEXT NOT NULL,
    ssid TEXT NOT NULL,
    password TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (point_id) REFERENCES points(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS status_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    point_id INTEGER NOT NULL,
    device_type TEXT NOT NULL,
    device_ref TEXT NOT NULL,
    status TEXT NOT NULL,
    source TEXT NOT NULL,
    details TEXT,
    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (point_id)
        REFERENCES points(id) ON DELETE CASCADE,

    CHECK (device_type IN ('router', 'camera')),
    CHECK (status IN ('online', 'offline', 'unknown'))
);

CREATE TABLE IF NOT EXISTS system_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    service_name TEXT NOT NULL,
    status TEXT NOT NULL,
    details TEXT,
    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (status IN ('online', 'offline'))
);

CREATE TABLE IF NOT EXISTS system_status (
    service_name TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    details TEXT,
    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (status IN ('online', 'offline'))
);

CREATE INDEX IF NOT EXISTS idx_cameras_point_id
    ON cameras(point_id);

CREATE INDEX IF NOT EXISTS idx_status_events_point_id
    ON status_events(point_id);

CREATE INDEX IF NOT EXISTS idx_status_events_checked_at
    ON status_events(checked_at);

CREATE INDEX IF NOT EXISTS idx_system_events_checked_at
    ON system_events(checked_at);
"""


@asynccontextmanager
async def get_connection() -> AsyncIterator[aiosqlite.Connection]:
    settings = get_settings()
    db_path = settings.database_path

    db_path.parent.mkdir(parents=True, exist_ok=True)

    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys = ON")
        yield db


async def init_db() -> None:
    async with get_connection() as db:
        await db.executescript(SCHEMA)
        await db.commit()
