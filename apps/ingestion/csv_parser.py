import csv
import io
import json
from dataclasses import dataclass
from typing import Any

from apps.ingestion.normalization import normalize_text

MAX_IMPORT_ROWS = 10_000

ALLOWED_COLUMNS = {
    "company.id",
    "company.name",
    "company.website",
    "company.domain",
    "company.industry",
    "company.sub_industry",
    "company.employee_count",
    "company.company_size",
    "company.country",
    "company.state",
    "company.city",
    "company.address",
    "company.linkedin_url",
    "company.description",
    "company.source_record_id",
    "contact.first_name",
    "contact.last_name",
    "contact.full_name",
    "contact.job_title",
    "contact.department",
    "contact.seniority",
    "contact.business_email",
    "contact.phone_number",
    "contact.linkedin_url",
    "contact.source_record_id",
}


@dataclass(frozen=True)
class RowIssue:
    code: str
    message: str
    fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class ParsedCsvRow:
    row_number: int
    values: dict[str, str]
    issue: RowIssue | None = None


@dataclass(frozen=True)
class CsvDocument:
    rows: list[ParsedCsvRow]
    file_issue: RowIssue | None = None
    file_issue_row: int = 1
    total_records: int = 0


class CsvInputError(ValueError):
    def __init__(self, issue: RowIssue, status_code: int = 400) -> None:
        super().__init__(issue.message)
        self.issue = issue
        self.status_code = status_code


def parse_column_mapping(value: str) -> dict[str, str]:
    try:
        mapping: Any = json.loads(value)
    except json.JSONDecodeError as exc:
        raise CsvInputError(
            RowIssue("invalid_mapping_json", "Column mapping must be a JSON object."),
            status_code=422,
        ) from exc
    if not isinstance(mapping, dict) or not mapping:
        raise CsvInputError(
            RowIssue("invalid_mapping", "Column mapping must be a non-empty JSON object."),
            status_code=422,
        )

    normalized: dict[str, str] = {}
    invalid_fields: list[str] = []
    for field, column in mapping.items():
        if (
            not isinstance(field, str)
            or field not in ALLOWED_COLUMNS
            or not isinstance(column, str)
            or normalize_text(column) is None
        ):
            invalid_fields.append(field if isinstance(field, str) else "mapping")
            continue
        normalized[field] = normalize_text(column) or ""
    if invalid_fields:
        raise CsvInputError(
            RowIssue(
                "invalid_mapping",
                "Column mapping contains unsupported fields or empty column names.",
                tuple(invalid_fields),
            ),
            status_code=422,
        )
    return normalized


def parse_csv(content: bytes, mapping: dict[str, str]) -> CsvDocument:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return CsvDocument(
            rows=[],
            file_issue=RowIssue("invalid_encoding", "CSV file must use UTF-8 encoding."),
        )

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        headers = next(reader)
    except StopIteration:
        return CsvDocument(
            rows=[],
            file_issue=RowIssue("empty_file", "CSV file is empty or has no header row."),
        )
    except csv.Error:
        return CsvDocument(
            rows=[],
            file_issue=RowIssue("malformed_csv", "CSV header could not be parsed."),
        )

    normalized_headers = [normalize_text(header) for header in headers]
    header_issue: RowIssue | None = None
    if not normalized_headers or any(header is None for header in normalized_headers):
        header_issue = RowIssue("invalid_header", "CSV headers must be non-empty.")
    header_names = [header or "" for header in normalized_headers]
    if header_issue is None and len(set(header_names)) != len(header_names):
        header_issue = RowIssue("duplicate_headers", "CSV headers must be unique.")

    missing_columns = sorted(set(mapping.values()) - set(header_names))
    if header_issue is None and missing_columns:
        header_issue = RowIssue(
            "mapped_columns_missing",
            "One or more mapped columns are not present in the CSV header.",
            tuple(field for field, column in mapping.items() if column in missing_columns),
        )
    if not mapping:
        header_issue = RowIssue("invalid_mapping", "At least one column mapping is required.")

    header_indices = {name: index for index, name in enumerate(header_names)}
    rows: list[ParsedCsvRow] = []
    file_issue = header_issue
    file_issue_row = 1
    total_records = 0
    while True:
        try:
            values = next(reader)
        except StopIteration:
            break
        except csv.Error:
            total_records += 1
            if file_issue is None:
                file_issue = RowIssue("malformed_csv", "CSV row could not be parsed.")
                file_issue_row = total_records + 1
            break

        total_records += 1
        row_number = total_records + 1
        if total_records > MAX_IMPORT_ROWS:
            if file_issue is None:
                file_issue = RowIssue(
                    "row_limit_exceeded",
                    f"CSV exceeds the maximum of {MAX_IMPORT_ROWS} data rows.",
                )
                file_issue_row = row_number
            continue
        if header_issue is not None:
            rows.append(
                ParsedCsvRow(
                    row_number,
                    {},
                    RowIssue(
                        header_issue.code,
                        "File headers do not match the requested column mapping.",
                        header_issue.fields,
                    ),
                )
            )
            continue
        if len(values) != len(header_names):
            rows.append(
                ParsedCsvRow(
                    row_number,
                    {},
                    RowIssue(
                        "column_count_mismatch",
                        "CSV row has a different number of values than the header.",
                        ("csv",),
                    ),
                )
            )
            continue

        mapped_values = {field: values[header_indices[column]] for field, column in mapping.items()}
        rows.append(ParsedCsvRow(row_number, mapped_values))

    if total_records == 0 and file_issue is None:
        file_issue = RowIssue("no_data_rows", "CSV contains a header but no data rows.")
    return CsvDocument(rows, file_issue, file_issue_row, total_records)
