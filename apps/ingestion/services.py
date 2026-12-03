import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models.functions import Lower
from django.utils import timezone

from apps.companies.models import Company
from apps.contacts.models import Contact
from apps.ingestion.csv_parser import CsvDocument, RowIssue, parse_csv
from apps.ingestion.models import DataSource, ImportBatch
from apps.ingestion.validation import NormalizedRecord, normalize_and_validate
from apps.leads.models import Lead


class DuplicatePolicy(str, Enum):
    SKIP = "skip"
    UPDATE = "update"
    REPORT_CONFLICT = "report_conflict"


class ImportConflict(Exception):
    pass


class DataSourceNotFound(Exception):
    pass


@dataclass(frozen=True)
class ImportRequest:
    workspace_id: UUID
    content: bytes
    filename: str
    mapping: dict[str, str]
    duplicate_policy: DuplicatePolicy
    data_source_id: str | None
    idempotency_key: str | None


def ingest_csv(request: ImportRequest) -> tuple[ImportBatch, bool]:
    with transaction.atomic():
        data_source = _resolve_data_source(request)
        document = parse_csv(request.content, request.mapping)
        fingerprint = _fingerprint(request, data_source.pk)

        if request.idempotency_key:
            existing = _find_idempotent_batch(request)
            if existing is not None:
                _ensure_same_request(existing, fingerprint)
                return existing, True

        try:
            with transaction.atomic():
                batch = ImportBatch.objects.create(
                    workspace_id=request.workspace_id,
                    data_source=data_source,
                    source_reference=request.filename,
                    status=ImportBatch.Status.PROCESSING,
                    started_at=timezone.now(),
                    idempotency_key=request.idempotency_key,
                    request_fingerprint=fingerprint if request.idempotency_key else None,
                )
        except IntegrityError as exc:
            if request.idempotency_key:
                existing = _find_idempotent_batch(request)
                if existing is not None:
                    _ensure_same_request(existing, fingerprint)
                    return existing, True
            raise ImportConflict("Import batch could not be created.") from exc

        if document.file_issue is not None:
            batch.total_records = document.total_records
            batch.rejected_records = document.total_records
            batch.row_results = [
                _issue_result(
                    row.row_number,
                    row.issue.code if row.issue else "file_rejected",
                    row.issue.message if row.issue else "File could not be imported.",
                    row.issue.fields if row.issue else (),
                )
                for row in document.rows
            ]
            batch.row_results.append(
                _issue_result(
                    document.file_issue_row,
                    document.file_issue.code,
                    document.file_issue.message,
                    document.file_issue.fields,
                )
            )
            batch.status = ImportBatch.Status.FAILED
        else:
            batch.total_records = len(document.rows)
            _process_rows(batch, request, document)

        batch.finished_at = timezone.now()
        batch.save()
        return batch, False


def _find_idempotent_batch(request: ImportRequest) -> ImportBatch | None:
    return (
        ImportBatch.objects.select_for_update()
        .filter(
            workspace_id=request.workspace_id,
            idempotency_key=request.idempotency_key,
        )
        .first()
    )


def _ensure_same_request(batch: ImportBatch, fingerprint: str) -> None:
    if batch.request_fingerprint != fingerprint:
        raise ImportConflict("Idempotency-Key was already used with a different request.")


def _resolve_data_source(request: ImportRequest) -> DataSource:
    if request.data_source_id is not None:
        try:
            source_id = UUID(request.data_source_id)
        except (ValueError, TypeError, AttributeError) as exc:
            raise DataSourceNotFound from exc
        source = DataSource.objects.filter(
            workspace_id=request.workspace_id,
            pk=source_id,
            is_active=True,
        ).first()
        if source is None:
            raise DataSourceNotFound
        return source

    source = DataSource.objects.filter(
        workspace_id=request.workspace_id,
        provider="csv",
        name="CSV file uploads",
    ).first()
    if source is not None:
        if not source.is_active:
            raise DataSourceNotFound
        return source

    try:
        with transaction.atomic():
            return DataSource.objects.create(
                workspace_id=request.workspace_id,
                name="CSV file uploads",
                provider="csv",
                description="Workspace file uploads in CSV format.",
            )
    except IntegrityError:
        source = DataSource.objects.filter(
            workspace_id=request.workspace_id,
            provider="csv",
            name="CSV file uploads",
        ).first()
        if source is None:
            raise
        if not source.is_active:
            raise DataSourceNotFound
        return source


