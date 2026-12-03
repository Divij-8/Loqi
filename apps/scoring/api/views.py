from typing import ClassVar

from django.db import IntegrityError, transaction
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import APIException
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.scoring.api.contracts import (
    ScoreBatchRequest,
    ScoringConfigurationUpdate,
    ScoringRuleCreate,
    ScoringRuleUpdate,
    parse_path_uuid,
    parse_request_body,
)
from apps.scoring.api.serializers import (
    LeadScoreResponseSerializer,
    ScoreBatchRequestSerializer,
    ScoreBatchResponseSerializer,
    ScoringConfigurationResponseSerializer,
    ScoringConfigurationUpdateSerializer,
    ScoringRuleCreateSerializer,
    ScoringRuleResponseSerializer,
    ScoringRuleUpdateSerializer,
)
from apps.scoring.engine import RuleValidationError
from apps.scoring.services import (
    ScoringConfigurationError,
    ScoringLeadNotFound,
    ScoringPointsLimitExceeded,
    ScoringRuleLimitExceeded,
    ScoringRuleNotFound,
    ScoringWorkspaceNotFound,
    ThresholdValidationError,
    create_rule,
    delete_rule,
    get_configuration,
    latest_score,
    list_rules,
    score_batch,
    score_one,
    update_configuration,
    update_rule,
)
from apps.workspaces.authentication import ApiKeyAuthentication


