import logging

from django.db import transaction

from warehouse.model.db.auth_token import AuthToken
from warehouse.model.db.user import User
from warehouse.model.exception.auth_exceptions import (
    AccountBlockedException,
    InvalidCredentialsException,
)
from warehouse.model.response.auth_responses import LoginResponse, UserResponse
from warehouse.security import login_attempt_guard, password_encoder, token_service

logger = logging.getLogger(__name__)


@transaction.atomic
def login(username: str, password: str, ip: str) -> LoginResponse:
    login_attempt_guard.ensure_not_locked(username, ip)

    # Row lock: a password reset or block on this user waits until the login has finished
    user = User.objects.select_for_update().filter(username__iexact=username).first()
    if not password_encoder.matches(password, user.password_hash if user else None):
        locked = login_attempt_guard.record_failure(username, ip)
        logger.warning("Failed login for username=%r from ip=%s%s", username, ip, " (now locked)" if locked else "")
        raise InvalidCredentialsException()
    if not user.is_active:
        logger.warning("Blocked user %r tried to log in from ip=%s", user.username, ip)
        raise AccountBlockedException()

    login_attempt_guard.reset(username, ip)
    raw_token, token = token_service.issue(user)
    return LoginResponse(token=raw_token, expiresAt=token.expires_at, user=UserResponse.from_user(user))


def logout(token: AuthToken) -> None:
    token_service.revoke(token)
