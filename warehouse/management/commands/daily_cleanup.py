from django.core.management.base import BaseCommand

from warehouse.config import scheduler


class Command(BaseCommand):
    help = "Delete expired tokens, old idempotency keys and old failed-login records. Run daily by cron or the server."

    def handle(self, *args, **options):
        scheduler.daily_cleanup()
        self.stdout.write("Daily cleanup done.")
