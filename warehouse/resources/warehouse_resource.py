from dataclasses import asdict

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from warehouse.model.constants.user_constants import Role
from warehouse.model.request.warehouse_requests import LoadPalletRequest, UnloadPalletRequest
from warehouse.security.role_permission import HasRole
from warehouse.services import warehouse_service


class StockOperationResource(APIView):
    permission_classes = [IsAuthenticated, HasRole]
    allowed_roles = {Role.TECHNICIAN, Role.ADMIN}


class LocationsResource(APIView):
    def get(self, request):
        return Response([asdict(location) for location in warehouse_service.list_locations()])


class LocationResource(APIView):
    def get(self, request, code):
        return Response(asdict(warehouse_service.get_location(code)))


class LoadResource(StockOperationResource):
    def post(self, request, code):
        body = LoadPalletRequest(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        location = warehouse_service.load(
            code, data["palletNumber"], data["barcode"], data["productName"], data["quantity"], request.user
        )
        return Response(asdict(location), status=201)


class UnloadResource(StockOperationResource):
    def post(self, request, code):
        body = UnloadPalletRequest(data=request.data)
        body.is_valid(raise_exception=True)
        return Response(asdict(warehouse_service.unload(code, body.validated_data["palletId"], request.user)))


class ShuttleResource(APIView):
    def get(self, request):
        return Response(asdict(warehouse_service.get_shuttle()))
