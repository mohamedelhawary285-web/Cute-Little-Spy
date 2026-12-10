"""The two distinctions the envelope must not collapse (spec 010 T019).

Both are requirements rather than style, and both are the kind of thing a
refactor loses silently: the response still validates, the screen still
renders, and the number it shows is wrong.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from api.schemas.analysis import (
    DataFreshnessItem,
    ExecutiveResponse,
    KpiItem,
    MarketShareFigure,
    ReviewQueueItem,
    SnapshotState,
)


def test_none_is_not_zero() -> None:
    """FR-013. `None` means no approved data; 0 means the figure is zero."""
    empty = KpiItem()
    zero = KpiItem(value=0)
    assert empty.value is None
    assert zero.value == 0
    # And both survive serialization distinctly -- a dump that dropped the null
    # would make "no data" indistinguishable from "key absent".
    assert empty.model_dump()["value"] is None
    assert zero.model_dump()["value"] == 0


def test_unapproved_share_omits_the_key_entirely() -> None:
    """FR-008. Absent, not null, and certainly not zero.

    `null` would say "we looked and the answer is nothing". Absence says "this
    question has no approved answer", which is the true statement.
    """
    unapproved = MarketShareFigure(approved=False).model_dump()
    assert "share_pct" not in unapproved

    approved = MarketShareFigure(approved=True, share_pct=12.5).model_dump()
    assert approved["share_pct"] == 12.5


def test_review_queue_count_cannot_carry_a_number() -> None:
    """FR-016a / research R14. The type refuses it, so a future edit fails here.

    A review-queue size is information about non-approved records, and
    Principle V admits no figure derived from them. Typing `count` as `None`
    rather than `int | None` means an attempt to populate it is a validation
    error at the boundary instead of a number on the dashboard.
    """
    item = ReviewQueueItem(href="/app/reviews")
    assert item.count is None

    with pytest.raises(ValidationError):
        ReviewQueueItem(href="/app/reviews", count=7)  # type: ignore[arg-type]


def test_a_viewers_body_omits_review_queue() -> None:
    """Eight items, not nine with a hole (R14 resolution point 3)."""
    kpi = KpiItem(value=1)
    viewer = ExecutiveResponse(
        state=SnapshotState.FRESH,
        competitors_tracked=kpi,
        features_tracked=kpi,
        our_price_avg=kpi,
        our_price_index=kpi,
        our_market_share=kpi,
        our_presence=kpi,
        unconvertible_prices=kpi,
        # `data_freshness` is its own shape (contract §5): the oldest `as of`
        # on the screen plus the recomputing flag, not a value KPI.
        data_freshness=DataFreshnessItem(oldest_computed_at=None, recomputing=False),
    )
    assert viewer.review_queue is None
    # Omitted from the body, not sent as null: a null would render as a tile
    # with no number, which is the "gap, placeholder or disabled tile" the
    # resolution explicitly rules out.
    assert "review_queue" not in viewer.model_dump(exclude_none=True)


def test_extra_fields_are_refused() -> None:
    """The envelope is a contract. An unknown key is a drift, not a courtesy."""
    with pytest.raises(ValidationError):
        KpiItem(value=1, unit="SAR")  # type: ignore[call-arg]
