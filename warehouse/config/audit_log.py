"""Audit trail of who did what. Lines are written only once the surrounding transaction commits."""

import logging

from django.db import transaction

_audit = logging.getLogger("warehouse.audit")


def record(message: str, *args) -> None:
    transaction.on_commit(lambda: _audit.info(message, *args))
