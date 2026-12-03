from django.db import migrations

from apps.postgresql import PostgreSQLRunSQL


class Migration(migrations.Migration):
    dependencies = [("ingestion", "0001_initial")]

    operations = [
        PostgreSQLRunSQL(
            [
                # Sources and batches are owned by one workspace.
                "ALTER TABLE data_sources ADD CONSTRAINT data_sources_workspace_id_fkey "
                "FOREIGN KEY (workspace_id) REFERENCES workspaces (id) ON DELETE CASCADE",
                "ALTER TABLE import_batches ADD CONSTRAINT import_batches_workspace_id_fkey "
                "FOREIGN KEY (workspace_id) REFERENCES workspaces (id) ON DELETE CASCADE",
                # A batch may only reference a source from its own workspace.
                "ALTER TABLE import_batches ADD CONSTRAINT fk_import_batches_workspace_source "
                "FOREIGN KEY (workspace_id, data_source_id) "
                "REFERENCES data_sources (workspace_id, id)",
            ],
            [
                "ALTER TABLE import_batches DROP CONSTRAINT fk_import_batches_workspace_source",
                "ALTER TABLE import_batches DROP CONSTRAINT import_batches_workspace_id_fkey",
                "ALTER TABLE data_sources DROP CONSTRAINT data_sources_workspace_id_fkey",
            ],
        )
    ]
