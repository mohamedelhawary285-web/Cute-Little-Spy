"""SC-004 as amended under C16 (spec 010 T029).

`record_counts` reports **comparison-set totals**; a drill-through is **per-company**.
So the criterion holds at two levels:

1. **Roll-up** -- `record_counts[dimension]` equals the sum of the per-company counts
   the same response reports (`prices[*].records`, `presence[*].locations`).
2. **Drill-through** -- each company's own count equals the rows its drill-through
   returns, fetched as the caller.

Level 1 needs no endpoint and is asserted here. Level 2 is gated on a drill-through
read path existing, which conflict **C15** must settle first -- see
`test_level_2_per_company_drillthrough_identity`, which skips until the route exists
rather than asserting a path that is still in dispute.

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

    `target["path"]` is deliberately NOT asserted: which read path a drill-through
    resolves to is in dispute (conflict **C15**), and pinning the disputed path here
    would freeze the wrong route into the suite and make the eventual correction a
    test-breaking change.
    """
    from py_core.domain.analysis import drill_through_target

    body = await _comparison(api, seeded, token_factory)
    filters = body["filters"]
    company_ids = list((body["figures"]["prices"] or {}).keys())
    assert company_ids, "need at least one company with a price figure"

    for company_id in company_ids:
        target = drill_through_target(company_id, "prices", filters)
        params = target["params"]
        for key in ("period_start", "granularity", "region_id", "product_category_id", "project_id"):
            assert key in params, f"{key} dropped from the drill-through target"
            assert params[key] == filters.get(key), (
                f"{key} altered: filter set says {filters.get(key)!r}, "
                f"target says {params[key]!r}"
            )


@pytest.mark.skip(
    reason="SC-004 level 2 (per-company drill-through row count) is gated on C15: no "
    "market-data dimension read route exists in apps/api, and which path it should be "
    "is still in dispute. Unskip with the route, asserting rows against that company's "
    "own prices[id].records / presence[id].locations -- never the set-wide total."
)
async def test_level_2_per_company_drillthrough_identity(api, seeded, token_factory):
    """SC-004 level 2 (C16): one company's drill-through row count equals ITS own count.

    Intentionally recorded as a skip rather than omitted, so the remaining half of
    SC-004 is visible in the suite instead of living only in a task note.
    """
    raise AssertionError("unreachable while skipped")
