from typing import ClassVar

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import APIException, NotFound
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.workspaces.api.serializers import (
    APIKeyResponseSerializer,
    CreateAPIKeySerializer,
    CreateWorkspaceSerializer,
    IssuedAPIKeyResponseSerializer,
    WorkspaceCreatedResponseSerializer,
    WorkspaceResponseSerializer,
    validate_request_serializer,
)
from apps.workspaces.authentication import (
    ApiKeyAuthentication,
    ProvisioningTokenAuthentication,
)
from apps.workspaces.models import APIKey, Workspace
from apps.workspaces.services import issue_api_key


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"


class CreateWorkspaceView(APIView):
    authentication_classes: ClassVar[list[type[BaseAuthentication]]] = [
        ProvisioningTokenAuthentication
    ]
    permission_classes: ClassVar[list[type[BasePermission]]] = [AllowAny]

    @extend_schema(
        operation_id="django_create_workspace",
        request=CreateWorkspaceSerializer,
        responses={201: WorkspaceCreatedResponseSerializer},
        auth=[{"ProvisioningBearer": []}],
    )
    def post(self, request):
        serializer = CreateWorkspaceSerializer(data=request.data)
        validate_request_serializer(serializer)

        try:
            with transaction.atomic():
                workspace = Workspace.objects.create(**serializer.validated_data)
                api_key, secret = issue_api_key(workspace.pk, "initial")
                api_key.save(force_insert=True)
        except IntegrityError as exc:
            raise Conflict("Workspace slug already exists") from exc

        return Response(
            {
                "workspace": WorkspaceResponseSerializer(workspace).data,
                "api_key_id": api_key.pk,
                "api_key": secret,
            },
            status=status.HTTP_201_CREATED,
        )


class WorkspaceMeView(APIView):
    authentication_classes: ClassVar[list[type[BaseAuthentication]]] = [ApiKeyAuthentication]
    permission_classes: ClassVar[list[type[BasePermission]]] = [IsAuthenticated]

    @extend_schema(operation_id="django_get_workspace", responses=WorkspaceResponseSerializer)
    def get(self, request):
        workspace = get_object_or_404(Workspace, pk=request.user.workspace_id)
        return Response(WorkspaceResponseSerializer(workspace).data)


class APIKeyListCreateView(APIView):
    authentication_classes: ClassVar[list[type[BaseAuthentication]]] = [ApiKeyAuthentication]
    permission_classes: ClassVar[list[type[BasePermission]]] = [IsAuthenticated]

    @extend_schema(
        operation_id="django_list_api_keys",
        responses=APIKeyResponseSerializer(many=True),
    )
    def get(self, request):
        keys = APIKey.objects.filter(workspace_id=request.user.workspace_id).order_by(
            "created_at", "id"
        )
        return Response(APIKeyResponseSerializer(keys, many=True).data)

    @extend_schema(
        operation_id="django_create_api_key",
        request=CreateAPIKeySerializer,
        responses={201: IssuedAPIKeyResponseSerializer},
    )
    def post(self, request):
        serializer = CreateAPIKeySerializer(data=request.data)
        validate_request_serializer(serializer)
        api_key, secret = issue_api_key(
            request.user.workspace_id, serializer.validated_data["name"]
        )
        api_key.save(force_insert=True)
        data = dict(APIKeyResponseSerializer(api_key).data)
        data["api_key"] = secret
        return Response(data, status=status.HTTP_201_CREATED)


class RotateAPIKeyView(APIView):
    authentication_classes: ClassVar[list[type[BaseAuthentication]]] = [ApiKeyAuthentication]
    permission_classes: ClassVar[list[type[BasePermission]]] = [IsAuthenticated]

    @extend_schema(
        operation_id="django_rotate_api_key",
        request=CreateAPIKeySerializer,
        responses={200: IssuedAPIKeyResponseSerializer},
    )
    def post(self, request, key_id: str):
        serializer = CreateAPIKeySerializer(data=request.data)
        validate_request_serializer(serializer)

        with transaction.atomic():
            api_key = (
                APIKey.objects.select_for_update()
                .filter(pk=key_id, workspace_id=request.user.workspace_id)
                .first()
            )
            if api_key is None:
                raise NotFound("API key not found")
            if api_key.revoked_at is not None:
                raise Conflict("API key is already revoked")

            api_key.revoked_at = timezone.now()
            api_key.save(update_fields=["revoked_at"])
            replacement, secret = issue_api_key(
                request.user.workspace_id,
                serializer.validated_data["name"],
            )
            replacement.save(force_insert=True)

        data = dict(APIKeyResponseSerializer(replacement).data)
        data["api_key"] = secret
        return Response(data)


class RevokeAPIKeyView(APIView):
    authentication_classes: ClassVar[list[type[BaseAuthentication]]] = [ApiKeyAuthentication]
    permission_classes: ClassVar[list[type[BasePermission]]] = [IsAuthenticated]

    @extend_schema(operation_id="django_revoke_api_key", responses={204: None})
    def delete(self, request, key_id: str):
        with transaction.atomic():
            api_key = (
                APIKey.objects.select_for_update()
                .filter(pk=key_id, workspace_id=request.user.workspace_id)
                .first()
            )
            if api_key is None:
                raise NotFound("API key not found")
            if api_key.revoked_at is None:
                api_key.revoked_at = timezone.now()
                api_key.save(update_fields=["revoked_at"])

        return Response(status=status.HTTP_204_NO_CONTENT)
