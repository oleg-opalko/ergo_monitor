from collections import defaultdict
from datetime import timedelta
from typing import Any, Awaitable, Callable, Protocol

from asgiref.sync import sync_to_async
from django.conf import settings
from django.db.models import OuterRef, Q, Subquery
from django.utils import timezone

from app.monitors.imou_api import ImouApiClient
from monitoring.imou_credentials import OrganizationImouCredentialsProvider
from monitoring.models import Check, CheckResult, Device, Organization


class ImouCheckClient(Protocol):
    async def refresh_device_cache(self) -> None: ...

    async def check_device(self, device_id: str) -> Any: ...


ClientFactory = Callable[[Organization], Awaitable[ImouCheckClient]]


def _load_active_checks() -> list[Check]:
    latest_result = CheckResult.objects.filter(
        check_definition_id=OuterRef("pk")
    ).order_by("-checked_at").values("checked_at")[:1]
    now = timezone.now()
    candidates = Check.objects.filter(
        is_active=True,
        kind=Check.Kind.IMOU_CLOUD_DEVICE_STATUS,
        site__is_active=True,
        site__organization__is_active=True,
    ).filter(Q(device__is_active=True) | Q(device__isnull=True)).annotate(
        last_checked_at=Subquery(latest_result)
    ).select_related(
        "device", "site", "site__organization"
    )
    return [
        check
        for check in candidates
        if check.last_checked_at is None
        or now - check.last_checked_at >= timedelta(seconds=check.interval_seconds)
    ]


def _record_result(check: Check, status: str, details: str) -> None:
    result = CheckResult(
        check_definition=check,
        status=status,
        source=CheckResult.Source.IMOU_CLOUD,
        details=details[:500],
    )
    result.full_clean()
    result.save()


async def create_imou_client(organization: Organization) -> ImouCheckClient:
    return ImouApiClient(
        credentials_provider=OrganizationImouCredentialsProvider(organization.pk),
        base_url=settings.IMOU_API_BASE_URL,
        timeout=settings.IMOU_TIMEOUT_SECONDS,
    )


async def run_imou_checks(client_factory: ClientFactory = create_imou_client) -> int:
    """Run active Imou checks using a client isolated to each organization."""
    checks = await sync_to_async(_load_active_checks, thread_sensitive=True)()
    checks_by_organization: dict[Any, list[Check]] = defaultdict(list)
    for check in checks:
        checks_by_organization[check.site.organization_id].append(check)

    recorded = 0
    for organization_checks in checks_by_organization.values():
        organization = organization_checks[0].site.organization
        configured_checks = []
        for check in organization_checks:
            if (
                check.device is None
                or check.device.kind != Device.Kind.CAMERA
                or not check.device.external_id
            ):
                await sync_to_async(_record_result, thread_sensitive=True)(
                    check,
                    CheckResult.Status.UNKNOWN,
                    "Imou check requires a camera with an integration device ID.",
                )
                recorded += 1
            else:
                configured_checks.append(check)
        if not configured_checks:
            continue

        try:
            client = await client_factory(organization)
            await client.refresh_device_cache()
        except Exception as exc:
            for check in configured_checks:
                await sync_to_async(_record_result, thread_sensitive=True)(
                    check,
                    CheckResult.Status.UNKNOWN,
                    f"Imou check unavailable ({type(exc).__name__})",
                )
                recorded += 1
            continue

        for check in configured_checks:
            try:
                result = await client.check_device(check.device.external_id)
                status = (
                    result.status
                    if result.status in CheckResult.Status.values
                    else CheckResult.Status.UNKNOWN
                )
                details = result.details or ""
            except Exception as exc:
                status = CheckResult.Status.UNKNOWN
                details = f"Imou check failed ({type(exc).__name__})"

            await sync_to_async(_record_result, thread_sensitive=True)(
                check, status, details
            )
            recorded += 1
    return recorded
