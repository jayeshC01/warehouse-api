from dataclasses import asdict

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from warehouse.config import audit_log
from warehouse.model.constants.user_constants import Role
from warehouse.model.request.warehouse_requests import LoadPalletRequest, UnloadPalletRequest
from warehouse.security.role_permission import HasRole
from warehouse.services import idempotency_service, warehouse_service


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
        return idempotency_service.run(request, lambda: self.load(request, code))

    def load(self, request, code):
        body = LoadPalletRequest(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        location = warehouse_service.load(
            code, data["palletNumber"], data["barcode"], data["productName"], data["quantity"], request.user
        )
        pallet = location.pallet
        audit_log.record(
            "%s loaded pallet %s (%s, qty %d) into %s",
            request.user.username, pallet.palletNumber, pallet.productName, pallet.quantity, location.code,
        )
        return Response(asdict(location), status=201)


class UnloadResource(StockOperationResource):
    def post(self, request, code):
        return idempotency_service.run(request, lambda: self.unload(request, code))

    def unload(self, request, code):
        body = UnloadPalletRequest(data=request.data)
        body.is_valid(raise_exception=True)
        pallet = warehouse_service.unload(code, body.validated_data["palletId"], request.user)
        audit_log.record(
            "%s unloaded pallet %s from %s", request.user.username, pallet.palletNumber, pallet.locationCode
        )
        return Response(asdict(pallet))


class ShuttleResource(APIView):
    def get(self, request):
        return Response(asdict(warehouse_service.get_shuttle()))
