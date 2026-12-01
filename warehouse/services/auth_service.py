from warehouse.model.db.auth_token import AuthToken
from warehouse.model.db.user import User
from warehouse.model.exception.auth_exceptions import (
    AccountBlockedException,
    InvalidCredentialsException,
)
from warehouse.model.response.auth_responses import LoginResponse, UserResponse
from warehouse.security import password_encoder, token_service


def login(username: str, password: str) -> LoginResponse:
    user = User.objects.filter(username=username).first()
    if not password_encoder.matches(password, user.password_hash if user else None):
        raise InvalidCredentialsException()
    if not user.is_active:
        raise AccountBlockedException()

    raw_token, token = token_service.issue(user)
    return LoginResponse(token=raw_token, expiresAt=token.expires_at, user=UserResponse.from_user(user))


def logout(token: AuthToken) -> None:
    token_service.revoke(token)
