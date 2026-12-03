from dataclasses import dataclass, field
from uuid import UUID

from apps.ingestion.csv_parser import RowIssue
from apps.ingestion.normalization import (
    NormalizationError,
    normalize_domain,
    normalize_email,
    normalize_phone,
    normalize_text,
    normalize_url,
)

_COMPANY_LENGTHS = {
    "name": 300,
    "website": 2048,
    "domain": 255,
    "industry": 150,
    "sub_industry": 150,
    "company_size": 50,
    "country": 100,
    "state": 100,
    "city": 150,
    "address": 1000,
    "linkedin_url": 2048,
    "description": 5000,
    "source_record_id": 500,
}
_CONTACT_LENGTHS = {
    "first_name": 120,
    "last_name": 120,
    "full_name": 250,
    "job_title": 200,
    "department": 120,
    "seniority": 100,
    "business_email": 320,
    "phone_number": 50,
    "linkedin_url": 2048,
    "source_record_id": 500,
}


@dataclass
class NormalizedRecord:
    company_reference: UUID | None = None
    company_fields: dict[str, object] = field(default_factory=dict)
    contact_fields: dict[str, object] = field(default_factory=dict)
    company_source_record_id: str | None = None
    contact_source_record_id: str | None = None
    company_source_values: dict[str, str] = field(default_factory=dict)
    contact_source_values: dict[str, str] = field(default_factory=dict)


def normalize_and_validate(values: dict[str, str]) -> tuple[NormalizedRecord, list[RowIssue]]:
    record = NormalizedRecord()
    issues: list[RowIssue] = []

    for field_name, raw_value in values.items():
        if raw_value == "":
            value = None
        else:
            value = raw_value
        if field_name == "company.id":
            if value is not None:
                try:
                    record.company_reference = UUID(value.strip())
                except ValueError:
                    issues.append(
                        RowIssue(
                            "invalid_company_id",
                            "Company reference must be a valid UUID.",
                            (field_name,),
                        )
                    )
            continue

        target, _, name = field_name.partition(".")
        if target == "company":
            source_values = record.company_source_values
            target_fields = record.company_fields
            if value is not None:
                source_values[field_name] = value
            if name == "source_record_id":
                normalized = normalize_text(value)
                target_fields["source_record_id"] = normalized
                record.company_source_record_id = normalized
                continue
        else:
            source_values = record.contact_source_values
            target_fields = record.contact_fields
            if value is not None:
                source_values[field_name] = value
            if name == "source_record_id":
                normalized = normalize_text(value)
                target_fields["source_record_id"] = normalized
                record.contact_source_record_id = normalized
                continue

        try:
            if name == "domain":
                normalized = normalize_domain(value)
            elif name == "website" or name == "linkedin_url":
                normalized = normalize_url(value)
            elif name == "business_email":
                normalized = normalize_email(value)
            elif name == "phone_number":
                normalized = normalize_phone(value)
            elif name == "employee_count":
                normalized = _normalize_employee_count(value)
            else:
                normalized = normalize_text(value)
        except NormalizationError as exc:
            issues.append(RowIssue("invalid_field", str(exc), (field_name,)))
            continue
        except ValueError:
            issues.append(
                RowIssue(
                    "invalid_employee_count",
                    "Employee count must be a non-negative whole number.",
                    (field_name,),
                )
            )
            continue

        maximum = (_COMPANY_LENGTHS if target == "company" else _CONTACT_LENGTHS).get(name)
        if maximum is not None and normalized is not None and len(normalized) > maximum:
            issues.append(
                RowIssue(
                    "field_too_long",
                    f"Field must not exceed {maximum} characters.",
                    (field_name,),
                )
            )
            continue
        if normalized is not None:
            target_fields[name] = normalized

    if "domain" not in record.company_fields and record.company_fields.get("website"):
        try:
            record.company_fields["domain"] = normalize_domain(
                str(record.company_fields["website"])
            )
        except NormalizationError as exc:
            issues.append(RowIssue("invalid_field", str(exc), ("company.website",)))

    has_company_data = any(
        value is not None
        for key, value in record.company_fields.items()
        if key != "source_record_id"
    )
    has_contact_data = any(
        value is not None
        for key, value in record.contact_fields.items()
        if key != "source_record_id"
    )
    if not has_company_data and not has_contact_data and not issues:
        issues.append(
            RowIssue(
                "empty_record",
                "Row must contain at least one company or contact field.",
                ("company", "contact"),
            )
        )
    return record, issues


def _normalize_employee_count(value: str | None) -> int | None:
    normalized = normalize_text(value)
    if normalized is None:
        return None
    if not normalized.replace(",", "").isdigit():
        raise ValueError("invalid employee count")
    return int(normalized.replace(",", ""))
