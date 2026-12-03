from rest_framework import serializers

from apps.ingestion.models import ImportBatch
from apps.ingestion.services import DuplicatePolicy
from config.api_exceptions import ContractValidationError


class UploadCSVRequestSerializer(serializers.Serializer):
    file = serializers.FileField(allow_empty_file=True)
    column_mapping = serializers.CharField(allow_blank=True)
    duplicate_policy = serializers.ChoiceField(
        choices=[policy.value for policy in DuplicatePolicy],
        default=DuplicatePolicy.SKIP.value,
    )
    data_source_id = serializers.CharField(required=False, allow_blank=True, default=None)


class RowResultSerializer(serializers.Serializer):
    row_number = serializers.IntegerField()
    status = serializers.CharField()
    code = serializers.CharField()
    message = serializers.CharField()
    fields = serializers.ListField(child=serializers.CharField())


class ImportResponseSerializer(serializers.ModelSerializer):
    row_results = RowResultSerializer(many=True)

    class Meta:
        model = ImportBatch
        fields = (
            "id",
            "data_source_id",
            "source_reference",
            "status",
            "total_records",
            "accepted_records",
            "rejected_records",
            "duplicate_records",
            "row_results",
            "created_at",
            "finished_at",
        )
        read_only_fields = fields


def validate_upload_request(serializer: serializers.Serializer) -> None:
    if serializer.is_valid():
        return

    input_data = serializer.initial_data
    errors = []
    for field_name, field_errors in serializer.errors.items():
        for error in field_errors:
            input_value = input_data.get(field_name)
            code = error.code
            if code == "required":
                errors.append(
                    {
                        "type": "missing",
                        "loc": ["body", field_name],
                        "msg": "Field required",
                        "input": input_value,
                    }
                )
            elif field_name == "duplicate_policy" and code == "invalid_choice":
                expected = "'skip', 'update' or 'report_conflict'"
                errors.append(
                    {
                        "type": "enum",
                        "loc": ["body", field_name],
                        "msg": f"Input should be {expected}",
                        "input": input_value,
                        "ctx": {"expected": expected},
                    }
                )
            else:
                errors.append(
                    {
                        "type": code,
                        "loc": ["body", field_name],
                        "msg": str(error),
                        "input": input_value,
                    }
                )

    raise ContractValidationError(errors)
