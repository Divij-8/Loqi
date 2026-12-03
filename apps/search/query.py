from datetime import datetime
from typing import Literal
from uuid import UUID

from django.db.models import CharField, Exists, F, OuterRef, Q, Value
from django.db.models.functions import Coalesce, Concat
from django.http import QueryDict
from pydantic import BaseModel, Field, ValidationError
from rest_framework.exceptions import APIException

from apps.custom_fields.models import CustomFieldDefinition, CustomFieldValue
from apps.ingestion.normalization import normalize_domain, normalize_email, normalize_text
from apps.leads.models import Lead
from config.api_exceptions import ContractValidationError

SortField = Literal[
    "created_at",
    "updated_at",
    "lead_status",
    "company_name",
    "company_domain",
    "industry",
    "company_size",
    "contact_name",
]

_QUERY_PARAMETERS = {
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
}


class LeadSearchParameters(BaseModel):
    company_name: str | None = Field(default=None, max_length=300)
    domain: str | None = Field(default=None, max_length=2048)
    industry: str | None = Field(default=None, max_length=150)
    country: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=150)
    company_size: str | None = Field(default=None, max_length=50)
    contact_name: str | None = Field(default=None, max_length=250)
    email: str | None = Field(default=None, max_length=320)
    job_title: str | None = Field(default=None, max_length=200)
    department: str | None = Field(default=None, max_length=120)
    lead_status: Lead.Status | None = None
    data_source_id: UUID | None = None
    created_from: datetime | None = None
    created_to: datetime | None = None
    updated_from: datetime | None = None
    updated_to: datetime | None = None
    custom_field_entity: CustomFieldDefinition.EntityType | None = None
    custom_field_key: str | None = Field(default=None, max_length=100)
    custom_field_value: str | None = Field(default=None, max_length=5000)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=100)
    sort_by: SortField = "created_at"
    sort_order: Literal["asc", "desc"] = "desc"


class SearchRequestError(APIException):
    status_code = 422

    def __init__(self, detail: object) -> None:
        super().__init__(detail)


def parse_search_parameters(query_params: QueryDict) -> LeadSearchParameters:
    try:
        parameters = LeadSearchParameters.model_validate(dict(query_params.items()))
    except ValidationError as exc:
        errors = []
        for error in exc.errors(include_url=False):
            converted = dict(error)
            converted["loc"] = ["query", *converted["loc"]]
            if "ctx" in converted:
                converted["ctx"] = {
                    key: str(value) if isinstance(value, ValueError) else value
                    for key, value in converted["ctx"].items()
                }
            errors.append(converted)
        raise ContractValidationError(errors) from exc

    unknown = sorted(set(query_params.keys()) - _QUERY_PARAMETERS)
    if unknown:
        raise SearchRequestError(
            {"message": "Unsupported search parameter(s)", "parameters": unknown}
        )

    repeated = sorted(key for key in _QUERY_PARAMETERS if len(query_params.getlist(key)) > 1)
    if repeated:
        raise SearchRequestError(
            {
                "message": "Search parameters may only be supplied once",
                "parameters": repeated,
            }
        )

    _normalize_parameters(parameters)
    _validate_datetime_ranges(parameters)
    custom_field_values = (
        parameters.custom_field_entity,
        parameters.custom_field_key,
        parameters.custom_field_value,
    )
    if any(value is not None for value in custom_field_values) and not all(
        value is not None for value in custom_field_values
    ):
        raise SearchRequestError(
            "custom_field_entity, custom_field_key, and custom_field_value "
            "must be supplied together"
        )
    return parameters


def search_leads(workspace_id: UUID, query_params: QueryDict) -> tuple[list[Lead], dict[str, int]]:
    parameters = parse_search_parameters(query_params)
    queryset = Lead.objects.filter(workspace_id=workspace_id).filter(
        Q(company__isnull=True) | Q(company__workspace_id=workspace_id),
        Q(contact__isnull=True) | Q(contact__workspace_id=workspace_id),
        Q(data_source__isnull=True) | Q(data_source__workspace_id=workspace_id),
    )
    queryset = _apply_filters(queryset, parameters, workspace_id)

    sort_fields = {
        "created_at": "created_at",
        "updated_at": "updated_at",
        "lead_status": "lead_status",
        "company_name": "company__name",
        "company_domain": "company__domain",
        "industry": "company__industry",
        "company_size": "company__company_size",
        "contact_name": Coalesce(
            "contact__full_name",
            "contact__first_name",
            "contact__last_name",
            output_field=CharField(),
        ),
    }
    sort_field = sort_fields[parameters.sort_by]
    sort_order = F(sort_field) if isinstance(sort_field, str) else sort_field
    sort_order = sort_order.asc() if parameters.sort_order == "asc" else sort_order.desc()

    total = queryset.count()
    offset = (parameters.page - 1) * parameters.page_size
    items = list(
        queryset.select_related("company", "contact", "data_source").order_by(sort_order, "id")[
            offset : offset + parameters.page_size
        ]
    )
    return items, {
        "page": parameters.page,
        "page_size": parameters.page_size,
        "total": total,
        "total_pages": (total + parameters.page_size - 1) // parameters.page_size,
    }


