from django.db import models

from warehouse.model.db.user import User


class AuthToken(models.Model):
    token_hash = models.CharField(primary_key=True, max_length=64)
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column="user_id")
    expires_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "auth_tokens"
