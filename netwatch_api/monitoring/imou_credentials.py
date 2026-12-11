import asyncio
from datetime import timedelta
from functools import lru_cache

from asgiref.sync import sync_to_async
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

from app.monitors.imou_auth import _request_access_token
from monitoring.models import ImouIntegration


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = settings.CREDENTIALS_ENCRYPTION_KEY
    if not key:
        raise ImproperlyConfigured(
            "NETWATCH_CREDENTIALS_ENCRYPTION_KEY is required for Imou credentials."
        )
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise ImproperlyConfigured("Invalid credentials encryption key.") from exc


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError) as exc:
        raise ImproperlyConfigured(
            "Could not decrypt Imou credentials; verify the encryption key."
        ) from exc


class OrganizationImouCredentialsProvider:
    def __init__(self, organization_id):
        self.organization_id = organization_id
        self._refresh_lock = asyncio.Lock()

    async def get_valid_credentials(self, force_refresh: bool = False) -> dict:
        async with self._refresh_lock:
            integration = await sync_to_async(
                self._load_integration, thread_sensitive=True
            )()
            app_secret = decrypt_secret(integration.encrypted_app_secret)
            if (
                not force_refresh
                and integration.encrypted_access_token
                and integration.token_expires_at
                > timezone.now() + timedelta(minutes=5)
            ):
                access_token = decrypt_secret(integration.encrypted_access_token)
                return {
                    "app_id": integration.app_id,
                    "app_secret": app_secret,
                    "access_token": access_token,
                }

            access_token, expires_in = await _request_access_token(
                integration.app_id,
                app_secret,
                api_base_url=settings.IMOU_API_BASE_URL,
                timeout=settings.IMOU_TIMEOUT_SECONDS,
            )
            expires_at = timezone.now() + timedelta(seconds=expires_in)
            encrypted_access_token = encrypt_secret(access_token)
            await sync_to_async(self._save_token, thread_sensitive=True)(
                integration.pk, encrypted_access_token, expires_at
            )
            return {
                "app_id": integration.app_id,
                "app_secret": app_secret,
                "access_token": access_token,
            }

    def _load_integration(self):
        return ImouIntegration.objects.get(
            organization_id=self.organization_id,
            is_active=True,
            organization__is_active=True,
        )

    @staticmethod
    def _save_token(integration_id, encrypted_token, expires_at):
        ImouIntegration.objects.filter(pk=integration_id).update(
            encrypted_access_token=encrypted_token,
            token_expires_at=expires_at,
        )
