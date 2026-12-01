from django.db import models


class LoginAttempt(models.Model):
    # "<username lower case>|<client ip>"
    attempt_key = models.CharField(primary_key=True, max_length=200)
    failures = models.IntegerField()
    last_failure_at = models.DateTimeField()
    locked_until = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "login_attempts"
