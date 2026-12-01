from django.db import migrations, models

from warehouse.db.flyway import sql_migration


class Migration(migrations.Migration):
    dependencies = [("warehouse", "0007_v2_add_version_to_users")]

    operations = [
        sql_migration(
            "V3__create_login_attempts_table.sql",
            state_operations=[
                migrations.CreateModel(
                    name="LoginAttempt",
                    fields=[
                        ("attempt_key", models.CharField(max_length=200, primary_key=True, serialize=False)),
                        ("failures", models.IntegerField()),
                        ("last_failure_at", models.DateTimeField()),
                        ("locked_until", models.DateTimeField(null=True)),
                    ],
                    options={"db_table": "login_attempts", "managed": False},
                ),
            ],
        ),
    ]