class ScoringRequestError(APIException):
    def __init__(self, detail: str, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(detail)


class ScoringAPIView(APIView):
    authentication_classes: ClassVar[list[type[BaseAuthentication]]] = [ApiKeyAuthentication]
    permission_classes: ClassVar[list[type[BasePermission]]] = [IsAuthenticated]


class ScoringRulesView(ScoringAPIView):
    @extend_schema(
        operation_id="django_list_scoring_rules",
        responses={
            200: ScoringRuleResponseSerializer(many=True),
            401: OpenApiResponse(description="Workspace authentication failed."),
        },
    )
    def get(self, request):
        return Response(
            ScoringRuleResponseSerializer(list_rules(request.user.workspace_id), many=True).data
        )

    @extend_schema(
        operation_id="django_create_scoring_rule",
        request=ScoringRuleCreateSerializer,
        responses={
            201: ScoringRuleResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
            409: OpenApiResponse(description="Workspace rule limit or uniqueness conflict."),
            422: OpenApiResponse(description="Scoring rule is invalid."),
        },
    )
    def post(self, request):
        body = parse_request_body(request, ScoringRuleCreate)
        rule = _run_mutation(
            lambda: create_rule(
                request.user.workspace_id,
                name=body.name,
                description=body.description,
                field=body.field,
                operator=body.operator,
                value=body.value,
                points=body.points,
                priority=body.priority,
                is_active=body.is_active,
            )
        )
        return Response(ScoringRuleResponseSerializer(rule).data, status=201)


class ScoringRuleDetailView(ScoringAPIView):
    @extend_schema(
        operation_id="django_update_scoring_rule",
        parameters=[
            OpenApiParameter(
                name="rule_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                required=True,
            )
        ],
        request=ScoringRuleUpdateSerializer,
        responses={
            200: ScoringRuleResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
            404: OpenApiResponse(description="Scoring rule not found."),
            409: OpenApiResponse(description="Scoring rule conflicts with workspace data."),
            422: OpenApiResponse(description="Scoring rule is invalid."),
        },
    )
    def patch(self, request, rule_id: str):
        parsed_rule_id = parse_path_uuid(rule_id, "rule_id")
        body = parse_request_body(request, ScoringRuleUpdate)
        rule = _run_mutation(
            lambda: update_rule(
                request.user.workspace_id,
                parsed_rule_id,
                body.model_dump(exclude_unset=True),
            )
        )
        return Response(ScoringRuleResponseSerializer(rule).data)

    @extend_schema(
        operation_id="django_delete_scoring_rule",
        parameters=[
            OpenApiParameter(
                name="rule_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                required=True,
            )
        ],
        responses={
            204: OpenApiResponse(description="Scoring rule deleted."),
            401: OpenApiResponse(description="Workspace authentication failed."),
            404: OpenApiResponse(description="Scoring rule not found."),
        },
    )
    def delete(self, request, rule_id: str):
        parsed_rule_id = parse_path_uuid(rule_id, "rule_id")
        _run_mutation(lambda: delete_rule(request.user.workspace_id, parsed_rule_id))
        return Response(status=204)


class ScoringRuleActivationView(ScoringAPIView):
    is_active: bool
    serializer_class = ScoringRuleResponseSerializer

    def set_active(self, request, rule_id: str, is_active: bool):
        parsed_rule_id = parse_path_uuid(rule_id, "rule_id")
        rule = _run_mutation(
            lambda: update_rule(
                request.user.workspace_id,
                parsed_rule_id,
                {"is_active": is_active},
            )
        )
        return Response(ScoringRuleResponseSerializer(rule).data)


class ActivateScoringRuleView(ScoringRuleActivationView):
    @extend_schema(
        operation_id="django_activate_scoring_rule",
        parameters=[
            OpenApiParameter(
                name="rule_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                required=True,
            )
        ],
        responses={
            200: ScoringRuleResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
            404: OpenApiResponse(description="Scoring rule not found."),
            422: OpenApiResponse(description="Active rule points exceed the allowed total."),
        },
    )
    def post(self, request, rule_id: str):
        return self.set_active(request, rule_id, True)


class DeactivateScoringRuleView(ScoringRuleActivationView):
    @extend_schema(
        operation_id="django_deactivate_scoring_rule",
        parameters=[
            OpenApiParameter(
                name="rule_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                required=True,
            )
        ],
        responses={
            200: ScoringRuleResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
            404: OpenApiResponse(description="Scoring rule not found."),
        },
    )
    def post(self, request, rule_id: str):
        return self.set_active(request, rule_id, False)


class ScoringConfigurationView(ScoringAPIView):
    @extend_schema(
        operation_id="django_get_scoring_configuration",
        responses={
            200: ScoringConfigurationResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
        },
    )
    def get(self, request):
        return Response(
            ScoringConfigurationResponseSerializer(
                get_configuration(request.user.workspace_id)
            ).data
        )

    @extend_schema(
        operation_id="django_update_scoring_configuration",
        request=ScoringConfigurationUpdateSerializer,
        responses={
            200: ScoringConfigurationResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
            404: OpenApiResponse(description="Workspace not found."),
            422: OpenApiResponse(description="Thresholds are invalid."),
        },
    )
    def put(self, request):
        body = parse_request_body(request, ScoringConfigurationUpdate)
        config = _run_mutation(
            lambda: update_configuration(
                request.user.workspace_id,
                medium_threshold=body.medium_threshold,
                high_threshold=body.high_threshold,
            )
        )
        return Response(
            ScoringConfigurationResponseSerializer(
                {
                    "medium_threshold": config.medium_threshold,
                    "high_threshold": config.high_threshold,
                }
            ).data
        )


class LeadScoreView(ScoringAPIView):
    serializer_class = LeadScoreResponseSerializer

    @extend_schema(
        operation_id="django_score_lead",
        parameters=[
            OpenApiParameter(
                name="lead_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                required=True,
            )
        ],
        responses={
            200: LeadScoreResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
            404: OpenApiResponse(description="Workspace or lead not found."),
            409: OpenApiResponse(description="Scoring configuration is invalid."),
        },
    )
    def post(self, request, lead_id: str):
        parsed_lead_id = parse_path_uuid(lead_id, "lead_id")
        score = _run_mutation(lambda: score_one(request.user.workspace_id, parsed_lead_id))
        return Response(LeadScoreResponseSerializer(_score_payload(score, stale=False)).data)

    @extend_schema(
        operation_id="django_get_lead_score",
        parameters=[
            OpenApiParameter(
                name="lead_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                required=True,
            )
        ],
        responses={
            200: LeadScoreResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
            404: OpenApiResponse(description="Latest score not found for this lead."),
        },
    )
    def get(self, request, lead_id: str):
        parsed_lead_id = parse_path_uuid(lead_id, "lead_id")
        result = latest_score(request.user.workspace_id, parsed_lead_id)
        if result is None:
            raise ScoringRequestError(
                "Latest score not found for this lead",
                404,
            )
        return Response(
            LeadScoreResponseSerializer(_score_payload(result.score, stale=result.stale)).data
        )


class ScoreBatchView(ScoringAPIView):
    @extend_schema(
        operation_id="django_rescore_leads_batch",
        request=ScoreBatchRequestSerializer,
        responses={
            200: ScoreBatchResponseSerializer,
            401: OpenApiResponse(description="Workspace authentication failed."),
            404: OpenApiResponse(description="Workspace not found."),
            409: OpenApiResponse(description="Scoring configuration is invalid."),
            422: OpenApiResponse(description="Batch parameters are invalid."),
        },
    )
    def post(self, request):
        body = parse_request_body(request, ScoreBatchRequest)
        scores = _run_mutation(
            lambda: score_batch(
                request.user.workspace_id,
                limit=body.limit,
                stale_only=body.stale_only,
            )
        )
        payload = {
            "processed_count": len(scores),
            "limit": body.limit,
            "stale_only": body.stale_only,
            "results": [_score_payload(score, stale=False) for score in scores],
        }
        return Response(ScoreBatchResponseSerializer(payload).data)


def _run_mutation(operation):
    try:
        with transaction.atomic():
            return operation()
    except ScoringRuleNotFound as exc:
        raise ScoringRequestError("Scoring rule not found", 404) from exc
    except (ScoringWorkspaceNotFound, ScoringLeadNotFound) as exc:
        raise ScoringRequestError("Workspace or lead not found", 404) from exc
    except (RuleValidationError, ThresholdValidationError) as exc:
        raise ScoringRequestError(str(exc), 422) from exc
    except ScoringPointsLimitExceeded as exc:
        raise ScoringRequestError(
            "Active rule points must total 100 or less",
            422,
        ) from exc
    except ScoringRuleLimitExceeded as exc:
        raise ScoringRequestError(
            "A workspace may have at most 100 scoring rules",
            409,
        ) from exc
    except ScoringConfigurationError as exc:
        raise ScoringRequestError(str(exc), 409) from exc
    except IntegrityError as exc:
        raise ScoringRequestError(
            "Scoring change conflicts with existing workspace data",
            409,
        ) from exc


def _score_payload(score, *, stale: bool) -> dict:
    return {
        "lead_id": score.lead_id,
        "score": score.score,
        "category": score.category,
        "qualification_status": ("unqualified" if score.category == "low" else "qualified"),
        "scored_at": score.scored_at,
        "stale": stale,
        "explanation": score.explanation,
    }
