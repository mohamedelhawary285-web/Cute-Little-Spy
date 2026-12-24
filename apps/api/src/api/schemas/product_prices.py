"""Response models of the product price reads (spec 015 http-api.md §2).

Decimals travel as fixed-point strings, like every other market-data amount.
`change` is current minus previous, so a fall is negative; it is null for a
first price and across currencies. `change_pct` has one decimal place and is
also null when the previous price is 0.
"""

from __future__ import annotations

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

__all__ = [
    "PriceHistoryItem",
    "PriceHistoryPage",
    "ProductPricePage",
    "ProductPriceRow",
]

#: `app.price_source_kind` (migration 0063).
PriceSourceKind = Literal["store_visit", "website", "campaign", "flyer", "other"]


class PricedProduct(BaseModel):
    id: UUID
    name: str
    sku: str
    category: str | None
    category_id: UUID | None
    #: Always `approved` for a Viewer or Field Supervisor.
    review_state: str


class CurrentPrice(BaseModel):
    id: UUID
    amount: str
    currency: str
    effective_from: date


class PreviousPrice(BaseModel):
    amount: str
    currency: str


class ProductPriceRow(BaseModel):
    product: PricedProduct
    #: Null when no approved price has started: never a zero.
    current: CurrentPrice | None
    previous: PreviousPrice | None
    change: str | None
    change_pct: str | None
    awaiting_review: bool


class ProductPricePage(BaseModel):
    items: list[ProductPriceRow]
    next_cursor: str | None
    total: int


class PriceHistoryItem(BaseModel):
    id: UUID
    amount: str
    currency: str
    effective_from: date
    previous: PreviousPrice | None
    change: str | None
    change_pct: str | None
    source_kind: PriceSourceKind | None
    source_locator: str | None
    is_current: bool
    #: True when the price starts after today in the tenant's timezone.
    upcoming: bool


class PriceHistoryPage(BaseModel):
    items: list[PriceHistoryItem]
    next_cursor: str | None
    total: int
