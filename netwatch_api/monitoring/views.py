from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ImproperlyConfigured, PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.db import transaction
from django.db.models import OuterRef, Subquery
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError as APIValidationError
from rest_framework.views import APIView

from monitoring.authentication import AgentTokenAuthentication
from monitoring.forms import (
    DeviceCreateForm,
    ImouIntegrationForm,
    SiteCreateForm,
    manageable_organizations,
    manageable_sites,
)
from monitoring.models import (
    Agent,
    Check,
    CheckResult,
    Device,
    ImouIntegration,
    Organization,
    Site,
)
from monitoring.serializers import (
    AgentReportSerializer,
    OrganizationSerializer,
    SiteSerializer,
)


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "ok"})


class AgentReportView(APIView):
    authentication_classes = [AgentTokenAuthentication]

    def post(self, request):
        serializer = AgentReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        results = serializer.validated_data["results"]
        agent = request.user
        check_ids = [item["check_id"] for item in results]
        checks = {
            check.id: check
            for check in Check.objects.filter(
                site=agent.site,
                is_active=True,
                kind__in=(
                    Check.Kind.AGENT_MONITOR_REACHABILITY,
                    Check.Kind.AGENT_HEARTBEAT,
                ),
                id__in=check_ids,
            )
        }
        if len(checks) != len(check_ids):
            raise APIValidationError(
                {"results": "One or more checks are not assigned to this agent."}
            )

        events = []
        for item in results:
            check = checks[item["check_id"]]
            if (
                check.kind == Check.Kind.AGENT_HEARTBEAT
                and item["status"] != CheckResult.Status.ONLINE
            ):
                raise APIValidationError(
                    {"results": "A received heartbeat must have online status."}
                )
            event = CheckResult(
                check_definition=check,
                status=item["status"],
                source=CheckResult.Source.SITE_AGENT,
                latency_ms=item.get("latency_ms"),
            )
            event.full_clean()
            events.append(event)

        with transaction.atomic():
            CheckResult.objects.bulk_create(events)
            Agent.objects.filter(pk=agent.pk).update(last_seen=timezone.now())

        next_checks = Check.objects.filter(
            site=agent.site,
            is_active=True,
            kind__in=(
                Check.Kind.AGENT_MONITOR_REACHABILITY,
                Check.Kind.AGENT_HEARTBEAT,
            ),
        ).values("id", "kind", "interval_seconds")
        return Response(
            {
                "ok": True,
                "accepted": len(events),
                "checks": [
                    {
                        "id": str(check["id"]),
                        "kind": check["kind"],
                        "interval_seconds": check["interval_seconds"],
                    }
                    for check in next_checks
                ],
            }
        )


class OrganizationListView(ListAPIView):
    serializer_class = OrganizationSerializer

    def get_queryset(self):
        return Organization.objects.filter(
            is_active=True, memberships__user=self.request.user
        ).distinct()


class SiteListView(ListAPIView):
    serializer_class = SiteSerializer

    def get_queryset(self):
        organization = get_object_or_404(
            Organization.objects.filter(
                is_active=True, memberships__user=self.request.user
            ),
            pk=self.kwargs["organization_id"],
        )
        return Site.objects.filter(organization=organization)


@login_required
def devices_dashboard(request):
    sites = Site.objects.filter(
        organization__is_active=True,
        organization__memberships__user=request.user,
    ).distinct()
    latest_result = CheckResult.objects.filter(
        check_definition__device_id=OuterRef("pk"),
        check_definition__is_active=True,
    ).order_by("-checked_at")
    devices = list(
        Device.objects.filter(site__in=sites)
        .select_related("site", "site__organization")
        .annotate(
            latest_status=Subquery(latest_result.values("status")[:1]),
            latest_source=Subquery(latest_result.values("source")[:1]),
            latest_checked_at=Subquery(latest_result.values("checked_at")[:1]),
            latest_interval=Subquery(
                latest_result.values("check_definition__interval_seconds")[:1]
            ),
        )
        .order_by("site__name", "name")
        .distinct()
    )
    now = timezone.now()
    for device in devices:
        status = device.latest_status or CheckResult.Status.UNKNOWN
        if (
            device.latest_checked_at
            and device.latest_interval
            and now - device.latest_checked_at
            > timedelta(seconds=device.latest_interval * 3)
        ):
            status = CheckResult.Status.UNKNOWN
        device.dashboard_status = status
        device.dashboard_source = {
            CheckResult.Source.IMOU_CLOUD: "Imou Cloud",
            CheckResult.Source.SITE_AGENT: "Site agent",
        }.get(device.latest_source, "No check yet")

    statuses = [device.dashboard_status for device in devices]
    return render(
        request,
        "dashboard.html",
        {
            "devices": devices,
            "device_count": len(devices),
            "online_count": statuses.count(CheckResult.Status.ONLINE),
            "offline_count": statuses.count(CheckResult.Status.OFFLINE),
            "unknown_count": statuses.count(CheckResult.Status.UNKNOWN),
            "can_manage_sites": manageable_organizations(request.user).exists(),
            "can_manage_devices": manageable_sites(request.user).exists(),
            "manageable_organizations": manageable_organizations(request.user),
            "manageable_sites": manageable_sites(request.user).select_related(
                "organization"
            ),
            "device_kinds": Device.Kind.choices,
            "user_label": request.user.get_full_name() or request.user.get_username(),
        },
    )


@login_required
@require_POST
def create_site(request):
    if not manageable_organizations(request.user).exists():
        raise PermissionDenied

    form = SiteCreateForm(request.POST, user=request.user)
    if form.is_valid():
        form.save()
        messages.success(request, "Site created.")
    else:
        messages.error(request, "Could not create site. Check the submitted fields.")
    return redirect("devices-dashboard")


@login_required
@require_POST
def create_device(request):
    if not manageable_sites(request.user).exists():
        raise PermissionDenied

    form = DeviceCreateForm(request.POST, user=request.user)
    if form.is_valid():
        with transaction.atomic():
            device = form.save()
            if device.kind == Device.Kind.CAMERA and device.external_id:
                Check.objects.create(
                    site=device.site,
                    device=device,
                    kind=Check.Kind.IMOU_CLOUD_DEVICE_STATUS,
                )
        message = "Device created."
        if device.kind == Device.Kind.CAMERA and device.external_id:
            message += " Imou Cloud check enabled; it runs when the Imou worker is started."
        messages.success(request, message)
    else:
        messages.error(request, "Could not create device. Check the submitted fields.")
    return redirect("devices-dashboard")


@login_required
def imou_settings(request):
    organizations = Organization.objects.filter(
        is_active=True, memberships__user=request.user
    ).distinct()
    manageable = manageable_organizations(request.user)
    form = None

    if manageable.exists():
        form = ImouIntegrationForm(
            request.POST if request.method == "POST" else None,
            user=request.user,
        )

    if request.method == "POST":
        if form is None:
            raise PermissionDenied
        if form.is_valid():
            try:
                form.save()
            except ImproperlyConfigured:
                form.add_error(None, "Server-side credential encryption is unavailable.")
            else:
                messages.success(
                    request,
                    "Imou credentials saved securely. The connection has not been tested.",
                )
                return redirect("imou-settings")

    configured_ids = set(
        ImouIntegration.objects.filter(organization__in=organizations).values_list(
            "organization_id", flat=True
        )
    )
    for organization in organizations:
        organization.imou_configured = organization.pk in configured_ids

    return render(
        request,
        "imou_settings.html",
        {
            "organizations": organizations,
            "form": form,
            "can_manage": manageable.exists(),
        },
    )
