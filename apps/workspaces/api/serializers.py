from collections.abc import Mapping

from django.core.validators import RegexValidator
from rest_framework import serializers

from apps.workspaces.models import APIKey, Workspace
from config.api_exceptions import ContractValidationError


class StrictStringField(serializers.CharField):
    def run_validation(self, data):
        if data == "" and self.min_length:
            self.fail("min_length", min_length=self.min_length)
        return super().run_validation(data)

    def to_internal_value(self, data):
        if not isinstance(data, str):
            raise serializers.ValidationError(
                "Input should be a valid string",
                code="string_type",
            )
        return super().to_internal_value(data)


class CreateWorkspaceSerializer(serializers.Serializer):
    name = StrictStringField(min_length=1, max_length=200, trim_whitespace=False)
    slug = StrictStringField(
        max_length=100,
        trim_whitespace=False,
        validators=[
            RegexValidator(
                regex=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
                message="String should match pattern '^[a-z0-9]+(?:-[a-z0-9]+)*$'",
                code="string_pattern_mismatch",
            )
        ],
    )


class CreateAPIKeySerializer(serializers.Serializer):
    name = StrictStringField(min_length=1, max_length=100, trim_whitespace=False)


class WorkspaceResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Workspace
        fields = ("id", "name", "slug", "created_at")
        read_only_fields = fields


class APIKeyResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = APIKey
        fields = ("id", "name", "created_at", "revoked_at")
        read_only_fields = fields


class IssuedAPIKeyResponseSerializer(APIKeyResponseSerializer):
    api_key = serializers.CharField()

    class Meta(APIKeyResponseSerializer.Meta):
        fields = (*APIKeyResponseSerializer.Meta.fields, "api_key")


class WorkspaceCreatedResponseSerializer(serializers.Serializer):
    workspace = WorkspaceResponseSerializer()
    api_key_id = serializers.CharField()
    api_key = serializers.CharField()


def validate_request_serializer(serializer: serializers.Serializer) -> None:
    if serializer.is_valid():
        return

    errors = []
    input_data = serializer.initial_data
    for field_name, field_errors in serializer.errors.items():
        field = serializer.fields.get(field_name)
        location = ["body", field_name] if field is not None else ["body"]
        for error in field_errors:
            code = error.code
            message = str(error)
            input_value = (
                input_data
                if code == "required"
                else input_data.get(field_name)
                if isinstance(input_data, Mapping)
                else input_data
            )
            item = {
                "type": code,
                "loc": location,
                "msg": message,
                "input": input_value,
            }

            if code == "required":
                item.update(type="missing", msg="Field required")
            elif code == "min_length":
                item.update(
                    type="string_too_short",
                    msg=f"String should have at least {field.min_length} character"
                    f"{'s' if field.min_length != 1 else ''}",
                    ctx={"min_length": field.min_length},
                )
            elif code == "max_length":
                item.update(
                    type="string_too_long",
                    msg=f"String should have at most {field.max_length} characters",
                    ctx={"max_length": field.max_length},
                )
            elif code == "string_pattern_mismatch":
                pattern = next(
                    validator.regex.pattern
                    for validator in field.validators
                    if isinstance(validator, RegexValidator)
                )
                item["ctx"] = {"pattern": pattern}

            errors.append(item)

    raise ContractValidationError(errors)
