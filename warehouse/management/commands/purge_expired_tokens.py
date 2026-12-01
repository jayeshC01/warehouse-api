from django.core.management.base import BaseCommand

from warehouse.security import token_service


class Command(BaseCommand):
    help = "Delete expired login tokens. Also runs daily inside the server."

    def handle(self, *args, **options):
        self.stdout.write(f"Deleted {token_service.purge_expired()} expired tokens.")
