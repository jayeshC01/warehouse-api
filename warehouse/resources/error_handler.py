"""
Global exception handler. Every exception raised while handling a request ends up here and is
converted to an ErrorResponse; the most specific handler for the exception type is used.
"""

import logging
import math
from dataclasses import asdict

from django.db import DatabaseError, IntegrityError
from django.http import Http404, JsonResponse
from rest_framework import exceptions

from warehouse.model.exception.auth_exceptions import (
    AccountBlockedException,
    InvalidCredentialsException,
    LoginLockedException,
    SessionExpiredException,
)
from warehouse.model.exception.request_exceptions import (
    IdempotencyKeyReusedException,
    LengthRequiredException,
    PayloadTooLargeException,
)
from warehouse.model.exception.user_exceptions import (
    AdminAccountProtectedException,
    UserChangedException,
    UsernameTakenException,
    UserNotFoundException,
)
from warehouse.model.exception.warehouse_exceptions import (
    LocationEmptyException,
    LocationNotFoundException,
    LocationOccupiedException,
    NotAStorageLocationException,
    PalletAlreadyInStockException,
    PalletChangedException,
    ShuttleNotFoundException,
)
from warehouse.model.response.error_response import ErrorResponse

logger = logging.getLogger(__name__)


class ErrorHandler:
    def __init__(self):
        self._handlers = {
            InvalidCredentialsException: self.handle_invalid_credentials,
            AccountBlockedException: self.handle_account_blocked,
            SessionExpiredException: self.handle_session_expired,
            LoginLockedException: self.handle_login_locked,
            UserNotFoundException: self.handle_user_not_found,
            UsernameTakenException: self.handle_username_taken,
            AdminAccountProtectedException: self.handle_admin_account_protected,
            UserChangedException: self.handle_user_changed,
            LocationNotFoundException: self.handle_location_not_found,
            NotAStorageLocationException: self.handle_not_a_storage_location,
            LocationOccupiedException: self.handle_location_occupied,
            LocationEmptyException: self.handle_location_empty,
            PalletAlreadyInStockException: self.handle_pallet_already_in_stock,
            PalletChangedException: self.handle_pallet_changed,
            ShuttleNotFoundException: self.handle_shuttle_not_found,
            PayloadTooLargeException: self.handle_payload_too_large,
            LengthRequiredException: self.handle_length_required,
            IdempotencyKeyReusedException: self.handle_idempotency_key_reused,
            exceptions.NotAuthenticated: self.handle_not_authenticated,
            exceptions.PermissionDenied: self.handle_access_denied,
            exceptions.ValidationError: self.handle_validation_failed,
            exceptions.ParseError: self.handle_malformed_body,
            exceptions.NotFound: self.handle_not_found,
            exceptions.Throttled: self.handle_rate_limited,
            Http404: self.handle_not_found,
            IntegrityError: self.handle_data_integrity_violation,
            DatabaseError: self.handle_database_error,
            exceptions.APIException: self.handle_other_api_exception,
            Exception: self.handle_unexpected,
        }

    def handle(self, exc: Exception) -> JsonResponse:
        for exc_type in type(exc).__mro__:
            if exc_type in self._handlers:
                return self._handlers[exc_type](exc)
        return self.handle_unexpected(exc)

    def handle_invalid_credentials(self, exc):
        return self._error(401, "INVALID_CREDENTIALS", "Incorrect username or password.")

    def handle_account_blocked(self, exc):
        return self._error(401, "ACCOUNT_BLOCKED", "Your account has been blocked. Contact an admin.")

    def handle_session_expired(self, exc):
        return self._error(401, "SESSION_EXPIRED", "Your session has expired. Please log in again.")

    def handle_login_locked(self, exc: LoginLockedException):
        return self._error(
            429, "LOGIN_LOCKED", f"Too many failed login attempts. Try again in {exc.retry_after} seconds.",
            headers={"Retry-After": str(exc.retry_after)},
        )

    def handle_rate_limited(self, exc: exceptions.Throttled):
        retry_after = math.ceil(exc.wait or 1)
        return self._error(
            429, "RATE_LIMITED", f"Too many requests. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    def handle_not_authenticated(self, exc):
        return self._error(401, "NOT_AUTHENTICATED", "Authentication required. Please log in.")

    def handle_access_denied(self, exc):
        return self._error(403, "ACCESS_DENIED", "You do not have permission to perform this action.")

    def handle_user_not_found(self, exc):
        return self._error(404, "USER_NOT_FOUND", "User not found.")

    def handle_username_taken(self, exc):
        return self._error(409, "USERNAME_TAKEN", "That username is already taken.")

    def handle_admin_account_protected(self, exc):
        return self._error(403, "ADMIN_ACCOUNT_PROTECTED", "Admin accounts cannot be changed.")

    def handle_user_changed(self, exc):
        return self._error(409, "USER_CHANGED", "This user was changed by someone else. Refresh and try again.")

    def handle_location_not_found(self, exc):
        return self._error(404, "LOCATION_NOT_FOUND", "Location not found. Use A1 to E5.")

    def handle_not_a_storage_location(self, exc):
        return self._error(
            409, "NOT_A_STORAGE_LOCATION", "A1 is the transfer point; pallets can't be stored or unloaded there."
        )

    def handle_location_occupied(self, exc):
        return self._error(409, "LOCATION_OCCUPIED", "That location already holds a pallet. Choose a free location.")

    def handle_location_empty(self, exc):
        return self._error(409, "LOCATION_EMPTY", "That location has no pallet to unload.")

    def handle_pallet_already_in_stock(self, exc: PalletAlreadyInStockException):
        return self._error(
            409, "PALLET_ALREADY_IN_STOCK", f"A pallet with that {exc.field} is already in the warehouse."
        )

    def handle_pallet_changed(self, exc):
        return self._error(
            409, "PALLET_CHANGED", "The pallet at that location has changed. Refresh the map and try again."
        )

    def handle_shuttle_not_found(self, exc):
        return self._error(404, "SHUTTLE_NOT_FOUND", "No shuttle is configured.")

    def handle_validation_failed(self, exc: exceptions.ValidationError):
        detail = exc.detail if isinstance(exc.detail, dict) else {"request": exc.detail}
        errors = [f"{field}: {_first_message(messages)}" for field, messages in detail.items()]
        return self._error(400, "VALIDATION_FAILED", " ".join(errors))

    def handle_payload_too_large(self, exc):
        return self._error(413, "PAYLOAD_TOO_LARGE", "The request body is too large.")

    def handle_length_required(self, exc):
        return self._error(411, "LENGTH_REQUIRED", "Send the request body with a Content-Length header.")

    def handle_idempotency_key_reused(self, exc):
        return self._error(
            422, "IDEMPOTENCY_KEY_REUSED", "This Idempotency-Key was already used for a different request."
        )

    def handle_malformed_body(self, exc):
        return self._error(400, "MALFORMED_BODY", "Malformed request body. Please check the request and try again.")

    def handle_not_found(self, exc):
        return self._error(404, "NOT_FOUND", "The requested resource does not exist.")

    def handle_other_api_exception(self, exc: exceptions.APIException):
        # Other framework errors, e.g. 405 and 415
        return self._error(exc.status_code, exc.default_code.upper(), str(exc.detail))

    def handle_data_integrity_violation(self, exc):
        logger.warning("Data integrity violation: %s", exc)
        return self._error(409, "CONFLICT", "The request conflicts with the current data. Refresh and try again.")

    def handle_database_error(self, exc):
        logger.error("Database error", exc_info=exc)
        return self._error(
            503, "SERVICE_UNAVAILABLE", "The database is temporarily unavailable. Please try again later."
        )

    def handle_unexpected(self, exc):
        logger.error("Unhandled exception", exc_info=exc)
        return self._error(500, "SERVER_ERROR", "An unexpected error occurred. Please try again later.")

    def _error(self, status: int, code: str, message: str, headers=None) -> JsonResponse:
        if status < 500:
            logger.warning("%s %s: %s", status, code, message)
        response = JsonResponse(asdict(ErrorResponse(code, message)), status=status)
        if status == 401:
            response["WWW-Authenticate"] = "Token"
        for name, value in (headers or {}).items():
            response[name] = value
        return response


def _first_message(value) -> str:
    # Field errors are usually a list of strings, but nested serializers give dicts or nested lists
    while isinstance(value, (list, dict)):
        if not value:
            return "Invalid value."
        value = next(iter(value.values())) if isinstance(value, dict) else value[0]
    return str(value)


error_handler = ErrorHandler()


def handle_api_exception(exc, context):
    return error_handler.handle(exc)


def not_found(request, exception=None):
    return error_handler.handle_not_found(exception)


def server_error(request):
    return error_handler.handle_unexpected(None)
