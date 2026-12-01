from dataclasses import dataclass
from datetime import datetime

from warehouse.model.db.location import Location
from warehouse.model.db.pallet import Pallet
from warehouse.model.db.shuttle import Shuttle


@dataclass
class PalletResponse:
    id: str
    palletNumber: str
    barcode: str
    productName: str
    quantity: int
    locationCode: str
    status: str
    loadedAt: datetime
    loadedBy: str
    unloadedAt: datetime | None
    unloadedBy: str | None

    @classmethod
    def from_pallet(cls, pallet: Pallet) -> "PalletResponse":
        return cls(
            id=pallet.id,
            palletNumber=pallet.pallet_number,
            barcode=pallet.barcode,
            productName=pallet.product_name,
            quantity=pallet.quantity,
            locationCode=pallet.location_id,
            status=pallet.status,
            loadedAt=pallet.loaded_at,
            loadedBy=pallet.loaded_by.username,
            unloadedAt=pallet.unloaded_at,
            unloadedBy=pallet.unloaded_by.username if pallet.unloaded_by else None,
        )


@dataclass
class LocationResponse:
    code: str
    type: str
    occupied: bool
    pallet: PalletResponse | None

    @classmethod
    def of(cls, location: Location, pallet: Pallet | None) -> "LocationResponse":
        return cls(
            code=location.code,
            type=location.type,
            occupied=pallet is not None,
            pallet=PalletResponse.from_pallet(pallet) if pallet else None,
        )


@dataclass
class ShuttleResponse:
    id: str
    status: str
    batteryPercent: int

    @classmethod
    def from_shuttle(cls, shuttle: Shuttle) -> "ShuttleResponse":
        return cls(id=shuttle.id, status=shuttle.status, batteryPercent=shuttle.battery_percent)
