from dataclasses import asdict

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from warehouse.model.constants.user_constants import Role
from warehouse.model.request.warehouse_requests import PalletSearchRequest
from warehouse.security.role_permission import HasRole
from warehouse.services import dashboard_service


class AuditResource(APIView):
    permission_classes = [IsAuthenticated, HasRole]
    allowed_roles = {Role.AUDITOR, Role.ADMIN}


class DashboardResource(AuditResource):
    def get(self, request):
        return Response(asdict(dashboard_service.get_dashboard()))


class PalletsResource(AuditResource):
    def get(self, request):
        query = PalletSearchRequest(data=request.query_params)
        query.is_valid(raise_exception=True)
        return Response(asdict(dashboard_service.list_pallets(**query.validated_data)))
