"""
Assigns a per-request id (reusing an inbound X-Request-Id if the caller set one), makes it
available to every log line written while handling the request, echoes it on the response and logs
one summary line per request. It is the first middleware, so the id is set before authentication.
"""

import contextvars
import logging
import re
import time
import uuid

REQUEST_ID_HEADER = "X-Request-Id"
# Inbound ids end up in the logs, so only short plain values are reused
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")

logger = logging.getLogger(__name__)
_request_id = contextvars.ContextVar("request_id", default="-")


def current_request_id() -> str:
    return _request_id.get()


class RequestIdLogFilter(logging.Filter):
    def filter(self, record):
        record.request_id = _request_id.get()
        return True


class RequestLoggingFilter:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = request.headers.get(REQUEST_ID_HEADER, "")
        if not _VALID_REQUEST_ID.match(request_id):
            request_id = str(uuid.uuid4())
        context = _request_id.set(request_id)

        started = time.monotonic()
        try:
            response = self.get_response(request)
            response[REQUEST_ID_HEADER] = request_id
            status = response.status_code
            level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
            logger.log(level, "%s %s -> %s (%d ms)", request.method, request.path, status,
                       (time.monotonic() - started) * 1000)
            return response
        finally:
            _request_id.reset(context)
