"""
Daily maintenance. Runs in a background thread of each server process (started from config/wsgi.py)
unless IN_PROCESS_SCHEDULER=false, in which case the host's cron runs `manage.py daily_cleanup`.
The jobs are idempotent, so several processes running them is harmless.
"""

import logging
import threading
import time

from django.conf import settings
from django.db import close_old_connections

from warehouse.security import login_attempt_guard, token_service
from warehouse.services import idempotency_service

logger = logging.getLogger(__name__)

DAY_SECONDS = 24 * 60 * 60
_started = False


def daily_cleanup() -> None:
    logger.info("Purged %d expired login tokens", token_service.purge_expired())
    logger.info("Purged %d idempotency keys older than 24 hours", idempotency_service.purge_old())
    logger.info("Purged %d old failed-login records", login_attempt_guard.purge_old())


def _run_daily(job) -> None:
    while True:
        try:
            job()
        except Exception:
            logger.exception("Scheduled job %s failed", job.__name__)
        finally:
            close_old_connections()
        time.sleep(DAY_SECONDS)


def start() -> None:
    global _started
    if _started or not settings.IN_PROCESS_SCHEDULER:
        return
    _started = True
    threading.Thread(target=_run_daily, args=(daily_cleanup,), name="daily-cleanup", daemon=True).start()
