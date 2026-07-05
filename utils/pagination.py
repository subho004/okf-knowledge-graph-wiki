"""Pagination helpers shared by all list endpoints.

Keeps list responses bounded and consistently shaped. Pure and stateless.
"""

from __future__ import annotations

from math import ceil
from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class PageMeta(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    meta: PageMeta


def paginate(items: list[T], total: int, page: int, page_size: int) -> PaginatedResponse[T]:
    """Wrap an already-sliced page of ``items`` with pagination metadata."""

    total_pages = ceil(total / page_size) if page_size > 0 else 0
    return PaginatedResponse(
        items=items,
        meta=PageMeta(
            page=page, page_size=page_size, total=total, total_pages=total_pages
        ),
    )


def offset_for(page: int, page_size: int) -> int:
    return max(page - 1, 0) * page_size


__all__ = ["PageMeta", "PaginatedResponse", "paginate", "offset_for"]
