import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Organization(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=160, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class ImouIntegration(models.Model):
    organization = models.OneToOneField(
        Organization, on_delete=models.PROTECT, related_name="imou_integration"
    )
    app_id = models.CharField(max_length=200)
    encrypted_app_secret = models.TextField()
    encrypted_access_token = models.TextField(blank=True)
    token_expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Imou integration — {self.organization}"


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Admin"
        VIEWER = "viewer", "Viewer"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="netwatch_memberships",
    )
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.VIEWER)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "user"), name="unique_organization_member"
            )
        ]

    def __str__(self):
        return f"{self.user} — {self.organization} ({self.role})"


class Site(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="sites"
    )
    name = models.CharField(max_length=160)
    location = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Device(models.Model):
    class Kind(models.TextChoices):
        CAMERA = "camera", "Camera"
        NETWORK_DEVICE = "network_device", "Network device"
        HOST = "host", "Host"
        AGENT = "agent", "Agent"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    site = models.ForeignKey(Site, on_delete=models.CASCADE, related_name="devices")
    name = models.CharField(max_length=160)
    kind = models.CharField(max_length=24, choices=Kind.choices)
    external_id = models.CharField(max_length=160, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Agent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    site = models.ForeignKey(Site, on_delete=models.PROTECT, related_name="agents")
    name = models.CharField(max_length=160)
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    is_active = models.BooleanField(default=True)
    last_seen = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_authenticated(self):
        return True

    def __str__(self):
        return f"{self.name} — {self.site}"


class Check(models.Model):
    class Kind(models.TextChoices):
        IMOU_CLOUD_DEVICE_STATUS = (
            "imou_cloud_device_status",
            "Imou Cloud device status",
        )
        AGENT_MONITOR_REACHABILITY = (
            "agent_monitor_reachability",
            "Agent monitor reachability",
        )
        AGENT_HEARTBEAT = "agent_heartbeat", "Agent heartbeat"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    site = models.ForeignKey(Site, on_delete=models.PROTECT, related_name="checks")
    device = models.ForeignKey(
        Device,
        on_delete=models.PROTECT,
        related_name="checks",
        null=True,
        blank=True,
    )
    kind = models.CharField(max_length=48, choices=Kind.choices)
    interval_seconds = models.PositiveIntegerField(default=600)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("site__name", "kind")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(interval_seconds__gte=30),
                name="check_interval_at_least_30_seconds",
            )
        ]

    def clean(self):
        if self.device_id and self.site_id and self.device.site_id != self.site_id:
            raise ValidationError({"device": "Device must belong to the selected site."})
        if self.kind == self.Kind.IMOU_CLOUD_DEVICE_STATUS and (
            not self.device_id or self.device.kind != Device.Kind.CAMERA
        ):
            raise ValidationError(
                {"device": "Imou Cloud checks require a camera at this site."}
            )
        if (
            self.kind
            in {self.Kind.AGENT_MONITOR_REACHABILITY, self.Kind.AGENT_HEARTBEAT}
            and self.device_id
        ):
            raise ValidationError(
                {"device": "Agent reachability and heartbeat checks are site-level."}
            )

    def __str__(self):
        return f"{self.get_kind_display()} — {self.site}"


class CheckResult(models.Model):
    class Status(models.TextChoices):
        ONLINE = "online", "Online"
        OFFLINE = "offline", "Offline"
        UNKNOWN = "unknown", "Unknown"

    class Source(models.TextChoices):
        IMOU_CLOUD = "imou_cloud", "Imou Cloud"
        SITE_AGENT = "site_agent", "Site agent"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    check_definition = models.ForeignKey(
        Check, on_delete=models.PROTECT, related_name="results"
    )
    status = models.CharField(max_length=12, choices=Status.choices)
    source = models.CharField(max_length=24, choices=Source.choices)
    checked_at = models.DateTimeField(auto_now_add=True)
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    details = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ("-checked_at",)
        indexes = [models.Index(fields=("check_definition", "-checked_at"))]

    def clean(self):
        expected_source = {
            Check.Kind.IMOU_CLOUD_DEVICE_STATUS: self.Source.IMOU_CLOUD,
            Check.Kind.AGENT_MONITOR_REACHABILITY: self.Source.SITE_AGENT,
            Check.Kind.AGENT_HEARTBEAT: self.Source.SITE_AGENT,
        }.get(self.check_definition.kind if self.check_definition_id else None)
        if expected_source and self.source != expected_source:
            raise ValidationError(
                {"source": "Result source must match the configured check type."}
            )

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Check results are append-only.")
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.check_definition}: {self.status} at {self.checked_at}"
