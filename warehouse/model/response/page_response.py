import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from django.db.models import QuerySet


@dataclass
class PageResponse:
    content: list
    page: int
    size: int
    totalElements: int
    totalPages: int
    first: bool
    last: bool

    @classmethod
    def of(cls, queryset: QuerySet, page: int, size: int, mapper: Callable[[Any], Any]) -> "PageResponse":
        total = queryset.count()
        total_pages = math.ceil(total / size)
        items = queryset[page * size:(page + 1) * size]
        return cls(
            content=[mapper(item) for item in items],
            page=page,
            size=size,
            totalElements=total,
            totalPages=total_pages,
            first=page == 0,
            last=page >= total_pages - 1,
        )
