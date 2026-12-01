"""
Locks login for a username from a client IP for 60 seconds after 3 failed attempts. Keyed by
username and IP so an attacker can't lock a user out from everywhere; a successful login resets the
count. Counters live in Django's cache.
"""

import time

from django.core.cache import cache
from rest_framework.throttling import BaseThrottle

from warehouse.model.exception.auth_exceptions import LoginLockedException

MAX_FAILED_ATTEMPTS = 3
LOCKOUT_SECONDS = 60
FAILURE_WINDOW_SECONDS = 15 * 60


def client_ip(request) -> str:
    # Honours REST_FRAMEWORK["NUM_PROXIES"], so a client-sent X-Forwarded-For isn't trusted
    return BaseThrottle().get_ident(request)


def _keys(username: str, ip: str) -> tuple[str, str]:
    subject = f"{username.lower()}|{ip}"
    return f"login-failures:{subject}", f"login-locked-until:{subject}"


def ensure_not_locked(username: str, ip: str) -> None:
    _, lock_key = _keys(username, ip)
    locked_until = cache.get(lock_key)
    if locked_until and locked_until > time.time():
        raise LoginLockedException(retry_after=int(locked_until - time.time()) + 1)


def record_failure(username: str, ip: str) -> bool:
    """Counts a failed attempt; returns True when this attempt triggered the lockout."""
    failures_key, lock_key = _keys(username, ip)
    cache.add(failures_key, 0, FAILURE_WINDOW_SECONDS)
    if cache.incr(failures_key) < MAX_FAILED_ATTEMPTS:
        return False
    cache.set(lock_key, time.time() + LOCKOUT_SECONDS, LOCKOUT_SECONDS)
    cache.delete(failures_key)
    return True


def reset(username: str, ip: str) -> None:
    cache.delete_many(_keys(username, ip))
