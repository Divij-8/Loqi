from django.db import migrations

from apps.postgresql import PostgreSQLRunSQL


class Migration(migrations.Migration):
    dependencies = [
        ("scoring", "0001_initial"),
        ("leads", "0001_initial"),
    ]

    operations = [
        PostgreSQLRunSQL(
            [
                # Configuration and rules cascade with their owning workspace.
                "ALTER TABLE scoring_configurations ADD CONSTRAINT "
                "scoring_configurations_workspace_id_fkey "
                "FOREIGN KEY (workspace_id) REFERENCES workspaces (id) ON DELETE CASCADE",
                "ALTER TABLE scoring_rules ADD CONSTRAINT scoring_rules_workspace_id_fkey "
                "FOREIGN KEY (workspace_id) REFERENCES workspaces (id) ON DELETE CASCADE",
                # Score snapshots can only point to leads in the same workspace.
                "ALTER TABLE lead_scores ADD CONSTRAINT fk_lead_scores_workspace_lead "
                "FOREIGN KEY (workspace_id, lead_id) REFERENCES leads (workspace_id, id) "
                "ON DELETE CASCADE",
            ],
            [
                "ALTER TABLE lead_scores DROP CONSTRAINT fk_lead_scores_workspace_lead",
                "ALTER TABLE scoring_rules DROP CONSTRAINT scoring_rules_workspace_id_fkey",
                "ALTER TABLE scoring_configurations DROP CONSTRAINT "
                "scoring_configurations_workspace_id_fkey",
            ],
        )
    ]
