from django.db import models

TRANSFER_POINT = "A1"


class LocationType(models.TextChoices):
    TRANSFER = "TRANSFER"
    STORAGE = "STORAGE"


class PalletStatus(models.TextChoices):
    IN_STOCK = "IN_STOCK"
    UNLOADED = "UNLOADED"


class ShuttleStatus(models.TextChoices):
    IDLE = "IDLE"
    BUSY = "BUSY"
    CHARGING = "CHARGING"
    OFFLINE = "OFFLINE"
