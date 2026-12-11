from django.contrib import admin

from monitoring.models import (
    Agent,
    Check,
    CheckResult,
    Device,
    ImouIntegration,
    Membership,
    Organization,
    Site,
)


@admin.register(Check)
class CheckAdmin(admin.ModelAdmin):
    list_display = ("site", "device", "kind", "interval_seconds", "is_active")
    list_filter = ("kind", "is_active")


@admin.register(CheckResult)
class CheckResultAdmin(admin.ModelAdmin):
    list_display = (
        "check_definition",
        "status",
        "source",
        "checked_at",
        "latency_ms",
    )
    list_filter = ("status", "source")
    readonly_fields = tuple(field.name for field in CheckResult._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register((Organization, Membership, Site, Device))


@admin.register(ImouIntegration)
class ImouIntegrationAdmin(admin.ModelAdmin):
    list_display = ("organization", "is_active", "token_expires_at", "updated_at")
    readonly_fields = tuple(field.name for field in ImouIntegration._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Agent)
class AgentAdmin(admin.ModelAdmin):
    list_display = ("name", "site", "is_active", "last_seen", "created_at")
    list_filter = ("is_active",)
    readonly_fields = ("token_hash", "last_seen", "created_at")

    def has_add_permission(self, request):
        return False
