from django.urls import path

from apps.ingestion.api.views import GetImportView, UploadCSVView

urlpatterns = [
    path("api/v1/imports", UploadCSVView.as_view(), name="django-import-create"),
    path(
        "api/v1/imports/<str:batch_id>",
        GetImportView.as_view(),
        name="django-import-get",
    ),
]
