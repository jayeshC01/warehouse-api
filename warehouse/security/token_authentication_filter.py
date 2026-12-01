"""
Resolves the "Authorization: Token <token>" header and populates the security context
(request.user). The user is loaded from the database on every request, so a role change or a block
applies on the next request even if the token is still valid. Requests without the header stay
anonymous and are rejected by IsAuthenticated unless the endpoint allows them.
"""

from rest_framework.authentication import BaseAuthentication, get_authorization_header

from warehouse.model.exception.auth_exceptions import (
    AccountBlockedException,
    SessionExpiredException,
)
from warehouse.security import token_service

KEYWORD = "Token"


class TokenAuthenticationFilter(BaseAuthentication):
    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].decode("latin-1") != KEYWORD:
            return None

        token = token_service.resolve(parts[1].decode("latin-1")) if len(parts) == 2 else None
        if token is None:
            raise SessionExpiredException()
        if not token.user.is_active:
            raise AccountBlockedException()
        return token.user, token
