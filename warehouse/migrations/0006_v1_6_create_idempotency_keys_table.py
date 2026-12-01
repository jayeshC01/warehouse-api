import django.db.models.deletion
from django.db import migrations, models

import warehouse.model.db.user
from warehouse.db.flyway import sql_migration


class Migration(migrations.Migration):
    dependencies = [("warehouse", "0005_v1_5_create_shuttles_table")]

    operations = [
        sql_migration(
            "V1.6__create_idempotency_keys_table.sql",
            state_operations=[
                migrations.CreateModel(
                    name="IdempotencyKey",
                    fields=[
                        ("id", models.CharField(
                            default=warehouse.model.db.user.new_id, max_length=36, primary_key=True, serialize=False
                        )),
                        ("user", models.ForeignKey(
                            db_column="user_id", on_delete=django.db.models.deletion.CASCADE, to="warehouse.user"
                        )),
                        ("idempotency_key", models.CharField(max_length=100)),
                        ("request_hash", models.CharField(max_length=64)),
                        ("response_status", models.IntegerField()),
                        ("response_body", models.TextField()),
                        ("created_at", models.DateTimeField()),
                    ],
                    options={"db_table": "idempotency_keys", "managed": False},
                ),
            ],
        ),
    ]
