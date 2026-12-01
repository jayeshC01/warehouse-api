from django.db import migrations, models

from warehouse.db.flyway import sql_migration


class Migration(migrations.Migration):
    dependencies = [("warehouse", "0006_v1_6_create_idempotency_keys_table")]

    operations = [
        sql_migration(
            "V2__add_version_to_users.sql",
            state_operations=[
                migrations.AddField(model_name="user", name="version", field=models.BigIntegerField(default=0)),
            ],
        ),
    ]
