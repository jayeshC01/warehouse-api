from django.db import IntegrityError, transaction
from django.utils import timezone

from warehouse.model.constants.warehouse_constants import LocationType, PalletStatus
from warehouse.model.db.location import Location
from warehouse.model.db.pallet import Pallet
from warehouse.model.db.shuttle import Shuttle
from warehouse.model.db.user import User
from warehouse.model.exception.warehouse_exceptions import (
    LocationEmptyException,
    LocationNotFoundException,
    LocationOccupiedException,
    NotAStorageLocationException,
    PalletAlreadyInStockException,
    PalletChangedException,
    ShuttleNotFoundException,
)
from warehouse.model.response.warehouse_responses import LocationResponse, PalletResponse, ShuttleResponse


def _in_stock():
    return Pallet.objects.select_related("loaded_by", "unloaded_by").filter(status=PalletStatus.IN_STOCK)


def list_locations() -> list[LocationResponse]:
    pallets = {pallet.location_id: pallet for pallet in _in_stock()}
    locations = sorted(Location.objects.all(), key=lambda location: (location.code[1], location.code[0]))
    return [LocationResponse.of(location, pallets.get(location.code)) for location in locations]


def get_location(code: str) -> LocationResponse:
    location = _location(code)
    return LocationResponse.of(location, _in_stock().filter(location=location).first())


def load(code: str, pallet_number: str, barcode: str, product_name: str, quantity: int, user: User) -> LocationResponse:
    location = _storage_location(code)
    _ensure_can_load(location, pallet_number, barcode)
    # The partial unique indexes on pallets settle a race between two loads; re-check to report which rule failed
    try:
        with transaction.atomic():
            pallet = Pallet.objects.create(
                pallet_number=pallet_number, barcode=barcode, product_name=product_name, quantity=quantity,
                location=location, status=PalletStatus.IN_STOCK, loaded_at=timezone.now(), loaded_by=user,
            )
    except IntegrityError:
        _ensure_can_load(location, pallet_number, barcode)
        raise
    return LocationResponse.of(location, pallet)


@transaction.atomic
def unload(code: str, pallet_id: str, user: User) -> PalletResponse:
    location = _storage_location(code)
    pallet = _in_stock().select_for_update(of=("self",)).filter(location=location).first()
    if pallet is None:
        raise LocationEmptyException()
    if pallet.id != pallet_id:
        raise PalletChangedException()
    pallet.status = PalletStatus.UNLOADED
    pallet.unloaded_at = timezone.now()
    pallet.unloaded_by = user
    pallet.save(update_fields=["status", "unloaded_at", "unloaded_by"])
    return PalletResponse.from_pallet(pallet)


def get_shuttle() -> ShuttleResponse:
    shuttle = Shuttle.objects.order_by("id").first()
    if shuttle is None:
        raise ShuttleNotFoundException()
    return ShuttleResponse.from_shuttle(shuttle)


def _location(code: str) -> Location:
    location = Location.objects.filter(code=code.upper()).first()
    if location is None:
        raise LocationNotFoundException()
    return location


def _storage_location(code: str) -> Location:
    location = _location(code)
    if location.type != LocationType.STORAGE:
        raise NotAStorageLocationException()
    return location


def _ensure_can_load(location: Location, pallet_number: str, barcode: str) -> None:
    in_stock = Pallet.objects.filter(status=PalletStatus.IN_STOCK)
    if in_stock.filter(location=location).exists():
        raise LocationOccupiedException()
    if in_stock.filter(pallet_number=pallet_number).exists():
        raise PalletAlreadyInStockException("pallet number")
    if in_stock.filter(barcode=barcode).exists():
        raise PalletAlreadyInStockException("barcode")