def _fingerprint(request: ImportRequest, data_source_id: UUID) -> str:
    value = {
        "content_sha256": hashlib.sha256(request.content).hexdigest(),
        "data_source_id": str(data_source_id),
        "mapping": request.mapping,
        "duplicate_policy": request.duplicate_policy.value,
    }
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _process_rows(batch: ImportBatch, request: ImportRequest, document: CsvDocument) -> None:
    for row in document.rows:
        if row.issue is not None:
            _record_issue(batch, row.row_number, row.issue)
            continue

        normalized, issues = normalize_and_validate(row.values)
        if issues:
            for index, issue in enumerate(issues):
                _record_issue(batch, row.row_number, issue, count=index == 0)
            continue

        try:
            with transaction.atomic():
                outcome, issue, fields = _process_record(batch, request, normalized)
                if issue is not None:
                    _record_issue(batch, row.row_number, issue)
                elif outcome == "duplicate":
                    batch.duplicate_records += 1
                    batch.row_results.append(
                        _issue_result(
                            row.row_number,
                            "duplicate_skipped",
                            "Row matched an existing record and was skipped.",
                            fields,
                            status="duplicate",
                        )
                    )
                else:
                    batch.accepted_records += 1
        except IntegrityError:
            _record_issue(
                batch,
                row.row_number,
                RowIssue(
                    "persistence_conflict",
                    "Row conflicts with an existing workspace record.",
                ),
            )

    batch.status = ImportBatch.Status.COMPLETED


def _process_record(
    batch: ImportBatch,
    request: ImportRequest,
    record: NormalizedRecord,
) -> tuple[str, RowIssue | None, tuple[str, ...]]:
    source_id = batch.data_source_id
    company, company_issue = _find_company(request.workspace_id, source_id, record)
    contact, contact_issue = _find_contact(request.workspace_id, source_id, record)
    if company_issue is not None:
        return "rejected", company_issue, company_issue.fields
    if contact_issue is not None:
        return "rejected", contact_issue, contact_issue.fields

    company_is_duplicate = company is not None
    contact_is_duplicate = contact is not None
    if request.duplicate_policy == DuplicatePolicy.REPORT_CONFLICT and (
        company_is_duplicate or contact_is_duplicate
    ):
        fields = tuple(
            field
            for field, exists in (
                ("company.domain", company_is_duplicate),
                ("contact.business_email", contact_is_duplicate),
            )
            if exists
        )
        issue = RowIssue(
            "duplicate_conflict",
            "Row matches an existing company or contact.",
            fields,
        )
        return "rejected", issue, fields

    if request.duplicate_policy == DuplicatePolicy.SKIP and contact_is_duplicate:
        return "duplicate", None, ("contact.business_email",)

    if (
        contact is not None
        and company is not None
        and contact.company_id
        not in (
            None,
            company.pk,
        )
    ):
        issue = RowIssue(
            "company_association_conflict",
            "Contact is already associated with a different company.",
            ("company", "contact.business_email"),
        )
        return "rejected", issue, issue.fields
    if contact is not None and contact.company_id is not None:
        if _has_company_attributes(record) and company is None:
            issue = RowIssue(
                "company_association_conflict",
                "Company fields did not identify the contact's current company.",
                ("company", "contact.business_email"),
            )
            return "rejected", issue, issue.fields
        if company is None and not _has_company_attributes(record):
            company = Company.objects.filter(
                workspace_id=request.workspace_id,
                pk=contact.company_id,
            ).first()

    if company is None and _has_company_attributes(record):
        if not record.company_fields.get("name"):
            issue = RowIssue(
                "company_name_required",
                "A company name is required when creating a company record.",
                ("company.name",),
            )
            return "rejected", issue, issue.fields
        company = _new_company(request.workspace_id, source_id, batch.pk, record)
        company.save(force_insert=True)
    elif company is not None and request.duplicate_policy == DuplicatePolicy.UPDATE:
        _update_company(company, source_id, batch.pk, record)

    company_id = company.pk if company is not None else None
    if contact is None and record.contact_fields:
        contact = _new_contact(
            request.workspace_id,
            company_id,
            source_id,
            batch.pk,
            record,
        )
        contact.save(force_insert=True)
    elif contact is not None and request.duplicate_policy == DuplicatePolicy.UPDATE:
        _update_contact(contact, company_id, source_id, batch.pk, record)

    contact_id = contact.pk if contact is not None else None
    existing_lead = _find_lead(request.workspace_id, company_id, contact_id)
    if existing_lead is not None:
        if request.duplicate_policy == DuplicatePolicy.SKIP:
            return "duplicate", None, ("lead",)
        existing_lead.data_source_id = source_id
        existing_lead.import_batch_id = batch.pk
        existing_lead.save()
        return "updated", None, ()

    Lead.objects.create(
        workspace_id=request.workspace_id,
        company_id=company_id,
        contact_id=contact_id,
        data_source_id=source_id,
        import_batch_id=batch.pk,
    )
    return "accepted", None, ()


def _find_company(
    workspace_id: UUID,
    source_id: UUID,
    record: NormalizedRecord,
) -> tuple[Company | None, RowIssue | None]:
    candidates: list[Company] = []
    if record.company_reference is not None:
        company = Company.objects.filter(
            workspace_id=workspace_id,
            pk=record.company_reference,
        ).first()
        if company is None:
            return None, RowIssue(
                "company_not_found",
                "Referenced company was not found in this workspace.",
                ("company.id",),
            )
        candidates.append(company)

    if record.company_source_record_id:
        company = Company.objects.filter(
            workspace_id=workspace_id,
            source_data_source_id=source_id,
            source_record_id=record.company_source_record_id,
        ).first()
        if company is not None:
            candidates.append(company)

    domain = record.company_fields.get("domain")
    if domain:
        company = (
            Company.objects.annotate(_normalized_domain=Lower("domain"))
            .filter(
                workspace_id=workspace_id,
                _normalized_domain=str(domain).lower(),
            )
            .first()
        )
        if company is not None:
            candidates.append(company)
    return _one_match(candidates, "company_identity_conflict", "company")


