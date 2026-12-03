from django.db import migrations

from apps.postgresql import PostgreSQLRunSQL


class Migration(migrations.Migration):
    dependencies = [
        ("contacts", "0001_initial"),
        ("companies", "0001_initial"),
        ("ingestion", "0001_initial"),
    ]

    operations = [
        PostgreSQLRunSQL(
            [
                # Every contact belongs to an existing workspace.
                "ALTER TABLE contacts ADD CONSTRAINT contacts_workspace_id_fkey "
                "FOREIGN KEY (workspace_id) REFERENCES workspaces (id) ON DELETE CASCADE",
                # Contact company and provenance associations must be tenant-local.
                "ALTER TABLE contacts ADD CONSTRAINT fk_contacts_workspace_company "
                "FOREIGN KEY (workspace_id, company_id) "
                "REFERENCES companies (workspace_id, id)",
                "ALTER TABLE contacts ADD CONSTRAINT fk_contacts_workspace_source "
                "FOREIGN KEY (workspace_id, source_data_source_id) "
                "REFERENCES data_sources (workspace_id, id)",
                "ALTER TABLE contacts ADD CONSTRAINT fk_contacts_workspace_import_batch "
                "FOREIGN KEY (workspace_id, source_import_batch_id) "
                "REFERENCES import_batches (workspace_id, id)",
                # A contact's import batch must belong to its selected source.
                "ALTER TABLE contacts ADD CONSTRAINT fk_contacts_workspace_source_batch "
                "FOREIGN KEY (workspace_id, source_data_source_id, source_import_batch_id) "
                "REFERENCES import_batches (workspace_id, data_source_id, id)",
            ],
            [
                "ALTER TABLE contacts DROP CONSTRAINT fk_contacts_workspace_source_batch",
                "ALTER TABLE contacts DROP CONSTRAINT fk_contacts_workspace_import_batch",
                "ALTER TABLE contacts DROP CONSTRAINT fk_contacts_workspace_source",
                "ALTER TABLE contacts DROP CONSTRAINT fk_contacts_workspace_company",
                "ALTER TABLE contacts DROP CONSTRAINT contacts_workspace_id_fkey",
            ],
        )
    ]
