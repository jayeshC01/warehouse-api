from django.db import IntegrityError, transaction

from warehouse.model.constants.user_constants import AccountStatus, Role
from warehouse.model.db.user import User
from warehouse.model.exception.user_exceptions import (
    AdminAccountProtectedException,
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
        raise UsernameTakenException()
    return UserResponse.from_user(user)


@transaction.atomic
def change_role(user_id: str, role: str) -> UserResponse:
    user = _managed_user(user_id)
    user.role = role
    user.save(update_fields=["role"])
    return UserResponse.from_user(user)


@transaction.atomic
def reset_password(user_id: str, password: str) -> UserResponse:
    user = _managed_user(user_id)
    user.password_hash = password_encoder.encode(password)
    user.save(update_fields=["password_hash"])
    token_service.revoke_all(user)
    return UserResponse.from_user(user)


@transaction.atomic
def block(user_id: str) -> UserResponse:
    user = _managed_user(user_id)
    user.status = AccountStatus.BLOCKED
    user.save(update_fields=["status"])
    token_service.revoke_all(user)
    return UserResponse.from_user(user)


@transaction.atomic
def unblock(user_id: str) -> UserResponse:
    user = _managed_user(user_id)
    user.status = AccountStatus.ACTIVE
    user.save(update_fields=["status"])
    return UserResponse.from_user(user)


def _managed_user(user_id: str) -> User:
    # Locks the row so changes to the same user (and that user's logins) run one at a time.
    # Admin accounts come from seed_demo and can't be changed through the API.
    user = User.objects.select_for_update().filter(pk=user_id).first()
    if user is None:
        raise UserNotFoundException()
    if user.role == Role.ADMIN:
        raise AdminAccountProtectedException()
    return user
