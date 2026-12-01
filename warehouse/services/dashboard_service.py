"""
Auditor dashboard. Occupancy history is derived from pallet load/unload times, so it always agrees with
the current state: a day's value is the number of pallets in stock at the end of that day in warehouse
time (TIME_ZONE); today's value is the live count.
"""

from datetime import datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone

from warehouse.model.constants.warehouse_constants import LocationType, PalletStatus
from warehouse.model.db.location import Location
from warehouse.model.db.pallet import Pallet
from warehouse.model.response.dashboard_responses import ActivityResponse, DailyOccupancy, DashboardResponse
from warehouse.model.response.page_response import PageResponse
from warehouse.model.response.warehouse_responses import PalletResponse

HISTORY_DAYS = 7
RECENT_ACTIVITY_LIMIT = 10


def get_dashboard() -> DashboardResponse:
    capacity = Location.objects.filter(type=LocationType.STORAGE).count()
    occupied = Pallet.objects.filter(status=PalletStatus.IN_STOCK).count()
    return DashboardResponse(
        capacity=capacity,
        occupied=occupied,
        free=capacity - occupied,
        occupancyPercent=round(occupied * 100 / capacity, 1) if capacity else 0.0,
        history=_history(capacity, occupied),
        recentActivity=_recent_activity(),
    )


def list_pallets(page: int, size: int, status: str | None = None, search: str = "") -> PageResponse:
    pallets = Pallet.objects.select_related("loaded_by", "unloaded_by").order_by("-loaded_at", "id")
    if status:
        pallets = pallets.filter(status=status)
    if search.strip():
        term = search.strip()
        pallets = pallets.filter(
            Q(pallet_number__icontains=term) | Q(barcode__icontains=term) | Q(product_name__icontains=term)
        )
    return PageResponse.of(pallets, page, size, PalletResponse.from_pallet)


def _history(capacity: int, occupied_now: int) -> list[DailyOccupancy]:
    today = timezone.localdate()
    history = []
    for days_ago in range(HISTORY_DAYS - 1, 0, -1):
        day = today - timedelta(days=days_ago)
        end_of_day = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min))
        occupied = Pallet.objects.filter(
            Q(unloaded_at__isnull=True) | Q(unloaded_at__gte=end_of_day), loaded_at__lt=end_of_day
        ).count()
        history.append(DailyOccupancy(date=day, occupied=occupied, free=capacity - occupied))
    history.append(DailyOccupancy(date=today, occupied=occupied_now, free=capacity - occupied_now))
    return history


def _recent_activity() -> list[ActivityResponse]:
    pallets = Pallet.objects.select_related("loaded_by", "unloaded_by")
    loads = [
        ActivityResponse("LOAD", p.pallet_number, p.product_name, p.location_id, p.loaded_at, p.loaded_by.username)
        for p in pallets.order_by("-loaded_at")[:RECENT_ACTIVITY_LIMIT]
    ]
    unloads = [
        ActivityResponse(
            "UNLOAD", p.pallet_number, p.product_name, p.location_id, p.unloaded_at, p.unloaded_by.username
        )
        for p in pallets.filter(unloaded_at__isnull=False).order_by("-unloaded_at")[:RECENT_ACTIVITY_LIMIT]
    ]
    return sorted(loads + unloads, key=lambda event: event.at, reverse=True)[:RECENT_ACTIVITY_LIMIT]
