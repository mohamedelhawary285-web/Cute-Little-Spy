"""KPI consistency — FR-017 (spec 010 T043).

Every KPI on the executive dashboard MUST equal the comparison figure computed
from the same filter set, so "a KPI and the comparison figure behind it can
never disagree" (FR-017). This file recomputes each KPI from the comparison
route's OWN response and demands equality.

Two rules the file is written against, both learned from **C17**:

1. The expected values come from `/analysis/comparison`, never from the
   dashboard's schema or from `app.analysis_executive`. An expectation read out
   of the code under test cannot detect that code drifting.
2. Both routes are called with the SAME `competitor_ids`. They are optional on
   the dashboard, and a dashboard asked without them answers over our company
   alone -- a different population, which no comparison (it refuses an empty
   competitor set) can ever be checked against. The canonical filter sets are
   asserted equal before any KPI is compared.

The expectations below are FR-016's readings of the comparison, nothing more:
item 1 counts the competitors in the set, item 2 sums the approved records
behind the priced, shared and located figures, item 3 is our own price index,
items 4 and 5 count the matrix rows by `own_position`, item 6 is our own share,
and item 7 is our own presence against every other company's.
"""

from __future__ import annotations

import os
from typing import Any

import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)


@pytest.fixture
async def seeded() -> dict[str, Any]:
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        tenants = {
            r["slug"]: r["id"]
            for r in await conn.fetch("select id, slug from public.tenants")
        }
        users = {
            r["email"]: r["id"]
            for r in await conn.fetch("select id, email from auth.users")
        }
        comps = await conn.fetch(
            "select id from public.companies where tenant_id=$1 and kind='competitor' and name in ('Competitor A','Competitor B','Competitor C','Competitor D') order by name",
            tenants["acme"],
        )
        return {
            "tenants": tenants,
            "users": users,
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
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        yield ac


def _auth(token: str, tenant_id: Any | None = None) -> dict[str, str]:
    h = {"Authorization": f"Bearer {token}"}
    if tenant_id is not None:
        h["X-Tenant-Id"] = str(tenant_id)
    return h


async def _both_routes(
    api, seeded, token_factory, competitors: list[str], period_start: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    """`(comparison, dashboard)` for one filter set, sent identically to both."""
    hdr = _auth(
        token_factory(user_id=seeded["users"]["analyst@acme.example"]),
        seeded["tenants"]["acme"],
    )
    params = [("competitor_ids", c) for c in competitors] + [
        ("granularity", "month"),
        ("period_start", period_start),
    ]
    comp = await api.get("/analysis/comparison", params=params, headers=hdr)
    dash = await api.get("/analysis/dashboard/executive", params=params, headers=hdr)
    assert comp.status_code == 200, comp.text
    assert dash.status_code == 200, dash.text
    return comp.json(), dash.json()


def _own_company(comparison: dict[str, Any]) -> str | None:
    own = [c for c in comparison["figures"]["companies"] if c["is_own"]]
    return own[0]["company_id"] if own else None


def _expected_kpis(comparison: dict[str, Any]) -> dict[str, Any]:
    """FR-016's items 1-7, read off the comparison response alone."""
    figures = comparison["figures"]
    own = _own_company(comparison)
    return {
        "competitors_tracked": sum(1 for c in figures["companies"] if not c["is_own"]),
        "approved_records_added": (
            sum(p["records"] for p in figures["prices"].values())
            + sum(1 for s in figures["market_share"].values() if s["approved"])
            + sum(p["locations"] for p in figures["presence"].values())
        ),
        "own_price_index": figures["prices"].get(own, {}).get("index"),
        "features_leading": sum(
            1 for f in figures["features"] if f["own_position"] == "leads"
        ),
        "features_lagging": sum(
            1 for f in figures["features"] if f["own_position"] == "lags"
        ),
        "own_share": figures["market_share"].get(own, {}).get("share_pct"),
        "own_segment": figures["market_share"].get(own, {}).get("segment"),
        "own_locations": figures["presence"].get(own, {}).get("locations", 0),
        "competitor_locations": sum(
            p["locations"]
            for company_id, p in figures["presence"].items()
            if company_id != own
        ),
    }


#: Three populations, so a KPI that is right for one and wrong for another
#: cannot pass: every competitor with approved prices; the same competitors in
#: a period with NO approved price or share (the `null` half of FR-013); and a
#: single competitor, where our index is not 100 and the location pair is
#: lopsided.
FILTER_SETS = {
    "four-competitors": (slice(0, 4), "2026-12-01"),
    "four-competitors-no-prices": (slice(0, 4), "2025-01-01"),
    "one-competitor": (slice(2, 3), "2026-12-01"),
}


@pytest.mark.parametrize(("pick", "period_start"), FILTER_SETS.values())
async def test_both_routes_canonicalize_the_request_to_the_same_filter_set(
    api, seeded, token_factory, pick, period_start
):
    """The precondition of FR-017: one question, asked of both routes."""
    comparison, dashboard = await _both_routes(
        api, seeded, token_factory, seeded["competitors"][pick], period_start
    )
    assert dashboard["filters"] == comparison["filters"], (
        "the dashboard and the comparison were asked the same question but "
        "canonicalized it differently, so no KPI can be checked against a figure"
    )


@pytest.mark.parametrize(("pick", "period_start"), FILTER_SETS.values())
async def test_every_kpi_equals_the_comparison_figure_behind_it(
    api, seeded, token_factory, pick, period_start
):
    comparison, dashboard = await _both_routes(
        api, seeded, token_factory, seeded["competitors"][pick], period_start
    )
    assert dashboard["figures"] is not None, (
        f"state={dashboard['state']!r}: nothing to compare"
    )
    figures = dashboard["figures"]
    expected = _expected_kpis(comparison)

    # Items 1-5: single numbers.
    for kpi in (
        "competitors_tracked",
        "approved_records_added",
        "own_price_index",
        "features_leading",
        "features_lagging",
    ):
        assert figures[kpi]["value"] == expected[kpi], (
            f"{kpi} is {figures[kpi]['value']!r} but the comparison behind it "
            f"reads {expected[kpi]!r}"
        )

    # Item 6: our share, with the segment it belongs to named beside it.
    assert figures["own_share_largest_segment"]["value"] == expected["own_share"]
    # The comparison emits no `segment` yet (A28), so this half is currently
    # null == missing. It stays so that the day the comparison names a
    # segment, the KPI must name the same one.
    assert figures["own_share_largest_segment"]["segment"] == expected["own_segment"]

    # Item 7: a pair, each half its own figure.
    locations = figures["own_vs_competitor_locations"]
    assert locations["own"] == expected["own_locations"]
    assert locations["competitors"] == expected["competitor_locations"]

    # The one envelope figure both routes carry (contract §3, FR-006).
    assert dashboard["unconvertible_prices"] == comparison["unconvertible_prices"]


async def test_the_comparison_sets_are_not_degenerate(api, seeded, token_factory):
    """Guard the guard. Equalities that also hold for an implementation
    returning constants prove nothing, so the populations must make a wrong
    KPI disagree with its figure.

    Read off the seeded data: we hold both features, so against four
    competitors we are `level` on every one of them and against a single
    competitor we lead. `features_leading` must therefore be 0 for the first
    set and above 0 for the second; a constant cannot be both.

    Not coverable in this seed: `features_lagging`. No competitor holds a
    feature we lack, so the count is 0 in every filter set and a `0` constant
    would pass. That needs a seed change, not a test change.
    """
    rich, _ = await _both_routes(
        api, seeded, token_factory, seeded["competitors"], "2026-12-01"
    )
    four = _expected_kpis(rich)
    assert four["competitors_tracked"] == 4, "the seed must track four competitors"
    assert four["approved_records_added"] > 0
    assert four["competitor_locations"] > 0
    assert four["features_leading"] == 0, (
        "against four competitors we are level on every feature; if the seed "
        "changes, pick another set as the level one"
    )
    assert rich["figures"]["prices"][_own_company(rich)]["index"] != 100, (
        "our index must differ from the set average or `own_price_index` "
        "cannot be told from a constant"
    )

    single, _ = await _both_routes(
        api, seeded, token_factory, seeded["competitors"][2:3], "2026-12-01"
    )
    one = _expected_kpis(single)
    assert one["features_leading"] > 0, (
        "the single-competitor set must give us a feature we lead on, or "
        "`features_leading` is 0 in every set under test"
    )

    # Item 7's zero half needs a competitor with NO approved location. It is
    # read off the four-competitor response rather than assumed to sit at a
    # particular position in the seed.
    bare = [
        company_id
        for company_id, presence in rich["figures"]["presence"].items()
        if company_id != _own_company(rich) and presence["locations"] == 0
    ]
    assert bare, (
        "the seed must track a competitor with no approved location, or item "
        "7's zero half is never exercised"
    )
    alone, _ = await _both_routes(
        api, seeded, token_factory, bare[:1], "2026-12-01"
    )
    pair = _expected_kpis(alone)
    assert pair["own_locations"] > 0 and pair["competitor_locations"] == 0

    empty, _ = await _both_routes(
        api, seeded, token_factory, seeded["competitors"], "2025-01-01"
    )
    assert _expected_kpis(empty)["own_price_index"] is None, (
        "2025-01 must hold no approved price, or the null half of FR-013 "
        "is not under test"
    )
