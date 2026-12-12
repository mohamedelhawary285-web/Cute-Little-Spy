"""SC-004 as amended under C16 (spec 010 T029).

`record_counts` reports **comparison-set totals**; a drill-through is **per-company**.
So the criterion holds at two levels:

1. **Roll-up** -- `record_counts[dimension]` equals the sum of the per-company counts
   the same response reports (`prices[*].records`, `presence[*].locations`).
2. **Drill-through** -- each company's own count equals the rows its drill-through
   returns, fetched as the caller.

Level 1 needs no endpoint and is asserted here. Level 2 is gated on the route being
**implemented**: C15 settled its *shape* on 2026-12-12 (spec 004's flat
`GET /{dimension}` filtered by `company_id`), but no market-data router exists in
`apps/api` yet -- see `test_level_2_per_company_drillthrough_identity`, which skips
until it does.

Also asserted here: that `record_counts` covers **every** figure the response carries
(FR-010's "every figure"), which the five hard-coded keys in
`test_comparison_figures.py:640` cannot catch, and that a drill-through target built
from the response's own `filters` carries that filter set faithfully.
"""
from __future__ import annotations

import os
from typing import Any

import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
MONTH_START = "2026-12-01"

#: Dimensions that carry a per-company count, so the two-level identity reaches them.
#: `features`, `market_share` and `companies` carry none -- explicitly outside SC-004
#: under C16, not an oversight here.
COUNTED = {"prices": "records", "presence": "locations"}


@pytest.fixture
async def seeded() -> dict[str, Any]:
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        tenant = await conn.fetchval("select id from public.tenants where slug = 'acme'")
        user = await conn.fetchval(
            "select id from auth.users where email = 'analyst@acme.example'"
        )
        comps = await conn.fetch(
            """
            select id from public.companies
             where tenant_id = $1 and kind = 'competitor'
               and name in ('Competitor A','Competitor B','Competitor C','Competitor D')
             order by name
            """,
            tenant,
        )
        return {
            "tenant": tenant,
            "user": user,
            "competitors": [str(r["id"]) for r in comps],
        }
    finally:
        await conn.close()


@pytest.fixture
async def api(jwks):
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import set_jwks
    from api.main import create_app

    set_jwks(jwks)
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        yield ac


async def _comparison(api, seeded, token_factory) -> dict[str, Any]:
    """A served comparison, or a skip -- never a figure-less body silently accepted."""
    token = token_factory(user_id=seeded["user"])
    params: list[tuple[str, str]] = [("competitor_ids", c) for c in seeded["competitors"]]
    params += [("granularity", "month"), ("period_start", MONTH_START)]
    r = await api.get(
        "/analysis/comparison",
        params=params,
        headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(seeded["tenant"])},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    if body["state"] == "computing":
        # contract SS3: `computing` carries `figures: null`. Nothing to reconcile.
        pytest.skip("snapshot still computing -- no figures to reconcile")
    assert body["figures"] is not None, "a served snapshot must carry figures"
    return body


async def test_record_counts_covers_every_figure_the_response_carries(
    api, seeded, token_factory
):
    """FR-010 / SC-004 precondition: EVERY figure has a count, and no count is orphaned.

    Deliberately a set equality against the response model rather than a literal
    tuple of today's five keys: a sixth figure added to `ComparisonFigures` without a
    matching `record_counts` key must fail this, and so must a stray count with no
    figure behind it. A hard-coded key list cannot catch either.
    """
    from api.schemas.analysis import ComparisonFigures

    body = await _comparison(api, seeded, token_factory)

    declared = set(ComparisonFigures.model_fields)
    counted = set(body["record_counts"])
    assert counted == declared, (
        f"record_counts must name exactly the figures the response declares; "
        f"missing a count: {declared - counted}, counted but not a figure: {counted - declared}"
    )
    # and the response really does carry each one
    assert set(body["figures"]) == declared


