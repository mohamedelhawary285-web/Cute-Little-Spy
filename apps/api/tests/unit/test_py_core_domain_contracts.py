"""The py-core domain vocabularies as contracts (Constitution III coverage gate).

`py_core.domain` is pure Python with no database: the review vocabulary and the
filter-set canonicalizer. These are the assertions the API and worker rely on --
the reverse slug map, the matrix shape, and every refusal branch of
`canonical_filter_set` -- not coverage for its own sake.
"""

from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

import pytest

from py_core.domain.analysis import (
    MAX_COMPETITORS,
    CanonicalFilterSetError,
    DrillThroughUnavailable,
    canonical_filter_set,
    drill_through_target,
    filter_hash,
)
from py_core.domain.market_data import COMPANIES, DIMENSIONS, Method, ReviewState
from py_core.domain.reviews import (
    BULKABLE_STATES,
    LEGAL_TRANSITIONS,
    QUEUE_METHODS,
    REASON_REQUIRED,
    REVIEWABLE_DIMENSIONS,
    TRANSITION_ROLES,
    reviewable_table,
    slug_of,
)

BASE = {
    "competitor_ids": [],
    "granularity": "month",
    "period_start": "2026-12-01",
}


# ---------------------------------------------------------------------------
# The review vocabulary (spec 005 data-model §7)
# ---------------------------------------------------------------------------


def test_the_reviewable_set_is_every_dimension_but_fx_plus_companies() -> None:
    expected = {COMPANIES.slug, *(d.slug for d in DIMENSIONS.values() if not d.fx)}
    assert set(REVIEWABLE_DIMENSIONS) == expected
    assert (
        "fx-rates" not in REVIEWABLE_DIMENSIONS
    ), "fx rates are review-exempt (004 §4.12)"

    for slug, table in REVIEWABLE_DIMENSIONS.items():
        assert reviewable_table(slug) == table
        assert slug_of(table) == slug, "the queue's reverse map must round-trip"

    assert reviewable_table("not-a-dimension") is None
    assert slug_of("not_a_table") is None


def test_the_matrix_is_closed_over_its_own_vocabulary() -> None:
    states = {s.value for s in ReviewState}
    assert (
        set(LEGAL_TRANSITIONS) == states
    ), "a state missing from the matrix is a silent hole"
    for source, targets in LEGAL_TRANSITIONS.items():
        assert targets <= states
        for target in targets:
            assert (
                source,
                target,
            ) in TRANSITION_ROLES, f"{source} -> {target} is legal but has no role cell"
    assert LEGAL_TRANSITIONS[ReviewState.APPROVED.value] == frozenset()
    assert LEGAL_TRANSITIONS[ReviewState.REJECTED.value] == frozenset()


def test_the_reason_and_bulk_vocabularies() -> None:
    assert REASON_REQUIRED == {"rejected", "correction_requested"}
    assert set(BULKABLE_STATES) <= set(LEGAL_TRANSITIONS) - {"approved", "rejected"}
    assert QUEUE_METHODS == tuple(m.value for m in Method)
    assert len(QUEUE_METHODS) == len(set(QUEUE_METHODS))


# ---------------------------------------------------------------------------
# Filter-set canonicalization (spec 010 data-model §6)
# ---------------------------------------------------------------------------


def test_uuid_spellings_normalize_to_one_digest() -> None:
    one = uuid4()
    upper = {"competitor_ids": [str(one).upper()]}
    lower = {"competitor_ids": [str(one).lower()]}
    as_object = {"competitor_ids": [one]}
    assert (
        filter_hash({**BASE, **upper})
        == filter_hash({**BASE, **lower})
        == filter_hash({**BASE, **as_object})
    )
    assert str(one) in canonical_filter_set({**BASE, **as_object})


def test_duplicates_and_order_do_not_change_the_digest() -> None:
    a, b = uuid4(), uuid4()
    assert filter_hash({**BASE, "competitor_ids": [a, b, a]}) == filter_hash(
        {**BASE, "competitor_ids": [b, a]}
    )


def test_a_date_and_its_iso_string_are_the_same_period() -> None:
    as_date = {**BASE, "period_start": date(2026, 12, 1)}
    as_text = {**BASE, "period_start": "2026-12-01"}
    assert filter_hash(as_date) == filter_hash(as_text)


@pytest.mark.parametrize(
    "filters",
    [
        "not a mapping",
        {**BASE, "unknown_key": 1},
        {**BASE, "competitor_ids": "not-a-sequence"},
        {**BASE, "competitor_ids": [123]},
        {**BASE, "competitor_ids": ["not-a-uuid"]},
        {**BASE, "competitor_ids": [str(uuid4()) for _ in range(MAX_COMPETITORS + 1)]},
        {**BASE, "granularity": "week"},
        {**BASE, "period_start": "2026-13-01"},
        {**BASE, "period_start": 20261201},
        {**BASE, "region_id": "not-a-uuid"},
    ],
)
def test_a_nearly_valid_filter_set_is_refused_not_repaired(filters) -> None:
    with pytest.raises(CanonicalFilterSetError):
        canonical_filter_set(filters)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Drill-through (spec 010 C15/C16)
# ---------------------------------------------------------------------------


def test_every_figure_with_a_count_resolves_to_its_dimension() -> None:
    company = uuid4()
    filters = {**BASE, "region_id": str(uuid4())}
    for figure, dimension in (
        ("prices", "prices"),
        ("presence", "locations"),
        ("market_share", "market-share"),
    ):
        target = drill_through_target(company, figure, filters)
        assert target["path"] == f"/{dimension}"
        assert target["params"]["company_id"] == str(company)
        assert target["params"]["region_id"] == filters["region_id"]


@pytest.mark.parametrize("figure", ["companies", "features", "invented"])
def test_a_figure_without_a_count_is_refused(figure) -> None:
    with pytest.raises(DrillThroughUnavailable):
        drill_through_target(UUID(int=1), figure, BASE)
