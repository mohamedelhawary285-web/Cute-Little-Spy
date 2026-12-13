"""Contract test for GET /analysis/dashboard/executive (spec 010 T041, C17).

This asserts the **contract**, `contracts/http-api.md` §5, not the schema the
code happens to declare. The distinction is the whole point of the task: the
sibling `integration/test_executive_dashboard.py` asserts `ExecutiveResponse`'s own field
names, so it passed for as long as the implementation disagreed with FR-016 and
locked the divergence in rather than detecting it (**C17**).

FR-016 fixes the nine for R1 and is product-owner confirmed, so the names here
are copied from the contract by hand and MUST NOT be re-derived from the code.
"""

from __future__ import annotations

import json
import os
from typing import Any

import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
MONTH_START = "2026-12-01"

#: The nine of `contracts/http-api.md` §5 / spec.md FR-016, verbatim.
CONTRACT_KPIS = {
    "competitors_tracked",
    "approved_records_added",
    "own_price_index",
    "features_leading",
    "features_lagging",
    "own_share_largest_segment",
    "own_vs_competitor_locations",
    "review_queue",
    "data_freshness",
}

#: Items 1-7: the value-carrying tiles. Item 8 is a route and item 9 is a
#: timestamp pair, so neither takes `value` (FR-016a, §5 rule 4).
VALUE_KPIS = CONTRACT_KPIS - {"review_queue", "data_freshness"}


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
        return {"tenants": tenants, "users": users}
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


def _auth(token: str, tenant_id: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant_id)}


