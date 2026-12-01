from django.db import migrations, models

import warehouse.model.db.user
from warehouse.db.flyway import sql_migration


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        sql_migration(
            "V1.1__create_users_table.sql",
            state_operations=[
                migrations.CreateModel(
                    name="User",
                    fields=[
                        ("id", models.CharField(default=warehouse.model.db.user.new_id, max_length=36, primary_key=True, serialize=False)),
                        ("username", models.CharField(max_length=150, unique=True)),
                        ("password_hash", models.CharField(max_length=255)),
                        ("role", models.CharField(choices=[("ADMIN", "Admin"), ("AUDITOR", "Auditor"), ("TECHNICIAN", "Technician")], max_length=20)),
                        ("status", models.CharField(choices=[("ACTIVE", "Active"), ("BLOCKED", "Blocked")], max_length=20)),
                    ],
                    options={"db_table": "users", "managed": False},
                ),
            ],
        ),
    ]
