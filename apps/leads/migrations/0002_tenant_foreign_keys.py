from django.db import migrations

from apps.postgresql import PostgreSQLRunSQL


class Migration(migrations.Migration):
    dependencies = [
        ("leads", "0001_initial"),
        ("companies", "0001_initial"),
        ("contacts", "0001_initial"),
        ("ingestion", "0001_initial"),
    ]

    operations = [
        PostgreSQLRunSQL(
            [
                # Every lead belongs to an existing workspace.
                "ALTER TABLE leads ADD CONSTRAINT leads_workspace_id_fkey "
                "FOREIGN KEY (workspace_id) REFERENCES workspaces (id) ON DELETE CASCADE",
                # Each optional association must be in the lead's workspace.
                "ALTER TABLE leads ADD CONSTRAINT fk_leads_workspace_company "
                "FOREIGN KEY (workspace_id, company_id) "
                "REFERENCES companies (workspace_id, id)",
                "ALTER TABLE leads ADD CONSTRAINT fk_leads_workspace_contact "
                "FOREIGN KEY (workspace_id, contact_id) "
                "REFERENCES contacts (workspace_id, id)",
                "ALTER TABLE leads ADD CONSTRAINT fk_leads_workspace_source "
                "FOREIGN KEY (workspace_id, data_source_id) "
                "REFERENCES data_sources (workspace_id, id)",
                "ALTER TABLE leads ADD CONSTRAINT fk_leads_workspace_import_batch "
                "FOREIGN KEY (workspace_id, import_batch_id) "
                "REFERENCES import_batches (workspace_id, id)",
                # The lead company must be the company associated with its contact.
                "ALTER TABLE leads ADD CONSTRAINT fk_leads_workspace_company_contact "
                "FOREIGN KEY (workspace_id, company_id, contact_id) "
                "REFERENCES contacts (workspace_id, company_id, id)",
                # A lead's import batch must belong to its selected source.
                "ALTER TABLE leads ADD CONSTRAINT fk_leads_workspace_source_batch "
                "FOREIGN KEY (workspace_id, data_source_id, import_batch_id) "
                "REFERENCES import_batches (workspace_id, data_source_id, id)",
            ],
            [
                "ALTER TABLE leads DROP CONSTRAINT fk_leads_workspace_source_batch",
                "ALTER TABLE leads DROP CONSTRAINT fk_leads_workspace_company_contact",
                "ALTER TABLE leads DROP CONSTRAINT fk_leads_workspace_import_batch",
                "ALTER TABLE leads DROP CONSTRAINT fk_leads_workspace_source",
                "ALTER TABLE leads DROP CONSTRAINT fk_leads_workspace_contact",
                "ALTER TABLE leads DROP CONSTRAINT fk_leads_workspace_company",
                "ALTER TABLE leads DROP CONSTRAINT leads_workspace_id_fkey",
            ],
        )
    ]