async def _dashboard(api, seeded, token_factory, email: str) -> dict[str, Any]:
    token = token_factory(user_id=seeded["users"][email])
    r = await api.get(
        "/analysis/dashboard/executive",
        params={"granularity": "month", "period_start": MONTH_START},
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    return r.json()


async def test_the_kpi_set_is_nested_under_figures(api, seeded, token_factory):
    """§5: the KPIs live under `figures`, as on /analysis/comparison (§3)."""
    body = await _dashboard(api, seeded, token_factory, "analyst@acme.example")
    assert "figures" in body, (
        "contract §5 nests the KPI set under `figures`; the response carries "
        f"only {sorted(body)}"
    )
    assert (
        body["figures"] is not None
    ), f"state={body.get('state')!r} carries no figures; §3 allows that only for `computing`"


async def test_an_analyst_receives_exactly_the_nine_contract_kpis(
    api, seeded, token_factory
):
    """FR-016: the nine are fixed for R1 — no eighth name, no tenth key."""
    body = await _dashboard(api, seeded, token_factory, "analyst@acme.example")
    figures = body.get("figures") or {}
    got = set(figures)
    assert got == CONTRACT_KPIS, (
        f"missing: {sorted(CONTRACT_KPIS - got)}; "
        f"not in the contract: {sorted(got - CONTRACT_KPIS)}"
    )


async def test_every_value_kpi_carries_its_period_and_a_link(
    api, seeded, token_factory
):
    """§5 rule 1 / FR-015: each KPI states its period and opens its source."""
    body = await _dashboard(api, seeded, token_factory, "analyst@acme.example")
    figures = body.get("figures") or {}
    for key in sorted(VALUE_KPIS):
        item = figures.get(key)
        assert isinstance(item, dict), f"{key} is not an object: {item!r}"
        assert item.get("period") is not None, f"{key} carries no period (§5 rule 1)"
        assert isinstance(
            item["period"], dict
        ), f'{key}.period must be an object per §5 \'"period": {{...}}\', got {item["period"]!r}'
        assert "link" in item, f"{key} carries no `link` (§5 rule 1, FR-015)"


async def test_the_share_and_locations_kpis_carry_their_contract_fields(
    api, seeded, token_factory
):
    """§5: item 6 names its segment; item 7 is a pair, not a single number."""
    figures = (await _dashboard(api, seeded, token_factory, "analyst@acme.example"))[
        "figures"
    ]
    assert "segment" in figures["own_share_largest_segment"], (
        "item 6 is `our market share in the largest segment for which a share is "
        "approved` (FR-016), so the KEY must be present. Its value may be null: "
        "http-api.md:110 shows `segment: null`, and no segment dimension exists yet "
        "(A28). Presence is the contract; naming one is A28’s job"
    )
    locations = figures["own_vs_competitor_locations"]
    assert "own" in locations and "competitors" in locations, (
        "item 7 is `our approved locations against the tracked competitors' total` "
        f"(FR-016) — both halves are required, got {sorted(locations)}"
    )


async def test_the_review_queue_is_a_route_and_never_a_count(
    api, seeded, token_factory
):
    """FR-016a / §5 rule 4: item 8 carries no figure. Populating it is a
    constitution violation, not a feature."""
    figures = (await _dashboard(api, seeded, token_factory, "analyst@acme.example"))[
        "figures"
    ]
    review = figures["review_queue"]
    assert (
        review["count"] is None
    ), f"count MUST be null (FR-016a), got {review['count']!r}"
    assert review.get("href"), "item 8 is a way through to the queue; it needs its href"
    assert "value" not in review, "item 8 is an affordance, not a KPI value (FR-016a)"


async def test_data_freshness_reports_the_oldest_figure_on_the_screen(
    api, seeded, token_factory
):
    """FR-016 item 9: the AGE of the oldest figure, under the contract's name."""
    figures = (await _dashboard(api, seeded, token_factory, "analyst@acme.example"))[
        "figures"
    ]
    freshness = figures["data_freshness"]
    assert (
        "oldest_computed_at" in freshness
    ), f"§5 names this field `oldest_computed_at`; got {sorted(freshness)}"
    assert "recomputing" in freshness


async def test_a_viewers_dashboard_is_complete_at_eight_with_the_key_absent(
    api, seeded, token_factory
):
    """FR-016a: omitted, NOT nulled — no gap, no placeholder, no disabled tile."""
    body = await _dashboard(api, seeded, token_factory, "viewer@acme.example")
    figures = body.get("figures") or {}
    assert "review_queue" not in figures, (
        "a Viewer's body must OMIT review_queue entirely, not null it "
        "(FR-016a, §5 rule 5)"
    )
    assert set(figures) == CONTRACT_KPIS - {
        "review_queue"
    }, f"a Viewer's dashboard is complete at eight; got {sorted(figures)}"


async def test_a_null_value_survives_serialization_as_null(api, seeded, token_factory):
    """FR-013: `null` means NO APPROVED DATA and is distinct from both zero and
    absent. A response_model that drops nulls would destroy the distinction, so
    every value tile must still carry its `value` key."""
    figures = (await _dashboard(api, seeded, token_factory, "analyst@acme.example"))[
        "figures"
    ]
    for key in sorted(VALUE_KPIS - {"own_vs_competitor_locations"}):
        assert (
            "value" in figures[key]
        ), f"{key} lost its `value` key; FR-013 needs null present, not absent"


async def test_the_aggregate_and_the_schema_agree_on_the_key_set(seeded):
    """The SQL payload and the response model must not drift apart (C17).

    C17 was exactly this drift: `app.analysis_executive` emitted one KPI set and
    the response model declared another, and nothing compared them -- the route
    read the aggregate's keys by name, the tests read the model's, and both were
    internally consistent while disagreeing with each other and with FR-016.

    This asserts the join directly, against the live function, so a future edit
    to either side that forgets the other fails here rather than at a 500 or a
    blank screen. Envelope siblings (contract §3) travel in the same payload and
    are listed explicitly rather than ignored, so adding one is also a decision
    somebody has to make here.
    """
    import asyncpg

    from api.schemas.analysis import ExecutiveFigures

    envelope_siblings = {"record_counts", "unconvertible_prices"}

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        payload = await conn.fetchval(
            "select app.analysis_executive($1, $2::jsonb)",
            seeded["tenants"]["acme"],
            json.dumps(
                {
                    "granularity": "month",
                    "period_start": MONTH_START,
                    "competitor_ids": [],
                    "region_id": None,
                    "product_category_id": None,
                    "project_id": None,
                }
            ),
        )
    finally:
        await conn.close()

    emitted = set(json.loads(payload))
    declared = set(ExecutiveFigures.model_fields) | envelope_siblings
    assert emitted == declared, (
        f"the aggregate emits {sorted(emitted - declared)} that the schema does not "
        f"declare, and the schema declares {sorted(declared - emitted)} that the "
        "aggregate does not emit"
    )
    # And the KPI half of that set is FR-016's nine, not whatever both happen to
    # agree on -- two sides can drift together, which is how C17 survived.
    assert emitted - envelope_siblings == CONTRACT_KPIS
