from django.db import migrations, models

from warehouse.db.flyway import sql_migration


class Migration(migrations.Migration):
    dependencies = [("warehouse", "0001_v1_1_create_users_table")]

    operations = [
        sql_migration(
            "V1.2__create_auth_tokens_table.sql",
            state_operations=[
                migrations.CreateModel(
                    name="AuthToken",
                    fields=[
                        ("token_hash", models.CharField(max_length=64, primary_key=True, serialize=False)),
                        ("expires_at", models.DateTimeField()),
                    ],
                    options={"db_table": "auth_tokens", "managed": False},
                ),
            ],
        ),
    ]
