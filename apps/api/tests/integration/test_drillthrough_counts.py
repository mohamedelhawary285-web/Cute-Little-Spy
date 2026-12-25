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
from _market_data_fixtures import client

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
        tenant = await conn.fetchval(
            "select id from public.tenants where slug = 'acme'"
        )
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
        # A price belonging to ANOTHER tenant, for the cross-tenant 404 case.
        # Read with the admin DSN precisely because the API must never be able
        # to see it: the test proves the API answers about it identically to a
        # row that does not exist.
        foreign_price = await conn.fetchval(
            """
            select p.id from public.prices p
              join public.tenants t on t.id = p.tenant_id
             where t.slug <> 'acme'
             limit 1
            """
        )
        return {
            "tenant": tenant,
            "user": user,
            "competitors": [str(r["id"]) for r in comps],
            "foreign_price": foreign_price,
            # 'Kingdom' is the root: 3 locations sit on it DIRECTLY and 5 within
            # it once descendants are counted, so it is the one region that can
            # tell descendant expansion apart from plain equality.
            "root_region": await conn.fetchval(
                "select id from public.regions where tenant_id = $1 and name_en = 'Kingdom'",
                tenant,
            ),
            "empty_region": await conn.fetchval(
                "select id from public.regions where tenant_id = $1 and name_en = 'Level 3'",
                tenant,
            ),
            # spec 015: the seed's products are all 'widgets', so this is the
            # category the category-filter tests name.
            "category": await conn.fetchval(
                "select id from public.product_categories"
                " where tenant_id = $1 and match_key = 'widgets'",
                tenant,
            ),
        }
    finally:
        await conn.close()


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


async def _comparison(api, seeded, token_factory) -> dict[str, Any]:
    """A served comparison, or a skip -- never a figure-less body silently accepted."""
    token = token_factory(user_id=seeded["user"])
    params: list[tuple[str, str]] = [
        ("competitor_ids", c) for c in seeded["competitors"]
    ]
    params += [("granularity", "month"), ("period_start", MONTH_START)]
    r = await api.get(
        "/analysis/comparison",
        params=params,
        headers={
            "Authorization": f"Bearer {token}",
            "X-Tenant-Id": str(seeded["tenant"]),
        },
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
        for key in (
            "period_start",
            "granularity",
            "region_id",
            "product_category_id",
            "project_id",
        ):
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
        "products",
        "features",
        "prices",
        "market-share",
        "reviews",
        "messaging",
        "headcount",
        "locations",
        "store-images",
        "fx-rates",
    }
    for figure, slug in FIGURE_DIMENSIONS.items():
        assert (
            slug in spec_004_dimensions
        ), f"figure {figure!r} maps to {slug!r}, which spec 004 does not contract"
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


