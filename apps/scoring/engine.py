from enum import Enum
from typing import Any

from apps.companies.models import Company
from apps.contacts.models import Contact
from apps.ingestion.normalization import (
    normalize_domain,
    normalize_email,
    normalize_phone,
    normalize_text,
)
from apps.leads.models import Lead
from apps.scoring.models import ScoringRule

MAX_ACTIVE_RULES = 100
MAX_RULES_PER_WORKSPACE = 100
MAX_SCORE = 100


class ScoringField(str, Enum):
    COMPANY_NAME = "company.name"
    COMPANY_DOMAIN = "company.domain"
    COMPANY_INDUSTRY = "company.industry"
    COMPANY_SUB_INDUSTRY = "company.sub_industry"
    COMPANY_EMPLOYEE_COUNT = "company.employee_count"
    COMPANY_SIZE = "company.company_size"
    COMPANY_COUNTRY = "company.country"
    COMPANY_STATE = "company.state"
    COMPANY_CITY = "company.city"
    CONTACT_FIRST_NAME = "contact.first_name"
    CONTACT_LAST_NAME = "contact.last_name"
    CONTACT_FULL_NAME = "contact.full_name"
    CONTACT_JOB_TITLE = "contact.job_title"
    CONTACT_DEPARTMENT = "contact.department"
    CONTACT_SENIORITY = "contact.seniority"
    CONTACT_BUSINESS_EMAIL = "contact.business_email"
    CONTACT_PHONE_NUMBER = "contact.phone_number"
    LEAD_STATUS = "lead.status"
    LEAD_VERIFICATION_STATUS = "lead.verification_status"


class ScoringOperator(str, Enum):
    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"
    IN = "in"
    NOT_IN = "not_in"
    IS_EMPTY = "is_empty"
    IS_NOT_EMPTY = "is_not_empty"


class RuleValidationError(ValueError):
    pass


_FIELD_KINDS = {
    ScoringField.COMPANY_NAME: "text",
    ScoringField.COMPANY_DOMAIN: "text",
    ScoringField.COMPANY_INDUSTRY: "text",
    ScoringField.COMPANY_SUB_INDUSTRY: "text",
    ScoringField.COMPANY_EMPLOYEE_COUNT: "number",
    ScoringField.COMPANY_SIZE: "text",
    ScoringField.COMPANY_COUNTRY: "text",
    ScoringField.COMPANY_STATE: "text",
    ScoringField.COMPANY_CITY: "text",
    ScoringField.CONTACT_FIRST_NAME: "text",
    ScoringField.CONTACT_LAST_NAME: "text",
    ScoringField.CONTACT_FULL_NAME: "text",
    ScoringField.CONTACT_JOB_TITLE: "text",
    ScoringField.CONTACT_DEPARTMENT: "text",
    ScoringField.CONTACT_SENIORITY: "text",
    ScoringField.CONTACT_BUSINESS_EMAIL: "text",
    ScoringField.CONTACT_PHONE_NUMBER: "text",
    ScoringField.LEAD_STATUS: "lead_status",
    ScoringField.LEAD_VERIFICATION_STATUS: "verification_status",
}

_FIELD_ACCESSORS = {
    ScoringField.COMPANY_NAME: ("company", "name"),
    ScoringField.COMPANY_DOMAIN: ("company", "domain"),
    ScoringField.COMPANY_INDUSTRY: ("company", "industry"),
    ScoringField.COMPANY_SUB_INDUSTRY: ("company", "sub_industry"),
    ScoringField.COMPANY_EMPLOYEE_COUNT: ("company", "employee_count"),
    ScoringField.COMPANY_SIZE: ("company", "company_size"),
    ScoringField.COMPANY_COUNTRY: ("company", "country"),
    ScoringField.COMPANY_STATE: ("company", "state"),
    ScoringField.COMPANY_CITY: ("company", "city"),
    ScoringField.CONTACT_FIRST_NAME: ("contact", "first_name"),
    ScoringField.CONTACT_LAST_NAME: ("contact", "last_name"),
    ScoringField.CONTACT_FULL_NAME: ("contact", "full_name"),
    ScoringField.CONTACT_JOB_TITLE: ("contact", "job_title"),
    ScoringField.CONTACT_DEPARTMENT: ("contact", "department"),
    ScoringField.CONTACT_SENIORITY: ("contact", "seniority"),
    ScoringField.CONTACT_BUSINESS_EMAIL: ("contact", "business_email"),
    ScoringField.CONTACT_PHONE_NUMBER: ("contact", "phone_number"),
    ScoringField.LEAD_STATUS: ("lead", "lead_status"),
    ScoringField.LEAD_VERIFICATION_STATUS: ("lead", "verification_status"),
}

_TEXT_OPERATORS = {
    ScoringOperator.EQUALS,
    ScoringOperator.NOT_EQUALS,
    ScoringOperator.CONTAINS,
    ScoringOperator.NOT_CONTAINS,
    ScoringOperator.IN,
    ScoringOperator.NOT_IN,
}
_NUMBER_OPERATORS = {
    ScoringOperator.EQUALS,
    ScoringOperator.NOT_EQUALS,
    ScoringOperator.GREATER_THAN,
    ScoringOperator.LESS_THAN,
    ScoringOperator.IN,
    ScoringOperator.NOT_IN,
}
_ENUM_OPERATORS = {
    ScoringOperator.EQUALS,
    ScoringOperator.NOT_EQUALS,
    ScoringOperator.IN,
    ScoringOperator.NOT_IN,
}
_EMPTY_OPERATORS = {ScoringOperator.IS_EMPTY, ScoringOperator.IS_NOT_EMPTY}


