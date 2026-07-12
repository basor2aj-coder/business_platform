from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from scheduling.api import JobViewSet

router = DefaultRouter()
router.register("jobs", JobViewSet, basename="job")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("django.contrib.auth.urls")),
    path("api/", include(router.urls)),
    path("", include("scheduling.urls")),
]
