from django.db import models

from warehouse.model.db.user import User, new_id


class IdempotencyKey(models.Model):
    id = models.CharField(primary_key=True, max_length=36, default=new_id)
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column="user_id")
    idempotency_key = models.CharField(max_length=100)
    request_hash = models.CharField(max_length=64)
    response_status = models.IntegerField()
    response_body = models.TextField()
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "idempotency_keys"