async def _drill(
    api, seeded, token_factory, path: str, params: list[tuple[str, str]]
) -> dict:
    """GET a dimension as the seeded analyst."""
    token = token_factory(user_id=seeded["user"])
    r = await api.get(
        path,
        params=params,
        headers={
            "Authorization": f"Bearer {token}",
            "X-Tenant-Id": str(seeded["tenant"]),
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


async def test_level_2_prices_drillthrough_equals_that_companys_own_record_count(
    api, seeded, token_factory
):
    """SC-004 level 2 (C16) for `prices`: one company's rows equal ITS own count.

    Asserted per company against `figures.prices[id].records`, never against the
    set-wide `record_counts` total -- comparing a per-company list to a set total
    is exactly the unsatisfiable wording C16 amended.

    `prices` is asserted SEPARATELY from `locations` on purpose. The two
    dimensions scope differently -- prices by period with no region predicate,
    locations by region with no period predicate -- and a single parameterised
    loop over both would hide that asymmetry behind a passing test, which is the
    defect that blocked this task.
    """
    body = await _comparison(api, seeded, token_factory)
    figures, filters = body["figures"], body["filters"]
    entries: dict[str, Any] = figures["prices"] or {}
    assert len(entries) > 1, "need a multi-company set for this to discriminate"

    for company_id, figure in entries.items():
        params = [
            ("company_id", str(company_id)),
            ("granularity", str(filters["granularity"])),
            ("period_start", str(filters["period_start"])),
        ]
        drilled = await _drill(api, seeded, token_factory, "/prices", params)
        assert drilled["total"] == figure["records"], (
            f"prices drill-through for {company_id} returned {drilled['total']} rows "
            f"but that company's own figure says records={figure['records']}. "
            f"The list and the figure must read the same rows (FR-011)."
        )
        assert (
            len(drilled["items"]) == drilled["total"]
        ), "total must count the items returned"
        for item in drilled["items"]:
            assert str(item["company_id"]) == str(
                company_id
            ), f"company_id filter leaked a row belonging to {item['company_id']}"

    # PROOF that the period predicate is load-bearing. Every approved price in
    # the seed falls in 2026-12, so the assertions above pass whether or not the
    # route filters by period at all -- verified by deleting the predicate, at
    # which point they still passed. Asking for a month the seed has no prices
    # in is what makes the filter observable: without it this test would be
    # company scoping wearing a period's clothes.
    # The drill-through builder sends the SAME six parameters to every figure,
    # so `/prices` really does receive a `region_id` in production. The price
    # count applies no region predicate, so the route must IGNORE it and return
    # the figure's own rows -- honouring it would narrow the list below the
    # figure and break SC-004 silently. Asserted here rather than inferred from
    # the route not declaring the parameter: "it is not in the signature" is a
    # claim about the code, and this is a claim about the response.
    first_company = next(iter(entries))
    base_params = [
        ("company_id", str(first_company)),
        ("granularity", str(filters["granularity"])),
        ("period_start", str(filters["period_start"])),
    ]
    with_region = await _drill(
        api,
        seeded,
        token_factory,
        "/prices",
        [*base_params, ("region_id", str(seeded["root_region"]))],
    )
    assert with_region["total"] == entries[first_company]["records"], (
        f"a region_id sent to /prices must not change the row set -- the price "
        f"figure applies no region predicate. Got {with_region['total']} with a "
        f"region against a figure of {entries[first_company]['records']}."
    )

    empty = await _drill(
        api,
        seeded,
        token_factory,
        "/prices",
        [("granularity", "month"), ("period_start", "2026-01-01")],
    )
    assert empty["total"] == 0, (
        f"the seed has no approved prices in 2026-01, so a period-filtered read "
        f"must return none; got {empty['total']} -- the period predicate is not applied"
    )


async def test_level_2_locations_drillthrough_equals_that_companys_own_count(
    api, seeded, token_factory
):
    """SC-004 level 2 (C16) for `locations`, including the zero case.

    The region filter expands to descendants, matching the aggregate. A company
    with `locations == 0` is asserted too: an empty drill-through must agree with
    a zero figure, which a test that skipped empties would never check.
    """
    body = await _comparison(api, seeded, token_factory)
    figures, filters = body["figures"], body["filters"]
    entries: dict[str, Any] = figures["presence"] or {}
    assert len(entries) > 1, "need a multi-company set for this to discriminate"

    zero_seen = False
    for company_id, figure in entries.items():
        params = [("company_id", str(company_id))]
        if filters.get("region_id"):
            params.append(("region_id", str(filters["region_id"])))
        drilled = await _drill(api, seeded, token_factory, "/locations", params)
        assert drilled["total"] == figure["locations"], (
            f"locations drill-through for {company_id} returned {drilled['total']} rows "
            f"but that company's own figure says locations={figure['locations']}."
        )
        if figure["locations"] == 0:
            zero_seen = True
            assert drilled["items"] == [], "a zero figure must drill through to no rows"
    assert zero_seen, (
        "the seed is expected to carry a competitor with no approved locations; "
        "without one this test never exercises the zero identity"
    )

    # PROOF that the region predicate is load-bearing, and specifically that it
    # EXPANDS to descendants. The comparison above carries no `region_id`, so
    # none of it would notice a route that ignored the parameter. 'Kingdom'
    # holds 3 locations directly and 5 across its subtree: a route filtering
    # with plain equality returns 3 here, and one ignoring the region entirely
    # returns 5 for the empty region below. Both are caught.
    rooted = await _drill(
        api,
        seeded,
        token_factory,
        "/locations",
        [("region_id", str(seeded["root_region"]))],
    )
    assert rooted["total"] == 5, (
        f"'Kingdom' contains 5 approved locations once descendants are counted "
        f"(3 sit on it directly); got {rooted['total']}. A count of 3 means the "
        f"region filter is plain equality and app.region_descendants is not applied."
    )
    empty = await _drill(
        api,
        seeded,
        token_factory,
        "/locations",
        [("region_id", str(seeded["empty_region"]))],
    )
    assert empty["total"] == 0, (
        f"'Level 3' has no approved locations in it or beneath it, so a "
        f"region-filtered read must return none; got {empty['total']} -- the "
        f"region predicate is not applied at all"
    )


async def test_a_drillthrough_never_reveals_another_tenants_row(
    api, seeded, token_factory
):
    """FR-002/003: an unknown id and another tenant's id answer identically.

    Any difference between the two confirms the other id exists, which is the
    leak the byte-identical rule in spec 004 exists to close.
    """
    import uuid as _uuid

    token = token_factory(user_id=seeded["user"])
    headers = {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(seeded["tenant"])}

    unknown = await api.get(f"/prices/{_uuid.uuid4()}", headers=headers)
    foreign = await api.get(f"/prices/{seeded['foreign_price']}", headers=headers)

    assert unknown.status_code == 404, unknown.text
    assert foreign.status_code == 404, foreign.text

    # `instance` is a per-request correlation id and MUST differ -- it carries
    # no information about the row. Everything that could distinguish "no such
    # row" from "not yours" is compared.
    def _discriminating(body: dict) -> dict:
        return {k: v for k, v in body.items() if k != "instance"}

    assert _discriminating(unknown.json()) == _discriminating(foreign.json()), (
        "an unknown id and another tenant's id must be indistinguishable; "
        f"unknown={unknown.json()} foreign={foreign.json()}"
    )
    assert unknown.json()["instance"] != foreign.json()["instance"], (
        "two requests must not share a correlation id -- if they do, "
        "`instance` is not per-request and the comparison above proves less"
    )


async def test_generic_lists_accept_the_r2_filters_and_add_total(
    api, seeded, token_factory
):
    """spec 015 T018: the foundational filters on the generic lists.

    `approved_only=true` adds `total` (the full count, beside the page);
    `category_id` narrows through the product; `overall` keeps overall shares;
    `latest` keeps each company's newest headcount. Each parameter is declared,
    so each is a 200 rather than an ignored-parameter 422.
    """
    token = token_factory(user_id=seeded["user"])
    headers = {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(seeded["tenant"])}

    products = await api.get(
        "/products",
        params={
            "approved_only": "true",
            "category_id": str(seeded["category"]),
            "limit": 2,
        },
        headers=headers,
    )
    assert products.status_code == 200, products.text
    body = products.json()
    assert "total" in body, "approved_only=true adds the full matching count"
    assert body["total"] >= len(body["items"])
    assert len(body["items"]) <= 2

    for path, params in (
        ("/market-share", {"overall": "true"}),
        ("/headcount", {"latest": "true"}),
        ("/features", {"category_id": str(seeded["category"]), "name": "x"}),
        ("/reviews", {"category_id": str(seeded["category"])}),
    ):
        r = await api.get(path, params=params, headers=headers)
        assert r.status_code == 200, (path, r.text)
