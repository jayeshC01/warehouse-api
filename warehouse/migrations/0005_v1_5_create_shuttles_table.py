from django.db import migrations, models

from warehouse.db.flyway import sql_migration


class Migration(migrations.Migration):
    dependencies = [("warehouse", "0004_v1_4_create_pallets_table")]

    operations = [
        sql_migration(
            "V1.5__create_shuttles_table.sql",
            state_operations=[
                migrations.CreateModel(
                    name="Shuttle",
                    fields=[
                        ("id", models.CharField(max_length=20, primary_key=True, serialize=False)),
                        ("status", models.CharField(
                            choices=[("IDLE", "Idle"), ("BUSY", "Busy"), ("CHARGING", "Charging"), ("OFFLINE", "Offline")],
                            max_length=20,
                        )),
                        ("battery_percent", models.IntegerField()),
                    ],
                    options={"db_table": "shuttles", "managed": False},
                ),
            ],
        ),
    ]
