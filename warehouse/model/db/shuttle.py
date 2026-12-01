from django.db import models

from warehouse.model.constants.warehouse_constants import ShuttleStatus


class Shuttle(models.Model):
    id = models.CharField(primary_key=True, max_length=20)
    status = models.CharField(max_length=20, choices=ShuttleStatus.choices)
    battery_percent = models.IntegerField()

    class Meta:
        managed = False
        db_table = "shuttles"
