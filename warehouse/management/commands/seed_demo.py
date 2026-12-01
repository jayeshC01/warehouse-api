"""
Creates or updates the demo admin, auditor and technician from the EVAL_* environment variables.
Safe to re-run: it resets the same three accounts and never touches other users.
"""

import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from warehouse.model.constants.user_constants import AccountStatus, Role
from warehouse.model.db.user import User
from warehouse.security import password_encoder

DEMO_ACCOUNTS = [
    (Role.ADMIN, "EVAL_ADMIN_USERNAME", "EVAL_ADMIN_PASSWORD"),
    (Role.AUDITOR, "EVAL_AUDITOR_USERNAME", "EVAL_AUDITOR_PASSWORD"),
    (Role.TECHNICIAN, "EVAL_TECHNICIAN_USERNAME", "EVAL_TECHNICIAN_PASSWORD"),
]


class Command(BaseCommand):
    help = "Create or update the demo admin, auditor and technician accounts from EVAL_* variables."

    @transaction.atomic
    def handle(self, *args, **options):
        missing = [var for _, *names in DEMO_ACCOUNTS for var in names if not os.environ.get(var)]
        if missing:
            raise CommandError("Set these environment variables before seeding: " + ", ".join(missing))

        usernames = [os.environ[username_var].strip() for _, username_var, _ in DEMO_ACCOUNTS]
        if len(set(usernames)) != len(usernames):
            raise CommandError("The three EVAL_*_USERNAME values must be different.")

        for _, _, password_var in DEMO_ACCOUNTS:
            violations = password_encoder.policy_violations(os.environ[password_var])
            if violations:
                raise CommandError(f"{password_var}: {' '.join(violations)}")

        for (role, _, password_var), username in zip(DEMO_ACCOUNTS, usernames):
            password = os.environ[password_var]
            user = User.objects.filter(username__iexact=username).first()
            created = user is None
            user = user or User(username=username)
            user.password_hash = password_encoder.encode(password)
            user.role = role
            user.status = AccountStatus.ACTIVE
            user.save()
            self.stdout.write(f"{'Created' if created else 'Updated'} {role} account '{username}'.")
