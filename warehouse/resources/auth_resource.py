from dataclasses import asdict

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from warehouse.config import audit_log
from warehouse.model.request.auth_requests import LoginRequest
from warehouse.model.response.auth_responses import UserResponse
from warehouse.security.login_attempt_guard import client_ip
from warehouse.services import auth_service


class LoginResource(APIView):
    # No authentication here so a stale token in the header doesn't block a new login
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        body = LoginRequest(data=request.data)
        body.is_valid(raise_exception=True)
        ip = client_ip(request)
        login = auth_service.login(**body.validated_data, ip=ip)
        audit_log.record("%r logged in from ip=%s", login.user.username, ip)
        return Response(asdict(login))


class LogoutResource(APIView):
    def post(self, request):
        auth_service.logout(request.auth)
        audit_log.record("%r logged out", request.user.username)
        return Response(status=204)


class MeResource(APIView):
    def get(self, request):
        return Response(asdict(UserResponse.from_user(request.user)))
