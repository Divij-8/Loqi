from django.db import migrations

from apps.postgresql import PostgreSQLRunSQL


class Migration(migrations.Migration):
    dependencies = [("workspaces", "0001_initial")]

    operations = [
        PostgreSQLRunSQL(
            [
                'DROP INDEX IF EXISTS "api_keys_id_c346f6f9_like"',
            ],
            [
                'CREATE INDEX "api_keys_id_c346f6f9_like" '
                'ON "api_keys" ("id" varchar_pattern_ops)',
            ],
        ),
        PostgreSQLRunSQL(
            [
                # API keys must be deleted with their owning workspace.
                "ALTER TABLE api_keys ADD CONSTRAINT api_keys_workspace_id_fkey "
                "FOREIGN KEY (workspace_id) REFERENCES workspaces (id) ON DELETE CASCADE"
            ],
            [
                "ALTER TABLE api_keys DROP CONSTRAINT api_keys_workspace_id_fkey",
            ],
        )
    ]
