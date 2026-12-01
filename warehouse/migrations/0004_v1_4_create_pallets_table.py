import django.db.models.deletion
from django.db import migrations, models

import warehouse.model.db.user
from warehouse.db.flyway import sql_migration


class Migration(migrations.Migration):
    dependencies = [("warehouse", "0003_v1_3_create_locations_table")]

    operations = [
        sql_migration(
            "V1.4__create_pallets_table.sql",
            state_operations=[
                migrations.CreateModel(
                    name="Pallet",
                    fields=[
                        ("id", models.CharField(
                            default=warehouse.model.db.user.new_id, max_length=36, primary_key=True, serialize=False
                        )),
                        ("pallet_number", models.CharField(max_length=30)),
                        ("barcode", models.CharField(max_length=64)),
                        ("product_name", models.CharField(max_length=200)),
                        ("quantity", models.IntegerField()),
                        ("location", models.ForeignKey(
                            db_column="location_code", on_delete=django.db.models.deletion.PROTECT,
                            to="warehouse.location",
                        )),
                        ("status", models.CharField(
                            choices=[("IN_STOCK", "In Stock"), ("UNLOADED", "Unloaded")], max_length=20
                        )),
                        ("loaded_at", models.DateTimeField()),
                        ("loaded_by", models.ForeignKey(
                            db_column="loaded_by", on_delete=django.db.models.deletion.PROTECT, related_name="+",
                            to="warehouse.user",
                        )),
                        ("unloaded_at", models.DateTimeField(null=True)),
                        ("unloaded_by", models.ForeignKey(
                            db_column="unloaded_by", null=True, on_delete=django.db.models.deletion.PROTECT,
                            related_name="+", to="warehouse.user",
                        )),
                    ],
                    options={"db_table": "pallets", "managed": False},
                ),
            ],
        ),
    ]
