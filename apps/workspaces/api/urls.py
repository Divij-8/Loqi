from django.urls import path

from apps.workspaces.api.views import (
    APIKeyListCreateView,
    CreateWorkspaceView,
    RevokeAPIKeyView,
    RotateAPIKeyView,
    WorkspaceMeView,
)

urlpatterns = [
    path("api/v1/workspaces", CreateWorkspaceView.as_view(), name="django-workspace-create"),
    path("api/v1/workspaces/me", WorkspaceMeView.as_view(), name="django-workspace-me"),
    path(
        "api/v1/workspaces/me/api-keys",
        APIKeyListCreateView.as_view(),
        name="django-api-key-list-create",
    ),
    path(
        "api/v1/workspaces/me/api-keys/<str:key_id>/rotate",
        RotateAPIKeyView.as_view(),
        name="django-api-key-rotate",
    ),
    path(
        "api/v1/workspaces/me/api-keys/<str:key_id>",
        RevokeAPIKeyView.as_view(),
        name="django-api-key-revoke",
    ),
]
