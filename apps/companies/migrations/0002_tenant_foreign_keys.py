from django.db import migrations

from apps.postgresql import PostgreSQLRunSQL


class Migration(migrations.Migration):
    dependencies = [
        ("companies", "0001_initial"),
        ("ingestion", "0001_initial"),
    ]

    operations = [
        PostgreSQLRunSQL(
            [
                # Every company belongs to an existing workspace.
                "ALTER TABLE companies ADD CONSTRAINT companies_workspace_id_fkey "
                "FOREIGN KEY (workspace_id) REFERENCES workspaces (id) ON DELETE CASCADE",
                # Company provenance must stay inside its workspace.
                "ALTER TABLE companies ADD CONSTRAINT fk_companies_workspace_source "
                "FOREIGN KEY (workspace_id, source_data_source_id) "
                "REFERENCES data_sources (workspace_id, id)",
                "ALTER TABLE companies ADD CONSTRAINT fk_companies_workspace_import_batch "
                "FOREIGN KEY (workspace_id, source_import_batch_id) "
                "REFERENCES import_batches (workspace_id, id)",
                # When both are set, the import batch must belong to that source.
                "ALTER TABLE companies ADD CONSTRAINT fk_companies_workspace_source_batch "
                "FOREIGN KEY (workspace_id, source_data_source_id, source_import_batch_id) "
                "REFERENCES import_batches (workspace_id, data_source_id, id)",
            ],
            [
                "ALTER TABLE companies DROP CONSTRAINT fk_companies_workspace_source_batch",
                "ALTER TABLE companies DROP CONSTRAINT fk_companies_workspace_import_batch",
                "ALTER TABLE companies DROP CONSTRAINT fk_companies_workspace_source",
                "ALTER TABLE companies DROP CONSTRAINT companies_workspace_id_fkey",
            ],
        )
    ]
