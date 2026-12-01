from django.db import IntegrityError, transaction

from warehouse.model.constants.user_constants import AccountStatus, Role
from warehouse.model.db.user import User
from warehouse.model.exception.user_exceptions import (
    AdminAccountProtectedException,
    UserChangedException,
    UsernameTakenException,
    UserNotFoundException,
)
from warehouse.model.response.auth_responses import UserResponse
from warehouse.model.response.page_response import PageResponse
from warehouse.security import password_encoder, token_service


def list_users(page: int, size: int) -> PageResponse:
    return PageResponse.of(User.objects.order_by("username", "id"), page, size, UserResponse.from_user)


def create_user(username: str, password: str, role: str) -> UserResponse:
    # Uniqueness (ignoring case) is enforced by the uk_users_username_lower index
    try:
        with transaction.atomic():
            user = User.objects.create(
                username=username, password_hash=password_encoder.encode(password), role=role,
                status=AccountStatus.ACTIVE,
            )
    except IntegrityError:
        raise UsernameTakenException() from None
    return UserResponse.from_user(user)


@transaction.atomic
def change_role(user_id: str, version: int, role: str) -> UserResponse:
    user = _managed_user(user_id, version)
    user.role = role
    _save(user, "role")
    return UserResponse.from_user(user)


@transaction.atomic
def reset_password(user_id: str, version: int, password: str) -> UserResponse:
    user = _managed_user(user_id, version)
    user.password_hash = password_encoder.encode(password)
    _save(user, "password_hash")
    token_service.revoke_all(user)
    return UserResponse.from_user(user)


@transaction.atomic
def block(user_id: str, version: int) -> UserResponse:
    user = _managed_user(user_id, version)
    user.status = AccountStatus.BLOCKED
    _save(user, "status")
    token_service.revoke_all(user)
    return UserResponse.from_user(user)


@transaction.atomic
def unblock(user_id: str, version: int) -> UserResponse:
    user = _managed_user(user_id, version)
    user.status = AccountStatus.ACTIVE
    _save(user, "status")
    return UserResponse.from_user(user)


def _managed_user(user_id: str, version: int) -> User:
    # Pessimistic lock: changes to the same user (and that user's logins) run one at a time.
    # Optimistic check: the admin must have seen the current version, or their screen is out of date.
    # Admin accounts come from seed_demo and can't be changed through the API.
    user = User.objects.select_for_update().filter(pk=user_id).first()
    if user is None:
        raise UserNotFoundException()
    if user.role == Role.ADMIN:
        raise AdminAccountProtectedException()
    if user.version != version:
        raise UserChangedException()
    return user


def _save(user: User, field: str) -> None:
    user.version += 1
    user.save(update_fields=[field, "version"])
