from typing import ClassVar

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.search.api.serializers import LeadSearchResponseSerializer
from apps.search.query import search_leads
from apps.workspaces.authentication import ApiKeyAuthentication

_PARAMETER_NAMES = (
    "company_name",
    "domain",
    "industry",
    "country",
    "state",
    "city",
    "company_size",
    "contact_name",
    "email",
    "job_title",
    "department",
    "lead_status",
    "data_source_id",
    "created_from",
    "created_to",
    "updated_from",
    "updated_to",
    "custom_field_entity",
    "custom_field_key",
    "custom_field_value",
    "page",
    "page_size",
    "sort_by",
    "sort_order",
)
_PARAMETER_TYPES = {
    "data_source_id": OpenApiTypes.UUID,
    "created_from": OpenApiTypes.DATETIME,
    "created_to": OpenApiTypes.DATETIME,
    "updated_from": OpenApiTypes.DATETIME,
    "updated_to": OpenApiTypes.DATETIME,
    "page": OpenApiTypes.INT,
    "page_size": OpenApiTypes.INT,
}
_PARAMETER_ENUMS = {
    "lead_status": ["new", "in_progress", "converted", "closed", "archived"],
    "custom_field_entity": ["lead", "company", "contact"],
    "sort_by": [
        "created_at",
        "updated_at",
        "lead_status",
        "company_name",
        "company_domain",
        "industry",
        "company_size",
        "contact_name",
    ],
    "sort_order": ["asc", "desc"],
}


class LeadSearchView(APIView):
    authentication_classes: ClassVar[list[type[BaseAuthentication]]] = [ApiKeyAuthentication]
    permission_classes: ClassVar[list[type[BasePermission]]] = [IsAuthenticated]

    @extend_schema(
        operation_id="django_search_leads",
        parameters=[
            OpenApiParameter(
                name=name,
                type=_PARAMETER_TYPES.get(name, OpenApiTypes.STR),
                location=OpenApiParameter.QUERY,
                required=False,
                enum=_PARAMETER_ENUMS.get(name),
            )
            for name in _PARAMETER_NAMES
        ],
        responses={
            200: LeadSearchResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
            422: OpenApiResponse(description="Search parameters are invalid."),
        },
    )
    def get(self, request):
        items, pagination = search_leads(
            workspace_id=request.user.workspace_id,
            query_params=request.query_params,
        )
        return Response(
            LeadSearchResponseSerializer({"items": items, "pagination": pagination}).data
        )
