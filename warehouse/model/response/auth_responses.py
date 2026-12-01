from dataclasses import dataclass
from datetime import datetime

from warehouse.model.db.user import User


@dataclass
class UserResponse:
    id: str
    username: str
    role: str
    status: str

    @classmethod
    def from_user(cls, user: User) -> "UserResponse":
        return cls(id=user.id, username=user.username, role=user.role, status=user.status)


@dataclass
class LoginResponse:
    token: str
    expiresAt: datetime
    user: UserResponse