def _normalize_parameters(parameters: LeadSearchParameters) -> None:
    text_fields = (
        "company_name",
        "industry",
        "country",
        "state",
        "city",
        "company_size",
        "contact_name",
        "job_title",
        "department",
        "custom_field_key",
        "custom_field_value",
    )
    for field in text_fields:
        value = getattr(parameters, field)
        if value is not None:
            normalized = normalize_text(value)
            if normalized is None:
                raise SearchRequestError(f"{field} must not be empty")
            setattr(parameters, field, normalized)

    for field, normalizer in (
        ("domain", normalize_domain),
        ("email", normalize_email),
    ):
        value = getattr(parameters, field)
        if value is None:
            continue
        try:
            normalized = normalizer(value)
        except ValueError as exc:
            raise SearchRequestError(f"Invalid {field}: {exc}") from exc
        if normalized is None:
            raise SearchRequestError(f"{field} must not be empty")
        setattr(parameters, field, normalized)


def _validate_datetime_ranges(parameters: LeadSearchParameters) -> None:
    for prefix in ("created", "updated"):
        start = getattr(parameters, f"{prefix}_from")
        end = getattr(parameters, f"{prefix}_to")
        for label, value in (("from", start), ("to", end)):
            if value is not None and value.utcoffset() is None:
                raise SearchRequestError(f"{prefix}_{label} must include a timezone offset")
        if start is not None and end is not None and start > end:
            raise SearchRequestError(f"{prefix}_from must be earlier than or equal to {prefix}_to")


def _apply_filters(queryset, parameters: LeadSearchParameters, workspace_id: UUID):
    if parameters.company_name is not None:
        queryset = queryset.filter(company__name__icontains=parameters.company_name)
    if parameters.domain is not None:
        queryset = queryset.filter(company__domain__iexact=parameters.domain)
    for field in ("industry", "country", "state", "city", "company_size"):
        value = getattr(parameters, field)
        if value is not None:
            queryset = queryset.filter(**{f"company__{field}__iexact": value})
    if parameters.contact_name is not None:
        full_name = Concat(
            Coalesce("contact__first_name", Value("")),
            Value(" "),
            Coalesce("contact__last_name", Value("")),
            output_field=CharField(),
        )
        queryset = queryset.annotate(_contact_combined_name=full_name).filter(
            Q(contact__full_name__icontains=parameters.contact_name)
            | Q(contact__first_name__icontains=parameters.contact_name)
            | Q(contact__last_name__icontains=parameters.contact_name)
            | Q(_contact_combined_name__icontains=parameters.contact_name)
        )
    if parameters.email is not None:
        queryset = queryset.filter(contact__business_email__iexact=parameters.email)
    if parameters.job_title is not None:
        queryset = queryset.filter(contact__job_title__icontains=parameters.job_title)
    if parameters.department is not None:
        queryset = queryset.filter(contact__department__iexact=parameters.department)
    if parameters.lead_status is not None:
        queryset = queryset.filter(lead_status=parameters.lead_status)
    if parameters.data_source_id is not None:
        queryset = queryset.filter(data_source_id=parameters.data_source_id)
    for prefix in ("created", "updated"):
        start = getattr(parameters, f"{prefix}_from")
        end = getattr(parameters, f"{prefix}_to")
        if start is not None:
            queryset = queryset.filter(**{f"{prefix}_at__gte": start})
        if end is not None:
            queryset = queryset.filter(**{f"{prefix}_at__lte": end})

    if parameters.custom_field_entity is not None:
        target_field = {
            "lead": "lead_id",
            "company": "company_id",
            "contact": "contact_id",
        }[parameters.custom_field_entity]
        target_id = {
            "lead": OuterRef("pk"),
            "company": OuterRef("company_id"),
            "contact": OuterRef("contact_id"),
        }[parameters.custom_field_entity]
        custom_values = CustomFieldValue.objects.filter(
            workspace_id=workspace_id,
            custom_field_definition__workspace_id=workspace_id,
            custom_field_definition__entity_type=parameters.custom_field_entity,
            custom_field_definition__field_type="text",
            custom_field_definition__field_key=parameters.custom_field_key,
            value_text__icontains=parameters.custom_field_value,
            **{target_field: target_id},
        )
        queryset = queryset.annotate(_has_custom_field=Exists(custom_values)).filter(
            _has_custom_field=True
        )
    return queryset