def _find_contact(
    workspace_id: UUID,
    source_id: UUID,
    record: NormalizedRecord,
) -> tuple[Contact | None, RowIssue | None]:
    candidates: list[Contact] = []
    if record.contact_source_record_id:
        contact = Contact.objects.filter(
            workspace_id=workspace_id,
            source_data_source_id=source_id,
            source_record_id=record.contact_source_record_id,
        ).first()
        if contact is not None:
            candidates.append(contact)

    email = record.contact_fields.get("business_email")
    if email:
        contact = (
            Contact.objects.annotate(_normalized_email=Lower("business_email"))
            .filter(
                workspace_id=workspace_id,
                _normalized_email=str(email).lower(),
            )
            .first()
        )
        if contact is not None:
            candidates.append(contact)
    return _one_match(candidates, "contact_identity_conflict", "contact")


def _one_match(
    candidates: list[Company] | list[Contact],
    code: str,
    label: str,
) -> tuple[Company | Contact | None, RowIssue | None]:
    unique = {candidate.pk: candidate for candidate in candidates}
    if len(unique) > 1:
        return None, RowIssue(
            code,
            f"Provided {label} identifiers match different records.",
            (label,),
        )
    return (next(iter(unique.values())) if unique else None), None


def _find_lead(
    workspace_id: UUID,
    company_id: UUID | None,
    contact_id: UUID | None,
) -> Lead | None:
    statement = Lead.objects.filter(workspace_id=workspace_id)
    if contact_id is not None:
        statement = statement.filter(contact_id=contact_id)
    elif company_id is not None:
        statement = statement.filter(company_id=company_id, contact_id__isnull=True)
    else:
        return None
    return statement.first()


def _has_company_attributes(record: NormalizedRecord) -> bool:
    return any(
        key != "source_record_id" and value is not None
        for key, value in record.company_fields.items()
    )


def _new_company(
    workspace_id: UUID,
    source_id: UUID,
    batch_id: UUID,
    record: NormalizedRecord,
) -> Company:
    values = {
        key: value for key, value in record.company_fields.items() if key != "source_record_id"
    }
    return Company(
        workspace_id=workspace_id,
        **values,
        source_data_source_id=source_id,
        source_import_batch_id=batch_id,
        source_record_id=record.company_source_record_id,
        source_values=record.company_source_values,
    )


def _new_contact(
    workspace_id: UUID,
    company_id: UUID | None,
    source_id: UUID,
    batch_id: UUID,
    record: NormalizedRecord,
) -> Contact:
    values = {
        key: value for key, value in record.contact_fields.items() if key != "source_record_id"
    }
    return Contact(
        workspace_id=workspace_id,
        company_id=company_id,
        **values,
        source_data_source_id=source_id,
        source_import_batch_id=batch_id,
        source_record_id=record.contact_source_record_id,
        source_values=record.contact_source_values,
    )


def _update_company(
    company: Company,
    source_id: UUID,
    batch_id: UUID,
    record: NormalizedRecord,
) -> None:
    for name, value in record.company_fields.items():
        if name != "source_record_id" and value is not None:
            setattr(company, name, value)
    if record.company_source_record_id is not None:
        company.source_record_id = record.company_source_record_id
    if record.company_fields or record.company_source_record_id:
        company.source_data_source_id = source_id
        company.source_import_batch_id = batch_id
        company.source_values = record.company_source_values
        company.save()


def _update_contact(
    contact: Contact,
    company_id: UUID | None,
    source_id: UUID,
    batch_id: UUID,
    record: NormalizedRecord,
) -> None:
    for name, value in record.contact_fields.items():
        if name != "source_record_id" and value is not None:
            setattr(contact, name, value)
    if company_id is not None and contact.company_id is None:
        contact.company_id = company_id
    if record.contact_source_record_id is not None:
        contact.source_record_id = record.contact_source_record_id
    if record.contact_fields or record.contact_source_record_id:
        contact.source_data_source_id = source_id
        contact.source_import_batch_id = batch_id
        contact.source_values = record.contact_source_values
        contact.save()


def _record_issue(
    batch: ImportBatch,
    row_number: int,
    issue: RowIssue,
    *,
    count: bool = True,
) -> None:
    if count:
        batch.rejected_records += 1
    batch.row_results.append(_issue_result(row_number, issue.code, issue.message, issue.fields))


def _issue_result(
    row_number: int,
    code: str,
    message: str,
    fields: tuple[str, ...] = (),
    status: str = "rejected",
) -> dict[str, object]:
    return {
        "row_number": row_number,
        "status": status,
        "code": code,
        "message": message,
        "fields": list(fields),
    }
