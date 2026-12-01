"""
Opaque login tokens. The client gets the raw token once; only its SHA-256 hash is stored, so the
auth_tokens table can't be used to log in.
"""

import hashlib
import secrets

from django.conf import settings
from django.utils import timezone

from warehouse.model.db.auth_token import AuthToken
from warehouse.model.db.user import User


def _hash(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def issue(user: User) -> tuple[str, AuthToken]:
    now = timezone.now()
    raw_token = secrets.token_urlsafe(32)
    token = AuthToken.objects.create(
        token_hash=_hash(raw_token), user=user, expires_at=now + settings.AUTH_TOKEN_LIFETIME
    )
    return raw_token, token


def resolve(raw_token: str) -> AuthToken | None:
    return (
        AuthToken.objects.select_related("user")
        .filter(token_hash=_hash(raw_token), expires_at__gt=timezone.now())
        .first()
    )


def revoke(token: AuthToken) -> None:
    token.delete()


def revoke_all(user: User) -> None:
    AuthToken.objects.filter(user=user).delete()


def purge_expired() -> int:
    deleted, _ = AuthToken.objects.filter(expires_at__lte=timezone.now()).delete()
    return deleted
