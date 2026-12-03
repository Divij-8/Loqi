from typing import ClassVar

from django.urls import path
from drf_spectacular.renderers import OpenApiJsonRenderer
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from apps.ingestion.api.urls import urlpatterns as ingestion_urlpatterns
from apps.scoring.api.urls import urlpatterns as scoring_urlpatterns
from apps.search.api.urls import urlpatterns as search_urlpatterns
from apps.workspaces.api.urls import urlpatterns as workspace_urlpatterns
from config.views import health


class OpenApiJSONView(SpectacularAPIView):
    renderer_classes: ClassVar[list[type[OpenApiJsonRenderer]]] = [OpenApiJsonRenderer]


urlpatterns = [
    *workspace_urlpatterns,
    *ingestion_urlpatterns,
    *search_urlpatterns,
    *scoring_urlpatterns,
    path("api/v1/health", health, name="django-health"),
    path("api/schema/", OpenApiJSONView.as_view(), name="django-schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="django-schema"),
        name="django-swagger-ui",
    ),
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(url_name="django-schema"),
        name="django-redoc",
    ),
]
