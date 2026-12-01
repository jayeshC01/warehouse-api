from rest_framework import serializers

from warehouse.model.constants.user_constants import Role
from warehouse.security import password_encoder

# Admins can be created but not changed later, so a role change only moves between these two
ASSIGNABLE_ROLES = [Role.AUDITOR, Role.TECHNICIAN]
CREATABLE_ROLES = [Role.ADMIN, *ASSIGNABLE_ROLES]
USERNAME_PATTERN = r"^[A-Za-z0-9._-]{3,150}$"
USERNAME_RULE = "3-150 letters, digits, '.', '_' or '-'"


def validate_password(value: str) -> str:
    violations = password_encoder.policy_violations(value)
    if violations:
        raise serializers.ValidationError(" ".join(violations))
    return value


class CreateUserRequest(serializers.Serializer):
    username = serializers.RegexField(
        r"^[A-Za-z0-9._-]+$", min_length=3, max_length=150,
        error_messages={"invalid": "Use letters, digits, '.', '_' or '-' only."},
    )
    password = serializers.CharField(trim_whitespace=False, validators=[validate_password])
    role = serializers.ChoiceField(choices=CREATABLE_ROLES)


class UserUpdateRequest(serializers.Serializer):
    # The version of the user the admin saw; a newer version means someone else changed the user
    version = serializers.IntegerField(min_value=0)


class ChangeRoleRequest(UserUpdateRequest):
    role = serializers.ChoiceField(choices=ASSIGNABLE_ROLES)


class ResetPasswordRequest(UserUpdateRequest):
    password = serializers.CharField(trim_whitespace=False, validators=[validate_password])
