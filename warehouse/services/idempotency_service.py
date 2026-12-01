"""
Idempotency-Key support for operations that create or remove something (create user, load, unload).
A retry with the same key from the same user gets the original response back instead of running again.

The key row is inserted in the same transaction as the operation: a concurrent duplicate waits on the
unique (user_id, idempotency_key) index until the first commits, then replays its response. If the
operation fails, the key row is rolled back with it, so only successful responses are remembered.
"""

import hashlib
import json
import logging
import re
from collections.abc import Callable
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.utils.encoders import JSONEncoder

from warehouse.model.db.idempotency_key import IdempotencyKey
from warehouse.model.exception.request_exceptions import IdempotencyKeyReusedException

logger = logging.getLogger(__name__)

HEADER = "Idempotency-Key"
REPLAYED_HEADER = "Idempotent-Replayed"
RETENTION = timedelta(hours=24)
_VALID_KEY = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


def run(request, operation: Callable[[], Response]) -> Response:
    key = request.headers.get(HEADER)
    if key is None:
        return operation()
    if not _VALID_KEY.match(key):
        raise serializers.ValidationError({HEADER: ["Use 1-100 letters, digits, '-' or '_'."]})

    request_hash = _hash(request)
    with transaction.atomic():
        try:
            with transaction.atomic():
                record = IdempotencyKey.objects.create(
                    user=request.user, idempotency_key=key, request_hash=request_hash,
                    response_status=0, response_body="", created_at=timezone.now(),
                )
        except IntegrityError:
            return _replay(request.user, key, request_hash)

        response = operation()
        record.response_status = response.status_code
        # DRF's encoder, so a replayed body is identical to the original
        record.response_body = json.dumps(response.data, cls=JSONEncoder)
        record.save(update_fields=["response_status", "response_body"])
        return response


def purge_old() -> int:
    deleted, _ = IdempotencyKey.objects.filter(created_at__lt=timezone.now() - RETENTION).delete()
    return deleted


def _replay(user, key: str, request_hash: str) -> Response:
    record = IdempotencyKey.objects.get(user=user, idempotency_key=key)
    if record.request_hash != request_hash:
        logger.warning("Idempotency-Key %r reused for a different request by %r", key, user.username)
        raise IdempotencyKeyReusedException()
    logger.info("Replayed the response for Idempotency-Key %r", key)
    body = json.loads(record.response_body) if record.response_body else None
    return Response(body, status=record.response_status, headers={REPLAYED_HEADER: "true"})


def _hash(request) -> str:
    body = json.dumps(request.data, sort_keys=True, cls=JSONEncoder)
    return hashlib.sha256(f"{request.method} {request.path}\n{body}".encode()).hexdigest()
