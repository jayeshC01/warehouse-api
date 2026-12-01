"""
Locks login for a username from a client IP for 60 seconds after 3 failed attempts. Keyed by
username and IP so an attacker can't lock a user out from everywhere; a successful login resets the
count. Counts live in the login_attempts table, so every server process sees the same count and it
survives restarts.
"""

import time
from datetime import datetime, timedelta, timezone

from django.db import transaction
from rest_framework.throttling import BaseThrottle

from warehouse.model.db.login_attempt import LoginAttempt
from warehouse.model.exception.auth_exceptions import LoginLockedException

MAX_FAILED_ATTEMPTS = 3
LOCKOUT = timedelta(seconds=60)
FAILURE_WINDOW = timedelta(minutes=15)


def client_ip(request) -> str:
    # Honours REST_FRAMEWORK["NUM_PROXIES"], so a client-sent X-Forwarded-For isn't trusted
    return BaseThrottle().get_ident(request)


def _key(username: str, ip: str) -> str:
    return f"{username.lower()}|{ip}"


def _now() -> datetime:
    return datetime.fromtimestamp(time.time(), tz=timezone.utc)


def ensure_not_locked(username: str, ip: str) -> None:
    attempt = LoginAttempt.objects.filter(attempt_key=_key(username, ip)).first()
    now = _now()
    if attempt and attempt.locked_until and attempt.locked_until > now:
        raise LoginLockedException(retry_after=int((attempt.locked_until - now).total_seconds()) + 1)


@transaction.atomic
def record_failure(username: str, ip: str) -> bool:
    """Counts a failed attempt; returns True when this attempt triggered the lockout."""
    key, now = _key(username, ip), _now()
    LoginAttempt.objects.get_or_create(attempt_key=key, defaults={"failures": 0, "last_failure_at": now})
    # Row lock so parallel wrong passwords are each counted
    attempt = LoginAttempt.objects.select_for_update().get(attempt_key=key)
    if attempt.last_failure_at < now - FAILURE_WINDOW:
        attempt.failures = 0
    attempt.failures += 1
    attempt.last_failure_at = now
    locked = attempt.failures >= MAX_FAILED_ATTEMPTS
    if locked:
        attempt.failures = 0
        attempt.locked_until = now + LOCKOUT
    attempt.save()
    return locked


def reset(username: str, ip: str) -> None:
    LoginAttempt.objects.filter(attempt_key=_key(username, ip)).delete()


def purge_old() -> int:
    deleted, _ = LoginAttempt.objects.filter(last_failure_at__lt=_now() - FAILURE_WINDOW).delete()
    return deleted
