"""
Creates or updates the demo admin, auditor and technician from the EVAL_* environment variables,
then adds sample pallets with 7 days of load/unload history. Safe to re-run: it resets the same three
accounts, never touches other users, and adds the sample pallets only once.
"""

import os
import re
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from warehouse.model.constants.user_constants import AccountStatus, Role
from warehouse.model.constants.warehouse_constants import PalletStatus
from warehouse.model.db.pallet import Pallet
from warehouse.model.db.user import User
from warehouse.model.request.user_requests import USERNAME_PATTERN, USERNAME_RULE
from warehouse.security import password_encoder, token_service

DEMO_ACCOUNTS = [
    (Role.ADMIN, "EVAL_ADMIN_USERNAME", "EVAL_ADMIN_PASSWORD"),
    (Role.AUDITOR, "EVAL_AUDITOR_USERNAME", "EVAL_AUDITOR_PASSWORD"),
    (Role.TECHNICIAN, "EVAL_TECHNICIAN_USERNAME", "EVAL_TECHNICIAN_PASSWORD"),
]

SAMPLE_PREFIX = "DEMO-"

# (pallet number, barcode, product, quantity, location, loaded, unloaded or None).
# Times are (days ago, hour) in warehouse time. End-of-day occupancy over the 7 days: 5, 8, 11, 8, 10, 12, 9.
SAMPLE_PALLETS = [
    ("DEMO-0001", "8901234500011", "Basmati rice 25 kg bags", 40, "B1", (6, 9), None),
    ("DEMO-0002", "8901234500028", "Sunflower oil 15 L tins", 60, "C1", (6, 14), None),
    ("DEMO-0003", "8901234500035", "Wheat flour 10 kg bags", 80, "D2", (5, 11), None),
    ("DEMO-0004", "8901234500042", "Toor dal 30 kg sacks", 35, "B3", (4, 10), None),
    ("DEMO-0005", "8901234500059", "Sugar 50 kg sacks", 24, "E1", (3, 9), None),
    ("DEMO-0006", "8901234500066", "Tea 1 kg cartons", 120, "C4", (2, 10), None),
    ("DEMO-0007", "8901234500073", "Salt 1 kg packs", 200, "A3", (2, 15), None),
    ("DEMO-0008", "8901234500080", "Ghee 1 L jars", 96, "D5", (1, 11), None),
    ("DEMO-0009", "8901234500097", "Detergent 5 kg bags", 48, "E3", (0, 12), None),
    ("DEMO-0010", "8901234500103", "Chickpeas 25 kg sacks", 30, "B2", (6, 10), (3, 9)),
    ("DEMO-0011", "8901234500110", "Rice bran oil 5 L cans", 72, "C2", (6, 11), (3, 11)),
    ("DEMO-0012", "8901234500127", "Poha 20 kg bags", 45, "A2", (6, 16), (3, 14)),
    ("DEMO-0013", "8901234500134", "Jaggery 10 kg blocks", 50, "E5", (5, 9), (3, 15)),
    ("DEMO-0014", "8901234500141", "Coffee 500 g packs", 150, "D1", (5, 15), (3, 16)),
    ("DEMO-0015", "8901234500158", "Moong dal 30 kg sacks", 35, "E2", (4, 9), (3, 17)),
    ("DEMO-0016", "8901234500165", "Mustard oil 15 L tins", 60, "C3", (4, 14), (2, 11)),
    ("DEMO-0017", "8901234500172", "Semolina 10 kg bags", 70, "D3", (3, 10), (1, 10)),
    ("DEMO-0018", "8901234500189", "Turmeric 1 kg packs", 150, "A4", (3, 13), (0, 6)),
    ("DEMO-0019", "8901234500196", "Biscuits cartons", 90, "B4", (2, 12), (0, 8)),
    ("DEMO-0020", "8901234500202", "Soap 100 g cartons", 110, "D4", (1, 9), (0, 10)),
    ("DEMO-0021", "8901234500219", "Noodles cartons", 100, "A5", (1, 14), (0, 14)),
]


