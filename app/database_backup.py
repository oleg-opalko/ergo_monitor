import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import get_settings


def create_database_backup() -> Path:
    settings = get_settings()
    source_path = settings.database_path
    backup_dir = settings.database_backup_dir
    if not source_path.is_file():
        raise FileNotFoundError(f"Database not found: {source_path}")

    backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(backup_dir, 0o700)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup_path = backup_dir / f"monitor-{timestamp}.sqlite3"
    source = sqlite3.connect(source_path)
    destination = sqlite3.connect(backup_path)
    try:
        source.backup(destination)
    except Exception:
        backup_path.unlink(missing_ok=True)
        raise
    finally:
        destination.close()
        source.close()
    os.chmod(backup_path, 0o600)

    cutoff = datetime.now(timezone.utc) - timedelta(
        days=max(1, settings.database_backup_retention_days)
    )
    for old_backup in backup_dir.glob("monitor-*.sqlite3"):
        if datetime.fromtimestamp(old_backup.stat().st_mtime, timezone.utc) < cutoff:
            old_backup.unlink()
    return backup_path
