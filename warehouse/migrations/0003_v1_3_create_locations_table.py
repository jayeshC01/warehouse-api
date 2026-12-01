from django.db import migrations, models

from warehouse.db.flyway import sql_migration


class Migration(migrations.Migration):
    dependencies = [("warehouse", "0002_v1_2_create_auth_tokens_table")]

    operations = [
        sql_migration(
            "V1.3__create_locations_table.sql",
            state_operations=[
                migrations.CreateModel(
                    name="Location",
                    fields=[
                        ("code", models.CharField(max_length=2, primary_key=True, serialize=False)),
                        ("type", models.CharField(choices=[("TRANSFER", "Transfer"), ("STORAGE", "Storage")], max_length=20)),
                    ],
                    options={"db_table": "locations", "managed": False},
                ),
            ],
        ),
    ]
