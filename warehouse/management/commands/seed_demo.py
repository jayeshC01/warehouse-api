"""
Creates or updates the demo admin, auditor and technician from the EVAL_* environment variables,
then adds sample pallets with 7 days of load/unload history. Safe to re-run: it resets the same three
accounts, never touches other users, and adds the sample pallets only once.
"""

import os
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from warehouse.model.constants.user_constants import AccountStatus, Role
from warehouse.model.constants.warehouse_constants import PalletStatus
from warehouse.model.db.pallet import Pallet
from warehouse.model.db.user import User
from warehouse.security import password_encoder

DEMO_ACCOUNTS = [
    (Role.ADMIN, "EVAL_ADMIN_USERNAME", "EVAL_ADMIN_PASSWORD"),
    (Role.AUDITOR, "EVAL_AUDITOR_USERNAME", "EVAL_AUDITOR_PASSWORD"),
    (Role.TECHNICIAN, "EVAL_TECHNICIAN_USERNAME", "EVAL_TECHNICIAN_PASSWORD"),
]

SAMPLE_PREFIX = "DEMO-"

# (pallet number, barcode, product, quantity, location, loaded hours ago, unloaded hours ago or None)
SAMPLE_PALLETS = [
    ("DEMO-0001", "8901234500011", "Basmati rice 25 kg bags", 40, "B1", 150, None),
    ("DEMO-0002", "8901234500028", "Sunflower oil 15 L tins", 60, "C1", 146, None),
    ("DEMO-0003", "8901234500035", "Wheat flour 10 kg bags", 80, "D2", 122, None),
    ("DEMO-0004", "8901234500042", "Toor dal 30 kg sacks", 35, "B3", 98, None),
    ("DEMO-0005", "8901234500059", "Sugar 50 kg sacks", 24, "E1", 94, None),
    ("DEMO-0006", "8901234500066", "Tea 1 kg cartons", 120, "C4", 74, None),
    ("DEMO-0007", "8901234500073", "Salt 1 kg packs", 200, "A3", 50, None),
    ("DEMO-0008", "8901234500080", "Ghee 1 L jars", 96, "D5", 26, None),
    ("DEMO-0009", "8901234500097", "Detergent 5 kg bags", 48, "E3", 3, None),
    ("DEMO-0010", "8901234500103", "Chickpeas 25 kg sacks", 30, "B2", 155, 100),
    ("DEMO-0011", "8901234500110", "Rice bran oil 5 L cans", 72, "C2", 148, 52),
    ("DEMO-0012", "8901234500127", "Poha 20 kg bags", 45, "A2", 125, 76),
    ("DEMO-0013", "8901234500134", "Jaggery 10 kg blocks", 50, "E5", 120, 28),
    ("DEMO-0014", "8901234500141", "Coffee 500 g packs", 150, "D1", 75, 2),
]


class Command(BaseCommand):
    help = "Create or update the demo accounts from EVAL_* variables and add sample warehouse history."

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

        demo_users = {}
        for (role, _, password_var), username in zip(DEMO_ACCOUNTS, usernames):
            password = os.environ[password_var]
            user = User.objects.filter(username__iexact=username).first()
            created = user is None
            user = user or User(username=username)
            user.password_hash = password_encoder.encode(password)
            user.role = role
            user.status = AccountStatus.ACTIVE
            user.save()
            demo_users[role] = user
            self.stdout.write(f"{'Created' if created else 'Updated'} {role} account '{username}'.")

        self._seed_sample_pallets(demo_users[Role.TECHNICIAN])

    def _seed_sample_pallets(self, technician: User) -> None:
        if Pallet.objects.filter(pallet_number__startswith=SAMPLE_PREFIX).exists():
            self.stdout.write("Sample pallets already present; left unchanged.")
            return

        # Times are relative to when the seed runs, so the 7-day chart always has data
        now = timezone.now()
        occupied = set(Pallet.objects.filter(status=PalletStatus.IN_STOCK).values_list("location_id", flat=True))
        added = 0
        for number, barcode, product, quantity, location, loaded_ago, unloaded_ago in SAMPLE_PALLETS:
            if unloaded_ago is None and location in occupied:
                continue
            Pallet.objects.create(
                pallet_number=number, barcode=barcode, product_name=product, quantity=quantity,
                location_id=location, loaded_at=now - timedelta(hours=loaded_ago), loaded_by=technician,
                status=PalletStatus.IN_STOCK if unloaded_ago is None else PalletStatus.UNLOADED,
                unloaded_at=None if unloaded_ago is None else now - timedelta(hours=unloaded_ago),
                unloaded_by=None if unloaded_ago is None else technician,
            )
            added += 1
        self.stdout.write(f"Added {added} sample pallets with 7 days of history.")
