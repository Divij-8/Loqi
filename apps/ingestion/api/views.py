import re
from typing import ClassVar
from uuid import UUID

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import APIException
from rest_framework.parsers import BaseParser, MultiPartParser
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.ingestion.api.serializers import (
    ImportResponseSerializer,
    UploadCSVRequestSerializer,
    validate_upload_request,
)
from apps.ingestion.csv_parser import CsvInputError, parse_column_mapping
from apps.ingestion.models import ImportBatch
from apps.ingestion.services import (
    DataSourceNotFound,
    DuplicatePolicy,
    ImportConflict,
    ImportRequest,
    ingest_csv,
)
from apps.workspaces.authentication import ApiKeyAuthentication
from config.api_exceptions import ContractValidationError

MAX_FILE_BYTES = 10 * 1024 * 1024


class ImportRequestError(APIException):
    def __init__(self, detail: str, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(detail)


class UploadCSVView(APIView):
    authentication_classes: ClassVar[list[type[BaseAuthentication]]] = [ApiKeyAuthentication]
    permission_classes: ClassVar[list[type[BasePermission]]] = [IsAuthenticated]
    parser_classes: ClassVar[list[type[BaseParser]]] = [MultiPartParser]

    @extend_schema(
        operation_id="django_upload_csv",
        request=UploadCSVRequestSerializer,
        parameters=[
            OpenApiParameter(
                name="Idempotency-Key",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.HEADER,
                required=False,
            )
        ],
        responses={
            200: ImportResponseSerializer,
            201: ImportResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
            404: OpenApiResponse(description="Data source not found in this workspace."),
            409: OpenApiResponse(description="Idempotency key conflicts with an earlier request."),
            413: OpenApiResponse(description="CSV exceeds the upload size limit."),
            415: OpenApiResponse(description="Only CSV uploads are supported."),
            422: OpenApiResponse(description="Request or column mapping is invalid."),
        },
    )
    def post(self, request):
        serializer = UploadCSVRequestSerializer(data=request.data)
        validate_upload_request(serializer)
        upload = serializer.validated_data["file"]
        filename = _safe_filename(upload.name)

        if not filename.lower().endswith(".csv"):
            upload.close()
            raise ImportRequestError(
                "Only CSV uploads are supported", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
            )

        idempotency_key = request.headers.get("Idempotency-Key")
        if idempotency_key is not None:
            idempotency_key = idempotency_key.strip()
            if not idempotency_key or len(idempotency_key) > 128:
                upload.close()
                raise ImportRequestError(
                    "Idempotency-Key must contain 1 to 128 characters",
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        try:
            mapping = parse_column_mapping(serializer.validated_data["column_mapping"])
        except CsvInputError as exc:
            upload.close()
            raise ImportRequestError(exc.issue.message, exc.status_code) from exc

        try:
            content = upload.read(MAX_FILE_BYTES + 1)
        finally:
            upload.close()
        if len(content) > MAX_FILE_BYTES:
            raise ImportRequestError(
                f"CSV upload exceeds the {MAX_FILE_BYTES // (1024 * 1024)} MiB limit",
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        try:
            batch, replayed = ingest_csv(
                ImportRequest(
                    workspace_id=request.user.workspace_id,
                    content=content,
                    filename=filename,
                    mapping=mapping,
                    duplicate_policy=DuplicatePolicy(serializer.validated_data["duplicate_policy"]),
                    data_source_id=serializer.validated_data.get("data_source_id"),
                    idempotency_key=idempotency_key,
                )
            )
        except DataSourceNotFound as exc:
            raise ImportRequestError(
                "Data source not found in this workspace",
                status.HTTP_404_NOT_FOUND,
            ) from exc
        except ImportConflict as exc:
            raise ImportRequestError(str(exc), status.HTTP_409_CONFLICT) from exc

        response_status = status.HTTP_200_OK if replayed else status.HTTP_201_CREATED
        return Response(ImportResponseSerializer(batch).data, status=response_status)


class GetImportView(APIView):
    authentication_classes: ClassVar[list[type[BaseAuthentication]]] = [ApiKeyAuthentication]
    permission_classes: ClassVar[list[type[BasePermission]]] = [IsAuthenticated]

    @extend_schema(
        operation_id="django_get_import",
        parameters=[
            OpenApiParameter(
                name="batch_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                required=True,
            )
        ],
        responses={
            200: ImportResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
            404: OpenApiResponse(description="Import batch not found."),
            422: OpenApiResponse(description="Batch ID is not a valid UUID."),
        },
    )
    def get(self, request, batch_id: str):
        try:
            parsed_batch_id = UUID(batch_id)
        except ValueError as exc:
            uuid_error = _uuid_parsing_error(batch_id)
            raise ContractValidationError(
                [
                    {
                        "type": "uuid_parsing",
                        "loc": ["path", "batch_id"],
                        "msg": f"Input should be a valid UUID, {uuid_error}",
                        "input": batch_id,
                        "ctx": {"error": uuid_error},
                    }
                ]
            ) from exc

        batch = ImportBatch.objects.filter(
            pk=parsed_batch_id,
            workspace_id=request.user.workspace_id,
        ).first()
        if batch is None:
            raise ImportRequestError("Import batch not found", status.HTTP_404_NOT_FOUND)
        return Response(ImportResponseSerializer(batch).data)


def _safe_filename(filename: str | None) -> str:
    basename = (filename or "upload.csv").replace("\\", "/").rsplit("/", 1)[-1]
    safe = re.sub(r"[\x00-\x1f\x7f]", "", basename).strip()
    return safe[:200] or "upload.csv"


def _uuid_parsing_error(value: str) -> str:
    invalid_character = next(
        (
            (index, character)
            for index, character in enumerate(value)
            if character not in "0123456789abcdefABCDEF-"
        ),
        None,
    )
    if invalid_character is not None:
        index, character = invalid_character
        return f"invalid character: found `{character}` at {index}"
    length = len(value.replace("-", ""))
    return f"invalid length: expected length 32 for simple format, found {length}"
