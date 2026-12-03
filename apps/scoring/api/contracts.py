from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from apps.scoring.engine import ScoringField, ScoringOperator
from config.api_exceptions import ContractValidationError


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScoringRuleCreate(RequestModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    field: ScoringField
    operator: ScoringOperator
    value: Any = None
    points: int = Field(ge=0, le=100, strict=True)
    priority: int = Field(default=100, ge=0, le=1_000_000, strict=True)
    is_active: bool = True


class ScoringRuleUpdate(RequestModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    field: ScoringField | None = None
    operator: ScoringOperator | None = None
    value: Any = None
    points: int | None = Field(default=None, ge=0, le=100, strict=True)
    priority: int | None = Field(default=None, ge=0, le=1_000_000, strict=True)
    is_active: bool | None = None

    @model_validator(mode="after")
    def require_a_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one rule field must be provided")
        return self


class ScoringConfigurationUpdate(RequestModel):
    medium_threshold: int = Field(ge=0, le=100, strict=True)
    high_threshold: int = Field(ge=1, le=100, strict=True)


class ScoreBatchRequest(RequestModel):
    limit: int = Field(default=50, ge=1, le=50, strict=True)
    stale_only: bool = True


def parse_request_body(request, model: type[RequestModel]):
    if not request.body:
        raise ContractValidationError(
            [
                {
                    "type": "missing",
                    "loc": ["body"],
                    "msg": "Field required",
                    "input": None,
                }
            ]
        )
    try:
        return model.model_validate(request.data)
    except ValidationError as exc:
        errors = []
        for error in exc.errors(include_url=False):
            converted = dict(error)
            converted["loc"] = ["body", *converted["loc"]]
            if "ctx" in converted:
                converted["ctx"] = {
                    key: str(value) if isinstance(value, ValueError) else value
                    for key, value in converted["ctx"].items()
                }
            errors.append(converted)
        raise ContractValidationError(errors) from exc


def parse_path_uuid(value: str, parameter: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as exc:
        error = _uuid_parsing_error(value)
        raise ContractValidationError(
            [
                {
                    "type": "uuid_parsing",
                    "loc": ["path", parameter],
                    "msg": f"Input should be a valid UUID, {error}",
                    "input": value,
                    "ctx": {"error": error},
                }
            ]
        ) from exc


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
