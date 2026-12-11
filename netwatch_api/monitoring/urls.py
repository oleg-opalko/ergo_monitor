from django.urls import path

from monitoring.views import (
    HealthView,
    imou_settings,
    OrganizationListView,
    SiteListView,
    AgentReportView,
    create_device,
    create_site,
)


urlpatterns = [
    path("settings/imou/", imou_settings, name="imou-settings"),
    path("agent/report/", AgentReportView.as_view(), name="agent-report"),
    path("sites/create/", create_site, name="create-site"),
    path("devices/create/", create_device, name="create-device"),
    path("health/", HealthView.as_view(), name="health"),
    path("organizations/", OrganizationListView.as_view(), name="organization-list"),
    path(
        "organizations/<uuid:organization_id>/sites/",
        SiteListView.as_view(),
        name="site-list",
    ),
]
