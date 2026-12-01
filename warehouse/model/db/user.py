import uuid

from django.db import models

from warehouse.model.constants.user_constants import AccountStatus, Role


def new_id() -> str:
    return str(uuid.uuid4())


class User(models.Model):
    id = models.CharField(primary_key=True, max_length=36, default=new_id)
    username = models.CharField(max_length=150, unique=True)
    password_hash = models.CharField(max_length=255)
    role = models.CharField(max_length=20, choices=Role.choices)
    status = models.CharField(max_length=20, choices=AccountStatus.choices)
    # Optimistic lock: incremented on every change, compared with the version the client saw
    version = models.BigIntegerField(default=0)

    class Meta:
        managed = False
        db_table = "users"

    # Read by DRF's IsAuthenticated once the user is in request.user
    is_authenticated = True

    @property
    def is_active(self) -> bool:
        return self.status == AccountStatus.ACTIVE
