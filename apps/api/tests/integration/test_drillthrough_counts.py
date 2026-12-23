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
import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from _market_data_fixtures import world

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
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import set_jwks
    from api.main import create_app

    set_jwks(jwks)
    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        yield ac


@pytest.fixture
async def md_world(token_factory):
    """A clean tenant with one approved row of every dimension and role headers."""
    async with world(token_factory) as w:
        yield w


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
        "revenue",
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


# ---------------------------------------------------------------------------
# approved_only: the items and the total are the same approved set
# ---------------------------------------------------------------------------


async def _insert_price(
    op, tenant, product, effective: date, state: str = "approved", currency: str = "SAR"
) -> str:
    return str(
        await op.fetchval(
            "insert into public.prices"
            " (tenant_id, product_id, amount, currency, effective_from, method, review_state)"
            " values ($1, $2, 10, $3, $4, 'manual', $5::app.review_state) returning id",
            tenant,
            product,
            currency,
            effective,
            state,
        )
    )


async def test_approved_only_hides_a_draft_from_items_and_total(api, md_world) -> None:
    """Review finding 2: the filter must reach the items, not only the total."""
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    draft = await op.fetchval(
        "insert into public.products"
        " (tenant_id, company_id, sku, name, method, review_state)"
        " values ($1, $2, 'DRAFT-1', 'A draft product', 'manual', 'draft') returning id",
        tenant,
        md_world["refs"]["company"],
    )
    unfiltered = (
        await api.get("/products", params={"limit": 200}, headers=headers)
    ).json()
    assert str(draft) in [str(i["id"]) for i in unfiltered["items"]], (
        "control: the draft IS visible without the filter, so the assertion below "
        "is about approved_only and not about RLS"
    )

    r = await api.get(
        "/products", params={"approved_only": "true", "limit": 200}, headers=headers
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert str(draft) not in ids, "approved_only must filter the items, not only total"
    assert body["total"] == len(
        ids
    ), "the page covers every approved product, so total must equal the items"


async def test_approved_only_excludes_an_archived_companys_records(
    api, md_world
) -> None:
    """Review finding 3: the total follows the v_approved_* view's archive rule."""
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    company = await op.fetchval(
        "insert into public.companies (tenant_id, kind, name, method, review_state)"
        " values ($1, 'competitor', 'Archived Co', 'manual', 'approved') returning id",
        tenant,
    )
    product = await op.fetchval(
        "insert into public.products"
        " (tenant_id, company_id, sku, name, method, review_state)"
        " values ($1, $2, 'ARCH-1', 'Archived product', 'manual', 'approved') returning id",
        tenant,
        company,
    )
    await op.execute(
        "update public.companies set archived_at = now() where id = $1", company
    )

    r = await api.get(
        "/products", params={"approved_only": "true", "limit": 200}, headers=headers
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert str(product) not in ids, "an archived company's product is not approved data"
    expected = await op.fetchval(
        "select count(*) from public.v_approved_products where tenant_id = $1", tenant
    )
    assert body["total"] == expected, (
        "the total must carry the view's archived-company rule too, not just "
        "review_state = 'approved'"
    )


async def test_approved_only_excludes_an_archived_companys_price(api, md_world) -> None:
    """Review finding 2: approved_only must carry v_approved_prices' archive rule.

    On the editing surface `review_state=any` sees every state, so
    `approved_only=true` is the only thing standing between it and an archived
    company's approved price -- in the items AND in the total.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    company = await op.fetchval(
        "insert into public.companies (tenant_id, kind, name, method, review_state)"
        " values ($1, 'competitor', 'Archived price Co', 'manual', 'approved')"
        " returning id",
        tenant,
    )
    product = await op.fetchval(
        "insert into public.products"
        " (tenant_id, company_id, sku, name, method, review_state)"
        " values ($1, $2, 'ARCH-PRICE-1', 'Archived price product', 'manual', 'approved')"
        " returning id",
        tenant,
        company,
    )
    archived = await _insert_price(op, tenant, product, date(2026, 12, 3))
    await op.execute(
        "update public.companies set archived_at = now() where id = $1", company
    )

    control = await api.get(
        "/prices", params={"review_state": "any", "limit": 200}, headers=headers
    )
    assert control.status_code == 200, control.text
    assert archived in [str(i["id"]) for i in control.json()["items"]], (
        "control: without approved_only the archived company's price IS visible, "
        "so the assertion below is about the filter and not about RLS"
    )

    r = await api.get(
        "/prices",
        params={"review_state": "any", "approved_only": "true", "limit": 200},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert archived not in ids, "an archived company's price is not approved data"
    expected = await op.fetchval(
        "select count(*) from public.v_approved_prices where tenant_id = $1", tenant
    )
    assert body["total"] == expected, (
        "the total must carry the view's archived-company rule too, not just "
        f"review_state = 'approved'; got {body['total']}, expected {expected}"
    )


async def test_a_viewer_never_gets_an_invisible_companys_approved_price(
    api, md_world
) -> None:
    """Review 3 finding 1: the approved_only check is the views', not hand-written.

    A Viewer cannot see a draft company, so a hand-written "is the company
    archived?" subquery finds nothing and lets its price through. Membership in
    `v_approved_prices` is answered under the Viewer's own RLS, so a company the
    Viewer cannot see cannot contribute a price.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["viewer"]
    company = await op.fetchval(
        "insert into public.companies (tenant_id, kind, name, method, review_state)"
        " values ($1, 'competitor', 'Draft archived Co', 'manual', 'draft')"
        " returning id",
        tenant,
    )
    product = await op.fetchval(
        "insert into public.products"
        " (tenant_id, company_id, sku, name, method, review_state)"
        " values ($1, $2, 'DRAFT-ARCH-1', 'Draft archived product', 'manual', 'approved')"
        " returning id",
        tenant,
        company,
    )
    price = await _insert_price(op, tenant, product, date(2026, 12, 4))
    await op.execute(
        "update public.companies set archived_at = now() where id = $1", company
    )

    r = await api.get(
        "/prices",
        params={"review_state": "any", "approved_only": "true", "limit": 200},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert price not in ids, (
        "a Viewer must not receive an approved price whose company is draft and "
        "archived: the Viewer cannot see that company, so a hand-written "
        "archived_at check finds nothing and lets the price through"
    )
    assert str(md_world["refs"]["price"]) in ids, (
        "the stock approved price must still be there -- otherwise the "
        "assertion above would pass on an empty response"
    )
    assert body["total"] == len(ids), "the total must exclude it too"


async def test_approved_only_excludes_a_draft_products_price(api, md_world) -> None:
    """Review 3 finding 2: an approved price is approved data only if its product is.

    `v_approved_prices` does not test the product's approval -- the normal
    approved list joins `v_approved_products` -- so an approved price under a
    draft product must be in neither items nor total here either.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    draft = await op.fetchval(
        "insert into public.products"
        " (tenant_id, company_id, sku, name, method, review_state)"
        " values ($1, $2, 'DRAFT-PRICE-1', 'A draft product', 'manual', 'draft')"
        " returning id",
        tenant,
        md_world["refs"]["company"],
    )
    price = await _insert_price(op, tenant, draft, date(2026, 12, 5))

    control = await api.get(
        "/prices", params={"review_state": "any", "limit": 200}, headers=headers
    )
    assert control.status_code == 200, control.text
    assert price in [str(i["id"]) for i in control.json()["items"]], (
        "control: without approved_only the Owner sees the price, so the "
        "assertion below is about the filter and not about RLS"
    )

    r = await api.get(
        "/prices",
        params={"review_state": "any", "approved_only": "true", "limit": 200},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert price not in ids, (
        "an approved price of a DRAFT product is not approved data: the normal "
        "approved list only shows it through v_approved_products"
    )
    expected = await op.fetchval(
        "select count(*) from public.v_approved_prices ap"
        " join public.v_approved_products p"
        "   on p.tenant_id = ap.tenant_id and p.id = ap.product_id"
        " where ap.tenant_id = $1",
        tenant,
    )
    assert body["total"] == expected, (
        "the total must apply the product's approval too, not just the price's; "
        f"got {body['total']}, expected {expected}"
    )


async def test_approved_only_excludes_a_draft_products_feature(api, md_world) -> None:
    """Review 4 finding 2: an approved feature is approved data only if its
    product is.

    `v_approved_features` does not test the product's approval -- the normal
    approved list joins `v_approved_products` -- so an approved feature under a
    draft product must be in neither items nor total here either.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    draft = await op.fetchval(
        "insert into public.products"
        " (tenant_id, company_id, sku, name, method, review_state)"
        " values ($1, $2, 'DRAFT-FEATURE-1', 'A draft product', 'manual', 'draft')"
        " returning id",
        tenant,
        md_world["refs"]["company"],
    )
    feature = await op.fetchval(
        "insert into public.features"
        " (tenant_id, product_id, name, method, review_state)"
        " values ($1, $2, 'A draft product feature', 'manual', 'approved')"
        " returning id",
        tenant,
        draft,
    )

    control = await api.get("/features", params={"limit": 200}, headers=headers)
    assert control.status_code == 200, control.text
    assert str(feature) in [str(i["id"]) for i in control.json()["items"]], (
        "control: without approved_only the feature IS listed, so the assertion "
        "below is about the filter and not about RLS"
    )

    r = await api.get(
        "/features", params={"approved_only": "true", "limit": 200}, headers=headers
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert str(feature) not in ids, (
        "an approved feature of a DRAFT product is not approved data: the normal "
        "approved list only shows it through v_approved_products"
    )
    expected = await op.fetchval(
        "select count(*) from public.v_approved_features af"
        " join public.v_approved_products p"
        "   on p.tenant_id = af.tenant_id and p.id = af.product_id"
        " where af.tenant_id = $1",
        tenant,
    )
    assert body["total"] == expected, (
        "the total must apply the product's approval too, not just the feature's; "
        f"got {body['total']}, expected {expected}"
    )


async def test_a_newer_draft_does_not_hide_the_approved_headcount(
    api, md_world
) -> None:
    """Review finding 4: `latest` picks among approved rows when approved_only."""
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    company = md_world["refs"]["company"]
    approved = await op.fetchval(
        "insert into public.headcount"
        " (tenant_id, company_id, count, as_of, method, review_state)"
        " values ($1, $2, 10, '2026-12-02', 'manual', 'approved') returning id",
        tenant,
        company,
    )
    await op.fetchval(
        "insert into public.headcount"
        " (tenant_id, company_id, count, as_of, method, review_state)"
        " values ($1, $2, 20, '2026-12-09', 'manual', 'draft') returning id",
        tenant,
        company,
    )
    r = await api.get(
        "/headcount",
        params={"approved_only": "true", "latest": "true", "limit": 200},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    ids = [str(i["id"]) for i in r.json()["items"]]
    assert ids == [str(approved)], (
        "the newer DRAFT is not approved data: latest must choose among approved "
        f"rows, picking 2026-12-02; got {ids}"
    )


async def test_latest_breaks_an_as_of_tie_by_the_newest_record(api, md_world) -> None:
    """Review finding 9: a tie on as_of goes to created_at, not to a random id.

    The older row is given the LARGER id on purpose: if id were the first
    tie-break the assertion below would fail.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    company = md_world["refs"]["company"]
    old_id = uuid.UUID("ffffffff-ffff-4fff-8fff-ffffffffffff")
    new_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    for row_id, age in ((old_id, timedelta(hours=1)), (new_id, timedelta(0))):
        await op.execute(
            "insert into public.headcount"
            " (id, tenant_id, company_id, count, as_of, created_at, method, review_state)"
            " values ($1, $2, $3, 10, '2026-12-05', now() - $4::interval,"
            "         'manual', 'approved')",
            row_id,
            tenant,
            company,
            age,
        )
    r = await api.get(
        "/headcount",
        params={"approved_only": "true", "latest": "true", "limit": 200},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    ids = [str(i["id"]) for i in r.json()["items"]]
    assert ids == [str(new_id)], (
        "on an as_of tie the NEWEST record (created_at, then id) must win; "
        f"got {ids}"
    )


async def test_a_newer_draft_does_not_hide_the_approved_price(api, md_world) -> None:
    """Review finding 5: in_force_on filters by state BEFORE picking the latest."""
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    product = md_world["refs"]["product"]
    approved = await _insert_price(op, tenant, product, date(2026, 12, 2))
    await _insert_price(op, tenant, product, date(2026, 12, 9), state="draft")

    r = await api.get(
        "/prices",
        params={
            "review_state": "approved",
            "in_force_on": "2026-12-10",
            "limit": 200,
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    ids = [str(i["id"]) for i in r.json()["items"]]
    assert ids == [approved], (
        "the 2026-12-09 draft is not in force for a caller asking for approved "
        f"rows; the 2026-12-02 approved price is; got {ids}"
    )


async def test_in_force_on_picks_the_latest_price_before_convertible(
    api, md_world
) -> None:
    """Review finding 1: in_force_on is the LATEST price in force, then convertible.

    An older convertible price must never stand in for a newer unconvertible one:
    when a product's newest price has no usable rate, the product has no
    convertible price in force -- on both surfaces.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    product = md_world["refs"]["product"]
    await _insert_price(op, tenant, product, date(2026, 12, 2))
    # No fx rate for XYZ exists in this tenant, so this row is unconvertible.
    newer = await _insert_price(op, tenant, product, date(2026, 12, 9), currency="XYZ")

    for extra in ({"review_state": "any"}, {}):
        surface = "editing" if extra else "approved"
        r = await api.get(
            "/prices",
            params={
                "convertible": "true",
                "in_force_on": "2026-12-10",
                "limit": 200,
                **extra,
            },
            headers=headers,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["items"] == [], (
            f"the {surface} surface: the 2026-12-09 XYZ price is the latest in "
            "force and has no rate, so nothing is returned -- never an older "
            f"convertible price; got {body['items']}"
        )
        assert body["total"] == 0, (
            f"the {surface} surface: the product has no convertible price in "
            f"force, so the total is 0; got {body['total']}"
        )

    # Without convertible the NEWER price is the one in force, which proves the
    # empty page above came from the rate and not from the latest-price pick.
    r = await api.get(
        "/prices",
        params={
            "review_state": "any",
            "in_force_on": "2026-12-10",
            "limit": 200,
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    ids = [str(i["id"]) for i in r.json()["items"]]
    assert ids == [
        newer
    ], f"without convertible the editing surface returns the newer price; got {ids}"


async def test_in_force_on_with_approved_only_matches_the_default_list(
    api, md_world
) -> None:
    """Review 3: the in_force_on pick is made in the same approved set as the filter.

    Every price here has an exchange rate, so conversion cannot explain a
    difference: with approved_only the editing list must hold exactly the ids
    the default (approved) list holds. A price of a draft product is the case a
    hand-written pick lets in -- the default list never shows it.
    """
    op, tenant = md_world["op"], md_world["a"]
    headers = md_world["h"]["owner"]
    draft = await op.fetchval(
        "insert into public.products"
        " (tenant_id, company_id, sku, name, method, review_state)"
        " values ($1, $2, 'DRAFT-IN-FORCE-1', 'A draft product', 'manual', 'draft')"
        " returning id",
        tenant,
        md_world["refs"]["company"],
    )
    # SAR, like every price in this tenant: all of them have an exchange rate.
    await _insert_price(op, tenant, draft, date(2026, 12, 9))

    params = {"in_force_on": "2026-12-10", "limit": 200}
    default = await api.get("/prices", params=params, headers=headers)
    assert default.status_code == 200, default.text
    default_ids = [str(i["id"]) for i in default.json()["items"]]

    editing = await api.get(
        "/prices",
        params={**params, "review_state": "any", "approved_only": "true"},
        headers=headers,
    )
    assert editing.status_code == 200, editing.text
    editing_ids = [str(i["id"]) for i in editing.json()["items"]]

    assert default_ids == [str(md_world["refs"]["price"])], (
        "the draft product is not approved data, so the default list holds only "
        f"the stock price; got {default_ids}"
    )
    assert editing_ids == default_ids, (
        "with approved_only the in_force_on pick must be made among approved "
        "rows too: the draft product's price must not enter a list the default "
        f"surface never shows; got {editing_ids} against {default_ids}"
    )
