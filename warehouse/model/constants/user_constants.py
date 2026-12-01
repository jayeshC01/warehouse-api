from django.db import models


class Role(models.TextChoices):
    ADMIN = "ADMIN"
    AUDITOR = "AUDITOR"
    TECHNICIAN = "TECHNICIAN"


class AccountStatus(models.TextChoices):
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"
