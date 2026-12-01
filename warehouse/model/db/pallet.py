from django.db import models

from warehouse.model.constants.warehouse_constants import PalletStatus
from warehouse.model.db.location import Location
from warehouse.model.db.user import User, new_id


class Pallet(models.Model):
    id = models.CharField(primary_key=True, max_length=36, default=new_id)
    pallet_number = models.CharField(max_length=30)
    barcode = models.CharField(max_length=64)
    product_name = models.CharField(max_length=200)
    quantity = models.IntegerField()
    location = models.ForeignKey(Location, on_delete=models.PROTECT, db_column="location_code")
    status = models.CharField(max_length=20, choices=PalletStatus.choices)
    loaded_at = models.DateTimeField()
    loaded_by = models.ForeignKey(User, on_delete=models.PROTECT, db_column="loaded_by", related_name="+")
    unloaded_at = models.DateTimeField(null=True)
    unloaded_by = models.ForeignKey(
        User, on_delete=models.PROTECT, db_column="unloaded_by", null=True, related_name="+"
    )

    class Meta:
        managed = False
        db_table = "pallets"
