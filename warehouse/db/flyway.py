"""
Applies the versioned SQL files in db/migration, Flyway style. Each file has a migration in
warehouse/migrations that calls sql_migration(), so `manage.py migrate` runs them in order and
records them. V1.x is the initial schema, V2 onwards are changes; an applied file is never edited.
"""

from pathlib import Path

from django.db import migrations

MIGRATION_DIR = Path(__file__).resolve().parent / "migration"


def sql_migration(filename: str, state_operations=()) -> migrations.RunSQL:
    sql = (MIGRATION_DIR / filename).read_text()
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    return migrations.RunSQL(statements, state_operations=list(state_operations))