async def test_level_1_record_counts_equals_the_sum_of_its_per_company_parts(
    api, seeded, token_factory
):
    """SC-004 level 1 (C16): the set-wide total equals the sum of its per-company parts.

    This is the half of SC-004 that needs no drill-through endpoint. It catches a
    roll-up that has drifted from the very figures it summarises -- a figure and its
    own provenance disagreeing, which is what FR-010 exists to prevent.
    """
    body = await _comparison(api, seeded, token_factory)
    figures, counts = body["figures"], body["record_counts"]

    for dimension, per_company_key in COUNTED.items():
        entries: dict[str, Any] = figures[dimension] or {}
        expected = sum(int(e[per_company_key]) for e in entries.values())
        assert counts[dimension] == expected, (
            f"record_counts[{dimension!r}] = {counts[dimension]} but the response's own "
            f"per-company {per_company_key!r} values sum to {expected} "
            f"({ {k: e[per_company_key] for k, e in entries.items()} })"
        )
        # Guard the guard: a comparison of several companies must not be mistaken for
        # a one-company set, where the two levels would coincide and prove nothing.
        assert len(entries) > 1, "need a multi-company set for this to discriminate"


async def test_the_drillthrough_target_round_trips_the_responses_own_filter_set(
    api, seeded, token_factory
):
    """FR-011: the target asks the same question the figure answered.

    Built from the response's OWN `filters`, so this is an internal-consistency
    assertion -- nothing invented, nothing dropped.

    `target["path"]` IS now asserted: C15 was ruled on 2026-12-12 in favour of spec
    004's flat `GET /{dimension}` filtered by `company_id`, so the path is settled
    and pinning it is correct rather than premature.
    """
    from py_core.domain.analysis import drill_through_target

    body = await _comparison(api, seeded, token_factory)
    filters = body["filters"]
    company_ids = list((body["figures"]["prices"] or {}).keys())
    assert company_ids, "need at least one company with a price figure"

    for company_id in company_ids:
        target = drill_through_target(company_id, "prices", filters)
        params = target["params"]
        # C15: flat dimension path, company as a filter -- never a sub-resource.
        assert target["path"] == "/prices", target["path"]
        assert params["company_id"] == str(company_id)
        for key in ("period_start", "granularity", "region_id", "product_category_id", "project_id"):
            assert key in params, f"{key} dropped from the drill-through target"
            assert params[key] == filters.get(key), (
                f"{key} altered: filter set says {filters.get(key)!r}, "
                f"target says {params[key]!r}"
            )


def test_figure_keys_map_to_real_spec_004_dimension_slugs():
    """C15: a figure key is NOT a dimension slug, and passing one through was the bug.

    Every slug this maps to must be one spec 004 actually contracts, and must match
    the implemented table name. `market_share` -> `market-share` is the case the old
    code got wrong in both respects (underscore, and it had no mapping at all).
    """
    from py_core.domain.analysis import FIGURE_DIMENSIONS

    # Spec 004 contracts/http-api.md SSDimensions, verbatim.
    spec_004_dimensions = {
        "products", "features", "prices", "market-share", "revenue", "reviews",
        "messaging", "headcount", "locations", "store-images", "fx-rates",
    }
    for figure, slug in FIGURE_DIMENSIONS.items():
        assert slug in spec_004_dimensions, (
            f"figure {figure!r} maps to {slug!r}, which spec 004 does not contract"
        )
    assert FIGURE_DIMENSIONS["presence"] == "locations"
    assert FIGURE_DIMENSIONS["market_share"] == "market-share"


def test_a_figure_with_no_per_company_count_has_no_drillthrough_target():
    """C16: no target is invented for a figure SC-004's identity cannot reach.

    `features` is a three-state cell matrix and `companies` is the comparison set
    itself; neither carries a per-company record count, so neither can satisfy the
    row-count identity. Returning a plausible-looking path for them is what would
    re-create the C16 mismatch, so the builder refuses instead.
    """
    from py_core.domain.analysis import DrillThroughUnavailable, drill_through_target

    for figure in ("companies", "features"):
        with pytest.raises(DrillThroughUnavailable):
            drill_through_target("00000000-0000-0000-0000-000000000001", figure, {})


@pytest.mark.skip(
    reason="SC-004 level 2 (per-company drill-through row count) is gated on the route "
    "being implemented: C15 settled the shape (flat GET /{dimension}?company_id=) but no "
    "market-data router exists in apps/api. Unskip with the route, asserting rows against "
    "that company's own prices[id].records / presence[id].locations -- never the total."
)
async def test_level_2_per_company_drillthrough_identity(api, seeded, token_factory):
    """SC-004 level 2 (C16): one company's drill-through row count equals ITS own count.

    Intentionally recorded as a skip rather than omitted, so the remaining half of
    SC-004 is visible in the suite instead of living only in a task note.
    """
    raise AssertionError("unreachable while skipped")