def validate_comparison(field: ScoringField, operator: ScoringOperator, value: Any) -> Any:
    kind = _FIELD_KINDS[field]
    allowed = (
        _TEXT_OPERATORS
        if kind == "text"
        else _NUMBER_OPERATORS
        if kind == "number"
        else _ENUM_OPERATORS
    )
    if operator in _EMPTY_OPERATORS:
        if value is not None:
            raise RuleValidationError(f"{operator.value} does not accept a comparison value")
        return None
    if operator not in allowed:
        raise RuleValidationError(f"{operator.value} is not supported for {field.value}")
    if value is None:
        raise RuleValidationError(f"{operator.value} requires a comparison value")

    if operator in {ScoringOperator.IN, ScoringOperator.NOT_IN}:
        if not isinstance(value, list) or not 1 <= len(value) <= 100:
            raise RuleValidationError("in/not_in requires a list of 1 to 100 values")
        return [_normalize_value(field, item) for item in value]
    return _normalize_value(field, value)


def evaluate_rule(
    rule: ScoringRule,
    lead: Lead,
    company: Company | None,
    contact: Contact | None,
) -> dict[str, Any]:
    field = ScoringField(rule.field_key)
    operator = ScoringOperator(rule.operator)
    actual = _field_value(field, lead, company, contact)
    expected = rule.comparison_value
    is_empty = actual is None or (isinstance(actual, str) and not actual.strip())

    if operator == ScoringOperator.IS_EMPTY:
        matched = is_empty
    elif operator == ScoringOperator.IS_NOT_EMPTY:
        matched = not is_empty
    elif is_empty:
        matched = False
    else:
        matched = _compare(field, operator, actual, expected)

    awarded = rule.points if matched else 0
    if operator in _EMPTY_OPERATORS:
        explanation = (
            f"{field.value} is empty; {operator.value} matched."
            if matched
            else f"{field.value} is not empty; {operator.value} did not match."
        )
    else:
        outcome = "matched" if matched else "did not match"
        explanation = (
            f"{field.value} {operator.value} {expected!r} {outcome}; {awarded} points awarded."
        )
    return {
        "rule_id": str(rule.id),
        "name": rule.name,
        "field": field.value,
        "operator": operator.value,
        "comparison_value": expected,
        "actual_value": actual,
        "matched": matched,
        "points_awarded": awarded,
        "explanation": explanation,
    }


def classify_score(score: int, medium_threshold: int, high_threshold: int) -> str:
    if score >= high_threshold:
        return "high"
    if score >= medium_threshold:
        return "medium"
    return "low"


def _normalize_value(field: ScoringField, value: Any) -> Any:
    kind = _FIELD_KINDS[field]
    if kind == "number":
        if type(value) is not int or value < 0:
            raise RuleValidationError(f"{field.value} requires a non-negative integer")
        return value

    if not isinstance(value, str):
        raise RuleValidationError(f"{field.value} requires a string comparison value")
    if len(value) > 500:
        raise RuleValidationError("Comparison strings must not exceed 500 characters")

    if kind == "lead_status":
        allowed = {status for status, _label in Lead.Status.choices}
        normalized = value.strip().lower()
        if normalized not in allowed:
            raise RuleValidationError("Invalid lead status comparison value")
        return normalized
    if kind == "verification_status":
        allowed = {status for status, _label in Lead.VerificationStatus.choices}
        normalized = value.strip().lower()
        if normalized not in allowed:
            raise RuleValidationError("Invalid verification status comparison value")
        return normalized

    try:
        if field == ScoringField.COMPANY_DOMAIN:
            normalized = normalize_domain(value)
        elif field == ScoringField.CONTACT_BUSINESS_EMAIL:
            normalized = normalize_email(value)
        elif field == ScoringField.CONTACT_PHONE_NUMBER:
            normalized = normalize_phone(value)
        else:
            normalized = normalize_text(value)
    except ValueError as exc:
        raise RuleValidationError(f"Invalid value for {field.value}: {exc}") from exc
    if normalized is None:
        raise RuleValidationError(f"{field.value} requires a non-empty comparison value")
    return normalized


def _field_value(
    field: ScoringField,
    lead: Lead,
    company: Company | None,
    contact: Contact | None,
) -> Any:
    relation_name, attribute_name = _FIELD_ACCESSORS[field]
    record = {
        "company": company,
        "contact": contact,
        "lead": lead,
    }[relation_name]
    if record is None:
        return None
    value = getattr(record, attribute_name)
    return value.value if hasattr(value, "value") else value


def _compare(
    field: ScoringField,
    operator: ScoringOperator,
    actual: Any,
    expected: Any,
) -> bool:
    kind = _FIELD_KINDS[field]
    if kind == "text":
        actual_value = str(actual).casefold()
        expected_value = (
            [str(value).casefold() for value in expected]
            if isinstance(expected, list)
            else str(expected).casefold()
        )
    else:
        actual_value = actual
        expected_value = expected

    if operator == ScoringOperator.EQUALS:
        return actual_value == expected_value
    if operator == ScoringOperator.NOT_EQUALS:
        return actual_value != expected_value
    if operator == ScoringOperator.CONTAINS:
        return expected_value in actual_value
    if operator == ScoringOperator.NOT_CONTAINS:
        return expected_value not in actual_value
    if operator == ScoringOperator.GREATER_THAN:
        return actual_value > expected_value
    if operator == ScoringOperator.LESS_THAN:
        return actual_value < expected_value
    if operator == ScoringOperator.IN:
        return actual_value in expected_value
    if operator == ScoringOperator.NOT_IN:
        return actual_value not in expected_value
    raise RuleValidationError(f"Unsupported scoring operator: {operator.value}")
