
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    app_name: str = "ERGO Monitor"

    imou_app_id: str = ""
    imou_app_secret: str = ""
    imou_api_base_url: str = "https://openapi-fk.easy4ip.com"
    imou_credentials_path: Path = BASE_DIR / "data" / "imou_credentials.json"
    agent_public_url: str = ""
    agent_listen_host: str = "127.0.0.1"
    agent_listen_port: int = 8081
    agent_interval_seconds: int = 600
    telegram_bot_token: str = ""
    telegram_admin_ids: str = ""
    web_username: str = ""
    web_password: SecretStr = SecretStr("")

    database_path: Path = BASE_DIR / "data" / "monitor.db"
    database_backup_dir: Path = BASE_DIR / "data" / "backups"
    database_backup_retention_days: int = 7

    check_interval_seconds: int = 600
    request_timeout_seconds: int = 15

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def admin_ids(self) -> list[int]:
        if not self.telegram_admin_ids.strip():
            return []

        return [
            int(item.strip())
            for item in self.telegram_admin_ids.split(",")
            if item.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
