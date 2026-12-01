from django.db import models

from warehouse.model.constants.warehouse_constants import LocationType


class Location(models.Model):
    code = models.CharField(primary_key=True, max_length=2)
    type = models.CharField(max_length=20, choices=LocationType.choices)

    class Meta:
        managed = False
        db_table = "locations"
