from django.db import migrations

from apps.postgresql import PostgreSQLRunSQL


class Migration(migrations.Migration):
    dependencies = [
        ("custom_fields", "0001_initial"),
        ("companies", "0001_initial"),
        ("contacts", "0001_initial"),
        ("leads", "0001_initial"),
    ]

    operations = [
        PostgreSQLRunSQL(
            [
                # Definitions and values must belong to existing workspaces.
                "ALTER TABLE custom_field_definitions ADD CONSTRAINT "
                "custom_field_definitions_workspace_id_fkey "
                "FOREIGN KEY (workspace_id) REFERENCES workspaces (id) ON DELETE CASCADE",
                # A value's definition and concrete target must share its workspace.
                "ALTER TABLE custom_field_values ADD CONSTRAINT "
                "fk_custom_field_values_workspace_definition "
                "FOREIGN KEY (workspace_id, custom_field_definition_id) "
                "REFERENCES custom_field_definitions (workspace_id, id)",
                "ALTER TABLE custom_field_values ADD CONSTRAINT "
                "fk_custom_field_values_workspace_company "
                "FOREIGN KEY (workspace_id, company_id) REFERENCES companies (workspace_id, id)",
                "ALTER TABLE custom_field_values ADD CONSTRAINT "
                "fk_custom_field_values_workspace_contact "
                "FOREIGN KEY (workspace_id, contact_id) REFERENCES contacts (workspace_id, id)",
                "ALTER TABLE custom_field_values ADD CONSTRAINT "
                "fk_custom_field_values_workspace_lead "
                "FOREIGN KEY (workspace_id, lead_id) REFERENCES leads (workspace_id, id)",
            ],
            [
                "ALTER TABLE custom_field_values DROP CONSTRAINT "
                "fk_custom_field_values_workspace_lead",
                "ALTER TABLE custom_field_values DROP CONSTRAINT "
                "fk_custom_field_values_workspace_contact",
                "ALTER TABLE custom_field_values DROP CONSTRAINT "
                "fk_custom_field_values_workspace_company",
                "ALTER TABLE custom_field_values DROP CONSTRAINT "
                "fk_custom_field_values_workspace_definition",
                "ALTER TABLE custom_field_definitions DROP CONSTRAINT "
                "custom_field_definitions_workspace_id_fkey",
            ],
        )
    ]
