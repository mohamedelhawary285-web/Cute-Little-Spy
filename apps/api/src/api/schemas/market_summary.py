"""The dashboard's figures and the price changes of a month (spec 015
http-api.md §5). `app.market_summary` (migration 0067) decides every value.

Amounts travel as fixed-point strings, like every other market-data amount.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

__all__ = ["MarketSummary", "PriceChangePage"]


class PriceChangeCounts(BaseModel):
    up: int
    down: int
    #: `up` and `down` together: the `total` of `GET /price-changes`.
    records: int


class BranchCounts(BaseModel):
    #: Approved branches of tracked competitors.
    records: int
    #: Ours, which `records` does not include.
    own: int
    #: How many of `records` have no location yet.
    unplaced: int


class CampaignCounts(BaseModel):
    #: Running today, in the tenant's timezone.
    records: int
    upcoming: int


class LatestPriceChange(BaseModel):
    product_id: UUID
    product: str
    change: str
    #: One decimal place. Null when the price before was 0.
    change_pct: str | None
    currency: str
    on: date


class CompanyFigures(BaseModel):
    id: UUID
    name: str
    products: int
    branches: int
    running_campaigns: int
    latest_price_change: LatestPriceChange | None


class ChangeText(BaseModel):
    """What the sentence about a change needs; the client writes the sentence."""

    #: The product, campaign or branch the change is about.
    name: str
    product_id: UUID | None = None
    location_id: UUID | None = None
    #: The next three only for a price.
    direction: Literal["up", "down"] | None = None
    amount: str | None = None
    currency: str | None = None


class LatestChange(BaseModel):
    kind: Literal["price", "campaign", "branch", "picture"]
    company_id: UUID
    company: str
    id: UUID
    #: When it began; for a branch, when it was added.
    on: date
    text_data: ChangeText


class CompanyWork(BaseModel):
    """What waits at one company, by the page that shows it."""

    id: UUID
    name: str
    awaiting_products: int
    awaiting_branches: int
    awaiting_campaigns: int
    branches_without_location: int
    products_without_price: int


class Work(BaseModel):
    #: Submitted, under review or resubmitted: what a reviewer can decide now.
    awaiting_review: int
    branches_without_location: int
    products_without_price: int
    #: Of `awaiting_review`: competitors themselves, and records of a kind that
    #: no page shows yet. `companies` has the rest.
    awaiting_companies: int
    awaiting_elsewhere: int
    companies: list[CompanyWork]


class MarketSummary(BaseModel):
    as_of: datetime
    month: date
    price_changes: PriceChangeCounts
    competitor_branches: BranchCounts
    running_campaigns: CampaignCounts
    companies: list[CompanyFigures]
    #: At most 10, newest first; for prices, the latest change of a product.
    latest_changes: list[LatestChange]
    #: Absent for a Viewer: not null and not empty (FR-073).
    work: Work | None = None


class PriceChange(BaseModel):
    id: UUID
    company_id: UUID
    company: str
    product_id: UUID
    product: str
    amount: str
    previous_amount: str
    currency: str
    change: str
    change_pct: str | None
    effective_from: date


class PriceChangePage(BaseModel):
    items: list[PriceChange]
    next_cursor: str | None
    total: int