class Command(BaseCommand):
    help = "Create or update the demo accounts from EVAL_* variables and add sample warehouse history."

    @transaction.atomic
    def handle(self, *args, **options):
        missing = [var for _, *names in DEMO_ACCOUNTS for var in names if not os.environ.get(var, "").strip()]
        if missing:
            raise CommandError("Set these environment variables before seeding: " + ", ".join(missing))

        usernames = [os.environ[username_var].strip() for _, username_var, _ in DEMO_ACCOUNTS]
        for (_, username_var, _), username in zip(DEMO_ACCOUNTS, usernames, strict=True):
            if not re.match(USERNAME_PATTERN, username):
                raise CommandError(f"{username_var}: use {USERNAME_RULE}.")
        # Usernames are unique ignoring case, as in the users table
        if len({username.lower() for username in usernames}) != len(usernames):
            raise CommandError("The three EVAL_*_USERNAME values must be different (ignoring case).")

        for _, _, password_var in DEMO_ACCOUNTS:
            violations = password_encoder.policy_violations(os.environ[password_var])
            if violations:
                raise CommandError(f"{password_var}: {' '.join(violations)}")

        demo_users = {}
        for (role, _, password_var), username in zip(DEMO_ACCOUNTS, usernames, strict=True):
            password = os.environ[password_var]
            user = User.objects.select_for_update().filter(username__iexact=username).first()
            if user is None:
                user = User.objects.create(
                    username=username, password_hash=password_encoder.encode(password), role=role,
                    status=AccountStatus.ACTIVE,
                )
                self.stdout.write(f"Created {role} account '{username}'.")
            else:
                self._restore(user, password, role)
            demo_users[role] = user

        self._seed_sample_pallets(demo_users[Role.TECHNICIAN])

    def _restore(self, user: User, password: str, role: str) -> None:
        password_changed = not password_encoder.matches(password, user.password_hash)
        if not password_changed and user.role == role and user.status == AccountStatus.ACTIVE:
            self.stdout.write(f"{role} account '{user.username}' already up to date.")
            return
        if password_changed:
            user.password_hash = password_encoder.encode(password)
        user.role = role
        user.status = AccountStatus.ACTIVE
        user.version += 1  # Screens showing the old account state are now out of date
        user.save(update_fields=["password_hash", "role", "status", "version"])
        if password_changed:
            # Sessions opened with the old password end, as with a reset through the API
            token_service.revoke_all(user)
        self.stdout.write(f"Updated {role} account '{user.username}'.")

    def _seed_sample_pallets(self, technician: User) -> None:
        if Pallet.objects.filter(pallet_number__startswith=SAMPLE_PREFIX).exists():
            self.stdout.write("Sample pallets already present; left unchanged.")
            return

        occupied = set(Pallet.objects.filter(status=PalletStatus.IN_STOCK).values_list("location_id", flat=True))
        added = 0
        for number, barcode, product, quantity, location, loaded, unloaded in SAMPLE_PALLETS:
            if unloaded is None and location in occupied:
                continue
            Pallet.objects.create(
                pallet_number=number, barcode=barcode, product_name=product, quantity=quantity,
                location_id=location, loaded_at=_sample_time(*loaded), loaded_by=technician,
                status=PalletStatus.IN_STOCK if unloaded is None else PalletStatus.UNLOADED,
                unloaded_at=_sample_time(*unloaded) if unloaded else None,
                unloaded_by=technician if unloaded else None,
            )
            added += 1
        self.stdout.write(f"Added {added} sample pallets with 7 days of history.")


def _sample_time(days_ago: int, hour: int) -> datetime:
    """Sample times are anchored to the day the seed runs, so the chart has the same shape on every setup."""
    if days_ago == 0:
        # Today's events are placed within the part of today that has already passed
        start = timezone.make_aware(datetime.combine(timezone.localdate(), time.min))
        return start + (timezone.now() - start) * hour / 24
    day = timezone.localdate() - timedelta(days=days_ago)
    return timezone.make_aware(datetime.combine(day, time(hour)))
