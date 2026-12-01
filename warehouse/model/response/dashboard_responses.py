from dataclasses import dataclass
from datetime import date, datetime


@dataclass
class DailyOccupancy:
    date: date
    occupied: int
    free: int


@dataclass
class ActivityResponse:
    type: str
    palletNumber: str
    productName: str
    locationCode: str
    at: datetime
    by: str


@dataclass
class DashboardResponse:
    capacity: int
    occupied: int
    free: int
    occupancyPercent: float
    history: list[DailyOccupancy]
    recentActivity: list[ActivityResponse]
