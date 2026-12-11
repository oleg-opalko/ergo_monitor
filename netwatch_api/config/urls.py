from django.contrib import admin
from django.contrib.auth.views import LoginView
from django.urls import include, path

from monitoring.views import devices_dashboard


urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/login/", LoginView.as_view(), name="login"),
    path("", devices_dashboard, name="devices-dashboard"),
    path("api/", include("monitoring.urls")),
]

