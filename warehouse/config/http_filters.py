from django.conf import settings

from warehouse.model.exception.request_exceptions import LengthRequiredException, PayloadTooLargeException
from warehouse.resources.error_handler import error_handler


class RequestSizeLimitFilter:
    """
    Refuses bodies over MAX_REQUEST_BODY_BYTES before they are read; DRF's JSON parser has no limit of its own.
    A chunked body has no Content-Length to check, so it is refused; browsers and HTTP clients send one.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if "chunked" in request.META.get("HTTP_TRANSFER_ENCODING", "").lower():
            return error_handler.handle(LengthRequiredException())
        try:
            length = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        if length > settings.MAX_REQUEST_BODY_BYTES:
            return error_handler.handle(PayloadTooLargeException())
        return self.get_response(request)


class NoStoreFilter:
    """API responses carry tokens and stock data, so browsers and proxies must not keep copies."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/api/"):
            response["Cache-Control"] = "no-store"
        return response
