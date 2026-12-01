from dataclasses import asdict

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from warehouse.config import audit_log
from warehouse.model.constants.user_constants import Role
from warehouse.model.request.page_request import PageRequest
from warehouse.model.request.user_requests import (
    ChangeRoleRequest,
    CreateUserRequest,
    ResetPasswordRequest,
    UserUpdateRequest,
)
from warehouse.security.role_permission import HasRole
from warehouse.services import idempotency_service, user_service


class AdminResource(APIView):
    permission_classes = [IsAuthenticated, HasRole]
    allowed_roles = {Role.ADMIN}


class UsersResource(AdminResource):
    def get(self, request):
        query = PageRequest(data=request.query_params)
        query.is_valid(raise_exception=True)
        return Response(asdict(user_service.list_users(**query.validated_data)))

    def post(self, request):
        return idempotency_service.run(request, lambda: self.create(request))

    def create(self, request):
        body = CreateUserRequest(data=request.data)
        body.is_valid(raise_exception=True)
        user = user_service.create_user(**body.validated_data)
        audit_log.record("%s created user %r with role %s", request.user.username, user.username, user.role)
        return Response(asdict(user), status=201)


class UserRoleResource(AdminResource):
    def patch(self, request, user_id):
        body = ChangeRoleRequest(data=request.data)
        body.is_valid(raise_exception=True)
        user = user_service.change_role(user_id, **body.validated_data)
        audit_log.record("%s changed the role of %r to %s", request.user.username, user.username, user.role)
        return Response(asdict(user))


class UserPasswordResource(AdminResource):
    def put(self, request, user_id):
        body = ResetPasswordRequest(data=request.data)
        body.is_valid(raise_exception=True)
        user = user_service.reset_password(user_id, **body.validated_data)
        audit_log.record("%s reset the password of %r", request.user.username, user.username)
        return Response(status=204)


class UserBlockResource(AdminResource):
    def post(self, request, user_id):
        body = UserUpdateRequest(data=request.data)
        body.is_valid(raise_exception=True)
        user = user_service.block(user_id, **body.validated_data)
        audit_log.record("%s blocked %r", request.user.username, user.username)
        return Response(asdict(user))


class UserUnblockResource(AdminResource):
    def post(self, request, user_id):
        body = UserUpdateRequest(data=request.data)
        body.is_valid(raise_exception=True)
        user = user_service.unblock(user_id, **body.validated_data)
        audit_log.record("%s unblocked %r", request.user.username, user.username)
        return Response(asdict(user))
