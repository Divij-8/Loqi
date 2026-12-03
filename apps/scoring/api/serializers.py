from rest_framework import serializers

from apps.scoring.engine import ScoringField, ScoringOperator


class ScoringRuleCreateSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=1, max_length=100)
    description = serializers.CharField(max_length=1000, allow_null=True, required=False)
    field = serializers.ChoiceField(choices=[field.value for field in ScoringField])
    operator = serializers.ChoiceField(choices=[operator.value for operator in ScoringOperator])
    value = serializers.JSONField(required=False, allow_null=True)
    points = serializers.IntegerField(min_value=0, max_value=100)
    priority = serializers.IntegerField(min_value=0, max_value=1_000_000, default=100)
    is_active = serializers.BooleanField(default=True)


class ScoringRuleUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=1, max_length=100, allow_null=True, required=False)
    description = serializers.CharField(max_length=1000, allow_null=True, required=False)
    field = serializers.ChoiceField(
        choices=[field.value for field in ScoringField],
        allow_null=True,
        required=False,
    )
    operator = serializers.ChoiceField(
        choices=[operator.value for operator in ScoringOperator],
        allow_null=True,
        required=False,
    )
    value = serializers.JSONField(required=False, allow_null=True)
    points = serializers.IntegerField(
        min_value=0,
        max_value=100,
        allow_null=True,
        required=False,
    )
    priority = serializers.IntegerField(
        min_value=0,
        max_value=1_000_000,
        allow_null=True,
        required=False,
    )
    is_active = serializers.BooleanField(allow_null=True, required=False)


class ScoringConfigurationUpdateSerializer(serializers.Serializer):
    medium_threshold = serializers.IntegerField(min_value=0, max_value=100)
    high_threshold = serializers.IntegerField(min_value=1, max_value=100)


class ScoreBatchRequestSerializer(serializers.Serializer):
    limit = serializers.IntegerField(min_value=1, max_value=50, default=50)
    stale_only = serializers.BooleanField(default=True)


class ScoringRuleResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    description = serializers.CharField(allow_null=True)
    field = serializers.CharField(source="field_key")
    operator = serializers.CharField()
    value = serializers.JSONField(source="comparison_value", allow_null=True)
    points = serializers.IntegerField()
    priority = serializers.IntegerField()
    is_active = serializers.BooleanField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class ScoringConfigurationResponseSerializer(serializers.Serializer):
    medium_threshold = serializers.IntegerField()
    high_threshold = serializers.IntegerField()


class RuleExplanationSerializer(serializers.Serializer):
    rule_id = serializers.UUIDField()
    name = serializers.CharField()
    field = serializers.CharField()
    operator = serializers.CharField()
    comparison_value = serializers.JSONField(allow_null=True)
    actual_value = serializers.JSONField(allow_null=True)
    matched = serializers.BooleanField()
    points_awarded = serializers.IntegerField()
    explanation = serializers.CharField()


class LeadScoreResponseSerializer(serializers.Serializer):
    lead_id = serializers.UUIDField()
    score = serializers.IntegerField()
    category = serializers.ChoiceField(choices=("low", "medium", "high"))
    qualification_status = serializers.ChoiceField(choices=("unqualified", "qualified"))
    scored_at = serializers.DateTimeField()
    stale = serializers.BooleanField()
    explanation = RuleExplanationSerializer(many=True)


class ScoreBatchResponseSerializer(serializers.Serializer):
    processed_count = serializers.IntegerField()
    limit = serializers.IntegerField()
    stale_only = serializers.BooleanField()
    results = LeadScoreResponseSerializer(many=True)
