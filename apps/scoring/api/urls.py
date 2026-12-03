from django.urls import path

from apps.scoring.api.views import (
    ActivateScoringRuleView,
    DeactivateScoringRuleView,
    LeadScoreView,
    ScoreBatchView,
    ScoringConfigurationView,
    ScoringRuleDetailView,
    ScoringRulesView,
)

urlpatterns = [
    path("api/v1/scoring/rules", ScoringRulesView.as_view(), name="django-scoring-rules"),
    path(
        "api/v1/scoring/rules/<str:rule_id>",
        ScoringRuleDetailView.as_view(),
        name="django-scoring-rule-detail",
    ),
    path(
        "api/v1/scoring/rules/<str:rule_id>/activate",
        ActivateScoringRuleView.as_view(),
        name="django-scoring-rule-activate",
    ),
    path(
        "api/v1/scoring/rules/<str:rule_id>/deactivate",
        DeactivateScoringRuleView.as_view(),
        name="django-scoring-rule-deactivate",
    ),
    path(
        "api/v1/scoring/configuration",
        ScoringConfigurationView.as_view(),
        name="django-scoring-configuration",
    ),
    path(
        "api/v1/scoring/rescore-batch",
        ScoreBatchView.as_view(),
        name="django-score-batch",
    ),
    path(
        "api/v1/leads/<str:lead_id>/score",
        LeadScoreView.as_view(),
        name="django-lead-score",
    ),
]
