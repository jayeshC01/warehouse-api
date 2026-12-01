from dataclasses import asdict

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from warehouse.model.request.auth_requests import LoginRequest
from warehouse.model.response.auth_responses import UserResponse
from warehouse.services import auth_service


class LoginResource(APIView):
    # No authentication here so a stale token in the header doesn't block a new login
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        body = LoginRequest(data=request.data)
        body.is_valid(raise_exception=True)
        return Response(asdict(auth_service.login(**body.validated_data)))


class LogoutResource(APIView):
    def post(self, request):
        auth_service.logout(request.auth)
        return Response(status=204)


class MeResource(APIView):
    def get(self, request):
        return Response(asdict(UserResponse.from_user(request.user)))
