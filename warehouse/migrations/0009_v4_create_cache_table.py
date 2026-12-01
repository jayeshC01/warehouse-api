from django.db import migrations

from warehouse.db.flyway import sql_migration


class Migration(migrations.Migration):
    dependencies = [("warehouse", "0008_v3_create_login_attempts_table")]

    # Used by Django's database cache, not by a model
    operations = [sql_migration("V4__create_cache_table.sql")]
